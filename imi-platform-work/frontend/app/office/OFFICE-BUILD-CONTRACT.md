# Office website rebuild: the contract every builder follows (30 Nov 2026)

Ethan (30 Nov 2026): "make the website exactly as his design so we can start fresh with everything working ... then I can say what UI
changes to make". Chosen: **all 16 tabs fully working now** (real server parts, real data, not mock-ups).

## The design (the source of every screen, word, field, order and rule)
`C:\Users\Ethan\Desktop\Magnum Opus Software\Source Code\Food Safety Agency\IMI Presentation app\IMI\Research\mockup\IMI website mock-up - DEMO COPY for Department (6 Nov 2026).html`
One HTML file (462 KB): CSS lines 17-145, made-up data arrays from about line 176, ROLES 284, PAGES 295, then one `render...` function per
page. Read ONLY the parts you need (grep for your function names). It is byte-identical to Louis's own package of 30 Nov
("IMI Website - demo.html"). Never open any file with "REAL-NAMES" in its name.

Page functions: renderMorning 760 (+ morningData, renderMorningReal 1969), renderAbattoirs 801, renderAbattoir 834, renderDaily 895,
renderNc 943, renderNcDetail 957, renderEvals 992 / renderEvalsMain 993 / renderForms 1868, renderPeople 1233, renderReports 1395,
renderSched 1506, renderInput 1557, renderHas 1607, renderClassify 1656, renderLayouts 1672, renderAccess 1693, renderQuestions 1714,
renderVisits 2217, renderCompliance 2321. The `...Real` functions are the design's "Real register" mode (see "Data" below).

## The frame (done; do not change it)
- `frontend/app/office/page.js` (header, tabs, More menu, role note, sign-in), `views.js` (PAGES, ROLE_VIEWS, `viewOf(me)`, `locked`),
  `louis.css` (the design's own stylesheet, 1:1, scoped under `.imi-louis`), `pages/registry.js`.
- Each tab is ONE file `frontend/app/office/pages/<id>.js`:
  `export default function XPage({ me, view, go, params, setNote })` and optionally `export async function count({ api, view })`
  (the small number on the tab: the design shows it on abattoirs, nc and input).
  - `me`: `GET /api/v1/auth/me` (person_id, display_name, roles, assignments [{role, scope_type, scope_value}], permissions).
  - `view`: `{ key: 'ho'|'rm'|'peo'|'dept'|'ind'|'vet', name, readOnly, hide, provinces, own, abattoirs, note }`.
    ho = head office, IMI manager, CEO (everything). rm = regional manager / assistant (its provinces). peo = PEO / Department of a
    province (read-only). dept = NEO, national (read-only). ind = industry (its own abattoir only). vet = a vet (its abattoirs).
  - `go(tab, { ...params })` opens a tab (params land in the address, e.g. `go('nc', { id })`; `go('abattoirs', { code })` for one abattoir).
  - `setNote(text)`: the green line under the role note (the design's toast).
- Calls: `import { api } from '../../../lib/web-api'` -> `api('office/has/latest')` = `GET /api/v1/office/has/latest` (session cookie +
  CSRF handled). Returns `{ status, data }`.
- Look: use the DESIGN'S OWN markup and class names (card, grid, kpi, pill, tbl, subtabs, hasrow, printform, ...) so `louis.css` styles
  it exactly. Copy its words exactly. Inline styles only where the design has them. Do NOT edit louis.css (ask in your report).

## The server (Django, `imi-platform-work/backend`)
- Every route declares `required_permission` (core/access.py: deny by default). Scope is checked on the object with
  `people.scope.abattoirs_in_scope(person, permission)` / `in_scope(person, permission, abattoir_id)`. Read-only roles never write: give
  them only read permissions.
- Your routes go in YOUR app's `urls.py` (already mounted at `/api/v1/office/`): name them `<app>/...` (e.g. `has/latest`).
- New permissions: a data migration IN YOUR APP (`dependencies = [("people", "0121_office_roles")]`) that adds `RolePermission` rows,
  as `people/migrations/0112_ceo_role_and_accounts_manage.py` does. Roles: ho, imi_manager, ceo, rm, arm, peo, neo, industry,
  veterinarian, inspector. Follow the design's ROLES (who sees / may change what).
- Never edit `people/models.py` or other apps' models: put new fields in your own models (e.g. a OneToOne profile on
  `people.Abattoir`). Never edit older migrations. Do NOT edit `backend/migration-fingerprints.json` or `core/tests/*` (I regenerate
  and adjust them at the end: say in your report what changed).
- Writes keep a trail: who and when on every changed row (and a history table where the design shows a history).

## Data
- **Made-up data only.** The design's made-up arrays (ABATTOIRS "(demo)" names, NCS, EVALS, PEOPLE ...) are Louis's own invented demo
  data: your seed command may load THEM. The `<script id="real-register">` JSON block holds REAL abattoir names: do NOT load it or copy
  from it (Louis's rule: no real abattoir or person data in the made-up database without his word). The "Real register" mode of the
  design is therefore not a switch here: there is one set of data.
- Each app has a seed command `python manage.py seed_<app>` that loads its made-up data and is safe to run twice (refuses a database
  whose `people.DatabaseKind` is not 'invented'). It works with whatever abattoirs exist; the register app's seed adds the design's
  demo abattoirs.

## Local development on this PC (never the live server)
- Python: `"C:/Users/Ethan/Desktop/Magnum Opus Software/Source Code/Food Safety Agency/IMI Presentation app/imi-platform-work/.venv/Scripts/python.exe"`,
  run from `imi-platform-work/backend`. Settings come from `C:\Users\Ethan\imi-dev\.env` (local PostgreSQL on 127.0.0.1:5434, database
  imi_practice, made-up data). Mail goes to files only: always set `IMI_MAIL_DIR=C:/Users/Ethan/imi-dev/mail-catcher`.
- Tests: `IMI_TEST_DB_NAME=test_imi_<your letter> python manage.py test <your apps> --noinput` (each builder its OWN test database).
  Also run `python manage.py test core` before you finish and report any failure caused by your routes (do not edit core tests).
- ONE shared local website for all builders (the PC has too little memory for six): **http://127.0.0.1:3606/office?p=<tab>** (Next.js
  dev server, reloads your page file when you save it), talking to ONE shared local server **127.0.0.1:3471** (Django runserver with
  auto-reload: it restarts by itself when any server file changes). Do NOT start your own `next dev` or `runserver`. After adding
  models: `python manage.py makemigrations <your app>` then `python manage.py migrate <your app>` (only your app). Keep your files
  compiling at every save: a broken page file or a server error breaks the shared site for the other builders (fix at once).
  The page registry imports every tab file, so a syntax error in yours shows on every tab.
- Browser checks: Playwright in `C:\Users\Ethan\AppData\Local\Temp\claude\8190ef48591865fb\b7ce0b67-2333-4726-9ee2-829d357f4df7\scratchpad\pwvenv`
  (`chromium.launch(channel="msedge")`). Practice logins on the local database (password = login + "1"): jana (IMI manager, view ho),
  ivan (head office), gert (regional manager, Province North (practice)), fiona (assistant RM), anna (inspector), erik (vet),
  peo (PEO), neo (NEO), ind (industry, PR-ALPHA). Check every role the design gives your tab, at desktop and at 390 px wide.

## Shared summary routes (other tabs read them; implement EXACTLY this shape)
- designations: `GET office/designations/staffing` -> `{ "abattoirs": [{ "code", "name", "province", "status": "red"|"amber"|"green",
  "required": {"MI","ME","PME","CL"}, "designated": {"MI","ME","PME","CL"}, "gap": int }] }` (in the caller's scope; the design's staffing()).
- evaluations: `GET office/evaluations/summary` -> `{ "people": int, "q3_overdue": int, "q4_due": int, "by_abattoir": [{ "code",
  "overdue": int }] }` (403 for roles that must not see evaluations).
- has: `GET office/has/latest` -> `{ "abattoirs": [{ "code", "name", "province", "audit_date", "final": number, "rating", "lowest": {
  "category", "score" } }] }`.
- register: `GET office/register/abattoirs` -> `{ "abattoirs": [{ "code", "name", "province", "schedule": "8"|"9", "species", "client":
  bool, "registration", "category", "throughput": {"registered","average"}, "legal_band", "lines" }] }`.

## Report at the end (your final message)
Files you made or changed, routes and permissions, migrations, seed command, tests run and their result, browser checks done (which roles,
which widths), anything in the design you could not build and why, and any change you need in a shared file (I make it).
