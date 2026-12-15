# How much can the system move, and where is the bottleneck

## 1. Id / engines / redirect
- Id: `network-bottleneck`  Engines: `max-flow` (+ `min-cost-flow` if a set amount must move at least cost)
- Hosted-tool redirect: none

## 2. In their words
- "How many people per hour can we get out of these neighborhoods if we evacuate?"
- "What's the most water this pipe network can deliver to the tank?"
- "Our data center links: what is the max throughput from site A to site B?"
- "Which road / pipe / link should we widen first?"
- "Production line: what's the max units per hour from receiving to shipping?"
Looks like but isn't:
- Several flows with their own origin and destination share the links -> `traffic-over-links` (`multi-commodity-flow`).
- Move a known amount at least cost -> `min-cost-flow`.
- Fastest single route -> `shortest-path`.
- Congestion slows traffic down (speed depends on volume), queues at gates -> out of scope (simulation / queueing).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Two-way road or pipe | list both directions as two arcs, each with `capacity` | template field (`arcs`) |
| Two-way link whose capacity is shared by both directions | f_uv + f_vu <= cap | custom model (send the extended model to `solve` as algebraic text) |
| Several starting zones / several exits | super source / super sink node with arcs of very large capacity (e.g. 99999) | data prep |
| Capacity of a place, not a link (shelter beds, pump station, router) | split the node: X_in -> X_out arc with that capacity; arcs into X go to X_in, out of X leave X_out | data prep |
| Capacity per hour but evacuation lasts T hours | max-flow gives a rate per hour; time-expanded network (copy nodes per hour) if travel times matter | data prep (rate) / custom model (time-expanded) |
| A link closed (flooded road, cut fibre) | leave the arc out, or capacity 0 | template field |
| Minimum flow that must stay on a link | lower bound l_uv <= f_uv | custom model |
| Upgrade budget: which links to widen | binary/continuous extra capacity with cost, max flow under budget | custom model |
| Random failures, reliability | out of scope: simulation or stochastic network reliability | out of scope |

## 4. Data to collect
- Map as a list of links: from, to, capacity per hour (or per day) in ONE unit (must ask, never invent).
- Which links are one-way.
- Where flow starts and where it must end (all of them).
- Places with their own limit (shelters, stations, switches) and that limit (must ask).
- Time period the capacities refer to.

## 5. Mapping to the engine input
- Link -> `{"from","to","capacity"}` in `arcs`. Start zones join a super `source`; exits join a super `sink`.
- Shelter capacity: arcs into it point to `Shelter_in`; `Shelter_in -> Shelter_out` carries the bed limit.
Example (prepped: super source "Zones", super sink "Safe", shelter split, people per hour):
```json
{"source":"Zones","sink":"Safe","arcs":[
 {"from":"Zones","to":"North","capacity":99999},{"from":"Zones","to":"South","capacity":99999},
 {"from":"North","to":"Bridge","capacity":1200},{"from":"South","to":"Bridge","capacity":800},
 {"from":"South","to":"Hwy","capacity":1500},{"from":"Bridge","to":"Shelter_in","capacity":1800},
 {"from":"Shelter_in","to":"Shelter_out","capacity":1000},{"from":"Shelter_out","to":"Safe","capacity":99999},
 {"from":"Bridge","to":"Safe","capacity":600},{"from":"Hwy","to":"Safe","capacity":900}]}
```
Runs: status optimal, objective 2500 people per hour. `min_cut`: Shelter_in -> Shelter_out 1000, Bridge -> Safe 600, Hwy -> Safe 900.

## 6. Check back with the person
- Are the capacities sustained rates (per hour all day) or peaks?
- Which links are really one-way during the event (contraflow)?
- Do both directions of a road share lanes (then the shared-capacity custom row is needed)?
- Is the "very large" capacity on helper arcs truly unlimited (zones may have a population cap)?

## 7. Report in their terms
- "The system can move at most 2,500 people per hour."
- Bottleneck = `min_cut` arcs: "shelter intake, the bridge exit and the highway exit are full; widening any other road changes nothing."
- Duals of `capacity[...]`: 1 on cut arcs = one more unit of that link adds one unit of throughput (alternate optima exist; re-solve to confirm).
- Ignore conservation rows in `binding`; quote only cut arcs.

## 8. When to switch
- Scale (max-flow card): 2,000 nodes / 10,000 arcs 7.6 s on a dev box; larger graphs -> dedicated push-relabel code.
- Different flows with their own origins/destinations -> `traffic-over-links`.
- Least-cost way to move a required amount -> `min-cost-flow`.
- Travel times, staged departures -> custom time-expanded model; congestion effects -> simulation (out of scope).
