"""Round-robin league schedule with CP-SAT: every pair of teams meets once
(or twice, home and away), nobody plays twice in a round, at most `courts`
games per round, unavailable rounds respected, optional home/away balance.
Objective: finish in as few rounds as possible.
solve(data) -> contract dict (_highs.result)."""
from itertools import combinations, permutations
from ortools.sat.python import cp_model
import _highs as H
from _timetable_common import whole, cp_params


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    teams = [str(t) for t in (data.get("teams") or [])]
    if len(teams) < 2:
        return H.result("error", warnings=["Need at least 2 teams (teams: [names])."])
    if len(set(teams)) != len(teams):
        missing.append("team names must be unique")
    n = len(teams)
    double = data.get("double")
    if double is None:
        double = False
        assumptions.append({"text": "Single round robin: each pair meets once.", "affects_answer": True})
    double = bool(double)
    pairs = list(permutations(teams, 2)) if double else list(combinations(teams, 2))
    G = len(pairs)
    courts = data.get("courts")
    if courts is None:
        courts = n // 2
        assumptions.append({"text": "No court/field limit given: up to %d games per round (everyone can play)." % courts, "affects_answer": True})
    else:
        courts = whole(courts, "courts (games that fit in one round)", missing, 1)
    R = data.get("rounds")
    if R is not None:
        R = whole(R, "rounds (most rounds available)", missing, 1)
    unav = {}
    for t, lst in (data.get("unavailable") or {}).items():
        if str(t) not in teams:
            missing.append("unavailable names unknown team '%s'" % t)
            continue
        unav[str(t)] = set()
        for r in lst:
            w = whole(r, "unavailable round for '%s'" % t, missing, 1)
            if w is not None:
                unav[str(t)].add(w)
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    per_team = (n - 1) * (2 if double else 1)
    eff = min(courts, n // 2)           # games that can really happen in one round
    lb = max(-(-G // eff), per_team)
    if R is None:
        R = G + max([len(v) for v in unav.values()] + [0])
        assumptions.append({"text": "No round limit given: search up to %d rounds and use as few as possible." % R, "affects_answer": False})
    for t, s in unav.items():
        free = R - len([r for r in s if r <= R])
        if free < per_team:
            return H.result("infeasible", warnings=["Team '%s' has only %d free rounds but plays %d games." % (t, free, per_team)], assumptions=assumptions)
    if -(-G // courts) > R:
        return H.result("infeasible", warnings=["%d games need at least %d rounds with %d courts; only %d rounds." % (G, -(-G // courts), courts, R)], assumptions=assumptions)
    home_bal = bool(data.get("balance_home_away", False))
    m = cp_model.CpModel()
    g = {}
    for p in pairs:
        for r in range(1, R + 1):
            if r in unav.get(p[0], ()) or r in unav.get(p[1], ()):
                continue
            g[p, r] = m.new_bool_var("g_%s_%s_%d" % (p[0], p[1], r))
    for p in pairs:
        lits = [g[p, r] for r in range(1, R + 1) if (p, r) in g]
        if not lits:
            return H.result("infeasible", warnings=["%s vs %s has no round where both are free." % p], assumptions=assumptions)
        m.add_exactly_one(lits)
    for r in range(1, R + 1):
        m.add(sum(g[p, r] for p in pairs if (p, r) in g) <= courts)
        for t in teams:
            m.add_at_most_one(g[p, r] for p in pairs if (p, r) in g and t in p)
    home = {}
    if home_bal and not double:
        for p in pairs:
            home[p] = m.new_bool_var("home_%s_%s" % p)   # 1 = first team at home
        lo, hi = (n - 1) // 2, -(-(n - 1) // 2)
        for t in teams:
            hc = sum(home[p] if p[0] == t else (1 - home[p]) for p in pairs if t in p)
            m.add(hc >= lo)
            m.add(hc <= hi)
        assumptions.append({"text": "Home games per team kept between %d and %d." % (lo, hi), "affects_answer": False})
    last = m.new_int_var(1, R, "last_round")
    for (p, r), v in g.items():
        m.add(last >= r).only_enforce_if(v)
    m.add(last >= lb)
    m.minimize(last)
    s = cp_model.CpSolver()
    cp_params(s, opts)
    st = s.solve(m)
    if st == cp_model.INFEASIBLE:
        return H.result("infeasible", warnings=["No schedule fits in %d rounds with these limits. Add rounds or courts, or relax unavailability." % R], assumptions=assumptions)
    if st == cp_model.MODEL_INVALID:
        return H.result("error", warnings=["Model invalid: " + m.validate()], assumptions=assumptions)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return H.result("time_limit", warnings=["Time limit reached with no schedule found."], assumptions=assumptions)
    status = "optimal" if st == cp_model.OPTIMAL else "time_limit"
    used = int(s.value(last))
    sched = {}
    for (p, r), v in g.items():
        if s.value(v):
            if home:
                game = [p[0], p[1]] if s.value(home[p]) else [p[1], p[0]]
            else:
                game = [p[0], p[1]]
            sched.setdefault(r, []).append(game)
    rounds = [{"round": r, "games": sorted(sched.get(r, [])),
               "bye": sorted(t for t in teams if not any(t in gm for gm in sched.get(r, [])))}
              for r in range(1, used + 1)]
    sol = {"rounds": rounds, "rounds_used": used, "lower_bound": lb,
           "note": "In each game the first team is at home." if (double or home) else "Home/away not assigned."}
    if status == "time_limit":
        warnings.append("Time limit reached: valid schedule, not proven shortest (bound %d rounds)." % int(round(s.best_objective_bound)))
    return H.result(status, used, sol, [], {}, warnings, assumptions)
