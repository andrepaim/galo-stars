"""Uses the Firestore emulator and a simulated PS Family transport only."""

import asyncio
import json
import os
import tempfile
import time
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from google.cloud import firestore
from psnfamily import OhanaClient, Playtime, PlaytimeLimit, PsnFamilyTimeoutError, TokenSet

from worker import Binding, Problem, check_login, deliver, main, target_seconds, watch

NOW = datetime(2026, 5, 3, 16, tzinfo=UTC)


class LimitsTest(unittest.TestCase):
    def test_day_and_logout_guards(self):
        limit = Playtime(utc_offset_minutes=-180, on_limit_reached="FORCE_LOGOUT")
        with self.assertRaises(Problem):
            target_seconds(limit, NOW, NOW)
        limit.limits = [PlaytimeLimit(duration="P0D")]
        self.assertEqual(target_seconds(limit, NOW, NOW), 3600)
        for now in (NOW + timedelta(days=1), NOW + timedelta(hours=10, minutes=59)):
            with self.assertRaises(Problem):
                target_seconds(limit, NOW, now)
        limit.on_limit_reached = "NOTIFY_ONLY"
        with self.assertRaises(Problem):
            target_seconds(limit, NOW, NOW)


@unittest.skipUnless(os.getenv("FIRESTORE_EMULATOR_HOST"), "Requires local Firestore emulator")
class DeliveryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.db = firestore.Client(project="demo-galo-spark")
        self.addCleanup(self.db.close)
        self.binding = Binding(str(uuid4()), "ps5", "child",
                               frozenset({"parent", "parent2"}), "123")
        self.family = self.db.collection("families").document(self.binding.family)
        self.slot = self.family.collection("rewardRequests").document("ps5")
        self.client = await self.enterAsyncContext(OhanaClient())
        self.client.execute = self.transport
        self.limit = "P0D"
        self.writes = []
        self.mode = "normal"
        self.reads = 0
        self.calls = []
        self.enterContext(patch("worker.CONFIRM_PAUSE", 0))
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
        self.calls.append(operation)
        if operation == "ohanaGetFamilyMembers":
            return {"familyMembers": [
                {"id": "other", "identity": {"familyRole": "CHILD", "accountId": "321"}},
                {"id": "selected", "identity": {"familyRole": "CHILD", "accountId": "123"}},
            ]}
        if operation == "ohanaGetPlaytimeLimitData":
            self.assertEqual(variables["accountId"], "123")
            if self.mode == "refund":
                self.slot.update({"status": "refunded"})
            if self.writes and self.mode in ("late", "flaky"):
                self.reads += 1
                if self.reads == 3:
                    self.limit = self.writes[-1]
                elif self.mode == "flaky" and self.reads < 3:
                    raise PsnFamilyTimeoutError("private detail")
            return {"familyMember": {"playtime": {
                "timezone": {"utcOffsetInMinutes": -180},
                "limitSettings": {"onLimitReached": "FORCE_LOGOUT",
                                  "limits": [{"recurrence": "ONCE", "duration": self.limit}]},
            }}}
        self.assertEqual(operation, "updateTodaysPlaytimeLimit")
        self.assertEqual(variables["familyMemberId"], "selected")
        self.assertTrue(self.lock.get().exists)
        self.writes.append(variables["playtimeDurationChange"])
        if self.mode not in ("unconfirmed", "late", "flaky"):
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
        self.slot.update({"status": "pending"})
        self.assertEqual(await self.run_once(), "idle")
        for changes in ({"requestedBy": "other"}, {"reviewedBy": "other"}):
            self.approve()
            self.slot.update(changes)
            with self.assertRaisesRegex(Problem, "not configured"):
                await self.run_once()
        self.assertFalse(self.calls)
        self.approve()
        self.debit.update({"rewardId": "popcorn"})
        with self.assertRaises(Problem):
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
        self.assertEqual(self.calls.count("ohanaGetPlaytimeLimitData"), 6)

    async def test_late_or_interrupted_confirmation(self):
        for mode in ("late", "flaky"):
            with self.subTest(mode):
                self.approve()
                self.mode, self.limit, self.reads, self.writes = mode, "P0D", 0, []
                self.assertEqual(await self.run_once(), "delivered")
                self.assertEqual(self.writes, ["PT1H"])
                self.assertFalse(self.lock.get().exists)

    async def test_any_configured_parent(self):
        self.slot.update({"reviewedBy": "parent2"})
        with self.assertRaisesRegex(Problem, "no matching debit"):
            await self.run_once()
        self.debit.update({"reviewedBy": "parent2"})
        self.assertEqual(await self.run_once(), "delivered")

    async def test_expired_approval_never_contacts_sony(self):
        for approved, now, message in (
            (NOW - timedelta(days=1), NOW, "previous day"),
            (NOW, NOW + timedelta(hours=10, minutes=59), "midnight"),
        ):
            self.slot.update({"reviewedAt": approved})
            with patch("worker.datetime") as clock, self.assertRaisesRegex(Problem, message):
                clock.now.return_value = now
                await self.run_once()
        self.assertFalse(self.calls)

    async def watch_once(self):
        saved = asyncio.Event()
        with patch("worker.save_session", side_effect=lambda _: saved.set()), self.assertLogs() as logs:
            task = asyncio.create_task(watch(self.db, self.slot, self.binding, self.client))
            try:
                async with asyncio.timeout(15):
                    await saved.wait()
                    while "ohanaGetFamilyMembers" not in self.calls:
                        await asyncio.sleep(0.05)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
        return "\n".join(logs.output)

    async def test_log_names_the_problem(self):
        self.slot.update({"reviewedAt": NOW - timedelta(days=1)})
        self.assertIn("previous day", await self.watch_once())

    async def test_log_hides_api_text(self):
        async def fail(operation, variables=None):
            self.calls.append(operation)
            raise PsnFamilyTimeoutError("private detail")
        self.client.execute = fail
        output = await self.watch_once()
        self.assertIn("PsnFamilyTimeoutError", output)
        self.assertNotIn("private detail", output)

    async def test_idle_login_check(self):
        self.slot.update({"status": "pending"})
        await self.watch_once()
        self.assertEqual(set(self.calls), {"ohanaGetFamilyMembers"})
        for days, warns in ((3, True), (30, False)):
            expiry = time.time() + days * 86400
            self.client._auth._tokens = TokenSet("a", "r", expiry, expiry)
            with self.subTest(days):
                if warns:
                    with self.assertLogs(level="WARNING"):
                        await check_login(self.client, self.binding)
                else:
                    with self.assertNoLogs(level="WARNING"):
                        await check_login(self.client, self.binding)

    async def test_check_keeps_renewed_login_when_settings_fail(self):
        self.family.collection("rewardCatalog").document("ps5").set({"name": "PS5", "archived": False})
        child, parent = str(uuid4()), str(uuid4())
        for uid in (child, parent):
            self.db.collection("memberships").document(uid).set({"active": True, "familyId": self.binding.family})
        self.family.collection("reviewers").document(parent).set({"active": True})
        session = Path(self.enterContext(tempfile.TemporaryDirectory())) / "session.json"
        session.write_text(json.dumps(TokenSet("old", "old", 0, 0).to_dict()))
        self.limit = ""

        async def renew(operation, variables=None):
            self.client._auth._tokens = TokenSet("new", "new", 0, 0)
            return await self.transport(operation, variables)
        self.client.execute = renew
        settings = {"GALO_SPARK_FAMILY_ID": self.binding.family, "GALO_PS5_REWARD_ID": "ps5",
                    "GALO_PS5_REQUESTER_UID": child, "GALO_PS5_REVIEWER_UID": f"{parent}, ",
                    "GALO_PS5_ACCOUNT_ID": "123"}
        with (patch("worker.SESSION", session), patch("worker.OhanaClient", return_value=self.client),
              patch("worker.firestore.Client", return_value=self.db),
              patch.dict(os.environ, settings, clear=True),
              self.assertRaisesRegex(Problem, "daily playtime limit")):
            await main("check")
        self.assertEqual(json.loads(session.read_text())["refresh_token"], "new")
