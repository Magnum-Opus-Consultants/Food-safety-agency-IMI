"""Fable review part 2 (18 Nov 2026), P3-1: the register's level filter read the level as RAISED, not as corrected. Design 2.5: "the
corrected level counts everywhere". A CAR corrected from Minor to Critical was missing under Critical; one corrected from Critical to Minor
was listed under Critical while its row said Minor. Invented data only."""
from .test_car_a9_rm_correction import A9Case


class RegisterLevelFilterTests(A9Case):
    def numbers(self, level):
        return [r["N2"] for r in self.register(self.rm, f"?level={level}").json()["rows"]]

    def test_the_level_filter_uses_the_corrected_level(self):
        up = self.raise_nc(level="Minor", due_on=self.due, immediate_action="Stopped and cleaned (test)")["car_number"]
        r = self.correct(up, level="Critical")
        self.assertEqual(r.status_code, 200, r.content)
        down = self.raise_nc(level="Critical", due_on=self.due)["car_number"]
        self.assertEqual(self.correct(down, level="Minor").status_code, 200)
        crit, minor = self.numbers("Critical"), self.numbers("Minor")
        self.assertIn(up, crit)
        self.assertNotIn(up, minor)
        self.assertIn(down, minor)
        self.assertNotIn(down, crit)
        for row in self.register(self.rm, "?level=Critical").json()["rows"]:
            self.assertEqual(row["N5"], "Critical")
