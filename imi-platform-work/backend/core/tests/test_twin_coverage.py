"""Every phone rule check of a BUILT item must be named by a server test (design 2.4: "each gets a server test").

backend/rules/twins.json classifies the 173 phone call sites. A server test names one by writing "phone L<line>" in its
text, or by listing the line in a vector of shared/rules-vectors.json (those vectors are run by the rules tests).
BUILT_ITEMS grows as items are built.
"""
import json
import re
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

BUILT_ITEMS = {4, 7, 8, 9}
BACKEND = Path(settings.BASE_DIR)


def named_lines():
    found = set()
    for f in BACKEND.glob("*/tests/test_*.py"):
        if f.name == "test_twin_coverage.py":
            continue
        for m in re.finditer(r"phone((?:\s+L\d+)+)", f.read_text(encoding="utf-8")):
            found |= {int(x) for x in re.findall(r"L(\d+)", m.group(1))}
    vec = json.loads((BACKEND.parent / "shared" / "rules-vectors.json").read_text(encoding="utf-8"))

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("phone"), list):
                found.update(int(x) for x in o["phone"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(vec)
    found |= set(vec.get("parse_phone", []))
    return found


class TwinCoverageTests(SimpleTestCase):
    def test_the_classification_has_all_173_call_sites(self):
        sites = json.loads((BACKEND / "rules" / "twins.json").read_text(encoding="utf-8"))["sites"]
        self.assertEqual(len(sites), 173)
        self.assertEqual(len({s["phone_line"] for s in sites}), 173)
        self.assertTrue(all(s["class"] in ("rule", "screen", "later") for s in sites))

    def test_every_rule_twin_of_a_built_item_is_named_by_a_server_test(self):
        sites = json.loads((BACKEND / "rules" / "twins.json").read_text(encoding="utf-8"))["sites"]
        due = {s["phone_line"] for s in sites if s["class"] == "rule" and s["server_item"] in BUILT_ITEMS}
        missing = sorted(due - named_lines())
        self.assertEqual(missing, [], f"phone rule checks with no server twin yet: {missing}")
