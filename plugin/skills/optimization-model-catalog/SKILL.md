---
name: optimization-model-catalog
description: Recognize the linear or integer optimization model behind a real problem (production mix, blending, multi-period planning, lot sizing, staffing levels, shipping, network flows, bond dedication, payoff replication, betting arbitrage, knapsack and capital budgeting, bin packing, cutting stock, 2D packing, set cover and partitioning, facility location, p-median, assignment, machine and job-shop scheduling, days-off patterns, timetabling, league schedules, graph coloring, event seating, tax-lot selection, small TSP and more), collect the right data, solve it with a tested HiGHS template and explain the answer and its assumptions in plain words.
---

# Optimization model catalog

Each model in the catalog has a card (redirect cards for hosted tools have no template) (`references/<id>.md`), a tested template (`templates/<id_with_underscores>.py`, kept in the GitHub repository and run by the hosted solver, not shipped in this plugin) and a test instance with a verified optimum (`tests/<id>.json`, also a ready example of the data schema). Read only the card you need.

## Workflow

1. **Recognize.** If the person describes their situation rather than a textbook model, check the real-life situations table first: its card maps their messy extras (overtime, shelf life, kerf, issuer rules...) to engine fields, data prep, or a custom extension. Then match the person's words to a row in the model index. Open that card and check its "looks like X but isn't" list before committing. If a hosted Kind of Lost tool fits (routes, 24/7 rosters, balanced groups, Roth, DFS), use it instead: it handles messy input and returns ready output.
2. **Collect data** in the card's schema. Ask for any number that changes the answer (costs, capacities, demand). Never invent one.
3. **Solve.** Call the `solve` tool of the bundled `kol-lp-solver` connector (https://optimization.kindoflost.com/solver/mcp) with `{"model": {"catalog_id": "<id>", "data": {...}}}` (same data schema as the card); it runs the tested template on Kind of Lost's server and returns `status`, `objective`, `values` (the template's `solution`), `duals`, `binding`, `warnings`, `assumptions` (call `get_model_example` for the exact shape). Before the first call, tell the person their model and data will be sent to that server (privacy: https://optimization.kindoflost.com/privacy). Same output for every template: `status` (`optimal`, `feasible` = good but not proven best, `time_limit` = best found so far, `infeasible`, `unbounded`, `error`), `objective`, `solution`, `binding`, `duals` (LP only; change in the objective per +1 unit of the constraint's right-hand side as written, e.g. one more unit of capacity), `warnings`, `assumptions`. Add `"options": {"sensitivity": true}` (optional `units`, e.g. `"USD"`, and `objective_label`) to get `sensitivity`: plain sentences with each shadow price, the right-hand-side range where it holds, and what unused options would have to earn; whole-number models return `[]` plus a note.
4. **Check assumptions with the person.** Show every assumption tagged `affects_answer: true`, plus the ones you made yourself turning their words or file into data (units, what "cheapest" means, missing costs), in plain words, and get a yes before calling the result final.
5. **Report** as the card's "Report" section says: the decision in their terms, the objective, what binds, and what one change would be worth (shadow price).

If the status is `infeasible`, the result also has `infeasibility` (HiGHS-based templates; turn off with `"options": {"explain": false}`): `conflict_rows`, `conflict_bounds`, `explanation` (plain sentences naming the rules that can't all hold and, per rule, the single change that would make it solvable) and `method` (minimal set, or "may include extra items" when the 5 s cap hit). It also has `formulation_check`. Tell the person which of their rules clash in their own terms, then read the card's "Infeasibility" section, rerun with `"elastic": true` and say which rule had to give and by how much. Never pick which rule to relax for them: offer the options.

Formulation check: `"options": {"check": true}` adds `formulation_check` on a solved model: list of `{text, severity, where}` for empty or impossible constraints, contradictory bounds, coefficient ranges over 1e6 (mixed units or big-M too large), duplicate rows, unbounded improving variables. Run it when you built or changed the data yourself; fix `error` items before reporting.

## Model index

| id | name | recognition cues | solver | hosted-tool redirect |
|---|---|---|---|---|
| product-mix | Product mix (profit max) | how many of each to make; limited hours or material; what an hour is worth | HiGHS LP (MILP if whole units) | none |
| blending | Least-cost blending / diet / feed | cheapest mix meeting specs; min/max nutrients; ingredient % limits; batch size | HiGHS LP | none |
| multi-period-production | Multi-period production + inventory | plan by month; overtime vs building stock ahead; backorders | HiGHS LP | none |
| lot-sizing | Capacitated lot sizing | changeover cost and time; run sizes; shared machine; setup vs holding | HiGHS MILP | none |
| workforce-planning | Hire/fire workforce planning | headcount per month; hire vs overtime; demand in labor-hours | HiGHS MILP (LP if fractional) | none (24/7 rosters: Shift Scheduler) |
| transportation | Transportation problem | plants to stores; cost per unit; surplus or shortage; closed routes | HiGHS LP | none (stops in sequence: Fleet Route Optimizer) |
| min-cost-flow | Min-cost flow / transshipment | ship through hubs; lane capacities; cheapest network routing | HiGHS LP | none |
| max-flow | Max flow / min cut | how much can get through; find the bottleneck | HiGHS LP | none |
| shortest-path | Shortest path (one pair) | cheapest or fastest way from A to B on a network | HiGHS LP | Fleet Route Optimizer (road trips with stops) |
| multi-commodity-flow | Multi-commodity network flow | several products share link capacity, each with own origin and destination | HiGHS LP | none |
| cash-flow-matching | Bond dedication / cash-flow matching | cheapest bonds that pay known bills on their due dates; bond ladder | HiGHS LP (MILP whole bonds) | none |
| payoff-replication | Static payoff replication | cheapest calls, puts, stock and bond that match a payoff at expiry, from a pasted option chain | HiGHS LP / MILP | none |
| arbitrage-dutch-book | Arbitrage / Dutch book finder | guaranteed profit across odds or prediction-market prices | HiGHS LP | none |
| knapsack | 0-1 knapsack / capital budgeting | which projects to fund; budget per year; pick items under a weight limit; requires / at most one of | HiGHS MILP | none |
| multiple-knapsack | Multiple knapsack | several trucks/budgets/machines with limits; which item goes where; what to leave behind | HiGHS MILP | none (routes: Fleet Route Optimizer) |
| bin-packing | Bin packing (1-D) | fewest boxes/trucks/drives/days to hold everything; size only | HiGHS column generation (+ MILP fallback) | none |
| cutting-stock | 1-D cutting stock | cut bars/rolls/lumber into pieces with least waste; cutting patterns; how many rolls to order | HiGHS LP column generation + MILP | none |
| rectangle-packing | 2D rectangle packing (strip / container) | panels on a roll of fixed width; least waste on a sheet; which boxes fit the floor; optional rotation | OR-Tools CP-SAT | none |
| set-cover | Weighted set cover | cheapest options so every item is covered at least once (or k times); fewest stations/tests/suppliers | HiGHS MILP | none |
| set-partitioning | Set partitioning | every leg/task/customer in exactly one pairing/route/bundle from candidate columns | HiGHS MILP | none (raw stops: Fleet Route Optimizer) |
| maximal-covering | Maximal covering location | only p sites or a budget; reach the most people within X minutes/km | HiGHS MILP | none |
| facility-location | Uncapacitated facility location | which sites to open; fixed cost per site; who serves whom; close a warehouse? | HiGHS MILP | none (routes from sites: Fleet Route Optimizer) |
| capacitated-facility-location | Capacitated facility location | open sites with throughput limits; network redesign; single or split sourcing | HiGHS MILP | none |
| p-median | p-median | pick k sites out of candidates; minimise average weighted travel | HiGHS MILP | none |
| assignment | Linear assignment | one-to-one matching of people to jobs; cost or score per pair; forbidden pairs | HiGHS LP | none (balanced teams: Balanced Group Maker) |
| generalized-assignment | Generalized assignment | jobs to agents with capacity; size per job; tradeline cards to brokers | HiGHS MILP | none |
| single-machine-tardiness | Single-machine sequencing | one machine/oven/person; order jobs so fewest are late; due dates and weights; changeovers depend on previous job; release dates | OR-Tools CP-SAT | none (projects/Gantt: Project Scheduler) |
| parallel-machines | Parallel-machine scheduling | spread jobs over several machines/lines/crews; finish soonest; some machines faster or not allowed; balance load | OR-Tools CP-SAT | none (staff shifts: Shift Scheduler) |
| flow-shop | Flow-shop scheduling | every order goes through the same stations in series (cut -> weld -> paint); order to release; 2-step Johnson | OR-Tools CP-SAT | none |
| job-shop | Job-shop scheduling | each order has its own routing through shared machines; machine shop, lab, repair bays | OR-Tools CP-SAT | none (projects with dependencies: Project Scheduler) |
| shift-pattern-cover | Shift-pattern cover / days-off scheduling | 5 on 2 off, how many needed per day; which crew patterns; 8-hour shifts covering hourly demand; fewest staff | HiGHS MILP (LP if fractional) | Shift Scheduler (24/7 named rosters) |
| timetabling | Class / exam timetabling | exams into fewest sessions; rooms with capacity; no class/teacher twice; unavailable slots; slot preferences | HiGHS MILP | none |
| round-robin | Round-robin league schedule | everyone plays everyone; few courts; fewest weeks; teams out some rounds; home/away balance | OR-Tools CP-SAT | none |
| graph-coloring | Graph coloring / conflict scheduling | fewest slots so conflicting items never share one; frequencies; incompatible groups | OR-Tools CP-SAT | none (balanced teams: Balanced Group Maker) |
| seating | Seating / table assignment with affinities | wedding or event seating; friends together, feuds apart; tables of N; breakout or dorm rooms by who gets along | HiGHS MILP | Balanced Group Maker (balanced mix per group, not affinities) |
| tax-lot-selection | Tax-lot selection | which lots to sell to raise cash with least tax; specific ID; short vs long term; offset gains with losses; tax-loss harvesting | HiGHS MILP | none |
| tsp | Travelling salesman, small (MTZ) | best order to visit all points from a distance table; one-way path; changeovers that depend on the pair | HiGHS MILP | Fleet Route Optimizer (addresses, vehicles, time windows) |
| fleet-route-optimizer | Redirect card: delivery/service routes | vans, stops, time windows, capacities, driver order | hosted | Fleet Route Optimizer |
| shift-scheduler | Redirect card: named staff rosters | nurses/guards/crews, 24/7, rest and skill rules | hosted | Shift Scheduler |
| balanced-group-maker | Redirect card: balanced groups/teams | same mix in every group, together/apart pairs | hosted | Balanced Group Maker |

## Real-life situations

Cards in `references/situations/<id>.md`: the situation in the person's words, each messy extra marked `template field`, `data prep`, `custom model` (template can't; write the extended model as algebraic text and send it to `solve`) or `out of scope`, data to collect, a worked example that runs, check-back questions. They reuse the engine templates.

| id | situation | engine(s) |
|---|---|---|
| weekly-production-plan | how many of each to make this week; overtime, min batches | product-mix, lot-sizing, multi-period-production |
| cheapest-recipe-from-stock | cheapest feed / pet food / fertilizer from what's on hand | blending |
| seasonal-build-ahead | build ahead vs overtime vs temps for a peak season | multi-period-production, workforce-planning |
| bakery-brewery-runs | batch runs with changeovers and shelf life | lot-sizing (+ single-machine-tardiness) |
| blend-to-spec | fuel, alloy, concrete or crude blend to spec | blending |
| which-units-to-run | which generators/machines to run each hour, start-up cost, min output | custom model on lot-sizing pattern |
| marketing-budget-split | budget across channels with caps (linear returns only) | product-mix |
| fund-future-payments | fund tuition / pension / settlement payments cheapest | cash-flow-matching |
| build-options-payoff | target options payoff at least cost | payoff-replication |
| betting-market-arbitrage | prediction-market / sportsbook arbitrage across venues, fees | arbitrage-dutch-book |
| ship-and-close-warehouse | ship plants to customers; close a warehouse? | transportation, capacitated-facility-location, facility-location |
| network-bottleneck | how much can the system move; evacuation, pipes, IT | max-flow (+ min-cost-flow) |
| traffic-over-links | telecom/IT traffic over links with limits | multi-commodity-flow |
| where-to-open-sites | where to open warehouses, stores, depots | facility-location, capacitated-facility-location, p-median |
| emergency-coverage | ambulance / fire / clinic within X minutes | maximal-covering, set-cover |
| fund-projects-yearly-budgets | which projects to fund within yearly budgets | knapsack |
| cut-with-least-waste | cut bars, lumber, rolls; kerf, offcuts | cutting-stock (+ bin-packing, rectangle-packing) |
| load-trucks-pallets | load trucks, containers, pallets | bin-packing, multiple-knapsack, rectangle-packing |
| people-to-tasks-territories | people to tasks or sales territories with workload limits | assignment, generalized-assignment |
| tradeline-payouts | which card's AU slots go to which broker each cycle | generalized-assignment |
| card-churning-spend | which sign-up bonuses to chase, where to put planned spend | knapsack, generalized-assignment |
| shop-order-sequence | machine shop order sequence vs due dates, re-plan after breakdown | single-machine-tardiness, parallel-machines, job-shop |
| small-team-days-off | days-off patterns for a small team | shift-pattern-cover (named 24/7 rosters: Shift Scheduler) |
| school-timetable | small-school class or exam timetable | timetabling, graph-coloring |
| league-court-schedule | rec league / pádel with few courts, byes (no Swiss pairing) | round-robin |
| event-seating | wedding / event seating | seating |
| sell-lots-least-tax | raise cash with least capital-gains tax | tax-lot-selection |
| maintenance-windows | vehicle/aircraft maintenance in bays before due limits | parallel-machines, job-shop |
| delivery routes, vans, stops | see engine redirect card | fleet-route-optimizer |
| 24/7 named staff rosters | see engine redirect card | shift-scheduler |
| safety-stock-boundary | safety stock under uncertain demand - out of scope, what to use | boundary |
| dynamic-pricing-boundary | pricing with elasticity - out of scope, what to use | boundary |
| queue-sizing-boundary | servers needed for a waiting-time target - out of scope, what to use | boundary |

## Hosted tools (use these instead of a template)

| Problem | Tool |
|---|---|
| Delivery or service routes, one depot, time windows, capacities | Fleet Route Optimizer - https://routing.kindoflost.com |
| 24/7 staff rosters with rest, skill and availability rules | Shift Scheduler - https://staff-scheduling.kindoflost.com/shift-schedule |
| Split people into balanced groups or teams | Balanced Group Maker - https://group-maker.kindoflost.com |
| Year-by-year Roth conversions in retirement | Roth Conversion Calculator - https://roth-conversion-calculator.kindoflost.com |
| Roth vs traditional saving while working | Roth vs Traditional Optimizer - https://roth-vs-traditional-calculator.kindoflost.com |
| Daily fantasy lineups (MLB, NFL, NHL, NBA) | DFS Lineup Optimizer - https://nhl-lineup-optimizer.kindoflost.com |
| Projects with task dependencies and limited people/resources (RCPSP, resource leveling, Gantt) | Project Scheduler - https://gantt.kindoflost.com |

## Out of scope - say so, don't force an LP

- **Nonlinear**: price with demand elasticity, EOQ, diminishing returns on ad spend. Suggest a nonlinear solver or a piecewise-linear approximation, and say it is an approximation.
- **Stochastic**: newsvendor, safety stock, uncertain demand. Suggest scenario-based or simulation methods.
- **Queues and simulation**: waiting lines, capacity under random arrivals. Suggest queueing formulas (Erlang C) or simulation.
- **Huge scale**: more than about 1 million variables. Suggest decomposition or a commercial solver.
- **Real-time dispatch**: decisions every few seconds. Suggest a heuristic or a rules engine.

This catalog is a calculation aid. Finance models (bond dedication, payoff replication, arbitrage) compute what the person's own numbers imply; they are not investment, tax or legal advice.
