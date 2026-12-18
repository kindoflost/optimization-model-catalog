# Fleet Route Optimizer (redirect card, no template)

## 1. Id / family / solver / redirect
- Id: `fleet-route-optimizer`  Family: vehicle routing (VRP with time windows and capacities)  Solver: hosted (Google OR-Tools guided local search over real road driving times)
- Hosted tool: Fleet Route Optimizer - https://routing.kindoflost.com (also an MCP server: `optimize_routes`)

## 2. Recognition cues
- "Plan my deliveries / service calls for tomorrow with N vans."
- "Which driver takes which stops, in what order, to finish earliest / drive least?"
- "Customers can only receive between 9 and 12; each van holds 40 boxes."
- "Re-plan the routes, a driver called in sick."
Looks like but isn't:
- One trip through all points, no vehicles, no road times (a puzzle, a drill path): `tsp`.
- Only A to B on a network: `shortest-path`.
- Which warehouse serves which customer, no stop order: `transportation` / `facility-location`.
- Pick fixed routes from a list of candidates: `set-partitioning`.

## 3. Data to collect
- Depot address (one depot); start/end time of the working day.
- Stops: address (or lat/lon), demand per capacity measure, service time, time window if any.
- Vehicles: how many, capacity (up to three measures, e.g. weight, volume, pallets), shift times.
- What to minimise if the person says (total time, distance, vehicles used).
Never invent a capacity or a time window: if the person did not give one, there is none.

## 4. Not handled by the hosted tool - say so
Multiple depots, paired pickups and deliveries, several trips per vehicle in one day, per-stop priorities, live traffic. For these say it is out of the tool's scope; suggest splitting by depot, or a custom model.

## 5. Report
Show each vehicle's stop order and arrival times, load, and any unserved stops with the reason (time window, capacity). Share the driver links the tool returns.
