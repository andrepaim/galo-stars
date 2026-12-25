# Grant an hour of PS5 playtime on approval

Run this optional worker on one trusted, always-on computer. It listens for one child's request for one prize approved by a configured parent, using the existing Android and web approval flow. It needs no Firebase plan change. The normal approval spends the stars. The worker only handles delivery.

**An hour means 60 extra minutes of today's allowance.** If the child has 15 minutes left, approval brings that to 75. Playable hours and the weekly schedule stay in effect. Unused time expires at midnight. The grant applies to the child's account across consoles.

[psnfamily](https://pypi.org/project/psnfamily/0.6.0/) uses Sony's unofficial, undocumented API. It may stop working and carries account risk. Keep the family manager session and Firestore credentials private. Anyone with those credentials could change parental controls or family data. Never paste them into chat or commit them.

## Set up once

1. In [PlayStation Family](https://www.playstation.com/en-us/support/account/play-time-controls-playstation/), set the child to São Paulo time, enable playtime restrictions, choose a daily limit and set **When Playtime Ends → Log Out**. Use zero daily minutes if play should require a prize. Allow a sufficient playable window. Avoid changing today's limit manually while a grant runs.
2. In **Área dos pais → Gerenciar prêmios → Catálogo**, create **1 hora de PlayStation** at your chosen price or use an existing prize. Reserve that ID for PS5 time. The worker follows the ID even if renamed.
3. On the trusted host use Python 3.12 and [Application Default Credentials](https://cloud.google.com/docs/authentication/provide-credentials-adc) with Firestore document read and write access to `galo-routine-spark`. Use a dedicated identity. Admin credentials bypass client rules. From the repo root, deploy the updated rules before starting the worker so client refunds and manual delivery cannot race an in-flight grant.

```sh
npm --prefix firebase ci
firebase/node_modules/.bin/firebase deploy --only firestore:rules --project galo-routine-spark
python3.12 -m venv ~/.local/share/galo-ps5
. ~/.local/share/galo-ps5/bin/activate
python -m pip install -r firebase/ops/ps5/requirements.txt
python firebase/ops/ps5/worker.py login
```

4. At the hidden prompt use the family manager's NPSSO from the [Sony session page](https://ca.account.sony.com/api/v1/ssocookie) after signing in to PlayStation. The command lists child online IDs and numeric account IDs. It stores refreshed tokens locally in `~/.config/galo-routine/ps5-session.json` with mode 0600. Keep this file outside backups shared with others.
5. Create `~/.config/galo-routine/ps5.env` with mode 0600. Replace all five placeholders. Find the Google user UIDs under Firebase Authentication. List every parent who approves prizes in `GALO_PS5_REVIEWER_UID`, separated by commas without spaces. An approval from anyone else spends the stars but is not delivered. Open `memberships/{childUid}` in Firestore for the family ID and `families/{familyId}/rewardCatalog` for the prize document ID. Use the numeric account ID from login. For a service account key, also set `GOOGLE_APPLICATION_CREDENTIALS` to its absolute path outside the repository.

```sh
GALO_SPARK_FAMILY_ID=familyId
GALO_PS5_REWARD_ID=prizeDocumentId
GALO_PS5_REQUESTER_UID=childFirebaseUid
GALO_PS5_REVIEWER_UID=parentFirebaseUid
GALO_PS5_ACCOUNT_ID=childNumericPsnAccountId
```

6. Preview the prize, child and limit. Check for an existing approved request first. The worker also handles outstanding approvals from today at startup. Run **one** instance.

```sh
set -a
. ~/.config/galo-routine/ps5.env
set +a
python firebase/ops/ps5/worker.py check
python firebase/ops/ps5/worker.py run
```

For a Linux user service, stop the foreground worker and use the following from a checkout at `~/src/galo-stars`. Ensure the user service stays running when logged out.

```sh
mkdir -p ~/.config/systemd/user
cp firebase/ops/systemd/galo-ps5.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now galo-ps5
journalctl --user -u galo-ps5 -f
```

## Verify and recover

Have the child request the prize, then tap **Aprovar** once. Verify the extra hour in PlayStation Family and refresh **Prêmios** for **Prêmio entregue**. No extra tap is needed. Another approved request adds another hour.

* If delivery stalls, check the service log. Before a write the worker checks the matching debit and rechecks the approval in a transaction. It retries read failures every two minutes. It skips previous days and the last two minutes before midnight in São Paulo. The log names the setting to fix.
* The worker renews and checks the PSN login once a day, and warns during the last week before it expires. Stop the service and rerun `login` and `check` if that happens.
* An approval from a previous day, too close to midnight or from a parent who is not configured is never delivered. The stars stay spent and the log repeats the reason until you tap **Estornar pedido** or deliver manually and mark delivered. The worker can keep running for this, because no lock exists.
* If the worker reports a locked delivery, **stop the service**. Find the current `requestId` under `families/{familyId}/rewardRequests/{rewardId}`. The corresponding `families/{familyId}/rewardDeliveryLocks/{requestId}` contains the intended total daily limit in seconds and the attempt time. After a write the worker reads the limit up to five times, since Sony may update it late. It leaves this lock after a timeout, crash or unconfirmed result to prevent a second grant. Check Sony's actual limit and usage for that day before acting. Leave the lock in place while uncertain.
* Once resolved, with the worker still stopped, delete only that lock in the Firestore console. If granted, tap **Marcar como entregue**. Otherwise use **Estornar pedido** to return the stars or deliver manually and mark delivered. Confirm the request is closed before restarting. Stop the service during household restores and reconcile pending deliveries before restarting.

Run the tests from the repo root with dependencies installed and the virtual environment active. They use a simulated PSN transport and a local Firestore emulator.

```sh
firebase/node_modules/.bin/firebase emulators:exec --only firestore --project demo-galo-spark 'cd firebase/ops/ps5 && python -m unittest -v'
```
