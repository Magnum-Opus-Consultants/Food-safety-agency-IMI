# IMI Platform: slice 1 task list (red meat Morning)

Source: `IMI/Research/_backend-12nov/03-slice1-design-red-meat-morning.md`, section 9.

**A box is ticked ONLY after a Codex GO for that item (or the whole slice).** Built but not reviewed is not ticked;
it carries a note instead. Louis's rule: at most 3 Codex rounds per count; a new count only on his word.

Item 0 (the design and its Codex design review) is outside this list.

| Done | # | Item (its own commit) | Notes |
|---|---|---|---|
| [ ] | 1 | Repository, `~/imi-platform`, the new `imi_dev` cluster, migration runner, test harness, `/healthz`, one test that fails then passes | Built 12 Nov 2026 (Mac) in Node, REDONE in Django the same day after Louis chose Next.js + Django + PostgreSQL; NOT reviewed by Codex |
| [ ] | 1b | The Next.js front-end skeleton: one page that shows the program's health through the REST interface, its test | Built 12 Nov 2026 (Mac); real-browser test 8/8; NOT reviewed by Codex |
| [ ] | 2 | Set-up tables (abattoir, line, role, permission, person, assignment, device, session) and the invented seed tool | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 42 tests (people 24, fingerprints 3); 5 fail on broken code |
| [ ] | 3 | Form tables, the red meat Morning version 1 as a data file, freeze trigger, `GET /forms/...`, swap test | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. v1 = PLACEHOLDER content from the demo (McAuley's form not received). Django 64 tests (forms 22); 8 fail on broken code |
| [ ] | 4 | The shared rules module (R1 to R8, R12, R14 as pure functions), test-first from the 173 phone call sites | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Twin count FIXED: of 173 phone call sites, 128 are server rule twins (item 4: 38, item 7: 56, item 8: 27, item 9: 7), 36 phone-screen only, 9 later slices (backend/rules/twins.json). Python rules + JS phone port pass the same vectors |
| [ ] | 5 | The ledger: day record, receipts, entries, readings, the chain, append-only guards, `day.open`, `entry.set`, `POST /sync`, `verify_chain` | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 112 tests (ledger 32); guards proved by breaking them |
| [ ] | 6 | Development sign-in, sessions, route registry, deny by default, scope filter | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 137 tests; 5 fail on broken code; run for real over HTTP |
| [ ] | 7 | Decision, resolution, non-conformance, line hold and release (R7 to R11, R15) with database guards | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 168 tests; all 56 item-7 phone twins named; 16 fail with the DB guards removed; run for real over HTTP |
| [ ] | 8 | The Production lock and the probe entry kind (R13, R14) | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 178 tests; all 27 item-8 phone twins named; program and DB lock each proved |
| [ ] | 9 | Alerts: triggers, delivery rows, mail helper, catcher, dev guard, retries (R16) | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 195 tests; all 128 server rule twins now named; 20 of 20 alerts to the test outbox; no mail leaves the Mac |
| [ ] | 10 | Manager page, read-only parts | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 206 tests (11 manager routes); real-browser test 21/21 |
| [ ] | 11 | The phone page: local store, outbox, service worker, PIN lock, status lines, "NOT SENT", shared rules | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Repo tests 36 (phone outbox 10); Django 207; real-browser phone test 41/41 incl. offline reload |
| [ ] | 12 | Sync hardening: backoff, urgent ordering, dropped-connection cases, clock rule, 200-message test (R17) | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 213; repo 38; dropped-connection browser test 20/20 (3 cut points at the wire, 2 through the phone page) |
| [ ] | 13 | "First change wins" and held conflicts, the manager's settle buttons | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 223 (conflicts 11); browser: settle 14/14, phone 41/41 and manager 21/21 re-run. 13 Nov: settlement trigger now checks the case belongs to the record (ledger/0013) |
| [ ] | 14 | Morning close, correction requests, approval, history, notification line (R18) | Built 12 Nov 2026 (Mac); NOT reviewed by Codex. Django 235 (close and corrections 12); browser close-and-correction 20/20; regressions re-run green. Question 3 for Louis (re-deciding after a correction) |
| [ ] | 15 | The permission and scope sweep, backup and restore drill, one full end-to-end Playwright walk, this task list | Built 13 Nov 2026 (Mac); NOT reviewed by Codex. Sweep: every route x 11 callers; backup drill passed; end-to-end walk 41/41; all suites green (scripts/run-all-tests.sh) |
| [ ] | 16 | Fable once on the whole slice, fixes | Not started |
| [ ] | 17 | Codex once on the whole slice (later rounds only on changed lines; stop after round 3) | Not started |

Gate G1 (deploying to Data Keepers) is not on this list: it needs the tech team's answers, a Codex GO and Louis's word.

## The phone twins (fixed in item 4, 12 Nov 2026)

Of the 173 phone call sites that design 03 section 2.4 names as the specification: **128 server rule twins**
(item 4: 38, item 7: 56, item 8: 27, item 9: 7), **36 phone-screen only** (re-run on the real page, items 11 and 15),
**9 later slices** (End of day, the 24-hour wording correction). The list is `backend/rules/twins.json`;
`core/tests/test_twin_coverage.py` fails if a rule twin of a built item has no server test naming it.

## Form version 2 and the vet role base (design addendum 08), 14 Nov 2026 (PC), branch `form-v2`

**Nothing here is ticked: a box is ticked only after a Codex GO.** Built, tests first, NOT reviewed by Codex or Fable.

| Done | # | Item (its own commit) | Notes |
|---|---|---|---|
| [ ] | v2-1 | Form v2 as data, loader fields, status FROM_McAULEY, v1 frozen by test | `3a4b673` |
| [ ] | v2-2 | Q4: critical_item_failed removed (R24) | `589737e` |
| [ ] | v2-3 | v2 rules both sides: R3, R4, R5 (Q1), R6, R12, R23; v2 vectors | `8284ce7` |
| [ ] | v2-4 | Server takes v2 days; hints and lot findings shown | `fb56666` |
| [ ] | v2-5 | Notifiable disease steps and case numbers (R25, R26) | `69aca98` |
| [ ] | v2-6 | Corrective action and sign-off (R21, R22) | `e42a2a2` |
| [ ] | v2-7 | Site numbers and the day's snapshot (R19, R20; Q2) | `21a0240` |
| [ ] | v2-8 | Vet role base (R27): role, scope, read rights, 5 invented vets, sweep | `e0baa2e` |
| [ ] | v2-9 | Phone and manager page for v2; browser walk | `ccdb1b9`, `514f494` |
| [ ] | v2-10 | Stop after the close resolvable with the action taken (Louis 14 Nov; Fable r3 P2-3, P2-4) | `38bcfea`, `3ece400`, `590eaf4` |
| [ ] | v2-11 | Fable once on the batch, then Codex once (later rounds only on changed lines; Louis's word for the count) | Not started |

Codex scope: `git diff 900b7a8..<head of form-v2>`. Not in this batch: vet slice 2 (R28 to R30), Fable r3 P2-1, P2-2, P2-5.

## Vet slice 2 (design addendum 08 R28 to R30), 16 Nov 2026 (Mac), branch `vet-slice2` from `integrate` (`b4f72f1`)

**Nothing here is ticked: a box is ticked only after a Codex GO.** Built, tests first, NOT reviewed by Codex (none today, Louis's one-off); Fable check pending.

| Done | # | Item (its own commit) | Notes |
|---|---|---|---|
| [ ] | vs2-1 | Tests R28, R29, R30 (fail before the change) | `2afebac` |
| [ ] | vs2-2 | Data: vet_decision, vet_confirmation (append-only, chained), database walls, vet.decide/vet.confirm, alert vet_overrules_released | `3ee5b64` |
| [ ] | vs2-3 | Program: vet.marked (sync), vet routes, state, sweep | `3bb2899` |
| [ ] | vs2-4 | Only a duplicate is "already_confirmed"; manager's ledger lines show the vet mark | `e323c36`, `b39260a` |
| [ ] | vs2-5 | Phone and web screens for the vet lines; retire the unmarked `prod.detained_decision` probe; C006 fields beyond the decision | Not started (questions to Louis in the agent report) |

Review scope: `git diff b4f72f1..<head of vet-slice2>`.

## The join of `fix-p2` and `form-v2`, and the site number's source and deviation flag, 14 Nov 2026 (PC), branch `integrate`

**Nothing here is ticked: a box is ticked only after a Codex GO.** Built, tests first where it is new behaviour, NOT reviewed.

| Done | # | Item (its own commit) | Notes |
|---|---|---|---|
| [ ] | J-1 | The join: `fix-p2` merged into `form-v2`, 5 conflicting files resolved by hand keeping both sides | `d9dfc31` |
| [ ] | J-2 | Older walks' test phone pinned to form v1 (harness only); `test_form_v2_walk` in `run-all-tests.sh` | `59ae095` |
| [ ] | J-3 | Join fix: form v2's phone boxes get fix-p2's limits and visible labels (QA 6, QA 7) | `a404e3e` |
| [ ] | J-4 | Louis 14 Nov: a site's reading number carries its REQUIRED source, the facility's own document reference (`people/0008`) | `74e38d0` |
| [ ] | J-5 | Louis 14 Nov: rule `short_readings` in both rule copies, shared vectors | `154042d` |
| [ ] | J-6 | Louis 14 Nov: the deviation flag and alert `reading_deviation` (`ledger/0024`, `0025`, `alerts/0007`); never changes the frequency | `969e41f` |
| [ ] | J-6b | Walks: mails counted, not files; a race in a v2-walk step this agent added | `c712b62` |
| [ ] | J-7 | Fable once on the join and J-3 to J-6, then Codex once (Louis's word for the count) | Not started |

Codex scope: `git diff 900b7a8..<head of integrate>` (both branches and this work). Not built: a reading outside the FACILITY's own
limits (those limits are not stored in the system; no field invented).

## How to resume

**State on 13 Nov 2026 (Mac), after Codex round 1:** items 1 to 15 are built, each in its own commit, NONE reviewed by a passing Codex round (nothing ticked). **Codex round 1 on `fcd79fe` was NO-GO (7 blocking findings). All seven are fixed (reproduced first, own commit, tests first), the appendix items are done except the form-version handling (listed in BUILD-LOG.md "For later slices") and chain coverage (not asked), and Louis's decisions of 13 Nov are built: D1 (no close under a stop with an open hold), D7 (readings: whole number or at most 2 decimals), D9 extended (a Critical is recorded, alerts and shows to the manager and GATES NOTHING: no refusal of MAY, the resolution, the close or the second signature; the D1 close rule worked only through the Critical hold and went with it; R10 and the inspector's own NOT stay), D2 changed (only a MAY is refused on an old picture; a stop is never refused for that), and the IMI facility report note for slice 3. D10 (lock-out by login name) is untouched. See BUILD-LOG.md "Codex round 1 ... and Louis's decisions of 13 Nov". These fixes have NOT been re-reviewed by Codex; a further round is a new count and Louis's word.** **14 Nov 2026 (PC), after Codex round 2 (NO-GO, 5 findings A to E on `fcd79fe..7e6e2ff`):** all five are fixed on branch `fix-codex-r2` (from `7e6e2ff`), each in its own commit, test first, plus a follow-up of C found by the browser walk, the appendix wording and test hardening, and 0016 made explicitly irreversible (see BUILD-LOG.md "Codex round 2 fixes"). **Not reviewed by Codex; nothing ticked.** The round-3 scope is `git diff 7e6e2ff..<head of fix-codex-r2>`; round 3 is the last of this count. Louis answered on 14 Nov ("stop recorded must be resolved and action taken recorded"): built on branch `form-v2` (item v2-10). **14 Nov 2026 (PC), branch `form-v2` from `900b7a8`:** form v2 and the vet role base, items v2-1 to v2-10 above, built and tested, NOT reviewed (see BUILD-LOG.md "form version 2 and the vet role base"). **14 Nov 2026 (PC), fix agent p2:** the QA test of `900b7a8` (7 P2) and the Fable review (P2-1, P2-2, P2-5) are fixed on branch `fix-p2` (from `900b7a8`), each in its own commit, test first, plus the cheap P3 items 8, 16, 17 and the PC failure of the push-script tests (see BUILD-LOG.md "fixes after the QA test and the Fable review"). **Not reviewed by Codex or Fable; nothing ticked.** Left to the form v2 agent: K1 (a stop after the close), Fable P2-3 and P2-4, the vet role. Review scope: `git diff 900b7a8..<head of fix-p2>`. **14 Nov 2026 (PC), integration agent:** both branches joined on branch `integrate` (from `d046f94`), the older walks pinned to v1 so all 31 walks run in one set, the v2 boxes given fix-p2's limits and labels, and Louis's clarification of 14 Nov built (the site number's source; the deviation flag), items J-1 to J-6 above, NOT reviewed (see BUILD-LOG.md "the join of fix-p2 and form-v2"). Review scope: `git diff 900b7a8..<head of integrate>`. Next:
item 16 (Fable once on the whole slice) and item 17 (Codex once on the whole slice), run by the head agent, never at the
same time. Open questions for Louis are at the end of `IMI/Research/_backend-12nov/05-build-deviations.md`.

1. Read `README.md`, then `BUILD-LOG.md` (what was run and what came back), then this file, then note 05 (deviations).
2. Work only in `~/imi-platform`. If it is missing, clone it from the master: `git clone "<Projects>/IMI/Platform" ~/imi-platform`
   (or from the newest file in `_bundles/` with `git clone <bundle> ~/imi-platform`), then `python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt` and `(cd frontend && npm install)`.
3. If `~/imi-dev` is missing, run `sh scripts/db-create.sh` (it makes a new database and a new private settings file).
4. `sh scripts/db-start.sh`, `sh scripts/run-django.sh migrate`, then `sh scripts/run-all-tests.sh` (every suite; it
   starts and stops its own servers). All suites must pass before any change.
5. One change at a time, its own commit, tests that fail without the change. After a commit: `sh scripts/push-to-master.sh`.
6. Never touch the server on port 5432 (Meat Factor X). Never put a secret, a database or `node_modules` in the repository.
   No mail to anyone: the only recipient is `alerts@imi-dev.invalid`, delivered as files in `~/imi-dev/mail-catcher`.
