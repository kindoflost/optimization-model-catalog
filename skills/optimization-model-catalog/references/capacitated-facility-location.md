# Capacitated facility location (MILP)

## 1. Id / family / solver / redirect
- Id: `capacitated-facility-location`  Family: location / network design (MILP)  Solver: HiGHS MILP
- Hosted-tool redirect: none (routes from the chosen sites: Fleet Route Optimizer)

## 2. Recognition cues
- "Which warehouses to open; each handles at most N units a year."
- "Close a DC and move its volume to the others: do they have room?"
- "Plant network redesign: fixed cost, capacity and freight per unit."
- "Each store must be served by exactly one DC" (single sourcing).
- "Cheapest network that meets all demand with the sites' throughput limits."
Looks like but isn't:
- Capacity not a real limit: `facility-location` (faster).
- Sites fixed, only flows: `transportation` / `min-cost-flow`.
- Several echelons (plant -> DC -> store) or products: variant, not in template.
- Fixed number of sites, distance only: `p-median`.

## 3. Data schema
```json
{"facilities": [{"name": "A", "fixed_cost": 200, "capacity": 60}],
 "customers": [{"name": "K1", "demand": 18}],
 "cost": {"A": {"K1": 3}},
 "single_sourcing": false, "must_open": [], "must_close": [],
 "elastic": false, "options": {"time_limit": 30}}
```
- `capacity` and `demand` in the same unit and period. `cost[f][c]` per unit shipped; missing pair = not allowed.
- `single_sourcing`: true = each customer served by exactly one site. If not given: splitting allowed (recorded, affects answer).

## 4. Formulation
- Variables: y_f binary, x_fc in [0,1] share of c's demand from f (binary if single sourcing).
- Objective: minimise sum_f F_f y_f + sum_fc d_c c_fc x_fc.
- demand[c]: sum_f x_fc = 1.
- capacity[f]: sum_c d_c x_fc <= Cap_f y_f.
- link[f -> c]: x_fc <= y_f (redundant but tightens the LP bound a lot).
- Elastic: demand[c] gets unmet_c in [0,1], penalty x d_c.

## 5. Template
`templates/capacitated_facility_location.py`, `solve(data)`. Solution keys: `open`, `ship` ("A -> K1": units), `capacity_used`, `fixed_cost`, `shipping_cost`, `unmet_demand` (elastic). `binding` = open sites at full capacity. No duals (MILP).

## 6. Pre-solve checks
- Error if fixed_cost, capacity or demand missing / non-numeric, names repeat, unknown or overlapping must lists.
- Error (non-elastic) if a customer has no allowed site, or, single-sourcing, no allowed site big enough for its whole demand.
- Warns if total capacity of sites that may open < total demand; warns on negative numbers.

## 7. Test instance
`tests/capacitated-facility-location.json` (multi-sourcing): 4 sites x 6 customers, demand 128. Optimum 679 (A + C). SOURCE: all 15 open-site subsets enumerated, transportation LP for each solved with scipy linprog (separate model).
`tests/capacitated-facility-location-single.json`: same data, single sourcing. Optimum 690. SOURCE: brute force over all 4^6 single-source assignments with capacity check. Random illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not Render (allow a few times longer); random points, capacities tight: multi 50 x 200 6.8 s, 100 x 500 56 s; single 50 x 200 11 s. Estimate for the small server: ~50 sites x 200 customers proven optimal within 60 s; bigger ones return a `time_limit` plan with a gap. Loose capacity solves much faster.

## 9. Infeasibility
Causes: total open-able capacity below total demand; a customer only reachable from sites too small (single sourcing); must_close removing needed sites. Elastic: unmet demand costs 1000 x largest fixed/unit cost (recorded); report the shortfall per customer and which sites are full.

## 10. Report
- Sites opened, utilisation of each (used / capacity), flows, fixed vs shipping cost.
- Full sites (`binding`) are where extra capacity pays; value it by re-solving with +10% capacity at that site and quoting the saving.
- Single vs multi sourcing: if the person did not say, show the cost of each.
- `time_limit`: good plan, not proven best.

## 11. Variants
- Several capacity sizes per site (small/large): one y per size, at most one per site.
- Multi-echelon, multi-product: index x by product and layer.
- Minimum throughput if open: sum_c d_c x_fc >= Min_f y_f.
- Budget on fixed costs instead of in the objective.
