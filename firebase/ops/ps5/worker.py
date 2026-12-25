"""Deliver a single configured Galo Stars prize through PlayStation Family."""

import argparse
import asyncio
import json
import logging
import os
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from getpass import getpass
from pathlib import Path
from zoneinfo import ZoneInfo

from google.cloud import firestore
from psnfamily import OhanaClient, PsnFamilyError, TokenSet

ZONE = ZoneInfo("America/Sao_Paulo")
SESSION = Path.home() / ".config/galo-routine/ps5-session.json"
PROJECT = "galo-routine-spark"
HOUR = 3600
DAY = 24 * HOUR
CONFIRM_READS = 5
CONFIRM_PAUSE = 5


class Problem(Exception):
    """A fixed message that is safe to log. Never include IDs, names or API text."""


@dataclass(frozen=True)
class Binding:
    family: str
    reward: str
    requester: str
    reviewers: frozenset[str]
    account: str

    def __post_init__(self):
        for key in (self.family, self.reward):
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
                raise Problem("Invalid family or reward ID")
        if (not self.requester or not self.reviewers or self.requester in self.reviewers
                or not re.fullmatch(r"[0-9]+", self.account)):
            raise Problem("Check Firebase UIDs and PSN account ID")

    def matches(self, row):
        return (row.get("status") == "approved"
                and row.get("requestedBy") == self.requester
                and row.get("reviewedBy") in self.reviewers)


@firestore.transactional
def claim(tx, slot, binding, request_id, lock, target):
    # Recheck after reading PSN. A parent might have refunded or delivered.
    row = slot.get(transaction=tx).to_dict() or {}
    if not binding.matches(row) or row["requestId"] != request_id:
        return False
    debit = slot.parent.parent.collection("rewardLedger").document(request_id)
    receipt = debit.get(transaction=tx).to_dict() or {}
    if (receipt.get("rewardId") != binding.reward or receipt.get("requestId") != request_id
            or receipt.get("reviewedBy") != row["reviewedBy"]
            or receipt.get("createdAt") != row["reviewedAt"]):
        raise Problem("Approval has no matching debit")
    if lock.get(transaction=tx).exists:
        return False
    tx.create(lock, {"target": target, "createdAt": firestore.SERVER_TIMESTAMP})
    return True


@firestore.transactional
def finish(tx, slot, lock, request_id, target):
    row = slot.get(transaction=tx).to_dict() or {}
    record = lock.get(transaction=tx).to_dict() or {}
    if (row.get("requestId") != request_id or row.get("status") != "approved"
            or record.get("target") != target):
        raise Problem("Request or lock changed during delivery")
    tx.update(slot, {"status": "delivered", "deliveredBy": "ps5-worker",
                     "deliveredAt": firestore.SERVER_TIMESTAMP})
    tx.delete(lock)


def check_day(approved, now):
    today = now.astimezone(ZONE)
    if approved.astimezone(ZONE).date() != today.date():
        raise Problem("Approval is from a previous day. Refund it or deliver it manually")
    if (today + timedelta(minutes=2)).date() != today.date():
        raise Problem("Too close to midnight to deliver. Refund the prize or deliver it manually")


def target_seconds(playtime, approved, now):
    check_day(approved, now)
    if now.astimezone(ZONE).utcoffset() != timedelta(minutes=playtime.utc_offset_minutes):
        raise Problem("Set the child's PlayStation time zone to São Paulo")
    if not playtime.today_limit or not playtime.today_limit.duration:
        raise Problem("Set a daily playtime limit in PlayStation Family")
    if playtime.on_limit_reached != "FORCE_LOGOUT":
        raise Problem("Set When Playtime Ends to Log Out in PlayStation Family")
    base = playtime.today_limit_seconds
    if not 0 <= base <= 23 * HOUR or base % 900:
        raise Problem("Today's limit must be a multiple of 15 minutes, up to 23 hours")
    return base + HOUR


async def child_for(client, binding):
    matches = [c for c in await client.get_children() if c.identity.account_id == binding.account]
    if len(matches) != 1:
        raise Problem("Configured PSN child not found")
    return matches[0]


async def confirmed(client, binding, target):
    """Sony may show the new limit late. Only read here, never write again."""
    for attempt in range(CONFIRM_READS):
        if attempt:
            await asyncio.sleep(CONFIRM_PAUSE)
        try:
            if (await client.get_playtime(binding.account)).today_limit_seconds == target:
                return True
        except PsnFamilyError as exc:
            logging.warning("Could not read back the new limit (%s)", type(exc).__name__)
    return False


async def deliver(db, slot, binding, client):
    row = slot.get().to_dict() or {}
    if row.get("status") != "approved":
        return "idle"
    if not binding.matches(row):
        raise Problem("Approval is from a parent or child not configured for this worker. "
                      "Refund it or deliver it manually")
    request_id = row["requestId"]
    lock = slot.parent.parent.collection("rewardDeliveryLocks").document(request_id)
    if lock.get().exists:
        return "review"
    # Do not contact Sony for an approval that can no longer be delivered.
    check_day(row["reviewedAt"], datetime.now(UTC))
    child = await child_for(client, binding)
    current = await client.get_playtime(binding.account)
    target = target_seconds(current, row["reviewedAt"], datetime.now(UTC))
    if not claim(db.transaction(), slot, binding, request_id, lock, target):
        return "skipped"

    # Never retry an ambiguous write. Even a crash leaves the claim intact.
    target_seconds(current, row["reviewedAt"], datetime.now(UTC))
    if not await client.set_today_limit(child, target):
        return "review"
    if not await confirmed(client, binding, target):
        return "review"
    finish(db.transaction(), slot, lock, request_id, target)
    return "delivered"


def save_session(tokens):
    SESSION.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=SESSION.parent, delete=False) as out:
        json.dump(tokens.to_dict(), out)
    os.replace(out.name, SESSION)


async def check_login(client, binding):
    """Renew the PSN login while idle and report trouble before a prize needs it."""
    await child_for(client, binding)
    if client.tokens and client.tokens.refresh_expires_at - time.time() < 7 * DAY:
        logging.warning("PSN login expires within a week. Stop the service and run login")


async def attempt(client, action):
    try:
        return await action
    except Problem as exc:
        logging.error("%s", exc)
    except Exception as exc:
        # API and database exceptions may contain credentials or family data.
        logging.error("Check PSN login, Firestore access and connection (%s)", type(exc).__name__)
    finally:
        save_session(client.tokens)


async def watch(db, slot, binding, client):
    loop = asyncio.get_running_loop()
    changed = asyncio.Event()
    listener = slot.on_snapshot(lambda *_: loop.call_soon_threadsafe(changed.set))
    logging.info("Watching prize approvals")
    next_login_check = loop.time()
    try:
        while True:
            changed.clear()
            result = await attempt(client, deliver(db, slot, binding, client))
            if result == "review":
                logging.warning("Delivery locked. Check PlayStation Family before resolving.")
            elif result == "delivered":
                logging.info("Confirmed one extra hour and recorded delivery")
            if loop.time() >= next_login_check:
                next_login_check = loop.time() + DAY
                await attempt(client, check_login(client, binding))
            # Also reconcile after a missed notification or a transient read error.
            try:
                await asyncio.wait_for(changed.wait(), 120)
            except TimeoutError:
                pass
    finally:
        listener.unsubscribe()


async def main(command):
    if command == "login":
        async with OhanaClient() as client:
            await client.authenticate(getpass("Family manager NPSSO (hidden): "))
            children = await client.get_children()
            save_session(client.tokens)
            for child in children:
                print(child.identity.online_id, child.identity.account_id)
        return

    if os.getenv("FIRESTORE_EMULATOR_HOST") or os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
        raise SystemExit("Live PSN cannot be used with emulators")
    env = os.environ
    binding = Binding(env["GALO_SPARK_FAMILY_ID"], env["GALO_PS5_REWARD_ID"],
                      env["GALO_PS5_REQUESTER_UID"],
                      frozenset(filter(None, map(str.strip, env["GALO_PS5_REVIEWER_UID"].split(",")))),
                      env["GALO_PS5_ACCOUNT_ID"])
    db = firestore.Client(project=PROJECT)
    family = db.collection("families").document(binding.family)
    slot = family.collection("rewardRequests").document(binding.reward)
    catalog = family.collection("rewardCatalog").document(binding.reward).get().to_dict()
    if not catalog or catalog["archived"]:
        raise SystemExit("Select an active managed prize")
    for uid in (binding.requester, *binding.reviewers):
        member = db.collection("memberships").document(uid).get().to_dict() or {}
        if not member.get("active") or member.get("familyId") != binding.family:
            raise SystemExit("Check the Firebase UIDs and family ID")
    for uid in binding.reviewers:
        reviewer = family.collection("reviewers").document(uid).get().to_dict() or {}
        if not reviewer.get("active"):
            raise SystemExit("A configured parent cannot approve prizes")
    tokens = TokenSet.from_dict(json.loads(SESSION.read_text()))
    async with OhanaClient(tokens=tokens) as client:
        if command == "check":
            try:
                child = await child_for(client, binding)
                current = await client.get_playtime(binding.account)
            finally:
                # Sony may have replaced the refresh token, even if a check fails.
                save_session(client.tokens)
            now = datetime.now(UTC)
            target = target_seconds(current, now, now)
            print(f"{catalog['name']} → {child.identity.online_id}: "
                  f"{(target-HOUR)//60} → {target//60} minutes today (preview only)")
        else:
            await watch(db, slot, binding, client)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("login", "check", "run"))
    try:
        asyncio.run(main(parser.parse_args().command))
    except Problem as exc:
        raise SystemExit(str(exc)) from None
    except Exception as exc:
        raise SystemExit(f"{type(exc).__name__}: check configuration and credentials") from None
