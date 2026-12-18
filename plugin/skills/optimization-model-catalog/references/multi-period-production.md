# Multi-period production and inventory (aggregate plan, LP)

## 1. Id / family / solver / redirect
- Id: `multi-period-production`  Family: production planning (LP)  Solver: HiGHS LP
- Hosted-tool redirect: none

## 2. Recognition cues
- "Plan production for the next 12 months to meet demand at least cost."
- "Should we use overtime or build inventory ahead of the peak season?"
- "We have regular capacity and overtime; holding stock costs money."
- "Can we backorder, and what does it cost?"
- "Level production or chase demand?"
- "How much stock do we need to carry into next quarter?"
Looks like but isn't:
- Setup costs or minimum batch sizes drive the answer: `lot-sizing`.
- Changing the number of workers by hiring/firing: `workforce-planning`.
- Many products competing for shared capacity with no time dimension: `product-mix`.
- Random demand / safety stock: out of scope: stochastic.

## 3. Data schema
```json
{"periods": ["Q1","Q2","Q3","Q4"], "demand": [100,150,200,120],
 "regular_capacity": 120, "regular_cost": [10,10,11,11],
 "overtime_capacity": 40, "overtime_cost": [15,15,16,16],
 "holding_cost": 1, "initial_inventory": 20, "final_inventory": 10,
 "backorders": {"allowed": false, "cost": 5}, "elastic": false}
```
- One unit throughout (units of product, or hours). A scalar is repeated for every period; a list must have one value per period.
- Costs per unit; `holding_cost` per unit of end-of-period stock; `backorders.cost` per unit per period late.
- `final_inventory` = minimum ending stock. Omitted: initial 0, final 0, no overtime, no backorders (each recorded).

## 4. Formulation
- Variables per period t: x_t regular (<= cap_t), y_t overtime (<= ocap_t), I_t stock >= 0, B_t backlog >= 0 (0 unless allowed).
- Objective: minimise sum_t ( r_t x_t + o_t y_t + h_t I_t + b B_t ).
- balance[t]: I_{t-1} - B_{t-1} + x_t + y_t - d_t = I_t - B_t, with I_0 given and B_0 = 0.
- final inventory: I_T >= final target; no backorder at end: B_T = 0.
- Elastic: balance[t] gets unmet_t >= 0 (lost demand), final row gets a shortfall, both penalised.

## 5. Template
`templates/multi_period_production.py`, `solve(data)`. LP, duals returned. Solution keys: `regular`, `overtime`, `end_inventory`, `backorder`, (elastic) `unmet_demand`.

## 6. Pre-solve checks
- Error if demand, regular capacity/cost, or holding cost is missing, wrong length, or non-numeric; error if overtime capacity is given without overtime cost, or backorders allowed without a cost.
- Warns: total supply below demand + final stock; the first period where cumulative capacity cannot cover cumulative demand (no backorders); negative values; overtime cheaper than regular.
- Records each default.

## 7. Test instance
`tests/multi-period-production.json`: 4 quarters, demand 100/150/200/120, capacity 120+40 overtime, costs 10-11 regular, 15-16 overtime, holding 1, start stock 20, end stock >= 10. Optimum 6380 (regular full every quarter, overtime 30/40/10 in Q2-Q4). SOURCE: hand-checked with an independent scipy.optimize.linprog build in cumulative form (no inventory variables). Illustrative numbers, not from a textbook.

## 8. Scale
Measured here (not the small server): 520 periods with backorders solved in 0.03 s. Estimate: several thousand periods is fine; this is a banded LP.

## 9. Infeasibility
Causes: total capacity (plus starting stock) below demand plus required ending stock; early peak that earlier periods cannot pre-build for because capacity is short and backorders are off; overtime off.
Elastic: each period's balance gets penalised unmet demand and the final-stock row a penalised shortfall. Report lists unmet units by period. Default penalty 1000 x largest unit cost (assumption recorded).

## 10. Report
- Table by period: regular, overtime, end stock, backorders, vs demand; total cost split into regular/overtime/holding/backorder (compute from solution).
- Shadow price of `balance[t]` = cost of one more unit of demand in t: "one more unit needed in Q3 costs 16 dollars, because it has to come from Q3 overtime."
- Shadow price of `final inventory` = cost of one more unit of ending stock.
- Binding names show where capacity is exhausted; say "overtime in Q3 is maxed out".

## 11. Variants
- Backorders: `backorders.allowed`.
- Outsourcing/subcontracting: add a third source with its own cost (not in template; extend).
- Maximum warehouse space: cap I_t (not in template).
- Setup costs/times: `lot-sizing`. Changing headcount: `workforce-planning`.
