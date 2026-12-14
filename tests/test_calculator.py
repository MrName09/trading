import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

from src.finance.calculator import CalcError, calculate_dict

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "tests" / "cases.json").read_text(encoding="utf-8"))
TOL = CASES["tolerance"]


def _close(a, b):
    if a is None or b is None:
        return a is None and b is None
    return math.isclose(a, b, rel_tol=TOL, abs_tol=TOL)


def test_at_least_15_cases_and_reference_example():
    ok = [c for c in CASES["cases"] if "expected" in c]
    assert len(ok) >= 15
    base = next(c for c in ok if c["input"] == {"current_price": 95, "offer_price": 100, "days": 180})
    assert round(base["expected"]["gross_spread"] * 100, 2) == 5.26


@pytest.mark.parametrize("case", CASES["cases"], ids=[c["id"] for c in CASES["cases"]])
def test_python_calculator_matches_cases(case):
    if "expected_error" in case:
        with pytest.raises(CalcError) as exc:
            calculate_dict(case["input"])
        assert exc.value.code == case["expected_error"]
        return
    result = calculate_dict(case["input"])
    for key, expected in case["expected"].items():
        assert _close(result[key], expected), f"{case['id']} {key}: {result[key]} != {expected}"


def test_implied_probability_gives_zero_expectation():
    # Proprietate matematică: cu p = probabilitatea implicită, așteptarea este 0.
    r = calculate_dict({"current_price": 95, "offer_price": 100, "days": 180, "downside_price": 70})
    assert abs(r["expected_value_per_share"]) < 1e-12


def test_comma_decimal_and_bool_rejected():
    r = calculate_dict({"current_price": "95,0", "offer_price": "100", "days": "180"})
    assert round(r["gross_spread"], 6) == round(5 / 95, 6)
    with pytest.raises(CalcError):
        calculate_dict({"current_price": True, "offer_price": 100, "days": 10})


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js nu este instalat")
def test_javascript_calculator_matches_cases():
    proc = subprocess.run(["node", str(ROOT / "tests" / "js" / "test_calc.js")],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "TOATE CAZURILE AU TRECUT" in proc.stdout


# ---------------------------------------------------------------- F5: probabilitatea minimă (break-even)

from src.finance.calculator import NA_REASONS, breakeven  # noqa: E402

BE_CASES = CASES["breakeven_cases"]


@pytest.mark.parametrize("case", BE_CASES, ids=[c["id"] for c in BE_CASES])
def test_breakeven_python_matches_cases(case):
    result = breakeven(**case["input"])
    for key, expected in case["expected"].items():
        if isinstance(expected, str) or expected is None:
            assert result[key] == expected, f"{case['id']} {key}"
        else:
            assert _close(result[key], expected), f"{case['id']} {key}: {result[key]} != {expected}"


def test_breakeven_prth_example_and_reasons():
    r = breakeven(current_price=7.93, offer_price=8.05, downside_price=5.83)
    assert round(r["loss"], 2) == 2.10 and round(r["gain"], 2) == 0.12
    assert round(r["p_min_gross"] * 100, 1) == 94.6
    assert r["p_min_net"] > r["p_min_gross"]          # impozitul pe câștig ridică pragul
    for reason in ("missing_data", "invalid_data", "no_gain", "no_loss"):
        assert reason in NA_REASONS
    assert breakeven(None, None, None)["status"] == "na"   # nu ridică excepții
