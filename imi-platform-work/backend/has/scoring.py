"""The HAS forms and the arithmetic, exactly as Louis's office design does it (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026:
HAS_CATS, hasResult, hasRateKey, HAS_PILL, HAS_OVERDUE_DAYS).

Red meat: form VPH-HAS01, categories A to J with their weights (they add to 1,00). The final score is the sum of score x weight, worked out
in the SAME order and with the SAME floating-point arithmetic as the design's calculator (`HAS_CATS.reduce((t, c, i) => t + sc[i] * c[2], 0)`),
so the score shown here is the design's to the last decimal for the same inputs.
One deliberate difference: the design compares the raw float with 95, so ten categories of 95,00 give 94.99999999999999 there ("95,00" on
the screen) and are called "Not Gold". The design's own rule is "Gold needs the final score and every category at 95 or higher", so the
thresholds (95 and 70) are compared with a tolerance far below the second decimal (EPS): ten 95,00s are Gold, 94,9999 is not.
Poultry: the design shows the final score only and does not rate it Gold or Below Gold until the poultry categories and weights are
confirmed (Louis, 7 Nov 2026). Game and ostrich: no HAS form in the files ("Form to confirm"): nothing is entered and nothing invented.
Ratings (Louis): Gold, Silver, Bronze. The cut-off between Silver and Bronze is not written in the forms (to confirm), so a red meat score
of 70 % or more that is not Gold is "Below Gold" until Louis gives it.
"""
from decimal import ROUND_HALF_UP, Decimal

FORM_RED = "VPH-HAS01"
FORM_POULTRY = "POULTRY-FINAL"     # final score only, until the poultry categories (A to K) and their weights are confirmed

# (letter, name, weight, the design's example value)
VPH_HAS01 = [
    ("A", "Transport and ante-mortem", "0.09", "96"),
    ("B", "Slaughtering and dressing", "0.13", "94"),
    ("C", "Meat inspection", "0.13", "97"),
    ("D", "Chilling and dispatch", "0.13", "95"),
    ("E", "Offal processing", "0.08", "92"),
    ("F", "Sanitation", "0.09", "96"),
    ("G", "Personnel", "0.08", "98"),
    ("H", "Waste management", "0.08", "93"),
    ("I", "Structural requirements", "0.08", "90"),
    ("J", "Hygiene management", "0.11", "95"),
]
LETTERS = [c[0] for c in VPH_HAS01]
WEIGHTS = {c[0]: Decimal(c[2]) for c in VPH_HAS01}

GOLD_AT = 95
LOW_BELOW = 70
EPS = 1e-9                          # far below the second decimal; only absorbs the float's own error (see the module note)
OVERDUE_DAYS = 92                   # quarterly is the longest interval named; the Department in each province sets the real frequency

RATING_LABEL = {"gold": "Gold", "below": "Below Gold", "low": "Below 70 %", "unrated": "Final score only",
                "none": "No HAS received", "form": "Form to confirm"}

SCORE_MAX_DECIMALS = 2


def final_score(scores):
    """The design's arithmetic: scores in the order A..J (numbers), each times its weight, added in order, as JavaScript does it."""
    t = 0
    for s, (_, _, w, _) in zip(scores, VPH_HAS01):
        t = t + float(s) * float(w)
    return t


def is_gold(final, scores):
    return final >= GOLD_AT - EPS and all(float(s) >= GOLD_AT - EPS for s in scores)


def rating_of(final, scores=None):
    """The design's hasRateKey for an audit on file: below 70 first; no categories (poultry) = final score only; else Gold or Below Gold."""
    if final < LOW_BELOW - EPS:
        return "low"
    if scores is None:
        return "unrated"
    return "gold" if is_gold(final, scores) else "below"


def lowest(scores):
    """The design's "lowest category": the first category holding the lowest score."""
    if not scores:
        return None
    vals = [float(s) for s in scores]
    lo = min(vals)
    i = vals.index(lo)
    return {"category": LETTERS[i], "score": lo}


def round2(x):
    """The value the design's fmt(x, 2) shows (half up on the float's exact value, as Intl.NumberFormat does), as a Decimal."""
    return Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def shown(x, d=2):
    """fmt(x, d) of the design (en-ZA): decimal comma, a space between thousands."""
    q = Decimal(x).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    whole, _, frac = f"{q:f}".partition(".")
    neg = whole.startswith("-")
    whole = whole.lstrip("-")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return ("-" if neg else "") + " ".join(groups) + ("," + frac if d else "")


def form_definition():
    return {"code": FORM_RED, "label": "Red meat form VPH-HAS01",
            "categories": [{"letter": l, "name": n, "weight": float(w), "example": float(e)} for l, n, w, e in VPH_HAS01],
            "gold_at": GOLD_AT, "low_below": LOW_BELOW, "overdue_days": OVERDUE_DAYS, "poultry_form": FORM_POULTRY}
