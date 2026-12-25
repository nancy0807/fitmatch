"""
Tests for the static website in site/.

The site runs a JavaScript port of matching.py in the browser. These tests
make sure the two can't drift apart:
  - the site's copy of the size charts must be identical to data/size_charts.json
  - both engines, given the same thousands of random wardrobes, must give the
    same size, the same confidence message and the same scores.
The parity test needs Node.js; it is skipped (not failed) if Node isn't installed.
"""

import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import matching

SITE = ROOT / "site"


def test_site_data_is_identical_to_the_main_data_file():
    main = json.loads((ROOT / "data" / "size_charts.json").read_text(encoding="utf-8"))
    site = json.loads((SITE / "data" / "size_charts.json").read_text(encoding="utf-8"))
    assert site == main, "site/data/size_charts.json is out of date: copy data/size_charts.json over it"


def random_cases(n, seed=7):
    rng = random.Random(seed)
    all_charts = matching.load_size_charts()
    cases = []
    for _ in range(n):
        gender = rng.choice(["women", "men"])
        brands = list(all_charts["genders"][gender]["brands"])
        items = []
        for _ in range(rng.randint(1, 5)):
            items.append({
                "brand": rng.choice(brands),
                "size": rng.choice(matching.SIZE_ORDER),          # sometimes a size the brand doesn't make
                "fit": rng.choice(["tight", "true", "loose"]),
                "cut": rng.choice(["regular", "regular", "regular", "oversized", "slim"]),
            })
        cases.append({"gender": gender, "items": items, "target": rng.choice(brands),
                      "cut": rng.choice(["regular", "oversized", "slim"])})
    return cases


def python_result(case):
    charts = matching.charts_for_gender(case["gender"])
    usable, _ = matching.split_usable_items(case["items"], charts)
    body, ease, counts = matching.estimate_body_measurements(usable, charts)
    m_type = charts["brands"][case["target"]]["measurement_type"]
    history = [i["brand"] for i in usable if charts["brands"][i["brand"]]["measurement_type"] == m_type]
    return matching.predict_size(case["target"], body, ease, charts, count_by_type=counts,
                                 target_cut=case["cut"], history_brands=history)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_javascript_engine_matches_python_engine_exactly():
    cases = random_cases(3000)
    proc = subprocess.run(["node", str(SITE / "tests" / "parity.js")], input=json.dumps(cases),
                          capture_output=True, text=True, encoding="utf-8", check=True)
    js_results = json.loads(proc.stdout)
    predicted = 0
    for case, js in zip(cases, js_results):
        size, conf, scored = python_result(case)
        assert js["size"] == size, case
        assert js["conf"] == conf, case
        assert [s for s, _ in scored] == [s for s, _ in js["scored"]], case
        for (_, a), (_, b) in zip(scored, js["scored"]):
            assert abs(a - b) < 1e-9, case
        predicted += size is not None
    assert predicted > 1000   # the random cases really exercised predictions, not just refusals
