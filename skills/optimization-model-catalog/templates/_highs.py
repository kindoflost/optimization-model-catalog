"""Shared HiGHS helper for catalog templates.

Every template exposes solve(data: dict) -> dict with the same contract:
  status       "optimal" | "feasible" | "infeasible" | "unbounded" | "time_limit" | "error"
               ("feasible" = good answer, not proven best, e.g. cutting-stock heuristic)
  objective    float or None
  solution     dict of non-zero decision values, in the model's own terms
  binding      list of constraint names that are tight at the optimum
  duals        {constraint name: shadow price} (LP only; {} for MIP)
  warnings     list of plain-language strings (pre-solve checks, data issues)
  assumptions  list of {"text": str, "affects_answer": bool}
"""
import highspy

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


class Model:
    def __init__(self, time_limit=30.0, mip_rel_gap=1e-4):
        self.h = highspy.Highs()
        self.h.setOptionValue("output_flag", False)
        self.h.setOptionValue("time_limit", float(min(time_limit, 60.0)))
        self.h.setOptionValue("mip_rel_gap", float(mip_rel_gap))
        self.cons = {}      # name -> (constraint handle, expression, sense)
        self.is_mip = False

    def var(self, name, lb=0.0, ub=INF, integer=False, binary=False):
        if binary:
            lb, ub, integer = 0.0, 1.0, True
        if integer:
            self.is_mip = True
            return self.h.addVariable(lb=lb, ub=ub, name=name,
                                      type=highspy.HighsVarType.kInteger)
        return self.h.addVariable(lb=lb, ub=ub, name=name)

    def con(self, name, inequality):
        self.cons[name] = self.h.addConstr(inequality, name=name)
        return self.cons[name]

    def solve(self, objective, sense="min"):
        self._cols = None
        if sense == "max":
            self.h.maximize(objective)
        else:
            self.h.minimize(objective)
        st = self.h.modelStatusToString(self.h.getModelStatus())
        status = _STATUS.get(st, "error")
        if status == "time_limit" and self.h.getInfo().primal_solution_status == 2:
            status = "time_limit"  # feasible incumbent exists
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
                duals[name] = rd[i]
        return binding, duals


def result(status, objective=None, solution=None, binding=None, duals=None,
           warnings=None, assumptions=None):
    return {
        "status": status,
        "objective": objective,
        "solution": solution or {},
        "binding": binding or [],
        "duals": duals or {},
        "warnings": warnings or [],
        "assumptions": assumptions or [],
    }


def nz(x, tol=1e-9):
    return abs(x) > tol
