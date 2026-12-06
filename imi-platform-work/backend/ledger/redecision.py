"""Louis, 13 Nov 2026 (answer 3): ONE more decision on a closed Morning, and a second signature.

After a Morning is closed (signed), an APPROVED correction can put its decision out of date (R12). The inspector may then record
the decision one more time and sign again; everything else on the closed Morning stays closed. "Before" and "after" are read
from the ledger's own gap-free numbers (never from clocks), exactly as the database guard (migration 0012) reads them.
"""
from .models import CorrectionOutcome, Decision, LedgerEvent, MorningResign


def info(rec, facts_hash):
    """What may still happen on this record's closed Morning. `facts_hash` is the server's fingerprint of the facts now."""
    close = LedgerEvent.objects.filter(record_id=rec.pk, event_type="morning_close").first()
    out = {"closed": close is not None, "allowed": False, "used": False, "resign_due": False, "resigned": None}
    if close is None:
        return out
    # Fable r3 P2-4 (14 Nov 2026): a stop recorded after the close is NOT the one more decision: only a MAY after the close is. The
    # Morning's own decision ("last") is the latest MAY, or the latest decision from before the close; the database reads it the same
    # way (ledger/0022).
    seqs = {e.ref_id: e.chain_seq for e in LedgerEvent.objects.filter(record_id=rec.pk, event_type="decision")}
    last = next((d for d in Decision.objects.filter(record=rec).order_by("-decision_seq")
                 if d.verdict == "may" or seqs.get(d.decision_id, 0) < close.chain_seq), None)
    if last is None:
        return out
    last_ev = LedgerEvent.objects.filter(record_id=rec.pk, event_type="decision", ref_id=last.pk).first()
    out["used"] = last.verdict == "may" and last_ev is not None and last_ev.chain_seq > close.chain_seq
    out["decision"] = last
    stale = last.facts_hash != facts_hash
    approved_after = LedgerEvent.objects.filter(
        record_id=rec.pk, event_type="correction_outcome", chain_seq__gt=last_ev.chain_seq if last_ev else 0,
        ref_id__in=CorrectionOutcome.objects.filter(record=rec, outcome="approved").values("request_id")).exists()
    out["allowed"] = (not out["used"]) and stale and approved_after
    resign = MorningResign.objects.filter(record=rec).first()
    out["resigned"] = resign.signed_at if resign else None
    out["resign_due"] = out["used"] and resign is None and not stale
    return out
