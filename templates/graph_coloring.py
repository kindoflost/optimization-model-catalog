"""Graph coloring with CP-SAT: give every node a color (time slot, frequency,
room, register) so no two conflicting nodes share one, using as few colors as
possible. Optional limit on colors, fixed colors, elastic mode (fewest clashes
with a fixed number of colors). solve(data) -> contract dict (_highs.result)."""
from ortools.sat.python import cp_model
import _highs as H
from _timetable_common import whole, cp_params


def _greedy(nodes, adj):
    """DSATUR-style greedy: an upper bound on the colors needed."""
    col = {}
    while len(col) < len(nodes):
        v = max((n for n in nodes if n not in col),
                key=lambda n: (len({col[u] for u in adj[n] if u in col}), len(adj[n])))
        used = {col[u] for u in adj[v] if u in col}
        c = 0
        while c in used:
            c += 1
        col[v] = c
    return col


def _clique(nodes, adj):
    """Greedy clique: a lower bound on the colors needed."""
    best = []
    for s in nodes:
        cl = [s]
        for v in sorted(adj[s], key=lambda n: -len(adj[n])):
            if all(v in adj[u] for u in cl):
                cl.append(v)
        if len(cl) > len(best):
            best = cl
    return best


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    nodes = [str(n) for n in (data.get("nodes") or [])]
    edges_in = data.get("edges")
    if edges_in is None and data.get("conflicts"):
        edges_in = [[a, b] for a, lst in data["conflicts"].items() for b in lst]
    if edges_in is None:
        return H.result("error", warnings=["Need edges (pairs that may not share a color, e.g. exams with a common student) or conflicts {node: [nodes]}."])
    edges = set()
    for e in edges_in:
        if not isinstance(e, (list, tuple)) or len(e) != 2:
            missing.append("edge %r (must be a pair)" % (e,))
            continue
        a, b = str(e[0]), str(e[1])
        if a == b:
            missing.append("edge %s-%s joins a node to itself" % (a, b))
            continue
        edges.add(tuple(sorted((a, b))))
    named = sorted({v for e in edges for v in e})
    if not nodes:
        nodes = named
        assumptions.append({"text": "No node list: nodes = every node named in an edge.", "affects_answer": False})
    else:
        if len(set(nodes)) != len(nodes):
            missing.append("node names must be unique")
        extra = [v for v in named if v not in nodes]
        if extra:
            missing.append("edges name unknown nodes " + ", ".join(extra))
    labels = data.get("colors")
    K = data.get("max_colors")
    if K is not None:
        K = whole(K, "max_colors", missing, 1)
    if labels is not None:
        labels = [str(c) for c in labels]
        if K is None:
            K = len(labels)
            assumptions.append({"text": "Only the %d listed colors may be used." % K, "affects_answer": True})
    fixed_in = data.get("fixed") or {}
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if not nodes:
        return H.result("error", warnings=["No nodes."])
    adj = {v: set() for v in nodes}
    for a, b in edges:
        adj[a].add(b)
        adj[b].add(a)
    def cidx(c):
        if labels is not None and str(c) in labels:
            return labels.index(str(c))
        w = whole(c, "fixed color %r" % (c,), missing, 0)
        return w
    fixed = {}
    for v, c in fixed_in.items():
        if str(v) not in adj:
            missing.append("fixed node '%s' is not a node" % v)
            continue
        fixed[str(v)] = cidx(c)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    greedy = _greedy(nodes, adj)
    ub = max(greedy.values()) + 1
    clique = _clique(nodes, adj)
    lb = len(clique)
    elastic = bool(data.get("elastic", False))
    if K is None:
        if elastic:
            return H.result("error", warnings=["elastic needs max_colors (the number of slots/colors you have)."])
        Kmax = max([ub] + [c + 1 for c in fixed.values()])
    else:
        Kmax = K
        bad = [v for v, c in fixed.items() if c >= K]
        if bad:
            return H.result("error", warnings=["Fixed color outside the %d allowed for: %s" % (K, ", ".join(bad))])
        if lb > K and not elastic:
            return H.result("infeasible", warnings=["Nodes %s all clash with each other: they need %d colors, only %d allowed. Use elastic: true for fewest clashes." % (", ".join(clique), lb, K)], assumptions=assumptions)
    m = cp_model.CpModel()
    x = {(v, c): m.new_bool_var("x_%s_%d" % (v, c)) for v in nodes for c in range(Kmax)}
    for v in nodes:
        m.add_exactly_one(x[v, c] for c in range(Kmax))
    for v, c in fixed.items():
        m.add(x[v, c] == 1)
    clash = {}
    for a, b in edges:
        if elastic:
            clash[a, b] = m.new_bool_var("clash_%s_%s" % (a, b))
            for c in range(Kmax):
                m.add_bool_or([x[a, c].Not(), x[b, c].Not(), clash[a, b]])
        else:
            for c in range(Kmax):
                m.add_at_most_one([x[a, c], x[b, c]])
    if elastic:
        m.minimize(sum(clash.values()))
    else:
        used = [m.new_bool_var("used_%d" % c) for c in range(Kmax)]
        for v in nodes:
            for c in range(Kmax):
                m.add_implication(x[v, c], used[c])
        if not fixed:
            for c in range(Kmax - 1):
                m.add(used[c] >= used[c + 1])   # symmetry: use colors in order
        m.add(sum(used) >= lb)
        for v, c in greedy.items():         # greedy coloring as a start
            if c < Kmax and not fixed:
                m.add_hint(x[v, c], 1)
        m.minimize(sum(used))
    s = cp_model.CpSolver()
    cp_params(s, opts)
    st = s.solve(m)
    if st == cp_model.INFEASIBLE:
        return H.result("infeasible", warnings=warnings + ["No coloring with %d colors respects the fixed colors and conflicts. Use elastic: true." % Kmax], assumptions=assumptions)
    if st == cp_model.MODEL_INVALID:
        return H.result("error", warnings=["Model invalid: " + m.validate()], assumptions=assumptions)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return H.result("time_limit", warnings=warnings + ["Time limit reached with no coloring found (greedy needs %d colors)." % ub], assumptions=assumptions)
    status = "optimal" if st == cp_model.OPTIMAL else "time_limit"
    col = {v: next(c for c in range(Kmax) if s.value(x[v, c])) for v in nodes}
    name = (lambda c: labels[c]) if labels is not None else (lambda c: c + 1)
    groups = {}
    for v in nodes:
        groups.setdefault(name(col[v]), []).append(v)
    sol = {"color": {v: name(col[v]) for v in nodes}, "groups": groups,
           "colors_used": len(groups), "lower_bound_clique": clique, "greedy_colors": ub}
    if elastic:
        bad = [list(e) for e in edges if s.value(clash[e])]
        sol["clashes"] = bad
        obj = len(bad)
        if bad:
            warnings.append("Elastic: %d conflicting pairs share a color: %s" % (len(bad), "; ".join("-".join(e) for e in bad)))
    else:
        obj = len(groups)
    if status == "time_limit":
        warnings.append("Time limit reached: valid coloring, not proven minimal (bound %d)." % int(round(s.best_objective_bound)))
    return H.result(status, obj, sol, [], {}, warnings, assumptions)
