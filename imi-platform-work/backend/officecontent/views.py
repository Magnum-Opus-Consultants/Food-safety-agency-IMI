"""The routes of four office tabs (Louis's design, IMI website mock-up - DEMO COPY for Department, 6 Nov 2026), under /api/v1/office/:

  GET  officecontent/notes             Your input: the topics and every note, newest first, with its files    notes.read
  POST officecontent/notes/add         add a note: topic, text and files (multipart; JSON without files)     notes.write
  GET  officecontent/notes/file?id=    one file of a note, as a download                                     notes.read
  GET  officecontent/compliance        Compliance: sections 1-4 and the notes from the pages the caller sees  compliance.read
  GET  officecontent/layouts           Report layouts: the table and the two cards                          layouts.read
  GET  officecontent/questions         Questions: still open and answered                                   questions.read
  POST officecontent/questions/save    head office keeps the questions up to date (add, edit, answer, reopen) texts.manage
  POST officecontent/texts/save        head office keeps a fixed text up to date (Compliance, Report layouts) texts.manage

Who may do what is the design's ROLES (migration 0003). None of these texts or notes belongs to an abattoir, so there is no abattoir
scope: the tab itself is the boundary (the PEO, the NEO and industry are refused Your input, Report layouts and Questions; the regional
manager is refused Questions). Every write keeps who and when on the row and, for texts and questions, a history line (append-only).
"""
import hashlib
import re
import uuid
from urllib.parse import quote

from django.db import transaction
from django.db.models import BooleanField, ExpressionWrapper, Prefetch, Q
from django.http import Http404, HttpResponse
from django.utils import timezone
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from core.access import person_permissions
from ledger.views import person_of
from people.scope import current_assignments

from .models import NOTE_TOPICS, ContentBlock, ContentBlockHistory, Note, NoteFile, Question, QuestionHistory

NO_STORE = {"Cache-Control": "no-store"}
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

MAX_FILES = 5                          # files on one note
MAX_FILE_BYTES = 10 * 1024 * 1024      # one file
MAX_NOTE_CHARS = 10000
MAX_TITLE = 300
MAX_NOTE = 2000
MAX_LINE = 4000
MAX_CELL = 1000
MAX_ITEMS = 200
MAX_QUESTION = 3000

# The tabs the design hides per role (views.js ROLE_VIEWS, the frame): the notes from those pages are not shown in Compliance either.
OUTSIDE_HIDE = ["evals", "input", "layouts", "questions", "visits"]
HIDE = {"ho": [], "rm": ["questions"], "peo": OUTSIDE_HIDE, "dept": OUTSIDE_HIDE, "ind": OUTSIDE_HIDE,
        "vet": OUTSIDE_HIDE + ["people", "access"]}


def when(dt):
    t = timezone.localtime(dt)
    return f"{t.day} {MON[t.month - 1]} {t.year} {t:%H:%M}"


def iso(dt):
    return timezone.localtime(dt).isoformat(timespec="seconds")


def can(request, perm):
    return perm in person_permissions(request)


def bad(detail, status=400):
    return Response({"detail": detail}, status=status, headers=NO_STORE)


def view_key(person):
    """The frame's viewOf(me) (views.js): the widest of the person's roles wins."""
    roles = set(current_assignments(person).values_list("role_id", flat=True))
    if roles & {"ceo", "imi_manager", "ho"}:
        return "ho"
    if roles & {"rm", "arm"}:
        return "rm"
    if "neo" in roles:
        return "dept"
    if "peo" in roles:
        return "peo"
    if "industry" in roles:
        return "ind"
    return "vet"                       # a vet, or an inspector who reads the terms: the narrowest office view


def hidden_tabs(person):
    return set(HIDE[view_key(person)])


# ---------- Your input ----------

def file_json(f):
    return {"id": str(f.file_id), "name": f.name, "size": f.size, "has_file": bool(getattr(f, "has_content", f.content is not None))}


def note_json(n):
    return {"id": str(n.note_id), "topic": n.topic, "text": n.text, "who": n.author_label, "when": when(n.created_at),
            "at": iso(n.created_at), "files": [file_json(f) for f in n.files.all()]}


def files_without_content():
    return NoteFile.objects.defer("content").annotate(
        has_content=ExpressionWrapper(Q(content__isnull=False), output_field=BooleanField())).order_by("position", "added_at")


class NotesView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "notes.read"

    def get(self, request):
        person_of(request)
        notes = list(Note.objects.prefetch_related(Prefetch("files", queryset=files_without_content())).order_by("-created_at"))
        return Response({"topics": NOTE_TOPICS, "notes": [note_json(n) for n in notes], "count": len(notes),
                         "can_write": can(request, "notes.write"),
                         "limits": {"files": MAX_FILES, "file_mb": MAX_FILE_BYTES // (1024 * 1024), "chars": MAX_NOTE_CHARS}},
                        headers=NO_STORE)


def clean_name(name):
    base = re.split(r"[\\/]", str(name or ""))[-1]
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip().strip(".") or "file"
    if len(base) > 200:
        stem, dot, ext = base.rpartition(".")
        base = (stem[:190] + "." + ext[:9]) if dot and len(ext) <= 9 else base[:200]
    return base


def clean_type(ct):
    ct = str(ct or "").split(";")[0].strip().lower()
    return ct if re.fullmatch(r"[a-z0-9][a-z0-9.+-]*/[a-z0-9][a-z0-9.+-]*", ct) and len(ct) <= 100 else ""


class NoteAddView(APIView):
    http_method_names = ["post", "options"]
    required_permission = "notes.write"
    parser_classes = [MultiPartParser, JSONParser]

    def post(self, request):
        person = person_of(request)
        data = request.data
        topic = data.get("topic") if hasattr(data, "get") else None
        text = data.get("text") if hasattr(data, "get") else None
        if not isinstance(topic, str) or topic not in NOTE_TOPICS:
            return bad("Choose one of the topics.")
        if text is not None and not isinstance(text, str):
            return bad("The note must be text.")
        text = (text or "").strip()
        files = request.FILES.getlist("files")
        if not text and not files:
            return bad("Type a note or load a file first.")
        if len(text) > MAX_NOTE_CHARS:
            return bad(f"The note is too long: at most {MAX_NOTE_CHARS} characters.")
        if len(files) > MAX_FILES:
            return bad(f"At most {MAX_FILES} files on one note.")
        for f in files:
            if f.size > MAX_FILE_BYTES:
                return bad(f"{clean_name(f.name)} is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB.")
            if f.size == 0:
                return bad(f"{clean_name(f.name)} is empty.")
        now = timezone.now()
        with transaction.atomic():
            note = Note.objects.create(topic=topic, text=text or "(file only)", author=person, author_label=person.display_name,
                                       created_at=now)
            for i, f in enumerate(files):
                body = f.read()
                NoteFile.objects.create(note=note, name=clean_name(f.name), content_type=clean_type(f.content_type), size=len(body),
                                        sha256=hashlib.sha256(body).hexdigest(), content=body, added_by=person, added_at=now, position=i)
        note = Note.objects.prefetch_related(Prefetch("files", queryset=files_without_content())).get(pk=note.pk)
        return Response({"note": note_json(note)}, status=201, headers=NO_STORE)


class NoteFileView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "notes.read"

    def get(self, request):
        person_of(request)
        try:
            fid = uuid.UUID(str(request.query_params.get("id") or ""))
        except ValueError:
            raise Http404
        f = NoteFile.objects.filter(pk=fid, content__isnull=False).first()
        if f is None:
            raise Http404
        r = HttpResponse(bytes(f.content), content_type=f.content_type or "application/octet-stream")
        ascii_name = re.sub(r'[^A-Za-z0-9._ ()-]', "_", f.name) or "file"
        r["Content-Disposition"] = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(f.name)}"
        r["Cache-Control"] = "no-store"
        r["X-Content-Type-Options"] = "nosniff"
        return r


# ---------- the fixed texts (Compliance, Report layouts) ----------

def hist_line(h):
    return {"when": when(h.at), "who": h.by_label, "what": h.what}


def block_histories(blocks):
    """The history lines of these blocks in one query (only head office gets them), oldest first."""
    out = {}
    for h in ContentBlockHistory.objects.filter(block__in=[b.key for b in blocks]).only("block_id", "at", "by_label", "what").order_by("at", "id"):
        out.setdefault(h.block_id, []).append(hist_line(h))
    return out


def block_json(b, history=None):
    d = {"key": b.key, "kind": b.kind, "tab": b.tab, "title": b.title, "note": b.note, "items": b.items, "version": b.version,
         "changed_by": b.changed_by_label, "changed_at": when(b.changed_at)}
    if history is True:
        history = block_histories([b])
    if history is not None:
        d["history"] = history.get(b.key, [])
    return d


def blocks_json(blocks, manage):
    blocks = list(blocks)
    hist = block_histories(blocks) if manage else None
    return [block_json(b, hist) for b in blocks]


class ComplianceView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "compliance.read"

    def get(self, request):
        person = person_of(request)
        manage = can(request, "texts.manage")
        hide = hidden_tabs(person)
        sections = ContentBlock.objects.filter(page="compliance").order_by("order")
        notes = ContentBlock.objects.filter(page="pagenotes").exclude(tab__in=hide).order_by("order")
        return Response({"sections": blocks_json(sections, manage), "page_notes": blocks_json(notes, manage), "can_manage": manage},
                        headers=NO_STORE)


class LayoutsView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "layouts.read"

    def get(self, request):
        person_of(request)
        manage = can(request, "texts.manage")
        blocks = ContentBlock.objects.filter(page="layouts").order_by("order")
        return Response({"blocks": blocks_json(blocks, manage), "can_manage": manage}, headers=NO_STORE)


def _one_line(s, limit, what):
    if not isinstance(s, str):
        raise ValueError(f"{what} must be text.")
    s = re.sub(r"\s*[\r\n]+\s*", " ", s).strip()
    if len(s) > limit:
        raise ValueError(f"{what} is too long: at most {limit} characters.")
    return s


def clean_items(kind, items):
    if not isinstance(items, list):
        raise ValueError("The lines must be a list.")
    out = []
    for i, it in enumerate(items, start=1):
        if kind == "table":
            if not isinstance(it, list) or len(it) != 3:
                raise ValueError(f"Row {i} needs three parts: part | today | in the platform.")
            row = [_one_line(c, MAX_CELL, f"Row {i}") for c in it]
            if not any(row):
                continue
            if not row[0]:
                raise ValueError(f"Row {i} has no part name.")
            out.append(row)
        else:
            line = _one_line(it, MAX_LINE, f"Line {i}")
            if line:
                out.append(line)
    if len(out) > MAX_ITEMS:
        raise ValueError(f"At most {MAX_ITEMS} lines.")
    return out


def change_summary(old, new):
    parts = []
    if old.title != new["title"]:
        parts.append(f"title changed from \"{old.title}\" to \"{new['title']}\"")
    if old.note != new["note"]:
        parts.append("note changed" if old.note and new["note"] else "note added" if new["note"] else "note removed")
    key = (lambda x: tuple(x)) if old.kind == "table" else (lambda x: x)
    before, after = [key(x) for x in old.items], [key(x) for x in new["items"]]
    added = sum(1 for x in after if x not in before)
    removed = sum(1 for x in before if x not in after)
    word = "row" if old.kind == "table" else "line"
    if added:
        parts.append(f"{added} {word}{'s' if added > 1 else ''} new or reworded")
    if removed:
        parts.append(f"{removed} {word}{'s' if removed > 1 else ''} removed or reworded")
    if not added and not removed and before != after:
        parts.append(f"{word}s put in a new order")
    return "; ".join(parts)


class TextSaveView(APIView):
    """Head office keeps one fixed text up to date. The version it opened must still be the current one (409 otherwise)."""
    http_method_names = ["post", "options"]
    required_permission = "texts.manage"

    def post(self, request):
        person = person_of(request)
        d = request.data if isinstance(request.data, dict) else {}
        key = d.get("key")
        if not isinstance(key, str) or not key:
            return bad("Which text? (key)")
        try:
            title = _one_line(d.get("title", ""), MAX_TITLE, "The title")
            note = d.get("note", "") or ""
            if not isinstance(note, str) or len(note.strip()) > MAX_NOTE:
                raise ValueError(f"The note is too long: at most {MAX_NOTE} characters.")
            note = note.strip()
            version = d.get("version")
            if not isinstance(version, int) or isinstance(version, bool):
                raise ValueError("Which version did you change? (version)")
        except ValueError as e:
            return bad(str(e))
        if not title:
            return bad("The title cannot be empty.")
        with transaction.atomic():
            b = ContentBlock.objects.select_for_update().filter(key=key).first()
            if b is None:
                return bad("There is no such text.", 404)
            try:
                items = clean_items(b.kind, d.get("items"))
            except ValueError as e:
                return bad(str(e))
            if b.version != version:
                return Response({"detail": f"{b.changed_by_label} changed this text on {when(b.changed_at)}, after you opened it. "
                                           "Your change was not saved: open it again and redo the change.",
                                 "block": block_json(b, True)}, status=409, headers=NO_STORE)
            new = {"title": title, "note": note, "items": items}
            what = change_summary(b, new)
            if not what:
                return Response({"block": block_json(b, True), "changed": False, "detail": "Nothing was changed."}, headers=NO_STORE)
            now = timezone.now()
            b.title, b.note, b.items = title, note, items
            b.version += 1
            b.changed_by, b.changed_by_label, b.changed_at = person, person.display_name, now
            b.save()
            ContentBlockHistory.objects.create(block=b, version=b.version, at=now, by=person, by_label=person.display_name,
                                               what=f"Saved (version {b.version}): {what}", title=title, note=note, items=items)
        return Response({"block": block_json(b, True), "changed": True}, headers=NO_STORE)


# ---------- Questions ----------

def question_json(q, history=None):
    d = {"id": str(q.question_id), "status": q.status, "text": q.text, "answer": q.answer, "order": q.order,
         "changed_by": q.changed_by_label, "changed_at": when(q.changed_at)}
    if history is not None:
        d["history"] = history.get(q.question_id, [])
    return d


def questions_body(request):
    manage = can(request, "texts.manage")
    qs = list(Question.objects.order_by("order", "created_at"))
    hist = None
    if manage:                                             # head office: every question's history, in one query
        hist = {}
        for h in QuestionHistory.objects.only("question_id", "at", "by_label", "what").order_by("at", "id"):
            hist.setdefault(h.question_id, []).append(hist_line(h))
    return {"open": [question_json(q, hist) for q in qs if q.status == "open"],
            "answered": [question_json(q, hist) for q in qs if q.status == "answered"], "can_manage": manage}


class QuestionsView(APIView):
    http_method_names = ["get", "options"]
    required_permission = "questions.read"

    def get(self, request):
        person_of(request)
        return Response(questions_body(request), headers=NO_STORE)


def _next_order(status):
    last = Question.objects.filter(status=status).order_by("-order").values_list("order", flat=True).first()
    return (last or 0) + 1


class QuestionSaveView(APIView):
    """action: 'add' {text} | 'edit' {id, text} | 'answer' {id, answer} | 'reopen' {id}. Each writes a history line."""
    http_method_names = ["post", "options"]
    required_permission = "texts.manage"

    def post(self, request):
        person = person_of(request)
        d = request.data if isinstance(request.data, dict) else {}
        action = d.get("action")
        if action not in ("add", "edit", "answer", "reopen"):
            return bad("action must be add, edit, answer or reopen.")
        now = timezone.now()
        who = person.display_name

        def line(s, what):
            v = _one_line(s if s is not None else "", MAX_QUESTION, what)
            if not v:
                raise ValueError(f"{what} cannot be empty.")
            return v

        with transaction.atomic():
            try:
                if action == "add":
                    text = line(d.get("text"), "The question")
                    q = Question.objects.create(status="open", order=_next_order("open"), text=text, created_by=person,
                                                created_by_label=who, created_at=now, changed_by=person, changed_by_label=who,
                                                changed_at=now)
                    QuestionHistory.objects.create(question=q, at=now, by=person, by_label=who, what=f"Question added: {text}")
                    return Response({**questions_body(request), "done": "added", "id": str(q.question_id)}, status=201, headers=NO_STORE)
                try:
                    qid = uuid.UUID(str(d.get("id") or ""))
                except ValueError:
                    return bad("Which question? (id)")
                q = Question.objects.select_for_update().filter(pk=qid).first()
                if q is None:
                    return bad("There is no such question.", 404)
                if action == "edit":
                    text = line(d.get("text"), "The wording")
                    field = "answer" if q.status == "answered" else "text"
                    old = getattr(q, field)
                    if old == text:
                        return Response({**questions_body(request), "done": "unchanged"}, headers=NO_STORE)
                    setattr(q, field, text)
                    what = f"{'Answer' if field == 'answer' else 'Question'} reworded. Was: {old}"
                elif action == "answer":
                    if q.status == "answered":
                        return bad("This question is already answered.", 409)
                    answer = line(d.get("answer") if d.get("answer") not in (None, "") else q.text, "The answer")
                    q.status, q.answer, q.order = "answered", answer, _next_order("answered")
                    what = f"Marked answered: {answer}"
                else:
                    if q.status == "open":
                        return bad("This question is already open.", 409)
                    q.status, q.order = "open", _next_order("open")
                    what = f"Reopened (the answer was: {q.answer})"
            except ValueError as e:
                return bad(str(e))
            q.changed_by, q.changed_by_label, q.changed_at = person, who, now
            q.save()
            QuestionHistory.objects.create(question=q, at=now, by=person, by_label=who, what=what)
        return Response({**questions_body(request), "done": action, "id": str(q.question_id)}, headers=NO_STORE)
