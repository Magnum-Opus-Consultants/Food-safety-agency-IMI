"""Seed MADE-UP classification and APS returns for the office website's Classification and APS tab, as Louis's design makes them
(renderClassify): for each red meat FSA client with cattle, the cattle of the month (from the daily records where they have a
cattle count, else a made-up number) split A 55 %, AB 15 %, B 15 %, C the rest, with the
FSA classifier where FSA has one (else the abattoir's own) and the classifier's evaluation due Jan 2027; for each poultry FSA client the
APS deviations from the design's own number maker (rng("aps" + id)). Months: September and October 2026. One October return is changed
once, so the history shows how a change looks.

Works with whatever abattoirs exist. Safe to run twice (a month already on file is left alone). Refuses a database that is not marked
'invented' (people.DatabaseKind). Every value is made up; every name ends in "(demo)".
"""
import datetime
import math
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from classification.models import ApsReturn, ClassificationReturn
from classification.views import daily_records_cattle, has_cattle
from has.demo import design_rng, js_round
from has.management.commands.seed_has import design_id
from has.views import kinds_of
from people.dbkind import current_kind
from people.models import Abattoir

NOTE = "seed_classification: made-up demo return"
MONTHS = [datetime.date(2026, 9, 1), datetime.date(2026, 10, 1)]
FSA_CLASSIFIER = {"A01", "A05", "A22"}            # the design's abattoirs with an FSA classifier (staff CL)
CLASSIFIERS = ["D. Classifier (demo)", "E. Classifier (demo)", "F. Classifier (demo)"]
CATTLE = {"low": (20, 300), "medium": (300, 1500), "high": (1500, 6000)}
EVAL_DUE = datetime.date(2027, 1, 1)


class Command(BaseCommand):
    help = "Seed made-up classification and APS returns (development and practice databases only)."

    def handle(self, *args, **opts):
        if current_kind() != "invented":
            raise CommandError("refusing: this database is not marked 'invented'. Made-up returns never go into it.")
        abs_ = list(Abattoir.objects.filter(active=True).prefetch_related("lines").order_by("code"))
        kinds = kinds_of(abs_)
        made = 0
        first = None
        with transaction.atomic():
            for ab in abs_:
                k = kinds[ab.pk]
                if not k["client"]:
                    continue
                did = design_id(ab.code)
                if k["species"] == "R" and has_cattle(ab):
                    R = design_rng("cls" + did)
                    # the design's abattoirs: FSA classifier where the design has one; any other abattoir: FSA classifies at medium and
                    # high throughput (the staffing guideline's classifier from 300 units a day), the abattoir's own at low
                    fsa = did in FSA_CLASSIFIER if re.fullmatch(r"A\d\d", did) else ab.tier in ("medium", "high")
                    who = CLASSIFIERS[math.floor(R() * len(CLASSIFIERS))] if fsa else ""
                    lo, hi = CATTLE.get(ab.tier, CATTLE["medium"])
                    for m in MONTHS:
                        cattle = lo + math.floor(R() * (hi - lo))
                        dr = daily_records_cattle(ab, m)       # the design takes the month's cattle from the daily records
                        if dr is not None:
                            cattle = dr
                        if ClassificationReturn.objects.filter(abattoir=ab, month=m).exists():
                            continue
                        a, a_b, b = js_round(cattle * .55), js_round(cattle * .15), js_round(cattle * .15)
                        r = ClassificationReturn.objects.create(
                            abattoir=ab, month=m, slaughtered=cattle, class_a=a, class_ab=a_b, class_b=b, class_c=cattle - a - a_b - b,
                            classifier=who, evaluation_due=EVAL_DUE if who else None, entered_note=NOTE)
                        made += 1
                        if first is None and m == MONTHS[-1] and b >= 2:
                            first = r
                elif k["species"] == "P":
                    for m in MONTHS:
                        R = design_rng("aps" + did) if m == MONTHS[-1] else design_rng(f"aps{did}-{m:%Y-%m}")
                        q, br, lab, signed = math.floor(R() * 4), math.floor(R() * 3), math.floor(R() * 3), R() < 0.8
                        if ApsReturn.objects.filter(abattoir=ab, month=m).exists():
                            continue
                        ApsReturn.objects.create(abattoir=ab, month=m, quality_deviations=q, brine_deviations=br, labelling_deviations=lab,
                                                 check_sheet_signed=signed, entered_note=NOTE)
                        made += 1
            if first is not None:
                ClassificationReturn.objects.create(
                    abattoir=first.abattoir, month=first.month, slaughtered=first.slaughtered, class_a=first.class_a,
                    class_ab=first.class_ab + 2, class_b=first.class_b - 2, class_c=first.class_c, classifier=first.classifier,
                    evaluation_due=first.evaluation_due, entered_note=NOTE, replaces=first,
                    change_reason="Two cattle moved from B to AB after the classifier's query (demo).")
                made += 1
        self.stdout.write(f"seed_classification: {made} made-up return(s) added.")
