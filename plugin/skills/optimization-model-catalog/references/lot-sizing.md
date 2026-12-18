# Capacitated lot sizing (multi-item, multi-period MILP)

## 1. Id / family / solver / redirect
- Id: `lot-sizing`  Family: production planning, fixed charge (MILP)  Solver: HiGHS MILP
- Hosted-tool redirect: none

## 2. Recognition cues
- "Each changeover costs money and time; how big should each run be?"
- "How often should we produce each product, and how much stock to carry?"
- "Several products share one line/machine and every switch eats capacity."
- "Full production runs vs. making to demand every week."
- "Setup cost vs. holding cost trade-off."
- "Weekly production schedule with changeovers and limited machine hours."
Looks like but isn't:
- No setups, only overtime/holding: `multi-period-production`.
- Which order to run jobs on a machine (sequencing, due dates): out of scope: scheduling (not lot sizing).
- Setup times that depend on the previous product (sequence-dependent): out of scope for this card.
- One item, no capacity (Wagner-Whitin): this model with one product and big capacity.

## 3. Data schema
```json
{"periods": ["Q1","Q2","Q3","Q4"], "capacity": 80,
 "products": [{"name": "P1", "setup_cost": 100, "setup_time": 5, "unit_time": 1,
               "holding_cost": 1, "unit_cost": 0, "initial_inventory": 0}],
 "demand": {"P1": [30,40,20,50]}, "elastic": false, "options": {"time_limit": 30}}
```
- `capacity`: time units per period (scalar or list). `unit_time`: capacity used per unit. `setup_time`: capacity used by a setup (default 0, recorded). All time in one unit (hours).
- `holding_cost`: per unit of end-of-period stock. `unit_cost` optional (default 0, recorded).
- `demand[product]` has one value per period.

## 4. Formulation
- Variables: x_pt >= 0 produced, I_pt >= 0 end stock, y_pt binary (setup).
- Objective: minimise sum_pt ( s_p y_pt + h_p I_pt + c_p x_pt ).
- balance[p @ t]: I_{p,t-1} + x_pt - d_pt = I_pt.
- link[p @ t]: x_pt <= M_pt y_pt, with M_pt = min( (cap_t - st_p)/a_p, remaining demand of p from t on ).
- capacity[t]: sum_p ( a_p x_pt + st_p y_pt ) <= cap_t.
- Big-M is tightened as above (the main thing that keeps it fast).
- Elastic: balance gets unmet_pt (lost demand) penalised; M uses full remaining demand.

## 5. Template
`templates/lot_sizing.py`, `solve(data)`. Solution keys: `make`, `setup` (keys "P1 @ Q2"), `end_inventory`, `capacity_used`. `binding` lists only capacity rows. No duals (MILP). Time limit default 30 s, cap 60; at limit it returns the best plan found with `time_limit` status and a warning.

## 6. Pre-solve checks
- Error if capacity, setup_cost, unit_time, holding_cost or any demand is missing, wrong length, or non-numeric; error if unit_time <= 0 or names repeat.
- Warns on negative data and on the first period where cumulative work (net demand x unit_time + one setup per product) exceeds cumulative capacity.
- Records: setup_time/initial_inventory/unit_cost defaults; no backorders; ending stock free.

## 7. Test instance
`tests/lot-sizing.json`: 2 products x 4 quarters, capacity 80, setup costs 100/60, setup times 5/3, unit times 1/1.5, holding 1/2. Optimum 603.6666667. SOURCE: hand-checked by brute force: all 2 to the power 8 setup patterns enumerated, each fixed-setup LP solved with scipy.optimize.linprog, cheapest taken. Illustrative numbers, not from a textbook.

## 8. Scale
Measured here (not the 0.5 CPU server, so allow a few times longer): 10 products x 12 periods 0.3 s; 30 x 12 1.1 s; 10 x 24 4.6 s (capacity at about 70% utilisation, random data). Estimate for the small server: up to roughly 20 products x 24 periods within 60 s; tighter capacity or heavy setup times can be much harder and may hit the time limit with a gap.

## 9. Infeasibility
Causes: total work (processing + at least one setup per product) exceeds capacity before the demand date; a setup time larger than the period capacity; demand falling in a period earlier than any production could happen (no initial stock, no backorders).
Elastic: unmet demand per product and period is penalised (default 1000 x largest setup/holding/unit cost, recorded); report lists unmet units. Capacity stays hard.

## 10. Report
- Per period: which products are set up, how much of each, capacity used vs available; stock carried.
- Cost split: setup, holding. Explain that "setting up less often means bigger batches and more stock".
- Binding capacity rows = the periods that limit the plan. No shadow prices (MILP); to value extra capacity, re-solve with +10% capacity and report the cost difference.
- If status is `time_limit`, say the plan is good but not proven best.

## 11. Variants
- Backorders: add B_pt with penalty (not in template).
- Sequence-dependent setups: out of scope.
- Setup carry-over (keep setup across periods): extend with a state variable.
- Single item, uncapacitated: Wagner-Whitin, same model with one product.
- Overtime: add penalised capacity slack.
