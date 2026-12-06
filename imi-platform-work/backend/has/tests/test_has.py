"""Hygiene (HAS) tab (Louis's office design, More > Hygiene (HAS)): the arithmetic, the shared route office/has/latest, who may read and
enter, the scope, corrections and withdrawals, and the database's own guard. Made-up abattoirs and people only."""
import datetime
from io import StringIO

from django.core.management import CommandError, call_command
from django.db import DatabaseError, transaction
from django.test import SimpleTestCase, TestCase

from has import scoring as S
from has.demo import design_hash, design_rng
from has.models import HasAudit, HasCategoryScore
from has.views import today_sa
from people.models import Abattoir, Assignment, Person

# Worked out by the DESIGN'S OWN functions (hasResult and fmt copied verbatim from the mock-up, run in Node 24): inputs, the final as the
# design's float, the design's screen text, the design's gold. The arithmetic here must give the same float, so the same text, exactly.
DESIGN = [
    ([96, 94, 97, 95, 92, 96, 98, 93, 90, 95], 94.75, "94,75", False),       # the design's example values
    ([95] * 10, 94.99999999999999, "95,00", False),                            # the design's float: see test_ten_95s_are_gold
    ([94.99, 95, 95, 95, 95, 95, 95, 95, 95, 95], 94.99909999999998, "95,00", False),
    ([100] * 10, 100, "100,00", True),
    ([0] * 10, 0, "0,00", False),
    ([58.25, 61.1, 69.9, 52, 66.66, 70, 69.99, 55.55, 60.01, 64.37], 62.59, "62,59", False),
    ([99.99, 95.01, 96.5, 97.25, 98.75, 95.55, 99.1, 96.05, 95.95, 97.77], 97.0801, "97,08", True),
    ([88.88, 77.77, 66.66, 99.99, 55.55, 44.44, 33.33, 22.22, 11.11, 95.05], 64.0057, "64,01", False),
    ([96.5, 94.5, 97.5, 95.5, 92.5, 96.5, 98.5, 93.5, 90.5, 95.5], 95.24999999999999, "95,25", False),
    ([72.13, 89.47, 88.01, 79.99, 85.5, 71.71, 73.37, 86.68, 81.18, 74.47], 80.7468, "80,75", False),
]
CALC_LINE = ("96,00×0,09 + 94,00×0,13 + 97,00×0,13 + 95,00×0,13 + 92,00×0,08 + 96,00×0,09 + 98,00×0,08 + 93,00×0,08 + 90,00×0,08 + "
             "95,00×0,11 = 94,75")


def person(login, roles):
    p = Person.create_with_user(login, f"{login} (invented)", password=None)
    for r, st, sv in roles:
        Assignment.objects.create(person=p, role_id=r, scope_type=st, scope_value=sv)
    return p


def scores_body(vals):
    return {k: str(v) for k, v in zip(S.LETTERS, vals)}


class ArithmeticTests(SimpleTestCase):
    def test_the_final_score_is_the_designs_to_the_last_decimal(self):
        for vals, final, text, _ in DESIGN:
            with self.subTest(vals=vals):
                f = S.final_score(vals)
                self.assertEqual(f, final)                      # the same float, bit for bit
                self.assertEqual(S.shown(f), text)              # so the same text on the screen

    def test_the_rating_follows_the_design_except_the_float_edge(self):
        for vals, final, _, gold in DESIGN:
            with self.subTest(vals=vals):
                expected = True if vals == [95] * 10 else gold
                self.assertEqual(S.is_gold(S.final_score(vals), vals), expected)

    def test_ten_95s_are_gold_although_the_float_is_94_99999999999999(self):
        # the design's words: "Gold needs the final score and every category at 95 or higher"; its float comparison says Not Gold
        self.assertEqual(S.rating_of(S.final_score([95] * 10), [95] * 10), "gold")
        self.assertEqual(S.rating_of(S.final_score([94.99] + [95] * 9), [94.99] + [95] * 9), "below")

    def test_the_calculator_line_and_weights(self):
        ex = [float(c[3]) for c in S.VPH_HAS01]
        line = " + ".join(f"{S.shown(s)}×{S.shown(float(c[2]))}" for s, c in zip(ex, S.VPH_HAS01)) + " = " + S.shown(S.final_score(ex))
        self.assertEqual(line, CALC_LINE)
        self.assertEqual(sum(S.WEIGHTS.values()), 1)

    def test_rating_keys_and_lowest(self):
        self.assertEqual(S.rating_of(69.99, [69.99] * 10), "low")
        self.assertEqual(S.rating_of(70, [70] * 10), "below")
        self.assertEqual(S.rating_of(88.0, None), "unrated")
        self.assertEqual(S.rating_of(60.0, None), "low")                 # the design: below 70 first, also for poultry
        self.assertEqual(S.lowest([96, 90, 97, 90, 92, 96, 98, 93, 95, 95]), {"category": "B", "score": 90.0})   # the first lowest
        self.assertEqual(S.shown(1234567.891), "1 234 567,89")

    def test_the_seed_number_maker_is_the_designs(self):
        self.assertEqual(design_hash("hasA01"), 3622509385)
        r = design_rng("hasA01")
        self.assertEqual([r(), r(), r()], [0.1868998808786273, 0.8218055677134544, 0.4750911935698241])


class HasCase(TestCase):
    def setUp(self):
        self.red = Abattoir.objects.create(code="INV-HA", name="HA (invented)", species_group="red_meat", province="PN", tier="medium")
        self.pou = Abattoir.objects.create(code="INV-HP", name="HP (invented)", species_group="poultry", province="PN", tier="high")
        self.south = Abattoir.objects.create(code="INV-HS", name="HS (invented)", species_group="red_meat", province="PS", tier="low")
        self.ho = person("ho-h", [("ho", "national", "")])
        self.imi = person("imi-h", [("imi_manager", "national", "")])
        self.ceo = person("ceo-h", [("ceo", "national", "")])
        self.rm = person("rm-h", [("rm", "province", "PN")])
        self.arm = person("arm-h", [("arm", "province", "PN")])
        self.rm_s = person("rm-hs", [("rm", "province", "PS")])
        self.peo = person("peo-h", [("peo", "province", "PN")])
        self.neo = person("neo-h", [("neo", "national", "")])
        self.ind = person("ind-h", [("industry", "abattoir", "INV-HA")])
        self.vet = person("vet-h", [("veterinarian", "abattoir", "INV-HA")])
        self.insp = person("insp-h", [("inspector", "abattoir", "INV-HA")])

    def enter(self, who, ab=None, vals=None, final=None, date=None, ref="HAS-R-001", **extra):
        self.client.force_login(who.user)
        body = {"abattoir_code": (ab or self.red).code, "audit_date": (date or today_sa() - datetime.timedelta(days=10)).isoformat(),
                "assessor": "Assessor (invented)", "verified_by": "Verifier (invented)", "source_reference": ref, **extra}
        if final is not None:
            body["final"] = final
        elif "scores" not in extra:
            body["scores"] = scores_body(vals or [96, 94, 97, 95, 92, 96, 98, 93, 90, 95])
        return self.client.post("/api/v1/office/has/audits/new", body, content_type="application/json")

    def get(self, who, url):
        self.client.force_login(who.user)
        return self.client.get("/api/v1/office/" + url)


class EnterTests(HasCase):
    def test_entered_scores_give_the_designs_final_exactly(self):
        for i, (vals, final, text, _) in enumerate(DESIGN):
            r = self.enter(self.rm, vals=vals, ref=f"R-{i}", date=today_sa() - datetime.timedelta(days=i + 1))
            self.assertEqual(r.status_code, 201, r.content)
            self.assertEqual(r.json()["audit"]["final"], final)
            self.assertEqual(S.shown(r.json()["audit"]["final"]), text)
        a = HasAudit.objects.get(source_reference="R-0")
        self.assertEqual(a.form_code, "VPH-HAS01")
        self.assertEqual({c.category: str(c.weight) for c in a.category_scores.all()}["B"], "0.13")   # the weight kept with the score
        self.assertEqual(a.entered_by, self.rm)

    def test_who_may_enter(self):
        for i, who in enumerate([self.ho, self.imi, self.rm, self.arm]):
            self.assertEqual(self.enter(who, ref=f"W-{i}").status_code, 201, who.login_name)
        for who in [self.ceo, self.peo, self.neo, self.ind, self.vet, self.insp]:
            self.assertEqual(self.enter(who, ref="X").status_code, 403, who.login_name)
        self.assertEqual(self.enter(self.rm_s, ref="X").status_code, 403)          # another province
        self.assertEqual(self.enter(self.rm, ab=self.south, ref="X").status_code, 403)
        self.assertEqual(HasAudit.objects.count(), 4)

    def test_refusals(self):
        def code(r):
            return r.status_code, r.json().get("reason_code")
        self.assertEqual(code(self.enter(self.rm, vals=[96.123] + [95] * 9)), (422, "bad_score"))
        self.assertEqual(code(self.enter(self.rm, vals=[100.5] + [95] * 9)), (422, "bad_score"))
        self.assertEqual(code(self.enter(self.rm, vals=[-1] + [95] * 9)), (422, "bad_score"))
        self.assertEqual(code(self.enter(self.rm, scores={"A": "95"})), (422, "scores_required"))      # every category, A to J
        self.assertEqual(code(self.enter(self.rm, audit_date="30/11/2026")), (422, "bad_date"))
        self.assertEqual(code(self.enter(self.rm, date=today_sa() + datetime.timedelta(days=1))), (422, "future_date"))
        self.assertEqual(code(self.enter(self.rm, ref="")), (422, "source_reference_required"))
        self.assertEqual(code(self.enter(self.rm, assessor="  ")), (422, "assessor_required"))
        self.assertEqual(code(self.enter(self.rm, ab=self.pou, vals=[95] * 10)), (422, "malformed"))   # poultry: the final only
        self.assertEqual(code(self.enter(self.rm, ab=self.pou, final="88,5")), (201, None))
        self.assertEqual(code(self.enter(self.rm, final="90")), (422, "malformed"))                    # red meat: the categories
        self.assertEqual(code(self.enter(self.rm, ref="HAS-R-001")), (201, None))
        self.assertEqual(code(self.enter(self.rm, ref="has-r-001 ")), (409, "already_entered"))        # the same report number twice
        self.assertEqual(code(self.enter(self.rm, wrong=1)), (422, "malformed"))
        self.assertEqual(self.enter(self.rm, abattoir_code="NOPE").status_code, 404)
        self.assertEqual(HasAudit.objects.count(), 2)

    def test_poultry_is_final_score_only_and_never_gold(self):
        r = self.enter(self.rm, ab=self.pou, final="99.5")
        self.assertEqual(r.status_code, 201)
        au = r.json()["audit"]
        self.assertEqual((au["final"], au["rating"], au["categories"], au["lowest"], au["form_code"]), (99.5, "unrated", None, None, "POULTRY-FINAL"))
        self.assertEqual(self.enter(self.rm, ab=self.pou, final="65", ref="P2").json()["audit"]["rating"], "low")

    def test_a_correction_replaces_and_the_history_keeps_both(self):
        first = self.enter(self.rm, vals=[95] * 9 + [80]).json()["audit"]
        r = self.enter(self.rm, vals=[95] * 10, replaces=first["audit_id"])
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "reason_required"))
        r = self.enter(self.rm, vals=[95] * 10, replaces=first["audit_id"], reason="J typed wrongly (test)")   # the same report number
        self.assertEqual(r.status_code, 201, r.content)
        fix = r.json()["audit"]
        self.assertEqual((fix["rating"], fix["replaces"], fix["change_reason"]), ("gold", first["audit_id"], "J typed wrongly (test)"))
        again = self.enter(self.rm, vals=[96] * 10, replaces=first["audit_id"], reason="again (test)")
        self.assertEqual(again.status_code, 409)
        hist = self.get(self.peo, f"has/abattoirs/{self.red.code}/audits").json()["audits"]
        self.assertEqual([(h["audit_id"], h["status"]) for h in hist], [(fix["audit_id"], "current"), (first["audit_id"], "replaced")])
        self.assertEqual(hist[1]["replaced_by"], fix["audit_id"])
        latest = {x["code"]: x for x in self.get(self.peo, "has/latest").json()["abattoirs"]}
        self.assertEqual(latest[self.red.code]["rating"], "gold")

    def test_withdraw(self):
        a = self.enter(self.rm).json()["audit"]
        self.client.force_login(self.peo.user)
        self.assertEqual(self.client.post(f"/api/v1/office/has/audits/{a['audit_id']}/withdraw", {"reason": "x"}, content_type="application/json").status_code, 403)
        self.client.force_login(self.rm_s.user)
        self.assertEqual(self.client.post(f"/api/v1/office/has/audits/{a['audit_id']}/withdraw", {"reason": "x"}, content_type="application/json").status_code, 403)
        self.client.force_login(self.rm.user)
        url = f"/api/v1/office/has/audits/{a['audit_id']}/withdraw"
        self.assertEqual(self.client.post(url, {"reason": " "}, content_type="application/json").json()["reason_code"], "reason_required")
        r = self.client.post(url, {"reason": "Entered for the wrong abattoir (test)"}, content_type="application/json")
        self.assertEqual((r.status_code, r.json()["audit"]["status"], r.json()["audit"]["withdrawn_by"]), (200, "withdrawn", "rm-h (invented)"))
        self.assertEqual(self.client.post(url, {"reason": "again"}, content_type="application/json").status_code, 409)
        latest = {x["code"]: x for x in self.get(self.rm, "has/latest").json()["abattoirs"]}
        self.assertEqual((latest[self.red.code]["rating"], latest[self.red.code]["final"]), ("none", None))
        self.assertEqual(self.enter(self.rm, ref="HAS-R-001").status_code, 201)          # the report number is free again


class ReadTests(HasCase):
    def test_latest_has_the_contract_shape(self):
        self.enter(self.rm, vals=[96, 90, 97, 90, 92, 96, 98, 93, 95, 95])
        self.enter(self.rm, ab=self.pou, final="91.5")
        r = self.get(self.ho, "has/latest")
        self.assertEqual(r.status_code, 200)
        rows = {x["code"]: x for x in r.json()["abattoirs"]}
        self.assertEqual(set(rows), {"INV-HA", "INV-HP", "INV-HS"})
        a = rows["INV-HA"]
        self.assertLessEqual({"code", "name", "province", "audit_date", "final", "rating", "lowest"}, set(a))
        self.assertEqual((a["name"], a["province"], a["rating"], a["lowest"]), ("HA (invented)", "PN", "below", {"category": "B", "score": 90.0}))
        self.assertEqual(a["final"], S.final_score([96, 90, 97, 90, 92, 96, 98, 93, 95, 95]))
        self.assertEqual((rows["INV-HP"]["rating"], rows["INV-HP"]["lowest"], rows["INV-HP"]["final"]), ("unrated", None, 91.5))
        self.assertEqual((rows["INV-HS"]["rating"], rows["INV-HS"]["audit_date"], rows["INV-HS"]["final"]), ("none", None, None))

    def test_the_latest_is_the_newest_audit_date(self):
        self.enter(self.rm, vals=[96] * 10, ref="new", date=today_sa() - datetime.timedelta(days=5))
        self.enter(self.rm, vals=[60] * 10, ref="old", date=today_sa() - datetime.timedelta(days=40))   # typed later, older audit
        row = {x["code"]: x for x in self.get(self.rm, "has/latest").json()["abattoirs"]}["INV-HA"]
        self.assertEqual(row["rating"], "gold")

    def test_overdue_after_92_days(self):
        self.enter(self.rm, ref="a", date=today_sa() - datetime.timedelta(days=92))
        self.enter(self.rm, ab=self.pou, final="90", ref="b", date=today_sa() - datetime.timedelta(days=93))
        rows = {x["code"]: x for x in self.get(self.rm, "has/latest").json()["abattoirs"]}
        self.assertEqual((rows["INV-HA"]["overdue"], rows["INV-HP"]["overdue"]), (False, True))

    def test_scope_of_every_role(self):
        self.enter(self.ho, ref="a")
        self.enter(self.ho, ab=self.south, ref="b")
        want = {self.ho: {"INV-HA", "INV-HP", "INV-HS"}, self.imi: {"INV-HA", "INV-HP", "INV-HS"}, self.ceo: {"INV-HA", "INV-HP", "INV-HS"},
                self.neo: {"INV-HA", "INV-HP", "INV-HS"}, self.rm: {"INV-HA", "INV-HP"}, self.arm: {"INV-HA", "INV-HP"},
                self.peo: {"INV-HA", "INV-HP"}, self.rm_s: {"INV-HS"}, self.ind: {"INV-HA"}, self.vet: {"INV-HA"}}
        for who, codes in want.items():
            for url in ("has/latest", "has/overview"):
                with self.subTest(who=who.login_name, url=url):
                    r = self.get(who, url)
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual({x["code"] for x in r.json()["abattoirs"]}, codes)
        self.assertEqual(self.get(self.insp, "has/latest").status_code, 403)
        self.client.logout()
        self.assertIn(self.client.get("/api/v1/office/has/latest").status_code, (401, 403))

    def test_overview_says_who_may_enter(self):
        self.enter(self.rm)
        for who, can in [(self.ho, True), (self.rm, True), (self.arm, True), (self.ceo, False), (self.peo, False), (self.neo, False),
                         (self.ind, False), (self.vet, False)]:
            with self.subTest(who=who.login_name):
                d = self.get(who, "has/overview").json()
                self.assertEqual(d["can_enter"], can)
        d = self.get(self.rm, "has/overview").json()
        self.assertEqual([c["letter"] for c in d["form"]["categories"]], list("ABCDEFGHIJ"))
        self.assertEqual([c["weight"] for c in d["form"]["categories"]], [0.09, 0.13, 0.13, 0.13, 0.08, 0.09, 0.08, 0.08, 0.08, 0.11])
        row = {x["code"]: x for x in d["abattoirs"]}["INV-HA"]
        self.assertEqual((row["status"], row["audits_on_file"], len(row["audit"]["categories"])), ("ok", 1, 10))

    def test_history_scope(self):
        self.assertEqual(self.get(self.rm_s, f"has/abattoirs/{self.red.code}/audits").status_code, 403)
        self.assertEqual(self.get(self.ind, f"has/abattoirs/{self.pou.code}/audits").status_code, 403)
        self.assertEqual(self.get(self.ind, f"has/abattoirs/{self.red.code}/audits").status_code, 200)
        self.assertEqual(self.get(self.rm, "has/abattoirs/NOPE/audits").status_code, 404)
        self.assertFalse(self.get(self.ind, f"has/abattoirs/{self.red.code}/audits").json()["abattoir"]["can_enter"])


class RegisterKindTests(HasCase):
    """Game and ostrich ("Form to confirm") and abattoirs that are not FSA clients come from the register tab's profile."""
    def setUp(self):
        super().setUp()
        try:
            from register.models import AbattoirProfile
        except ImportError:
            self.skipTest("the register app has no AbattoirProfile")
        self.game = Abattoir.objects.create(code="INV-HG", name="HG (invented)", species_group="red_meat", province="PN", tier="low")
        self.other = Abattoir.objects.create(code="INV-HO", name="HO (invented)", species_group="red_meat", province="PN", tier="low")
        AbattoirProfile.objects.create(abattoir=self.game, kind="G", fsa_client=True)
        AbattoirProfile.objects.create(abattoir=self.other, kind="R", fsa_client=False)

    def test_game_is_form_to_confirm_and_a_non_client_is_not_listed(self):
        rows = {x["code"]: x for x in self.get(self.rm, "has/latest").json()["abattoirs"]}
        self.assertEqual(rows["INV-HG"]["rating"], "form")
        self.assertNotIn("INV-HO", rows)
        r = self.enter(self.rm, ab=self.game)
        self.assertEqual((r.status_code, r.json()["reason_code"]), (422, "form_to_confirm"))


class GuardTests(HasCase):
    def test_the_database_refuses_changes_and_deletions(self):
        a = HasAudit.objects.get(pk=self.enter(self.rm).json()["audit"]["audit_id"])
        for stmt in (lambda: HasCategoryScore.objects.filter(audit=a, category="A").update(score=99),
                     lambda: HasCategoryScore.objects.filter(audit=a).delete(),
                     lambda: HasAudit.objects.filter(pk=a.pk).update(final_score=99),
                     lambda: HasAudit.objects.filter(pk=a.pk).update(source_reference="other"),
                     lambda: HasAudit.objects.filter(pk=a.pk).delete()):
            with self.subTest(stmt=stmt), self.assertRaises(DatabaseError), transaction.atomic():
                stmt()
        HasAudit.objects.filter(pk=a.pk).update(withdrawn_at=a.entered_at, withdrawn_by=self.rm, withdrawn_reason="test")   # once: allowed
        with self.assertRaises(DatabaseError), transaction.atomic():
            HasAudit.objects.filter(pk=a.pk).update(withdrawn_reason="changed")


class SeedTests(TestCase):
    def test_seed_is_safe_twice_and_refuses_a_real_database(self):
        Abattoir.objects.create(code="A04", name="Mopane Meat (demo)", species_group="red_meat", province="Gauteng", tier="low")
        Abattoir.objects.create(code="A12", name="Kameeldoring Poultry (demo)", species_group="poultry", province="North West", tier="high")
        Abattoir.objects.create(code="A03", name="Hadeda Poultry (demo)", species_group="poultry", province="Gauteng", tier="medium")
        call_command("seed_has", stdout=StringIO())
        n = HasAudit.objects.count()
        self.assertEqual(n, 3 + 3 + 1)                       # A04: three audits and one correction; A03: three; A12: nothing received
        latest = HasAudit.objects.filter(abattoir__code="A04", replaced_by__isnull=True).order_by("-audit_date").first()
        self.assertEqual(latest.rating, "low")              # the design's demo: A04 below 70 %
        self.assertFalse(HasAudit.objects.filter(abattoir__code="A12").exists())
        call_command("seed_has", stdout=StringIO())
        self.assertEqual(HasAudit.objects.count(), n)
        from people.tests.kinds import mark_database
        mark_database("real")
        with self.assertRaises(CommandError):
            call_command("seed_has", stdout=StringIO())
