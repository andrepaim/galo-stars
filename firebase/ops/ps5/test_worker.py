"""Uses the Firestore emulator and a simulated PS Family transport only."""

import asyncio
import os
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

from google.cloud import firestore
from psnfamily import OhanaClient, Playtime, PlaytimeLimit

from worker import Binding, deliver, target_seconds, watch

NOW = datetime(2026, 5, 3, 16, tzinfo=UTC)


class LimitsTest(unittest.TestCase):
    def test_day_and_logout_guards(self):
        limit = Playtime(utc_offset_minutes=-180, on_limit_reached="FORCE_LOGOUT")
        with self.assertRaises(ValueError):
            target_seconds(limit, NOW, NOW)
        limit.limits = [PlaytimeLimit(duration="P0D")]
        self.assertEqual(target_seconds(limit, NOW, NOW), 3600)
        for now in (NOW + timedelta(days=1), NOW + timedelta(hours=10, minutes=59)):
            with self.assertRaises(ValueError):
                target_seconds(limit, NOW, now)
        limit.on_limit_reached = "NOTIFY_ONLY"
        with self.assertRaises(ValueError):
            target_seconds(limit, NOW, NOW)


@unittest.skipUnless(os.getenv("FIRESTORE_EMULATOR_HOST"), "Requires local Firestore emulator")
class DeliveryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = firestore.Client(project="demo-galo-spark")
        self.addCleanup(self.db.close)
        self.binding = Binding(str(uuid4()), "ps5", "child", "parent", "123")
        self.family = self.db.collection("families").document(self.binding.family)
        self.slot = self.family.collection("rewardRequests").document("ps5")
        self.client = await self.enterAsyncContext(OhanaClient())
        self.client.execute = self.transport
        self.limit = "P0D"
        self.writes = []
        self.mode = "normal"
        self.enterContext(patch("worker.datetime")).now.return_value = NOW
        self.approve()

    def approve(self):
        self.id = str(uuid4())
        self.slot.set(dict(status="approved", requestedBy="child", reviewedBy="parent",
                           reviewedAt=NOW, requestId=self.id))
        self.debit = self.family.collection("rewardLedger").document(self.id)
        self.debit.set(dict(requestId=self.id, rewardId="ps5", reviewedBy="parent",
                            createdAt=NOW, stars=7))
        self.lock = self.family.collection("rewardDeliveryLocks").document(self.id)

    async def transport(self, operation, variables=None):
        if operation == "ohanaGetFamilyMembers":
            return {"familyMembers": [
                {"id": "other", "identity": {"familyRole": "CHILD", "accountId": "321"}},
                {"id": "selected", "identity": {"familyRole": "CHILD", "accountId": "123"}},
            ]}
        if operation == "ohanaGetPlaytimeLimitData":
            self.assertEqual(variables["accountId"], "123")
            if self.mode == "refund":
                self.slot.update({"status": "refunded"})
            return {"familyMember": {"playtime": {
                "timezone": {"utcOffsetInMinutes": -180},
                "limitSettings": {"onLimitReached": "FORCE_LOGOUT",
                                  "limits": [{"recurrence": "ONCE", "duration": self.limit}]},
            }}}
        self.assertEqual(operation, "updateTodaysPlaytimeLimit")
        self.assertEqual(variables["familyMemberId"], "selected")
        self.assertTrue(self.lock.get().exists)
        self.writes.append(variables["playtimeDurationChange"])
        if self.mode != "unconfirmed":
            self.limit = self.writes[-1]
        if self.mode == "timeout":
            raise TimeoutError
        return {operation: {"success": True}}

    async def run_once(self):
        return await deliver(self.db, self.slot, self.binding, self.client)

    async def test_listener_delivers_on_approval(self):
        self.slot.update({"status": "pending"})
        ready = asyncio.Event()
        self.enterContext(patch("worker.save_session", side_effect=lambda _: ready.set()))
        task = asyncio.create_task(watch(self.db, self.slot, self.binding, self.client))
        try:
            async with asyncio.timeout(15):
                await ready.wait()
                self.assertFalse(self.writes)
                self.slot.update({"status": "approved"})
                while self.slot.get().get("status") != "delivered":
                    await asyncio.sleep(0.1)
                self.assertEqual(self.writes, ["PT1H"])
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

    async def test_success_replay_and_repeat(self):
        self.assertEqual(await self.run_once(), "delivered")
        self.assertFalse(self.lock.get().exists)
        self.assertEqual(self.slot.get().get("status"), "delivered")
        self.assertEqual(await self.run_once(), "idle")
        self.approve()
        self.assertEqual(await self.run_once(), "delivered")
        self.assertEqual(self.writes, ["PT1H", "PT2H"])
        self.assertEqual(self.debit.get().get("stars"), 7)

    async def test_unrelated_and_unpaid(self):
        for changes in ({"status": "pending"}, {"requestedBy": "other"}, {"reviewedBy": "other"}):
            self.approve()
            self.slot.update(changes)
            self.assertEqual(await self.run_once(), "idle")
        self.approve()
        self.debit.update({"rewardId": "popcorn"})
        with self.assertRaises(ValueError):
            await self.run_once()
        self.assertFalse(self.writes)

    async def test_refund_while_reading_psn(self):
        self.mode = "refund"
        self.assertEqual(await self.run_once(), "skipped")
        self.assertFalse(self.writes)

    async def test_timeout_after_write_never_reissues(self):
        self.mode = "timeout"
        with self.assertRaises(TimeoutError):
            await self.run_once()
        self.assertEqual(await self.run_once(), "review")
        self.assertEqual(self.writes, ["PT1H"])
        self.assertEqual(self.slot.get().get("status"), "approved")

    async def test_unconfirmed_write_requires_review(self):
        self.mode = "unconfirmed"
        self.assertEqual(await self.run_once(), "review")
        self.assertEqual(await self.run_once(), "review")
        self.assertEqual(self.writes, ["PT1H"])
