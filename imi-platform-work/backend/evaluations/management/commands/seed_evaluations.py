"""Load the MADE-UP evaluations of Louis's office design (EVALS, 6 Nov 2026) for the people who are evaluated on this database.

Works with whatever abattoirs and inspectors exist (people.Assignment 'inspector' at an abattoir; head office people are not evaluated).
For each person, as the design's EVALS: a made-up base score, the three quarters before the current one (Q1, Q2 and Q3 2026 on
30 Nov 2026), and about one in seven people without the last of them (the "Q3 overdue" arrears). The current quarter (Q4) is left to be
done: everyone owes it. Completed by "Regional manager or the Department" (the design's EVALUATOR_DEFAULT), reason Routine, both signed.

- Red meat people and poultry inspectors: recorded from the paper form (their forms are received but not built yet), with the "No"
  answers to the questions the design names for the red meat form (for "Questions failed most often").
- Poultry meat examiners: filled in on the PME I / II form (SOP-MSA-PM-B004-1 V1) with every item answered.
The grade of each person (MI, ME, PME) is set once (Evaluee) if not set: from the display name (Inspector, Examiner, PME), else the
first person at an abattoir is the meat inspector and the others examiners (PME at a poultry abattoir).

Refuses a database that is not marked 'invented'. Safe to run twice: a quarter that already has an evaluation is left alone.
Made-up numbers only; no real person or abattoir is named here.
"""
import datetime
import math
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from people.dbkind import current_kind
from people.models import Abattoir, Assignment

from evaluations import logic
from evaluations.models import Evaluation, EvaluationEvent, Evaluee

M = 0xFFFFFFFF
SEEDER = "seed_evaluations (made-up demo data)"


def _imul(a, b):
    return ((a & M) * (b & M)) & M


def _hash(s):
    """The design's hash() (FNV-1a over the UTF-16 units of the text)."""
    h = 2166136261
    data = s.encode("utf-16-le")
    for i in range(0, len(data), 2):
        h ^= data[i] | (data[i + 1] << 8)
        h = _imul(h, 16777619)
    return h & M


def rng(seed):
    """The design's rng() (the same numbers for the same seed)."""
    state = [_hash(seed)]

    def nxt():
        a = (state[0] + 0x6D2B79F5) & M
        state[0] = a
        t = _imul(a ^ (a >> 15), 1 | a)
        t = ((t + _imul(t ^ (t >> 7), 61 | t)) & M) ^ t
        return ((t ^ (t >> 14)) & M) / 4294967296
    return nxt


def js_round(x):
    return math.floor(x + 0.5)


def grade_for(person, abattoir, index):
    n = person.display_name.lower()
    if "pme" in n or "poultry meat examiner" in n:
        return "PME"
    if "examiner" in n:
        return "ME"
    if "inspector" in n or index == 0:
        return "MI"
    return "PME" if abattoir.species_group == "poultry" else "ME"


def design_id(person):
    """The design's own id of one of its made-up people ('MI01' for the login demo-mi01), so the made-up scores are the design's EVALS;
    any other person is seeded by his login name."""
    m = re.fullmatch(r"demo-(mi|me|pme)(\d+)", person.login_name.lower())
    return f"{m.group(1).upper()}{m.group(2)}" if m else person.login_name


class Command(BaseCommand):
    help = "Load the made-up evaluations of Louis's office design (EVALS) for the inspectors on this database (made-up data only)."

    def handle(self, *args, **opts):
        if current_kind() != "invented":
            raise CommandError("refusing: this database is not marked 'invented'. Made-up evaluations go only into a made-up database.")
        on = logic.today()
        past, cur = logic.quarters_now(on)
        versions = logic.current_versions()
        made = profiles = 0
        with transaction.atomic():
            on_q = logic._current(Assignment.objects.filter(role_id="inspector", scope_type="abattoir", person__active=True), on)
            skip = set(logic._current(Assignment.objects.filter(role_id__in=logic.NOT_EVALUATED_ROLES), on)
                       .values_list("person_id", flat=True))
            by_ab = {}
            for a in on_q.select_related("person").order_by("scope_value", "person__login_name"):
                if a.person_id not in skip:
                    by_ab.setdefault(a.scope_value, []).append(a.person)
            abattoirs = {a.code: a for a in Abattoir.objects.filter(code__in=list(by_ab))}
            seen = set()
            for code in sorted(by_ab):
                ab = abattoirs.get(code)
                if ab is None:
                    continue
                first_mi = True
                for i, p in enumerate(by_ab[code]):
                    if p.pk in seen:
                        continue
                    seen.add(p.pk)
                    prof = Evaluee.objects.filter(person=p).first()
                    if prof is None:
                        g = grade_for(p, ab, i)
                        senior = g == "MI" and first_mi and ab.tier == "high"     # the design: the first inspector at a high tier abattoir
                        first_mi = first_mi and g != "MI"
                        prof = Evaluee.objects.create(person=p, grade=g, role_name="Senior meat inspector" if senior else logic.ROLE_NAME[g],
                                                      set_by=SEEDER)
                        profiles += 1
                    made += self.seed_person(p, ab, prof.grade, past, versions)
        self.stdout.write(f"Evaluations (made-up): {made} new across {len(seen)} people ({profiles} grades set). "
                          f"{cur['label']} is left to be done by everyone.")

    def seed_person(self, p, ab, grade, past, versions):
        pid = design_id(p)
        R = rng("e" + pid)
        base = 83 + R() * 16

        def sc():
            return min(100, js_round((base + (R() - 0.5) * 10) * 10) / 10)
        q1, q2 = sc(), sc()
        q3 = None if R() < 0.14 else sc()
        v = versions.get(logic.designated_form(grade, ab))
        if v is None or not v.total:
            return 0
        n = 0
        for q, target in zip(past, (q1, q2, q3)):
            if target is None:
                continue
            if Evaluation.objects.filter(person=p, year=q["year"], quarter=q["q"], status="complete").exists():
                continue
            start = logic.quarter_start(q["year"], q["q"])
            day = start + datetime.timedelta(days=10 + int(rng("d" + pid + q["key"])() * 60))
            at = timezone.make_aware(datetime.datetime.combine(day, datetime.time(10, 0)))
            if v.built:
                items = [it["code"] for _, it in logic.items_of(v.content)]
                yes = js_round(target / 100 * v.total)
                order = sorted(items, key=lambda c: rng("n" + pid + q["key"] + c)())
                no = set(order[:max(0, len(items) - yes)])
                answers = {c: ("n" if c in no else "y") for c in items}
                marks, entry = len(items) - len(no), "screen"
            else:
                marks, entry = js_round(target / 100 * v.total), "paper"
                answers = {}
                for kq in v.content.get("known_questions", []):
                    answers[kq["code"]] = "n" if rng("mf" + pid + kq["t"] + q["key"])() < (100 - target) / 100 * 2.2 else "y"
            denom = v.total
            band = logic.band_of(marks, denom)
            ev = Evaluation.objects.create(
                person=p, abattoir=ab, form_version=v, grade=grade, entry=entry, status="complete", reason="Routine", answers=answers,
                marks=marks, na_count=0, denominator=denom, band=band, evaluated_on=day, year=q["year"], quarter=q["q"],
                evaluator=None, evaluator_label=logic.EVALUATOR_DEFAULT, evaluator_signed_at=at, evaluated_signed_at=at,
                completed_at=at, created_at=at, updated_at=at)
            pct = f"{logic.pct_of(marks, denom):.2f}".replace(".", ",")
            how = "Recorded from the paper form" if entry == "paper" else "Filled in on the form"
            EvaluationEvent.objects.create(evaluation=ev, at=at, actor=None, actor_name=SEEDER,
                                           what=f"{how} (made-up demo data): {pct} % · {band} ({q['label']}); "
                                                "signed by the evaluator and by the person evaluated")
            n += 1
        return n
