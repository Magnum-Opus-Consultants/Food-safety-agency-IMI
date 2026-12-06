"""Item 4: the server's twins of the phone's Morning rule checks (R1 to R8, R12, R14), from shared/rules-vectors.json.

Every vector names the phone call-site lines it twins ("phone": [...]); rules/twins.json lists all 173 and their class.
"""
import copy
import json
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from rules import morning as R

ROOT = Path(settings.BASE_DIR).parent
VECTORS = json.loads((ROOT / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))
FORM = json.loads((Path(settings.BASE_DIR) / "formdefs" / "data" / "RM-MORNING-v1.json").read_text(encoding="utf-8"))


def day_values(case):
    base = VECTORS["base_day"]
    if "replace_values" in case:
        values = copy.deepcopy(case["replace_values"])
    else:
        values = copy.deepcopy(base["values"])
    for k, v in (case.get("patch") or {}).items():
        if v is None:
            values.pop(k, None)
        else:
            values[k] = v
    return values


def apply(values, patch):
    out = copy.deepcopy(values)
    for k, v in (patch or {}).items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = v
    return out


class ParseAndJudgeTests(SimpleTestCase):
    def test_parse_vectors(self):
        """R1: phone L483 L485 L487 L492 L499 L102 L103 (comma or dot, the U+2212 minus, nothing rounded, junk refused)."""
        for text, want, err in VECTORS["parse"]:
            with self.subTest(text=text):
                self.assertEqual(R.parse_reading(text), (want, err))

    def test_judge_vectors(self):
        """R1: exactly on the limit is OK, both sides of every limit: phone L483 L492 L498 L97 L98 L100 L101 L106 L107 L108 L109."""
        for block in VECTORS["judge"]:
            for value, want in block["cases"]:
                with self.subTest(limit=block["limit"], value=value):
                    self.assertEqual(R.judge(value, block["direction"], block["limit"]), want)

    def test_7_004_is_never_rounded_to_7(self):
        """R1, Fable P3: phone L485. D7 (Louis, 13 Nov 2026): at most 2 decimals, so 7,004 is REFUSED as typed, never rounded to 7;
        the judgement itself stays exact for any value it is given (7.004 and 7.0001 are over 7)."""
        self.assertEqual(R.parse_reading("7,004"), (None, "too_many_decimals"))
        self.assertEqual(R.parse_reading("7.000"), (None, "too_many_decimals"))        # judged on the exact typed value: three decimals
        self.assertEqual(R.parse_reading("7.00"), ("7", None))
        self.assertEqual(R.judge("7.004", "max", 7), "out")
        self.assertEqual(R.judge("7.0001", "max", 7), "out")

    def test_codex_r2_e_stored_readings_are_read_with_the_pre_d7_cap(self):
        """Codex round 2, finding E: the 2-decimal cap (D7) is for NEW readings (capture). A reading already accepted is read as before
        D7, with up to 4 decimals, in the evaluation and the fingerprint (shared vectors 'parse_stored', also run by the phone twin)."""
        for text, want, err in VECTORS["parse_stored"]:
            with self.subTest(text=text):
                self.assertEqual(R.parse_reading(text, R.STORED_MAX_DECIMALS), (want, err))
        self.assertEqual(R.parse_reading("81.999"), (None, "too_many_decimals"))       # a NEW 81.999 is still refused where it is typed

    def test_a_limit_stored_with_four_decimals_still_prints(self):
        """The limit column keeps 4 decimals (82.0000); the 2-decimal cap is for what an inspector types, not for the form's limits."""
        self.assertEqual(R._lim_text("82.0000"), "82")
        self.assertEqual(R._lim_text("-12.0000"), "-12")
        self.assertEqual(R._lim_text("7.5000"), "7.5")

    def test_no_floats_anywhere(self):
        # 0.1 + 0.2 style errors cannot happen: 7.0000 and 7 are the same, 6.9999 is below 7.
        self.assertEqual(R.judge("6.9999", "max", "7"), "ok")
        self.assertEqual(R.judge("82.0000", "min", "82"), "ok")


class LotTests(SimpleTestCase):
    def test_lot_vectors(self):
        """R6: phone L161 L162 L164 (fit above inspected refused, a lot that does not add up is a note, not a block)."""
        for v in VECTORS["lots"]:
            with self.subTest(lot=v["lot"]):
                got = R.lot_eval(v["lot"])
                self.assertEqual((got["ok"], got["msg"]), (v["ok"], v["msg"]))


class DayTests(SimpleTestCase):
    def test_day_vectors(self):
        """R2 to R8 on whole days: phone L91 L92 L94 L112 L116 L117 L119 L133 L135 L137 L139 L140 L166 L185 L545 L488."""
        for case in VECTORS["days"]:
            values = day_values(case)
            ev = R.evaluate(FORM, VECTORS["base_day"]["chillers"], values)
            exp = case["expect"]
            with self.subTest(day=case["name"]):
                for k in ("complete", "fails", "missing", "am_missing", "photo_wanted", "am_problems"):
                    if k in exp:
                        self.assertEqual(ev[k], exp[k], f"{case['name']}: {k}")
                for want in exp.get("missing_includes", []):
                    self.assertIn(want, ev["missing"], case["name"])
                for verdict, reasons, code in exp.get("decide", []):
                    self.assertEqual(R.decide_check(verdict, reasons, ev), code, f"{case['name']}: {verdict} {reasons!r}")

    def test_eleven_chillers_are_eleven_slots(self):
        """The pilot pig line has 11 chillers: every one is asked."""
        ev = R.evaluate(FORM, 11, day_values({"patch": {}}))
        self.assertIn("Chiller 11: clean?", ev["missing"])
        self.assertIn("Chiller 3: empty and ready?", ev["missing"])

    def test_a_critical_item_is_just_data(self):
        """Design 2.3: no red meat item is critical in v1; the rule is data. (The blocking itself is tested with a test-only form in item 7.)"""
        self.assertFalse(any(i.get("critical") for i in FORM["items"]))


class AnteMortemFailByDataTests(SimpleTestCase):
    def test_an_ante_mortem_answer_becomes_a_failed_item_by_form_data_only(self):
        """Question 1 for Louis (note 05): if he says yes, it is a data change. Proved here with a test-only form."""
        form = copy.deepcopy(FORM)
        for i in form["items"]:
            if i["item_key"] == "am.dead":
                i["fail_value"] = "yes"
        values = day_values({"patch": {"am.dead#1": {"answer": "yes"}}})
        ev = R.evaluate(form, 2, values)
        self.assertEqual(ev["fails"], ["Ante-mortem: Dead or dying in the pens? (Yes = problem): Yes"])
        self.assertEqual(R.decide_check("may", "", ev), "reasons_required")
        self.assertEqual(R.evaluate(FORM, 2, values)["fails"], [])   # v1 as it is: no failed item


class AnteMortemFindingRuleTests(SimpleTestCase):
    def test_every_problem_answer_is_a_finding_not_a_failed_item_and_may_needs_no_reason(self):
        """Louis, 13 Nov 2026: a finding, but not a stop: the inspector decides. v1 as it is (no form change)."""
        values = day_values({"patch": {"am.declaration#1": {"answer": "no"}, "am.dead#1": {"answer": "yes"},
                                       "am.welfare#1": {"answer": "yes"}, "am.water#1": {"answer": "no"}}})
        ev = R.evaluate(FORM, 2, values)
        self.assertEqual(ev["am_problems"], ["am.declaration#1", "am.dead#1", "am.welfare#1", "am.water#1"])
        self.assertEqual((ev["fails"], ev["complete"]), ([], True))
        self.assertIsNone(R.decide_check("may", "", ev))                    # no written reason forced, MAY not blocked
        self.assertIsNone(R.decide_check("not", "reason", ev))


class StaleTests(SimpleTestCase):
    def test_stale_vectors(self):
        """R12: phone L544 L549 L180 (a change after the decision puts it out of date; putting it back makes it current again)."""
        base = day_values({"patch": {}})
        for case in VECTORS["stale"]:
            with self.subTest(case=case["name"]):
                decided = apply(base, case["decided_on"])
                h = R.facts_hash(FORM, 2, decided)
                now = apply(decided, case["now"])
                self.assertEqual(R.is_stale(h, FORM, 2, now), case["stale"])
                if case["back"] is not None:
                    self.assertEqual(R.is_stale(h, FORM, 2, apply(decided, case["back"])), case["stale_after_back"])

    def test_no_decision_is_never_stale(self):
        self.assertFalse(R.is_stale(None, FORM, 2, {}))

    def test_fingerprint_does_not_depend_on_key_order(self):
        v = day_values({"patch": {}})
        rev = dict(reversed(list(v.items())))
        self.assertEqual(R.facts_hash(FORM, 2, v), R.facts_hash(FORM, 2, rev))


class ProbeTests(SimpleTestCase):
    def test_probe_vectors(self):
        """R13, R14: phone L966 L968 L970 L971 L973 (no decision: accepted with a warning) and L570 L571 L547."""
        for case in VECTORS["probe"]:
            with self.subTest(case=case):
                got = R.production_probe(case["latest"], case["stale"])
                self.assertEqual(got["outcome"], case["outcome"])
                if case["outcome"] == "rejected":
                    self.assertEqual(got["reason"], case["reason"])
                else:
                    self.assertEqual(got["warnings"], case["warnings"])


class AgreementVectorTests(SimpleTestCase):
    def test_server_fingerprints_match_the_stored_agreement_block(self):
        """The phone's rules must give the same fingerprint as the server's. The block is made by
        `python backend/rules/make_agreement.py` from THIS module; if this test fails, the server changed its fingerprint."""
        agree = VECTORS.get("agreement")
        self.assertTrue(agree, "no agreement block in shared/rules-vectors.json")
        for case in VECTORS["days"]:
            values = day_values(case)
            self.assertEqual(agree[case["name"]], R.facts_hash(FORM, VECTORS["base_day"]["chillers"], values), case["name"])


class CriticalItemRuleRemovedTests(SimpleTestCase):
    def test_a_failed_critical_form_item_is_an_ordinary_failed_item(self):
        """Louis, 14 Nov 2026 (addendum 08, Q4, R24): critical_item_failed is removed; the `critical` column stays and does nothing.
        Same test in the phone copy (tests-repo/rules-js.test.js)."""
        form = copy.deepcopy(FORM)
        for i in form["items"]:
            if i["item_key"] == "pre.soap":
                i["critical"] = True
        ev = R.evaluate(form, 2, day_values({"patch": {"pre.soap#1": {"answer": "no"}}}))
        self.assertEqual(ev["fails"], ["Soap at all hand-wash basins: No"])
        self.assertNotIn("critical_fails", ev)
        self.assertEqual(R.decide_check("may", "", ev), "reasons_required")
        self.assertIsNone(R.decide_check("may", "a reason", ev))
        self.assertIsNone(R.decide_check("not", "a reason", ev))

    def test_the_rule_name_is_gone_from_both_copies(self):
        root = Path(settings.BASE_DIR).parent
        for f in ("backend/rules/morning.py", "frontend/lib/rules/morning.mjs"):
            self.assertNotIn("critical_item_failed", (root / f).read_text(encoding="utf-8"), f)


# ---------------- form version 2 (design addendum 08; Louis's answers of 14 Nov 2026): the "v2" block of the shared vectors ----------------
FORM2 = json.loads((Path(settings.BASE_DIR) / "formdefs" / "data" / "RM-MORNING-v2.json").read_text(encoding="utf-8"))
V2 = VECTORS.get("v2", {})


def v2_form(settings_=None):
    f = copy.deepcopy(FORM2)
    if settings_ is not None:
        f["settings"] = settings_
    return f


def v2_values(case):
    values = copy.deepcopy(case["replace_values"]) if "replace_values" in case else copy.deepcopy(V2["base_day"]["values"])
    for k, v in (case.get("patch") or {}).items():
        if v is None:
            values.pop(k, None)
        else:
            values[k] = v
    return values


class FormV2RuleTests(SimpleTestCase):
    """R3, R4, R5, R6, R12, R23 for form v2; the phone twin is tests-repo/rules-js.test.js (same vectors, same fingerprints)."""

    def test_v2_day_vectors(self):
        self.assertTrue(V2.get("days"), "no v2 day vectors")
        for case in V2["days"]:
            with self.subTest(case=case["name"]):
                ev = R.evaluate(v2_form(case.get("settings")), V2["base_day"]["chillers"], v2_values(case))
                e = case["expect"]
                for k in ("complete", "fails", "missing", "am_missing", "photo_wanted", "am_problems", "hints", "lot_findings", "short_readings"):
                    if k in e:
                        self.assertEqual(ev[k], e[k], k)
                for w in e.get("missing_includes", []):
                    self.assertIn(w, ev["missing"])
                for verdict, reasons, code in e.get("decide", []):
                    self.assertEqual(R.decide_check(verdict, reasons, ev), code, verdict)

    def test_v2_every_day_vector_states_its_short_readings_and_v1_has_none(self):
        """Louis, 14 Nov 2026 (the deviation flag): short_readings is part of every evaluation; a v1 form has no site number."""
        self.assertTrue(any("short_readings" in c["expect"] for c in V2["days"]))
        ev = R.evaluate(FORM, VECTORS["base_day"]["chillers"], {})
        self.assertEqual(ev["short_readings"], [])

    def test_v2_lot_vectors(self):
        li = next(i for i in FORM2["items"] if i["item_key"] == "am.lot")
        for case in V2["lots"]:
            with self.subTest(case=case["name"]):
                g = R.lot_eval(case["lot"], li)
                self.assertEqual((g["ok"], g["msg"]), (case["ok"], case["msg"]))

    def test_v2_stale_vectors(self):
        base = v2_values({"patch": {}})
        for case in V2["stale"]:
            with self.subTest(case=case["name"]):
                decided = apply(base, case["decided_on"])
                h = R.facts_hash(v2_form(case.get("settings_decided")), 2, decided)
                now = apply(decided, case["now"])
                self.assertEqual(R.is_stale(h, v2_form(case.get("settings_now", case.get("settings_decided"))), 2, now), case["stale"])

    def test_v2_agreement_block_is_the_servers_fingerprint(self):
        self.assertEqual(set(V2.get("agreement", {})), {c["name"] for c in V2["days"]})
        for case in V2["days"]:
            self.assertEqual(V2["agreement"][case["name"]], R.facts_hash(v2_form(case.get("settings")), V2["base_day"]["chillers"], v2_values(case)), case["name"])

    def test_a_v1_day_is_judged_by_v1_whatever_v2_says(self):
        """A day recorded under v1 stays under v1: 2 sterilizer readings are enough, no facility item, no lot species."""
        ev = R.evaluate(FORM, 2, day_values({"patch": {}}))
        self.assertTrue(ev["complete"])
        self.assertEqual((ev["hints"], ev["lot_findings"]), ([], []))
