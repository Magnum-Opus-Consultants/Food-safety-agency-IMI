# IMI Platform (the server side)

IMI is FSA's Independent Meat Inspection platform: inspectors at the abattoirs report to FSA, and FSA sees what
happens on the ground. This folder is the **server**: the program and the database it talks to. The first slice
is the **red meat Morning** (the inspector's pre-operational check, the ante-mortem check, the "may / may not
commence" decision, non-conformances, and the closing of the Morning).

**Technology (Louis, 12 Nov 2026):** the front end is Next.js (React), the back end is Django (Python) with the Django REST
framework, the database is PostgreSQL. The two sides are separate programs; Next.js talks to Django only through the
REST interface (`/api/...`). The first version of item 1 was written in Node and is kept, not deleted, in
`_archive-node-item1/` (and in git as the tag `node-item1-4d0cfbe`).

Status (13 Nov 2026): **slice 1 items 1 to 15 are built** (the red meat Morning: set-up, the form as data, the rules,
the ledger and sync, sign-in and the permission wall, decisions and holds, the Production lock, alerts, the manager page,
the phone page, sync hardening, first change wins, close and corrections, the sweep and the drill). **Nothing is reviewed
by Fable or Codex yet (items 16 and 17); nothing is ticked.** The red meat Morning form is a PLACEHOLDER from the demo
until McAuley's form arrives. Only invented data will ever be used until the pilot, and only with Louis's word before
each release. Deviations from the design: `IMI/Research/_backend-12nov/05-build-deviations.md`.

The design is in `IMI/Research/_backend-12nov/03-slice1-design-red-meat-morning.md` (sections 2 to 9).

## Where things live (two copies of the code, one database)

| What | Where | Rule |
|---|---|---|
| **Master** (the safe copy, source files only) | `IMI/Platform/` on OneDrive (a git repository) | Nobody edits here. Only `scripts/push-to-master.sh` writes into it. No `node_modules`, no database, no dump, no secret. |
| **Working copy** (where the work happens) | `~/imi-platform` on the Mac (outside OneDrive) | All editing, `npm install` and running happen here. |
| **Local test database** | `~/imi-dev/pgdata`, port **5434**, database `imi_dev` | A new, separate PostgreSQL. It is NOT Meat Factor X's database (that one is on port 5432 and is never touched). |
| **Private settings** | `~/imi-dev/.env` (mode 600) | Holds the database password. Outside OneDrive, never in git. |
| **Recovery copies** | `IMI/Platform/_bundles/` | One bundle (the whole history in one file) per push. If OneDrive ever damages the master's `.git` folder, rebuild from the newest bundle. |

## How to run it (on the Mac)

The database is started and stopped by hand. Nothing starts by itself, there is no login item and no schedule.

```
cd ~/imi-platform
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt   # once only: the program's own libraries
sh scripts/db-create.sh     # once only: makes the new database and the private settings file
sh scripts/db-start.sh      # start the database (port 5434)
sh scripts/db-status.sh     # is it running? (also shows that Meat Factor X's server on 5432 is not ours)
sh scripts/run-django.sh migrate                        # bring the database up to date
sh scripts/run-django.sh runserver 127.0.0.1:3470       # the program: http://127.0.0.1:3470/api/healthz
sh scripts/run-django.sh test --noinput                 # the Django tests (need the database running)
node --test tests-repo/*.test.js                        # the repository and database-rule tests
(cd frontend && npm install)                            # once only: the front end's libraries
sh -c 'cd frontend && IMI_DJANGO_URL=http://127.0.0.1:3471 npx next build' && python3 tests-browser/test_health_page.py   # the real-browser test (starts its own servers on 3471 and 3481)
(cd frontend && npm run dev)                            # the front end by hand: http://127.0.0.1:3480 (Django must also be running on 3470)
sh scripts/run-all-tests.sh                             # EVERY suite: Django, Node, all browser tests, the backup drill
IMI_SEED_PASSWORD=<typed, 16+ characters> sh scripts/run-django.sh seed_invented   # invented people (password never shown)
sh scripts/run-django.sh form_load formdefs/data/RM-MORNING-v1.json --publish      # the placeholder red meat Morning form
IMI_ENV=development sh scripts/run-django.sh runserver 127.0.0.1:3470              # development sign-in exists only with IMI_ENV=development
IMI_ENV=development sh scripts/run-django.sh run_mailer --once                     # alerts to the development test inbox (files in ~/imi-dev/mail-catcher)
python3 scripts/backup_drill.py                         # dump, restore into a scratch database, compare, verify the chain, drop the scratch
sh scripts/db-stop.sh       # stop the database
```

The front end: `/phone` (the inspector's phone page, works with no signal) and `/manager` (the regional manager's page).

## Getting the work safely to OneDrive

After committing in `~/imi-platform`, run `sh scripts/push-to-master.sh`. It refuses if the master has been
changed by anyone, pushes, and writes one bundle. It never deletes anything.

## The folders

- `backend/` the Django program: `imi/` settings; `core/` health, the permission wall, the sweep; `people/` who and where, sign-in;
  `formdefs/` forms as data (`data/RM-MORNING-v1.json`, the placeholder); `rules/` the Morning rules (and `twins.json`, the 173
  phone checks classified); `ledger/` the day, the ledger, sync, decisions, holds, Production lock, conflicts, close and corrections;
  `alerts/` alerts and the mail helper; `reports/` reporting (28 Nov 2026: daily totals derived from the ledger by `report_worker`,
  `report_rebuild`, the report API under `/api/v1/manager/reports/`, PDF / Excel / Word on A4). `requirements.txt` with exact versions
  (the reporting libraries openpyxl, python-docx and reportlab were added 28 Nov 2026; pure pip wheels, no system packages).
- `shared/rules-vectors.json` the test vectors both rule sets (Python server, JavaScript phone) must pass.
- `frontend/` the Next.js program (item 1b): one page, `next.config.mjs` sends `/api/...` to Django. Exact versions: next 16.4.6, react and react-dom 19.3.1.
- `tests-browser/` the real-browser tests (Playwright from Python, the Mac's own Python).
- `tests-repo/` the tests of the repository rules and the database's access rules (Node's test runner).
- `scripts/` the database, run and push scripts. `db/` the database settings templates.
- `_archive-node-item1/` the first, Node version of item 1. Kept, not deleted; Louis decides if it goes.
- `tasks.md` the 17-item task list: an item is ticked only after a Codex GO. `BUILD-LOG.md` what was run and what came back.

## Rules that bind this project

Nothing is deleted without Louis's word. Nothing is sent to anyone. No real inspector, abattoir or person data
anywhere. The web address and the database listen on this Mac only (127.0.0.1). Passwords are never written into
a file in the repository, a log or a page.
