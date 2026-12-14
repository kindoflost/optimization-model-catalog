"""Bond dedication / cash-flow matching: cheapest bond portfolio covering a liability schedule.

data = {
  "liabilities": [{"period": 1, "amount": 100}, ...]   # or [100, 200, ...] for periods 1..T, or {"1": 100}
  "bonds": [{"name": "B1", "price": 98, "coupon_rate": 0.05, "maturity": 1,
             "face": 100, "max_units": 50}],           # face and max_units optional
  "reinvest_rate": 0.02,       # per period on surplus cash; missing -> 0 (recorded)
  "initial_cash": 0,           # cash already in hand; missing -> 0 (recorded)
  "integer_units": false,      # true -> whole bonds only (MILP)
  "elastic": false,            # true -> uncovered liability allowed at a penalty
  "options": {"time_limit": 30, "mip_rel_gap": 1e-4, "penalty": 100}
}
Bond pays coupon_rate*face each period 1..maturity and face at maturity. Cash flows after
the last liability period are ignored (no salvage value).
"""
import _highs as H


class _Bad(Exception):
    pass


def _num(v, what):
    if isinstance(v, bool) or v is None:
        raise _Bad(f"{what} is missing or not a number")
    try:
        return float(str(v).replace(",", "").strip()) if isinstance(v, str) else float(v)
    except ValueError:
        raise _Bad(f"{what} is not a number: {v!r}")


def solve(data):
    try:
        return _solve(data)
    except _Bad as e:
        return H.result("error", warnings=[str(e)])


def _liabilities(raw):
    L = {}
    if isinstance(raw, dict):
        items = [(k, v) for k, v in raw.items()]
    elif raw and isinstance(raw[0], dict):
        items = [(r.get("period"), r.get("amount")) for r in raw]
    else:
        items = [(i + 1, v) for i, v in enumerate(raw or [])]
    for p, a in items:
        p = int(_num(p, "Liability period"))
        a = _num(a, f"Liability amount in period {p}")
        if p < 1:
            raise _Bad(f"Liability period {p} must be 1 or later")
        if a < 0:
            raise _Bad(f"Liability in period {p} is negative")
        L[p] = L.get(p, 0.0) + a
    if not L:
        raise _Bad("Need a non-empty 'liabilities' schedule")
    return L


def _solve(data):
    opts = data.get("options") or {}
    warnings, assumptions = [], []
    L = _liabilities(data.get("liabilities"))
    T = max(L)
    bonds, face_defaulted = [], False
    for i, b in enumerate(data.get("bonds") or []):
        name = str(b.get("name", f"Bond {i+1}"))
        price = _num(b.get("price"), f"{name} price")
        coupon = _num(b.get("coupon_rate"), f"{name} coupon_rate (use 0 for zero-coupon)")
        mat = int(_num(b.get("maturity"), f"{name} maturity"))
        face = _num(b["face"], f"{name} face") if "face" in b else 100.0
        if "face" not in b:
            face_defaulted = True
        mx = _num(b["max_units"], f"{name} max_units") if b.get("max_units") is not None else None
        if price <= 0 or face <= 0:
            raise _Bad(f"{name}: price and face must be positive")
        if coupon < 0 or mat < 1:
            raise _Bad(f"{name}: coupon_rate must be >= 0 and maturity >= 1")
        if mat > T:
            warnings.append(f"{name} matures in period {mat}, after the last liability (period {T}); its cash after period {T} is ignored, which makes it look worse than it is.")
        bonds.append({"name": name, "price": price, "coupon": coupon, "mat": mat, "face": face, "max": mx})
    if not bonds:
        raise _Bad("Need a non-empty 'bonds' list")
    names = [b["name"] for b in bonds]
    if len(set(names)) != len(names):
        raise _Bad("Bond names must be unique")
    if face_defaulted:
        assumptions.append({"text": "Face value not given for some bonds; assumed 100 each.", "affects_answer": True})

    if "reinvest_rate" in data and data["reinvest_rate"] is not None:
        r = _num(data["reinvest_rate"], "reinvest_rate")
    else:
        r = 0.0
        assumptions.append({"text": "No reinvestment rate given: surplus cash is carried forward earning 0%.", "affects_answer": True})
    if r < 0:
        raise _Bad("reinvest_rate is negative")
    if "initial_cash" in data and data["initial_cash"] is not None:
        c0 = _num(data["initial_cash"], "initial_cash")
    else:
        c0 = 0.0
        assumptions.append({"text": "No initial cash given: assumed 0.", "affects_answer": True})
    assumptions.append({"text": "Bonds are held to maturity; no selling before maturity, no shorting, no borrowing (unless elastic). Prices are paid at time 0, flows arrive at the end of each period.", "affects_answer": True})

    first = min(L)
    if not any(b["coupon"] > 0 or b["mat"] <= first for b in bonds) and c0 < L[first]:
        warnings.append(f"No bond pays anything by period {first}, so the period-{first} liability cannot be met.")

    def cf(b, t):
        if t > b["mat"]:
            return 0.0
        return b["face"] * (b["coupon"] + (1.0 if t == b["mat"] else 0.0))

    integer = bool(data.get("integer_units"))
    elastic = bool(data.get("elastic"))
    m = H.Model(time_limit=float(opts.get("time_limit", 30)), mip_rel_gap=float(opts.get("mip_rel_gap", 1e-4)))
    x = {b["name"]: m.var(f"units[{b['name']}]", ub=(b["max"] if b["max"] is not None else H.INF), integer=integer) for b in bonds}
    cash = {t: m.var(f"cash[{t}]") for t in range(1, T + 1)}
    obj = H.qsum(b["price"] * x[b["name"]] for b in bonds)
    slack = {}
    if elastic:
        pen = float(opts.get("penalty", 100.0))
        assumptions.append({"text": f"Elastic mode: each currency unit of liability left uncovered costs {pen:g}.", "affects_answer": True})
        for t in range(1, T + 1):
            slack[t] = m.var(f"uncovered[{t}]", slack=True)
            obj = obj + pen * slack[t]
    for t in range(1, T + 1):
        inflow = H.qsum(cf(b, t) * x[b["name"]] for b in bonds)
        prev = (1 + r) * cash[t - 1] if t > 1 else (1 + r) * c0
        lhs = inflow + prev - cash[t] + (slack[t] if elastic else 0)
        m.con(f"liability[{t}]", lhs == L.get(t, 0.0))

    status = m.solve(obj, "min")
    if status not in ("optimal", "time_limit"):
        return H.result(status, warnings=warnings, assumptions=assumptions, options=opts)
    sol = {"buy_units": {n: round(m.value(v), 9) for n, v in x.items() if H.nz(m.value(v))},
           "surplus_cash_carried": {f"end of period {t}": round(m.value(v), 9) for t, v in cash.items() if H.nz(m.value(v))}}
    if elastic:
        un = {f"period {t}": round(m.value(v), 9) for t, v in slack.items() if H.nz(m.value(v))}
        if un:
            sol["uncovered_liability"] = un
            warnings.append("Some liabilities cannot be covered by these bonds; see solution.uncovered_liability.")
    binding, duals = m.binding_and_duals()
    binding = [b for b in binding if not b.startswith("liability[")]
    return H.result(status, m.objective(), sol, binding, duals, warnings, assumptions, model=m, options=opts, objective_label="cost")
