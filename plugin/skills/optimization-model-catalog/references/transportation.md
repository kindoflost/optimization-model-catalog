# transportation

## 1. Id / family / solver / hosted-tool redirect
- Id: `transportation`; family: network / distribution; solver: HiGHS LP; redirect: none (if the trucks must visit stops in order, see Fleet Route Optimizer https://routing.kindoflost.com).

## 2. Recognition cues
- "Which plant should ship to which store to keep freight cost lowest?"
- "I have 3 warehouses and 5 customers and a cost per unit for every pair."
- "How much do I send from each source to each destination?"
- "We make more than we can sell / we are short; what do we do?"
- "Route X is closed; reroute around it."
- Looks like but isn't: stops in sequence with a truck -> routing (Fleet Route Optimizer); hubs in between -> `min-cost-flow`; each source serves exactly one destination -> `assignment`; fixed cost to open a facility -> out of this card (facility location, MILP); cost per unit that falls with volume -> out of scope: nonlinear.

## 3. Data schema
`sources` {name: supply}, `destinations` {name: demand}, `cost` {source: {destination: cost per unit}}, optional `forbidden` [[source, destination]], `elastic` (bool), `options` {time_limit, mip_rel_gap, penalty}. Units: any one unit of quantity, any one currency per unit; flows are continuous (fractional allowed).
```json
{"sources":{"A":50,"B":40},"destinations":{"X":30,"Y":45},
 "cost":{"A":{"X":4,"Y":6},"B":{"X":7,"Y":3}},"forbidden":[["A","Y"]]}
```

## 4. Formulation
- Sets: sources i, destinations j, allowed routes R = all pairs minus forbidden.
- Variables: x[i,j] >= 0 for (i,j) in R.
- Minimise sum cost[i,j] * x[i,j].
- supply[i]: sum_j x[i,j] <= supply_i (so surplus supply may stay home).
- demand[j]: sum_i x[i,j] = demand_j.
- Total supply >= total demand is needed. If supply is larger, the model is the same; unused supply is reported.

## 5. Template
`templates/transportation.py`, `solve(data)`. Handles unbalanced problems without a dummy node; forbidden routes are simply left out. Strings like "40" are accepted.

## 6. Pre-solve checks
Errors (status "error", names the item): missing/non-numeric/negative supply or demand; missing cost for any allowed pair. Warnings: total supply < demand; forbidden route naming an unknown place; negative costs. Assumption recorded when supply above demand (surplus stays unused).

## 7. Test instance
`tests/transportation.json`: 3 plants (50/40/30), 4 stores (25/30/20/25), supply 120 vs demand 100, Plant A -> Store 3 forbidden. Optimum 355. SOURCE: hand-checked with scipy linprog and networkx network_simplex (zero-cost dummy sink for surplus); both give 355.

## 8. Scale
Measured on a dev box, not on the 0.5 CPU server: 120x120 (14,400 routes) 4 s; 200x200 (40,000 routes) 41 s. Estimate for the small server: keep to about 100x100 (10,000 routes) to stay under 60 s.

## 9. Infeasibility
Causes: total supply below total demand; forbidden routes leave a destination with no (or too little) reachable supply. Elastic (`elastic: true`): demand constraints get a shortfall slack penalised at 1000 x the largest cost (override with options.penalty). Output lists `unmet_demand`; supply is never relaxed.

## 10. Report
Show a plain table "ship N from A to X", total cost, and unused supply per source. Duals: `demand[X]` is the cost of delivering one more unit to X (e.g. "one more unit at Store 2 costs 3 dollars"). `supply[A]` dual is the saving from one extra unit at A (0 when A has leftover). Binding supply rows mean that source is fully used.

## 11. Variants
- Facility opening costs: MILP location model.
- Minimum shipment size or per-route cap: add bounds or binaries (MILP).
- Multi-product: one x per product, shared capacity.
- Unit-cost discounts: out of scope (nonlinear).
- Hubs/transshipment: `min-cost-flow`.
