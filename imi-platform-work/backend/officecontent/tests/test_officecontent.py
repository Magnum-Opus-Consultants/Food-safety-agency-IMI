"""Your input, Compliance, Report layouts and Questions (Louis's office design, IMI website mock-up, 6 Nov 2026): who may see and change
what (the design's ROLES; refused roles get 403), that every write is stored with who and when (and a history where kept), and that the
fixed texts are the design's own wording."""
import hashlib
import io
import uuid
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.db import DatabaseError, transaction
from django.test import TestCase

from officecontent import views
from officecontent.models import ContentBlock, ContentBlockHistory, Note, NoteFile, Question, QuestionHistory
from people.models import Assignment, Person

API = "/api/v1/office/officecontent/"
# the design's collectNotes() as each role sees it (pages hidden from the role give no notes)
GROUPS_HO = ["morning", "abattoirs", "daily", "visits", "sched", "nc", "evals", "people", "input", "has", "classify", "layouts", "access",
             "questions"]
GROUPS_RM = [g for g in GROUPS_HO if g != "questions"]
GROUPS_OUTSIDE = ["morning", "abattoirs", "daily", "sched", "nc", "people", "has", "classify", "access"]


def person(login, role, scope_type="national", scope_value=""):
    p = Person.create_with_user(login, f"{login.title()} (invented)", password=None)
    Assignment.objects.create(person=p, role_id=role, scope_type=scope_type, scope_value=scope_value)
    return p


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ho = person("ho1", "ho")
        cls.imi = person("imi1", "imi_manager")
        cls.ceo = person("ceo1", "ceo")
        cls.rm = person("rm1", "rm", "province", "Province North (invented)")
        cls.arm = person("arm1", "arm", "province", "Province North (invented)")
        cls.peo = person("peo1", "peo", "province", "Province North (invented)")
        cls.neo = person("neo1", "neo")
        cls.ind = person("ind1", "industry", "abattoir", "INV-A")
        cls.vet = person("vet1", "veterinarian", "abattoir", "INV-A")
        cls.insp = person("insp1", "inspector", "abattoir", "INV-A")
        cls.care = person("care1", "caretaker")

    def as_(self, who):
        self.client.logout()
        if who is not None:
            self.client.force_login(who.user)

    def get(self, who, path):
        self.as_(who)
        return self.client.get(API + path)

    def post(self, who, path, body):
        self.as_(who)
        return self.client.post(API + path, body, content_type="application/json")


class RolesTests(Base):
    """The design's ROLES: Your input and Report layouts for FSA (head office, IMI manager, CEO, regional managers); Questions for head
    office only (not the regional manager); Compliance for everyone. Keeping texts up to date: head office and the IMI manager."""

    def callers(self):
        return {"ho": self.ho, "imi": self.imi, "ceo": self.ceo, "rm": self.rm, "arm": self.arm, "peo": self.peo, "neo": self.neo,
                "ind": self.ind, "vet": self.vet, "insp": self.insp, "care": self.care}

    def check(self, allowed, call):
        for name, who in self.callers().items():
            r = call(who)
            with self.subTest(caller=name):
                if name in allowed:
                    self.assertNotIn(r.status_code, (401, 403, 500), f"{name}: {r.status_code}")
                else:
                    self.assertEqual(r.status_code, 403, f"{name}: {r.status_code}")
        self.as_(None)
        r = call(None)
        self.assertIn(r.status_code, (401, 403))

    def test_your_input_is_fsa_only(self):
        fsa = {"ho", "imi", "ceo", "rm", "arm"}
        self.check(fsa, lambda w: self.get(w, "notes") if w else self.client.get(API + "notes"))
        self.check(fsa, lambda w: self.post(w, "notes/add", {"bad": 1}) if w else self.client.post(API + "notes/add", {}))
        self.check(fsa, lambda w: self.get(w, f"notes/file?id={uuid.uuid4()}") if w else self.client.get(API + "notes/file"))

    def test_report_layouts_are_fsa_only(self):
        self.check({"ho", "imi", "ceo", "rm", "arm"}, lambda w: self.get(w, "layouts") if w else self.client.get(API + "layouts"))

    def test_questions_are_head_office_only_not_the_regional_manager(self):
        self.check({"ho", "imi", "ceo"}, lambda w: self.get(w, "questions") if w else self.client.get(API + "questions"))

    def test_compliance_is_shown_to_everyone(self):
        self.check({"ho", "imi", "ceo", "rm", "arm", "peo", "neo", "ind", "vet", "insp"},
                   lambda w: self.get(w, "compliance") if w else self.client.get(API + "compliance"))

    def test_only_head_office_keeps_the_texts_and_questions_up_to_date(self):
        self.check({"ho", "imi"}, lambda w: self.post(w, "texts/save", {"bad": 1}) if w else self.client.post(API + "texts/save", {}))
        self.check({"ho", "imi"}, lambda w: self.post(w, "questions/save", {"action": "bad"}) if w else self.client.post(API + "questions/save", {}))

    def test_the_pages_say_who_may_write(self):
        self.assertTrue(self.get(self.rm, "notes").json()["can_write"])
        self.assertTrue(self.get(self.ho, "compliance").json()["can_manage"])
        self.assertFalse(self.get(self.ceo, "compliance").json()["can_manage"])
        self.assertFalse(self.get(self.rm, "layouts").json()["can_manage"])
        self.assertFalse(self.get(self.peo, "compliance").json()["can_manage"])
        self.assertNotIn("history", self.get(self.peo, "compliance").json()["sections"][0])


class NotesTests(Base):
    def test_a_note_is_stored_with_who_and_when_and_shown_back_newest_first(self):
        r = self.post(self.rm, "notes/add", {"topic": "PEOs and provinces", "text": "  Call the PEO about the staffing table (made-up)  "})
        self.assertEqual(r.status_code, 201, r.content)
        n = Note.objects.get(pk=r.json()["note"]["id"])
        self.assertEqual((n.topic, n.text, n.author, n.author_label), ("PEOs and provinces", "Call the PEO about the staffing table (made-up)",
                                                                     self.rm, "Rm1 (invented)"))
        self.post(self.ho, "notes/add", {"topic": "Other", "text": "A second note (made-up)"})
        body = self.get(self.imi, "notes").json()
        self.assertEqual(body["count"], 2)
        self.assertEqual([x["text"] for x in body["notes"]], ["A second note (made-up)", "Call the PEO about the staffing table (made-up)"])
        self.assertEqual(body["notes"][1]["who"], "Rm1 (invented)")
        self.assertRegex(body["notes"][1]["when"], r"^\d{1,2} [A-Z][a-z]{2} \d{4} \d\d:\d\d$")
        self.assertEqual(body["topics"][0], "Reports and deadlines")
        self.assertEqual(len(body["topics"]), 7)

    def test_files_are_saved_with_the_note_and_can_be_downloaded(self):
        self.as_(self.ho)
        photo = SimpleUploadedFile("chiller photo.jpg", b"\xff\xd8\xff" + b"x" * 500, content_type="image/jpeg")
        letter = SimpleUploadedFile("C:\\fakepath\\letter (made-up).pdf", b"%PDF-1.4 made-up", content_type="application/pdf")
        r = self.client.post(API + "notes/add", {"topic": "Department / DoA", "text": "", "files": [photo, letter]})
        self.assertEqual(r.status_code, 201, r.content)
        note = r.json()["note"]
        self.assertEqual(note["text"], "(file only)")                 # the design's text for a note with files only
        self.assertEqual([f["name"] for f in note["files"]], ["chiller photo.jpg", "letter (made-up).pdf"])
        self.assertTrue(all(f["has_file"] for f in note["files"]))
        f = NoteFile.objects.get(pk=note["files"][0]["id"])
        self.assertEqual((f.added_by, f.size, f.sha256), (self.ho, 503, hashlib.sha256(b"\xff\xd8\xff" + b"x" * 500).hexdigest()))
        d = self.get(self.arm, f"notes/file?id={note['files'][1]['id']}")
        self.assertEqual(d.status_code, 200)
        self.assertEqual(d.content, b"%PDF-1.4 made-up")
        self.assertEqual(d["Content-Type"], "application/pdf")
        self.assertTrue(d["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(d["X-Content-Type-Options"], "nosniff")
        self.assertEqual(self.get(self.peo, f"notes/file?id={note['files'][1]['id']}").status_code, 403)
        self.assertEqual(self.get(self.ho, "notes/file?id=not-an-id").status_code, 404)

    def test_refused_notes(self):
        self.assertEqual(self.post(self.ho, "notes/add", {"text": "no topic"}).status_code, 400)
        self.assertEqual(self.post(self.ho, "notes/add", {"topic": "Not a topic", "text": "x"}).status_code, 400)
        r = self.post(self.ho, "notes/add", {"topic": "Other", "text": "   "})
        self.assertEqual((r.status_code, r.json()["detail"]), (400, "Type a note or load a file first."))
        self.assertEqual(self.post(self.ho, "notes/add", {"topic": "Other", "text": ["a list"]}).status_code, 400)
        self.assertEqual(self.post(self.ho, "notes/add", {"topic": "Other", "text": "x" * 10001}).status_code, 400)
        self.as_(self.ho)
        six = [SimpleUploadedFile(f"f{i}.txt", b"made-up") for i in range(6)]
        self.assertEqual(self.client.post(API + "notes/add", {"topic": "Other", "files": six}).status_code, 400)
        self.assertEqual(self.client.post(API + "notes/add", {"topic": "Other", "files": [SimpleUploadedFile("e.txt", b"")]}).status_code, 400)
        with mock.patch.object(views, "MAX_FILE_BYTES", 10):
            r = self.client.post(API + "notes/add", {"topic": "Other", "files": [SimpleUploadedFile("big.txt", b"x" * 11)]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("big.txt is larger than", r.json()["detail"])
        self.assertEqual(Note.objects.count(), 0)
        self.assertEqual(self.post(self.peo, "notes/add", {"topic": "Other", "text": "PEO may not write"}).status_code, 403)

    def test_notes_and_their_files_are_never_changed_or_deleted(self):
        self.post(self.ho, "notes/add", {"topic": "Other", "text": "Written once (made-up)"})
        n = Note.objects.get()
        for change in (lambda: Note.objects.filter(pk=n.pk).update(text="changed"), lambda: Note.objects.filter(pk=n.pk).delete()):
            with self.assertRaises(DatabaseError), transaction.atomic():
                change()
        self.assertEqual(Note.objects.get().text, "Written once (made-up)")


class ComplianceTests(Base):
    def test_sections_are_the_designs_own_wording(self):
        body = self.get(self.peo, "compliance").json()
        self.assertEqual([s["title"] for s in body["sections"]],
                         ["1. Legal basis", "2. Privacy (POPIA)", "3. Terms and conditions of use (draft)", "4. How the figures are worked out"])
        legal, privacy, terms, rules = body["sections"]
        self.assertEqual(len(legal["items"]), 7)
        self.assertTrue(legal["items"][0].startswith("**Meat Safety Act 40 of 2000, section 11(1):** the owner of an abattoir must procure"))
        self.assertIn("**Section 17:** information acquired in the work is confidential. (note 17)", legal["items"][3])
        self.assertEqual(privacy["items"][-1], "Records are kept for 5 years (Louis, 28 and 29 October 2026).")
        self.assertEqual(terms["note"], "Draft wording for FSA to approve. It is not legal advice and has not been checked by an attorney.")
        self.assertEqual(len(terms["items"]), 7)
        self.assertEqual(rules["items"][-1], "**Averages** are plain means of the abattoirs that were scored, so read them with the number scored.")

    def test_the_notes_from_the_pages_follow_the_roles_tabs(self):
        self.assertEqual([g["tab"] for g in self.get(self.ho, "compliance").json()["page_notes"]], GROUPS_HO)
        self.assertEqual([g["tab"] for g in self.get(self.rm, "compliance").json()["page_notes"]], GROUPS_RM)
        for who in (self.peo, self.neo, self.ind):
            self.assertEqual([g["tab"] for g in self.get(who, "compliance").json()["page_notes"]], GROUPS_OUTSIDE)
        vet_tabs = [g["tab"] for g in self.get(self.vet, "compliance").json()["page_notes"]]
        self.assertNotIn("people", vet_tabs)
        self.assertNotIn("access", vet_tabs)
        g = {x["tab"]: x for x in self.get(self.ho, "compliance").json()["page_notes"]}
        self.assertEqual(g["input"]["title"], "Your input")
        self.assertEqual(g["input"]["items"][0], "Write anything here as you remember it: contacts, rules, report names, what the Department "
                                                 "asks for, what a PEO wants. Load a document or photo with it.")
        self.assertEqual(g["questions"]["items"], ["What is still open for Louis, and what is already answered."])


class TextSaveTests(Base):
    def block(self, key):
        return ContentBlock.objects.get(key=key)

    def test_head_office_saves_a_text_with_who_when_and_history(self):
        b = self.block("comp.terms")
        items = list(b.items)
        items[-1] = "**This platform:** made-up data only while it is being built (made-up wording for the test)."
        r = self.post(self.imi, "texts/save", {"key": "comp.terms", "title": b.title, "note": b.note, "items": items, "version": 1})
        self.assertEqual(r.status_code, 200, r.content)
        out = r.json()["block"]
        self.assertTrue(r.json()["changed"])
        self.assertEqual((out["version"], out["changed_by"], out["items"][-1]), (2, "Imi1 (invented)", items[-1]))
        self.assertEqual([h["who"] for h in out["history"]], ["Louis's design (loaded by the program)", "Imi1 (invented)"])
        self.assertIn("Saved (version 2)", out["history"][1]["what"])
        b.refresh_from_db()
        self.assertEqual((b.version, b.changed_by, b.items[-1]), (2, self.imi, items[-1]))
        h = ContentBlockHistory.objects.filter(block=b).order_by("-version").first()
        self.assertEqual((h.by, h.items), (self.imi, items))
        # everybody reads the new text
        terms = [s for s in self.get(self.ind, "compliance").json()["sections"] if s["key"] == "comp.terms"][0]
        self.assertEqual(terms["items"][-1], items[-1])

    def test_a_save_over_a_newer_text_is_refused(self):
        b = self.block("comp.legal")
        first = self.post(self.ho, "texts/save", {"key": "comp.legal", "title": "1. Legal basis (changed)", "note": "", "items": b.items, "version": 1})
        self.assertEqual(first.status_code, 200)
        late = self.post(self.imi, "texts/save", {"key": "comp.legal", "title": "1. Legal basis", "note": "", "items": ["x"], "version": 1})
        self.assertEqual(late.status_code, 409)
        self.assertIn("Ho1 (invented) changed this text", late.json()["detail"])
        self.assertEqual(late.json()["block"]["version"], 2)
        self.assertEqual(self.block("comp.legal").title, "1. Legal basis (changed)")

    def test_nothing_changed_and_refused_bodies(self):
        b = self.block("layouts.parts")
        same = self.post(self.ho, "texts/save", {"key": b.key, "title": b.title, "note": "", "items": b.items, "version": 1})
        self.assertEqual((same.status_code, same.json()["changed"]), (200, False))
        self.assertEqual(self.block("layouts.parts").version, 1)
        bad_row = self.post(self.ho, "texts/save", {"key": b.key, "title": b.title, "items": [["only", "two"]], "version": 1})
        self.assertEqual(bad_row.status_code, 400)
        no_part = self.post(self.ho, "texts/save", {"key": b.key, "title": b.title, "items": [["", "a", "b"]], "version": 1})
        self.assertEqual(no_part.status_code, 400)
        self.assertEqual(self.post(self.ho, "texts/save", {"key": b.key, "title": "  ", "items": [], "version": 1}).status_code, 400)
        self.assertEqual(self.post(self.ho, "texts/save", {"key": b.key, "title": "T", "items": [], "version": "1"}).status_code, 400)
        self.assertEqual(self.post(self.ho, "texts/save", {"key": "no.such", "title": "T", "items": [], "version": 1}).status_code, 404)
        self.assertEqual(self.post(self.ho, "texts/save", {"title": "T", "items": [], "version": 1}).status_code, 400)

    def test_a_table_row_is_saved_and_shown_in_report_layouts(self):
        b = self.block("layouts.parts")
        rows = b.items + [["Annexure C photographs", "Not in the report", "Chosen photos from the daily records (made-up row)"]]
        r = self.post(self.ho, "texts/save", {"key": b.key, "title": b.title, "items": rows, "version": 1})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn("1 row new or reworded", r.json()["block"]["history"][-1]["what"])
        parts = self.get(self.rm, "layouts").json()["blocks"][0]
        self.assertEqual(parts["items"][-1][0], "Annexure C photographs")

    def test_the_history_is_append_only(self):
        h = ContentBlockHistory.objects.first()
        with self.assertRaises(DatabaseError), transaction.atomic():
            ContentBlockHistory.objects.filter(pk=h.pk).update(what="rewritten")
        with self.assertRaises(DatabaseError), transaction.atomic():
            ContentBlock.objects.filter(key="comp.legal").delete()


class LayoutsTests(Base):
    def test_the_layouts_are_the_designs_own_wording(self):
        blocks = {b["key"]: b for b in self.get(self.arm, "layouts").json()["blocks"]}
        parts = blocks["layouts.parts"]
        self.assertEqual(parts["title"], "Report layouts (draft)")
        self.assertEqual(len(parts["items"]), 10)
        self.assertEqual(parts["items"][0], ["Cover and document control", "Typed by head office",
                                             "Province, period and date submitted filled in automatically; lateness against the 7th and 10th shown."])
        self.assertEqual(parts["items"][-1], ["Annexure B documents submitted", "Typed list", "Ticked automatically as the monthly documents arrive."])
        self.assertEqual(blocks["layouts.national"]["title"], "National monthly report")
        self.assertEqual(blocks["layouts.todo"]["items"], ["Quarterly APS report to the Department", "Inspector competency record",
                                                           "Non-compliance register for the Department on request",
                                                           "Industry statistics (condemnations, throughput)"])


class QuestionsTests(Base):
    def test_the_questions_are_the_designs_own(self):
        body = self.get(self.ceo, "questions").json()
        self.assertEqual((len(body["open"]), len(body["answered"])), (14, 7))
        self.assertEqual(body["open"][0]["text"], "Which HAS cut-off separates Silver from Bronze? Gold is 95 and above.")
        self.assertEqual(body["open"][-1]["text"], "Languages for inspectors: English only, or also Afrikaans and others?")
        self.assertEqual(body["answered"][0]["answer"], "Classification and APS are in scope.")
        self.assertFalse(body["can_manage"])

    def test_head_office_adds_answers_rewords_and_reopens_each_with_history(self):
        r = self.post(self.ho, "questions/save", {"action": "add", "text": "Who signs the monthly pack? (made-up question)"})
        self.assertEqual(r.status_code, 201, r.content)
        qid = r.json()["id"]
        self.assertEqual(r.json()["open"][-1]["text"], "Who signs the monthly pack? (made-up question)")
        self.assertEqual(len(r.json()["open"]), 15)
        r = self.post(self.imi, "questions/save", {"action": "edit", "id": qid, "text": "Who signs the monthly pack for the PEO? (made-up)"})
        self.assertEqual(r.status_code, 200)
        r = self.post(self.ho, "questions/save", {"action": "answer", "id": qid, "answer": "The regional manager signs it (made-up answer)."})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["open"]), 14)
        self.assertEqual(r.json()["answered"][-1]["answer"], "The regional manager signs it (made-up answer).")
        self.assertEqual(self.post(self.ho, "questions/save", {"action": "answer", "id": qid}).status_code, 409)
        r = self.post(self.ho, "questions/save", {"action": "reopen", "id": qid})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["open"][-1]["id"], qid)
        q = Question.objects.get(pk=qid)
        self.assertEqual((q.status, q.changed_by, q.created_by), ("open", self.ho, self.ho))
        hist = [(h.by, h.what) for h in QuestionHistory.objects.filter(question=q).order_by("at", "id")]
        self.assertEqual([h[0] for h in hist], [self.ho, self.imi, self.ho, self.ho])
        self.assertTrue(hist[0][1].startswith("Question added"))
        self.assertTrue(hist[1][1].startswith("Question reworded. Was: Who signs the monthly pack? (made-up question)"))
        self.assertTrue(hist[2][1].startswith("Marked answered"))
        self.assertTrue(hist[3][1].startswith("Reopened"))
        shown = [x for x in self.get(self.ho, "questions").json()["open"] if x["id"] == qid][0]
        self.assertEqual([h["who"] for h in shown["history"]], ["Ho1 (invented)", "Imi1 (invented)", "Ho1 (invented)", "Ho1 (invented)"])

    def test_answering_without_new_words_keeps_the_question_as_the_answer(self):
        q = Question.objects.filter(status="open").order_by("order").first()
        r = self.post(self.ho, "questions/save", {"action": "answer", "id": str(q.question_id)})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["answered"][-1]["answer"], q.text)

    def test_refused_question_changes(self):
        self.assertEqual(self.post(self.ho, "questions/save", {"action": "drop"}).status_code, 400)
        self.assertEqual(self.post(self.ho, "questions/save", {"action": "add", "text": "  "}).status_code, 400)
        self.assertEqual(self.post(self.ho, "questions/save", {"action": "edit", "id": "x", "text": "y"}).status_code, 400)
        self.assertEqual(self.post(self.ho, "questions/save", {"action": "edit", "id": str(uuid.uuid4()), "text": "y"}).status_code, 404)
        q = Question.objects.filter(status="open").first()
        self.assertEqual(self.post(self.ho, "questions/save", {"action": "reopen", "id": str(q.question_id)}).status_code, 409)
        self.assertEqual(self.post(self.rm, "questions/save", {"action": "add", "text": "RM may not"}).status_code, 403)
        self.assertEqual(Question.objects.count(), 21)
        h = QuestionHistory.objects.first()
        with self.assertRaises(DatabaseError), transaction.atomic():
            QuestionHistory.objects.filter(pk=h.pk).delete()


class SeedTests(TestCase):
    def test_the_seed_loads_the_designs_made_up_notes_once(self):
        out = io.StringIO()
        call_command("seed_officecontent", stdout=out)
        call_command("seed_officecontent", stdout=out)
        self.assertIn("0 made-up note(s) loaded, 4 already there", out.getvalue())
        notes = list(Note.objects.order_by("-created_at"))
        self.assertEqual([n.topic for n in notes], ["Reports and deadlines", "PEOs and provinces", "Non-conformance types",
                                                    "Inspectors and structure"])
        self.assertEqual(notes[0].text, "Provincial reports are due by the 7th; the national pack by the 10th (demo note).")
        self.assertEqual(notes[1].author_label, "Regional manager (demo)")
        self.assertEqual([f.name for f in notes[1].files.all()], ["PEO letter scan (demo).pdf"])
        self.assertIsNone(notes[1].files.get().content)

    def test_the_seed_refuses_a_real_database(self):
        from people.tests.kinds import mark_database
        mark_database("real")
        with self.assertRaises(CommandError):
            call_command("seed_officecontent", stdout=io.StringIO())
        self.assertEqual(Note.objects.count(), 0)
