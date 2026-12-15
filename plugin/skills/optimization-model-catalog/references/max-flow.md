# max-flow

## 1. Id / family / solver / hosted-tool redirect
- Id: `max-flow`; family: network; solver: HiGHS LP; redirect: none.

## 2. Recognition cues
- "How much can I push from A to B through this network?"
- "What is the capacity of our pipeline / road / data network?"
- "Where is the bottleneck?" / "Which links should I upgrade first?"
- "Maximum number of units per hour from the plant to the port."
- "What is the weakest cut between these two sites?"
- Looks like but isn't: a required amount at least cost -> `min-cost-flow`; picking the cheapest route -> `shortest-path`; matching people to jobs -> `assignment` (a special case, but use that card); flows that interact (traffic delays) -> out of scope: nonlinear/simulation.

## 3. Data schema
`source`, `sink`, `arcs` [{from, to, capacity}]; `options`. Capacity is required for every arc. Arcs are one-way: list both directions for a two-way link.
```json
{"source":"s","sink":"t","arcs":[{"from":"s","to":"a","capacity":10},{"from":"a","to":"t","capacity":6}]}
```

## 4. Formulation
- Variables: f[a] >= 0 for each arc.
- Maximise (flow into sink) - (flow out of sink).
- capacity[u -> v]: f <= cap.
- conservation[n]: inflow = outflow for every node except source and sink.
- Min cut by duality: take nodes reachable from the source in the residual graph (arcs with spare capacity forward, positive flow backward). Cut edges = arcs leaving that set; their capacities sum to the max flow.

## 5. Template
`templates/max_flow.py`, `solve(data)`. Returns `solution.flow`, `solution.min_cut` {arc: capacity} (the bottleneck) and `source_side`. Note `binding` also lists conservation rows (equalities are always tight); the cut arcs are the ones to quote.

## 6. Pre-solve checks
Errors: missing source/sink, same node, missing or negative capacity. Warnings: nothing leaves the source or enters the sink. Assumption: arcs are directed.

## 7. Test instance
`tests/max-flow.json`: 6 nodes, 9 arcs, max flow 23. SOURCE: hand-checked with networkx maximum_flow_value and minimum_cut (both 23); cut arcs v1->v3 (12), v4->v3 (7), v4->t (4) sum to 23 by hand.

## 8. Scale
Measured on a dev box: 2,000 nodes / 10,000 arcs 7.6 s. Estimate for the 0.5 CPU server: same order, under 30 s; larger graphs are better served by a dedicated push-relabel code.

## 9. Infeasibility
Max flow is always feasible (zero flow). A result of 0 means no directed path from source to sink; check arc direction and spelling. No elastic version.

## 10. Report
Say "the network can carry at most N" and name the bottleneck: the `min_cut` arcs ("these three links are full and together cap the flow; upgrading anything else changes nothing"). Dual of `capacity[u -> v]` is the extra flow from one more unit of that link (1 on cut arcs, 0 elsewhere, though alternate optima exist).

## 11. Variants
- Several sources/sinks: add a super source/sink with unlimited arcs.
- Node capacities: split the node.
- Minimum flows on arcs: lower bounds.
- Cheapest way to reach a target flow: `min-cost-flow`.
- Vertex-disjoint paths: node splitting with capacity 1.
