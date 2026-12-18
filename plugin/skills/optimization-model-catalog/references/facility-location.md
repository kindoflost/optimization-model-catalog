# Uncapacitated facility location (MILP)

## 1. Id / family / solver / redirect
- Id: `facility-location`  Family: location, fixed charge (MILP)  Solver: HiGHS MILP
- Hosted-tool redirect: none (routes from the chosen sites: Fleet Route Optimizer)

## 2. Recognition cues
- "Which warehouses / depots / stores should we open, and who does each one serve?"
- "Each site has a fixed yearly cost; shipping cost depends on which site serves which customer."
- "Should we close one of our 5 warehouses?"
- "Open more sites = less shipping but more rent: where's the sweet spot?"
- "Which plants should stay open?" (capacity not a real limit)
Looks like but isn't:
- Sites have a real throughput limit: `capacitated-facility-location`.
- "Open exactly 3 sites, minimise distance", no fixed costs: `p-median`.
- "Every town must be within 15 minutes of a station": `set-cover` / `maximal-covering`.
- Sites already fixed, only "who ships where": `transportation`.

## 3. Data schema
```json
{"facilities": [{"name": "North", "fixed_cost": 120}],
 "customers": [{"name": "C1", "demand": 12}],
 "cost": {"North": {"C1": 4}},
 "must_open": [], "must_close": [], "elastic": false, "options": {"time_limit": 30}}
```
- `fixed_cost`: cost of having the site open for the planning period (same period as demand).
- `cost[f][c]`: cost per unit of demand served from f. A missing pair = f may not serve c.
- `demand` optional: if missing, `cost` is read as the TOTAL cost of serving that customer (recorded, affects answer).

## 4. Formulation
- Variables: y_f binary (open), x_fc in [0,1] (share of c served by f).
- Objective: minimise sum_f F_f y_f + sum_fc d_c c_fc x_fc.
- serve[c]: sum_f x_fc = 1.
- link[f -> c]: x_fc <= y_f (strong form; much tighter than sum_c x_fc <= (number of customers) y_f).
- must_open / must_close fix y. Uncapacitated, so each customer goes whole to its cheapest open site.
- Elastic: serve[c] gets unserved_c in [0,1], cost penalty x d_c.

## 5. Template
`templates/facility_location.py`, `solve(data)`. Solution keys: `open`, `assign` {customer: site}, `fixed_cost`, `serving_cost`, `unserved` (elastic). `binding` empty (no capacities). No duals (MILP).

## 6. Pre-solve checks
- Error if a fixed_cost is missing / not a number, a cost is not a number, names repeat, must_open/must_close name unknown sites or overlap.
- Error (non-elastic) if a customer has no allowed site outside must_close.
- Warns on negative numbers. Records: missing pairs = not allowed; missing demand rule.

## 7. Test instance
`tests/facility-location.json`: 5 sites x 8 customers, 2 forbidden pairs. Optimum 407 (North + West open). SOURCE: brute force over all 31 open-site subsets, each customer to its cheapest open allowed site. Random illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not the 0.5 CPU Render server, so allow a few times longer: 50 x 200 0.7 s; 100 x 500 4.3 s; 100 x 1,000 12 s (random points, Manhattan costs). Estimate for the small server: up to about 100 sites x 500 customers within 60 s.

## 9. Infeasibility
Causes: a customer with no allowed site (all its pairs missing, or only must_close sites can reach it); conflicting must_open/must_close. Elastic: leaving a customer unserved costs 1000 x largest fixed/serving cost (recorded); report lists who is unserved.

## 10. Report
- Which sites open, which customers each serves, fixed vs serving cost.
- Value of a site: re-solve with it forced open/closed (`must_open`/`must_close`) and quote the cost difference ("closing West costs X dollars more per year").
- If several sites tie for a customer, say any of them is fine.
- If status is `time_limit`, say the plan is good but not proven best.

## 11. Variants
- Capacities: `capacitated-facility-location`.
- Fixed number of sites: add sum y = p (or use `p-median`).
- Max distance per customer: drop pairs beyond it (missing = not allowed).
- Several periods (open/close over time): time-indexed y with opening costs.
