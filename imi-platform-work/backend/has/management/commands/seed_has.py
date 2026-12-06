"""Seed MADE-UP HAS audits for the office website's Hygiene (HAS) tab, as Louis's design makes its demo feed (hasFeed: one latest audit
per FSA client; red meat with category scores A to J, poultry with the final score only; game and ostrich nothing; demo overrides: A04
below 70 %, A08 overdue, A12 and A14 nothing received). Two earlier quarterly audits per abattoir give each a history.

Works with whatever abattoirs exist. Safe to run twice (an abattoir seeded before, on any day, is left alone). Refuses a
database that is not marked 'invented' (people.DatabaseKind). Every value is made up; every name ends in "(demo)".
"""
import datetime
import math
import re
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from people.dbkind import current_kind
from people.models import Abattoir

from has import scoring as S
from has.demo import design_rng, js_round
from has.models import HasAudit, HasCategoryScore
from has.views import kinds_of, today_sa

NOTE = "seed_has: made-up demo audit"
OVERRIDE = {"A04": "low", "A08": "old", "A14": "none", "A12": "none"}
ASSESSORS = ["A. Assessor (demo)", "B. Assessor (demo)", "C. Assessor (demo)"]
VERIFIER = "HAS division verifier (demo)"


def design_id(code):
    m = re.search(r"(?:^|-)(A\d\d)$", code)
    return m.group(1) if m else code


def _dec(x):
    return Decimal(repr(x)).quantize(Decimal("0.01"))


class Command(BaseCommand):
    help = "Seed made-up HAS audits (development and practice databases only)."

    def handle(self, *args, **opts):
        if current_kind() != "invented":
            raise CommandError("refusing: this database is not marked 'invented'. Made-up HAS audits never go into it.")
        today = today_sa()
        abs_ = list(Abattoir.objects.filter(active=True).order_by("code"))
        kinds = kinds_of(abs_)
        made = 0
        first_red = None
        with transaction.atomic():
            for ab in abs_:
                k = kinds[ab.pk]
                if not k["client"] or k["species"] not in ("R", "P"):
                    continue                                   # not an FSA client, or game / ostrich (form to confirm)
                if HasAudit.objects.filter(abattoir=ab, entered_note=NOTE).exists():
                    continue                                   # seeded before (on any day): left alone
                did = design_id(ab.code)
                R = design_rng("has" + did)
                kind = OVERRIDE.get(did, "ok")
                p = R()
                if kind == "none":
                    continue                                   # "No HAS received"
                off = 110 + math.floor(R() * 20) if kind == "old" else 4 + math.floor(R() * 28)
                for n, extra in enumerate((0, 91, 182)):       # the latest, then two earlier quarterly audits
                    date = today - datetime.timedelta(days=off + extra)
                    ref = f"DEMO-HAS-{ab.code}-{date:%Y%m%d}"
                    if k["species"] == "P":
                        final = js_round((95 + R() * 4.5 if p < .35 else 85 + R() * 9.9) * 100) / 100
                        scores = None
                    else:
                        band = "low" if kind == "low" and n == 0 else "ok"
                        lo = 52 if band == "low" else 95 if p < .35 else 88 if p < .85 else 72
                        hi = 69.9 if band == "low" else 99.9 if p < .35 else 99 if p < .85 else 89
                        scores = [_dec(js_round((lo + R() * (hi - lo)) * 100) / 100) for _ in S.LETTERS]
                        final = S.final_score(scores)
                    who = ASSESSORS[math.floor(R() * len(ASSESSORS))]
                    if HasAudit.objects.filter(abattoir=ab, source_reference=ref).exists():
                        continue                               # someone typed this report number already
                    a = HasAudit.objects.create(
                        abattoir=ab, form_code=S.FORM_POULTRY if scores is None else S.FORM_RED, audit_date=date, assessor=who,
                        verified_by=VERIFIER, source_reference=ref, final_score=final if scores is not None else float(_dec(final)),
                        rating=S.rating_of(final, scores), entered_note=NOTE)
                    if scores is not None:
                        HasCategoryScore.objects.bulk_create([HasCategoryScore(audit=a, category=c, score=s, weight=S.WEIGHTS[c])
                                                              for c, s in zip(S.LETTERS, scores)])
                        if n == 2 and first_red is None:
                            first_red = a
                    made += 1
            # one corrected audit, so the history shows how a correction looks (the oldest audit of the first red meat abattoir)
            if first_red is not None and not hasattr(first_red, "replaced_by"):
                sc = list(first_red.scores)
                sc[4] = min(Decimal("100"), sc[4] + Decimal("1.50"))
                final = S.final_score(sc)
                fix = HasAudit.objects.create(
                    abattoir=first_red.abattoir, form_code=S.FORM_RED, audit_date=first_red.audit_date, assessor=first_red.assessor,
                    verified_by=first_red.verified_by, source_reference=first_red.source_reference, final_score=final,
                    rating=S.rating_of(final, sc), entered_note=NOTE, replaces=first_red,
                    change_reason="Category E was typed wrongly from the HAS report (demo).")
                HasCategoryScore.objects.bulk_create([HasCategoryScore(audit=fix, category=c, score=s, weight=S.WEIGHTS[c])
                                                      for c, s in zip(S.LETTERS, sc)])
                made += 1
        self.stdout.write(f"seed_has: {made} made-up audit(s) added.")
