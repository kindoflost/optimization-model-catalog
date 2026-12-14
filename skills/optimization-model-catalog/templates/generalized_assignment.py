"""Generalized assignment MILP: give each job to one agent; each agent has a
capacity and each job uses some of it (size may depend on the agent); minimise
cost or maximise profit. solve(data) -> contract dict (see _highs.py)."""
import _highs as H


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    agents = data.get("agents") or []
    jobs = [j.get("name") if isinstance(j, dict) else j for j in (data.get("jobs") or [])]
    val = data.get("cost") if data.get("cost") is not None else data.get("profit")
    size = data.get("size")
    if not agents or not jobs or not val:
        return H.result("error", warnings=["Need agents (name, capacity), jobs, cost[agent][job] (or profit[agent][job]) and size (per job, or size[agent][job])."])
    if size is None or size == {}:
        return H.result("error", warnings=["Missing input: size (how much of an agent's capacity each job uses; per job or per agent and job)."])
    sense = str(data.get("sense") or "").lower()
    if not sense:
        sense = "max" if data.get("cost") is None else "min"
        assumptions.append({"text": "Objective: %s total %s." % ("maximise" if sense == "max" else "minimise", "profit" if sense == "max" else "cost"), "affects_answer": True})
    sense = "max" if sense.startswith("max") else "min"
    CAP = {}
    for a in agents:
        n = a.get("name")
        c = _num(a.get("capacity"))
        if c in (None, "bad"):
            missing.append("capacity of agent '%s'" % n)
        CAP[n] = c
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(CAP) != len(agents) or len(set(jobs)) != len(jobs):
        return H.result("error", warnings=["Agent and job names must be unique."])
    per_agent = all(isinstance(size.get(a), dict) for a in CAP if a in size) and any(a in size for a in CAP)
    A, SZ, bad, n_forbid = {}, {}, [], 0
    for a in CAP:
        row = val.get(a) or {}
        for j in jobs:
            v = _num(row.get(j))
            if v == "bad":
                bad.append("value[%s][%s]" % (a, j))
                continue
            if v is None:
                n_forbid += 1
                continue
            s = _num((size.get(a) or {}).get(j) if per_agent else size.get(j))
            if s in (None, "bad"):
                missing.append("size of job '%s' for agent '%s'" % (j, a) if per_agent else "size of job '%s'" % j)
                continue
            A[a, j], SZ[a, j] = v, s
    if bad:
        return H.result("error", warnings=["Not a number: " + ", ".join(bad)])
    if missing:
        return H.result("error", warnings=["Missing input: " + "; ".join(sorted(set(missing)))])
    if n_forbid:
        assumptions.append({"text": "%d agent-job pairs have no value: treated as NOT allowed." % n_forbid, "affects_answer": True})
    assign_all = data.get("assign_all")
    if assign_all is None:
        assign_all = True
        assumptions.append({"text": "assign_all not given: EVERY job must go to some agent. Set assign_all: false to let the plan skip jobs that don't pay or don't fit.", "affects_answer": True})
    assign_all = bool(assign_all)
    elastic = bool(data.get("elastic", False))
    if assign_all and not elastic:
        dead = [j for j in jobs if not any((a, j) in A and SZ[a, j] <= CAP[a] for a in CAP)]
        if dead:
            return H.result("error", warnings=["No allowed agent can take job(s): " + ", ".join(map(str, dead)) + " (no value, or size above capacity). Fix the data, set assign_all: false, or elastic: true."])
        if not per_agent and sum(size.get(j, 0) or 0 for j in jobs) > sum(CAP.values()) + 1e-9:
            warnings.append("Total job size exceeds total capacity: infeasible unless assign_all is false or elastic is true.")
    pen = None
    if elastic and assign_all:
        pen = _num(data.get("penalty"))
        if pen in (None, "bad"):
            pen = 1000.0 * max([abs(v) for v in A.values()] + [1.0])
            assumptions.append({"text": "Elastic: each job left unassigned costs %g (1000 x largest value)." % pen, "affects_answer": True})
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {k: m.var("x[%s -> %s]" % (k[1], k[0]), binary=True) for k in A}
    sgn = 1.0 if sense == "min" else -1.0
    obj = H.qsum(A[k] * x[k] for k in A)
    un = {}
    for j in jobs:
        terms = [x[a, j] for a in CAP if (a, j) in A]
        e = H.qsum(terms) if terms else 0
        if assign_all:
            if elastic:
                un[j] = m.var("unassigned[%s]" % j, binary=True)
                e = e + un[j]
                obj = obj + sgn * pen * un[j]
            if isinstance(e, int):
                return H.result("error", warnings=["Job '%s' has no allowed agent." % j])
            m.con("job[%s]" % j, e == 1)
        elif terms:
            m.con("job[%s]" % j, e <= 1)
    for a in CAP:
        terms = [SZ[a, j] * x[a, j] for j in jobs if (a, j) in A]
        if terms:
            m.con("capacity[%s]" % a, H.qsum(terms) <= CAP[a])
    status = m.solve(obj, sense)
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    if abs(m.objective()) == float("inf"):
        return H.result("time_limit", warnings=warnings + ["Time limit reached before any plan was found; raise time_limit or shrink the problem."], assumptions=assumptions)
    give = {j: a for (a, j) in A if m.value(x[a, j]) > 0.5}
    sol = {"assign": give,
           "load": {a: sum(SZ[a, j] for j, b in give.items() if b == a) for a in CAP},
           "unassigned": [j for j in jobs if j not in give]}
    if sol["unassigned"] and assign_all:
        warnings.append("Elastic: could not place " + ", ".join(map(str, sol["unassigned"])) + ".")
    if status == "time_limit":
        warnings.append("Time limit reached: best plan found, not proven optimal.")
    binding = [b for b in m.binding_and_duals()[0] if b.startswith("capacity")]
    return H.result(status, sum(A[a, j] for j, a in give.items()), sol, binding, {}, warnings, assumptions, model=m, options=opts)
