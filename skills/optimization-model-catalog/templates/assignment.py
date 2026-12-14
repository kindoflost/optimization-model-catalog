"""Linear assignment LP (one-to-one matching of workers to tasks; rectangular
allowed; missing pairs forbidden). Totally unimodular: the LP optimum is whole,
so duals are valid. solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def solve(data):
    warnings, assumptions = [], []
    opts = data.get("options", {}) or {}
    Wk = [w.get("name") if isinstance(w, dict) else w for w in (data.get("workers") or [])]
    Tk = [t.get("name") if isinstance(t, dict) else t for t in (data.get("tasks") or [])]
    cost = data.get("cost") or {}
    if not Wk or not Tk or not cost:
        return H.result("error", warnings=["Need workers, tasks and cost[worker][task] (a missing pair = not allowed)."])
    if len(set(Wk)) != len(Wk) or len(set(Tk)) != len(Tk):
        return H.result("error", warnings=["Worker and task names must be unique."])
    sense = str(data.get("sense") or "").lower()
    if sense in ("", "none"):
        sense = "min"
        assumptions.append({"text": "sense not given: minimising total cost (say 'max' if the numbers are profits or scores).", "affects_answer": True})
    sense = "max" if sense.startswith("max") else "min"
    A, bad, n_forbid = {}, [], 0
    for w in Wk:
        row = cost.get(w) or {}
        for t in Tk:
            v = _num(row.get(t))
            if v == "bad":
                bad.append("cost[%s][%s]" % (w, t))
            elif v is None:
                n_forbid += 1
            else:
                A[w, t] = v
    if bad:
        return H.result("error", warnings=["Cost is not a number: " + ", ".join(bad)])
    if n_forbid:
        assumptions.append({"text": "%d worker-task pairs have no value: treated as NOT allowed." % n_forbid, "affects_answer": True})
    nW, nT = len(Wk), len(Tk)
    if nW > nT:
        assumptions.append({"text": "More workers (%d) than tasks (%d): every task gets one worker, %d worker(s) stay free." % (nW, nT, nW - nT), "affects_answer": True})
    elif nT > nW:
        assumptions.append({"text": "More tasks (%d) than workers (%d): every worker gets one task, %d task(s) stay undone." % (nT, nW, nT - nW), "affects_answer": True})
    must_w = nW <= nT   # every worker must be assigned
    must_t = nT <= nW   # every task must be covered
    elastic = bool(data.get("elastic", False))
    if not elastic:
        dead = ([w for w in Wk if must_w and not any((w, t) in A for t in Tk)] +
                [t for t in Tk if must_t and not any((w, t) in A for w in Wk)])
        if dead:
            return H.result("error", warnings=["No allowed pair at all for: " + ", ".join(map(str, dead)) + ". Add values or set elastic: true."])
    pen = None
    if elastic:
        pen = _num(data.get("penalty"))
        if pen in (None, "bad"):
            pen = 1000.0 * max([abs(v) for v in A.values()] + [1.0])
            assumptions.append({"text": "Elastic: each required worker/task left unassigned costs %g (1000 x largest value)." % pen, "affects_answer": True})
    m = H.Model(opts.get("time_limit", 30))
    x = {k: m.var("x[%s -> %s]" % k, ub=1.0) for k in A}
    sgn = 1.0 if sense == "min" else -1.0
    obj = H.qsum(A[k] * x[k] for k in A)
    slack = {}
    for w in Wk:
        e = H.qsum(x[w, t] for t in Tk if (w, t) in A) if any((w, t) in A for t in Tk) else 0
        if must_w:
            if elastic:
                slack["worker " + str(w)] = s = m.var("free[%s]" % w, ub=1.0, slack=True)
                e = e + s
                obj = obj + sgn * pen * s
            m.con("worker[%s]" % w, e == 1)
        elif not isinstance(e, int):
            m.con("worker[%s]" % w, e <= 1)
    for t in Tk:
        e = H.qsum(x[w, t] for w in Wk if (w, t) in A) if any((w, t) in A for w in Wk) else 0
        if must_t:
            if elastic:
                slack["task " + str(t)] = s = m.var("open[%s]" % t, ub=1.0, slack=True)
                e = e + s
                obj = obj + sgn * pen * s
            m.con("task[%s]" % t, e == 1)
        elif not isinstance(e, int):
            m.con("task[%s]" % t, e <= 1)
    status = m.solve(obj, sense)
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    pairs = {w: t for (w, t) in A if m.value(x[w, t]) > 0.5}
    if any(0.01 < m.value(v) < 0.99 for v in x.values()):
        warnings.append("Solver returned a fractional point (tie); rounded pairs shown.")
    sol = {"pairs": pairs, "value": {"%s -> %s" % (w, t): A[w, t] for w, t in pairs.items()},
           "unassigned_workers": [w for w in Wk if w not in pairs],
           "uncovered_tasks": [t for t in Tk if t not in pairs.values()]}
    if elastic:
        forced = [k for k, s in slack.items() if m.value(s) > 0.5]
        if forced:
            warnings.append("Elastic: could not assign " + ", ".join(forced) + ".")
    binding, duals = m.binding_and_duals()
    binding = [b for b in binding if b.startswith(("worker", "task"))]
    duals = {k: v for k, v in duals.items() if k.startswith(("worker", "task"))}
    return H.result(status, sum(A[w, t] for w, t in pairs.items()), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label=("cost" if sense == "min" else "value"))
