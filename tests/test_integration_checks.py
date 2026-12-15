"""1.6 integration: templates attach infeasibility explanation and formulation check."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "plugin", "skills", "optimization-model-catalog", "templates"))
import transportation, product_mix, knapsack

TR = {"sources": {"P1": 30, "P2": 20}, "destinations": {"S1": 25, "S2": 35},
      "cost": {"P1": {"S1": 4, "S2": 6}, "P2": {"S1": 5, "S2": 3}}}


def test_infeasible_transportation_is_explained():
    r = transportation.solve(TR)
    assert r["status"] == "infeasible"
    inf = r["infeasibility"]
    assert inf["conflict_rows"] and inf["explanation"]
    assert "formulation_check" in r


def test_explain_can_be_turned_off():
    r = transportation.solve(dict(TR, options={"explain": False}))
    assert r["status"] == "infeasible" and "infeasibility" not in r


def test_check_option_on_success_and_no_stale_model():
    ok = dict(TR, sources={"P1": 40, "P2": 30}, options={"check": True})
    transportation.solve(TR)            # infeasible first
    r = transportation.solve(ok)
    assert r["status"] == "optimal"
    assert "infeasibility" not in r and isinstance(r["formulation_check"], list)
