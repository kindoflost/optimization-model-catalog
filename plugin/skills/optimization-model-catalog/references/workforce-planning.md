# Workforce planning with hiring and firing (MILP)

## 1. Id / family / solver / redirect
- Id: `workforce-planning`  Family: aggregate workforce planning (MILP, integer workers)  Solver: HiGHS MILP (LP if `integer_workers: false`)
- Hosted-tool redirect: none (Shift Scheduler https://staff-scheduling.kindoflost.com builds day-by-day rosters, a different question)

## 2. Recognition cues
- "How many people should we have each month, and when do we hire or let go?"
- "Is it cheaper to hire for the peak or pay overtime?"
- "Demand is in labor-hours; we need to staff for the season."
- "Hiring costs X dollars, severance Y dollars; plan the headcount."
- "Should we build ahead in the slow months to avoid hiring?"
- "What headcount do we need next year?"
Looks like but isn't:
- Who works which shift on which day: `Shift Scheduler` hosted tool (rostering), not this.
- Production quantities with fixed workforce: `multi-period-production`.
- Skills/qualifications by person: out of scope (single labor pool).
- Random turnover/attrition or learning curves: out of scope: stochastic/nonlinear.

## 3. Data schema
```json
{"periods": ["M1","M2","M3","M4","M5"], "demand_hours": [1000,1400,1800,1200,900],
 "hours_per_worker": 160, "regular_wage": 3000,
 "overtime_wage": 25, "max_overtime_hours": 20,
 "hire_cost": 2000, "fire_cost": 1500, "initial_workers": 7,
 "min_workers": null, "max_workers": null, "max_hire_per_period": null, "max_fire_per_period": null,
 "final_workers_min": null,
 "inventory": {"allowed": false, "holding_cost": 2, "initial": 0, "final_min": 0},
 "integer_workers": true, "elastic": false}
```
- Scalars repeat for each period; lists need one value per period. Hours are labor-hours; `regular_wage` is the cost of one worker per period (paid whether busy or not); overtime wage per hour; `max_overtime_hours` per worker per period.
- Required: demand_hours, hours_per_worker, regular_wage, hire_cost, fire_cost, initial_workers (give 0 explicitly if you mean it).
- Overtime off unless both overtime fields are given. Inventory = work done ahead of demand, in labor-hours.

## 4. Formulation
- Variables: W_t workers (integer), H_t hired, F_t fired (integer), OT_t overtime hours >= 0; with inventory: I_t stock hours, Pr_t work done.
- Objective: minimise sum_t ( wage_t W_t + hire_t H_t + fire_t F_t + ot_t OT_t [+ hold_t I_t] ).
- headcount[t]: W_{t-1} + H_t - F_t = W_t, W_0 given.
- overtime limit[t]: OT_t <= maxOT_t * W_t.
- No inventory: demand[t]: hours_t W_t + OT_t >= D_t.
- With inventory: hours available[t]: Pr_t <= hours_t W_t + OT_t; demand[t]: I_{t-1} + Pr_t - D_t = I_t; final stock: I_T >= final_min.
- Optional bounds on W_t, H_t, F_t and W_T. Elastic: demand[t] gets unmet_t hours, penalised.

## 5. Template
`templates/workforce_planning.py`, `solve(data)`. Solution keys: `workers`, `hire`, `fire`, `overtime_hours`, `stock_hours`, (elastic) `unmet_hours`. Duals only when `integer_workers: false`. `binding` omits headcount rows.

## 6. Pre-solve checks
- Error if a required field is missing, wrong length or non-numeric.
- Infeasible at once if min_workers above max_workers.
- Warns: any period where max_workers with full overtime cannot meet demand (no inventory); hire limit too slow to reach demand; negative data; non-integer initial workers.
- Records: overtime off, no inventory, periods named P1.., fractional workers.

## 7. Test instance
`tests/workforce-planning.json`: 5 months, demand 1000/1400/1800/1200/900 hours, 160 h/worker, wage 3000, overtime 25 dollars/h up to 20 h/worker, hire 2000, fire 1500, start 7 workers. Optimum 136000. SOURCE: hand-checked by brute force over all integer headcount plans 0..15 (16 to the power 5), overtime forced to the shortfall; cheapest 136000 at headcount 7,8,10,7,6 (the solver may return another plan of equal cost). Illustrative numbers.

## 8. Scale
Measured here (not the small server): 52 periods with inventory solved in 0.6 s; 24 periods 0.3 s. Estimate: up to a few hundred periods is fine; integrality is easy because headcount rounding is cheap.

## 9. Infeasibility
Causes: `max_workers` (or hiring caps) too low for a peak even with full overtime; no overtime and no inventory; a required final headcount that conflicts with firing limits; demand in labor-hours larger than hours_per_worker times feasible headcount.
Elastic: each demand row gets penalised unmet labor-hours (default 1000 x highest hourly cost, recorded). Report shows unmet hours by period; the worker bounds stay hard.

## 10. Report
- Headcount by period, hires, fires, overtime hours, and (if used) stock; cost split into wages, hiring, firing, overtime, holding.
- Binding `overtime limit[t]` or `demand[t]` show where the plan is stretched.
- Shadow prices (LP mode only): "one more labor-hour needed in M3 costs about X dollars". For the integer plan, value a change by re-solving with the changed demand or limit.
- Compare against "chase demand" and "level" plans if the person asks; do it by fixing bounds (min=max workers) and re-solving.

## 11. Variants
- Level workforce: `min_workers = max_workers`.
- Layoff ban: `max_fire_per_period: 0`.
- Temporary/contract labor: add a variable with cost per hour, no hire/fire (not in template).
- Part-time or multiple skills: extend with a second pool.
- Daily rosters: Shift Scheduler hosted tool.
