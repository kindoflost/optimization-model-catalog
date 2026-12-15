"""Shared input parsing for set-cover and set-partitioning templates."""


def num(v, what, missing, optional=False, default=None):
    if v is None or v == "":
        if not optional:
            missing.append(what)
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        missing.append("%s (not a number: %r)" % (what, v))
        return default


def parse_sets(data, need_word):
    """Returns (elements, sets{name:(cost, set_of_elements)}, req{e:k}, warnings,
    assumptions, error or None)."""
    warnings, assumptions, missing = [], [], []
    raw = data.get("sets") or []
    if not raw:
        return None, None, None, warnings, assumptions, "Need 'sets': a list of {name, cost, covers:[elements]}."
    S = {}
    for s in raw:
        n = s.get("name")
        if n is None or n in S:
            return None, None, None, warnings, assumptions, "Every set needs a unique name (problem at %r)." % (n,)
        c = num(s.get("cost"), "cost of set '%s'" % n, missing)
        cov = s.get("covers")
        if not isinstance(cov, list):
            missing.append("covers of set '%s' (list of elements it %s)" % (n, need_word))
            cov = []
        S[n] = (c, set(str(e) for e in cov))
    if missing:
        return None, None, None, warnings, assumptions, "Missing or invalid input: " + "; ".join(missing)
    els = data.get("elements")
    if els:
        els = [str(e) for e in els]
        extra = sorted(set().union(*[v[1] for v in S.values()]) - set(els))
        if extra:
            warnings.append("Sets mention elements not in 'elements' (ignored): %s." % ", ".join(extra[:20]))
            S = {n: (c, cov & set(els)) for n, (c, cov) in S.items()}
    else:
        els = sorted(set().union(*[v[1] for v in S.values()]))
        assumptions.append({"text": "No 'elements' list given: the elements to %s are all those named in at least one set (%d)." % (need_word, len(els)), "affects_answer": True})
    if len(set(els)) != len(els):
        return None, None, None, warnings, assumptions, "Element names must be unique."
    if any(c < 0 for c, _ in S.values()):
        warnings.append("Some set costs are negative; those sets will always be picked when allowed.")
    return els, S, None, warnings, assumptions, None
