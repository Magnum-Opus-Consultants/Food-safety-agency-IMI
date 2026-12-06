"""Load a form version from its data file, publish it, find the current one. No code changes are needed to swap forms."""
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from .models import FormDefinition, FormItem, FormVersion

DATA_DIR = Path(__file__).resolve().parent / "data"

ITEM_FIELDS = {"item_key", "section", "label", "kind", "group_key", "repeat_min", "repeat_max", "required", "number_required", "direction",
               "limit_num", "limit_variants", "unit", "options", "fail_value", "problem_value", "area", "critical", "photo_if_no", "status",
               "source_ref", "open_question"}
DETAIL_FIELDS = {"fail_label", "disease_list",
                 # form version 2 (design addendum 08, 14 Nov 2026): data only, read by the rules and the phone
                 "disease_list_note", "commence_hint", "commence_hint_when", "site_adjustable", "corrective_action", "lot_fields",
                 "species_options",
                 # form version 3: the IMI code of each official disease name (shared/official-lists.json); data only, the name is stored
                 "disease_codes"}
TOP_FIELDS = {"_note", "form_code", "title", "species_group", "part", "version_no", "placeholder", "source_document", "items"}


def _canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def load_form_file(src):
    """src: a path or an already-parsed dict. Returns the FormVersion (a draft unless it already existed).
    The same number with the same content returns the existing version; with other content it is refused."""
    data = json.loads(Path(src).read_text(encoding="utf-8")) if not isinstance(src, dict) else src
    unknown = set(data) - TOP_FIELDS
    if unknown:
        raise ValueError(f"unknown top-level fields: {sorted(unknown)}")
    h = hashlib.sha256(_canonical(data).encode()).hexdigest()
    with transaction.atomic():
        form, _ = FormDefinition.objects.get_or_create(form_code=data["form_code"], defaults=dict(
            title=data["title"], species_group=data["species_group"], part=data["part"]))
        existing = FormVersion.objects.filter(form=form, version_no=data["version_no"]).first()
        if existing:
            if existing.content_hash != h:
                raise ValueError(f"{data['form_code']} version {data['version_no']} already exists with other content: use a new version number")
            return existing
        v = FormVersion.objects.create(form=form, version_no=data["version_no"], state="draft", placeholder=bool(data.get("placeholder")),
                                       source_document=data["source_document"], content_hash=h)
        for n, it in enumerate(data["items"], start=1):
            bad = set(it) - ITEM_FIELDS - DETAIL_FIELDS
            if bad:
                raise ValueError(f"item {it.get('item_key')}: unknown fields {sorted(bad)}")
            fields = {k: it[k] for k in ITEM_FIELDS if k in it}
            if fields.get("limit_num") is not None:
                fields["limit_num"] = Decimal(str(fields["limit_num"]))
            for k in ("group_key", "unit", "fail_value", "problem_value", "area"):
                fields.setdefault(k, "")
            FormItem.objects.create(form_version=v, order_no=n, details={k: it[k] for k in DETAIL_FIELDS if k in it}, **fields)
        return v


def publish(version, signed_off_by=None, signed_off_on=None):
    if version.state != "draft":
        raise ValueError(f"version {version.version_no} is {version.state}, not a draft")
    FormVersion.objects.filter(pk=version.pk).update(state="published", published_at=timezone.now(),
                                                     signed_off_by=signed_off_by, signed_off_on=signed_off_on)
    version.refresh_from_db()
    return version


def current_version(form_code):
    """The newest PUBLISHED version: new days open on it. Days already open stay pinned to theirs."""
    return FormVersion.objects.filter(form_id=form_code, state="published").order_by("-version_no").first()


def accepted_versions(form_code, keep=3):
    """Messages are accepted for the last `keep` published versions (design 5.8, ASSUMPTION 3)."""
    return list(FormVersion.objects.filter(form_id=form_code, state="published").order_by("-version_no")[:keep])


def _num(d):
    if d is None:
        return None
    return int(d) if d == d.to_integral_value() else float(d)


def version_as_data(v):
    return {
        "form_code": v.form_id, "version_no": v.version_no, "form_version_id": str(v.pk), "state": v.state,
        "placeholder": v.placeholder, "source_document": v.source_document,
        "signed_off_by": v.signed_off_by, "signed_off_on": v.signed_off_on.isoformat() if v.signed_off_on else None,
        "title": v.form.title, "species_group": v.form.species_group, "part": v.form.part,
        "items": [{
            "item_key": i.item_key, "order_no": i.order_no, "section": i.section, "label": i.label, "kind": i.kind,
            "group_key": i.group_key, "repeat_min": i.repeat_min, "repeat_max": i.repeat_max, "required": i.required,
            "number_required": i.number_required, "direction": i.direction, "limit_num": _num(i.limit_num),
            "limit_variants": i.limit_variants, "unit": i.unit, "options": i.options, "fail_value": i.fail_value,
            "problem_value": i.problem_value, "area": i.area, "critical": i.critical, "photo_if_no": i.photo_if_no,
            "status": i.status, "source_ref": i.source_ref, "open_question": i.open_question, **i.details,
        } for i in v.items.all()],
    }
