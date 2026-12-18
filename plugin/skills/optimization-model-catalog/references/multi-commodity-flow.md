# multi-commodity-flow

## 1. Id / family / solver / redirect
- Id: `multi-commodity-flow`; family: network flow; solver: HiGHS LP
- Hosted-tool redirect: none (if the "network" is trucks and stops, use Fleet Route Optimizer https://routing.kindoflost.com)

## 2. Recognition cues
- "Several products move over the same network and share lane/link capacity."
- "Each product has its own origin, destination and volume; what is the cheapest way to route them all?"
- "Our pipes / fibre links / rail lanes are shared by different customers' traffic."
- "Route 5 shipments through a network where the roads have limited capacity."
- "Can the network carry all the demand, and which link is the bottleneck?"
- "Telecom traffic engineering / container flows between ports."

Looks like but isn't:
- One product only -> `min-cost-flow` (single commodity; no sharing).
- Several supply points and several customers of ONE product -> `transportation` or `min-cost-flow`.
- Trucks with stops, times, driver limits -> hosted Fleet Route Optimizer (vehicle routing, not flow).
- Integer, indivisible or all-or-nothing path per commodity -> out of scope here (needs a MILP path model; say so).
- Flows that depend on congestion or delay -> out of scope: nonlinear.

## 3. Data schema
`data` keys: `arcs`, `commodities`, optional `elastic`, `options`. Units: any consistent flow unit; cost per unit of flow on that arc.
```json
{"arcs": [{"from": "A", "to": "B", "capacity": 10, "cost": 1},
          {"from": "B", "to": "D", "capacity": null, "cost": {"K1": 1, "K2": 2}}],
 "commodities": [{"name": "K1", "origin": "A", "destination": "D", "demand": 8}],
 "elastic": false, "options": {"time_limit": 30, "penalty": 100}}
```
`capacity: null` = unlimited (explicit). `cost` may be one number or a per-commodity dict. Arcs are directed; model two-way links as two arcs (each its own capacity).

## 4. Formulation
- Sets: nodes N, arcs a=(u,v), commodities k with origin o_k, destination t_k, demand d_k.
- Variables: x[k,a] >= 0 (flow of k on a). Elastic: unmet[k] in [0, d_k].
- Objective: min sum_k sum_a cost[k,a] * x[k,a] (+ penalty * sum_k unmet[k] if elastic).
- Balance, for each k and node n: out(n) - in(n) = d_k at o_k, -d_k at t_k, 0 elsewhere (elastic: o_k gets +unmet, t_k gets -unmet).
- Capacity, for each arc with a limit: sum_k x[k,a] <= cap[a]   (the only coupling constraint).
- No integrality: a commodity may split over several paths.

## 5. Template
`templates/multi_commodity_flow.py`, `solve(data)`. Constraints named `balance[K1 @ B]`, `capacity[A -> B]`; parallel arcs get `#2` suffixes. `binding` lists only full arcs; `duals` contains all rows.

## 6. Pre-solve checks
- Missing capacity or cost, non-numeric strings (numbers as strings accepted), negative capacity or demand, origin = destination, node not on any arc -> `status: error` naming the item.
- Warns: no path at all from origin to destination; demand leaving a node above its total outgoing capacity (or arriving above incoming); negative arc cost.
- Assumption recorded: directed arcs, continuous splitting.

## 7. Test instance
`tests/multi-commodity-flow.json`: nodes A-D, 5 arcs (cap 10), K1 A->D demand 8, K2 B->D demand 6. Optimum 34. SOURCE: hand-checked (all-cheap routing costs 22 but needs 14 on B->D, cap 10; 4 units of K2 reroute B->C->D at +3 each: 22+12=34) and scipy `linprog` with a separately built matrix (34.0). Shadow price of capacity[B -> D] = -3.

## 8. Scale
Measured: 840 arcs x 40 commodities (about 34k variables, 15x15 grid) solved in about 4 s on a dev machine (not the 0.5 CPU server; expect up to about 10x slower). Estimate: variables = arcs x commodities; keep that under about 100k for 60 s. Memory is fine at this size.

## 9. Infeasibility
Usual causes: a cut (a set of arcs) whose total capacity is below the demand that must cross it; no path for some commodity; capacity shared so that each commodity fits alone but not together. Elastic: adds `unmet[k]` at penalty (default 10 x (1 + sum of max arc costs), larger than any path cost); the result reports `unmet_demand` per commodity and the status is optimal.

## 10. Report
Show per commodity the path(s) and split (convert `flow` to paths), total cost, and which links are full. Say: "Link B -> D is the bottleneck: one more unit of capacity there saves 3 per period" (use the absolute dual of `capacity[...]`; sign is negative for a min problem, zero means that link has spare room). If elastic shortfall appears, say which commodity and how many units cannot be carried and the full links that cause it.

## 11. Variants
- Undirected link with shared capacity: add both directions and a joint constraint on the pair.
- Node capacities: split nodes into in/out with an arc of that capacity.
- Per-commodity arc bounds or forbidden arcs: set per-commodity `ub` (not in template yet).
- Fixed-charge links (open/close): MILP variant, not in this template.
- Unsplittable paths: path-based MILP, not in this template.
