"""Dual-sign convention and plain-language sensitivity report.

Convention: a shadow price is the change in the objective per +1 unit of the
constraint's right-hand side as written (variables left, constant right).
Every number checked here is re-derived by re-solving, not taken on trust."""
import copy, importlib.util, json, pathlib, re, sys
import pytest

TPLDIR = pathlib.Path(__file__).resolve().parents[1] / "templates"
ROOT = pathlib.Path(__file__).resolve().parents[1] / "plugin" / "skills" / "optimization-model-catalog"
sys.path.insert(0, str(TPLDIR))
import _highs as H          # noqa: E402
import _sensitivity as S    # noqa: E402

OLD_KEYS = {"status", "objective", "solution", "binding", "duals", "warnings", "assumptions"}
LP_CASES = ["arbitrage-dutch-book", "assignment", "blending", "cash-flow-matching", "max-flow",
            "min-cost-flow", "multi-commodity-flow", "multi-period-production", "payoff-replication",
            "product-mix", "shortest-path", "transportation"]


def load(model_id):
    path = TPLDIR / f"{model_id.replace('-', '_')}.py"
    spec = importlib.util.spec_from_file_location(model_id, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def case(model_id):
    return json.loads((ROOT / "tests" / f"{model_id}.json").read_text())


def run(model_id, data, **opts):
    d = copy.deepcopy(data)
    if opts:
        d["options"] = dict(d.get("options") or {}, **opts)
    return load(model_id).solve(d)


def entry(out, name):
    return next(r for r in out["sensitivity"] if r.get("constraint") == name)


def sentence_amount(s):
    return float(re.search(r"(?:by|add) \$?([\d,]+(?:\.\d+)?)", s).group(1).replace(",", ""))


def resolve_shift(m, name, delta):
    """Shift constraint `name`'s right-hand side (as written) by delta on the
    solved model, re-solve, return the objective change (None if infeasible)."""
    h, i, s = m.h, m.cons[name].index, m.sign[name]
    lp = h.getLp()
    lo, up = lp.row_lower_[i], lp.row_upper_[i]
    base = m.objective()
    h.changeRowBounds(i, lo + s * delta if lo > -H.INF else lo, up + s * delta if up < H.INF else up)
    h.run()
    ok = h.modelStatusToString(h.getModelStatus()) == "Optimal"
    new = h.getInfo().objective_function_value
    h.changeRowBounds(i, lo, up)
    h.run()
    return (new - base) if ok else None


# ---------- Wyndor (Hillier & Lieberman) product mix -------------------------
WYNDOR = case("product-mix")["data"]


def test_wyndor_shadow_prices_by_resolve():
    out = run("product-mix", WYNDOR, sensitivity=True, units="$")
    assert out["objective"] == pytest.approx(36.0)
    for res, price, lo, hi in [("Plant 2", 1.5, 6.0, 18.0), ("Plant 3", 1.0, 12.0, 24.0)]:
        e = entry(out, f"capacity[{res}]")
        assert e["shadow_price"] == pytest.approx(price)
        assert (e["valid_from"], e["valid_to"]) == pytest.approx((lo, hi))
        assert sentence_amount(e["sentence"]) == pytest.approx(price, abs=0.005)
        assert "raise profit" in e["sentence"]
        # independent re-solve from data: +1 unit of the resource
        d = copy.deepcopy(WYNDOR)
        r = next(x for x in d["resources"] if x["name"] == res)
        cur = r["available"]
        r["available"] = cur + 1
        assert run("product-mix", d)["objective"] - 36.0 == pytest.approx(price)
        # linear up to the end of the range, a different rate beyond it
        r["available"] = hi
        assert run("product-mix", d)["objective"] - 36.0 == pytest.approx(price * (hi - cur))
        r["available"] = hi + 1
        assert run("product-mix", d)["objective"] - 36.0 != pytest.approx(price * (hi + 1 - cur))
        r["available"] = lo
        assert run("product-mix", d)["objective"] - 36.0 == pytest.approx(price * (lo - cur))
    assert out["duals"]["capacity[Plant 1]"] == pytest.approx(0.0)
    assert all(r.get("constraint") != "capacity[Plant 1]" for r in out["sensitivity"])


def test_wyndor_reduced_cost_by_resolve():
    d = copy.deepcopy(WYNDOR)
    d["products"].append({"name": "Gadget", "profit": 0.5})
    d["usage"]["Plant 1"]["Gadget"] = 1
    d["usage"]["Plant 3"]["Gadget"] = 1
    out = run("product-mix", d, sensitivity=True, units="$")
    v = next(r for r in out["sensitivity"] if r.get("variable") == "make[Gadget]")
    need = v["reduced_cost"]
    assert need == pytest.approx(0.5)  # Plant 3 is worth 1.0 per unit, Gadget earns 0.5
    assert sentence_amount(v["sentence"]) == pytest.approx(need, abs=0.005)
    for bump, made in [(need - 0.05, False), (need + 0.05, True)]:
        d2 = copy.deepcopy(d)
        d2["products"][-1]["profit"] = 0.5 + bump
        got = run("product-mix", d2)["solution"]["make"].get("Gadget", 0.0)
        assert (got > 1e-6) == made


# ---------- data-level finite differences: transportation, blending ---------
def test_transportation_by_data_resolve():
    base = case("transportation")["data"]
    out = run("transportation", base, sensitivity=True)
    for store in base["destinations"]:
        e = entry(out, f"demand[{store}]")
        assert e["shadow_price"] > 0          # more demand costs more
        d = copy.deepcopy(base)
        step = -1.0 if (e["valid_to"] is not None and e["valid_to"] <= e["rhs"] + 1e-9) else 1.0
        d["destinations"][store] += step
        dobj = run("transportation", d)["objective"] - out["objective"]
        assert dobj / step == pytest.approx(e["shadow_price"])
        assert sentence_amount(e["sentence"]) == pytest.approx(abs(dobj), abs=0.005)
        assert ("One unit less" in e["sentence"]) == (step < 0)


def test_blending_by_data_resolve():
    base = case("blending")["data"]
    out = run("blending", base, sensitivity=True)
    rows = [r for r in out["sensitivity"] if r["kind"] == "constraint"]
    checked = 0
    for e in rows:
        name = e["constraint"]
        if name == "batch size":
            continue  # batch size also rescales every % limit; checked row-level below
        kind, nut = name.split(" ", 1)
        d = copy.deepcopy(base)
        d["specs"][nut][kind] += 0.01
        out2 = run("blending", d, sensitivity=True)
        drhs = entry(out2, name)["rhs"] - e["rhs"]
        assert (out2["objective"] - out["objective"]) / drhs == pytest.approx(e["shadow_price"], rel=1e-4)
        checked += 1
    assert checked >= 2
    load("blending").solve(copy.deepcopy(base))
    m = H._tls.model
    for e in rows:
        assert resolve_shift(m, e["constraint"], 1e-3) / 1e-3 == pytest.approx(e["shadow_price"], rel=1e-4)


# ---------- every LP test instance: sentence numbers vs re-solve -------------
@pytest.mark.parametrize("model_id", LP_CASES)
def test_every_lp_sentence_matches_resolve(model_id):
    out = run(model_id, case(model_id)["data"], sensitivity=True)
    m = H._tls.model
    assert isinstance(out["sensitivity"], list)
    for e in out["sensitivity"]:
        if e["kind"] != "constraint":
            continue
        name, d, rhs = e["constraint"], e["shadow_price"], e["rhs"]
        assert out["duals"][name] == pytest.approx(d)
        a, b = e["valid_from"], e["valid_to"]
        # move 90% of the way toward each finite end (at most 1 unit): rate must hold
        for end, sgn in ((b, 1.0), (a, -1.0)):
            room = 1.0 if end is None else abs(end - rhs)
            step = sgn * min(1.0, 0.9 * room)
            if abs(step) < 1e-9:
                continue
            dobj = resolve_shift(m, name, step)
            assert dobj is not None and dobj / step == pytest.approx(d, rel=1e-6, abs=1e-6), (name, step)
        if "breakpoint" not in e["sentence"]:
            assert sentence_amount(e["sentence"]) == pytest.approx(abs(d), abs=0.005 + 1e-4 * abs(d))


# ---------- dual-sign hook on rows highspy stores negated ---------------------
@pytest.mark.parametrize("sense", ["min", "max"])
@pytest.mark.parametrize("build,flipped", [
    (lambda x, y, z: x + 5 <= y + z, True),
    (lambda x, y, z: x <= y + z - 1, True),
    (lambda x, y, z: x + 3 == y + z, True),
    (lambda x, y, z: 2 * x + y <= 9, False),
])
def test_dual_sign_matches_written_rhs(build, flipped, sense):
    m = H.Model()
    x, y, z = m.var("x", ub=10), m.var("y", ub=4), m.var("z", ub=3)
    m.con("t", build(x, y, z))
    obj = (2 * x - y - 0.5 * z) if sense == "max" else (-2 * x + y + 0.5 * z)
    assert m.solve(obj, sense) == "optimal"
    assert (m.sign["t"] < 0) == flipped
    _, duals = m.binding_and_duals()
    fd = resolve_shift(m, "t", 1e-3) / 1e-3
    assert duals["t"] == pytest.approx(fd, abs=1e-6)
    assert abs(duals["t"]) > 0.1


# ---------- MIP and backward compatibility -----------------------------------
def test_mip_has_no_shadow_prices():
    out = run("knapsack", case("knapsack")["data"], sensitivity=True)
    assert out["duals"] == {}
    assert out["sensitivity"] == []
    assert S.MIP_NOTE in out["warnings"]


@pytest.mark.parametrize("path", sorted((ROOT / "tests").glob("*.json")), ids=lambda p: p.stem)
def test_default_output_unchanged(path):
    spec = json.loads(path.read_text())
    out = load(spec["model"]).solve(copy.deepcopy(spec["data"]))
    assert set(out) == OLD_KEYS
