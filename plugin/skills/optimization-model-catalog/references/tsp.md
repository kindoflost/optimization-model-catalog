# Travelling salesman, small (MILP, MTZ)

## 1. Id / family / solver / redirect
- Id: `tsp`  Family: sequencing / tours (MILP)  Solver: HiGHS MILP (Miller-Tucker-Zemlin)
- Hosted-tool redirect: Fleet Route Optimizer - https://routing.kindoflost.com - for real road trips: addresses, several vehicles, capacities, time windows, real driving times. This card is for an abstract list of points with a given distance/time/cost table.

## 2. Recognition cues
- "Best order to visit these 10 places and come back."
- "Drill / pick / inspection order that minimises travel, I have the distance table."
- "Order jobs on a machine where changeover time depends on the pair" (sequence-dependent setups).
- "One-way path from A through all points to Z."
Looks like but isn't:
- Deliveries with addresses, trucks, capacities or time windows: Fleet Route Optimizer (hosted).
- Just A to B on a network: `shortest-path`.
- Order jobs by due dates (no travel between them): `single-machine-tardiness`.
- Several vehicles from one depot: Fleet Route Optimizer.
- Visit only some of the points for a prize: prize-collecting variant (not in template).

## 3. Data schema
```json
{"nodes": ["Shop", "A", "B"],
 "distance": [[0, 12, 30], [14, 0, 9], [28, 11, 0]],
 "start": "Shop", "return_to_start": true, "end": null,
 "elastic": false, "options": {"time_limit": 30}}
```
- `distance`: square matrix in node order, or `{"A": {"B": 12}}`. Any unit (km, minutes, cost) as long as one unit. Asymmetric allowed. A leg given one way only = same both ways (recorded). A missing leg = not allowed (recorded).
- No coordinates: the table must come from the person (or a routing tool). Not computed by the template.
- `return_to_start` default true (recorded). `end`: fix the last node of a one-way path.

## 4. Formulation
- Variables: x_ij binary (go i -> j); u_i in [1, n-1] visit order (all except start).
- Objective: min sum d_ij x_ij.
- out[i]: sum_j x_ij = 1; in[j]: sum_i x_ij = 1.
- mtz[i,j] (i, j != start): u_i - u_j + (n-1) x_ij <= n-2 (no subtours).
- no2cycle: x_ij + x_ji <= 1 (speeds up).
- One-way path: zero-cost arcs back to start (only from `end` if given).

## 5. Template
`templates/tsp.py`, `solve(data)`. Solution keys: `tour` (list, closed tours end at start), `legs` [from, to, distance], `missing_legs_used` (elastic). Objective = total distance (penalties excluded). No binding rows or duals (MILP).

## 6. Pre-solve checks
- Error: no distance, wrong matrix size, non-numbers, unknown or repeated names, unknown start/end.
- Infeasible at once: a node with no allowed leg in or out (names it).
- Warns: negative distances; more than 40 nodes (MTZ weakens; use the routing tool).
- Records: one-way legs mirrored; missing legs forbidden; start = first node; closed tour default.

## 7. Test instance
`tests/tsp.json`: 8 nodes, asymmetric random matrix, closed tour from Shop, optimum 149. `tests/tsp-open-path.json`: same matrix, one-way Shop -> ... -> G, optimum 154. SOURCE: brute force over all 7 factorial = 5,040 and 6 factorial = 720 orders in plain Python. Illustrative distances (seed 37).

## 8. Scale
Measured on Mario's PC Linux VM, NOT Render: random Euclidean-like tables, 15 nodes 1.3 s, 25 nodes 9.6 s, 40 nodes 12.7 s (all proven). Estimate for the small server: about 25-30 nodes proven within 60 s; beyond that MTZ is the wrong tool (use the routing tool or a dedicated TSP heuristic).

## 9. Infeasibility
Causes: forbidden (missing) legs leave no way to chain all nodes; `end` equal to `start` with a one-way path. Elastic: missing legs allowed at 1000 x longest leg each (recorded); report `missing_legs_used` ("needs a direct leg B->F that isn't in your table").

## 10. Report
- The visit order, legs with distances, total.
- Value of a change: dropping or adding a stop = re-solve and quote the difference (no shadow prices).
- `time_limit`: good tour, not proven shortest.
- For street addresses or a fleet, say the Fleet Route Optimizer does it with real driving times.

## 11. Variants
- Sequence-dependent setups: nodes = jobs, distance = changeover time, open path.
- Prize-collecting / orienteering: binary visit y_i, reward in objective, length limit.
- Precedence (visit A before B): u_A + 1 <= u_B.
- Bigger instances: CP-SAT `add_circuit` or a local-search heuristic; better: the routing tool.
