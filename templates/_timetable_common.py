"""Small parsing helpers shared by the batch-3 scheduling templates
(shift-pattern-cover, timetabling, round-robin, graph-coloring)."""


def num(v):
    """float, None if missing, 'bad' if not a number (strings accepted)."""
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return "bad"


def whole(v, what, missing, minimum=0):
    """Whole number >= minimum, else append a message to missing and return None."""
    f = num(v)
    if f is None:
        missing.append(what)
        return None
    if f == "bad" or f != int(f) or f < minimum:
        missing.append("%s (must be a whole number >= %d: %r)" % (what, minimum, v))
        return None
    return int(f)


def cp_params(solver, opts):
    solver.parameters.max_time_in_seconds = float(min(float(opts.get("time_limit", 30)), 60.0))
    solver.parameters.num_workers = int(opts.get("workers", 8))
