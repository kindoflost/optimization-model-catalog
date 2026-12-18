# Ambulance, fire or clinic coverage within X minutes

## 1. Id / engines / redirect
- Id: `emergency-coverage`  Engines: `maximal-covering` (limited number of sites or budget, reach the most people), `set-cover` (everyone must be covered, fewest/cheapest sites)
- Hosted-tool redirect: none

## 2. In their words
- "We can fund 2 more ambulance posts; where do they cover the most calls within 8 minutes?"
- "Every neighborhood must be within 10 minutes of a fire station: what's the fewest stations?"
- "Where to put a new clinic so the most residents are within 30 minutes?"
- "Keep our existing station; where does the second one help most?"
- "Every school needs two AEDs within reach" (cover twice).
Looks like but isn't:
- Minimise average travel time to the nearest site -> `p-median` (`where-to-open-sites`).
- Fixed costs and serving costs, no time standard -> `facility-location`.
- Units may be busy on another call (backup, probability busy) -> out of scope (stochastic / queueing; see section 3).
- Dispatch which unit to which live call -> out of scope (real-time dispatch).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Existing station must stay | site with `"open": true` | template field |
| Number of new posts | `p` (counts forced-open sites too, so p = existing + new) | template field |
| Budget instead of count | `budget` and `cost` per site | template field |
| Exactly p sites | `exactly_p: true` | template field |
| Response standard (8 min) | `distance` + `max_distance`, or precomputed `covers` | template field |
| Everyone must be covered | switch to `set-cover`; sets = sites, covers = points within standard | template field (set-cover) |
| Need two units within reach | `set-cover` `required_times` | template field (set-cover) |
| Partial credit: 8 min counts full, 12 min half | weighted levels per point | custom model (send the extended model to `solve` as algebraic text) |
| Backup coverage in max-covering (covered twice counts extra) | z2_i <= (sum_j a_ij x_j - 1), add weight to z2 | custom model |
| Busy units / call volume per hour | out of scope: queueing (hypercube) or simulation | out of scope |
| Turnout time before driving | subtract it from the standard (8 min - 1 min turnout = 7 min drive) | data prep |
| Thousands of addresses | aggregate to blocks/zones with call counts as demand | data prep |

## 4. Data to collect
- Demand points: zones with calls per year or population (must ask; this weights the answer).
- Candidate sites, which already exist, cost per site if budget-based.
- Travel time from each site to each zone (from the person's own drive-time data; never invented).
- The response standard and whether turnout time is inside it (must ask).
- p or budget (must ask).

## 5. Mapping to the engine input
- Zones -> `demand_points` [{name, demand}]; sites -> `sites` (existing as {name, open: true}); times -> `distance[site][zone]`; standard -> `max_distance`; count -> `p`.
Example (minutes; Station 1 exists; one new post allowed, so p = 2):
```json
{"p":2,"max_distance":8,
 "demand_points":[{"name":"Downtown","demand":120},{"name":"Westside","demand":60},{"name":"Airport","demand":15},{"name":"Lakes","demand":40},{"name":"Farmland","demand":10}],
 "sites":[{"name":"Station 1","open":true},"Site A","Site B","Site C"],
 "distance":{"Station 1":{"Downtown":4,"Westside":11,"Airport":9,"Lakes":14,"Farmland":20},
  "Site A":{"Downtown":9,"Westside":5,"Airport":12,"Lakes":7,"Farmland":15},
  "Site B":{"Downtown":10,"Westside":13,"Airport":6,"Lakes":9,"Farmland":12},
  "Site C":{"Downtown":12,"Westside":7,"Airport":14,"Lakes":5,"Farmland":7}}}
```
Runs: status optimal, objective 230 calls covered of 245 (93.9%); open Station 1 + Site C; Airport uncovered.

## 6. Check back with the person
- Is the standard drive time only, or including turnout?
- Calls or population as the weight? Which year?
- Does "covered" mean once, or must busy-unit backup count?
- Are travel times peak-hour or average?

## 7. Report in their terms
- Posts to open, % of calls within the standard, which zones stay outside (where the next post would go).
- Trade-off curve: re-solve p = 1..k; "the 3rd post adds only 6% coverage."
- For set-cover: fewest stations, zones covered only by one site (those sites are unavoidable).
- State the standard and that coverage is all-or-nothing at the threshold.

## 8. When to switch
- Scale (engine cards): maximal-covering about 1,000 points x 200 sites on the server; set-cover a few hundred elements and about 1,000 sets. Aggregate zones to stay there.
- Busy-unit or random-demand questions -> queueing/simulation (out of scope).
- Average travel matters more than a threshold -> `p-median`.
