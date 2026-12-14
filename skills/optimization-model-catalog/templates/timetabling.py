"""Class / exam timetabling MILP: put every event (lesson, exam, meeting) in a
time slot and a room so that nobody (teacher, class, student group) is in two
places at once, rooms are big enough and unavailable slots are respected.
Objective: fewest slots used (exam period) or least total slot cost
(preferences). solve(data) -> contract dict (see _highs.py)."""
import _highs as H
from _timetable_common import num, whole


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    slots = [str(s) for s in (data.get("slots") or [])]
    ev_in = data.get("events") or []
    if not slots or not ev_in:
        return H.result("error", warnings=["Need slots (time periods, e.g. Mon-1) and events [{name, groups: [teachers/classes/students who attend], size, count}]."])
    if len(set(slots)) != len(slots):
        missing.append("slot names must be unique")
    rooms = {}
    for r in data.get("rooms") or []:
        n = str(r.get("name"))
        c = num(r.get("capacity"))
        if c is None:
            c = float("inf")
        elif c == "bad":
            missing.append("capacity of room '%s'" % n)
        rooms[n] = c
    if not rooms:
        assumptions.append({"text": "No rooms given: rooms are not limited (any number of events can share a slot if no one attends two).", "affects_answer": True})
    events = []   # (copy name, base name, groups, size)
    names = set()
    for e in ev_in:
        n = str(e.get("name"))
        if n in names:
            missing.append("event names must be unique ('%s')" % n)
        names.add(n)
        g = [str(x) for x in (e.get("groups") or [])]
        sz = num(e.get("size"))
        if rooms and any(c != float("inf") for c in rooms.values()):
            if sz in (None, "bad"):
                missing.append("size of event '%s' (needed to check room capacity)" % n)
        cnt = whole(e.get("count", 1), "count of event '%s'" % n, missing, 1)
        for k in range(cnt or 0):
            events.append(("%s#%d" % (n, k + 1) if (cnt or 1) > 1 else n, n, g, sz if sz not in (None, "bad") else 0))
        if not g:
            assumptions.append({"text": "Event '%s' has no groups: it clashes with nothing (copies still go in different slots)." % n, "affects_answer": True})
    unav = {str(k): set(map(str, v)) for k, v in (data.get("unavailable") or {}).items()}
    for k, v in unav.items():
        bad = [s for s in v if s not in slots]
        if bad:
            missing.append("unavailable['%s'] names unknown slots %s" % (k, bad))
    cost_in = data.get("slot_cost")
    obj_kind = str(data.get("objective") or "").lower()
    if not obj_kind:
        obj_kind = "min_cost" if cost_in else "min_slots"
        assumptions.append({"text": "Objective: %s." % ("least total slot cost" if obj_kind == "min_cost" else "use as few slots as possible (compact exam period)"), "affects_answer": True})
    if obj_kind not in ("min_slots", "min_cost", "feasible"):
        missing.append("objective must be min_slots, min_cost or feasible")
    C = {}
    if obj_kind == "min_cost":
        if not cost_in:
            missing.append("slot_cost ({slot: cost} or {event: {slot: cost}}) for objective min_cost")
        else:
            per_event = any(isinstance(v, dict) for v in cost_in.values())
            for cn, base, g, sz in events:
                for s in slots:
                    v = num((cost_in.get(base) or {}).get(s) if per_event else cost_in.get(s))
                    if v == "bad":
                        missing.append("slot_cost for %s/%s" % (base, s))
                    C[cn, s] = 0.0 if v is None else v
            assumptions.append({"text": "Slots with no cost listed cost 0.", "affects_answer": True})
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(sorted(set(missing)))])
    elastic = bool(data.get("elastic", False))
    # allowed (event copy, slot, room)
    R = list(rooms) or [None]
    allowed = {}
    for cn, base, g, sz in events:
        blocked = set(unav.get(base, set())).union(*[unav.get(x, set()) for x in g]) if g else set(unav.get(base, set()))
        opts_e = [(s, r) for s in slots if s not in blocked for r in R if r is None or sz <= rooms[r]]
        if not opts_e and not elastic:
            return H.result("infeasible", warnings=["Event '%s' has no allowed slot and room (all slots blocked or no room big enough)." % base], assumptions=assumptions)
        allowed[cn] = opts_e
    m = H.Model(opts.get("time_limit", 30), opts.get("mip_rel_gap", 1e-4))
    x = {(cn, s, r): m.var("x[%s,%s,%s]" % (cn, s, r), binary=True) for cn, o in allowed.items() for s, r in o}
    pen = None
    if elastic:
        pen = num(data.get("penalty"))
        if pen in (None, "bad"):
            pen = 1000.0 * (len(slots) + max([abs(v) for v in C.values()] + [1.0]))
            assumptions.append({"text": "Elastic: each event left out of the timetable costs %g." % pen, "affects_answer": True})
    un = {}
    for cn, o in allowed.items():
        e = H.qsum(x[cn, s, r] for s, r in o) if o else None
        if elastic:
            un[cn] = m.var("unscheduled[%s]" % cn, binary=True)
            e = un[cn] if e is None else e + un[cn]
        m.con("event[%s]" % cn, e == 1)
    for s in slots:
        for r in R:
            if r is None:
                continue
            t = [x[cn, s, r] for cn in allowed if (cn, s, r) in x]
            if len(t) > 1:
                m.con("room[%s,%s]" % (s, r), H.qsum(t) <= 1)
        people = {}
        for cn, base, g, sz in events:
            for p in g:
                people.setdefault(p, []).append(cn)
        for cn, base, g, sz in events:      # copies of one event: different slots
            people.setdefault("__event__" + base, []).append(cn)
        for p, lst in people.items():
            t = [x[cn, s, r] for cn in lst for r in R if (cn, s, r) in x]
            if len(t) > 1:
                lbl = p[9:] + " (copies)" if p.startswith("__event__") else p
                m.con("clash[%s,%s]" % (lbl, s), H.qsum(t) <= 1)
    obj = 0
    if obj_kind == "min_cost":
        obj = H.qsum(C[k[0], k[1]] * v for k, v in x.items() if C[k[0], k[1]])
    elif obj_kind == "min_slots":
        u = {s: m.var("used[%s]" % s, binary=True) for s in slots}
        for (cn, s, r), v in x.items():
            m.con("use[%s,%s,%s]" % (cn, s, r), v <= u[s])
        obj = H.qsum(u.values())
    if elastic:
        obj = obj + H.qsum(pen * v for v in un.values())
    if isinstance(obj, int):
        obj = H.qsum([0 * v for v in list(x.values())[:1]]) if x else 0
    status = m.solve(obj)
    if status not in ("optimal", "time_limit"):
        if status == "infeasible":
            warnings.append("No timetable meets every rule. Rerun with elastic: true to see which events don't fit.")
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    place = {}
    for (cn, s, r), v in x.items():
        if m.value(v) > 0.5:
            place[cn] = {"slot": s, "room": r} if r is not None else {"slot": s}
    by_slot = {s: sorted(cn for cn, p in place.items() if p["slot"] == s) for s in slots}
    sol = {"placement": place, "by_slot": {s: v for s, v in by_slot.items() if v},
           "slots_used": sum(1 for v in by_slot.values() if v),
           "unscheduled": [cn for cn in allowed if cn not in place]}
    if sol["unscheduled"]:
        warnings.append("Elastic: not scheduled: " + ", ".join(sol["unscheduled"]) + ".")
    if obj_kind == "min_slots":
        objv = sol["slots_used"]
    elif obj_kind == "min_cost":
        objv = sum(C[cn, p["slot"]] for cn, p in place.items())
    else:
        objv = 0.0
    if status == "time_limit":
        warnings.append("Time limit reached: valid timetable, not proven best.")
    binding = [b for b in m.binding_and_duals()[0] if b.startswith(("room", "clash"))]
    return H.result(status, objv, sol, binding, {}, warnings, assumptions, model=m, options=opts)
