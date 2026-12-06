"""The rules of the Evaluations tab (Louis's office design, 6 Nov 2026), in one place for the routes, the seed and the tests.

- ONE score band table for every form (CONFIG.bands, agreed "for now"), worked on the UNROUNDED percentage. The visit score of the
  'My visits' tab is a separate score (Louis's decision): nothing here reads or writes it.
- Score = Yes marks / (form total - N/A) x 100 (the design's formScore / renderForms).
- Calendar quarters (January to March, April to June, July to September, October to December; not a rolling 3 months). Every person is
  evaluated at least once in each quarter. The previous quarter not done is ARREARS (counted on its own: "Q3 overdue"); every person also
  owes the current quarter (Q4 by 31 Dec 2026), whether or not the previous one is overdue.
- Who is evaluated: a person holding TODAY an 'inspector' assignment at an abattoir (people.Assignment); head office people are not.
  Who sees whom: people.scope (a regional manager the people of his provinces, head office everyone).
"""
import datetime
from fractions import Fraction

from django.db.models import Q
from django.utils import timezone

from people.models import Abattoir, Assignment
from people.scope import abattoirs_in_scope

from .models import EvalForm, EvalFormVersion, Evaluation, Evaluee

BANDS = [  # (min %, label, action): CONFIG.bands of the design
    (96, "Proficient", "No action needed"),
    (91, "Coaching", "Coaching"),
    (86, "Verbal guidance", "Verbal guidance on the day"),
    (80, "Training", "Training under a qualified inspector"),
    (0, "Retrain", "Remove from the line for mandatory retraining"),
]
BAND_ACTION = {label: action for _, label, action in BANDS}
EV_REASONS = ["Routine", "Complaint investigation", "New appointment", "Competency assessment"]   # V.9's four, to be confirmed by McAuley
EVALUATOR_DEFAULT = "Regional manager or the Department"
NOT_EVALUATED_ROLES = ("ho", "imi_manager", "ceo")
GRADE_ORDER = {"MI": 0, "ME": 1, "PME": 2}
ROLE_NAME = {"MI": "Meat inspector", "ME": "Meat examiner", "PME": "Poultry meat examiner Level II"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def today():
    return timezone.localdate()


# ---------------- quarters ----------------
def quarter_of(d):
    return d.year, (d.month - 1) // 3 + 1


def quarter_end(year, q):
    nxt = datetime.date(year + (q == 4), 1 if q == 4 else q * 3 + 1, 1)
    return nxt - datetime.timedelta(days=1)


def quarter_start(year, q):
    return datetime.date(year, (q - 1) * 3 + 1, 1)


def shift_quarter(year, q, n):
    i = year * 4 + (q - 1) + n
    return i // 4, i % 4 + 1


def d_text(d):
    """'31 Dec 2026'"""
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def d_nice(d):
    """'Mon 30 Nov 2026' (the design's dNice)"""
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}"


def quarter_info(year, q):
    end = quarter_end(year, q)
    return {"key": f"{year}-Q{q}", "label": f"Q{q} {year}", "year": year, "q": q, "end": end.isoformat(), "end_text": d_text(end)}


def quarters_now(on=None):
    """The three quarters before the current one (the design's Q1, Q2, Q3 2026 columns) and the current one (Q4 2026)."""
    y, q = quarter_of(on or today())
    past = [quarter_info(*shift_quarter(y, q, -n)) for n in (3, 2, 1)]
    return past, quarter_info(y, q)


# ---------------- bands and scores ----------------
def band_of(marks, denominator):
    """The band of marks / denominator x 100, on the unrounded value (exact fractions: 95.999... is Coaching, never Proficient)."""
    if not denominator:
        return BANDS[-1][1]
    pct = Fraction(marks * 100, denominator)
    for low, label, _ in BANDS:
        if pct >= low:
            return label
    return BANDS[-1][1]


def pct_of(marks, denominator):
    return float(Fraction(marks * 100, denominator)) if denominator else 0.0


def items_of(content):
    """[(section_id, item)] in form order; item = {code, t, na}."""
    return [(s["id"], it) for s in content.get("sections", []) for g in s["groups"] for it in g["items"]]


def score(version, answers):
    """The design's formScore(): per section Yes, N/A and answered; the total; the percentage and band once every item is answered."""
    content = version.content
    sec = {s["id"]: {"y": 0, "na": 0, "answered": 0, "max": s["max"]} for s in content.get("sections", [])}
    items = items_of(content)
    for sid, it in items:
        v = (answers or {}).get(it["code"])
        if not v:
            continue
        o = sec[sid]
        o["answered"] += 1
        if v == "y":
            o["y"] += 1
        elif v == "na":
            o["na"] += 1
    y = sum(o["y"] for o in sec.values())
    na = sum(o["na"] for o in sec.values())
    answered = sum(o["answered"] for o in sec.values())
    out = {"sec": sec, "y": y, "na": na, "answered": answered, "n": len(items), "done": bool(items) and answered == len(items),
           "total": version.total, "denominator": None, "pct": None, "band": None, "action": None}
    if out["done"] and version.total:
        denom = version.total - na
        out["denominator"] = denom
        if denom > 0:
            out["pct"] = pct_of(y, denom)
            out["band"] = band_of(y, denom)
            out["action"] = BAND_ACTION[out["band"]]
    return out


def result_of(ev):
    """{pct, band, action} of a COMPLETE evaluation, else None."""
    if ev.status != "complete" or not ev.denominator:
        return None
    return {"pct": round(pct_of(ev.marks, ev.denominator), 4), "band": ev.band, "action": BAND_ACTION.get(ev.band, "")}


# ---------------- forms ----------------
def current_version(form_code):
    return EvalFormVersion.objects.filter(form_id=form_code).order_by("-version_no").first()


def current_versions():
    out = {}
    for v in EvalFormVersion.objects.select_related("form").order_by("form__order_no", "-version_no"):
        out.setdefault(v.form_id, v)
    return out


def designated_form(grade, abattoir):
    """Which form a person is evaluated on (the design's evalFormNo): red meat SOP-MSA-RM-B004 V5; poultry PME the PME I / II form,
    a poultry inspector the poultry meat inspector form."""
    if abattoir.species_group == "poultry":
        return "poul" if grade == "PME" else "pmi"
    return "rm"


# ---------------- who is evaluated, and by whom seen ----------------
def _current(qs, on):
    return qs.filter(Q(valid_from__isnull=True) | Q(valid_from__lte=on)).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=on))


def grade_of(person, abattoir, profiles=None):
    prof = (profiles or {}).get(person.pk) if profiles is not None else Evaluee.objects.filter(person=person).first()
    if prof:
        return prof.grade, prof.role_name
    g = "PME" if abattoir is not None and abattoir.species_group == "poultry" else "MI"
    return g, ROLE_NAME[g]


def evaluees(me, permission, on=None, abattoir_qs=None):
    """[(person, [abattoirs in the caller's scope, by code])] of the people evaluated that the caller may see with this permission."""
    on = on or today()
    abs_ = {a.code: a for a in (abattoir_qs if abattoir_qs is not None else abattoirs_in_scope(me, permission, on))}
    if not abs_:
        return []
    rows = _current(Assignment.objects.filter(role_id="inspector", scope_type="abattoir", scope_value__in=list(abs_),
                                              person__active=True), on).select_related("person")
    skip = set(_current(Assignment.objects.filter(role_id__in=NOT_EVALUATED_ROLES), on).values_list("person_id", flat=True))
    found = {}
    for a in rows:
        if a.person_id in skip:
            continue
        found.setdefault(a.person_id, [a.person, set()])[1].add(a.scope_value)
    return [(p, [abs_[c] for c in sorted(codes)]) for p, codes in found.values()]


def person_abattoirs(me, permission, person, on=None):
    """The abattoirs (in the caller's scope) where this person is evaluated; [] = not in the caller's view."""
    for p, abs_ in evaluees(me, permission, on):
        if p.pk == person.pk:
            return abs_
    return []


def may_see_evaluation(me, permission, ev):
    if person_abattoirs(me, permission, ev.person):
        return True
    return abattoirs_in_scope(me, permission).filter(pk=ev.abattoir_id).exists()


NINE = ["Eastern Cape", "Free State", "Gauteng", "KwaZulu-Natal", "Limpopo", "Mpumalanga", "North West", "Northern Cape", "Western Cape"]


def provinces(me, permission):
    """(every province: the nine, then any other on the register; the provinces of the caller's scope). The design lists all nine
    and shows the ones outside the role's view as not choosable."""
    known = sorted(set(Abattoir.objects.values_list("province", flat=True)) - set(NINE))
    mine = sorted(set(abattoirs_in_scope(me, permission).values_list("province", flat=True)))
    return NINE + known, mine


# ---------------- the list (renderEvalsMain) ----------------
def overview_rows(me, permission="evaluation.read", on=None):
    on = on or today()
    past, cur = quarters_now(on)
    prev = past[-1]
    rows = evaluees(me, permission, on)
    pids = [p.pk for p, _ in rows]
    profiles = {e.person_id: e for e in Evaluee.objects.filter(person_id__in=pids)}
    versions = current_versions()
    evs = {}
    drafts = {}
    for ev in (Evaluation.objects.filter(person_id__in=pids).select_related("form_version", "evaluator", "abattoir")
               .defer("form_version__content")              # the form's items are not needed for the list (and are large)
               .order_by("evaluated_on", "completed_at", "created_at")):
        if ev.status == "complete":
            evs.setdefault(ev.person_id, []).append(ev)
        else:
            drafts.setdefault(ev.person_id, []).append(ev)
    out = []
    for p, abs_ in rows:
        done = evs.get(p.pk, [])
        latest = done[-1] if done else None
        ab = latest.abattoir if latest and any(a.pk == latest.abattoir_id for a in abs_) else abs_[0]
        grade, role_name = grade_of(p, ab, profiles)
        by_q = {}
        for ev in done:
            by_q[f"{ev.year}-Q{ev.quarter}"] = ev          # the latest evaluation of each quarter
        def cell(qk):
            ev = by_q.get(qk)
            return None if ev is None else {"evaluation_id": str(ev.pk), **result_of(ev), "form_no": ev.form_version.form_no}
        dform = designated_form(grade, ab)
        form_no = latest.form_version.form_no if latest else (versions[dform].form_no if dform in versions else "")
        out.append({
            "person_id": str(p.pk), "name": p.display_name, "grade": grade, "role_name": role_name,
            "abattoir": {"code": ab.code, "name": ab.name, "province": ab.province, "tier": ab.tier, "species_group": ab.species_group},
            "abattoirs": [a.code for a in abs_],
            "results": {q["key"]: cell(q["key"]) for q in past},
            "current": cell(cur["key"]),
            "latest": None if latest is None else {**result_of(latest), "quarter": f"Q{latest.quarter} {latest.year}",
                                                   "evaluation_id": str(latest.pk), "form_code": latest.form_version.form_id,
                                                   "no": sorted(k for k, v in (latest.answers or {}).items() if v == "n")},
            "prev_overdue": prev["key"] not in by_q,
            "current_due": cur["key"] not in by_q,
            "form_no": form_no, "designated_form": dform,
            "completed_by": (latest.evaluator.display_name if latest.evaluator_id else latest.evaluator_label) if latest else "",
            "drafts": [{"evaluation_id": str(d.pk), "form_code": d.form_version.form_id} for d in drafts.get(p.pk, [])],
        })
    out.sort(key=lambda r: (r["abattoir"]["code"], GRADE_ORDER.get(r["grade"], 9), r["name"]))    # the design: by abattoir, MI, ME, PME
    return out, past, cur


def summary(me, on=None):
    """The shared route's numbers (contract): people, q3_overdue (previous quarter arrears), q4_due (current quarter not yet done)."""
    rows, past, cur = overview_rows(me, "evaluation.read", on)
    by_ab = {}
    for r in rows:
        by_ab.setdefault(r["abattoir"]["code"], 0)
        if r["prev_overdue"]:
            by_ab[r["abattoir"]["code"]] += 1
    return {"people": len(rows), "q3_overdue": sum(1 for r in rows if r["prev_overdue"]),
            "q4_due": sum(1 for r in rows if r["current_due"]),
            "by_abattoir": [{"code": c, "overdue": n} for c, n in sorted(by_ab.items())]}


# ---------------- one evaluation ----------------
def when_text(dt):
    loc = timezone.localtime(dt)
    return f"{loc.day} {MONTHS[loc.month - 1]} {loc.year} {loc.hour:02d}:{loc.minute:02d}"


def detail(ev, can_edit=False):
    v = ev.form_version
    sc = score(v, ev.answers) if v.built else None
    res = result_of(ev)
    grade = ev.grade
    prof = Evaluee.objects.filter(person_id=ev.person_id).first()
    shown_date = ev.evaluated_on or today()
    y, q = (ev.year, ev.quarter) if ev.quarter else quarter_of(shown_date)
    return {
        "evaluation_id": str(ev.pk), "status": ev.status, "entry": ev.entry,
        "person": {"person_id": str(ev.person_id), "name": ev.person.display_name,
                   "role_name": prof.role_name if prof else ROLE_NAME.get(grade, grade)},
        "abattoir": {"code": ev.abattoir.code, "name": ev.abattoir.name, "province": ev.abattoir.province, "tier": ev.abattoir.tier},
        "grade": grade, "form_code": v.form_id, "form_no": v.form_no, "version_id": str(v.pk), "version_no": v.version_no,
        "reason": ev.reason, "answers": ev.answers or {},
        "score": sc,
        "result": res,
        "marks": ev.marks, "na_count": ev.na_count, "denominator": ev.denominator, "total": v.total,
        "evaluated_on": ev.evaluated_on.isoformat() if ev.evaluated_on else None,
        "date_text": d_nice(shown_date), "quarter_label": f"Q{q} {y}",
        "evaluator": ev.evaluator.display_name if ev.evaluator_id else (ev.evaluator_label or ""),
        "s1": ev.evaluator_signed_at is not None, "s1_at": when_text(ev.evaluator_signed_at) if ev.evaluator_signed_at else None,
        "s2": ev.evaluated_signed_at is not None, "s2_at": when_text(ev.evaluated_signed_at) if ev.evaluated_signed_at else None,
        "refused": ev.refused, "why": ev.refused_reason, "refused_at": when_text(ev.refused_at) if ev.refused_at else None,
        "completed_at": when_text(ev.completed_at) if ev.completed_at else None,
        "created_at": when_text(ev.created_at), "created_by": ev.created_by.display_name if ev.created_by_id else "",
        "updated_at": when_text(ev.updated_at), "updated_by": ev.updated_by.display_name if ev.updated_by_id else "",
        "history": [[when_text(e.at), e.actor_name, e.what] for e in ev.events.all()],
        "can_edit": bool(can_edit and ev.status == "draft"),
    }


def summary_line(ev):
    res = result_of(ev)
    return {"evaluation_id": str(ev.pk), "status": ev.status, "entry": ev.entry, "form_code": ev.form_version.form_id,
            "form_no": ev.form_version.form_no, "quarter_label": f"Q{ev.quarter} {ev.year}" if ev.quarter else "",
            "evaluated_on": ev.evaluated_on.isoformat() if ev.evaluated_on else None,
            "date_text": d_text(ev.evaluated_on) if ev.evaluated_on else "", "result": res, "reason": ev.reason,
            "abattoir": ev.abattoir.name,
            "evaluator": ev.evaluator.display_name if ev.evaluator_id else ev.evaluator_label,
            "signed": ("Signed by the evaluator and by the person evaluated" if ev.evaluated_signed_at else
                       "Signed by the evaluator; the person evaluated refused to sign" if ev.refused and ev.evaluator_signed_at else
                       "Signed by the evaluator" if ev.evaluator_signed_at else "Not signed yet"),
            "answered": len([1 for v in (ev.answers or {}).values() if v])}


__all__ = ["BANDS", "EV_REASONS", "EVALUATOR_DEFAULT", "EvalForm"]
