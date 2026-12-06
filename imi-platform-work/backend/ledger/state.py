"""The server's own picture of a record, rebuilt from the ledger on every read (nothing is cached)."""
from django.db.models import OuterRef, Subquery

from formdefs.loader import version_as_data
from rules import morning as R

from .models import Entry, LedgerEvent

_FORM_CACHE = {}


def form_data(form_version):
    """Published versions never change (the database refuses), so caching by id is safe."""
    k = str(form_version.pk)
    if k not in _FORM_CACHE or form_version.state == "draft":
        _FORM_CACHE[k] = version_as_data(form_version)
    return _FORM_CACHE[k]


def entries_in_order(record, part=None, include_held=False):
    seq = LedgerEvent.objects.filter(record_id=record.pk, event_type="entry", ref_id=OuterRef("entry_id")).values("chain_seq")[:1]
    qs = Entry.objects.filter(record=record).annotate(chain_seq=Subquery(seq)).order_by("chain_seq")
    if part:
        qs = qs.filter(part=part)
    if not include_held:
        qs = qs.filter(status="applied")
    return qs


def entry_value(e):
    """The value object the rules module reads, or None for a cleared value."""
    vj = e.value_json or {}
    if vj.get("cleared"):
        return None
    if e.value_text is not None or "number" in vj:
        out = {"value": e.value_text or ""}
        if "number" in vj:
            out["number"] = vj["number"]
        return out
    if e.answer is not None:
        return {"answer": e.answer}
    return dict(vj)


def current_values(record, part="morning"):
    values = {}
    for e in entries_in_order(record, part=part):
        k = f"{e.item_key}#{e.slot}"
        v = entry_value(e)
        if v is None:
            values.pop(k, None)
        else:
            values[k] = v
    return values


def current_value_seqs(record, part="morning"):
    """For every answer that counts now: the ledger number of the entry that made it (Codex round 1, finding 5). The phone keeps the
    number of each answer it SHOWS, so what it has "seen" never moves past an answer it never displayed."""
    seqs = {}
    for e in entries_in_order(record, part=part):
        k = f"{e.item_key}#{e.slot}"
        if entry_value(e) is None:
            seqs.pop(k, None)
        else:
            seqs[k] = e.chain_seq
    return seqs


def last_chain_seq(record):
    e = LedgerEvent.objects.filter(record_id=record.pk).order_by("-chain_seq").first()
    return e.chain_seq if e else 0


def form_for_record(record):
    """The form the day is judged by: its pinned version and, for a v2 day, its pinned site numbers (R19: never the newest setting)."""
    form = form_data(record.form_version)
    if record.settings_snapshot is not None:
        form = {**form, "settings": dict(record.settings_snapshot)}
    return form


def morning_evaluation(record):
    form = form_for_record(record)
    values = current_values(record)
    ev = R.evaluate(form, record.abattoir.chiller_count, values)
    return form, values, ev


def findings_of(form, ev):
    """Louis, 13 Nov 2026: an ante-mortem problem (dead or dying animals, a welfare problem, no health declaration, no potable
    water) is a FINDING: recorded, shown to the manager and in the Morning report, flagged. It is not a failed item and it never
    blocks a decision: the inspector decides whether slaughter may start. Built from the form's `problem_value` (data) and the
    rules' `am_problems`; nothing is stored apart from the answer itself, which is already on the ledger."""
    by_key = {i["item_key"]: i for i in form["items"]}
    out = []
    for k in ev["am_problems"]:
        item_key, _, slot = k.rpartition("#")
        item = by_key[item_key]
        label = item["label"].replace(" (Yes = problem)", "")
        label = label[:-1] if label.endswith("?") else label
        answer = item["problem_value"]
        out.append({"item_key": item_key, "label": label, "answer": answer, "text": f"{label}: {answer.capitalize()}"})
    for f in ev.get("lot_findings", []):                # form v2: permits / procedures "No" on a lot (addendum 08 3.4): a finding, not a stop
        item_key, _, slot = f["key"].rpartition("#")
        out.append({"item_key": item_key, "slot": int(slot), "label": f["text"], "answer": "no", "text": f["text"]})
    return out


def short_state(record):
    return {"record_id": str(record.pk), "form_version_id": str(record.form_version_id), "last_chain_seq": last_chain_seq(record)}


def record_state(record, for_list=False):
    """The day's picture. `for_list=True` (the phone's open-days list, the manager's day list): the hooks in LIST_SKIPPED_HOOKS are left
    out, because those lists never show them and their cost grows with the abattoir's history (walk fix, 17 Nov 2026: the batch A
    Follow-up box made the open-days list take more than 20 seconds). Nothing in the Morning's fingerprint comes from those hooks."""
    form, values, ev = morning_evaluation(record)
    out = short_state(record)
    out.update({
        "abattoir_code": record.abattoir.code, "record_date": record.record_date.isoformat(), "shift": record.shift,
        "chillers": record.abattoir.chiller_count, "values": values, "value_seqs": current_value_seqs(record),
        "fails": ev["fails"], "missing": ev["missing"], "am_missing": ev["am_missing"], "complete": ev["complete"],
        "photo_wanted": ev["photo_wanted"], "am_problems": ev["am_problems"], "findings": findings_of(form, ev),
        "hints": ev.get("hints", []), "form_version_no": record.form_version.version_no,
        "settings_snapshot": record.settings_snapshot,     # form v2: McAuley's commencing hints (R23)
        "facts_hash": R.facts_hash(form, record.abattoir.chiller_count, values),
    })
    from .decisions import morning_extra          # item 7: the decision, holds and the Morning state
    out.update(morning_extra(record, out["facts_hash"], started=bool(values)))
    for fn in STATE_HOOKS:                         # later items add to the picture
        if for_list and fn in LIST_SKIPPED_HOOKS:
            continue
        fn(record, out)
    return out


STATE_HOOKS = []
LIST_SKIPPED_HOOKS = []      # STATE_HOOKS that the list views leave out (see record_state)
