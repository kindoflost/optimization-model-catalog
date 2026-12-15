"""Least-cost blending / diet / feed formulation LP.
Choose amounts of ingredients for one batch at minimum cost so that the blend
meets nutrient minimums/maximums and per-ingredient inclusion limits.
solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _f(v, what, missing, default=None):
    if v is None or v == "":
        if default is None:
            missing.append(what)
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        missing.append(what + " (not a number: %r)" % (v,))
        return default


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    ings = data.get("ingredients") or []
    specs = data.get("specs") or {}
    if not ings:
        return H.result("error", warnings=["Need at least one ingredient."])
    batch = _f(data.get("batch_size"), "batch_size", missing)
    elastic = bool(data.get("elastic", False))
    I = {}
    for g in ings:
        n = g.get("name")
        cost = _f(g.get("cost"), "cost of '%s'" % n, missing)
        lo = _f(g.get("min_pct", 0), "min_pct of '%s'" % n, missing, 0.0)
        hi = g.get("max_pct")
        hi = 100.0 if hi in (None, "") else _f(hi, "max_pct of '%s'" % n, missing)
        av = g.get("available")
        av = None if av in (None, "") else _f(av, "available of '%s'" % n, missing)
        nut = {k: _f(v, "content %s of '%s'" % (k, n), missing) for k, v in (g.get("nutrients") or {}).items()}
        I[n] = dict(cost=cost, lo=lo, hi=hi, av=av, nut=nut)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if batch <= 0:
        return H.result("error", warnings=["batch_size must be positive."])
    if len(I) != len(ings):
        return H.result("error", warnings=["Ingredient names must be unique."])
    for n, g in I.items():
        if g["cost"] < 0:
            warnings.append("Ingredient '%s' has negative cost." % n)
        if g["lo"] > g["hi"]:
            return H.result("infeasible", warnings=["Ingredient '%s' has min_pct above max_pct." % n])
        if any(v < 0 for v in g["nut"].values()):
            warnings.append("Ingredient '%s' has a negative nutrient content." % n)
    assumptions.append({"text": "Inclusion limits are percent of the batch weight; nutrient contents and specs share one unit (for example percent of dry matter or units per kg); cost is per unit of batch weight.", "affects_answer": False})
    if sum(g["lo"] for g in I.values()) > 100 + 1e-9:
        warnings.append("Ingredient minimums add to more than 100%% of the batch.")
    if sum(g["hi"] for g in I.values()) < 100 - 1e-9:
        warnings.append("Ingredient maximums add to less than 100%% of the batch.")
    for k, s in specs.items():
        lo = _f(s.get("min"), "", [], None)
        hi = _f(s.get("max"), "", [], None)
        if not any(k in g["nut"] for g in I.values()):
            warnings.append("Spec '%s' names a nutrient no ingredient lists; it is treated as 0 everywhere." % k)
        if lo is not None and hi is not None and lo > hi:
            return H.result("infeasible", warnings=warnings + ["Spec '%s' has min above max." % k])
        mx = max([g["nut"].get(k, 0.0) for g in I.values()])
        if lo is not None and mx < lo - 1e-9:
            warnings.append("No ingredient reaches %s >= %g, so the minimum can never be met." % (k, lo))
    undeclared = [(n, k) for n, g in I.items() for k in specs if k not in g["nut"]]
    if undeclared:
        assumptions.append({"text": "Nutrient content left blank for %d ingredient/nutrient pairs was taken as 0." % len(undeclared), "affects_answer": True})

    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {n: m.var("use[%s]" % n, lb=g["lo"] / 100.0 * batch,
                  ub=min(g["hi"] / 100.0 * batch, g["av"] if g["av"] is not None else H.INF)) for n, g in I.items()}
    for n, g in I.items():
        if g["av"] is not None and g["av"] < g["lo"] / 100.0 * batch - 1e-9:
            return H.result("infeasible", warnings=warnings + ["Ingredient '%s': only %g available but its minimum needs %g." % (n, g["av"], g["lo"] / 100.0 * batch)])
    obj = H.qsum(g["cost"] * x[n] for n, g in I.items())
    slack = {}
    pen = None
    if elastic:
        pen = _f(data.get("penalty"), "", [], None)
        if pen is None:
            pen = 1000.0 * max([abs(g["cost"]) for g in I.values()] + [1.0])
            assumptions.append({"text": "Elastic penalty set to %g per kg of batch for each point of spec shortfall or excess (1000 x highest ingredient cost)." % pen, "affects_answer": True})
    m.con("batch size", H.qsum(x.values()) == batch)
    for k, s in specs.items():
        lo = _f(s.get("min"), "", [], None)
        hi = _f(s.get("max"), "", [], None)
        tot = H.qsum(I[n]["nut"].get(k, 0.0) * x[n] for n in I)
        if lo is not None:
            e = tot
            if elastic:
                slack[k, "min"] = m.var("short[%s]" % k, slack=True)
                e = tot + batch * slack[k, "min"]
                obj = obj + pen * batch * slack[k, "min"]
            m.con("min %s" % k, e >= lo * batch)
        if hi is not None:
            e = tot
            if elastic:
                slack[k, "max"] = m.var("excess[%s]" % k, slack=True)
                e = tot - batch * slack[k, "max"]
                obj = obj + pen * batch * slack[k, "max"]
            m.con("max %s" % k, e <= hi * batch)
    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        if status == "infeasible":
            warnings.append("No blend satisfies all specs, inclusion limits and the batch size together; use elastic:true to see which specs fail by how much.")
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    sol = {"use": {n: m.value(x[n]) for n in I if H.nz(m.value(x[n]))}}
    sol["percent_of_batch"] = {n: 100.0 * v / batch for n, v in sol["use"].items()}
    sol["blend_analysis"] = {k: sum(I[n]["nut"].get(k, 0.0) * m.value(x[n]) for n in I) / batch for k in specs}
    sol["cost_per_unit"] = sum(I[n]["cost"] * m.value(x[n]) for n in I) / batch
    miss = {"%s %s" % (k, w): m.value(v) for (k, w), v in slack.items() if H.nz(m.value(v), 1e-7)}
    if miss:
        sol["spec_violation"] = miss
        warnings.append("No blend meets every spec; the answer violates: " + ", ".join("%s by %.4g" % kv for kv in miss.items()))
    binding, duals = m.binding_and_duals()
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
