# min-cost-flow

## 1. Id / family / solver / hosted-tool redirect
- Id: `min-cost-flow`; family: network; solver: HiGHS LP; redirect: none.

## 2. Recognition cues
- "Goods go from factories through depots to customers; cheapest way?"
- "Each link has a cost per unit and a limit on how much it can carry."
- "Can I route through a hub instead of shipping direct?"
- "Move 60 units from here to there over this network at the lowest cost."
- "Plants, cross-docks and stores with different lane capacities."
- Looks like but isn't: direct source-to-destination only, no limits -> `transportation`; only how much can get through -> `max-flow`; one path for one item -> `shortest-path`; trucks visiting stops -> Fleet Route Optimizer (routing); costs depend on volume -> out of scope: nonlinear.

## 3. Data schema
`nodes` {name: net supply}, positive = supplies, negative = demands, 0 = pass-through; `arcs` [{from, to, cost, capacity (optional)}]; `elastic`; `options`. Supplies and demands must sum to zero. Missing capacity = unlimited (recorded as an assumption).
```json
{"nodes":{"P":40,"H":0,"S":-40},
 "arcs":[{"from":"P","to":"H","cost":2,"capacity":30},{"from":"P","to":"S","cost":9},{"from":"H","to":"S","cost":3}]}
```

## 4. Formulation
- Sets: nodes N, arcs A. b[n] = net supply.
- Variables: f[a] in [0, cap_a].
- Minimise sum cost[a] f[a].
- balance[n]: (flow out of n) - (flow in to n) = b[n].
- capacity[a]: f[a] <= cap[a] (written as a named row so it shows in binding/duals).
- Parallel arcs allowed (named "u -> v #2").

## 5. Template
`templates/min_cost_flow.py`, `solve(data)`. Flow solution keyed `"u -> v"`; no integer requirement (network LPs give whole-number flows when data are whole).

## 6. Pre-solve checks
Errors: missing nodes/arcs, arc touching an unknown node, non-numeric cost, bad capacity. Warnings: supplies and demands do not net to zero. Assumption: arcs without capacity are unlimited.

## 7. Test instance
`tests/min-cost-flow.json`: 2 supplies (40, 20), 2 hubs, 2 demands (30, 30), 9 arcs with mixed capacities. Optimum 295. SOURCE: hand-checked with networkx network_simplex (independent solver) = 295.

## 8. Scale
Measured on a dev box: 2,000 nodes / 10,000 arcs 7.5 s. Estimate for the 0.5 CPU server: 2,000 nodes / 10,000 arcs probably under 30 s; beyond about 20,000 arcs use OR-tools' network simplex instead.

## 9. Infeasibility
Causes: supply and demand do not balance; capacities too small to carry the demand; no path from a supplier to a customer; direction of arcs wrong. Elastic: slack on every `balance[n]` (both directions) penalised at 1000 x max cost x number of nodes; `solution.unbalanced` shows which nodes are short (negative) or left over (positive). Capacities are never relaxed. Unbounded status = negative-cost loop with no capacity.

## 10. Report
Show flow per arc with its cost, the total, and which arcs are full. Duals: `balance[n]` is the price of one more unit at node n ("moving one more unit into D1 costs 5 dollars more"); `capacity[u -> v]` dual (negative in a min problem) is the saving per extra unit of that lane ("widening lane P -> H by one unit saves 1 dollars").

## 11. Variants
- Lower bounds on arcs: add lb to the variable.
- Node throughput limits: split node into in/out with capacity arc.
- Fixed cost to use an arc: MILP (binary per arc).
- Several commodities: one flow per commodity with shared capacity.
- Losses/gains on arcs: generalized flow, edit balance coefficients.
