# Where to open warehouses, stores or depots

## 1. Id / engines / redirect
- Id: `where-to-open-sites`  Engines: `facility-location` (fixed cost per site, no real size limit), `capacitated-facility-location` (sites have throughput limits), `p-median` (a set number of sites, minimise travel)
- Hosted-tool redirect: none (routes from the chosen depots: Fleet Route Optimizer https://routing.kindoflost.com)

## 2. In their words
- "We're expanding into Texas: where should the new warehouses go?"
- "We can afford 3 depots; which of these 12 candidate towns?"
- "Rent vs freight: how many DCs is the sweet spot?"
- "Where do we put stores so customers drive the least?"
- "Which of these sites to lease, given each one's size?"
Looks like but isn't:
- Sites already exist, only flows or closing one -> `ship-and-close-warehouse`.
- "Everyone within 10 minutes" or "reach the most people" -> `emergency-coverage` (`set-cover` / `maximal-covering`).
- Store sales depend on competitors nearby (gravity/Huff models) -> out of scope (nonlinear demand).
- Minimise the WORST distance -> p-center, custom (p-median card variant).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Existing sites to keep | `must_open` | template field |
| Candidate ruled out (zoning, no lease) | `must_close`, or drop it from the list | template field |
| Site can only serve customers within X miles | leave far pairs out of `cost` / `distance` (missing = not allowed) | template field |
| Different sizes per site (small/large lease) | one y per size, at most one size per site | custom model (send the extended model to `solve` as algebraic text) |
| Throughput limit per site | `capacity` (switch to `capacitated-facility-location`) | template field |
| Exactly k sites with fixed costs too | add sum y = k to facility-location; or p-median if fixed costs are equal | custom model / switch engine |
| Budget on opening costs instead of minimising them | sum F_f y_f <= B, minimise serving cost only | custom model |
| Opening over several years (phase-in) | time-indexed y_ft with y_ft <= y_f,t+1 | custom model |
| Customer data is thousands of addresses | group by zip/county centroid, demand = sum | data prep |
| Drive time between points | take times from a routing/matrix service the person trusts; road time is collected data, not estimated | data prep |
| Demand uncertain | scenario runs (low/base/high) and compare plans | data prep; true stochastic model out of scope |

## 4. Data to collect
- Candidate sites: name, fixed cost per year (rent + staff + overhead) (must ask), capacity if real (must ask).
- Customer groups: name, yearly demand (or population/visits for p-median) (must ask).
- Cost per unit from each candidate to each group (freight) or travel time/distance (must ask; same unit everywhere).
- Sites that must stay or are ruled out; max service distance; number of sites if fixed.

## 5. Mapping to the engine input
- facility-location: `facilities` [{name, fixed_cost}], `customers` [{name, demand}], `cost[site][customer]` per unit, `must_open`/`must_close`.
- p-median: `sites` [names], `customers` [{name, weight}], `distance[site][customer]`, `p`.
Example (facility-location; East cannot reach C4, so that pair is left out):
```json
{"facilities":[{"name":"North","fixed_cost":120},{"name":"South","fixed_cost":100},{"name":"East","fixed_cost":90}],
 "customers":[{"name":"C1","demand":10},{"name":"C2","demand":8},{"name":"C3","demand":12},{"name":"C4","demand":6}],
 "cost":{"North":{"C1":1,"C2":3,"C3":6,"C4":5},"South":{"C1":6,"C2":4,"C3":1,"C4":3},"East":{"C1":4,"C2":2,"C3":5}},
 "must_open":[],"must_close":[]}
```
Runs: status optimal, objective 222 (open South only: fixed 100, serving 122).

## 6. Check back with the person
- Are fixed costs per year in the same period as the demand?
- Do sites have a real limit (then capacitated engine)?
- Can a customer be split between two sites?
- Is there a target number of sites or a budget, or is it "whatever is cheapest"?
- Max acceptable distance/time to a customer?

## 7. Report in their terms
- Sites to open, who each serves, fixed vs freight cost per year.
- Value of each site: re-solve with it forced open/closed and quote the difference ("adding North costs 120 rent but saves only X freight").
- p-median: average and worst distance; run p = 1..k for the "is one more site worth it" curve.
- Capacitated: utilisation per site; full sites are where extra space pays.

## 8. When to switch
- Scale (engine cards): facility-location about 100 sites x 500 customers within 60 s; capacitated 50 x 200 split proven, 100 x 500 near-optimal `time_limit` plan; p-median up to about 300 points proven within 60 s.
- Coverage standard instead of cost -> `emergency-coverage`.
- Multi-echelon or multi-product network design -> custom model.
