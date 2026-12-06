"""The texts Louis's office design shows as fixed content, loaded word for word from the design (IMI website mock-up - DEMO COPY for
Department, 6 Nov 2026), so every database starts with them and head office keeps them up to date on the website from there:

- Compliance (renderCompliance; Louis 7 Nov 2026: "put all legal and other description in a separate button, name it Compliance, with
  all terms and conditions in there"): 1 Legal basis, 2 Privacy (POPIA), 3 Terms and conditions of use (draft), 4 How the figures are
  worked out, and 5 the notes taken off each page (the design's collectNotes(), as head office sees it, made-up demo data).
- Report layouts (renderLayouts): the table of parts and the two cards.
- Questions (renderQuestions): the 14 open and 7 answered questions.
The design's <b>bold</b> lead of a line is written **bold**. These are texts, not made-up records: they are loaded into every database
(the made-up notes of "Your input" come only from the seed command, seed_officecontent). A text that is already there is never
overwritten (running this twice changes nothing). Older migrations are never edited.
"""
from django.db import migrations
from django.utils import timezone

BY = "Louis's design (loaded by the program)"
WHAT = "Loaded from Louis's design (IMI website mock-up, 6 Nov 2026)"

LEGAL = ['**Meat Safety Act 40 of 2000, section 11(1):** the owner of an abattoir must procure a meat inspection service. It may only be done '
 'by the national executive officer, a provincial executive officer (PEO), an authorised person or an assignee, and it must be done '
 'independently of the abattoir. The person must be a veterinarian, meat inspector, meat examiner, animal health technician or '
 'another duly qualified person as prescribed. (IMI research note 17)',
 '**Section 4, the assignee:** the Minister designates an assignee; FSA is the assignee under the designation letter of 19 December '
 "2017, conditional and revocable. FSA's employees act under written delegation and must be designated by the PEO for a named "
 'abattoir. (notes 01 and 05)',
 '**Section 3(2) and (3), authorised persons:** they hold a written authority and show it on request. The designation record on this '
 'platform serves that purpose. (note 17)',
 '**Section 11(1)(o), records:** the owner keeps records of numbers slaughtered, origin, ante- and post-mortem findings and the '
 'destination of meat. **Section 17:** information acquired in the work is confidential. (note 17)',
 '**Red Meat Regulations (R1072 of 17 September 2004):** one unit is one cow, ox or bull, or two calves, or one horse, or six sheep '
 'or goats, or four porkers, two bacon pigs or one sausage pig. Rural abattoir: up to 2 units a day. Low throughput: up to 20 units a '
 'day. High throughput: the maximum is set by the PEO. Ante-mortem inspection is by at least a meat inspector. (note 17; the 2004 '
 'text was read; the 2005 amendment R350 has not been checked yet)',
 '**Appeals:** against a decision of the NEO, the assignee, the PEO or an authorised person under section 18, lodged within 30 days '
 'of being informed of the decision, with the fee set in the regulations. (note 01)',
 '**The Meat Inspection Scheme staffing table** is a guideline applied by the PEO, not a statutory number. A gap against it is a '
 "pointer to check against the PEO's written determination first. (notes 10 and 17)"]

PRIVACY = ['Inspector and staff information is personal information, and the abattoir data is commercial information. The Protection of '
 'Personal Information Act applies.',
 'Access is by role: a person sees their own record; supervisors and managers see their team; the PEO sees the designations in its '
 'province; industry sees only who is on its own site. Evaluations of FSA staff are visible only to FSA head office, the regional '
 'manager, the evaluator and the person.',
 'No ID numbers, pay or home details are kept on this platform. Passwords are never stored in any file: each person types their own.',
 'In this mock-up every name is made up, except in the real-register view and in the real examples, which are FSA internal: do not '
 'share a file that holds real names.',
 'Records are kept for 5 years (Louis, 28 and 29 October 2026).']

TERMS = ['**Who may use it:** FSA staff and the people FSA designates (regional managers, inspectors, veterinarians), the PEO or Department '
 'for what is shared with them, and industry for its own abattoir only.',
 '**Accuracy:** every record is captured at source by the person who did the work, on the day, and signed. Nothing is retyped later. '
 'A figure that is missing is shown as missing, never as zero.',
 "**Daily record deadline:** the previous day's record must be available before 10:00 the next morning. Two missed working days in a "
 'row are escalated by the regional manager to head office. (Louis, 7 November 2026)',
 '**Designations:** an inspector, meat examiner or veterinarian may work only under a valid designation. FSA submits the supporting '
 'documents and the proof of payment to the province, and files the designation certificate when it arrives. Document lists other '
 "than the veterinarian's are to be confirmed with each province office.",
 "**Mail:** mail is sent from FSA's Outlook after a manager approves that exact mail and address. Nothing goes to anyone else "
 'automatically.',
 "**Sharing:** real abattoir and staff information is for FSA use. It is not uploaded to outside services or shared without FSA's "
 'approval.',
 "**This mock-up:** nothing is saved or sent. Figures marked made-up are examples. The real platform will keep the data on FSA's own "
 'system.']

RULES = ['**Red meat (Schedule 8) and poultry (Schedule 9) are never added together.** Each species has its own line; nothing is added across '
 'species, so there is no national total across species.',
 "**Working tiers (FSA's own, Louis 3 November 2026):** red meat low up to 20 units a day, medium 21 to 150, high above 150. Poultry "
 'up to 2 000 birds, 2 001 to 100 000, above 100 000. They follow the units registered on the certificate; legal grades (rural, low, '
 'high) are set by the PEO.',
 '**HAS (hygiene assessment):** the final score is the sum of each category score times its weight. Gold needs the final score and '
 'every category at 95 or higher. A score below 70 is flagged. The Silver and Bronze cut-offs are not in the forms yet. Poultry is '
 "not rated Gold or Below Gold until its categories and weights are confirmed. A missing audit is shown as 'No HAS received'.",
 '**Daily completion:** a person is expected when the abattoir slaughters that day and they are not on leave. Before 10:00 a missing '
 "record is 'not received yet'; after 10:00 it is a missed day.",
 '**Averages** are plain means of the abattoirs that were scored, so read them with the number scored.']

LAYOUT_ROWS = [['Cover and document control',
  'Typed by head office',
  'Province, period and date submitted filled in automatically; lateness against the 7th and 10th shown.'],
 ['Key figures',
  'Typed',
  'Abattoirs, units slaughtered, birds, IMI personnel, average HAS, suspensions, the three lowest HAS scores.'],
 ['1 Introduction, Annexure A definitions', 'Fixed text, worded differently per province', 'One standard text for all provinces.'],
 ['2 Personnel component', 'Typed, split by role', 'Counted from the designation records.'],
 ['3 Services per abattoir (Tables 1 and 2)',
  'Typed from scanned daily lists',
  'Built from the daily records and the latest HAS: a red meat table (Schedule 8) and a separate poultry table (Schedule 9).'],
 ['4 HAS performance', 'Typed average, minimum, maximum', 'Calculated; one bar per abattoir.'],
 ['5 Species slaughtered', 'Typed', 'Totals per species from the daily records, never combined.'],
 ['6 Recommendations', 'Two columns, no owner or date', 'Owner, due date and status, linked to the non-compliance list.'],
 ['7 Conclusion', 'Same two points each month', 'Suspensions and disease notices filled in; the inspector adds comments.'],
 ['Annexure B documents submitted', 'Typed list', 'Ticked automatically as the monthly documents arrive.']]

OPEN = ['Which HAS cut-off separates Silver from Bronze? Gold is 95 and above.',
 'Poultry guideline: was "per shift" for poultry inspectors dropped on purpose in the newest guideline?',
 "Reason for an evaluation: which list is official? The demo uses V.9's four (Routine, Complaint investigation, New appointment, "
 'Competency assessment); McAuley\'s app uses "Round 1 to 4, Follow-up" and "Scheduled, Follow-up, Ad hoc". (Ask McAuley.)',
 "Printed summary pages: the supplied V.9 reads the red meat inspector's Final Score Summary as copied from the poultry form (98 "
 "points, Sections D and E) and the poultry examiner's Section B as 11 against 5 criteria. Our reading is 104 and 43 with agreeing "
 'printed totals. Check against the master forms.',
 "My visits: should distances between stops come from a typed distance table or a map service (a map service needs FSA's yes)? No "
 'kilometre figure is shown until this is decided.',
 'My visits: what are the Low, Medium and High cut-offs for the visit score? (Not set; the person-evaluation bands are not reused.)',
 'My visits: may an assistant regional manager submit a visit alone, with the regional manager approving changes after the lock?',
 'McAuley: your app carries the Abattoir Visit Report ADM-091 V-002, dated 01/08/2025. Is that the final version? If so, please send '
 'the current ADM-091 and ADM-076 (complaint investigation) forms as PDFs, and the exact score cut-offs (Proficient, Coaching, Verbal '
 'guidance, Training, Retraining) for each of the 7 evaluation forms: your app uses 96 on some forms and 95 on others, and all forms '
 'must use one band table.',
 'Crocodile meat inspector form: the printed band "85-89%" overlaps "86-90%"; a typing error? (flagged to McAuley)',
 'Crocodile form Section C: N/A items are left out of the /74 total (confirmed by McAuley, 5 Nov 2026).',
 'Registered capacity per abattoir: who collects it from the certificates (head office or the PEOs)?',
 "The abattoirs' work instruction lists 8 monthly documents, not 11. Which list is correct?",
 'Will the Department or PEOs get their own login, or only receive reports from FSA?',
 'Languages for inspectors: English only, or also Afrikaans and others?']

ANSWERED = ['Classification and APS are in scope.',
 'Crocodile and game fall under Act 40 of 2000; the Department designates inspectors.',
 'Schedule 8 = red meat (all species other than poultry), Schedule 9 = poultry (3 Nov 2026).',
 'Working tiers: red meat up to 20, 21 to 150, above 150 units; poultry up to 2 000, 2 001 to 100 000, above 100 000 birds; from '
 'registered capacity.',
 'Who evaluates IMI personnel: regional managers and the Department; assignee vets may also use the forms (answered 5 Nov 2026 by '
 'Louis).',
 'Sheep and goats, and pigs, are never shown on one line or in one total (Louis, 5 Nov 2026).',
 'Ostrich meat examiner form: total 47 = 12 + 23 + 8 + 4 (McAuley, 5 Nov 2026). The control list of 17 sites and 23 marks is now '
 "itemised and scored (decision sheet item 22, Louis 10 Nov 2026; marks from McAuley's app and V.9, the same 23 Louis counted on the "
 'original form).']

PAGE_NOTES = [('morning',
  'National morning view',
  ['For Mon 2 Nov 2026. The record is due by 10:00 the next morning. Most staff use their phone: a record is captured on the phone '
   'and reaches FSA when the phone finds signal, so this list updates by itself as records arrive. After 10:00 anything still missing '
   'is a missed day: the regional manager evaluates each name and records the action. Two missed working days in a row go to head '
   'office.',
   'Possible reasons: no slaughter, leave not yet recorded, no signal (the phone sends when back online), or not done. The action is '
   "kept in the mock-up's memory only; in the real platform it is saved with the date and who recorded it, and appears in the next "
   'morning report until closed.',
   'Possible reasons: no slaughter that day, no signal (the phone sends when back online), or not done. The daily record is due by '
   '10:00 the next morning; the regional manager checks after that.',
   'Only FSA client abattoirs report to this platform. Every species is listed on its own line; nothing is added across species, so '
   'Schedule 8 (red meat, including game and ostrich) and Schedule 9 (poultry) are never combined either.']),
 ('abattoirs',
  'Abattoirs',
  ["Click a row for the abattoir's lines, people and 30-day trend. 25 abattoir(s) in this view.",
   'Gap colours: red = fewer meat inspectors than required; amber = enough inspectors but too few examiners (or no dedicated '
   "classifier above 150 units); green = meets. A meat inspector may do an examiner's work (Scheme s 16.2(b)(i)), so inspectors + "
   'examiners are also compared. Rotation and relief staff are shown on the detail page and are decided by the PEO. Abattoirs that '
   'are not FSA clients are on the register for reference only.']),
 ('daily',
  'Daily records',
  ["The daily inspection itself is done on the inspector's phone (see the phone mock-up). Nothing is saved or sent from here.",
   "One record per abattoir, per line, per day, sent from the inspector's phone, with every species on its own row (species are never "
   "added together). Click a row to see that species' conditions.",
   'The sum of 22 slaughter day(s) above, per species. The full Department layout is on the Schedule 8 and 9 tab.']),
 ('visits',
  'My visits',
  ['Regional manager and assistant regional manager. An abattoir is visited formally at least once a quarter, or sooner when '
   "operations require it (Louis, 8 Nov 2026). The list below is suggested from the platform's own records; accept it or remove a "
   'stop. No distances are shown: they are not calculated yet.',
   'Regional manager. Stops are grouped by province and shown in the order of urgency; the time of each stop is a proposal.',
   'Suggested because: an overdue or critical non-conformance, staffing below the guideline, or no formal visit for 90 days. The date '
   'of the last visit is made-up.',
   'For Mon 2 Nov 2026 (the last slaughter day). Only people the PEO has designated count toward the number required; everyone else '
   'is shown as "not counting".',
   'Veterinarian: Vet 01 (demo), 3,0 of 4,0 hours delivered (made-up) · Relief cover and the split between shifts are set by the '
   'regional manager.',
   'This card also builds the monthly Attendance Register and the Overtime / Night Shift Record (documents 1 and 2 of the 8 monthly '
   'documents). Mock-up: nothing is saved.']),
 ('sched',
  'Schedule 8 and 9',
  ["The Department's monthly slaughter statistics. The inspector records every day on the phone; the month is the sum of the days, so "
   'nothing is typed again. Schedule 8 and Schedule 9 are separate forms and are never added together.',
   "Layout follows the Department's Schedule 8 (DAFF national form, revised Oct 2014; lairage and offal columns as on the Gauteng "
   'form): one form per species; 48 named conditions plus "Other"; 11 offal organs. "Animals affected" here = whole + partial + '
   'conditionally passed carcasses (demo rule; confirm how FSA counts offal-only cases). Crocodile is recorded on Schedule 8 (Louis, '
   '29 Oct 2026); no demo abattoir slaughters horses or crocodile.']),
 ('nc',
  'Non-compliances',
  ['Raised on the phone (what, where, how serious, photo, voice note). The full corrective action is done here on the website.',
   'Critical = slaughter stopped or an immediate risk; alerts the regional manager and the technical manager at once. Major = told '
   'the same day. Minor = weekly summary.']),
 ('evals',
  'Evaluations',
  ["Quarterly competence evaluation of each meat inspector and examiner (the supervisor's checklist). One score band table for every "
   'form.',
   'Number of "No" answers to each question in the latest evaluation of each person. It only means something once a full quarter of '
   'real evaluations is in.',
   'Where no form exists, nothing is invented: the platform shows "No form exists (McAuley, 4 Nov 2026)" until the Department or FSA '
   'provides one.',
   'Header on the form: Abattoir name, registration no., grade (low or high throughput), export approved yes/no, date of evaluation, '
   'designation (Meat Inspector), name, signature. The paper form prints "supervisory inspector / technical manager" as signatory; in '
   'the platform it is completed by the regional manager or the Department (Louis, 5 Nov 2026), and assignee vets may also use it. '
   'Item wording shortened from the form (research note 23).',
   'The form\'s printed bands read "85-89%" for training, which overlaps "86-90%" (a typing error; the ostrich form says 81-85). The '
   'one shared band table is used instead (Louis, 3 Nov 2026); flagged to McAuley.']),
 ('people',
  'People and designations',
  ['Inspectors, examiners, classifiers and vets by abattoir, the designation register, and gaps against the guideline. The Department '
   'designates each inspector, meat examiner and veterinarian; an inspection by someone without a valid designation is a legal '
   'problem.',
   'Privacy: every name here is made up. In the real platform, personal information about inspectors stays private and the Protection '
   'of Personal Information Act (POPIA) applies: access is by role (a person sees their own record; supervisors and managers their '
   'team; the PEO the designations in its province; industry only who is on its own site). No ID numbers, pay or home details are '
   'kept here.',
   "Each inspector, examiner and veterinarian needs the Department's designation. FSA submits the documents and the proof of payment "
   'to the province, mails them to the person there who handles designations, and records the designation when it arrives.',
   'Made-up contacts (example.invalid addresses). In the real platform FSA enters the real officer once per province and can change '
   'them.',
   "Vets are contracted. Delivered hours would come from the vet's visit log (made-up here). Guideline vet time is applied by the "
   "PEO; the Scheme says the PEO sets the vet's time on slaughter days.",
   "Vet contracts exist in two revisions (V-003 and V-004) under the same issue date, so each vet's record keeps the version signed. "
   'References and dates are made up.']),
 ('input',
  'Your input',
  ['Write anything here as you remember it: contacts, rules, report names, what the Department asks for, what a PEO wants. Load a '
   'document or photo with it.',
   "Mock-up: notes are kept in this page's memory only. In the real platform they would be stored for FSA and shown on laptop, phone "
   'and tablet.']),
 ('has',
  'Hygiene (HAS)',
  ['The HAS division runs the audits in the HAS system. IMI reads the latest signed-off audit of every FSA abattoir and shows the '
   'scores and the category scores together. Nothing is typed twice and IMI never changes a score.',
   'In the real platform IMI would read, for each FSA abattoir: the audit date, the final score, the rating, the category scores A to '
   'J, who audited and who verified. HAS is done monthly or quarterly (the Department in each province sets the frequency), so a '
   'score older than 92 days is marked Overdue. A missing audit is shown as "No HAS received", never as zero.',
   'Categories: A Transport and ante-mortem; B Slaughtering and dressing; C Meat inspection; D Chilling and dispatch; E Offal '
   'processing; F Sanitation; G Personnel; H Waste management; I Structural requirements; J Hygiene management. Colours: 95 and above '
   'green, 90 to 94,9 light, 70 to 89,9 amber, below 70 red. Gold needs the final score and every category at 95 or higher. Poultry '
   'shows the final score only and is not rated Gold or Below Gold until the poultry categories and weights are confirmed. Click a '
   'row for the abattoir.',
   'Non-conformances found in a HAS audit go to the Non-compliances tab (major and critical must be listed; minor optional).',
   'Weights add to 1,00. The form version is stored with every score because the weights changed between the 2018 and later forms. '
   'Poultry (11 categories, A to K) works the same way.']),
 ('classify',
  'Classification and APS',
  ['Both are in scope (Louis). The same FSA staff do both, and the monthly package has an IMI part and an APS part. Field lists are a '
   'proposal from the existing report forms, waiting for corrections.',
   'Age classes by permanent incisors: A none, AB 1 to 2, B 3 to 6, C more than 6. Separate tables would follow for sheep and goats, '
   'and for pigs; fat codes and queries are still to add.']),
 ('layouts',
  'Report layouts',
  ['The Department has no template, so FSA defines the layouts. These start from the provincial report head office produces today (7 '
   'sections and 2 annexures).']),
 ('access',
  'Access',
  ['Who can see and do what, from the national executive officer down to the inspectors. A proposed starting point, to be corrected. '
   'The role switcher at the top right shows each view.']),
 ('questions', 'Questions', ['What is still open for Louis, and what is already answered.'])]


LAYOUT_NATIONAL = ["Same layout, all provinces side by side: staff, abattoirs, units, birds, HAS averages, suspensions, late provinces, "
                   "recommendations with owner and status."]
LAYOUT_TODO = ["Quarterly APS report to the Department", "Inspector competency record",
               "Non-compliance register for the Department on request", "Industry statistics (condemnations, throughput)"]
TERMS_NOTE = "Draft wording for FSA to approve. It is not legal advice and has not been checked by an attorney."


def blocks():
    out = [
        dict(key="comp.legal", page="compliance", kind="list", order=1, title="1. Legal basis", items=LEGAL),
        dict(key="comp.privacy", page="compliance", kind="list", order=2, title="2. Privacy (POPIA)", items=PRIVACY),
        dict(key="comp.terms", page="compliance", kind="list", order=3, title="3. Terms and conditions of use (draft)", note=TERMS_NOTE,
             items=TERMS),
        dict(key="comp.rules", page="compliance", kind="list", order=4, title="4. How the figures are worked out", items=RULES),
        dict(key="layouts.parts", page="layouts", kind="table", order=1, title="Report layouts (draft)", items=LAYOUT_ROWS),
        dict(key="layouts.national", page="layouts", kind="text", order=2, title="National monthly report", items=LAYOUT_NATIONAL),
        dict(key="layouts.todo", page="layouts", kind="list", order=3, title="Still to design", items=LAYOUT_TODO),
    ]
    for i, (tab, label, notes) in enumerate(PAGE_NOTES, start=1):
        out.append(dict(key="pagenotes." + tab, page="pagenotes", kind="list", order=i, tab=tab, title=label, items=notes))
    return out


def load(apps, schema_editor):
    ContentBlock = apps.get_model("officecontent", "ContentBlock")
    ContentBlockHistory = apps.get_model("officecontent", "ContentBlockHistory")
    Question = apps.get_model("officecontent", "Question")
    QuestionHistory = apps.get_model("officecontent", "QuestionHistory")
    now = timezone.now()
    for b in blocks():
        if ContentBlock.objects.filter(key=b["key"]).exists():
            continue
        blk = ContentBlock.objects.create(key=b["key"], page=b["page"], kind=b["kind"], order=b["order"], tab=b.get("tab", ""),
                                          title=b["title"], note=b.get("note", ""), items=b["items"], version=1, changed_by_label=BY,
                                          changed_at=now)
        ContentBlockHistory.objects.create(block=blk, version=1, at=now, by_label=BY, what=WHAT, title=blk.title, note=blk.note,
                                           items=blk.items)
    for status, texts in (("open", OPEN), ("answered", ANSWERED)):
        for i, text in enumerate(texts, start=1):
            key = f"design-{status}-{i:02d}"
            if Question.objects.filter(seed_key=key).exists():
                continue
            q = Question.objects.create(status=status, order=i, text=text, answer=text if status == "answered" else "",
                                        created_by_label=BY, created_at=now, changed_by_label=BY, changed_at=now, seed_key=key)
            QuestionHistory.objects.create(question=q, at=now, by_label=BY, what=WHAT + (": answered" if status == "answered" else ": open"))


class Migration(migrations.Migration):
    dependencies = [("officecontent", "0003_permissions")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
