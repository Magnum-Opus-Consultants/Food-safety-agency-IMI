"""Write the 'agreement' blocks of shared/rules-vectors.json: the SERVER's fingerprint of every day vector (v1, and form v2's own block).
The phone's rules (frontend/lib/rules/morning.mjs) must reproduce these byte for byte (tests-repo/rules-js.test.js).
Run: .venv/bin/python backend/rules/make_agreement.py   (only when the server's fingerprint is changed on purpose).
The v1 blocks are FROZEN (formdefs/tests/test_form_v2.py): if this run changes the v1 agreement, that test fails, as it must."""
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from rules import morning as R  # noqa: E402

VEC = HERE.parent.parent / "shared" / "rules-vectors.json"
DATA = HERE.parent / "formdefs" / "data"
vec = json.loads(VEC.read_text(encoding="utf-8"))


def agreement(block, form):
    out = {}
    for case in block["days"]:
        values = copy.deepcopy(case["replace_values"]) if "replace_values" in case else copy.deepcopy(block["base_day"]["values"])
        for k, v in (case.get("patch") or {}).items():
            if v is None:
                values.pop(k, None)
            else:
                values[k] = v
        f = copy.deepcopy(form)
        if case.get("settings") is not None:
            f["settings"] = case["settings"]
        out[case["name"]] = R.facts_hash(f, block["base_day"]["chillers"], values)
    return out


vec["agreement"] = agreement(vec, json.loads((DATA / "RM-MORNING-v1.json").read_text(encoding="utf-8")))
if "v2" in vec:
    vec["v2"]["agreement"] = agreement(vec["v2"], json.loads((DATA / "RM-MORNING-v2.json").read_text(encoding="utf-8")))
VEC.write_text(json.dumps(vec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="")
print(f"agreement blocks: v1 {len(vec['agreement'])} days, v2 {len(vec.get('v2', {}).get('agreement', {}))} days")
