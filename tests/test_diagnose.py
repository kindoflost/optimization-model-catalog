"""Tests for templates/_diagnose.py (formulation_check, explain_infeasible)."""
import pathlib, sys
import highspy, pytest

TPL = pathlib.Path(__file__).resolve().parents[1] / "plugin" / "skills" / "optimization-model-catalog" / "templates"
sys.path.insert(0, str(TPL))
import _diagnose as D  # noqa: E402
import _highs as H     # noqa: E402

INT = highspy.HighsVarType.kInteger


def new():
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    return h


def two_row_lp():
    h = new()
    x = h.addVariable(lb=0, name="x"); y = h.addVariable(lb=0, name="y")
    h.addConstr(x + y <= 1, name="cap"); h.addConstr(x >= 2, name="need")
    return h


def names(res, key):
    return sorted(r["name"] for r in res[key])


def test_infeasible_lp_two_rows():
    h = two_row_lp()
    res = D.explain_infeasible(h)
    assert res["status"] == "infeasible" and res["irreducible"]
    assert names(res, "conflict_rows") == ["cap", "need"]
    assert names(res, "conflict_bounds") == ["y"]          # y >= 0 is part of the conflict
    assert "iis_strategy=6" in res["method"]
    text = " ".join(res["explanation"])
    assert "at most 1" in text and "at least 2" in text
    assert "from 1 to 2" in text and "from 2 to 1" in text
    # original model untouched: still not solved, IIS option still default
    assert h.getModelStatus() == highspy.HighsModelStatus.kNotset
    assert h.getOptionValue("iis_strategy")[1] == 0


def test_own_deletion_filter_matches_highs_on_lp():
    h = two_row_lp()
    v = D._View(h)
    rows, bounds, irr = D._own_filter(h, v, D.time.monotonic() + 10)
    assert sorted(v.rname[i] for i in rows) == ["cap", "need"]
    assert [(v.cname[j], s) for j, s in bounds] == [("y", "lower")]
    assert irr


def test_infeasible_binary_knapsack_must_picks():
    h = new()
    w = [4, 5, 6, 3]
    xs = [h.addVariable(lb=0, ub=1, name=f"pick{i}", type=INT) for i in range(4)]
    h.addConstr(highspy.qsum(w[i] * xs[i] for i in range(4)) <= 10, name="capacity")
    h.addConstr(xs[1] >= 1, name="must1"); h.addConstr(xs[2] >= 1, name="must2")
    res = D.explain_infeasible(h)
    assert res["status"] == "infeasible"
    assert names(res, "conflict_rows") == ["capacity", "must1", "must2"]
    assert "LP relaxation" in res["method"]
    assert any("from 10 to 11" in s for s in res["explanation"])


def test_infeasible_only_because_of_integrality():
    h = new()
    x = h.addVariable(lb=0, ub=5, name="x", type=INT); y = h.addVariable(lb=0, ub=5, name="y")
    h.addConstr(2 * x == 1, name="half"); h.addConstr(x + y <= 4, name="other")
    res = D.explain_infeasible(h)
    assert names(res, "conflict_rows") == ["half"]
    assert res["conflict_bounds"] == []
    assert "deletion filter" in res["method"]
    assert any("fractional values for 'x'" in s for s in res["explanation"])


def test_feasible_model_reports_feasible():
    h = new()
    x = h.addVariable(lb=0, ub=3, name="x"); h.addConstr(x <= 2, name="r")
    res = D.explain_infeasible(h)
    assert res["status"] == "feasible" and res["conflict_rows"] == []


def test_formulation_check_bigm_and_range():
    h = new()
    x = h.addVariable(lb=0, ub=10, name="x")
    z = h.addVariable(lb=0, ub=1, name="z", type=INT)
    h.addConstr(x - 1e8 * z <= 0, name="link")
    h.addConstr(0.5 * x + z >= 1, name="other")
    h.changeColCost(0, 1.0)
    h.run()
    assert h.modelStatusToString(h.getModelStatus()) == "Optimal"     # feasible model
    out = D.formulation_check(h)
    bigm = [o for o in out if "big-M" in o["text"] and o["where"] == "link"]
    rng = [o for o in out if "ratio" in o["text"]]
    assert bigm and bigm[0]["severity"] == "warning"
    assert rng and rng[0]["severity"] == "warning"
    assert not [o for o in out if o["severity"] == "error"]


def test_formulation_check_empty_rows():
    h = new()
    x = h.addVariable(lb=0, ub=1, name="x")
    h.addConstr(x <= 1, name="ok")
    h.addRow(-highspy.kHighsInf, 5.0, 0, [], [])    # empty, harmless
    h.addRow(2.0, highspy.kHighsInf, 0, [], [])     # empty, impossible: 0 >= 2
    out = D.formulation_check(h)
    errs = [o for o in out if o["severity"] == "error"]
    warns = [o for o in out if o["severity"] == "warning"]
    assert any("no variables" in o["text"] and o["where"] == "row2" for o in errs)
    assert any("no variables" in o["text"] and o["where"] == "row1" for o in warns)


def test_formulation_check_other_flags():
    h = new()
    w = h.addVariable(lb=-highspy.kHighsInf, name="w")             # free, improving, unconstrained
    u = h.addVariable(lb=0, ub=2.5, name="u", type=INT)
    a = h.addVariable(lb=3, ub=1, name="a")
    x = h.addVariable(lb=0, ub=4, name="x")
    h.addConstr(x + u <= 8, name="r1"); h.addConstr(2 * x + 2 * u >= 20, name="r2")
    h.changeColCost(0, 1.0)
    out = D.formulation_check(h)
    by = {(o["where"], o["severity"]) for o in out}
    assert ("w", "error") in by           # unbounded
    assert ("u", "warning") in by         # fractional integer bounds
    assert ("a", "error") in by           # lb > ub
    assert ("r2", "error") in by          # parallel rows that contradict (x+u<=8 vs x+u>=10)


def test_accepts_catalog_model():
    m = H.Model()
    x = m.var("x"); m.con("cap", x <= 1); m.con("need", x >= 2)
    res = D.explain_infeasible(m)
    assert names(res, "conflict_rows") == ["cap", "need"]


def test_transportation_template_infeasible(monkeypatch):
    """Real catalog template: supply < demand, elastic off -> infeasible; explain the captured model."""
    import importlib
    tr = importlib.import_module("transportation")
    captured = []
    Base = H.Model

    class Capture(Base):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            captured.append(self)

    monkeypatch.setattr(H, "Model", Capture)
    data = {"sources": {"A": 30, "B": 20},
            "destinations": {"X": 25, "Y": 25, "Z": 10},
            "cost": {"A": {"X": 1, "Y": 2, "Z": 3}, "B": {"X": 2, "Y": 1, "Z": 2}}}
    out = tr.solve(data)
    assert out["status"] == "infeasible" and captured
    res = D.explain_infeasible(captured[0], names={"supply[A]": "supply at A"})
    rows = names(res, "conflict_rows")
    assert rows == ["demand[X]", "demand[Y]", "demand[Z]", "supply[A]", "supply[B]"]
    assert any("'supply at A' allows" in s for s in res["explanation"])
