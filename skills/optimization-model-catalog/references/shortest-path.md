# shortest-path

## 1. Id / family / solver / hosted-tool redirect
- Id: `shortest-path`; family: network; solver: HiGHS LP; redirect: for road travel with stops, vehicles or time windows use Fleet Route Optimizer https://routing.kindoflost.com. At scale (thousands of nodes+), Dijkstra is the right algorithm; the LP is for small graphs and for adding side constraints.

## 2. Recognition cues
- "Cheapest/quickest way from A to B."
- "Which route has the lowest total toll/time/distance?"
- "Cheapest sequence of upgrades/transfers between two states."
- "What is the shortest path in this network?"
- "Best connection from city X to city Y."
- Looks like but isn't: visit many stops and return -> Fleet Route Optimizer (routing, TSP/VRP); ship quantities -> `min-cost-flow`; connect everything cheaply (spanning tree) -> out of this card; negative costs (arbitrage, gains) -> not allowed here (needs Bellman-Ford); travel times that change with traffic -> out of scope: simulation.

## 3. Data schema
`source`, `target`, `arcs` [{from, to, cost}], `elastic`, `options`. Costs are zero or more, any unit. Arcs are one-way; list both directions for two-way roads.
```json
{"source":"A","target":"C","arcs":[{"from":"A","to":"B","cost":2},{"from":"B","to":"C","cost":3},{"from":"A","to":"C","cost":9}]}
```

## 4. Formulation
- Variables: x[a] >= 0 (equals 1 if the arc is on the path; the LP is integral).
- Minimise sum cost[a] x[a].
- flow balance[n]: out(n) - in(n) = 1 if n = source, -1 if n = target, 0 otherwise.
- With non-negative costs the optimal vertex is a simple path (zero-cost loops may appear in x but the reported path follows arcs from the source).

## 5. Template
`templates/shortest_path.py`, `solve(data)`. Returns `solution.path` (node list) and `solution.arcs`. Source = target returns cost 0. The redirect note is recorded in assumptions.

## 6. Pre-solve checks
Errors: missing source/target/arcs, non-numeric cost, negative cost (names the arc). Warning for very large graphs.

## 7. Test instance
`tests/shortest-path.json`: classic 6-node undirected graph (listed as two arcs each way), A to E, answer 20 via A-C-F-E. SOURCE: hand-checked 9+2+9 = 20 and networkx dijkstra_path_length = 20.

## 8. Scale
Measured on a dev box: 2,000 nodes / 10,000 arcs 2.7 s. Estimate for the 0.5 CPU server: up to about 5,000 nodes / 25,000 arcs; beyond that use Dijkstra.

## 9. Infeasibility
Only cause: no directed path from source to target (wrong direction, misspelt node, disconnected). Elastic: adds a virtual direct link source -> target at a large penalty (10 x total cost); the result then has an empty path and a warning. Use it only to confirm the gap.

## 10. Report
Give the path as "A -> C -> F -> E", total cost, and leg costs. Duals of `flow balance[n]` are node potentials: the difference between target and source potentials equals the path cost; the dual at n is the cheapest cost from the source to n when it lies on the path.

## 11. Variants
- Several targets: run once each or use Dijkstra.
- Must pass through a node: two shortest paths joined.
- Resource limit on the path (time and cost): MILP with binaries.
- k-th shortest paths: loop with no-good cuts.
- Stops in a sequence on roads: Fleet Route Optimizer.
