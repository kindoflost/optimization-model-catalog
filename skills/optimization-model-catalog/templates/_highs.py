"""Shared HiGHS helper for catalog templates.

Every template exposes solve(data: dict) -> dict with the same contract:
  status       "optimal" | "feasible" | "infeasible" | "unbounded" | "time_limit" | "error"
               ("feasible" = good answer, not proven best, e.g. cutting-stock heuristic)
  objective    float or None
  solution     dict of non-zero decision values, in the model's own terms
  binding      list of constraint names that are tight at the optimum
  duals        {constraint name: shadow price} (LP only; {} for MIP)
               Sign convention: change in the objective (as reported, min or
               max) per +1 unit of the constraint's right-hand side, reading the
               constraint as written in the template with variables moved left
               and the constant moved right (e.g. one more unit of capacity).
  sensitivity  only when data["options"]["sensitivity"] is true (LP): see
               _sensitivity.py
  warnings     list of plain-language strings (pre-solve checks, data issues)
  assumptions  list of {"text": str, "affects_answer": bool}
"""
import threading
import highspy
import highspy.highs as _hh

INF = highspy.kHighsInf

# Use qsum (not built-in sum) for any sum of variable terms: Python sum() copies
# the expression at every step and turns quadratic on large models.
qsum = highspy.qsum
_STATUS = {
    "Optimal": "optimal",
    "Infeasible": "infeasible",
    "Unbounded": "unbounded",
    "Primal infeasible or unbounded": "infeasible",
    "Time limit reached": "time_limit",
}


# --- dual-sign bookkeeping -------------------------------------------------
# highspy may store `a <= b` as the row `b - a >= ...` (it puts the side with
# more variables, or the side without a constant, first).  The row dual HiGHS
# returns is then for the negated row.  We wrap the comparison operators to
# record, for the last constraint built, whether the stored row is the written
# one (+1) or its negation (-1); Model.con picks that up immediately.
_EXPR, _VAR = _hh.highs_linear_expression, _hh.highs_var
_tls = threading.local()


def _terms(o):
    if isinstance(o, _VAR):
        return {o.index: 1.0}
    if isinstance(o, _EXPR):
        d = {}
        for i, v in zip(o.idxs, o.vals):
            d[i] = d.get(i, 0.0) + v
        return d
    return {}


def _row_sign(left, right, stored):
    a, b, st = _terms(left), _terms(right), _terms(stored)
    best, k = 0.0, None
    for i in set(a) | set(b):
        c = a.get(i, 0.0) - b.get(i, 0.0)
        if abs(c) > best:
            best, k = abs(c), i
    if k is None or abs(st.get(k, 0.0)) < 1e-15:
        return 1.0
    return 1.0 if st[k] * (a.get(k, 0.0) - b.get(k, 0.0)) > 0 else -1.0


def _wrap(cls, op):
    orig = getattr(cls, op)
    if getattr(orig, "_kol_wrapped", False):
        return

    def f(self, other):
        res = orig(self, other)
        if isinstance(res, _EXPR) and res.bounds is not None:
            try:
                _tls.last = (res, _row_sign(self, other, res))
            except Exception:
                _tls.last = (res, 1.0)
        return res
    f._kol_wrapped = True
    setattr(cls, op, f)


for _c in (_EXPR, _VAR):
    for _op in ("__le__", "__ge__", "__eq__"):
        _wrap(_c, _op)


class Model:
    def __init__(self, time_limit=30.0, mip_rel_gap=1e-4):
        global _LAST_INFEASIBLE
        _LAST_INFEASIBLE = None
        self.h = highspy.Highs()
        self.h.setOptionValue("output_flag", False)
        self.h.setOptionValue("time_limit", float(min(time_limit, 60.0)))
        self.h.setOptionValue("mip_rel_gap", float(mip_rel_gap))
        self.cons = {}      # name -> constraint handle
        self.sign = {}      # name -> +1 stored row as written, -1 stored negated
        self.is_mip = False
        self.labels = {}    # column index -> readable name (for sensitivity text)
        self.slacks = set() # column indices of elastic/penalty slack variables
        self.sense = "min"

    def var(self, name, lb=0.0, ub=INF, integer=False, binary=False, label=None, slack=False):
        """label: readable name used in sensitivity sentences (default: name).
        slack: True for elastic/penalty variables (left out of reduced-cost text)."""
        v = self._var(name, lb, ub, integer, binary)
        if label is not None:
            self.labels[v.index] = label
        if slack:
            self.slacks.add(v.index)
        return v

    def _var(self, name, lb, ub, integer, binary):
        if binary:
            lb, ub, integer = 0.0, 1.0, True
        if integer:
            self.is_mip = True
            return self.h.addVariable(lb=lb, ub=ub, name=name,
                                      type=highspy.HighsVarType.kInteger)
        return self.h.addVariable(lb=lb, ub=ub, name=name)

    def con(self, name, inequality):
        last = getattr(_tls, "last", None)
        self.sign[name] = last[1] if (last is not None and last[0] is inequality) else 1.0
        _tls.last = None
        self.cons[name] = self.h.addConstr(inequality, name=name)
        return self.cons[name]

    def solve(self, objective, sense="min"):
        global _LAST_INFEASIBLE
        self._cols = None
        self.sense = "max" if sense == "max" else "min"
        if sense == "max":
            self.h.maximize(objective)
        else:
            self.h.minimize(objective)
        st = self.h.modelStatusToString(self.h.getModelStatus())
        status = _STATUS.get(st, "error")
        if status == "time_limit" and self.h.getInfo().primal_solution_status == 2:
            status = "time_limit"  # feasible incumbent exists
        if status == "infeasible":
            _LAST_INFEASIBLE = self
        return status

    def value(self, v):
        # h.val() re-reads the whole solution on every call (quadratic on big
        # models); read col_value once per solve and index into it.
        if getattr(self, "_cols", None) is None:
            self._cols = list(self.h.getSolution().col_value)
        return self._cols[v.index]

    def objective(self):
        return self.h.getInfo().objective_function_value

    def binding_and_duals(self, tol=1e-7):
        sol = self.h.getSolution()
        lp = self.h.getLp()
        binding, duals = [], {}
        # copy arrays once: indexing the pybind arrays per row is quadratic
        rv, rlo, rup = list(sol.row_value), list(lp.row_lower_), list(lp.row_upper_)
        rd = list(sol.row_dual) if (not self.is_mip and sol.dual_valid) else None
        for name, c in self.cons.items():
            i = c.index
            act = rv[i]
            lo, up = rlo[i], rup[i]
            if (lo > -INF and abs(act - lo) <= tol * max(1, abs(lo))) or \
               (up < INF and abs(act - up) <= tol * max(1, abs(up))):
                binding.append(name)
            if rd is not None:
                duals[name] = self.sign.get(name, 1.0) * rd[i] + 0.0
        _tls.model = self
        return binding, duals


_LAST_INFEASIBLE = None   # last Model whose solve came back infeasible (one solve per process at a time)


def _names(m):
    try:
        cn = list(m.h.getLp().col_names_)
        return {cn[i]: lab for i, lab in m.labels.items() if i < len(cn)}
    except Exception:
        return None


def result(status, objective=None, solution=None, binding=None, duals=None,
           warnings=None, assumptions=None, model=None, options=None,
           objective_label=None):
    """model/options/objective_label are optional.  When options["sensitivity"]
    is true and a solved Model is given, adds the key "sensitivity" (a list,
    see _sensitivity.py).  Without it the returned dict is unchanged."""
    out = {
        "status": status,
        "objective": objective,
        "solution": solution or {},
        "binding": binding or [],
        "duals": duals or {},
        "warnings": warnings or [],
        "assumptions": assumptions or [],
    }
    opts = options or {}
    global _LAST_INFEASIBLE
    infm = model if model is not None else _LAST_INFEASIBLE
    _LAST_INFEASIBLE = None
    if status == "infeasible" and infm is not None and opts.get("explain", True):
        # infeasibility explainer (#3) + formulation check, on by default; options.explain=false turns it off
        try:
            import _diagnose
            nm = _names(infm)
            out["infeasibility"] = _diagnose.explain_infeasible(
                infm.h, names=nm, time_limit=float(opts.get("explain_time_limit", 30.0)))
            out["formulation_check"] = _diagnose.formulation_check(infm.h, names=nm)
        except Exception as e:  # never let the explainer break the answer
            out["warnings"] = out["warnings"] + [f"Could not explain the conflict: {e}"]
    if opts.get("check") and model is not None and "formulation_check" not in out:
        import _diagnose
        out["formulation_check"] = _diagnose.formulation_check(model.h, names=_names(model))
    if opts.get("sensitivity") and model is not None and status in ("optimal", "time_limit", "feasible"):
        import _sensitivity
        out["sensitivity"], notes = _sensitivity.report(
            model, objective, objective_label=opts.get("objective_label") or objective_label or "objective",
            units=opts.get("units"), top=int(opts.get("sensitivity_top", 5)))
        out["warnings"] = out["warnings"] + notes
    return out


def nz(x, tol=1e-9):
    return abs(x) > tol
