# p-median (MILP)

## 1. Id / family / solver / redirect
- Id: `p-median`  Family: location (MILP)  Solver: HiGHS MILP
- Hosted-tool redirect: none

## 2. Recognition cues
- "We can afford 3 clinics / depots / sales offices: where, to minimise average travel?"
- "Pick 5 meeting points so people drive the least in total."
- "Best k locations out of these candidates, weighted by population."
- "Group customers around k centres" (with real distances, not just clustering).
Looks like but isn't:
- Sites have different fixed costs and the number is free: `facility-location`.
- "Everyone within X minutes" (coverage, not average): `set-cover` / `maximal-covering`.
- Minimise the WORST distance (p-center): variant, not in template.
- Groups must be balanced in size or mix: Balanced Group Maker.

## 3. Data schema
```json
{"sites": ["T1", "T2"], "customers": [{"name": "T1", "weight": 5}],
 "distance": {"T1": {"T1": 0, "T2": 7}}, "p": 3,
 "must_open": [], "options": {"time_limit": 30}}
```
- `distance[site][customer]`: distance, drive time or cost; missing pair = not allowed. Sites and customers may be the same list.
- `weight` (or `demand`): population / visits; missing = 1 (recorded, affects answer).
- `p`: whole number, 1..number of sites.

## 4. Formulation
- Variables: y_s binary (open), x_sc in [0,1] (c assigned to s).
- Objective: minimise sum_sc w_c d_sc x_sc.
- p: sum_s y_s = p.
- assign[c]: sum_s x_sc = 1.
- link[c -> s]: x_sc <= y_s.

## 5. Template
`templates/p_median.py`, `solve(data)`. Solution keys: `open`, `assign` {customer: site}, `average_distance` (weighted), `max_distance`. Objective = total weighted distance. `binding` empty; no duals (MILP). Speed (1.4b, Dec 14): the model is built in bulk with numpy (row-by-row Python building used to take longer than the solve) and a greedy + swap heuristic (<=10% of the time limit) gives HiGHS a starting plan, so a plan is returned even if the time limit hits. Tried and rejected: Elloumi (2010) radius formulation, about 4x slower here because real distances rarely tie.

## 6. Pre-solve checks
- Error if p missing, not whole or out of range; non-numeric distance/weight; names repeat; must_open unknown or more than p; a customer with no distance to any site.
- Warns on negative numbers. Records: missing pairs = not allowed; default weight 1.

## 7. Test instance
`tests/p-median.json`: 10 towns (sites = customers), Manhattan distances, p = 3. Optimum 144 (T1, T6, T8). SOURCE: brute force over all C(10,3) = 120 site choices, each town to nearest open site. Random illustrative towns.

## 8. Scale
Measured Dec 14 on Mario's PC (Linux VM, shared with other jobs, so +/-50% noise), not Render (allow a few times longer), random points, p = n/20, 60 s limit: 200 points 3 s (was 5-12 s); 300 points 6-26 s (was 12-67 s, one case hit the limit); 400 points 14-16 s (was 43 s); 500 and 600 points about 40 s, proven optimal. Estimate for the small server: up to about 300 points proven within 60 s. Cut size by dropping pairs beyond a sensible max distance.

## 9. Infeasibility
Only from data: a customer that no site can reach, or must_open larger than p. No elastic version (always feasible otherwise).

## 10. Report
- Chosen sites, who goes where, weighted average and worst distance.
- Value of one more site: re-solve with p+1 and quote the drop in average distance (the "is a 4th clinic worth it" curve: run p = 1..k).
- If worst distance matters, say p-median does not control it; offer a max-distance limit (drop far pairs) and re-solve.
- `time_limit`: good plan, not proven best.

## 11. Variants
- p-center (minimise the max distance): add z >= d_sc x_sc, minimise z.
- Capacities per site: `capacitated-facility-location` with equal fixed costs and sum y = p.
- Max distance per customer: drop pairs beyond it.
- Existing sites kept: `must_open`.
