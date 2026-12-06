"""Routes of the People and designations tab, the shared staffing route and the Access page (under /api/v1/office/).

Read: designations.read (in the caller's scope). Act (attach documents, submit to the province, record the designation received,
remind the province, send a copy, set the province contacts): designations.act, head office and the regional managers only (Louis,
7 Nov 2026). Read-only roles never receive submission dates or document counts (his rule: the received list and the certificate only).
"""
import datetime
import re
from collections import defaultdict

from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from people.models import AppRole, Assignment, RolePermission, SlaughterLine
from people.scope import abattoirs_in_scope, current_assignments

from .common import NINE, NO_STORE, actor_name, can, person_of, provinces_for, scoped_object
from .models import Designation, DesignationDocument, DesignationEvent, ProvinceContact, VetHours
from .staffing import (GUIDELINE_LABEL, TIER_NAME, day_text, req_text, role_name, staffing_json, staffing_rows, tier_of,
                       vet_required_hours)

READ, ACT = "designations.read", "designations.act"

# The application pack (the design's DESIG_DOCS): [document, 1 = in the audit annex list, 0 = to confirm with the province office]
DOCS = {
    "VET": [("Copy of ID (certified)", 1), ("Qualification: B.V.Sc or equivalent (certified copy)", 1),
            ("Proof of SAVC registration (certificate)", 1), ("Signed IMI declaration", 1), ("Signed code of conduct", 1),
            ("Signed job description", 1), ("Proof of payment", 0), ("The province's own application form (if it has one)", 0)],
    "INS": [("Copy of ID (certified)", 0), ("Qualification certificate (diploma or approved equivalent, certified copy)", 0),
            ("Meat examiner certificate (where required)", 0), ("Signed IMI declaration, code of conduct and job description", 0),
            ("Proof of payment", 0), ("The province's own application form (if it has one)", 0)],
}
LETTER = "__letter__"
COPY_TO = {"abm": "the abattoir manager", "rm": "the regional manager", "peo": "the PEO office", "self": "the person concerned"}
STATUS_WORD = {"not_started": "Not started", "pack_incomplete": "Pack incomplete", "submitted": "Submitted", "designated": "Designated",
               "not_applicable": "n/a"}


def docs_of(d):
    return DOCS["VET" if d.role == "VET" else "INS"]


def demo_name(item):
    if item == LETTER:
        return "Designation letter (demo).pdf"
    return re.sub(r"[^A-Za-z ]", "", item.split(" (")[0]).strip() + " (demo).pdf"


def contact_of(province):
    c = ProvinceContact.objects.filter(province=province).first()
    return {"province": province, "name": c.name if c else "", "email": c.email if c else ""}


def contact_text(c):
    return (c["name"] or "") + (f" <{c['email']}>" if c["email"] else "")


def subject_of(d):
    return f"Designation application: {d.person.display_name} ({role_name(d)}), {d.abattoir.name}, {d.abattoir.province}"


def event(d, person, what, at=None):
    DesignationEvent.objects.create(designation=d, who=person, who_name=actor_name(person) if person else "Platform", what=what,
                                    **({"at": at} if at else {}))


def touch(d, person, fields):
    d.updated_at, d.updated_by = timezone.now(), person
    d.save(update_fields=list(fields) + ["updated_at", "updated_by"])


def bad(code, text, status=400):
    return Response({"detail": code, "text": text}, status=status, headers=NO_STORE)


# ------------------------------------------------------------------ reading

class StaffingView(APIView):
    """GET office/designations/staffing: the shared summary (contract): every abattoir in the caller's scope with the number required
    (guideline + Department) against the people designated and placed, red / amber / green (the design's staffing())."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request):
        person = person_of(request)
        abs_ = abattoirs_in_scope(person, READ).filter(active=True).order_by("province", "name")
        rows = [staffing_json(a, b, s, c) for a, b, s, c in staffing_rows(abs_)]
        return Response({"abattoirs": rows, "guideline": GUIDELINE_LABEL}, headers=NO_STORE)


def _doc_rows(d, have):
    return [{"item": n, "sure": bool(sure), "file_name": have.get(n, "")} for n, sure in docs_of(d)]


class PeopleView(APIView):
    """GET office/designations/people: everything the People and designations tab shows, for the caller's scope and role."""
    http_method_names = ["get", "options"]
    required_permission = READ

    def get(self, request):
        person = person_of(request)
        act = can(person, ACT)
        abs_ = list(abattoirs_in_scope(person, READ).filter(active=True).order_by("code"))
        ids = [a.pk for a in abs_]
        st_rows = staffing_rows(abs_)
        order = {"MI": 0, "ME": 1, "PME": 2, "CL": 3, "VET": 4}
        desigs = sorted(Designation.objects.filter(abattoir_id__in=ids).select_related("person", "abattoir"),
                        key=lambda d: (d.abattoir.code, order[d.role], not d.senior, d.person.display_name))   # the design's order
        docs = defaultdict(dict)
        for x in DesignationDocument.objects.filter(designation__in=desigs).only("designation_id", "item", "file_name"):
            docs[x.designation_id][x.item] = x.file_name
        species = defaultdict(list)
        for ln in SlaughterLine.objects.filter(abattoir_id__in=ids).order_by("line_no"):
            for s in ln.species or []:
                if s not in species[ln.abattoir_id]:
                    species[ln.abattoir_id].append(s)

        def pill(d):
            """The status as the caller may see it: read-only roles never see a submission date (Louis, 7 Nov 2026)."""
            if d.role == "CL":
                return {"k": "na"}
            if d.status == "designated":
                return {"k": "designated", "ref": d.reference}
            if d.status == "submitted":
                return {"k": "submitted", "on": day_text(d.submitted_on)} if act else {"k": "awaiting"}
            return {"k": "pack_incomplete" if d.status == "pack_incomplete" else "not_started"}

        def cols(d):
            """The submitted date and the document count: head office and the regional managers only."""
            if not act:
                return {}
            have = docs[d.pk]
            return {"submitted": day_text(d.submitted_on), "docs_have": sum(1 for n, _ in docs_of(d) if have.get(n)),
                    "docs_total": len(docs_of(d))}

        abattoirs = []
        for a, b, s, c in st_rows:
            on_site = [d for d in desigs if d.abattoir_id == a.pk and d.on_site and d.role != "VET"]
            row = staffing_json(a, b, s, c)
            row.update({"tier_name": TIER_NAME[tier_of(b, a)], "required_text": req_text(s["total"]),
                        "people": [{"id": d.pk, "name": d.person.display_name, "role": d.role, "role_name": role_name(d),
                                    "pill": pill(d)} for d in on_site]})
            abattoirs.append(row)
        # people with a current inspector or vet assignment here who have no designation record yet (placed through the accounts)
        listed = {(d.person_id, d.abattoir.code) for d in desigs}
        codes = {a.code: a for a in abs_}
        unlisted = []
        today = timezone.localdate()
        # a manager who also holds a test inspector role is not a placed inspector
        managers = set(Assignment.objects.filter(role_id__in=["ho", "imi_manager", "ceo", "rm", "arm"]).values_list("person_id", flat=True))
        for asg in (Assignment.objects.filter(role_id__in=["inspector", "veterinarian"], scope_type="abattoir", scope_value__in=list(codes),
                                              person__active=True).exclude(valid_to__lt=today).exclude(valid_from__gt=today)
                    .select_related("person").order_by("person__display_name")):
            if (asg.person_id, asg.scope_value) not in listed and asg.person_id not in managers:
                a = codes[asg.scope_value]
                unlisted.append({"name": asg.person.display_name, "abattoir": a.name, "code": a.code, "province": a.province,
                                 "role_name": "Inspector (grade not recorded)" if asg.role_id == "inspector" else "Veterinarian"})
                listed.add((asg.person_id, asg.scope_value))
        for u in unlisted:
            for row in abattoirs:
                if row["code"] == u["code"]:
                    row["people"].append({"id": None, "name": u["name"], "role": "", "role_name": u["role_name"], "pill": {"k": "not_started"}})

        st_by = {a.pk: (b, s) for a, b, s, _c in st_rows}
        monday = timezone.localdate() - datetime.timedelta(days=timezone.localdate().weekday())
        hours = defaultdict(float)          # the last 4 complete weeks (the 4 Mondays before this week's)
        for h in VetHours.objects.filter(abattoir_id__in=ids, week_of__gte=monday - datetime.timedelta(days=28), week_of__lt=monday):
            hours[(h.person_id, h.abattoir_id)] += float(h.hours)
        vets = []
        for d in desigs:
            if d.role != "VET" or d.status != "designated" or not d.on_site:
                continue
            b, s = st_by[d.abattoir_id]
            req, per_day = vet_required_hours(b, s)
            vets.append({"id": d.pk, "name": d.person.display_name, "abattoir": d.abattoir.name, "province": d.abattoir.province,
                         "vet_text": s["base"]["vet"],
                         "req_h": req, "per_day": per_day, "days": len(b["days"]),
                         "delivered": round(hours[(d.person_id, d.abattoir_id)] / 4, 1)})

        register = []
        for d in desigs:
            if d.role == "CL":
                continue
            ok = d.status == "designated"
            register.append({"id": d.pk, "name": d.person.display_name, "role_name": role_name(d), "abattoir": d.abattoir.name,
                             "province": d.abattoir.province, "ok": ok, "designated_by": d.designated_by if ok else "",
                             "date": day_text(d.letter_date) if ok else "", "reference": d.reference if ok else "",
                             "certificate": (d.certificate or f"Designation certificate {d.reference}.pdf") if ok else "",
                             "pill": pill(d), "species": ", ".join(species[d.abattoir_id]),
                             "contract": d.vet_contract_version if d.role == "VET" else "", "is_vet": d.role == "VET",
                             "competency": d.competency_checked, **cols(d)})
        received = [dict(r) for r in register if r["ok"]]

        out = {"can_act": act, "abattoirs": abattoirs, "vets": vets, "register": register, "received": received,
               "guideline": GUIDELINE_LABEL}
        out["provinces_all"], out["provinces_in_view"] = provinces_for(person, READ)
        if act:
            apps = []
            for d in desigs:
                if d.role == "CL" or d.status in ("designated", "not_applicable"):
                    continue
                apps.append({"id": d.pk, "name": d.person.display_name, "role": d.role, "role_name": role_name(d),
                             "abattoir": d.abattoir.name, "province": d.abattoir.province, "status": d.status,
                             "status_word": STATUS_WORD[d.status], "sent_on": day_text(d.submitted_on), "sent_to": d.submitted_to,
                             "docs": _doc_rows(d, docs[d.pk]), "letter": docs[d.pk].get(LETTER, ""),
                             "reference": d.reference, "letter_date": d.letter_date.isoformat() if d.letter_date else ""})
            out["applications"] = apps
            # only the provinces this person may act for (security review 30 Nov 2026, H2: no other province's contact name or e-mail)
            _all, act_view = provinces_for(person, ACT)
            out["contacts"] = [contact_of(p) for p in act_view]
        return Response(out, headers=NO_STORE)


def file_json(d):
    """The person's designation file (the design's desigFileCard): the mail that was sent, reminders, documents, the designation."""
    have = dict(d.documents.values_list("item", "file_name"))
    got = d.status == "designated"
    return {"id": d.pk, "name": d.person.display_name, "role_name": role_name(d), "abattoir": d.abattoir.name,
            "province": d.abattoir.province, "status": d.status, "mail": d.mail or None,
            "reminders": [day_text(datetime.date.fromisoformat(x)) for x in d.reminders or []],
            "docs": _doc_rows(d, have), "designated": got, "reference": d.reference if got else "",
            "date": day_text(d.letter_date) if got else "",
            "certificate": (d.certificate or f"Designation certificate {d.reference}.pdf") if got else "",
            "sent_on": day_text(d.submitted_on),
            "waiting_days": (timezone.localdate() - d.submitted_on).days if (not got and d.status == "submitted" and d.submitted_on) else None,
            "history": [{"at": _when(e.at), "who": e.who_name, "what": e.what} for e in d.events.all()]}


def _when(t):
    t = timezone.localtime(t)
    return f"{t.day} {t.strftime('%b %Y %H:%M')}"


class FileView(APIView):
    """GET office/designations/<id>: the person's designation file (head office and regional managers only)."""
    http_method_names = ["get", "options"]
    required_permission = ACT

    def get(self, request, designation_id):
        person = person_of(request)
        d = scoped_object(Designation.objects.select_related("person", "abattoir"), person, ACT, designation_id)
        return Response(file_json(d), headers=NO_STORE)


# ------------------------------------------------------------------ acting (head office and the regional managers)

class _Act(APIView):
    http_method_names = ["post", "options"]
    required_permission = ACT

    def post(self, request, designation_id):
        person = person_of(request)
        with transaction.atomic():
            d = scoped_object(Designation.objects.select_for_update().select_related("person", "abattoir"), person, ACT, designation_id)
            if d.role == "CL":
                return bad("not_a_designation", "Classification is not a designation under the Scheme.")
            body = request.data if isinstance(request.data, dict) else {}
            r = self.act(person, d, body)
            if r is not None:
                return r
        d.refresh_from_db()
        return Response(file_json(d), headers=NO_STORE)


def _pack_status(d):
    if d.status in ("designated", "submitted"):
        return d.status
    return "pack_incomplete" if d.documents.exclude(item=LETTER).exists() else "not_started"


class DocumentView(_Act):
    """POST office/designations/<id>/documents {item, file_name} or {item, demo: true}: attach a document (its NAME only, a reference)."""

    def act(self, person, d, body):
        item = str(body.get("item") or "")
        if item != LETTER and item not in [n for n, _ in docs_of(d)]:
            return bad("unknown_item", "That document is not on the list for this person.")
        name = demo_name(item) if body.get("demo") else str(body.get("file_name") or "").strip()
        name = name.replace("\\", "/").split("/")[-1][:300]
        if not name:
            return bad("file_name_required", "Choose a file first.")
        DesignationDocument.objects.update_or_create(designation=d, item=item, defaults={"file_name": name, "added_by": person,
                                                                                         "added_at": timezone.now()})
        event(d, person, ("Designation letter attached: " if item == LETTER else f"Document attached ({item}): ") + name)
        new = _pack_status(d)
        if new != d.status:
            d.status = new
            touch(d, person, ["status"])
        return None


class DocumentRemoveView(_Act):
    """POST office/designations/<id>/documents/remove {item}."""

    def act(self, person, d, body):
        item = str(body.get("item") or "")
        doc = d.documents.filter(item=item).first()
        if doc is None:
            return bad("not_attached", "That document is not attached.")
        if d.status == "designated":
            return bad("designated", "The designation is on file: its documents are kept.")
        event(d, person, f"Document removed ({'designation letter' if item == LETTER else item}): {doc.file_name}")
        doc.delete()
        new = _pack_status(d)
        if new != d.status:
            d.status = new
            touch(d, person, ["status"])
        return None


class SubmitView(_Act):
    """POST office/designations/<id>/submit: "Approve and send": the application is submitted to the province's designations contact.
    The mail and the documents are kept on the person's file as the submission record (what, to whom, when). On this development
    server no mail leaves the machine (the real platform sends it from FSA's Outlook after a manager approves it)."""

    def act(self, person, d, body):
        if d.status == "designated":
            return bad("designated", "This person is designated already.")
        c = contact_of(d.abattoir.province)
        if not c["email"]:
            return bad("no_contact", f'No contact set for {d.abattoir.province} yet: add it under "Province contacts".')
        have = dict(d.documents.exclude(item=LETTER).values_list("item", "file_name"))
        today = timezone.localdate()
        d.mail = {"on": day_text(today), "to": contact_text(c), "subject": subject_of(d),
                  "files": [have[n] for n, _ in docs_of(d) if n in have]}
        d.status, d.submitted_on, d.submitted_to = "submitted", today, c["name"]
        touch(d, person, ["mail", "status", "submitted_on", "submitted_to"])
        event(d, person, "Application submitted and mailed to " + (contact_text(c) or "the province"))
        return None


def _parse_date(s):
    s = str(s or "").strip()
    if not s:
        return None
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        pass
    for fmt in ("%d %b %Y", "%d %B %Y"):
        try:
            return datetime.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(s)


class ReceivedView(_Act):
    """POST office/designations/<id>/received {reference, letter_date}: "Record the designation received"."""

    def act(self, person, d, body):
        ref = str(body.get("reference") or "").strip()[:120]
        if not ref:
            return bad("reference_required", "Type the reference from the letter first.")
        try:
            on = _parse_date(body.get("letter_date")) or timezone.localdate()
        except ValueError:
            return bad("bad_date", "The date of the letter is not a date (for example 12 Nov 2026).")
        if on > timezone.localdate():
            return bad("future_date", "The date of the letter cannot be later than today.")
        letter = d.documents.filter(item=LETTER).values_list("file_name", flat=True).first()
        d.status, d.reference, d.letter_date = "designated", ref, on
        d.designated_by = f"PEO {d.abattoir.province}"
        d.certificate = letter or f"Designation letter {ref}.pdf"
        touch(d, person, ["status", "reference", "letter_date", "designated_by", "certificate"])
        event(d, person, f"Designation received, reference {ref}; certificate filed")
        return None


class RemindView(_Act):
    """POST office/designations/<id>/remind: "Remind the province" (a reminder on the file; no mail leaves this server)."""

    def act(self, person, d, body):
        if d.status != "submitted":
            return bad("not_submitted", "Only a submitted application can be chased.")
        d.reminders = list(d.reminders or []) + [timezone.localdate().isoformat()]
        touch(d, person, ["reminders"])
        c = contact_of(d.abattoir.province)
        event(d, person, "Reminder sent to the province" + (f" ({contact_text(c)})" if c["email"] else ""))
        return None


class CopyView(_Act):
    """POST office/designations/<id>/copy {to: ["abm", "rm", "peo", "self"]}: "Send a copy" of the designation (recorded)."""

    def act(self, person, d, body):
        if d.status != "designated":
            return bad("not_designated", "There is no designation to copy yet.")
        to = [t for t in (body.get("to") or []) if t in COPY_TO]
        if not to:
            return bad("choose_recipients", "Choose who gets a copy.")
        event(d, person, f"Copy of the designation ({d.certificate}) approved for " + ", ".join(COPY_TO[t] for t in to))
        return None


class ContactView(APIView):
    """POST office/designations/contacts {province, name, email}: who handles designations in that province office."""
    http_method_names = ["post", "options"]
    required_permission = ACT

    def post(self, request):
        person = person_of(request)
        body = request.data if isinstance(request.data, dict) else {}
        province = str(body.get("province") or "").strip()
        everything, in_view = provinces_for(person, ACT)
        if province not in everything:
            return bad("unknown_province", "Not a province on the list.")
        # security review 30 Nov 2026 (H2): a regional manager sets the contact of their OWN province(s) only
        if province not in in_view:
            return bad("province_not_yours", "You can only set the designations contact of your own province.", status=403)
        name = str(body.get("name") or "").strip()[:200]
        email = str(body.get("email") or "").strip()[:254]
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            return bad("bad_email", "That is not an e-mail address.")
        ProvinceContact.objects.update_or_create(province=province, defaults={"name": name, "email": email, "updated_by": person,
                                                                              "updated_at": timezone.now()})
        return Response(contact_of(province), headers=NO_STORE)


# ------------------------------------------------------------------ the Access page: the server's own role table

class AccessView(APIView):
    """GET office/designations/access: every role in the role table (people.AppRole / RolePermission), with its permissions and
    how many active people hold it now, and the provinces where PEOs, regional managers and inspectors are assigned."""
    http_method_names = ["get", "options"]
    required_permission = "access.read"

    def get(self, request):
        person = person_of(request)
        perms = defaultdict(list)
        for rp in RolePermission.objects.order_by("permission"):
            perms[rp.role_id].append(rp.permission)
        today = timezone.localdate()
        live = Assignment.objects.filter(person__active=True, person__has_login=True).exclude(valid_to__lt=today).exclude(valid_from__gt=today)
        holders = dict(live.values("role_id").annotate(n=Count("person", distinct=True)).values_list("role_id", "n"))
        from people.models import Abattoir
        prov_of = dict(Abattoir.objects.values_list("code", "province"))
        by_prov = defaultdict(lambda: defaultdict(set))
        for a in live.values("role_id", "person_id", "scope_type", "scope_value"):
            pv = a["scope_value"] if a["scope_type"] == "province" else prov_of.get(a["scope_value"]) if a["scope_type"] == "abattoir" else None
            if pv:
                by_prov[a["role_id"]][pv].add(a["person_id"])
        roles = [{"code": r.role_code, "label": r.label, "permissions": perms.get(r.role_code, []), "holders": holders.get(r.role_code, 0),
                  "provinces": sorted(by_prov[r.role_code]), "by_province": {pv: len(ids) for pv, ids in by_prov[r.role_code].items()}}
                 for r in AppRole.objects.order_by("role_code")]
        mine = []
        for a in current_assignments(person):
            pv = a.scope_value if a.scope_type == "province" else prov_of.get(a.scope_value) if a.scope_type == "abattoir" else ""
            if {"role": a.role_id, "province": pv} not in mine:
                mine.append({"role": a.role_id, "province": pv})
        extra = sorted({p for r in roles for p in r["provinces"]} - set(NINE))
        return Response({"roles": roles, "mine": mine, "provinces": NINE + extra}, headers=NO_STORE)
