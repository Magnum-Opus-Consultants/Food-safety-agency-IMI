# IMI Platform: build log

Commands that were run and what came back. No secrets (the database password is never printed or written here).
Machine: the Mac, 12 Nov 2026. Agent: IMI back-end build agent. Scope: **item 1 of 17** only.
**Codex has NOT reviewed this. Items 2 to 17 are NOT started.**

## 0. Before anything (read-only checks)

| Check | Result |
|---|---|
| Node / npm / git | v24.19.0 / 11.17.0 / 2.54.0 (Apple Git-157) |
| Port 5432 (Meat Factor X's server) before | pid 1149, started Thu Nov 12 05:58:59 2026, `postmaster.pid` dated Nov 12 05:59:03 2026, data folder `~/Library/Application Support/Postgres/var-18` |
| Port 5434, port 3470 | nothing listening (free) |
| `~/imi-dev`, `~/imi-platform` | did not exist |
| npm registry | `npm view pg@8.23.0 version` = 8.23.0 (latest is 8.23.1; 8.23.0 chosen: the same version Meat Factor X's API uses) |
| Global git identity | none set; each repository got its own local identity ("IMI build agent (Mac)") |

## 1. Commands, in order

1. Master: `mkdir IMI/Platform; git init -b main; git config receive.denyCurrentBranch updateInstead`; first commit = `.gitignore` only (616de7c).
2. Working copy: `git clone IMI/Platform ~/imi-platform`.
3. Commit 0af6cc9: README, tasks.md, .npmrc, .gitattributes, .env.example, package.json, scripts/push-to-master.sh, run-node.sh, test/gitignore.test.js, test/push-script.test.js.
   - First run: one failure that was a mistake in my test (the pattern `node_modules/` matches a folder, and the bare name was not one); test fixed, 11 of 11 pass.
   - Broken-code proofs: .env lines removed from .gitignore => gitignore test fails; master-clean check removed from the push script => the "changed master" test fails. Restored.
4. Commit 6356dd3: `npm install --save-exact --ignore-scripts pg@8.23.0` => "added 14 packages ... found 0 vulnerabilities". Only direct dependency: pg 8.23.0; its 13 sub-libraries are pinned in package-lock.json. node_modules is 832 KB and stays out of git.
5. Commit 54b8ba8: `sh scripts/db-create.sh` => initdb (PostgreSQL 18.6, Postgres.app programs), listening on 127.0.0.1:5434 only, database imi_dev, role imi_dev (not a superuser, cannot create databases or roles), password written only to `~/imi-dev/.env` (mode 600; folder mode 700). Checked: wrong password refused (28P01); the Mac user over the network refused ("no pg_hba.conf entry"); `db-create.sh` run a second time refused and changed nothing; `db-stop.sh` / `db-start.sh` / `db-status.sh` cycle worked; no launchd job, login item or schedule was created (`ls ~/Library/LaunchAgents | grep -ci imi` = 0).
   - test/hba.test.js first run: 2 failures that were my test being too strict (it rejected `all` as the database on the Mac user's private-socket line); loosened for that line only, 5 of 5 pass. Broken-code proofs: a trust line, `listen_addresses='*'`, host line widened to 0.0.0.0/0 => each caught.
6. Commit afcb6f7: migration runner, migrations/0001_schema_migrations.sql, src/config.js, src/db.js, scripts/migrate.js, tests. `npm run migrate` on imi_dev: "applied 0001_schema_migrations.sql"; run again: "0 applied now, 1 migration files in total".
   - One correction made while writing: the check for BEGIN/COMMIT inside migration files would have refused the `END;` lines inside later trigger functions; narrowed to real statements ending in `;` and a test added for a function body.
   - Broken-code proofs: checksum comparison off, rollback removed, lock removed, file-name check removed => each caught by a test. No scratch schemas left behind in imi_dev (checked: 0).
7. Commit e7fcf70: the /healthz test was written first. **First run, before `src/server.js` existed:**
   ```
   Error [ERR_MODULE_NOT_FOUND]: Cannot find module '/Users/aaalouisvisagie/imi-platform/src/server.js' imported from /Users/aaalouisvisagie/imi-platform/test/healthz.test.js
   ✖ test/healthz.test.js     ℹ tests 1   ℹ pass 0   ℹ fail 1
   ```
   After writing `src/server.js` and `src/index.js`: 6 of 6 pass. Broken-code proofs: healthz that never asks the database, and a server listening on 0.0.0.0 => caught.
   Hands-on: `npm start`, `curl http://127.0.0.1:3470/healthz` => `200 {"ok":true,"db":true,"version":"0.1.0",...}`; `sh scripts/db-stop.sh`, same curl => `503 {"ok":false,"db":false,...}`; `sh scripts/db-start.sh`, same curl => 200 again. Listening socket: 127.0.0.1:3470 only.
8. Whole suite `npm test`: **35 tests, 35 pass, 0 fail, 0 skipped** (gitignore 5, push script 6, hba 5, config 6, migrate 7, healthz 6).

## 2. Port 5432 (Meat Factor X) after everything

pid 1149, started Thu Nov 12 05:58:59 2026, `postmaster.pid` still dated Nov 12 05:59:03 2026, still on `-p 5432`: **unchanged**. It was never connected to, stopped or restarted. (Only `lsof`, `ps` and `stat` were used on it.)

## 3. Things that do not match the design, or that the design left open

- The design says "initdb, pg_ctl, psql, pg_isready" and a role `imi_dev`; as asked, only the one role `imi_dev` exists. The later roles (for example `imi_app`, section 6 and test suite 2 of the design) are not made yet (item 2 onwards).
- Postgres.app's `postgres` programs are used directly; Postgres.app itself is not involved and will not start or show this cluster. The Mac user logs in to it only through the private socket folder `~/imi-dev/run`.
- The `pg` library brings 13 small sub-libraries; "the only dependency" is true for what is listed in package.json, not for what npm installs.
- The Mac's own user is the database superuser of the new cluster (peer login on the private socket, no password); this never works over the network.
- Locale: `en_US.UTF-8` (sorting follows the Mac's rules); the design did not say. A different server (Data Keepers) may sort differently; to be settled with the deployment gate.
- Port 3470 for the program's web address is my choice (free on this Mac); set in `~/imi-dev/.env`.
- Not checked: that the new cluster survives a Mac restart as intended (it should NOT restart by itself; after a restart run `sh scripts/db-start.sh`).

## 12 Nov 2026 (Mac): item 1 redone in Django (Louis chose Next.js + Django + PostgreSQL)

- Tagged the Node version `node-item1-4d0cfbe`; moved it with `git mv` to `_archive-node-item1/` (nothing deleted).
- Python 3.14.7 environment `.venv` (ignored by git). Exact versions: Django 5.2.19 (long-term support), djangorestframework 3.18.3, psycopg 3.3.9.
- Tests written first; first run failed (`No module named imi.envconfig`). After the code: 3 faults found by the tests and fixed
  (`timezone.utc` no longer exists in Django 5.2; the optional web-address setting was wrongly tested as required; the test database
  could not be made, see next line).
- Database access: the dev role `imi_dev` got CREATEDB (own cluster, port 5434 only), and its one host line now allows the databases
  `imi_dev`, `test_imi_dev` and `postgres` (Django makes and drops its throw-away test copy through the maintenance database).
  Template, live file (backup `pg_hba.conf.bak-20261112`) and `tests-repo/hba.test.js` changed together. Port 5432 untouched.
- Result: `run-django.sh test --noinput` 15 tests OK; `node --test tests-repo/*.test.js` hba 5/5, gitignore 5/5 (push-script not rerun yet);
  real server run once on 127.0.0.1:3470: GET /api/healthz 200 with db true; POST 405; unknown route 404; server stopped.
- NOT done: Codex review (nothing ticked), Next.js skeleton (1b), the design update for Django (see Research/_backend-12nov/04).

## 12 Nov 2026 (Mac): item 1b, the Next.js skeleton

- `frontend/`: Next.js 16.4.6, React 19.3.1 (exact pins, `npm audit` via install: 0 vulnerabilities reported). One page; `next.config.mjs` rewrites `/api/*` to Django.
- `tests-browser/test_health_page.py` (real Chromium, Python Playwright): 8 of 8 checks pass: page says "Server: working. Database: working.", shows version 0.2.0,
  title, `/api/healthz` through the front end 200, no powered-by header, and with Django stopped the page says "Server: not reachable.". Both servers it started were stopped (nothing left listening on 3471 or 3481).
- Not done: Codex review; the front end has no sign-in, no offline store, no real screens (items 6, 10, 11).

## 12 Nov 2026 (Mac): item 2, set-up tables and the invented seed tool

- New Django app `people`: abattoir, slaughter line, role, role permission, person (linked to Django's auth user for the password hash), assignment, device, login session (token hashes only). Database CHECKs: chiller count 1 to 20, species group, scope type, assignment date range; login name unique ignoring capitals.
- Data migration: the slice 1 roles and permission table (design section 6; PEO, NEO, industry, abattoir manager have NO rows).
- `seed_invented`: 3 invented abattoirs (B shaped like the pilot pig line, 11 chillers), 10 invented people; refuses if any row is not marked invented; password from `IMI_SEED_PASSWORD` (16+ characters, never printed) or random and printed once. Running it twice changes nothing.
- Migration fingerprints (note 04): `backend/migration-fingerprints.json` + `migration_fingerprints --add-new` + a test.
- Tests written first; first run: 2 import errors (no `people`, no `core.management`). After the code: `run-django.sh test --noinput` **42 tests OK** (15 old + 24 people + 3 fingerprints).
- Broken-code proofs: invented-guard switched off, "switched-off person" check removed, a migration file edited => **5 tests fail**; restored.
- For real: `migrate` on imi_dev applied people 0001 and 0002; `seed_invented` with a random password generated in the shell and never shown: "3 abattoirs, 10 people (10 new)"; second run "0 new; passwords unchanged".
- Deviations: `IMI/Research/_backend-12nov/05-build-deviations.md` section "Item 2".

## 12 Nov 2026 (Mac): item 3, forms as data

- New app `formdefs`: form definition, form version, form item; `form_load` / `form_copy` / `form_publish`; `GET /api/v1/forms/<code>/versions/<n>` and `/current` (signed in only; drafts are 404; a published version is sent as `immutable`).
- **Red meat Morning version 1 = PLACEHOLDER content from the three-part phone demo** (`backend/formdefs/data/RM-MORNING-v1.json`, marked `placeholder: true`). McAuley's real red meat form has not arrived; when it does it becomes version 2 by data only.
- Freeze trigger (migration 0002, SQL): items of a published or retired version cannot be inserted, changed or deleted; a published version may only become retired; TRUNCATE refused.
- Tests first: first run failed (no `formdefs` module). After the code: **64 Django tests OK** (22 new).
- Broken-code proofs: freeze triggers removed, content check in the loader removed => 5 failures; one test found WEAK in that proof (its raw INSERT failed on a missing column, not on the freeze): fixed to supply every column and to check the error text; re-proved: 3 failures with the item trigger removed. Restored.
- For real: `migrate` (2 migrations), `form_load formdefs/data/RM-MORNING-v1.json --publish` => "published (PLACEHOLDER content), 16 items"; again => same version, nothing new. Server on 127.0.0.1:3470: `/api/healthz` 200, `/api/v1/forms/RM-MORNING/versions/1` without sign-in 403. Server stopped (nothing on 3470).

## 12 Nov 2026 (Mac): item 4, the rules module (R1 to R8, R12, R14)

- Extracted the 173 call sites of phone-test sections 2, 3, 4, 6, 11a, 11c, 11d, 12a, 12b, 12c, 12f (matches design 03's per-section counts exactly) and classified each: **128 server rule twins, 36 phone-screen only, 9 later slices** (`backend/rules/twins.json`).
- `shared/rules-vectors.json`: hand-written expectations from the phone checks (35 parse cases, 4 limit blocks with 28 cases, 8 lots, 24 whole days, 4 out-of-date cases, 5 production cases) + an agreement block (the server's fingerprint of each day, made by `backend/rules/make_agreement.py`).
- `backend/rules/morning.py` (server, Decimal and text only, no floats) and `frontend/lib/rules/morning.mjs` (phone port). Both pass the same vectors; the phone's fingerprints equal the server's byte for byte.
- Tests first: the rules tests failed with no module (ImportError). One real fault found by the vectors in the phone port: its comparison reused the 4-decimal reading parser and could not compare `7.00001` (Python's Decimal can); fixed.
- Results: Django **80 tests OK**; repository tests **25 pass** (8 + 1 new phone-rule tests). `core/tests/test_twin_coverage.py`: every item-4 rule twin (38) is named by a server test.
- Broken-code proofs: `<=` made `<`, the R8 reasons rule off, the 4-decimal cap off, the R2 Fresh/Frozen rule off => Python **8 failures**; JS `<=` made `<` => **3 failures**. Restored.
- Not run for real on a server: item 4 is pure functions with no route (it is used by items 5, 7, 8 and 11).
- Question 1 for Louis written into note 05 (ante-mortem problems and "MAY").

## 12 Nov 2026 (Mac): item 5, the ledger and POST /sync

- New app `ledger`: day record (UUIDv5 of abattoir, date, shift), message receipt, ledger event (the chain), entry, reading (plain `numeric`). Migration 0002 (SQL): R1 CHECK on readings, append-only triggers (UPDATE, DELETE, TRUNCATE refused) on all five tables, the chain trigger and `imi_verify_chain()`.
- `POST /api/v1/sync` with `day.open` and `entry.set`; `GET /api/v1/records/<id>/state`. One transaction per message under a per-record lock; the same message twice returns the stored answer.
- Tests first (ImportError without the models). Faults the tests found while building: (1) the server's "rule version" label was longer than its column, so every judged reading was refused by the database; (2) a malformed call from an unregistered phone answered 403 instead of 422 (shape is now checked first); (3) the sync relied on foreign keys being checked at COMMIT without saying so: one test's `SET CONSTRAINTS ALL IMMEDIATE` survived into the next test and every entry was then refused. The sync now sets `SET CONSTRAINTS ALL DEFERRED` itself for each message; (4) two test-side faults (a helper that fetched rows from a statement with none; tests that needed pending checks fired before ALTER/TRUNCATE).
- Result: **Django 112 tests OK** (32 ledger). 200 messages sent twice in random order in batches of 20: exactly 200 entries, 200 receipts, chain numbers 1 to 200.
- Broken-code proofs: scope check off, R1 CHECK off, append-only trigger on entries off => 4 tests fail. Duplicate lookup alone off => tests still pass (the unique key and its re-read catch it: defence in depth); both off => 3 idempotency tests fail. Restored.
- For real: migrate on imi_dev (2 migrations; the 7 `imi_*` functions present). Server on 127.0.0.1:3470: healthz 200, sync and state without sign-in 403. Stopped (nothing on 3470).

## 12 Nov 2026 (Mac): item 6, sign-in, sessions, deny by default, scope filter

- `core/access.py`: every API route declares `required_permission`; the default REST permission `RouteRequires` needs an active person whose current role carries it; a route without one is a start-up error (system check `imi.E001`). Open doors: healthz, login, csrf.
- `people/auth.py`: phone bearer token (256-bit, only SHA-256 stored, 30 days sliding, tied to a device; revoking the device cuts it off); web session cookie (HttpOnly, SameSite=Strict, 8 h, 30 min idle). 5 wrong tries in 15 minutes => 429. Routes: `auth/login`, `auth/logout`, `auth/me`, `auth/csrf`, `setup` (scope-filtered). Sign-in answers 503 unless `IMI_ENV=development` and every row is invented.
- Tests first (ImportError). Fault found while building: a circular import (the permission module loaded REST framework's views at start); fixed by a lazy import. Two earlier tests changed ON PURPOSE: the form-route tests signed in as a bare user with no role (now correctly 403; they now use an inspector, and a new test proves the bare user is refused); the item-1 test pinned the old default permission.
- Result: **Django 137 tests OK**. Broken-code proofs: permission check always yes, start-up check off, token expiry off, slow-down off => 5 tests fail. Restored.
- For real (password generated inside one shell, never printed; `IMI_ENV=development` typed for that run): login 200 (token 43 characters), setup 200 [INV-A] form v1, sync: day opened, sterilizer 81,5 judged OUT against 82, resend = duplicate, logout 200, after logout 401. Server stopped (nothing on 3470).

## 12 Nov 2026 (Mac): item 7, decision, resolution, non-conformance, line hold and release (R7 to R11, R15)

- Tables (append-only, chained): decision, decision resolution, non-conformance, line hold (made by a trigger on a Critical only), line release. Migration 0004 (SQL): R8 CHECK, R9/R10 decision guard, R11 resolution guard (latest NOT only, once, not while held, server time), R15 CHECKs, hold maker, release guard.
- Message types `decision.record`, `resolution.record`, `nc.raise`, `line.release`; record state now has the decision, out-of-date flag (R12), instruction flag, open holds, Morning state, non-conformances; `GET /records/<id>/morning-report` (409 when out of date or no decision).
- The critical-item rule (a failed Critical item blocks MAY) added to BOTH rule sets, proved with a test-only form (Python and JS).
- Tests first (ImportError). Result: **Django 168 OK**, repository tests **26 pass**. Twin coverage: all 56 item-7 phone twins are named by server tests (plus item 4's 38).
- Broken-code proofs: decision guard trigger, hold maker trigger and R8 CHECK removed => **16 tests fail**. Restored.
- For real (`scripts/smoke_api.py`, new): over HTTP: day opened, whole morning accepted (0 refused), NOT, Critical NC `261112-SF-001`, MAY refused `line_held`, release, MAY refused `needs_resolution`, resolution, MAY accepted, report 200 with 1 earlier decision in its history. Server stopped.

## 12 Nov 2026 (Mac): item 8, the Production lock and the probe kind (R13, R14)

- `ledger/production.py`: 13 probe keys (every kind of Production capture on the phone). Program: refused with `instruction_active` while the latest decision is NOT; accepted with `no_decision` before any decision; `decision_out_of_date` under a stale MAY. Database: trigger `guard_entry` (migration 0005) refuses a production entry under NOT (IMI12).
- Tests first (no module). **Django 178 OK**; all 27 item-8 phone twins named (twin coverage now items 4, 7, 8 = 121 of 128). Includes "no message type unlocks Production" (every known type sent with unlock-shaped payloads) and a source scan for hatch-like code paths.
- Broken-code proofs: program check off alone => 0 failures (the database trigger still refuses and its error maps to `instruction_active`: defence in depth); trigger off alone => 1 failure (the direct-SQL test); both off => 17 failures. Restored.
- For real (smoke over HTTP): Production before any decision accepted with `no_decision`; under the instruction `rejected instruction_active`; after resolution and MAY accepted with no warning. Server stopped.

## 12 Nov 2026 (Mac): item 9, alerts and the mail helper (R16)

- New app `alerts`: alert, recipient rule, delivery, delivery attempt, acknowledgement, mailer heartbeat. Migration 0002 (SQL): alert makers on a NOT decision, a Critical non-conformance and a suspected/confirmed notifiable answer (one per record and disease; later answers JOIN it with no deliveries), the "never back to none" guard (IMI15), append-only guards, the delivery-columns-only guard, and ONE recipient: `alerts@imi-dev.invalid`.
- `alerts/mailer.py` + `run_mailer` (`--once`, or a pass every 10 s by hand; no schedule): FOR UPDATE SKIP LOCKED, retries 1/2/4/8 then 8 minutes, gives up after 20, every attempt written down. Lock 1: refuses any mail backend except Django's in-memory/file one. Lock 2: refuses addresses not ending in `.invalid`. Settings: file backend into `~/imi-dev/mail-catcher`. `GET /api/readyz` (open; database + heartbeat under 2 minutes).
- Tests first (no module). **Django 195 OK**. Twin coverage: **all 128 server rule twins named** (items 4, 7, 8, 9). 20 alerts handled in one pass, 20 of 20 in the test outbox, all to `.invalid`.
- Broken-code proofs: dev guard off, backend guard off, the join rule off, the never-back-to-none trigger off => 4 tests fail. Restored.
- For real: smoke walk made 2 alerts (NOT, Critical); `run_mailer --once` => "2 deliveries handled"; 2 files in `~/imi-dev/mail-catcher`, both `To: alerts@imi-dev.invalid`; `/api/readyz` 503 before the pass, 200 after. **No mail was sent to anyone.** Server stopped.
- Question 2 for Louis in note 05 (one e-mail or two when a suspected disease is confirmed).

## 12 Nov 2026 (Mac): item 10, the manager page (read-only parts)

- Routes: `GET /manager/today` (record.read, scope-filtered, Morning state, who decided and when), `GET /manager/alerts` (alert.read), `POST /manager/alerts/<id>/ack` (alert.ack, once per person, in scope), `GET /records/<id>/ledger` (ledger.read, every line plus `imi_verify_chain`).
- Next.js `/manager`: sign-in (web session + CSRF), today's table, alerts with "I have seen this", ledger view, refresh every 30 s. Content policy on the built pages. `tests-browser/harness.py` (shared): starts and stops Django 3471 + Next 3481, resets the invented people's password to a random one held only in memory.
- Tests first: the route tests failed (11: 5 failures, 6 errors) before the routes. After: **Django 206 OK**. Browser test `tests-browser/test_manager_page.py`: first run stopped on the page's own content policy (Playwright's text-evaluated wait counts as eval: the policy works); the wait was changed to a locator. Then **21 of 21 pass** (incl. ARM has no acknowledge button, other province sees nothing, no request outside the server, both servers stopped).
- Broken-code proof: trusted origins emptied => "I have seen this" is refused and the browser test fails. Restored. The wrong-password check now uses a non-existent login so repeated runs never slow rm1 down.

## 12 Nov 2026 (Mac): item 11, the phone page

- `frontend/lib/phone/`: `ids.mjs` (the day number, UUIDv5, equal to Python's), `outbox.mjs` (order, urgent first but never ahead of the record's own messages, at most 20 per call, results, retry waits 2/4/8/16/32/60 s, status lines), `store.js` (IndexedDB), `pin.js` (PBKDF2, phone only). `public/sw.js`: keeps `/phone` and its files so the page opens with no signal; never touches `/api`. `app/phone/page.js` + `screens.js`: sign-in, PIN, open the day, Morning (pre-op, ante-mortem, result with decision, resolution, line release), Production (instruction or warning; test count), Raise non-conformance; status lines, red NOT SENT, needs-attention list.
- Server change: `line.release` also accepts `nc_message_id` (an offline phone does not know the hold number); test first (failed), then the change. **Django 207 OK.**
- Node tests first: `tests-repo/phone-outbox.test.js` failed (no module). One expected value I had written by hand for the day number was WRONG; replaced by Python's own `uuid.uuid5` output. One wording fixed to the design's sentence. Result: repository tests **36 pass**.
- Real browser (`tests-browser/test_phone_page.py`, 360 x 800, touch, Africa/Johannesburg): first run found a REAL fault: answers were changed inside the same day object, so the Result screen's rule check never saw them (everything "missing"). Fixed (a new day object on every change). Then **41 of 41 pass**: offline NOT shows "NOT SENT: phone the regional manager now."; reload with NO signal opens the page (service worker) and nothing is lost; signal back => "Received by FSA at hh:mm"; Production locked with the instruction word for word; Critical, release, resolution, MAY; the server's state agrees (decided MAY, not out of date); 5 wrong PINs => sign in again, outbox kept; only listed keys stored; nothing asked outside the server; both servers stopped.
- Broken-code proof: service worker registration removed => the offline reload fails (`ERR_INTERNET_DISCONNECTED`). Restored and re-run green.
- Not done in item 11: the 44 px check ran on the Production screen only (the full walk in item 15 checks every screen); real Android phones not tested.

## 12 Nov 2026 (Mac): item 12, sync hardening

- Django tests first (`test_sync_hardening.py`, 6): a phone clock 3 h behind is corrected and flagged; within 5 minutes trusted; a future entry flagged; ledger order = arrival order; the South African date at 23:59:20 and 00:00:20; 503 + Retry-After when the database is unreachable. First run: 1 error (503 not built) and 1 REAL inconsistency (a 4-minute-fast clock was "trusted" but its entry flagged "future" by a 1-minute rule); both fixed. **Django 213 OK.**
- `tests-browser/test_dropped_connection.py`: a proxy cuts before the server, after the server stored it, and mid-body; then the phone page is cut before and after. First run: my test asked the server too early in part 2 (fixed the wait). Then **20 of 20 pass**: every case gives exactly ONE ledger line per message, chain intact, duplicate only where the first one was stored, the phone's outbox recovers by itself; the proxy and both servers stopped.
- Node: 200 messages made offline, 40 % of answers lost at random, sent until done: 200 stored once, nothing lost; urgent never ahead of its own record. Repository tests **38 pass**.

## 12 Nov 2026 (Mac): item 13, first change wins and the settle buttons

- Tables: conflict case, conflict settlement (chained), history entry; all append-only. A database trigger lets only a person whose current role carries `conflict.settle` for that abattoir settle (IMI17).
- Program: an `entry.set` whose `base_chain_seq` is older than the item's latest change by ANOTHER person is stored HELD and opens a case; a person's own changes never conflict. `GET /manager/conflicts`, `POST /manager/conflicts/<id>/settle` (apply_held writes a new entry + history; keep_current writes history). The phone now sends the last ledger number it saw. Manager page: the two buttons with a note.
- Tests first (ImportError). **Django 223 OK** (11 conflict tests). Broken-code proofs: "another person" condition off, settle guard off => 2 tests fail. Restored.
- Browser: `tests-browser/test_conflict_settle.py` **14 of 14** (two inspectors, two held changes, RM applies one and keeps the other on the page, ARM has no settle section, chain still fits). Regression re-runs: phone 41/41, manager 21/21.

## 12 Nov 2026 (Mac): item 14, Morning close, corrections, history, notification (R18)

- Tables: morning close (signature PNG + fingerprint), correction request, correction outcome, notification; append-only; close, request and outcome chained. Migration 0009: a closed Morning refuses Morning entries (unless via an APPROVED correction of that item) and new decisions/resolutions (IMI13); a correction outcome is refused for the requester and for anyone without `correction.decide` in scope (IMI17).
- `entry.set`'s validation moved into `build_entry` so a correction is checked and stored exactly like an answer. Messages `morning.close`, `correction.request`; routes `GET /manager/corrections`, `POST .../approve`, `.../reject`, `GET /me/notifications`; the ledger view shows the history.
- Phone: "Close the Morning" with a finger signature, closed view, correction request form, notification lines. Manager page: correction list with Approve / Reject (no buttons on your own request).
- Tests first (ImportError). **Django 235 OK** (12 new). Broken-code proofs: database requester rule off, closed-Morning entry guard off, program requester check off => 3 tests fail. Restored.
- Browser `tests-browser/test_close_and_correction.py`: two REAL faults found and fixed: (1) the phone kept a stale copy of which day was open, so a joined day never took the server's answers; (2) the signature pen state was a plain variable reset on every redraw (plus my test drew off-screen). Then **20 of 20 pass**. Regressions re-run: phone 41/41, manager 21/21, settle 14/14, dropped connection 20/20; repository 38.
- Question 3 for Louis (note 05): a closed Morning whose decision is put out of date by an approved correction cannot be decided again.

## 13 Nov 2026 (Mac): item 15, the permission and scope sweep, the backup drill, the end-to-end walk

- Sweep (`core/tests/test_permission_sweep.py`): all 23 API routes x 11 kinds of caller, expected answers worked out from the role table and the scope; an unknown route fails it. First run found TWO REAL FAULTS: (1) the health check closed Django's shared database connection after every call (it broke the test's own transaction; in production it would cut whatever else used that connection); fixed: it closes only a connection handed to it; (2) out-of-scope managers got 422 (bad body) before 403 on settle/approve/reject; fixed: scope first. **Django 237 OK.** Broken-code proofs: wall opened to any signed-in person, manager "today" list unscoped => the sweep fails. Restored.
- Backup drill (`scripts/backup_drill.py`, by hand): pg_dump of imi_dev (431 777 bytes, kept in `~/imi-dev/backups/`), scratch database made, restored with triggers held off, **46 tables / 2 810 rows identical**, `imi_verify_chain` passes on all 28 day records, a line changed by hand in the copy is named ("line 1 content changed"), imi_dev untouched, scratch dropped by the drill. 1,7 s.
- End-to-end walk (`tests-browser/test_end_to_end.py`): **41 of 41** first run (11 phone screens at 44 px and no sideways scroll; offline NOT SENT; manager ack; Critical, release, resolution, MAY, close; manager sees "Closed"; ledger fits; the mail helper wrote exactly the 2 alerts, to `.invalid` only).
- `scripts/run-all-tests.sh` runs every suite. The full run found a REGRESSION I caused in item 10 (the content policy blocks the item-1b health test's text-evaluated wait; that old test had not been re-run since item 10). Fixed in the test. Final full run: **Django 237 OK; repository 38/38; browser: health 8/8, manager 21/21, phone 41/41, dropped connection 20/20, settle 14/14, close and correction 20/20, end-to-end 41/41; drill 0 failed; ALL SUITES PASSED.**
- Every server started was stopped (nothing on 3470, 3471, 3480, 3481, 3489). Port 5432 untouched. No mail sent to anyone (only files in `~/imi-dev/mail-catcher`, all to `alerts@imi-dev.invalid`). No new library added in items 2 to 15.

## 13 Nov 2026 (Mac): the debugging review of slice 1 ("Fable"), before Codex

Full report: `IMI/Research/_backend-12nov/06-fable-review-report.md`. Every fix has its own commit and a test written first that failed.
**Codex has NOT reviewed this.** Nothing in `tasks.md` is ticked.

| Finding | What was wrong | Commit |
|---|---|---|
| F-S1 | A real finger signature (over 8 000 characters) made the whole sync call answer 413; the phone then gave up on every message of that call | 5fee644 |
| F-S2 | A suspected or confirmed notifiable disease stored as HELD (first change wins) raised no alert (new migration alerts/0003) | 8f5a4f2 |
| F-S3 | A `wrong_abattoir` refusal carried the other abattoir's record state | 2418495 |
| F-S4 | The server took other scripts' digits as numbers, the phone did not (5 shared vectors added) | 7263d99 |
| F-S5 | The chain check did not notice a row with no ledger line (new migration ledger/0010) | 737eaff |
| F-S6 | A day record could be opened for a date that has not come yet | bbc0e95 |
| F-S7 | A manager session never ended while the page was open (the 8-hour end moved forward on every call) | a688a96 |
| F-P2 | A call refused as a whole (413/422) set every one of its messages aside | bd83858 |
| F-P3 | The red NOT SENT line went out when an urgent message was REFUSED | c0b4e4a |
| F-P4 | After a new sign-in on the same phone, the earlier person's unsent work went under the new person's name | b18d121 |
| F-P5 | A decision, close, resolution, release or non-conformance the server REFUSED still showed as done on the phone | 2110bd5 |
| (guard) | Slow-signal walk on the phone page; passed before any change | 73ffab9 |

- One suspicion was WRONG and is recorded as such: I expected answers tapped during a slow sync call to be lost from the outbox. The browser walk showed they are not (every copy of the outbox shares one list). No change; the walk stays as a guard.
- One fault was in my own test rig, not the program: the browser's "offline" switch let one call through when a reload followed within about 50 ms. The walk now cuts the sync call itself (as `test_dropped_connection.py` does).
- Final full run (`scripts/run-all-tests.sh`): **Django 251 OK; repository and phone logic 44/44; browser: health 8/8 (ALL PASSED), manager 21/21, phone 41/41, dropped connection 20/20, settle 14/14, close and correction 20/20, end-to-end 41/41, review walk 16/16; backup drill 0 failed (46 tables, 6 973 rows, 82 records pass the chain check); ALL SUITES PASSED.**
- A live race probe (not a kept test): 2 phones, 120 messages, each sent from 3 threads at once: 120 stored once, 240 answered as duplicates, ledger numbers gap-free, chain intact; 10 non-conformances raised at once got 10 different numbers.
- Nothing left listening on 3470, 3471, 3480, 3481, 3489. Port 5432: pid 1149, started Thu Nov 12 05:58:59 2026, unchanged. Mail: 47 files in `~/imi-dev/mail-catcher`, all `To: alerts@imi-dev.invalid`. No new library.

## 13 Nov 2026 (Mac): Louis's three decisions of 13 Nov (note 07), built after the debugging review

Each change has its own commit and tests written first. **Codex has NOT reviewed this.** Nothing in `tasks.md` is ticked. Nothing deployed. None of the ten open decisions D1 to D10 (note 06) was changed.
Commit trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` as the brief asked.

| Louis's decision | Commit | What changed |
|---|---|---|
| 1. Ante-mortem problems are a finding, not a stop | `db5f337` | The four problem answers (dead or dying, welfare, no health declaration, no potable water) were already not failed items. They are now first-class FINDINGS: `findings` (label, answer, text) in the record's picture and the Morning report; `findings_count` and `findings` in the manager's today list; the manager page shows a flagged "FINDING (n): ... Not a stop: the inspector decides."; the phone's Result screen lists them. MAY needs no reason and is not blocked. No rule changed, so no shared vector changed (a rule-level test in BOTH copies, Python and phone JS, pins it). Form v1 is published and frozen, so findings are read from its `problem_value` data; no migration. |
| 2. A second e-mail on CONFIRMED | `cf444d8` | New migration `alerts/0004` (CREATE OR REPLACE of `imi_make_alert`). Per record and disease: "suspected" joins any earlier alert (no mail); "confirmed" joins an earlier confirmed alert; otherwise a NEW alert with its own queued deliveries. At most two e-mails per record and disease, suspected then confirmed. Status is read from the cause entry (no column; alerts stay append-only); the summary (e-mail subject) says SUSPECTED or CONFIRMED; the manager alert list has `disease_status`. Same transaction as the cause. Dev mail only to the catcher, `alerts@imi-dev.invalid`. |
| 3. One more decision on a closed Morning, then sign again | `f3f766e` | New migrations `ledger/0011` (table `ledger_morningresign`, the ONE second signature, key = the record) and `0012` (guards). Database: on a closed Morning a decision is allowed only if no decision was chained after the close AND an APPROVED correction outcome was chained after the latest decision (order from the ledger's own gap-free numbers, never clocks); a resolution on a closed Morning stays refused; the second signature must cover the latest decision, that decision must come after the close, same fingerprint; append-only and chained. Program: `ledger/redecision.py`; `decision.record` on a closed Morning needs it; new message `morning.resign`. State, manager list, report and ledger view say what is going on. Phone: card "decision ONE more time", then a sign-again pad, then "signed again". Manager page: says it at each step, and says when the one more decision is used. |

### Faults and surprises on the way
- Two earlier tests changed ON PURPOSE (decision 2 reverses the old design "the confirmation joins the first alert and sends nothing"): `alerts/tests/test_alerts.py` (upgrade joins) and `ledger/tests/test_manager_routes.py` (open alerts with their updates). Both say so in their docstring.
- A trap I avoided: in the phone page, two saves of the day in a row can overwrite each other (the ref is refreshed only on the next render). The one-more-decision step saves once and sets the ref itself, as the sync code already does.
- The phone's local answers are not refreshed after a correction is approved on the server (they are taken once, when the day is joined). For the one case where it matters (closed Morning with a decision allowed or a signature due) the phone now takes the server's picture, so its fingerprint equals the server's.

### Proofs that the tests bite
- Decision 1: 6 of 8 new server tests failed before the change (no `findings`); browser `test_findings` fails (KeyError) with the source put back.
- Decision 2: 6 failures and 2 errors in the 8 new tests before the migration.
- Decision 3: ImportError before; phone-logic tests 3 of 3 fail without the change; browser `test_one_more_decision` fails (KeyError `redecision_allowed`) with the source put back. Broken-code: database "ONE more" check off => 1 failure; program check off alone => 0 failures (the database still refuses: defence in depth, as in item 8); both off => 2 failures. Restored.

### Real runs
- `tests-browser/test_second_mail.py`: five answers (suspected, suspected, confirmed, confirmed, confirmed) over HTTP gave exactly TWO files in `~/imi-dev/mail-catcher`, subjects SUSPECTED and CONFIRMED, both `To: alerts@imi-dev.invalid`.
- `tests-browser/test_findings.py` (15) and `test_one_more_decision.py` (23): both sides of the glass, 360 x 800 phone and the manager page.

### Final full run (`scripts/run-all-tests.sh`, 13 Nov 2026, about 07:30)
**Django 288 OK** (was 251: +8 findings, +1 rule, +8 second mail, +20 one more decision); **repository and phone logic 48/48** (was 44: +1 finding rule, +3 re-decision logic); **browser: health 8/8, manager 21/21, phone 41/41, dropped connection 20/20, settle 14/14, close and correction 20/20, end-to-end 41/41, review walk 16/16, findings 15/15, second mail 13/13, one more decision 23/23 = 232, 0 failed**; backup drill 0 failed (47 tables, 9 339 rows identical, 107 records pass the chain check); **ALL SUITES PASSED**. No test skipped.
Calculation (browser): 8 + 21 + 41 + 20 + 14 + 20 + 41 + 16 + 15 + 13 + 23 = 232.

### Things Louis or Codex should know
1. **A one-more decision of "may NOT commence" leaves the D1 dead end.** The decision may be MAY or NOT (a corrected reading can make an item fail). After a NOT, the resolution is refused (the Morning is closed) and no further decision is allowed. This is the same dead end as D1, which is still undecided; not changed here.
2. **"ONE more time" is one in total.** A second approved correction after the one more decision and the new signature does NOT give another: the Morning then shows out of date with "the one more decision is already used".
3. **Decision 2 reading:** a "suspected" report that arrives after "confirmed" adds no e-mail (nothing new to say). Legacy rows from the old one-e-mail rule: a confirmed line already joined to a suspected alert is treated as "confirmed already mailed".
4. The program for the one-more decision also requires the decision to be really out of date (fingerprint differs); the database requires the approved correction and the single use. A correction that changes nothing therefore opens nothing.
5. Not run: real phones (Android, iPhone, a real finger on the second signature box); Codex. Running the backup drill twice left one extra dump (kept by design) in `~/imi-dev/backups/`.

## 13 Nov 2026 (Mac): the six technical decisions D5, D6, D2, D3, D4, D8 (from the debugging review, note 06 section 4)

Decided on technical grounds (Claude); each is its own commit, tests first and seen failing. **Codex has NOT reviewed this.** Nothing in `tasks.md` is ticked. Nothing deployed. No mail sent to anyone.
Commit trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` as the brief asked.
**LEFT ALONE (Louis or McAuley decide):** D1 (closing under "may NOT commence" with an open hold), D7 (2 or 4 decimals), D9 (Production during a hold), D10 (lock-out by login name). The one-more-decision feature built earlier today can also end in "NOT" and the same dead end as D1: not fixed, still listed. The three decisions built today (finding not a stop; second e-mail on confirmed; one more decision after an approved correction) are untouched in behaviour (their suites pass unchanged).

| # | Commit | What changed |
|---|---|---|
| D5 | `f7dffde` | A phone sign-in is given only to a person who holds `sync.morning` (the inspector's permission); otherwise 403 and no device or session is made. A phone token whose person no longer holds it is refused everywhere (401, sign in again). A phone token is refused (403) on every `/api/v1/manager/` route, also for a person who is both inspector and manager (they use the manager page). A manager's web session on the phone-only route (sync) stays refused, as designed. One old test changed on purpose (a person with no role: 403 at the phone sign-in, was a token that got 403 later). The dropped-connection browser test read the ledger with a manager's phone token; it now signs in like the manager page (new `WebSession` in `tests-browser/harness.py`). |
| D6 | `8741ce1` | The manager page marks its own 30-second timer calls (`X-IMI-Auto-Refresh: 1`, GET only; today, alerts, conflicts, corrections); the idle rule leaves the idle clock alone for a marked GET. First load, real clicks, writes and the refresh after a click still count. The 8-hour end is unchanged. Result: a page left open with nobody at the screen ends after 30 idle minutes (before: only at 8 hours). |
| D2 | `c25af89` | A decision whose `phone_facts_hash` differs from the server's facts is refused `decision_out_of_date` (both verdicts), as the close is. No hash: still accepted. The old `phone_view_differs` warning is gone. Phone: the sentence is now "NOT recorded: the server holds other answers than this phone showed. The phone now shows the server's answers. Look at them, then do it again."; nothing is shown as done (F-P5 already undoes a refused decision); the phone takes the server's answers as its picture (its own unsent answers stay on top: new `adoptServerAnswers`), so the next decision carries the right fingerprint; a refused NOT keeps the red NOT SENT line (F-P3) until it is recorded again and received. |
| D3 | `c90c135` | Past-date work is still accepted. Every message entered more than 24 hours before it arrived is marked LATE: `late_count` and `late_max_hours` in the manager's today list (a LATE flag on the row) and the record's state; `late`, `late_hours`, `late_text` on every ledger-view line. Derived on every read (new `ledger/readmodel.py`) from what the receipt already stores (entry time, measured clock difference, arrival); a phone with a wrong clock that sends at once is NOT late. No column, ledger row or hash changed. |
| D4 | `6c46ea3` | The ledger view marks "changed without seeing the earlier answer" on the line of an answer sent with no ledger number when another person's answer to the same question was already there. Not marked: a first answer, an answer that named its ledger number (also a held one), a person's own change, a manager's action, a correction. Display only. |
| D8 | `85d1317` | New `GET /api/v1/open-days` (inspector's permission, scope filter, optional `abattoir_id`): today's and yesterday's records, Morning not closed, newest opened first. The phone's open-day screen asks it first and offers "Join the open day: abattoir, date, shift (opened by ...)" above "Or open a new day". Joining takes the shift's record as it is, sends NO `day.open` (a past date would be refused `wrong_date`) and takes the shift's answers from the server. The route sweep got its recipe in the same commit. |

### Proofs that the tests bite
- D5: 4 of 7 new Django tests failed before the change. D6: 4 of 6 failed before; browser `test_manager_refresh` fails ("every one of the timer's calls carries the mark") with the page source put back. D2: 3 of 6 Django tests failed before the server change; 3 of 4 phone-logic tests failed without the phone change; the browser walk failed on the sentence, the refreshed view and the second decision before the phone change. D3: 7 of 9 failed before; browser `test_late_messages` fails on the LATE flag with the page put back. D4: 2 of 7 failed before (the other five pin what must NOT be marked); browser `test_unseen_change` fails on the marked line with the page put back. D8: all 8 failed before the route; the browser walk failed at the join button before the phone change.
- Broken-code proofs by reverting the source and re-running were done as above (git stash of the changed files), then restored.

### Final full run (`scripts/run-all-tests.sh`, 13 Nov 2026)
**Django 331 OK** (was 288: +7 D5, +6 D6, +6 D2, +9 D3, +7 D4, +8 D8 = 43); **repository and phone logic 52/52** (was 48: +4 D2); **browser 297 checks, 0 failed**: health 8, manager 21, phone 41, dropped connection 20, settle 14, close and correction 20, end-to-end 41, review walk 16, findings 15, second mail 13, one more decision 23, manager refresh 10 (new), decision out of date 19 (new), late messages 12 (new), unseen change 11 (new), join open day 13 (new). Calculation: 8 + 21 + 41 + 20 + 14 + 20 + 41 + 16 + 15 + 13 + 23 + 10 + 19 + 12 + 11 + 13 = 297. Backup drill 0 failed. **ALL SUITES PASSED.** No test skipped. Four new browser suites are in `scripts/run-all-tests.sh`.

### Deviations and things to know
1. **D2 refuses a NOT as well as a MAY** (the brief said "a decision"). A NOT on stale facts is refused, no alert is made, the phone shows the red NOT SENT line and the inspector records it again after looking at the server's answers. Recommendation for Louis and McAuley: say whether a NOT should be exempt (a stop is the safe direction); one condition in `decisions.py` and one test.
2. **D2: a decision with no fingerprint is still accepted** (the phone always sends one). Making it required would be a change to the message shape.
3. **D3: "stored flag" is derived, not stored.** The flag is computed on every read from the receipt's own stored times; a new column on an append-only table would hold no new information. Counted messages: accepted or held ones of the record (including `day.open`, which has no ledger line, so it shows in the row's count but on no line).
4. **D4 is narrower than a literal reading**: marked only where another person's earlier answer to the same question exists (a first answer sent with no ledger number is not "changed without seeing" anything).
5. **D8: no list offline.** With no signal after midnight the phone still makes a new record by the old form. A local fallback (the phone's own unclosed day of yesterday) was not built: the brief says the server's list. Also "line" is not part of the list: a Morning belongs to an abattoir.
6. D5: the manager's web session on the phone-only routes needed no change (it is refused by the permission wall); the test pins it. The harness now has `WebSession` for reading as a manager.
7. The design note 05 (7.4) still says a differing fingerprint is accepted with a warning; not edited here (outside this repository): it is out of date after D2.
8. Not run: real phones (Android, iPhone), a real clock passing midnight (the night-shift walk opens yesterday's day with an entry time 24 hours ago), Codex.
9. Open for Louis or McAuley, untouched: D1, D7, D9, D10; and the one-more-decision "NOT" dead end (same as D1).

## 13 Nov 2026 (Mac): Codex round 1 (NO-GO, 7 blocking findings and an appendix) and Louis's decisions of 13 Nov

Source: `IMI/Research/codex-review/codex-review-imi-backend-r1.md` (reviewed `fcd79fe`) and the section "13 Nov 2026 - Louis's answers to the ten decisions" of `_Rules/Instructions log.md`.
Each change is its own commit, tests written first and seen failing (on the old code, or with the change removed). **Codex has NOT reviewed these fixes. Nothing in `tasks.md` is ticked. Nothing deployed. No mail sent to anyone. D10 (lock-out by login name) untouched. This is not a new Codex count: the 3-round cap is Louis's to restart.** Commit trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

### Part 1: the seven findings (all seven were reproduced first; none was "not reproducible")

| # | Finding | Commit | How it was reproduced, and the fix |
|---|---|---|---|
| 7 | `morning.resign` had no signature size exemption | `93ed458` | 2 of 3 new Django tests failed (413 for a 20 034-character signature). Both signature messages now share the exemption (`SIGNATURE_TYPES`). |
| 3 | The sync error path leaked another abattoir's record metadata and attached the receipt | `fe3923e` | 5 of 7 new tests failed: an unknown type or a malformed payload from an outsider returned `record_state` and filed the receipt on the record; a duplicate resend by ANOTHER person got the first person's stored answer, state included. Now a record is attached or returned only for a caller in its scope; a stored answer goes back only to the person who sent it and only while still in scope (else `message_id_reused` / `wrong_abattoir`, no state). |
| 1 | A shared phone showed the previous inspector's days | `089951f` | Real browser: A works a day with one answer unsent, five wrong PINs, C (another abattoir) signs in and was shown A's day (5 checks failed). Days are now stored per login name (key `daysBy`), filtered to the abattoirs of the sign-in's scope, an identity change resets the day, view, notes and open-day list, late answers of an earlier sign-in are ignored, A's days and unsent messages stay apart until A signs in again. 6 Node tests for the partition logic. |
| 6 | A local answer and its outbox message were not one IndexedDB transaction | `3e1ce02` | Real browser, aborting the second write of a save: old code left an answer with no message, a day with no `day.open`, and (after a refusal) a forgotten message beside a refused MAY still shown as done after a restart (4 checks failed, all three of Codex's cases). `store.putMany` writes several keys in one transaction; every local change is saved with its message in one go, and the answered-message removal plus the undoing of a refused action too. A failed save puts the in-memory change back too. |
| 5 | A refresh advanced the 'seen' ledger number past answers never shown | `00c4b33` | Real browser: B's No was silently superseded by A's second Yes (4 checks failed). New server field `value_seqs` (ledger number of each current answer); the phone keeps `shown` per answer (`lib/phone/seen.mjs`); an answer names the number of the answer as shown; an answer typed here keeps its number until the server answers it. The server then HOLDS A's Yes for the regional manager. |
| 4 | The phone kept showing MAY after the server held NOT and a Critical | `cb5a007` | Real browser (5 checks failed on the old page, including a phone that joins later). `lib/phone/view.mjs` builds the latest decision, lock, holds and resolution state from the server snapshot with this phone's own unanswered actions on top (dropped once their message number is in the new server field `accepted_message_ids`). The state also carries the decision's message number and fingerprint and each hold's area. A phone can release B's Critical, resolve and record MAY (browser walk 20 of 20). |
| 2 | The manager page kept the ledger after a 401 or a new sign-in | `ff7112c` | Real browser with the page clock (3 checks failed). All person-specific state is cleared when the sign-in is lost or before another is accepted; each request carries the sign-in it was made under and a late answer is thrown away. |

Appendix items:

| Item | Commit | What |
|---|---|---|
| Optional decision fingerprint | `0c2ff83` | A MAY without `phone_facts_hash` is refused (`facts_hash_required`). A NOT needs none (Louis: a stop is never refused for an old picture). The phone no longer offers a decision until it has its fingerprint. |
| `run-all-tests.sh` masked exit statuses | `82df708` | `scripts/_stage.sh` runs each stage on its own with its output in a file, keeps the command's real status and also requires the suite's own completion line (Django `OK`, Node `fail 0`, every browser suite `N passed, 0 failed`, the drill `0 failed`). The Django suite no longer runs twice. 6 Node tests (5 failed before). |
| Settlement trigger consistency | `d9363a3` | New migration `ledger/0013`: the conflict case must exist and belong to the settlement's record (IMI17). The SQL attack was accepted before. |
| Form-version handling | not built (listed) | See "For later slices" below. |
| Chain coverage (receipts, history, holds, record metadata not in the chain) | not touched | Codex listed it as non-blocking and separate from the external chain anchor; the brief did not ask for it. |

### Part 2: Louis's decisions

| Decision | Commits | What changed |
|---|---|---|
| D1 (SUPERSEDED the same day: see "A Critical gates nothing" below) | `c04f384` (server), `72b6d78` (phone) | `morning.close` and `morning.resign` are refused (`close_needs_release`) while the latest decision is "may NOT commence" and a line hold is open; new trigger `ledger/0014` (IMI19) holds it in the database. The inspector releases the hold, then either resolves it and records MAY, or lets the day end with no slaughter (close with the NOT). A hold raised after a MAY does not block the close. The one-more-decision NOT path cannot dead-end: a release is still possible on a closed Morning; the second signature waits for it; then the day ends (browser walk). State carries `close_needs_release`; the phone shows why instead of the pad, and the closed Morning now shows the open Critical with its release control. |
| D7 | `29aaeaa` | Both rule copies: a typed reading is a whole number or has at most 2 decimals, on the digits as typed (7.000 refused). The form's own limits keep their 4 stored decimals and are never capped. Shared vectors: 2 changed, 9 added, 2 day/stale vectors that typed 4 decimals now type 2; agreement block regenerated (`make_agreement.py`). 6 new parse vectors failed in BOTH copies before. |
| D9 (EXTENDED the same day: see "A Critical gates nothing" below) | `a5ad055` (server wording, phone wording, alert subject); `72b6d78` (browser walk) | Checked how holds work: a Critical never locked Production in the program or in the trigger (the lock reads only the latest decision NOT; 5 new tests pin it, also by direct SQL). What said "the line is stopped" was wording: the phone's Home, Morning and Raise screens and the alert subject ("the line is held", new `alerts/0005`). Reworded: recorded and sent, does not stop the line by itself, the inspector's and vet's decision does. **Still true, for Louis:** an open Critical hold blocks recording MAY (and the resolution) until the inspector releases it with written reasons (R9, R11). |
| D2 (changed) | `0046bad` (server), `d887795` (phone) | A stale-picture decision is refused ONLY when it is a MAY. A "may NOT commence" is recorded (stored against the server's own facts, its alert raised as always) and the result carries `phone_view_differs`; the phone then takes the server's answers. A NOT needs no fingerprint. |

### For later slices (recorded, nothing built)

1. **The IMI report of the facility** (slice 3, Louis, 13 Nov 2026) must carry: the daily slaughter figure, condemnations of whole animals, portions (if possible) and offal. Louis: "imi must report on activities at the facility daily slaughter figure, condemnations of whole animals portions (if possible) and offal". The Production capture kinds `prod.count`, `prod.carcass_condemnation` and `prod.offal_condemnation` already exist as probes; portions have no capture kind yet.
2. **Form-version handling (Codex appendix, listed, not built).** The phone fetches only `/forms/RM-MORNING/current` and judges every day with that one form; a day pinned to an older version does not load its own form. Fix before a changed published form is introduced: the phone fetches the form of each day's `form_version_id` and keeps it with the day.

### Interpretations and deviations (each one a place where a reading was needed)

1. **D1 reading (superseded, see below).** "Refuse the close while the latest decision is NOT with a hold open": read as NOT AND at least one open hold. A NOT with no hold open can still close (a day with no slaughter). The wider reading (refuse every close under an unresolved NOT) would make a no-slaughter day impossible to close in slice 1 (there is no End of day yet). ONE recommendation: keep the narrow reading.
2. **D9 (superseded, see below).** The brief said to stop on any part that needs more than a small change. The hold still blocks recording MAY until it is released with written reasons (R9). Changing that means changing R9, R10, R11, R15 and D1 together; not done. ONE recommendation: keep it (the written release is the inspector's own recorded decision about the Critical).
3. **D2.** Only the stale-picture refusal was relaxed for a NOT. A NOT is still refused when the morning is incomplete (R7, `decision_incomplete`) or the Morning is closed (`record_closed`). The close and the second signature are still refused on an old picture (they are not decisions).
4. **D7.** Design note 03 (R1) still says 4 decimals, note 05 (7.4) still describes the old D2, and note 03 (R9 wording) still says "holds the line": outside this repository, not edited.
5. **Two older browser walks changed on purpose** (they raised the Critical before the phone looked, which is now exactly the case the phone handles by NOT offering MAY): `test_review_outbox.py` (F-P5) and the new atomic-save walk raise it after the phone last asked the server.
6. **`test_manager_refresh.py` hardened:** it waited a fixed 1,5 s for the second pair of lists and failed once the shared development database held 228 records for today (the pre-change page fails it too). It now waits for the lists. A real point behind it: `GET /manager/today` evaluates every record of today and gets slower as the day's records grow; nobody has measured it with a realistic number of abattoirs.
7. **Shared development database.** Browser walks leave records in `imi_dev`; one new walk (F5) leaves a conflict on purpose and settles it itself; two earlier conflicts left by other walks were settled by hand through the manager route.

### Final full run (`scripts/run-all-tests.sh`, 13 Nov 2026)

**Django 378 OK** (was 331: +47); **repository and phone logic 88/88** (was 52: +36); **browser 387 checks, 0 failed**: health 8, manager 21, phone 41, dropped connection 20, settle 14, close and correction 20, end-to-end 41, review walk 16, findings 15, second mail 13, one more decision 23, manager refresh 10, decision out of date 19, late messages 12, unseen change 11, join open day 13, and six new walks: shared phone (F1) 16, atomic save (F6) 12, seen sequence (F5) 12, server picture (F4) 20, D1/D9 stop and Critical 19, manager stale (F2) 11. Calculation: 8 + 21 + 41 + 20 + 14 + 20 + 41 + 16 + 15 + 13 + 23 + 10 + 19 + 12 + 11 + 13 + 16 + 12 + 12 + 20 + 19 + 11 = 387. Backup drill 0 failed. **ALL SUITES PASSED**, every stage with its real exit status. No test skipped.

### Not run and not checked

Real phones (Android, iPhone, a real finger); a real clock passing midnight; Codex (the headline of the review: its own run could not launch Chromium or write the backup dump or the mail catcher in its sandbox, so those parts of its runs are also unconfirmed there); load with a realistic number of abattoirs (see 6 above).


## 13 Nov 2026 (Mac), later the same day: a Critical gates nothing (Louis's new instruction)

Louis's words: "If there's a critical finding, there is something very bad going on. But the facility needs the opportunity to fix it. So there's no absolute hold on any of the production when there is a critical. The line can be stopped by the inspector and the veterinarian, but it is up to them. Our system will have to go on recording irrespective of the finding. The call cannot be worked into a system like this. The system must go on, and the critical must be recorded, but the call to stop anything is with the inspector and veterinarian."
This answers deviation 2 above (an open Critical hold still blocked recording MAY until released). **Codex has NOT reviewed this. Nothing in `tasks.md` is ticked. Nothing deployed. No mail sent. D10 untouched. No Codex run (as instructed).**

**The earlier reading, for the record.** After D9 a Critical no longer locked Production or "stopped the line", but it still gated three things through its hold row: R9 (a MAY refused while a hold was open, `line_held`, IMI10), R11 (a resolution refused while a hold was open, IMI14), and D1 (the close and the second signature refused while the latest decision was "may NOT commence" and a hold was open, `close_needs_release`, IMI19).

**What changed** (`7b3d340` server, `efc93c1` phone and manager page):

| Rule | Now |
|---|---|
| R9 | **Removed** (program and database). A MAY is never refused for an open Critical. |
| R10 | **Kept.** A MAY after the inspector's OWN "may NOT commence" needs that NOT's resolution first (`needs_resolution`, IMI11). This is the inspector's own decision, not a Critical gate. |
| R11 | Kept except the hold condition: a resolution needs text, only the latest NOT, once, server time. **No refusal for an open Critical.** |
| R15 | Kept: levels, only Critical makes a hold row (now only the RECORD of an open Critical), Major and Critical need the immediate action, each Critical has its own row, a release still needs written reasons. The release is **optional** ("Record what was done"); nothing waits for it. |
| R13 | Kept: Production is locked only by the inspector's own "may NOT commence". |
| D1 | **Removed**, see the reading below. |
| Alerts | Unchanged: a Critical is recorded, alerts (subject says the inspector and the vet decide whether the line stops) and shows to the manager (column "Criticals open", was "Line held"). |

Database: new migration `ledger/0015_critical_gates_nothing` replaces the decision and resolution guards and drops the 0014 close guard (older migrations are not edited; the migration is not reversible on purpose). Program: `decisions.py` and `corrections.py` lose the checks and the `close_needs_release` state field; `sync.py` drops the IMI10, IMI14 and IMI19 mappings. Phone: MAY and the resolution are never disabled for a Critical; the close pad and the second-signature pad are always offered when otherwise allowed; wording says "recorded and sent, locks nothing, nothing waits for it, the call to stop is the inspector's and the vet's". No shared rule vector mentions the hold, so none changed (rule copies: only a comment in the Python module).

**Which way I read it (the two things kept apart).**
(a) The Critical-raised hold must gate nothing: done, everywhere (R9, R11, the close, the second signature).
(b) The inspector's OWN "may NOT commence": kept: it locks Production (R13) and a MAY after it needs its resolution (R10). **The D1 close rule (close refused while the latest decision is NOT and a hold is open) could only work through the Critical hold** (its condition was "a hold is open"), so I removed it with the gate and did NOT invent a replacement. **Deviation, for Louis:** a Morning can now be closed under an unresolved "may NOT commence" (a day with no slaughter), with or without a Critical open. That is the day Louis agreed to ("or the day ends with no slaughter"); what is gone is only the "release first" step. If Louis wants "no close while the inspector's own NOT is unresolved" (the wider reading Fable recommended in the review, note 06 D1), that is a separate decision: one condition in `corrections.py` and one trigger. ONE recommendation: do NOT add it in slice 1 (there is no End of day yet, so a day with no slaughter could then never be closed).
The one-more-decision path still cannot dead-end: a NOT as the one more decision with a Critical open is signed again at once (browser walk).

**Not changed, to decide:** `critical_item_failed` (design 2.3: a failed Critical FORM ITEM blocks MAY outright). It is a different thing (a form item, not a non-conformance) and it is not touched here; no red meat item is marked Critical in form v1, and the only test uses a test-only form. It has the same spirit as Louis's words, so ONE recommendation: remove it too, in both rule copies and the vectors, on Louis's word.

**Tests (first, seen failing).** The R9, R11 and R10 tests of `test_decisions.py` now pin the opposite; the D1 test file was replaced by `test_codex_r1_critical_gates_nothing.py` (7 of its tests failed on the old code, among them the close under a stop, the second signature and a MAY as the one more decision, each with a Critical open, plus the database accepting the close on its own); two direct-SQL tests (the database accepts MAY and a resolution during an open Critical; it still refuses a MAY after an unresolved NOT). Real browser (both sides of the glass): `test_codex_critical_gates_nothing` (A records MAY with B's Critical open; B's NOT; A still gets the close pad and closes a day with no slaughter; the one more decision ending in NOT is signed again at once; stops at the disabled MAY on the old page). Changed on purpose: `test_phone_page` (the resolution is enabled with the Critical open), `test_codex_f4_server_picture` (resolve, MAY, then optionally record what was done about B's Critical), and the two refusal walks (`test_review_outbox` F-P5 and `test_codex_f6_atomic_store`), which relied on a Critical to make the server refuse a MAY: they now use B's own NOT without resolution (R10). `scripts/smoke_api.py` (manual) updated.

### For later slices (updated)

1. **The IMI report of the facility** (slice 3): daily slaughter figure, condemnations of whole animals, portions (if possible), offal. Unchanged.
2. **Form-version handling** (Codex appendix, not built). Unchanged.
3. **What to do with the Critical record.** It is now a record that alerts and shows to the manager and gates nothing. Later slices (the IMI report, the manager's follow-up) should read it as "Critical raised, and what was done about it (optional)": the open/closed marker is the inspector's own note, not a status the system enforces. The hold table and the release message keep their older names (`line_hold`, `line.release`); a rename is cosmetic and not done.
4. **Design notes 03 and 05** (outside the repository) still describe R9, R11 and D1 as database walls built on the Critical hold, 4 decimals, and the old D2: to be updated by whoever holds them.
5. `critical_item_failed`: see above.
6. **Not run:** real phones, Codex, load with a realistic number of abattoirs.

### Final full run after this change (`scripts/run-all-tests.sh`, 13 Nov 2026)

**Django 376 OK** (was 378: the D1 test file of 10 tests became 8 tests in `test_codex_r1_critical_gates_nothing.py`, and `test_decisions.py` changed 3 + 1 tests and added 1); **repository and phone logic 88/88**; **browser 386 checks, 0 failed** (the stop-and-Critical walk is now `test_codex_critical_gates_nothing`, 18 checks, was 19; every other suite as before: health 8, manager 21, phone 41, dropped connection 20, settle 14, close and correction 20, end-to-end 41, review walk 16, findings 15, second mail 13, one more decision 23, manager refresh 10, decision out of date 19, late messages 12, unseen change 11, join open day 13, F1 16, F6 12, F5 12, F4 20, F2 11). Calculation: 387 - 19 + 18 = 386. Backup drill 0 failed. **ALL SUITES PASSED**, every stage with its real exit status. No test skipped.


## 14 Nov 2026 (PC), Codex round 2 fixes (fix agent, branch `fix-codex-r2` from `7e6e2ff`)

Codex round 2 on `fcd79fe..7e6e2ff` was **NO-GO** with five reachable defects (A to E; report `IMI/Research/codex-review/codex-review-imi-backend-r2.md`).
Each is fixed in its own commit, test first (the new tests were run on the old code and seen failing, then on the fix and seen passing).
**Codex has NOT reviewed these fixes. Nothing in `tasks.md` is ticked. Nothing deployed. No mail sent. No Codex or Fable run (as instructed).**
`critical_item_failed` is untouched (known open item).

| Finding | Commit | What changed |
|---|---|---|
| A (P1) a waiting MAY hid a server NOT | `e9ed3dd` | `lib/phone/view.mjs`: when the server's latest decision is NOT and this phone's newest unaccepted decision is a MAY, the server's NOT is shown, Production stays locked, and the MAY is listed apart as `waiting` ("WAITING, not received by FSA" on Home and Morning). Exception: a MAY typed against THAT very NOT (the phone now notes `over`, the decision each new one was made against). A waiting NOT always goes on top. 5 Node tests (4 failed before); one old test that encoded the defect now states the `over` rule. |
| B (P1) legacy cached days bypassed "first change wins" | `2e61c9c` | `lib/phone/seen.mjs`: on a refresh every displayed answer with no ledger number of its own is counted as seen at the day's OLD seen number (0 if the phone never asked), never the new one; the same in `adoptSnapshot` for waiting answers. 3 Node tests (all failed before), incl. the Codex case with the server's "held" rule applied. |
| C (P1) a failed local save could later send the rolled-back answer | `18560d8`, follow-up `3ccead1` | `Outbox.toJSON/fromJSON` copy the lists and their entries (independent snapshots). The page's `commit` moved unchanged into `lib/phone/commit.mjs` so the real path is tested with a failing store. 3 Node tests (all failed before: "failed-floor" was persisted with "soap-ok"). **Follow-up found by the real-browser walk:** with independent snapshots the sync wrote back the outbox it copied BEFORE its network call and dropped answers typed during the call (`test_phone_page` failed); the server's answer is now applied to the outbox as it is after the call (`afterSync`). 2 more Node tests; `test_phone_page` 41/41 again. |
| D (P1) a valid stop was refused on an incomplete or a closed Morning | `5798376` | See "What a stop does now" below. Rules twins: R7 (nothing missing) for MAY only; server: closed-Morning refusal for MAY only, the decision row keeps `missing_count`; the close is refused while the Morning is incomplete; new migration `ledger/0016_stop_always_flows_in` (explicitly irreversible); phone: NOT not disabled while incomplete, close pad only when complete, a "Stop the line after the close" card on a closed Morning. 12 Django tests (10 failed before; the 2 MAY checks passed, as they should) + the changed shared vector (failed in both twins). Two older tests that asserted the refusal now assert the new rule. |
| E (P1) D7 changed the meaning of accepted readings | `1e6e151` | New `STORED_MAX_DECIMALS = 4` (the cap before D7) in both rule twins, used by the evaluation and the fingerprint; the 2-decimal cap stays at the capture boundaries (server `entry.set`, now passing `R.MAX_DECIMALS` explicitly; the phone's input field does not save or send a reading with more than 2 decimals, and the page's `setVal` checks again). Shared vectors: new `parse_stored` list and a day with 81.999 and 6.9999 whose agreement hash was made with the rules of `fcd79fe` (before D7); the fixed server reproduces it and `make_agreement.py` changed no other hash. 3 Django tests (a ledger row as the pre-D7 server wrote it) + twin tests; all the old-reading tests failed before. |
| Appendix: 0015 rollback | `5798376` | Not by editing 0015: the new 0016 is explicitly irreversible (`reverse_sql=None`), so Django refuses to unapply it and the database can no longer be rolled back past 0015 by accident. |
| Appendix: wording | `bde257a` | A Critical says "recorded and received by FSA" only when the server's picture carries it; otherwise "recorded on this phone, NOT yet received by FSA". |
| Appendix: test hardening | in the commits above | legacy cache (B), pending MAY / server NOT (A, Node and browser), failed save without reload (C), historical reading (E), incomplete and closed stop (D, Django and browser). New browser walk `test_codex_r2_stop_and_waiting_may.py` (25 checks), added to `scripts/run-all-tests.sh`. |

### What a stop on a CLOSED Morning does now (D)

It is ONE new `ledger_decision` row (verdict NOT, written reasons required), chained after the close by the existing chain trigger.
**No row already recorded changes**: the close, its signature, the answers and the earlier decisions stay exactly as they were (tested
row by row; the chain check passes). **It does not reopen the Morning**: answers, a second close and a resolution on a closed Morning
are still refused (`record_closed`). Like every NOT it raises the `may_not_commence` alert and locks Production (R13). It counts as
the one decision after the close (the 0012 rule): a later MAY on that record stays refused (program and database), and the second
signature becomes due (the phone shows the sign-again card). Several stops in a row are all recorded.
**For Louis (a decision, not built):** because a resolution stays refused on a closed Morning (unchanged since item 14, the same as for
the "one more" NOT after a correction), a stop recorded after the close stays in force on that record for the rest of the day:
Production capture for that record stays locked. If a stop after the close should be resolvable (resolution + a new MAY), that is a
change to the closed-resolution guard (0009) and the 0012 rule; ONE recommendation: decide it with McAuley's End of day form, not now.

### What a stop on an INCOMPLETE Morning does now (D)

It is recorded with the number of answers still missing (`missing_count`, previously always 0). A MAY still needs a complete Morning
(program and database constraint `decision_r7_may_nothing_missing`). The close needs a complete Morning (program `decision_incomplete`,
database `guard_close_complete`): before, this held by itself because every decision needed one.

### Decisions taken by the fix agent (for Louis and the reviewer to check)

1. A: a waiting MAY is shown on top of the server's NOT only if it was typed against that very NOT (`over`); older cached MAYs have
   no note and lose to the server's NOT (the safe side).
2. B: an answer with no number of its own counts as seen at the OLD seen number, or at 0 when the phone never asked the server. Zero
   is the most careful value: a change by another person is then held as a conflict, never applied unseen.
3. D: the close of an incomplete Morning is refused (new); a stop after the close uses up the one decision after the close and makes the
   second signature due (existing 0012 logic, not changed).
4. E: "as before D7" read as the 4-decimal cap of `fcd79fe` (a reading with 5 decimals was never accepted, so it stays "not a number").
5. Residual (not fixed, P2 by my reading): two saves in flight at once where the FIRST fails and the second succeeds can still carry
   the first message (the second save copied it). IndexedDB runs the two transactions one after the other, so a failure of the first
   normally fails the second too; not reproduced.

### Test run on the PC (14 Nov 2026, fix agent), at HEAD of `fix-codex-r2`

Run on the PC (Windows 11), not on the Mac, against a SEPARATE PostgreSQL 18 cluster made for this run (127.0.0.1:5436, data outside
OneDrive, stopped afterwards; port 5432 and the PC's shared dev cluster on 5434 were not used). `scripts/run-all-tests.sh` itself
cannot run on this PC (it needs `.venv/bin`, `lsof`, Postgres.app and the Mac socket folder), so its pieces were run by hand:

| Suite | Result | Note |
|---|---|---|
| Django (`manage.py test`) | **392 run, 389 pass, 3 fail** | The 3 failures are the PC environment and fail the same way on `7e6e2ff` (baseline on this PC: 376 run, 4 fail, the 4th was a code-page issue gone with `PYTHONUTF8=1`): 2 migration-fingerprint tests (Windows `\` paths and CRLF working files; the stored fingerprints are of the LF files, and the new 0016 fingerprint was taken from its LF bytes and matches the committed blob) and `test_no_hatch_words_in_the_server_code` (it finds its own file on Windows paths). +16 tests from these fixes. |
| Node (`node --test tests-repo/*.test.js`) | **103 tests, 97 pass, 4 fail, 2 skipped** | The 4 failures are `push-script.test.js` (the push script on a Windows path with spaces; same 4 on `7e6e2ff`), the 2 skips need the Mac's `~/imi-dev` (same on `7e6e2ff`). +15 tests from these fixes (baseline 88). |
| Front-end build (`next build`) | **OK** | built for the test Django on 3571 |
| Browser walks (Playwright 1.63, Python 3.12, Chromium) | **22 suites, 403 checks, 0 failed** | through a local copy of `tests-browser/harness.py` changed ONLY for Windows (ports 3571/3481 because another agent's servers hold 3470/3471, `taskkill` by PID, no `sh`/`lsof`); that copy is not committed. manager 21, phone 41, dropped connection 20, settle 14, close and correction 20, end-to-end 41, review walk 16, findings 15, second mail 13, one more decision 23, manager refresh 10, decision out of date 19, late messages 12, unseen change 11, join open day 13, F1 16, F6 12, F5 12, F4 20, Critical gates nothing 18, F2 11, **new r2 walk 25**. Calculation: 21 + 41 + 20 + 14 + 20 + 41 + 16 + 15 + 13 + 23 + 10 + 19 + 12 + 11 + 13 + 16 + 12 + 12 + 20 + 18 + 11 + 25 = 403. `test_conflict_settle` and `test_one_more_decision` passed on a second run: the first run met two conflicts left in the dev database by an interrupted run of mine (settled through the manager route) and the old "third decision refused" check (changed on purpose, commit `8c4af30`). |
| `test_health_page` | **not run** | it starts its own servers with `sh` and `os.killpg` (Mac only) |
| Backup and restore drill | **0 failed** (8 checks: 46 tables, 4082 rows, chain OK on 52 records, tamper found) | through a local copy of `scripts/backup_drill.py` pointed at 127.0.0.1:5436 (the drill itself uses the Mac socket); dump kept outside OneDrive |

**Not run:** Codex, Fable (as instructed); real phones; the browser walk `test_codex_r2_stop_and_waiting_may` against the OLD code (its
Node and Django twins were run failing on the old code; the walk itself was only run on the fix); `test_health_page`.

## 14 Nov 2026 (PC): form version 2 and the vet role base (design addendum 08), plus the stop after the close (build agent form-v2)

Branch `form-v2`, from `fix-codex-r2` at `900b7a8` (the fix agent's finished branch). Design: `IMI/Research/_backend-12nov/08-design-addendum-form-v2-and-vet-role (14 Nov 2026).md`
with Louis's five answers of 14 Nov 2026 (Q1 action taken required before MAY; Q2 only the regional manager or head office sets a
site's minimum, 1 to 40, with a reason; Q3 potable water and drains as hints; Q4 remove critical_item_failed; Q5 the vet's decision
counts: slice 2). Added by the head agent the same day: Louis's "stop recorded must be resolved and action taken recorded" (built LAST),
with Fable r3 P2-3 and P2-4 inside it. **Codex has NOT reviewed this. Fable has NOT reviewed this. Nothing in `tasks.md` is ticked.
Nothing deployed. No mail sent (only the `.invalid` test inbox). Port 5432 not touched. Invented data only.**
Commit trailer: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

| # | Commit | What it does |
|---|---|---|
| 1 | `3a4b673` | Form v2 as DATA (`formdefs/data/RM-MORNING-v2.json`): Facility clean first; potable water and drains (hints only, Q3); 5 sterilizer and 5 hand-wash readings, max 40, site-adjustable; corrective-action flags; the A002 V3 lot fields; disease names labelled "examples, not the official list". Loader detail fields; status FROM_McAULEY (`formdefs/0003`). A test pins the v1 form file and every v1 vector block by SHA-256. |
| 2 | `589737e` | Q4 / R24: `critical_item_failed` removed from BOTH rule copies; the old item-7 test is turned round. |
| 3 | `8284ce7` | The v2 rules, server and phone twin line for line: R3 (the day's pinned number), R4, R5 (species, permits, procedures; action taken required before MAY when a lot has a problem, Q1; a NOT is never refused), R6 (last kill), R12 (new lot fields and the pinned numbers in the fingerprint), R23 (McAuley's hints; all sterilizers out). New `v2` block in `shared/rules-vectors.json` (21 days, 8 lots, 4 stale, agreement); v1 agreement regenerated identical. |
| 4 | `fb56666` | The server takes v2 days: v2 lot fields only where the day's form lists them; hints and lot findings in state, report and manager list; `form_version_no`. |
| 5 | `69aca98` | R25, R26 (C015 V1): `disease.notify` (regional manager phoned; State vet notified Yes/No, time, how) and `disease.report` (case numbers). Never in the fingerprint, allowed under NOT and after the close, no alert, never mails the State vet. Future time refused (program, IMI20); before the day flagged. `ledger/0017`, `0018`. |
| 6 | `e42a2a2` | R21, R22 (B002 V3): `ca.record` on a reading the SERVER judged OUT, `ca.signoff` once, by an inspector of that abattoir, optional re-check judged against the original limit. Not in the fingerprint; allowed under NOT and after the close. `ledger/0019`, `0020`. `ca_open` on the manager list. |
| 7 | `21a0240` | R19, R20 (Q2): `people_siteitemsetting` (append-only), permission `site.settings.write` for rm and ho only (database too), routes `GET /manager/site-settings` and `POST /manager/site-settings/set`; the day record PINS the numbers at `day.open` (`ledger/0021`, set at INSERT only); v1 days have none. |
| 8 | `e0baa2e` | R27: role `veterinarian` (setup.read, form.read, record.read, alert.read only), abattoir scope only (CHECK), `Person.has_login` (a listed vet with no login never signs in), 5 invented vets in `seed_invented`, the sweep calls every route as a vet in and out of scope. The vet's own signing is slice 2 (not built). |
| 9 | `ccdb1b9` | Phone: a day is judged by ITS OWN form version (forms kept by id; fixes the Codex r1 appendix "form-version handling") and its pinned numbers (`lib/phone/dayform.mjs`); v2 screens (readings needed, corrective action and sign-off, lot fields, lot findings, hints above both decision buttons, who was told and case numbers). Manager page: Form v2 column, readings per abattoir (set form only for site.settings.write), Ledger button only for ledger.read. |
| 9b | `514f494` | Browser walk `test_form_v2_walk.py` (32 checks) and two phone-store checks that know the new `forms` key. |
| 10 | `38bcfea`, `3ece400`, `590eaf4` | The stop after the close (Louis, 14 Nov; Fable r3 P2-3, P2-4): resolvable with the action taken (one new chained row; nothing changed; Morning not reopened; no MAY allowed by it); a resolved stop after the close locks Production no more; `stop_resolved` alert; the Morning's state keeps its own signed decision and the stop is its own line, flagged (later day, other inspector), never refused; only a MAY after the close is the one more decision; no second signature for a stop. `ledger/0022`, `alerts/0006`, `ledger/0023` (self-check fix: with two stops after the close, resolving the latest resolves them). Phone card with the action-taken box; manager list and ledger line. |

### Tests first (seen failing on the code before each change)
1: 5 errors. 2: 3 Django + 1 Node failed. 3: 29 Python cases + 5 Node tests failed. 4: 6 of 7 failed. 5, 6, 7: import errors (no model)
before; 10, 10 and 8 tests now. 8: 12 failures/errors. 9: the dayform Node test fails without its module (5 tests). 10: 9 tests failed
(3) or errored (6) before; the phone twin `phone-stop-after-close.test.js` 1 of 3 fails on the old `view.mjs`; the two-stops test
failed before `0023`.

### Tests changed ON PURPOSE (each says why in its own text)
`test_decisions` (critical item no longer blocks MAY, Q4); `test_one_more_decision` (3: the resolution of a stop after the close is
now accepted; the signature wording); `test_codex_r2_d_stop_always_flows_in` (1: Morning state stays decided_may, no signature due,
the resolution accepted); `test_codex_r1_critical_gates_nothing` (1) and the browser walk `test_codex_critical_gates_nothing` (a NOT
after a correction is a stop after the close: resolved, then the ONE more MAY and the signature); `test_codex_r2_stop_and_waiting_may`
(the resolve step added); `test_phone_page` and `test_codex_f1_shared_phone` (the store may hold `forms`).

### Final full run (PC, 14 Nov 2026, at the head of `form-v2`)

Run on the PC (Windows 11) against a SEPARATE PostgreSQL 18 cluster made for this build (127.0.0.1:5437, data in `C:\imi-work\pgv2`,
outside OneDrive; port 5432 and the other agents' clusters on 5434 and 5436 were not used). `scripts/run-all-tests.sh` cannot run on
this PC (Mac paths), so its pieces were run by hand, through a local Windows copy of `tests-browser/harness.py` and of the drill
(ports 3671 / 3481, `taskkill` by PID), not committed.

| Suite | Result | Note |
|---|---|---|
| Django | **458 run, 455 pass, 3 fail** | the same 3 PC-only failures as on `900b7a8` (2 migration-fingerprint tests: Windows `\` paths and CRLF working files; `test_no_hatch_words_in_the_server_code` finds its own file on Windows paths). New fingerprints were taken from the LF bytes and checked against the committed blobs. Baseline on this PC at `900b7a8`: 392 run, 3 fail. |
| Node | **116 tests, 110 pass, 4 fail, 2 skipped** | the 4 are `push-script.test.js` (Windows path with spaces) and the 2 skips need the Mac's `~/imi-dev`: both as at `900b7a8` (103 / 97 / 4 / 2). +13 tests. |
| Front-end build | **OK** | |
| Browser walks | **23 suites, 443 checks, 0 failed** | the 22 older walks (411: 21 + 41 + 20 + 14 + 20 + 41 + 16 + 15 + 13 + 23 + 10 + 19 + 12 + 11 + 13 + 16 + 12 + 12 + 20 + 19 + 11 + 32 = 411) on the dev database with v1 current, and the new `test_form_v2_walk` (32) on its OWN dev database (it publishes v2). 411 + 32 = 443. |
| `test_health_page` | **not run** | Mac only (`sh`, `os.killpg`) |
| Backup and restore drill | **0 failed** (8 checks; 51 tables, 6 160 rows, chain OK on 76 records, tamper found) | local copy pointed at 5437; dumps kept in `C:\imi-work\pgv2\backups` |

First full browser run: `test_conflict_settle` failed because an interrupted run of mine had left a conflict in the dev database (the
manager page could not show "nothing to settle"); settled through the manager route (keep current), then 14 / 14. Two phone walks
failed on the new `forms` key in the phone's store: the check was widened on purpose (form versions, no personal data).

### Decisions taken by this build (for Louis and the reviewer)
1. **Item 10, the Production lock after a RESOLVED stop after the close.** I read the head agent's "lifts the 'stays locked' state" as:
   once the stop after the close is resolved with the action taken, Production is no longer locked by it, and the closed Morning's own
   signed decision counts again (MAY: Production open). This differs from Louis's 12 Nov words "locked until resolved AND the decision
   re-recorded" for that one case (no new MAY can be recorded on a closed Morning). If Louis wants a new decision after such a stop, the
   alternative is to allow ONE MAY after a resolved stop after the close; not built. A Morning CLOSED under its own NOT (a day with no
   slaughter) keeps that NOT as its outcome and it cannot be resolved on the closed Morning.
2. **Fable r3 P2-4: only a MAY after the close is the "one more decision".** A NOT recorded after an approved correction is now a stop
   after the close: it puts no second signature due (nobody signs another inspector's stop), it is resolved with the action taken, and the
   ONE more MAY is still available. This changes Louis's 13 Nov answer 3 for the NOT case (before: the NOT was the one more decision and
   was signed again at once).
3. **Fable r3 P2-3: a stop after the close is never refused, it is FLAGGED** for the regional manager when recorded on a later day than
   the record or by another inspector than the one who closed. The Morning's state shows its own signed decision; the stop is its own line.
   With two stops after the close only the latest can be resolved (R11), so resolving the latest resolves them (ledger/0023).
4. The resolution of a stop after the close raises a new alert type `stop_resolved` (development recipient only); an ordinary
   resolution before the close still makes none.
5. **Lot sum note (R6 v2):** fit + DOA + DIP + emergency + last kill against inspected, as the addendum says. v1's note was fit + DOA +
   DIP (emergency not added). To be confirmed with McAuley.
6. **"A lot with a problem" (Louis Q1):** procedures No, any DOA, DIP, emergency or last kill above 0, or a defect described. Permits No
   is a finding but needs no action taken (the addendum's list).
7. Lot findings (permits No, procedures No) are a separate `lot_findings` list in the rules and appear in the record's `findings`; the
   addendum said "listed in am_problems" (that list holds item keys of day-level answers only).
8. A new form status value `FROM_McAULEY` (database CHECK widened, formdefs/0003).
9. Site numbers: only items marked `site_adjustable` (v2 sterilizers and hand-wash); a new number counts from today or later (no
   backdating); the list needs record.read (managers and vets see it), setting needs site.settings.write (rm and ho; NOT the IMI
   manager, as Q2 names only the regional manager and head office). Numbers above a version's maximum are capped to it.
10. A day opened on the phone with no signal uses the set-up's numbers; the server's snapshot wins when it comes. If they differ, a MAY
    made offline is refused as out of date (D2) and the phone takes the server's picture.
11. Disease steps and case numbers need a suspected or confirmed disease; "regional manager phoned" is always a yes with a typed time;
    "how" is phone, e-mail or in person; case numbers are whole numbers; species in the case report is free text.
12. Corrective action only where the form says so (v2 sterilizers AND hand-wash basins: addendum item E, TO BE CONFIRMED); it is tied to
    the reading entry as it was; a NEW OUT reading afterwards is a new open corrective action.
13. Vets: `has_login` false = listed, never signs in, holds no permission; a vet sees today's list, alerts, the Morning report and the
    site numbers of its abattoirs; no ledger. The "second step at sign-in" for vets is not built (there is no real sign-in yet).
14. The new v2 walk is NOT in `run-all-tests.sh`: it publishes v2 in the database it runs on, and the older walks fill v1-shaped days
    with the CURRENT form. Recommendation: before v2 is published anywhere, make the harness's API phone pin v1 explicitly (as the v2
    walk does), then add the v2 walk to `run-all-tests.sh`.

### Not run, not built
- Codex and Fable (as instructed). `test_health_page`, the whole `run-all-tests.sh`, and any run on the Mac. Real phones.
- The new browser walk against the old code (its Node and Django twins were run failing on the old code).
- Not built (slice 2, addendum 4.3 to 4.6): the vet's own decision, confirmation, line stop and signature (R28 to R30), the C006
  certificate. Q5 (the vet's decision counts) waits for that slice.
- Still open from Fable r3, NOT in this batch: P2-1 and P2-2 (phone outbox timing races) and P2-5 (the Morning report route answers
  200 for an incomplete Morning under a stop, without `missing`).
- McAuley: the official notifiable-disease list, the meaning of "last kill" and "C, T, F", his disposal list, his sign-off on v2.
- Design notes 03 and 05 (outside the repository) are not updated.

## 14 Nov 2026 (PC), fixes after the QA test and the Fable review of `fix-codex-r2` (fix agent p2, branch `fix-p2` from `900b7a8`)

Sources: `IMI/Research/codex-review/qa-report-fix-r2.md` (7 new P2, P3 list) and `fable-review-fix-codex-r2.md` (P2-1 to P2-5).
Each problem in its own commit, test first: the new test was run on the earlier code and seen failing, then on the fix and seen
passing (Node and Django tests on `900b7a8`; each new browser walk on the build made just before its fix). **Codex and Fable have NOT
reviewed any of this. Nothing in `tasks.md` is ticked. Nothing deployed. No mail sent.** Skipped on purpose (another agent's form v2
work): the vet role, form version 2 rules, a stop after the close (K1), Fable P2-3 and P2-4. No migration added or changed.

| Problem | Commit | What changed |
|---|---|---|
| Fable P2-1, P2-2: phone save races | `9f029f3` | `lib/phone/commit.mjs`: saves run one after the other (a queue in `saveRef`); a change may be a FUNCTION built when its turn comes, from what the store confirmed; the sync sends only from the CONFIRMED outbox (`sendableBatch`). The page builds every change that way (enqueue, refresh, the sync's own save, joining a day, adopting the server's answers). A failed save's red line is not cleared by a save typed at the same moment. A sync whose own save fails stops (it no longer loops). Test `phone-save-order.test.js` (6); a probe on the old code showed the race: batch `['floor-no']` taken during the save, then both saved by the second save. |
| Fable P2-5: report of an incomplete Morning | `b6f06c2` | `GET .../morning-report` carries `complete`, `missing`, `am_missing` and a plain `completeness_note`. Django test (2; KeyError on the old code). |
| QA 1: shift over 32 characters | `2407ba2` | The shift box cuts at 32 (the server's limit) and says so; `openDay` never opens a longer one. Limits shared in `lib/phone/limits.mjs`. Walk `test_fix_p2_shift_limit` (12). |
| QA 2: manager overrule not shown | `d98a3e2` | `seen.mjs mergeSnapshot`: a DIFFERENT answer the server holds at a NEWER ledger number is shown, noted in `serverChanges` (red "CHANGED ON THE SERVER" line in plain words until "I have seen this") and seen at its own number. Not touched: answers waiting to be sent; this phone's own held answers while a clash is open (`held_count > 0`); 81,99 against 81.99. **Design change against Codex r1 finding 5's "never replace a shown answer":** 4 tests in `phone-seen-sequence.test.js` and the walk `test_codex_f5_seen_sequence` were adapted; the protection (a tap by someone not yet shown the change is held) is still tested. `phone-server-change.test.js` (6; 3 fail on the old code), walk `test_fix_p2_manager_overrule` (15). |
| QA 3: refused correction shown as "Sent" | `4627ad8` | The correction box refuses 3 decimals; each request keeps its message number; a refusal is marked on it (red NOT ACCEPTED with the reason), else "Waiting to be sent" / "Received by FSA". `phone-correction-refused.test.js`, walk `test_fix_p2_correction_refused` (16). |
| QA 4: manager sign-out | `d898f03` | Lists cleared at once, "Signing out..." until the server answers, "Signing out FAILED" with a retry if not; the refresh timer pauses meanwhile. Walk `test_fix_p2_manager_signout` (11). |
| QA 5: Back left the phone page | `476ca34` | Each phone screen move adds a history entry of the page's own; Back steps through them; from the three parts Back leaves as usual (not trapped). Walk `test_fix_p2_back_button` (12). |
| QA 6: refused answers looked recorded | `b39f6ef` | The server's limits at input (number 20, reading 40, lot boxes 40, disease 100, long texts 4 000; in characters as the server counts); a refused answer is marked NOT ACCEPTED on the answer itself (never "OK" or "The server alerts..."); the "Not accepted" box names the question in plain words. `phone-limits.test.js` (checks the limits against the server code), walk `test_fix_p2_input_limits` (19). |
| QA 7: no visible labels | `aae494d` | A visible `<label htmlFor>` on every phone box. Walk `test_fix_p2_labels` (17). |
| PC: push-script tests | `8cde5a0` | The script compares git's top folder through `cd` + `pwd -P` (Windows git says `C:/...`, the shell `/c/...`); one test check ignores CRLF. The 4 push-script tests pass on the PC now. Not run against the real master. |
| QA P3 17, 8, 16 | `232c1b8`, `baf7c8d`, `e642321` | A tick and `aria-pressed` on a chosen button; "Not accepted" lines go when the same kind is later accepted or refused again, "I have read these" clears the rest but NEVER a stop that was not sent; the manager page at 360 px has no sideways scroll and 44 px controls (CSS only). Walk `test_fix_p2_small_items` (14). |

### Test run on the PC (14 Nov 2026, fix agent p2), at HEAD of `fix-p2`

Separate PostgreSQL 18 cluster made for this run (127.0.0.1:5441, data in `C:\imi-work\pg-p2`, outside OneDrive, stopped afterwards);
port 5432 never used. Test servers on 3871 (Django) and 3881 (Next.js). Harness and drill copies changed only for Windows and these
ports; not committed.

| Suite | Baseline `900b7a8` (this PC) | `fix-p2` |
|---|---|---|
| Django | 392 run, 389 pass, 3 fail | **394 run, 391 pass, 3 fail** (the same 3 PC-only: 2 migration-fingerprint tests, the hatch-words test) |
| Node | 103 tests, 97 pass, 4 fail, 2 skipped | **121 tests, 119 pass, 0 fail, 2 skipped** (the 4 push-script fails are fixed; 2 skips need the Mac's `~/imi-dev`) |
| Front-end build | OK | **OK** |
| Browser walks | 22 walks, 403 checks, 0 failed | **30 walks, 521 checks, 0 failed**: the 22 earlier walks 405 (`test_codex_f5_seen_sequence` now 14 checks, was 12) + 8 new 116 (12 + 15 + 16 + 11 + 12 + 19 + 17 + 14); 405 + 116 = 521 |
| Backup drill | 0 failed | **8 checks, 0 failed** (46 tables, 6 263 rows, chain OK on 88 records, tamper found) |

Notes: `test_second_mail` failed once (1 mail instead of 2) in a mid-way run after many walks had queued alerts, and passed on the next
run and in the full run; the walk depends on what `run_mailer --once` finds queued (not caused by these changes; not fixed).
**Not run:** Codex, Fable; `test_health_page` (Mac only); real phones; `scripts/run-all-tests.sh` as a whole (Mac only); the push
script against the real master.

## 14 Nov 2026 (PC): the join of `fix-p2` and `form-v2`, plus the site number's source and the deviation flag (integration agent, branch `integrate` from `d046f94`)

**Codex and Fable have NOT reviewed any of this. Nothing in `tasks.md` is ticked. Nothing deployed. No mail sent** (the only alert
recipient is the `.invalid` test inbox). Port 5432 not touched. Invented data only. Review scope: `git diff 900b7a8..<head of integrate>`.

| Commit | What |
|---|---|
| `d9dfc31` | **The join.** `fix-p2` (`065d180`) merged into `form-v2` (`d046f94`). Five files conflicted, each block read whole and resolved by hand keeping both sides (the commit message lists each block): `manager/page.js` (fix-p2's scrolling box round v2's table with the Form v2 column); `phone/page.js` 4 blocks (imports; `openDay` and `joinDay` built when their save's turn comes, Fable P2-2, AND carrying v2's pinned site numbers; v2's four new actions AND fix-p2's Back-button navigation); `phone/screens.js` 4 blocks (NOT ACCEPTED mark AND corrective-action box; v2's lot fields in fix-p2's labelled, limited form; v2's lot questions AND fix-p2's refusal mark; fix-p2's disease refusal AND v2's DiseaseSteps); `BUILD-LOG.md` (both sections, v2 first); `tasks.md` (one paragraph; fix-p2's open question on the stop after the close dropped, answered by v2-10). |
| `59ae095` | **Walks: the older walks' test phone pinned to form v1** (`tests-browser/harness.py`, "FORM VERSION PIN": the API Phone opens on version 1; every browser context sends the page's `forms/RM-MORNING/current` to `versions/1`; `test_form_v2_walk` calls `use_current_form()`). No walk's checks changed. `test_form_v2_walk` added to `scripts/run-all-tests.sh`. |
| `a404e3e` | **Join fix:** form v2's phone boxes get fix-p2's limits (QA 6) and visible labels (QA 7): corrective action, who was told, case numbers, the lot's Other species, defects and action taken. Test first (`phone-limits.test.js` "form v2 boxes", against the server's code); the v2 walk runs fix-p2's label check on its screens and two cut checks. |
| `74e38d0` | **Task 2a (Louis, 14 Nov 2026):** a site's reading number is set with a REQUIRED source, the facility's own document reference (`people/0008`, CHECK NOT VALID so old lines stay as written; 300 characters; shown with the number and in the history on the manager page). |
| `154042d` | **Task 2b rule:** `short_readings` in both rule copies (fewer complete readings than the day's PINNED site number), shared vectors (4 cases stated, 4 new; agreement regenerated, v1 unchanged). |
| `969e41f` | **Task 2b:** the deviation row (`ledger/0024`, `0025`: checked against the day's snapshot, append-only, chained) written in the same transaction as a decision or close, inside its own savepoint (a stop is never refused); alert type `reading_deviation` (`alerts/0007`, trigger, same transaction, `.invalid` only); state, manager list flag, ledger line, phone note. A reading outside the FACILITY's own limits is NOT flagged: those limits are not stored in the system, and no field was invented. The app never changes the inspection frequency. |
| `c712b62` | Walks: mails counted, not files (`test_end_to_end`, `test_second_mail`, harness helper `mails_mentioning`); the v2 walk waits for "Recorded:". Test-side only. |

New migrations (all new files, none edited): `people/0008`, `ledger/0024`, `ledger/0025`, `alerts/0007`; their fingerprints added to
`migration-fingerprints.json` the Mac's way (forward-slash keys, LF hash; the PC command writes backslash keys, so it was not used).

### Test run on the PC (14 Nov 2026, integration agent)

Separate PostgreSQL 18 cluster for this run (127.0.0.1:5442, data in `C:\imi-work\pg-int`, outside OneDrive; stopped afterwards by
`pg_ctl`), the venv `C:\imi-dev\venv` (read only), test servers on 3971 / 3981, harness copy for Windows outside the repository.

| Suite | Baselines | Here |
|---|---|---|
| Django | form-v2 455 of 458; fix-p2 391 of 394 | at `d9dfc31` (the join): **460 run, 457 pass**; at `969e41f`: **470 run, 467 pass**. The 3 failures are the same PC-only ones as both baselines (2 migration-fingerprint tests read Windows `\` paths; 1 hatch-words test finds its own file). The fingerprints were also checked the Mac's way: all 43 match, none missing. |
| Node | form-v2 110 of 116 (4 push-script); fix-p2 119 of 121 | at the join: **134 tests, 132 pass, 0 fail, 2 skipped (Mac)**; at `969e41f`: **135, 133 pass, 0 fail, 2 skipped** |
| Front-end build | OK | OK at the join, at `a404e3e` and at `969e41f` |
| Browser walks | form-v2 23 walks 443; fix-p2 30 walks 521 | **31 walks, 574 checks, 0 failed at `c712b62`** (run C, on a database where v2 was already published, so the 30 older walks ran under the v1 pin): older 30 = 529 (411 of form-v2's 22 + 116 of fix-p2's 8 + 2 more in fix-p2's f5 walk), v2 walk 45 (32 + 5 join-fix checks + 2 for 2a + 6 for 2b). Earlier: run A at `a404e3e` on a fresh database, 31 walks, 566 checks, 0 failed (v2 walk 37). Run B at `969e41f`: 3 walks failed and were fixed or re-run (below). |
| Backup drill | 0 failed | **8 checks, 0 failed** (52 tables, 9 586 rows, chain OK on 129 records, tamper found); also 0 failed after run A (51 tables) |

Run B (`969e41f`), what failed and what was done: `test_end_to_end` "1 of 20" mails although both had arrived (two mails in one
catcher file; fixed in `c712b62`, the count is now of mails, still exactly 2); `test_form_v2_walk` 1 check (a race in a step this agent
added; fixed in `c712b62`); `test_codex_f6_atomic_store` timed out waiting for the sign-in form on its first page load, passed alone
straight after and in run C (not explained; recorded as a flake). Earlier, two aborted runs of this agent's own: the first on a
database with no form published, the second locked out `insp1` (a walk of the first run kept going after its runner was stopped and
used an old password); everything was stopped by process number and the lock-out was left to run out.
**Not run:** Codex, Fable (as instructed); `test_health_page` (Mac only); `scripts/run-all-tests.sh` as a whole (Mac only; its
parts were run by hand); real phones; the new browser checks against the old code (their Django and Node twins were run failing first).


## Vet slice 2 (addendum 08 R28 to R30), 16 Nov 2026 (Mac), branch `vet-slice2` from `integrate` `b4f72f1`

- **R28** `vet.marked` (inspector, /api/v1/sync, sync.morning): mode is always `inspector_for_vet`; any other mode is refused
  (`not_a_vet`); the vet is picked from the abattoir's vet list (users and no-login vets); "vet signed the paper certificate" yes/no
  required; partial condemnation needs the portion. Database (`ledger/0027`): the writer holds sync.morning there; the named vet is on
  the list; `vet_own` only by a signed-in vet (has_login, vet.decide) writing as him- or herself.
- **R29** `POST /api/v1/vet/records/<id>/decide` (vet.decide) and `/confirm` (vet.confirm), `GET /api/v1/vet/detentions`
  (either), session sign-in, receipts `vet.*` with no device (`ledger/0026` replaces the receipt constraint). Finger signature on
  both; fingerprint of the signed summary kept. Never the person who made the marked entry (`own_entry`, IMI25). Only the named vet
  confirms, once, and not after a vet's own decision counts. The vet's own decision names the decision that counted when it was made
  (`replaces`; else `vet_decision_changed`, IMI26); a changed outcome needs the "why"; the person whose line was replaced gets a
  notification; the regional manager gets alert `vet_overrules_released` (`alerts/0008`) when the replaced line had passed the carcass
  (passed, or conditionally passed subject to freezing) or had a disposal written (Claude's reading of "released or disposed of").
- **R30** no vet check looks at the Production lock, the Morning close or the day. The detention itself (`prod.detained`) stays
  Production capture under the lock (R13).
- Record state: `vet_detentions` (each detained carcass, current decision with its mark, the full history) and `vet_awaiting_confirmation`.
- Mac test run: Django **496 of 496** (baseline on `integrate` 470 of 470; +26 new); Node repo **134 of 135** on both `integrate` and
  here (the one failure is `hba.test.js` "live pg_hba.conf matches": the Mac's live file also lists `imi_demo`; environment, not code).
  Migrations applied forward on a database that already held `integrate`'s migrations and a day with ledger rows: chain OK before and
  after, a marked vet line on that old day (under NOT) accepted and chained. Not run: browser walks (instructed), Codex.


## Batch A part 1 (addendum 11 v2.5, brief 12 v2.5), 16 Nov 2026 (Mac), branch `batch-a-part-1` from `imi-p2-fixes` `667a139`

NOT reviewed by Codex (Louis, E1); Fable check pending. Invented data only. Running report:
`Research/codex-review/batch-a-part-1-agent-report-16nov.md` (OneDrive).

- **A1 raise details** (`ledger/0028`, `ledger/0029`, `ledger/car.py`): new chained, append-only table `ledger_ncdetail` (the design's
  `nc_detail`), one row per non-conformance, written in the raise's own transaction; the built `ledger_nonconformance` is not altered.
  `nc.raise` accepts `observed_on`, `due_on`, `clause`, `recipient_type` (abattoir, supplier, service_provider, fsa_staff; default
  abattoir), `recipient`, `recipient_person_id` (FSA staff only), `replaces_car_ref`. Dates, recipient and replacement reference are
  never refused: flagged (`date_flags`, `flags`). Database: same record and same CAR number as the raise row (IMI30); the raiser holds
  `sync.morning` there AND has a login (IMI31, new helper `imi_person_may_login`). Phone: recipient type, recipient, observed on (record
  date), due date (Critical proposes the record date), regulation quoted, date warnings that never block (`frontend/lib/phone/car.mjs`).
  Tests: Django `test_car_a1_raise_details` 16 (on the base: import error, 1 error; with the old raise handler put back: 12 failures +
  2 errors of 16, the other 2 are database-rule tests that need only the migration); Node `phone-car.test.js` 5 (without `car.mjs`: fails).
  Upgrade test: back to ledger 0027 in the test transaction, two invented days with old non-conformances (Minor, Critical), forward:
  `imi_verify_chain` 0 problems on both, a new raise on the old day chains clean.
- **A2 CAR number** (`ledger/0030`, `ledger/0031`): `YYMMDD-PPPPPP-AA-NNN` from the RECORD date; prefix per abattoir ('A' + 5 digits
  from a sequence: never re-used, never changed, made at the first raise if missing); one counter per abattoir + record date across all
  shifts and areas, in the database function `imi_car_number` under the advisory lock on abattoir + date; a taken number is skipped;
  NNN becomes 4 digits after 999 (21 characters). The same string goes to the built `car_number` and to `nc_detail.car_ref`; system-wide
  unique index on `car_ref` (C1). Lock order (rule 9): the sync program takes the abattoir + date lock BEFORE the record's lock for an
  `nc.raise` (`_locks_before_record`). The old test `test_car_number_is_date_area_running_number` now expects the prefix (by design).
  Tests: `test_car_a2_number` 11 (old numbering and old lock order put back: 9 of 11 fail; the other 2 test the migration directly:
  the two-connection race on `imi_car_number` and the `car_ref` uniqueness). Whole Django suite before A2's last fix: 527 of 529, the 2
  being the old number test (fixed) and a fingerprint failure caused by a NEW migration file written during the run (not a defect).
- **A3 issue, CAR print, register print** (`ledger/0032`, `ledger/0033`, `ledger/carviews.py`): phone message `nc.issue` (in
  `SIGNATURE_TYPES`), sent on the CAR's OWN day record: recipient type and name required (abattoir = the abattoir's name by default),
  a missing due date may be ADDED, a due date set at raise is never changed (`due_date_fixed`; database IMI32), finger signature on
  exactly what was shown (`car_hash` of the CAR lines from the record state; mismatch = `car_out_of_date`), optional paper CAR number;
  one issue per CAR; database: own record, inspector of the abattoir with a login (IMI31). Allowed after the close and under a stop;
  the Morning's fingerprint and state do not move. An FSA-staff user recipient gets an in-app line (no e-mail). Routes
  `GET records/<id>/cars/<nc_id>/print` (16 lines, B005 V3; "Internal: directed at FSA staff", not offered for hand-over) and
  `GET cars/register` (9 columns + recipient; filters; N6 "No" until closed); `?for=external` never shows an FSA staff name. Louis's
  second sheet, answer 4: an FSA staff member's NAME only for the regional manager in scope and the IMI manager (`STAFF_NAME_ROLES`;
  no VPH role exists in the code: ASSUMPTION); the phone's state shows the type only. Record state: `cars`. Phone: CARs list, issue
  screen ("issue when connected" offline). Manager page: CAR register + print. Permission sweep and the signed-out sweep extended.
  Tests: `test_car_a3_issue_and_prints` 16 (1 skipped placeholder "never superseded wording", needs A9); old code back: 15 errors of 15.
  Whole Django suite: **545 of 545 (1 skipped)**; Node repo 143 of 143; `next build` OK.
- **A4 receipt and reply** (`ledger/0034`, `ledger/0035`): `nc.receipt` and `nc.reply` (mode `entered_by_inspector_for_recipient`,
  database CHECK), on the CAR's own day record, offline allowed; root cause and corrective action required; corrected on, corrected by
  (text, never drawn like a signature), signed on the paper CAR yes/no; `round_no` (missing = 1), `counts` and `flags` fixed at arrival.
  A reply before the issue is stored (flag "arrived before the issue") and counts for round 1 when the issue arrives (R-N4). A reply typed
  by the FSA-staff recipient himself is stored, flagged, does not count (R5-D1). Dates flagged, never refused. Marks: "entered by the
  inspector for the recipient (type)" and "NOT signed by the recipient" on the phone (state `cars[].replies`), the CAR print (CA10 to
  CA13, marks) and register N7; "corrected n days late" (35-day invented example). Status "replied". Database: own record, inspector of
  the abattoir with a login (IMI30, IMI31), append-only, chained. Phone: reply screen and reply lines with the marks.
  Tests: `test_car_a4_receipt_and_reply` 10; old code back: 9 of 10 fail (the database-rule test needs only the migration).
- **A5 round 1, statuses, overdue, not issued, Follow-up box** (`ledger/car.py` `car_status`, `ledger/carviews.py`): statuses
  calculated on the server, in order withdrawn, closed, raised (not issued), issued, awaiting_check (Major/Critical with a reply), awaiting_review
  (Minor with a reply, or after an effective check); "replied" of A4 is replaced by these (A4 tests updated). Overdue = the SOUTH AFRICAN
  date is after the current round's due date and the round has no counting reply ("OVERDUE n day(s)"). "Raised, not issued, n day(s)";
  red (`not_issued_reminder`) from the 2nd calendar day (`NOT_ISSUED_RED_DAYS`, ASSUMPTION). Flags "date to be checked" and "late arrival"
  (earlier/unknown round, after close/withdrawal). Follow-up box (`follow_up` in the record state, `follow_up_box` on the Morning report):
  this abattoir's CARs of earlier days still to follow up, recipient TYPE only, marked "Not part of the signed Morning", outside the
  Morning fingerprint. Phone: earlier-day CARs (issue and reply on their own day record), reminder on the home screen. Manager: status words,
  overdue/not-issued in red. Tests: `test_car_a5_rounds_and_status` 8; old code back: 8 of 8 fail.
- **A6 due date change and withdrawal** (`ledger/0036`, `ledger/0037`, `people/0010`): phone `nc.due_change` (inspector, only while the
  CAR's day record is open AND the CAR is not issued; else `record_closed` / `car_issued`; database IMI33); website
  `POST records/<id>/cars/<nc_id>/due-change` (permission `nc.due_change` = ARM, RM; the CURRENT round of an issued CAR); the issue
  now carries the inspector's changed date (`imi_guard_nc_issue` REPLACED in 0037, not edited). Website `POST .../withdraw` (permission
  `nc.withdraw` = RM, IMI manager; Q3), kind "raised in error" / "to be replaced", reason required, any status incl. closed; database:
  never the raiser, never the FSA-staff recipient (IMI34, `own_car`); one per CAR; append-only, chained; nothing of the CAR is deleted.
  Prints/register: "WITHDRAWN, replaced by CAR ..." / "awaiting replacement" with kind, who, when, why (Louis's sheet 2, answer 3);
  "Replaces CAR ..." on the new one; N6 "Withdrawn". Replacement flags: not withdrawn "to be replaced", already replaced (stored, never
  refused). A withdrawn CAR is not issued (IMI35); a reply after withdrawal is stored, flagged, does not count; "awaiting replacement"
  stays in the Follow-up box. Manager page: Withdraw and New due date. Phone due-change screen NOT built (API only).
  Tests: `test_car_a6_due_change_and_withdrawal` 13; old code back: 14 failures + 2 errors over the 13 tests (subtests counted).
- **A7 check on site** (`ledger/0038`, `ledger/0039`): phone `nc.check` (effective yes/no, note, optional re-check reading judged
  against the limit given, R1 CHECK as the corrective-action re-check); "not effective" MUST carry a new due date (server
  `due_date_required`, database CHECK; the phone cannot send it without one) and starts round 2 with that date; only the current
  round's reply and check count; a check typed by the FSA-staff recipient himself is stored, flagged, does not count. Database: the
  shared follow-up guard (own record, inspector with a login). Register N9 / print "check on site". Phone: check screen.
  Tests: `test_car_a7_check_on_site` 7; old code back: 6 of 7 fail (the database-rule test needs only the migration).
- **A8 office review and close without reply** (`ledger/0040`, `ledger/0041`, `people/0011`): website `POST records/<id>/cars/<nc_id>/review`
  with a finger (or mouse) signature: `accepted` (closes; the CURRENT round needs a counting reply, and Major/Critical an effective
  counting check in this round), `returned` (reason + new due date: a new round), `closed_no_reply` (reason; register N6 "Yes (closed
  without reply)"). Permissions `nc.review` = ARM, RM, head office, IMI manager (D2 + Q1); `nc.close_no_reply` = RM, head office, IMI
  manager (sheet 2, answer 2). Database (IMI31, IMI34, IMI36, IMI37): role + scope + login; never the raiser, never the FSA-staff
  recipient; an FSA-staff CAR only by the RM in scope or the IMI manager (sheet 2, answer 1; head office and the ARM refused); the
  current round is worked out in SQL (1 + counting "not effective" checks + "returned" reviews); not on a withdrawn or closed CAR; an
  FSA-staff Major/Critical may be "accepted without on-site check" with a written reason (mark on the print and register). A reply
  after the close is stored, flagged, does not count; the CAR stays closed; a closed CAR can still be withdrawn (RM, IMI manager) and
  keeps its whole history. Manager page: Review form. Tests: `test_car_a8_review_and_close` 13; old code back: 12 of 13 fail (the
  direct-SQL raiser test needs only the migration).
- **A13 Morning report e-mail** (`alerts/0010`, `alerts/0011`, `alerts/mailer.py`): its OWN recipient list `ReportRecipient` (development
  seed: ONLY `morning-report@imi-dev.invalid`; the pilot's three addresses are for the live server with Louis's word), never the alert
  rules (the "*" rule never receives it). Queued by database triggers in the cause's transaction: Morning close -> "closed"; second
  signature (`morning.resign`) -> "updated"; APPROVED correction -> "updated"; nothing else. Sent by the mail helper through the SAME two
  locks (`assert_safe_backend`, `dev_guard_allows`); withheld while the report is out of date (retried); body: decision, findings, the
  day's CARs and the Follow-up box with recipient TYPES only (no recipient or corrected-by names). Manager page: "report not sent: Morning
  not closed" / sent / withheld / blocked. Tests: `alerts.tests.test_morning_report_mail` 8; old mailer back: 5 of 8 fail (the other
  3 pass on the old code by nature: the seeded list, the "*" rule receiving nothing, the network-mail refusal).
  Whole Django suite: **604 of 604 (1 skipped)**.
- **Q6 older site number flag** (Louis, 16 Nov 2026, sheet 2 answer 6; Fable QA R5-Q6): a day opened on a phone whose time was earlier
  than a new steriliser/hand-wash number set the same day KEEPS the older number (unchanged); the manager page now shows
  `older_number_flags` ("pre.ster: this day keeps 5 (the phone opened it before the number 8 was set); the regional manager decides").
  Display only. Tests: `people.tests.test_older_number_flag` 2; old code back: 2 of 2 fail.
- **A15 (part without browser)**: `core.tests.test_car_message_sweep`: every new phone message type (`nc.issue`, `nc.reply`, `nc.receipt`,
  `nc.check`, `nc.due_change`) by ARM, RM, IMI manager, head office, vet, PEO, caretaker (403 on the phone route), by an inspector of
  another abattoir (`wrong_abattoir`) and by an inspector of the abattoir (reaches the handler). The website routes are in the
  permission sweep (extended in A3, A6, A8). NOT done here (brief 12 rule 1, head agent's slot): the browser walks and the backup drill.
  Not proven against the old code (a sweep; on the base the types do not exist, so the last subtest would read "unknown_message_type").
- **Phone follow-up (A4/A6 screens)**: "The recipient took note" (`nc.receipt`) and "Change the due date" (`nc.due_change`, only shown
  while the day is open and the CAR is not issued) on the phone's CAR list; refusal words for `car_issued`, `car_withdrawn`. Built and
  compiled (`next build`), NOT tested in a browser (walks are the head agent's slot).

## A15 CAR browser walks, 17 Nov 2026 (Mac), walk agent, branch `batch-a-part-1` from `17bc8db`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/batchA-car-walks-agent-report-17nov.md` (OneDrive).

- Six walks (phone 360 x 800, manager 1280 x 800), shared helpers `tests-browser/car_walk.py`, all in `run-all-tests.sh`:
  `test_car_major_two_rounds` 52, `test_car_critical_gates_nothing` 36, `test_car_supplier_close_no_reply` 28, `test_car_withdraw_replace` 38,
  `test_car_fsa_staff` 50, `test_car_follow_up_offline` 30 checks. Every walk: no script errors, labels, the signed Morning's fingerprint
  unchanged by the CAR work. Bite proofs: walks 1, 4, 5, 6 failed or stopped on the old code; walks 2, 3, 6 with a deliberate wrong value.
- Defects found and fixed (test first, own commit): manager CAR forms unlabelled and refusals as codes (`1eec59f`); no replacement raise on
  the phone, reply offered on a withdrawn CAR (`d14149d`); an FSA-staff CAR issued from the phone lost the person named at the raise, so his
  own reply counted (`456399f`, Django `test_car_walk_fix_staff_person` 3 of 4 fail on the old code); "for outside FSA" left staff names on
  screen while reloading (`2126397`); a not-issued earlier-day CAR showed no due date and could not be issued from the reminder (`6adfc25`,
  `1660371`, Django `test_car_walk_fix_follow_up_due` 3 of 3 fail on the old code); end-to-end walk now drains the mail backlog (`b157578`).
- Full run (`scripts/run-all-tests.sh`): Django 621 OK (1 skipped); Node 141 of 143 (the 2 known .venv-link failures in gitignore.test.js);
  all 38 browser walks 0 failed; backup drill 0 failed.
- Open for Louis: the phone has no FSA-staff people picker (see the report).

## A9 the regional manager's 24-hour CAR correction, 17 Nov 2026 (Mac), build agent A9, branch `p2-a9` from `fe1902b`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/batchA-part2-a9-agent-report-17nov.md` (OneDrive).

- **A9** (`ledger/0060`, `ledger/0061`, `people/0030`; `ledger/carcorrect.py`): website `POST records/<id>/cars/<nc_id>/correct` by the
  regional manager in scope only (`nc.correct_24h`), never the raiser or the FSA-staff recipient, not on a withdrawn or closed CAR, only
  before 24 h after the raise's receipt (database clock: 23:59:59 accepted, 24:00:00 refused, IMI9A; the screen then offers "Withdraw and
  raise a new CAR"). Each correction is a new chained row with the whole new wording; the database writes the replaced wording
  (`previous`, hidden history shown on the managers' ledger view only). Level to Critical: `nc_critical_state` "open" and the Critical
  alert ONCE per non-conformance; from Critical: "closed", "level corrected by the regional manager"; `LineHold` untouched; "Critical
  open" worked out in chain order (hold, release, state rows). The corrected level counts in the status, the review (python and the
  replaced `imi_guard_nc_review`), the prints, the register (N5 note), the phone and the Morning report. "Revision n" line on a CAR
  corrected after its issue. Inspector (raiser and issuer) notified in-app. A3 placeholder (C2) made real: Django now runs with NO skip.
  Tests: `test_car_a9_rm_correction` 16 + the A3 test; old code back: all 17 fail (15 failures + 10 errors counting subtests).
  Walk `test_car_rm_correction` 46 checks; with `A9_BITE=1` it fails on the broken check. Django 637 OK (no skip); Node 141 of 143
  (the 2 known .venv-link failures).

## Batch A part 2, PICKLIST, 17 Nov 2026 (Mac), build agent PICKLIST, branch `p2-picklist` from `fe1902b`

NOT reviewed by Codex or Fable. Invented data only. Louis, 17 Nov 2026: "yes" to a pick list of that abattoir's FSA people on the phone's
Raise screen. Report: `Research/codex-review/batchA-part2-picklist-agent-report-17nov.md` (OneDrive).

- Back end (`711cf2b`): `GET api/v1/phone/fsa-people` (people/staff_list.py; permission `sync.morning` = inspectors only): per abattoir in
  the caller's own scope, the people who are active, have a login and hold TODAY an inspector or veterinarian assignment to that abattoir;
  never the caller; id, display name and role only. `?abattoir_id=` of another abattoir: 403; malformed: 422. A raise naming a person not
  (or no longer) on that list when it arrives is stored and flagged `recipient_not_on_list` (ledger/car.py), never refused. No migration.
  Tests: `people.tests.test_car_staff_picklist` 15 (12 of 15 failed before the code); permission sweep: recipe + 1 new test.
- Phone (`d0cb7dd`): lib/phone/staff.mjs (kept per person in the phone's store, key `staffList`; stale after 7 days; refetched with the sync
  at most hourly; deleted with the PIN lock-out), app/phone/staffpick.js (labelled select, 48 px; typed fallback "not linked to a person").
  Node: `tests-repo/phone-staff-picklist.test.js` 8.
- Walks (`afa69b4`): walk 5 now picks the person on the phone; new `test_car_staff_picklist` (41 checks); shared-phone walk: `staffList` per person.

## Batch A part 2 INTEGRATION, 18 Nov 2026 (Mac), integration agent, branch `p2-integrated` from `p1-fable-fixes` `127ff78`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/batchA-part2-integration-agent-report-18nov.md` (OneDrive).
Merged with `--no-ff`, one merge commit each, in this order: `p2-a11-a12` (d2a39a7), `p2-a9` (e061b49), `p2-a14-a3b` (8ff1178),
`p2-picklist` (ef2c3a5). Three branches wrote no section here; in short:
- **Fable fixes** (`p1-fable-fixes`, 12 commits; report `batchA-part2-fable-fixes-agent-report-17nov.md`): P1-1, P2-2, P2-3, P2-4, P3-1 to
  P3-5; `alerts/0060`, `ledger/0090`-`0093`.
- **A11, A12** (`p2-a11-a12`; report `batchA-part2-a11-a12-agent-report-17nov.md`): alert rules by province; the day-3 alerts job
  (`run_day3_alerts`, NOT scheduled); `alerts/0020`-`0022`.
- **A14, A3b** (`p2-a14-a3b`; report `batchA-part2-a14-a3b-agent-report-17nov.md`): the vet's check on site; the C015 print; the A002 note;
  `ledger/0070`-`0071`, `people/0040`; walk `test_car_vet_check`.
Integration work:
- Graph joins, no operation: `alerts/0100`, `ledger/0100`, `ledger/0101`, `people/0100`. One leaf per app afterwards.
- **`ledger/0102`**: `imi_guard_nc_review` and `imi_car_current_round` re-created with A9 (the corrected level) AND A14 (vet checks)
  joined; without it Django applied 0071 after 0061 and A9's rule was lost. Test `test_merge_joined_review_guard` (12, one per rule):
  2 failures + 1 error before; with an A9-only body put in on purpose, 2 errors + 1 failure (the A14 rules); 12 OK joined.
- Fixes found by the merge, test-first (`test_merge_part2_interactions`, 4 of 5 failed before): the vet's list reads the CORRECTED level
  and wording (`vetcheck.py`); the day-3 alerts name the CORRECTED level and area (`alerts/0101`).
- Fingerprints: only new files added (`migration_fingerprints --add-new`); no old fingerprint changed.
- Whole suite: Django 737 OK (no skip); Node 154 of 156 (the 2 known .venv-link failures); front end built; 41 of 41 walks 0 failed
  (940 checks); backup drill 0 failed.

## Fable part 2 fixes (FABLE-FIXES-2), 18 Nov 2026 (Mac), branch `p2-fix2` from `p2-integrated` `3d960f3`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/batchA-part2-fable-fixes-2-agent-report-18nov.md` (OneDrive).
Each fix test-first (the new test failed on the old code):
- **P1-1** (`8b2e7a3`): a follow-up line flagged "typed by the recipient" (reply, inspector's check, vet's check) no longer names the FSA
  staff member: `car.typed_line_by` -> `staff_name_field`/`may_see_staff_name`. Record state and the vet's list: "FSA staff"; managers'
  ledger view: the name only for the regional manager in scope and the IMI manager. Sweep: the raise flag "the raiser named himself as the
  recipient" (pairs with the register's N4) reads in neutral words except for those two. Test `test_fable2_fix_p1_1_recipient_typed_lines`
  (6; 6 failed before).
- **P2-1** (`498dc7d`, fingerprint `a76c27e`): a vet's check of a round with no counting reply is stored, flagged `check_before_reply`,
  never counts; `ledger/0110` (IMIF5) refuses a counting one. Vet list `may_check`; the page shows the button only then. Test
  `test_fable2_fix_p2_1_vet_check_needs_a_reply` (6; 5 failed before, the 6th is the control).
- **P3-1** (`4d67361`): the register's level filter reads N5 (the corrected level). Test `test_fable2_fix_p3_1_register_level_filter` (1).
- **P3-3** (`2f3f029`): `LedgerConfig.ready()` loads `carcorrect`, `vetcheck` and `readmodel` (the sweep found readmodel). Test
  `test_fable2_fix_p3_3_part2_hooks_loaded_at_start` (1; 8 hooks missing before).
- Walk `test_car_vet_check` extended (`219d8e4`): 46 checks; with the two fixes broken on purpose, 5 fail.
- Not fixed (Louis's word needed): Fable P3-2 and P3-4.
- Whole suite: Django 751 OK (no skip); Node 154 of 156 (the 2 known .venv-link failures); front end built; walks 40 of 41 passed, 0
  failed checks; `test_car_fsa_staff` timed out (20 s wait for the IMI manager's national register row). The same walk on the untouched
  base `3d960f3` against the same database: 1 pass, 2 time-outs at the same lines; HEAD: 1 pass, 4 time-outs. Server times equal (register
  for imi1: 5,6 s base, 5,5 s HEAD; 366 CARs in the shared development database). Backup drill 0 failed.

## UI items 1 and 2 (office page), 18 Nov 2026 (Mac), UI agent, branch `p2-ui` from `p2-practice` `e535a5d`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/batchA-part2-ui-agent-report-18nov.md` (OneDrive).
- **Item 1** (`45c6319`): an inspector who signs in on `/manager` reads "You are signed in as an inspector. Your work is on the phone
  page." with a link to `/phone` (before: "Today's mornings / Alerts: Could not load (403)."). Rule, front end only: `sync.morning` and
  neither `record.read` nor `vet.nc_check`; such a person's page asks for no manager list. Managers, head office, IMI manager and vets
  unchanged (the vet holds `record.read`, so `vetOnly` stays off for a seeded vet, as before). Walk `test_ui_inspector_on_office_page`
  (31 checks; 20 passed, 10 failed on the old page), added to `run-all-tests.sh`.
- **Item 2** (design only, no layout code changed): screenshots at 1 280 and 390 (gert, jana, erik) on a private copy of the practice
  seed (database `imi_ui`, ports 3510/3511; dropped afterwards, its access-rule entry taken out again). Proposal for Louis:
  `IMI/IMI - Office page layout proposal (18 Nov 2026).docx`; screenshots: `IMI/Research/office-page-screenshots-18nov/`.
- Whole suite: Django 762 OK (no skip); Node 154 of 156 (`.venv` ignore check; live pg_hba lists `imi_practice`, added by the practice
  copy this morning); front end built; 42 of 42 walks 0 failed; backup drill 0 failed.

## Fix batch 4 (small open items), 19 Nov 2026 (Mac), build agent FIX4, branch `p2-fix4` from `p2-ui` `9883ad0`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/batchA-part2-fix4-agent-report-19nov.md` (OneDrive).
Each item: test first, seen failing on the old code, one commit.
- **Item 1** (`2feb1a1`, Fable re-check 18 Nov P3-1, `car.py:209`): for a viewer who may not see the staff name, the three recipient
  flags (raiser is the recipient, person unknown, person not on the list) all read ONE sentence ("the FSA-staff recipient is to be checked
  by the regional manager"), so it no longer marks the raiser case. RM in scope and IMI manager still read the plain words.
- **Item 2** (`e51085a`, `fd96995`, Fable 17 Nov P3-7): the CAR register reads its CARs' rows in bulk (`car.bulk_loaded`; `critical_open`,
  `revision`, replies, checks, issue and raise rows, and the staff-name rule once per viewer and abattoir); every row identical to the
  per-CAR path (Django test compares them for imi, rm, arm, ho and the external print). Questions no longer grow with CARs (before: 668
  then 1 002 for the same test growth; now equal). Default window: CARs raised in the last 90 days PLUS every older CAR still open (not
  closed, not withdrawn); `older=1` = "Show older CARs" switch on the page; a caller's date_from/date_to replaces the window. Response gets
  `window`. New walk `test_fix4_register_window` (12 passed, 5 failed on the old page; 25/0 now). Tie-break `car_number` added to the order.
- **Item 3** (vet page at phone size): reproduced (screenshot `IMI/Research/fix4-screenshots-19nov/`): the vet sees the full 12-column
  register at 390 px, columns 17-78 px, page 14 913 px high. NOT built: it needs the table redesign or hiding the register from vets
  (the open `vetOnly` question); both wait on Louis.
- **Item 4** (`6850e47`, practice report Q2, Fable part 2 appendix `screens.js:709`): the record state and the Follow-up box line carry
  `recipient_linked` (yes/no, never who); the phone's issue screen then shows "linked to the FSA staff member picked when it was raised"
  instead of a required name box (the server already keeps the person and fills "FSA staff member"). Not an auto-fill of the NAME: the
  name may not be in the record state (Louis, 16 Nov, answer 4). Walk `test_car_fsa_staff` and `practice_walk.py` adapted (CHANGED ON PURPOSE).
- **Item 5b** (`d44350c`, A14 report finding 3): an inspector's check for an earlier or unknown round (or after close/withdrawal) raises
  "late arrival" for the regional manager, as the vet's already did.
- **Item 5c** (`b043be0`, Fable 17 Nov P3-8): the phone measures a reply or a raise as the server does (whole message, JSON, characters,
  cap 8 000) and keeps Save off with "shorten them by at least N characters" until it fits. New walk `test_fix4_long_text`.
- **Item 5a** (`6479127`, Fable re-check appendix; the twin of P2-1): an inspector's check of a round with no counting reply is stored,
  flagged `check_before_reply` and never counts; new migration `ledger/0130` (IMIF6, second BEFORE INSERT trigger on `ledger_nccheck`),
  fingerprint added, no older migration edited. A7's raw-SQL test replies first (CHANGED ON PURPOSE).
- Whole suite under the lock at `6479127`: Django 779 OK (no skip); Node 156 of 158 (the 2 known: `.venv` ignore check; live pg_hba lists
  `imi_practice`); front end built; 44 of 44 walks 0 failed; backup drill 0 failed.

## Fix batch 5 (Fable re-check of fix 4: P3-1 and P3-3), 19 Nov 2026 (Mac), build agent FIX5, branch `p2-fix5` from `p2-fix4` `299a1a7`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/batchA-part2-fix5-agent-report-19nov.md` (OneDrive).
Each item: test first, seen failing on the old code, one commit. P3-2 and P3-4 left as they are (as instructed).
- **Item 1** (`6d2d04c`, Fable P3-1): the register's default window (90 days + every older CAR still open) now also keeps an older CAR
  withdrawn "to be replaced" whose replacement was never raised (also when it was closed before the withdrawal). "Replaced" is ONE shared
  subquery `_replaced_q()` in `carviews.py`, used by the Follow-up box and the register (same test as `car.replaced_by`: a later CAR of
  the SAME abattoir naming it, not flagged). New test `test_fix5_item1_awaiting_replacement_window` (3 tests; old code: 5 failures + 1
  error). The phone's Follow-up box has no date window (every earlier day) and no other CAR list or count uses the 90-day window: no change.
- **Item 2** (`7098d6c`, Fable P3-3): with "Print for outside FSA" ticked, the register table carries a caption (prints with the table):
  "Shows CARs from the last 90 days (from <date>) and every older CAR still open. Tick "Show older CARs" for all."; with a date sent it
  names the dates; nothing when every CAR is listed. The register's `window` now also returns `date_from`/`date_to`. Tests: walk
  `test_fix4_register_window` extended (`print_window_walk`; old page: 31 passed, 4 failed; now 35/0) and Django
  `test_fix5_item2_window_dates` (old code: KeyError).
- Whole suite under the lock at `7098d6c`: Django 783 OK (no skip); Node 156 of 158 (the 2 known: `.venv` ignore check; live pg_hba lists
  `imi_practice`); front end built; 44 of 44 walks 0 failed; backup drill 0 failed. The runner exits 1 because of the 2 known Node failures.

## Fix batch 6 (Codex round 3: P1-2, P2-1, P2-2), 19 Nov 2026 (Mac), build agent FIX6, branch `p2-fix6` from `p2-fix5` `41d25f7`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/p2-fix6-agent-report-19nov.md` (OneDrive).
Each item: test first, seen failing on the old code, one commit. P1-1 (`frontend/app/manager/cars.js`) NOT touched (another agent).
- **Item 1** (`06a8671`, P1-2): on the phone a failed local save (enqueue() null) no longer closes a CAR form. `carActions()` and
  `saveThenClose()` in `lib/phone/car.mjs`; reply, check, receipt, due date change, issue (signature kept: SignaturePad un-busies when
  onDone returns false) and raise keep every field, clear busy, show "Do it again", allow retry. Correction request was already right.
  Node test `phone-car-save-failed` (old: import fails); walk `test_fix6_car_save_failed` (old phone 31 passed / 12 failed; now 48/0).
- **Item 2** (`d1f04d9`, P2-1): CA6 and the register's `due_on` = the current round's due date (before issue: `car.pre_issue_due`); when it
  differs from the issue's date the print adds `original_due_on` and the mark "Original due date: ... (signed at issue)". Test
  `test_fix6_print_current_due` (5 tests; old code 4 failures).
- **Item 3** (`f2c42f2`, P2-2): the day-3 job re-decides each candidate under the CAR day's advisory lock, outside the bulk snapshot, and
  inserts in the same transaction. New migration `alerts/0110` (`imi_car_round_due`; guard: current round's due date, alerted_on at least
  3 days after it, days_overdue exact, no counting reply). Fingerprint added (1 new line). Tests `test_fix6_day3_race` (8 tests; old code
  8 failures); A12 raw helper uses SA dates (CHANGED ON PURPOSE).
- Whole suite under the lock at `f2c42f2` (second run): Django 796 OK (no skip); Node 160 of 162 (the 2 known: `.venv` ignore check;
  live pg_hba lists `imi_practice`); front end built; 45 of 45 walks 0 failed; backup drill 0 failed. First run: 3 walks
  (withdraw_replace, fsa_staff, rm_correction) timed out; each passed alone and in the second full run (load average 21 at the time).

## P3 register option C (Louis, 19 Nov 2026: "I like c please"), 19 Nov 2026 (Mac), build agent P3C, branch `p3-registerc` from `41d25f7`

NOT reviewed by Codex or Fable. Invented data only. Report: `Research/codex-review/p3-registerc-agent-report-19nov.md` (OneDrive).
Each item: test first, seen failing on the old code, one commit.
- **Item 1** (`f4daa8d`, server): every register row gets `bucket` (needs_me / waiting / closed for THE VIEWER), `needs_reasons`
  (critical_open, overdue, not_issued, to_review, check_on_site, new_today, correction_open), `correction_open` (the correct route's own
  rule, now one shared function `carcorrect.correction_refusal`), `abattoir_name`, `days_overdue`; the response gets `counts`. New
  module `ledger/carneeds.py`. Constant number of queries kept (scopes and 24-hour windows read once per bulk read). Test
  `test_p3_register_c_needs` (10 then; old code FAILED, errors=130 in subtests). Gert on the design agent's practice data: 25 / 15 / 11,
  every one of the 51 CARs in the same list as the mock-up.
- **Item 2** (`4bb928d`, front end): the register is a list (three filter buttons with counts, search over all three lists, 12 lines at a
  time) and ONE open CAR with every field and button; 'Correct (24 hours)' only while `correction_open`; under 700 px list full screen,
  CAR full screen with Back. 12-column table removed; CAR print unchanged. `car_walk.mgr_row` now opens the CAR through the search and
  returns the open CAR; walks adapted (fix4, ui inspector, follow-up offline, rm correction, practice walk). New walk `test_p3_register_c`.
- **Item 3** (`0ab57a2`, Louis's added requirement): abattoir dropdown ('All my abattoirs' + the viewer's record.read scope; response
  `abattoirs`); narrows lists, counts and search. Tests `AbattoirChoiceTests` (4; old code errors=9), walk extended (77 checks).
- **Codex round 3 P1** (`57d34b9`): a CAR print asked for under one audience (inside/outside FSA) is never shown or printed under the
  other (generation counter + audience check + render only while print.external equals the tick). Walk `test_p3_print_audience`
  (14; on 41d25f7 and on 0ab57a2: 10 passed, 4 failed).
- Whole suite under the lock at `57d34b9`: Django 797 OK (no skip); Node 156 of 158 (the 2 known: `.venv` ignore check; live pg_hba lists
  `imi_practice`); front end built; walks 44 of 46 passed with 0 failed checks; `test_car_fsa_staff` and `test_car_rm_correction` stopped
  at the same later line (`ledger-<record>` button: "Today's mornings" still "Loading..." after 20 s on the crowded development database);
  the SAME walk on the untouched base `41d25f7` against the same database stops at the same line. Backup drill 0 failed.

### Second round (Fable NO-GO on register C), 19 Nov 2026 (Mac), same branch, from `f67bff6`

NOT reviewed by Codex or Fable. Fable review: `Research/codex-review/batchA-fable-review-registerc-19nov.md`. Each claim checked; all three P2 confirmed.
- **P2-3** (`daaeb19`): a closed or withdrawn CAR whose Critical is still open stays under 'Needs me' (`critical_open`) for every
  follow-up role. Test `ClosedCriticalStillOpenTests` (old code: 8 subtest failures).
- **P2-1, P2-2, P3-1/2/3/4/7** (`b3fdab5`, one commit: same file): full register table back as a PRINT-ONLY table (walk fix4 checks the
  print medium: old page 10 failures, now 45/0); phone tap brings the register section into view and focuses Back, Back focuses the line
  (old page 3 failures); open CAR never switches under a form or at the refresh (new walk `test_p3_stable_selection`, old page 2
  failures, now 15/0); default list followed; attention flags and overdue said on the line; dropdown reset when out of scope.
- **Item 5, partial** (`25b7862`): the list views skip the day's CAR list (car_state) they never show. 150 records: 6,46 s -> 2,45 s.
  Still about 33 questions per record and 3 per CAR: no full bulk read (plan in the report).
- **Louis 19 Nov 2026: correction window 72 hours** (`bd904f3`): one constant `CORRECTION_WINDOW_HOURS = 72`; database guard replaced by
  new migration `ledger/0150`; every word built from the server's number.
- Whole suite under the lock at `bd904f3`: Django 804 OK (no skip); Node 156 of 158 (the 2 known); front end built; 47 of 47 walks 0
  failed (`test_car_fsa_staff` 59/0 and `test_car_rm_correction` 46/0 now finish); backup drill 0 failed. Runner exits 1 (the 2 Node).

### Third round (Fable re-check GO with 8 P3; head agent: P3-1 blocking), 19 Nov 2026 (Mac), same branch, from `1be39fa`

NOT reviewed by Codex or Fable. Re-check: `Research/codex-review/batchA-fable-recheck-registerc2-19nov.md`. No git stash used.
- **P3-3 + item 4 server** (`d6cdfd4`): an old CAR closed or withdrawn while its Critical hold is unreleased stays in the default 90-day
  window (old code: 2 failures); exact 72 h 00 through the route refused, correction_open false (pins existing behaviour; passed already).
- **P3-1, P3-2, P3-4** (`2bbc2c6`): no inside row under the outside tick (forms bound to their audience; a tick switch closes forms);
  print rules (one CAR print only, else only the register table; 'Print the register' button); register print follows the abattoir
  dropdown and names it (Louis 19 Nov 2026). Walks: print_audience 5 steps (old: 2 failures, now 20/0); new print_media (old 14/20, now 34/0).
- **Item 4 walk** (`795e491`): fix4's outside-FSA check compares the walk's own staff CAR (49/0).
- Whole suite under the lock at `795e491`: Django 806 OK (no skip); Node 156 of 158 (the 2 known); front end built; walks 47 of 48 with
  0 failed checks; `test_car_fsa_staff` stopped again at line 172 ('Today's mornings' still Loading, 274 records of today in imi_dev,
  manager/today 4,9 s in-process); same line as round 1 on the base code. Backup drill 0 failed.

## Real sign-in, back end (S1 to S5), 19 to 23 Nov 2026 (Mac), build agent P3-SIGNIN, branch `p3-signin` from `41d25f7`

NOT reviewed by Codex or Fable. Invented data only. Design: `Research/design-real-signin-and-pilot-database-19nov.md`; Louis's answers
of 19 Nov (passwords first; the ID number as the LOGIN NAME; RM/ARM manage inspectors, IMI manager all, CEO everyone; real names for
the rehearsal; Ethan runs the first account with Petrus present, Petrus and Louis hold the backup key). Each item: test first, seen
failing on the code before it, own commit. Migrations people/0110 to 0118 only (fingerprints added with --add-new; none edited).
- **S1** (`e122548`, fix `81d69e1`): password rules (10 / 12 characters, Django's common, numeric and similarity checks, never the
  login, part of an ID number or one's own name; no forced symbols or changes; PBKDF2 named); 15-minute wait per login name kept plus
  20 per caller address (X-Forwarded-For believed only from 127.0.0.1; a loopback-only address is never one wait for all); never a lock;
  `GET manager/accounts/warnings` after 10 wrong tries in 24 h (accounts.read, people/0111); phone pass 90 days at most; Person.active
  or User.is_active off = every pass and office session refused at once; phone sign-out also cancels the device; IMI_ENV only
  ''/development/pilot/production; pilot/production need an https IMI_PUBLIC_ORIGIN and get secure cookies, https redirect, HSTS 1 day;
  IMI_REHEARSAL=1 only on imi_rehearsal. Login names with a 6-digit run shown and logged as '...1234'; the slow-down table keeps a
  keyed fingerprint. Test `test_s1_password_rules_and_sessions` (21 of 29 failed on 41d25f7). Fix `81d69e1`: the whole suite found
  that a vet listed without a login got 401 instead of 403 (ledger A14 test); the session check now reads only the two switches.
- **S2** (`894432b`): account routes under `manager/accounts` (list, options, new, detail, switch-off/on, phones cancel, roles give/end),
  who-may-manage-whom in `people.accounts`; role `ceo` (people/0112; reads all, manages all, decides nothing); `people_accountevent`
  written by DATABASE triggers on person, assignment, device and auth_user (people/0113, 0114), append-only, own chain,
  `imi_verify_account_chain()`; people, assignments, phones never deleted. Test `test_s2_account_management`.
- **S3** (`526298e`): one-time set-up codes (people/0115, 0116): issue `manager/accounts/<id>/setup-code`, use `auth/setup-code` (fifth
  open door); 8 characters, shown once, hash only, 24 h, once, a new one cancels the old, use cancels every phone and session;
  `people.signin.open_door`. Test `test_s3_setup_codes`.
- **S4** (`fea9808`): `manage.py first_account` (refuses when accounts exist unless --additional with a reason; asks for the operator's
  full name; no password; one code shown once; the backup-key note). Test `test_s4_first_account` (8 of 9 errored on 526298e).
- **S5** (`c6a7583`, follow-up `ff5be76`): `people_databasekind` set once (people/0117, 0118); the database refuses a row of the other
  kind and every person or abattoir row while unmarked; the program refuses to start when IMI_ENV / IMI_DB_KIND and the mark disagree
  (middleware `people.dbkind`); doors read the mark; `set_database_kind`, `pilot_load` (people.csv, optional abattoirs.csv; dry run;
  --apply), `scripts/rehearsal-create.sh` (stops before making anything while pg_hba.conf has no line for the database); test runner
  marks the test database 'invented'; drill checks the account chain. Test `test_s5_database_kind`. Four older tests that wrote a real
  row into the made-up test database now force it in with the rule off (CHANGED ON PURPOSE).
- **Walk** `test_signin_real_switch_off` (`395d460`, fixed `997031c`): added to run-all-tests.sh; 22 passed, 0 failed.
- Whole suite under the lock (23 Nov 2026, clean imi_dev): Django 901 OK (no skip); Node 156 of 158 (the 2 known: `.venv` ignore check;
  live pg_hba lists `imi_practice`); front end built; 45 of 45 walks, 0 failed checks; backup drill 0 failed. The runner exits 1 because
  of the 2 known Node failures. Two earlier whole runs (19 Nov, on the shared imi_dev full of other agents' days) had 1 and 4 CAR or
  register walks time out or miss rows; not seen on the clean database; the cause was not confirmed.
- INCIDENT (19 Nov): `git stash` is shared by every worktree; this agent popped the register agent's stash and it popped this agent's.
  Their change was taken out of this tree and their stash entry put back; this agent's auth.py fix was re-applied by hand and its own
  entry dropped. No stash used afterwards.

## Open after Fable 23 Nov 2026

From the Fable read-only review of 23 Nov 2026 (`Research/codex-review/batchA-fable-signin-and-registerc3-23nov.md`). Fix batch 7
fixed P2-1, P2-2, P3-1, P3-2, P3-5, P3-9 and A-P3-2 (entry below). These stay OPEN, on purpose, until decided or done:

### Before real people sign in (the pilot server): checklist
1. **P2-3, the wait per caller address depends on the server.** Django believes `X-Forwarded-For` only when the call comes from this
   server itself (every call through the front end does), and takes the right-most address that is not this server. So the https
   proxy in front of the pilot MUST **set (overwrite) `X-Forwarded-For` with the real caller's address and drop any value the caller
   sent himself**. If nothing sets it, every caller looks like 127.0.0.1 and the 20-per-address wait never applies; if a caller's own
   header is passed on, he can change address on every try or put an office's address under a 15-minute wait. The 5-per-login-name
   wait holds either way. How Next.js 16.4.6 passes the header on its rewrite is not confirmed (Fable could not confirm it; not tested here).
2. **Prove it** once the proxy is set up: make ONE wrong sign-in through the public https address (an invented login name, never a real
   person's ID number), then read the newest `people_loginattempt` row: `source` must be the real address of the computer used, not
   127.0.0.1 and not a value typed into the header. Then send one wrong sign-in with a made-up `X-Forwarded-For: 192.0.2.1` header:
   `source` must again be the real address. Write the result in this log.
3. **Added after the Fable re-check (23 Nov 2026):**
   - a proxy on ANOTHER machine (not this server) is then "the caller" for everybody: Django sees the proxy's address, believes no
     forwarded header from it, and 20 wrong tries by anyone would make EVERYONE wait 15 minutes. The proxy must run on this server.
   - prove the per-address wait from TWO different networks (for example the office line and a phone's mobile data): two wrong
     sign-ins must show two different `source` addresses in `people_loginattempt`.
   - Django listens on 127.0.0.1 only (never on an outside address), so nothing reaches it except through the front end and proxy.
   - **P2-A condition:** no phone that ever held the OLDER phone page (before fix batch 7) is used for real work until it has opened
     the page again WITH SIGNAL once (the server now refuses the older page: code client_too_old; the new service-worker cache
     imi-phone-v2 drops the older saved copy). Check each pilot phone once before real people sign in.
4. Only then: the real sign-in may be opened to real people (Louis's word, after a Codex GO).

### Other open points (not built; decide or schedule)
- **P3-3, design trade-off of the wait per name:** someone who knows a login name can keep that person under the 15-minute wait by
  typing 5 wrong passwords every 15 minutes (never a permanent lock, by design). Say so in the design; the regional manager's warning
  line (10 wrong tries in a day) is the signal. No change made.
- **P3-7, the start-up mark check runs only in the web program:** most `manage.py` commands do not check the real / made-up mark
  (the database's own rules still refuse a row of the wrong kind). Not built.
- **P3-8, the account history does not cover the role table** (`people_approle` / role permissions); also a Django password re-hash
  writes "changed outside the program", and the history fingerprint joins its fields with `|` unescaped. Not built.
- **P3-10, back-dating a role:** `valid_from` may be in the past on give-role and new-account; decide whether that is allowed. Not built.
- From the Fable re-check of fix batch 7 (23 Nov 2026), not built: P3-3 (when the old key and the person's own key hold the same
  day, the old key's copy wins in applyOwnerMap; the comment "nothing overwritten" is not quite true), P3-6 (the sign-in box may be
  remembered by the browser, autoComplete="username": test on a real shared phone), P3-8 (the switch-off's code cancel shares the
  switch-off's transaction: if it fails the switch-off fails with a 500; an expired unused code also gets a "cancelled" history line),
  P3-9 (the password rule joins all the password's digits, so birth dates are refused, as intended; its message says "ID number" for
  any login with 6+ digits), P3-10 (first_account with no terminal: getpass reads standard input and may echo; empty input ends in a
  traceback), P3-11 (staff_list.py:52, site_settings.py:118 and the ledger routes still call uuid.UUID(str()) on URL ids directly).
- Also not built in fix batch 7 (named so they are not lost): P3-4 (ending a role "today" works until midnight; a future role cannot be
  ended before it starts; the end date can be moved later while history says role_ended), P3-6 (the people list runs several queries
  per person: slow at a few hundred inspectors), A-P3-1 (Ctrl+P prints only the CAR register while that section is on the page),
  A-P3-3 (a lowered Critical whose hold never gets a release keeps an old CAR in the default list).

## Fix batch 7 (Fable read-only review of 23 Nov 2026: P2-1, P2-2 and cheap P3s), 23 Nov 2026 (Mac), build agent FIX7, branch `p3-fix7` from `5f4b548`

NOT reviewed by Codex or Fable. Invented data only (the ID number in the tests is the well-known sample number; no test prints it in
full). Each item: test first, seen failing on the code before it, then the fix, own commit. No migration added or edited.
- **Item 1, P2-1** (`77e5f01`, walk steadied `0f09624`): auth/login, auth/me, setup and the set-up code answer no longer carry
  `login_name` (person_id and login_hint stay). The phone keys its outbox, day partitions and staff list on `p:<person_id>`; the
  "waiting from another sign-in" line shows the display name (an older owner: last 4 digits). A phone with the older code's data:
  on opening, every login name kept as an owner (sign-in, days, outbox incl. refused and held messages, staff list) becomes a salted
  fingerprint `h:...` (salt `ownerSalt`, random per phone) in one save; the person claims it under his person id at his next
  sign-in. Nothing unsent is lost; if that save fails the old keys still work. Tests: `P21NoLoginNameToThePhoneTests` (2),
  `tests-repo/phone-owner-key.test.js` (8), walk `test_fix7_phone_owner_migration` (18 checks, new, in run-all-tests.sh); walks
  `test_codex_f1_shared_phone` and `test_review_outbox` CHANGED ON PURPOSE (display name, not login name; person-id keys).
  Limit: a salted SHA-256 of an ID number can still be brute-forced by someone holding the phone and its salt (ID numbers are few).
- **Item 2, P2-2** (`8aafe33`): `normalise_login` before the look-up (sign-in and set-up code doors; `normalise_digits` in
  pilot_load and new account); 6+ digits ANYWHERE = masked to the last 4 digits and fingerprinted; a typed name that is not a
  login-name shape is logged only as `#<fingerprint> (...last 4)` and stored only as the fingerprint. Tests `P22TypedIdNumberTests` (7),
  `P22PilotLoadTests` (1).
- **Item 3, P3-2** (`b3164d3`): a password's digits alone are also checked against the login name's ID digits ("80.01.01 koei").
  Test `P32PasswordIdPartTests` (2).
- **Item 4, P3-5** (`7225724`): switch-off cancels the live set-up code (history line `setup_code_cancelled` with the switch-off reason).
  Test `P35SwitchOffCancelsTheCodeTests` (2).
- **Item 5, P3-1** (`d408f63`): `first_account` asks for the login name, hidden and twice, when `--login` is left out. Test
  `P31FirstAccountAsksForTheLoginTests` (3).
- **Item 6, P3-9** (`36c1404`): ids in the accounts URLs must be plain ASCII (`url_uuid`, `url_int`); before, "²" gave a 500 and
  a person or phone id in Arabic-Indic digits FOUND the real record. Test `P39AsciiIdsInTheUrlTests` (3).
- **Item 7, A-P3-2** (`aba36cf`): the open CAR dropping off the list closes its print box. Walk `test_fix7_print_drops_with_car`
  (11 checks, new, in run-all-tests.sh).
- **Item 8, P2-3** (`dc33646`): no code; checklist and open points under "Open after Fable 23 Nov 2026" above.
- Whole suite under the lock (23 Nov 2026), third run: Django 957 OK; Node 168 of 170 (the 2 known: `.venv` ignore check; live
  pg_hba lists `imi_practice`); front end built; 52 of 52 walks clean (1 296 checks + the health page's 3); backup drill 0 failed.
  The runner exits 1 because of the 2 known Node failures.
- The first whole run had Django 3 failures (not identified: the runner deletes each stage's output; a full Django re-run straight
  after was 957 OK), test_car_fsa_staff timed out waiting for a new day's ledger line, and the new migration walk failed once
  (cause found and fixed in `0f09624`). imi_dev was then dumped (`~/imi-dev/backups/imi_dev-BEFORE-CLEAR-20261123-081103.dump`,
  2 209 955 bytes) and dropped and recreated under the lock (Louis's standing yes). MISTAKE: the recreate left out the form, so the
  second whole run failed in every walk; form v1 was published again (`form_load ... --publish`) and the third run was clean.
- Not done: P3-3, P3-4, P3-6, P3-7, P3-8, P3-10, A-P3-1, A-P3-3 (listed above); P2-3 needs the pilot server.

## Fix batch 8 (Fable re-check of fix batch 7: P2-A and P3-1, 2, 4, 5, 7), 23 Nov 2026 (Mac), build agent FIX7/8, branch `p3-fix7` from `57b1500`

NOT reviewed by Codex or Fable. Invented data only. Each item: test first, seen failing on the code before it, own commit. No migration.
- **Item 1, P2-A** (`c489fb1`): (a) the phone page treats a kept sign-in with no owner key as not signed in (the sign-in form); with
  no owner nothing is sent (sendableBatch) or added (withMessage, enqueue). (b) The phone sign-in, the phone set-up code and every
  call with a phone pass need the page mark `X-IMI-Phone-Page: 2` (people/auth.py PHONE_PAGE_MARK); without it: code
  `client_too_old`, "open this page again with signal" (426 at the doors, 401 with a pass; the pass is not cancelled). The new page
  sends the mark on every call and reloads itself once on that answer. The service worker cache is `imi-phone-v2`; older
  `imi-phone-*` caches are deleted when it takes over. Decided: the whole phone-pass set, not only sync: an older page holding the
  new page's pass could otherwise still send. (c) Tests: `people.tests.test_fix8_fable_recheck` (5; 4 failed on 57b1500),
  `tests-repo/phone-owner-guard.test.js` (3), walk `test_fix8_older_page_signin` (14 checks; failed on 57b1500). Every Django test
  client, the browser harness, `test_dropped_connection`, `smoke_api.py` and `practice_seed.py` now send the mark (CHANGED ON PURPOSE).
  NOTE: the practice copy (3500/3501) was not touched; when it is next rebuilt from this code its server and phone page change together.
- **Item 2, P3-1** (`cbde5c5`): `store.getOrPut` makes ownerSalt in one IndexedDB transaction; after the change-over save the salt is
  read again and another tab's is adopted. Walk `test_fix8_two_tabs_salt` (10 checks; 3 failed on c489fb1, with tab 1's first SHA-256
  slowed by a test hook so tab 2 opens inside its window).
- **Item 3, P3-2** (`60a4bda`): the change-over also strips person.login_name from the kept `setup` copy. Test
  `tests-repo/phone-setup-copy.test.js` (failed on cbde5c5); the fix 7 migration walk now checks it too.
- **Item 4, P3-4** (`d943672`): the sign-in keeps the claim (fingerprint of the typed login) until the claimed work and the sign-in
  without its claim are saved in ONE transaction; a failed save changes nothing, shows the red line, and the next opening tries again.
  Test `tests-repo/phone-claim-retry.test.js` (3; failed on 60a4bda).
- **Item 5, P3-5** (`a2d5290`): comments say plainly the fingerprint is a stop-gap against casual viewing, not protection against
  someone holding the phone. No program change.
- **Item 6, P3-7** (`f5c55cd`): KEPT_KEYS names `forms` and `ownerSalt`. It is a description only (nothing is cleared from it); the
  PIN lock-out deletes auth, pin and staffList and keeps work, forms and the salt, which is right. Test `phone-kept-keys.test.js`.
- **Item 7** (`3ae7c2e` and this entry): the checklist above.
- Whole suite ONCE under the lock on a clean imi_dev (dumped to `~/imi-dev/backups/imi_dev-BEFORE-CLEAR-20261123-091708.dump`,
  1 190 020 bytes, dropped, recreated, migrated, form v1 published): Django 962 OK; Node 175 of 177 (the 2 known: `.venv` ignore
  check; live pg_hba lists `imi_practice`); front end built; 54 of 54 walks clean (1 321 checks + the health page's 3); backup drill
  0 failed. The runner exits 1 because of the 2 known Node failures.
- Not done: P3-3, P3-6, P3-8, P3-9, P3-10, P3-11 (listed above).
