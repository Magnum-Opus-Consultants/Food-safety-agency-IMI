"""Batch A part 2, item A3b (design addendum 11 v2.6, section 3.1; addendum 10 section 3.2; addendum 08 section 3.5): the C015 print.

McAuley's Notifiable Disease Report, printed in the form's own layout and filled with what the day record holds (FROM McAULEY, the form
of 13 Nov 2026): the abattoir, the disease as typed, the species, the case numbers, the clinical signs, the action taken and the two
"notified" steps with their times. The inspector prints it and submits it to the provincial authority as today: the app never sends it
(mail outside FSA needs Louis's word, rulebook 9).

- Revision: stored as PRINTED on the form, "V-002" (the file name says V1; McAuley to confirm, addendum 11 3.1).
- Personal contact lines (the reporter's name, numbers and province, the owner's and the farm's contact details, fax numbers): the app
  stores none of them (addendum 08 3.5), so the print leaves them BLANK to be handwritten (addendum 10 3.2).
- "Notification Date" and the meat inspector's signature and date: not settled by the design, so left blank to be handwritten
  (question for Louis in the A3b report).
- The form's own wording is kept as issued (it says "AFS regional manager notified" and "Agency for Food Safety"); whether the print
  should say FSA is McAuley's question (addendum 10 question 10), not changed here. The compiler's name in the form's header is not
  printed (question for Louis in the A3b report).
Deny by default: the managers in scope and the inspector of the abattoir (the same as the CAR print).
"""
from rest_framework.response import Response
from rest_framework.views import APIView

from .disease import disease_state
from .state import current_values
from .views import record_in_scope

DOCUMENT_NO = "OPS-MSA-RM-C015"
REVISION_NO = "V-002"               # as printed on the form's header (the file name says V1): McAuley to confirm
HEADER = {"title": "NOTIFIABLE DISEASE REPORT", "document_no": DOCUMENT_NO, "revision_no": REVISION_NO, "department": "Operations",
          "issue_date": "01/08/2025", "revision_date": "31/07/2028"}
PROCEDURE = "Upon identification of a notifiable disease complete the document and submit it to the relevant provincial authority."
ACTION_HINT = "(Describe action taken, e.g. condemn, detain, quarantine, destroy, provisionally approved, sample, etc.)"
FOOTER = "© Agency for Food Safety"
BLANK_NOTE = "Lines left blank are to be handwritten: the app keeps no personal contact details."

REPORTER_LINES = ["Name and Surname", "Contact Number", "Province", "Fax Number"]
OWNER_LINES = ["Abattoir owner", "Contact Number", "Address", "Fax Number", "Farm of origin/owner", "Contact Number", "Address", "Fax Number"]
OUTBREAK_COLUMNS = [("species", "Specie"), ("lot", "Batch No"), ("batch_size", "Batch Size"), ("cases", "Cases"), ("deaths", "Deaths"),
                    ("destroyed", "Destroyed"), ("slaughtered", "Slaughtered")]


def _hm(iso):
    """'YYYY-MM-DD HH:MM' from the stored South African time, as the form's 'Date/Time Notified' box takes it."""
    return f"{iso[:10]} {iso[11:16]}" if iso else ""


def _blank(labels):
    return [{"label": lab, "value": "", "blank": True} for lab in labels]


def c015_print(rec):
    """The C015 filled from the record, or None when no notifiable disease is suspected or confirmed on it."""
    nv = current_values(rec).get("am.notifiable#1") or {}
    if nv.get("status") not in ("suspected", "confirmed"):
        return None
    st = {"values": {"am.notifiable#1": nv}}
    disease_state(rec, st)
    steps, reports = st["disease_steps"], st["disease_reports"]
    species = ", ".join(dict.fromkeys(r["species"] for r in reports if r["species"]))
    rm, sv = steps["rm_phoned"], steps["state_vet"]
    disease = (nv.get("disease") or "").strip()
    return {
        **HEADER, "layout": f"{DOCUMENT_NO} {REVISION_NO}", "procedure": PROCEDURE, "footer": FOOTER, "blank_note": BLANK_NOTE,
        "record_id": str(rec.pk), "record_date": rec.record_date.isoformat(), "shift": rec.shift,
        "status": nv["status"],
        "top": [{"label": "Notification Date", "value": "", "blank": True},
                {"label": "Abattoir", "value": rec.abattoir.name, "blank": False},
                {"label": "Disease", "value": f"{disease} ({nv['status']})" if disease else f"({nv['status']})", "blank": False},
                {"label": "Specie", "value": species, "blank": not species}],
        "reporter": {"title": "Details of person reporting the disease/outbreak", "lines": _blank(REPORTER_LINES)},
        "owner": {"title": "Contact details of abattoir owner/farm of origin", "lines": _blank(OWNER_LINES)},
        "outbreak": {"title": "Number of animals in the outbreak", "columns": [lab for _, lab in OUTBREAK_COLUMNS],
                     "rows": [[("" if r[k] is None else str(r[k])) for k, _ in OUTBREAK_COLUMNS] for r in reports],
                     "notes": [r["note"] for r in reports if r["note"]]},
        "clinical": {"title": "Clinical symptoms/Pathology", "value": "\n".join(r["clinical_signs"] for r in reports if r["clinical_signs"])},
        "action": {"title": "Action taken:", "hint": ACTION_HINT, "value": "\n".join(r["action_taken"] for r in reports if r["action_taken"])},
        "notified": [
            {"label": "AFS regional manager notified", "value": "Yes" if rm else "",
             "time_label": "Date/Time Notified", "time": _hm(rm["notified_at"]) if rm else ""},
            {"label": "State veterinarian/office notified",
             "value": ("Yes" + (f" ({sv['how'].replace('_', ' ')})" if sv["how"] else "")) if sv and sv["notified"] else ("No" if sv else ""),
             "time_label": "Date/Time Notified", "time": _hm(sv["notified_at"]) if sv and sv["notified"] else ""},
        ],
        "signature": {"label": "Signature Meat inspector", "value": "", "date_label": "Date", "date": "", "blank": True},
    }


class C015PrintView(APIView):
    """GET the C015 of one day record (A3b). Managers in scope and the inspector of the abattoir; 409 'no_disease_reported' when the
    record has no suspected or confirmed notifiable disease."""
    http_method_names = ["get", "options"]
    required_permission = ("record.read", "record.read.own")

    def get(self, request, record_id):
        _, rec = record_in_scope(request, record_id, self.required_permission)
        out = c015_print(rec)
        if out is None:
            return Response({"reason_code": "no_disease_reported"}, status=409, headers={"Cache-Control": "no-store"})
        return Response(out, headers={"Cache-Control": "no-store"})

