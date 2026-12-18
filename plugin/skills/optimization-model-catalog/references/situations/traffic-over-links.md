# Route telecom / IT traffic over links with limits

## 1. Id / engines / redirect
- Id: `traffic-over-links`  Engines: `multi-commodity-flow` (+ `max-flow` for a single flow, `shortest-path` for one route)
- Hosted-tool redirect: none

## 2. In their words
- "We have traffic demands between sites; how do we route them over our WAN links without exceeding capacity?"
- "Backups from NYC to Denver and video from Atlanta to Chicago share the same links; can the network carry both?"
- "Which link is the bottleneck, and what is one more Gbps there worth?"
- "Cheapest way (per GB or per hop) to carry all our site-to-site traffic."
- "Rail / pipeline lanes shared by different customers' volumes."
Looks like but isn't:
- One flow only, how much can get through -> `network-bottleneck` (`max-flow`).
- One product from several sources to several sinks -> `min-cost-flow` / `transportation`.
- Each demand must use a single path (no splitting, MPLS tunnel, one circuit) -> custom path-based MILP (see section 3).
- Latency grows with load, queueing delay -> out of scope (nonlinear / queueing).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Full-duplex link (each direction has its own capacity) | two arcs, one per direction | template field (`arcs`) |
| Half-duplex / shared capacity both ways | sum_k (f_uv,k + f_vu,k) <= cap | custom model (send the extended model to `solve` as algebraic text) |
| Cost per hop or per GB differs by traffic class | `cost` as a per-commodity dict on the arc | template field |
| Link with no practical limit | `capacity: null` | template field |
| Demand cannot all fit, want to see what is dropped | `elastic: true` (reports `unmet_demand`) | template field |
| Router / switch throughput limit | split the node into in/out with an arc of that capacity | data prep |
| Keep links below 80% utilisation (headroom) | multiply each capacity by 0.8 before solving | data prep |
| Some traffic class must avoid a link (security, compliance) | per-commodity upper bound 0 on that arc; or a very high per-commodity cost as a soft ban | custom model (hard) / template field `cost` (soft) |
| Single path per demand (no splitting) | binary path choice z_kp, sum_p z_kp = 1, capacity over chosen paths | custom model |
| Minimise max utilisation instead of cost | variable U, sum_k f_uv,k <= U * cap_uv, minimise U | custom model |
| Failure scenarios (survive one link cut) | re-solve per scenario with that arc removed | data prep |

## 4. Data to collect
- Links: from, to, capacity in one unit (Gbps, Mbps, TB/day) per direction (must ask).
- Cost per unit on each link (per GB, per hop = 1, or latency weight) (must ask what "best" means).
- Demands: name, origin, destination, volume in the same unit (must ask; use the busy-hour figure they plan for).
- Headroom target, if any.

## 5. Mapping to the engine input
- Link -> two arcs `{"from","to","capacity","cost"}`; demand -> `commodities` [{name, origin, destination, demand}].
Example (Gbps, cost = relative cost per Gbps per link):
```json
{"arcs":[
 {"from":"NYC","to":"CHI","capacity":15,"cost":3},{"from":"CHI","to":"NYC","capacity":10,"cost":3},
 {"from":"CHI","to":"DEN","capacity":8,"cost":4},{"from":"DEN","to":"CHI","capacity":8,"cost":4},
 {"from":"NYC","to":"ATL","capacity":10,"cost":2},{"from":"ATL","to":"NYC","capacity":10,"cost":2},
 {"from":"ATL","to":"DEN","capacity":6,"cost":6},{"from":"DEN","to":"ATL","capacity":6,"cost":6}],
 "commodities":[{"name":"Backup NYC-DEN","origin":"NYC","destination":"DEN","demand":12},
                {"name":"Video ATL-CHI","origin":"ATL","destination":"CHI","demand":5}]}
```
Runs: status optimal, objective 113. Backup split 8 via CHI, 4 via ATL; video goes ATL -> NYC -> CHI. Binding: `capacity[CHI -> DEN]`, dual -1 (one more Gbps there saves 1).
With NYC -> CHI at 10 instead of 15: infeasible; with `"elastic": true`: optimal, objective 418 (penalty included), unmet 1 Gbps of Backup.

## 6. Check back with the person
- Capacity per direction or shared?
- May one demand be split over several paths (ECMP yes, single tunnel no)?
- Peak or average traffic? Any headroom target?
- What is "best": cheapest, fewest hops, lowest worst-link utilisation?

## 7. Report in their terms
- Per demand: path(s) and Gbps on each; total cost.
- Full links (`binding`) and their dual: "one more Gbps on CHI -> DEN saves 1 cost unit"; zero dual = spare room.
- Utilisation % per link (flow / capacity).
- If elastic: which demand is short and by how much, and the full links that cause it.

## 8. When to switch
- Scale (engine card): variables = arcs x commodities; keep under about 100k for 60 s (840 arcs x 40 commodities about 4 s on a dev machine, expect up to about 10x slower on the server).
- Single-path or min-max-utilisation designs -> custom MILP/LP as in section 3.
- One flow only -> `network-bottleneck`. Delay/queueing behaviour -> simulation (out of scope).
