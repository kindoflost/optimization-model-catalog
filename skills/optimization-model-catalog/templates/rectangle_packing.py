"""2D rectangle packing with CP-SAT (NoOverlap2D), two modes:
  strip     - fixed width, place ALL items, minimise used height (length of roll/sheet)
  container - fixed width x height, pack the subset with most value
Optional 90-degree rotation. Whole-number sizes only.
solve(data) -> contract dict (_highs.result)."""
from ortools.sat.python import cp_model
import _highs as H


def _int(v, what, missing):
    if v is None or v == "":
        missing.append(what)
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        missing.append("%s (not a number: %r)" % (what, v))
        return None
    if f != int(f) or f <= 0:
        missing.append("%s (must be a positive whole number; rescale, e.g. to mm, if needed: %r)" % (what, v))
        return None
    return int(f)


def solve(data):
    warnings, assumptions, missing = [], [], []
    opts = data.get("options", {}) or {}
    mode = str(data.get("mode", "")).lower()
    if mode not in ("strip", "container"):
        return H.result("error", warnings=["mode must be 'strip' (fixed width, minimise height) or 'container' (fixed width and height, maximise value packed)."])
    W = _int(data.get("width"), "width (container/strip width)", missing)
    Hc = _int(data.get("height"), "height (container height)", missing) if mode == "container" else None
    rot = data.get("allow_rotation")
    if rot is None:
        rot = False
        assumptions.append({"text": "Rotation not stated: items are NOT rotated (grain, print or orientation kept).", "affects_answer": True})
    rot = bool(rot)
    items = []
    no_value = []
    for it in data.get("items") or []:
        n = str(it.get("name"))
        w = _int(it.get("width"), "width of '%s'" % n, missing)
        h = _int(it.get("height"), "height of '%s'" % n, missing)
        q = it.get("quantity", 1)
        try:
            q = int(q)
        except (TypeError, ValueError):
            missing.append("quantity of '%s'" % n)
            q = 0
        v = it.get("value")
        if mode == "container":
            if v in (None, ""):
                no_value.append(n)
                v = 1.0
            else:
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    missing.append("value of '%s'" % n)
        for k in range(q):
            items.append((n if q == 1 else "%s#%d" % (n, k + 1), w, h, v, n))
    if not items and not missing:
        missing.append("items [{name, width, height, quantity?, value?}]")
    if missing:
        return H.result("error", warnings=["Missing or invalid input: " + "; ".join(missing)])
    if len(set(i[4] for i in items)) != len(data.get("items")):
        return H.result("error", warnings=["Item names must be unique (use quantity for copies)."])
    if no_value:
        if len(no_value) == len(data["items"]):
            assumptions.append({"text": "No values given: the goal is to pack as MANY items as possible (each counts 1).", "affects_answer": True})
        else:
            return H.result("error", warnings=["value missing for: %s (give all items a value, or none to maximise the count)." % ", ".join(no_value)])
    assumptions.append({"text": "Items are placed edge-to-edge with no cutting kerf or gap and no guillotine-cut requirement.", "affects_answer": True})
    if len(items) > 300:
        warnings.append("%d items: CP-SAT may not prove optimality within the time limit." % len(items))

    m = cp_model.CpModel()
    Ymax = Hc if mode == "container" else sum(max(w, h) if rot else h for _, w, h, _, _ in items)
    orients, xs, ys, packed = [], [], [], {}
    xiv, yiv = [], []
    orig = {}
    bases = {}
    for idx, (n, w, h, v, base) in enumerate(items):
        opts_o = [(w, h)] + ([(h, w)] if rot and w != h else [])
        fits = [(a, b) for a, b in opts_o if a <= W and (mode == "strip" or b <= Hc)]
        if not fits:
            if mode == "strip":
                return H.result("infeasible", warnings=["Item '%s' (%dx%d) is wider than the strip%s." % (n, w, h, "" if rot else " and rotation is off")], assumptions=assumptions)
            warnings.append("Item '%s' (%dx%d) does not fit the container at all." % (n, w, h))
            packed[n] = None
            continue
        x = m.new_int_var(0, W, "x_%d" % idx)
        y = m.new_int_var(0, Ymax, "y_%d" % idx)
        lits = []
        for o, (a, b) in enumerate(fits):
            lit = m.new_bool_var("p_%d_%d" % (idx, o))
            xiv.append(m.new_optional_fixed_size_interval_var(x, a, lit, "ix_%d_%d" % (idx, o)))
            yiv.append(m.new_optional_fixed_size_interval_var(y, b, lit, "iy_%d_%d" % (idx, o)))
            m.add(x + a <= W).only_enforce_if(lit)
            m.add(y + b <= Ymax).only_enforce_if(lit)
            lits.append((lit, a, b))
        pk = m.new_bool_var("packed_%d" % idx)
        m.add(sum(l for l, _, _ in lits) == pk)
        if mode == "strip":
            m.add(pk == 1)
        packed[n] = pk
        orients.append((n, v, x, y, lits, pk))
        orig[n] = w
        bases.setdefault(base, []).append(len(orients) - 1)
    m.add_no_overlap_2d(xiv, yiv)
    if mode == "container":
        # Speed-ups (container only; in strip mode they did not help, 1.4b):
        # 1) packed area <= container area gives the solver a real bound
        m.add(sum(a * b * lit for _, _, _, _, lits, _ in orients for lit, a, b in lits) <= W * Hc)
        # 2) copies of one item are interchangeable: pack earlier copies first
        #    and keep packed copies in (y, x) order
        BIG = W + 1
        for ids in bases.values():
            for i1, i2 in zip(ids, ids[1:]):
                _, _, x1, y1, _, p1 = orients[i1]
                _, _, x2, y2, _, p2 = orients[i2]
                m.add(p1 >= p2)
                m.add(BIG * y1 + x1 <= BIG * y2 + x2).only_enforce_if(p2)
        # 3) mirror images: the largest single (quantity 1) item sits in the
        #    lower-left quarter of the container
        singles = [ids[0] for ids in bases.values() if len(ids) == 1]
        if singles:
            i = max(singles, key=lambda i: orients[i][4][0][1] * orients[i][4][0][2])
            _, _, x, y, lits, _ = orients[i]
            for lit, a, b in lits:
                m.add(2 * x + a <= W).only_enforce_if(lit)
                m.add(2 * y + b <= Hc).only_enforce_if(lit)
    if mode == "strip":
        Hv = m.new_int_var(0, Ymax, "height")
        for n, v, x, y, lits, pk in orients:
            for lit, a, b in lits:
                m.add(y + b <= Hv).only_enforce_if(lit)
        area = sum(w * h for _, w, h, _, _ in items)
        lb = max(-(-area // W), max(min(w, h) if rot else h for _, w, h, _, _ in items))
        m.add(Hv >= lb)
        m.minimize(Hv)
    else:
        scale = 1000 if any(float(v) != int(v) for _, _, _, v, _ in items) else 1
        if scale > 1:
            assumptions.append({"text": "Values rounded to 3 decimals for the solver.", "affects_answer": False})
        m.maximize(sum(int(round(v * scale)) * pk for n, v, x, y, lits, pk in orients))
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = float(min(float(opts.get("time_limit", 30)), 60.0))
    s.parameters.num_workers = int(opts.get("workers", 8))
    st = s.solve(m)
    if st == cp_model.INFEASIBLE:
        return H.result("infeasible", warnings=warnings, assumptions=assumptions)
    if st == cp_model.MODEL_INVALID:
        return H.result("error", warnings=warnings + ["Model invalid: " + m.validate()], assumptions=assumptions)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return H.result("time_limit", warnings=warnings + ["Time limit reached with no packing found."], assumptions=assumptions)
    status = "optimal" if st == cp_model.OPTIMAL else "time_limit"
    place, left = [], []
    for n, v, x, y, lits, pk in orients:
        if s.value(pk):
            for lit, a, b in lits:
                if s.value(lit):
                    place.append({"item": n, "x": s.value(x), "y": s.value(y), "width": a, "height": b,
                                  "rotated": a != orig[n]})
        else:
            left.append(n)
    left += [n for n, p in packed.items() if p is None]
    sol = {"placements": place, "not_packed": left}
    used_area = sum(p["width"] * p["height"] for p in place)
    if mode == "strip":
        obj = s.objective_value
        sol["used_height"] = obj
        sol["utilisation_pct"] = 100.0 * used_area / (W * obj) if obj else None
    else:
        obj = sum(v for n, v, x, y, lits, pk in orients if s.value(pk))
        sol["packed_value"] = obj
        sol["utilisation_pct"] = 100.0 * used_area / (W * Hc)
    if status == "time_limit":
        warnings.append("Time limit reached: best packing found, not proven optimal (bound %.4g)." % s.best_objective_bound)
    return H.result(status, obj, sol, [], {}, warnings, assumptions)
