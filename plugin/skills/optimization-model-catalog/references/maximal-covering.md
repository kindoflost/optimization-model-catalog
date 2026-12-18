# Maximal covering location (MCLP, MILP)

## 1. Id / family / solver / redirect
- Id: `maximal-covering`  Family: location, covering  Solver: HiGHS MILP
- Hosted-tool redirect: none

## 2. Recognition cues
- "We can afford p ambulances / stores / towers; where do they reach the most people within X minutes?"
- "Maximise population within 10 km of a clinic with only 3 clinics."
- "Which sites cover the most customers under a budget?" (`budget` + site `cost`).
- "Coverage within a service standard (response time, walking distance)."
Looks like but isn't:
- Everyone MUST be covered, minimise sites/cost: `set-cover`.
- Minimise average/total distance to nearest site: `p-median`.
- Open/close with fixed costs and ship to customers: `facility-location` / `capacitated-facility-location`.
- Coverage with queues/busy units (backup coverage, probability busy): out of scope (stochastic).

## 3. Data schema
```json
{"p": 2, "max_distance": 3,
 "demand_points": [{"name": "P1", "demand": 10}],
 "sites": ["S1", {"name": "S2", "open": true, "cost": 5}],
 "distance": {"S1": {"P1": 1.4}},
 "covers": null, "budget": null, "exactly_p": false, "options": {"time_limit": 30}}
```
- Give either `distance` (site -> point, any unit: km, minutes) + `max_distance`, or `covers` {site: [points]}.
- `p` (max sites) or `budget` with `cost` on every site. `open: true` forces a site (existing station).
- Missing distance for a pair = not covered (recorded).

## 4. Formulation
- Variables: x_j binary (open site j), z_i in [0,1] (point i covered; integral at optimum).
- Objective: maximise sum_i d_i z_i.
- reach[i]: z_i <= sum_{j covers i} x_j.
- open_sites: sum_j x_j <= p (or = p, or budget: sum_j f_j x_j <= B).
- keep_open[j]: x_j = 1 for existing sites.

## 5. Template
`templates/maximal_covering.py`, `solve(data)`. Solution: `open_sites`, `covered_points`, `uncovered_points`, `covered_demand`, `total_demand`, `coverage_pct`. `binding` shows `open_sites`/`budget` if the limit is used up. Speed (1.4b, Dec 14): points reached by exactly the same sites are merged into one weighted row (exact; 2,000 random points -> 1,384 rows, real aggregated data usually merges more), and a greedy plan is given to HiGHS as a start.

## 6. Pre-solve checks
- Error if demand missing for a point, no p/budget, no distance/covers, non-numbers, p not a whole number, repeated names.
- Points no site can reach: warned with their demand (they can never count).
- More forced-open sites than p: infeasible.

## 7. Test instance
`tests/maximal-covering.json`: 12 points (total demand 250), 6 sites on a grid, Euclidean distance, radius 3, p = 2. Optimum 150 (tie S4+S6 / S5+S6). SOURCE: hand-checked by brute force over all 15 site pairs in plain Python. Illustrative numbers.

## 8. Scale
Measured on Mario's PC (Linux VM), not on the server, random points on a 100x100 square, radius 12: 500 points x 100 sites (p 10) 0.3 s; 1,000 x 200 (p 15) 1.1 s; 2,000 x 300 (p 10) 1.1-1.5 s; 2,000 x 300 (p 20) 26-46 s proven optimal (was 28-44 s and one of 3 seeds hit 60 s), Dec 14, machine shared with other jobs. Estimate for the server: about 1,000 points x 200 sites. Aggregate points (census blocks, zip codes) to stay there.

## 9. Infeasibility
Only from forced-open sites beyond p or over budget. Otherwise always feasible (coverage can be zero). Report points out of reach of every site separately: no choice of sites helps them.

## 10. Report
- Sites to open, covered demand and % of total, the uncovered points (where the next site would go).
- Trade-off curve: re-solve for p = 1..k and show covered % vs p (diminishing returns); that is the useful "what is one more ambulance worth" answer (no shadow prices in a MILP).
- State the service standard used (radius, unit) and that coverage is all-or-nothing.

## 11. Variants
- Budget with site costs: `budget`.
- Existing sites kept: `open: true`.
- Backup coverage (covered twice): add z2 with sum >= 2 (not in template).
- Gradual coverage (partial credit with distance): piecewise weights (not in template).
- Must cover everyone: `set-cover`.
