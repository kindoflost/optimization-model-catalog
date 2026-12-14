---
name: optimization-model-catalog
description: Recognize the linear or integer optimization model behind a real problem (production mix, blending, multi-period planning, lot sizing, staffing levels, shipping, network flows, bond dedication, payoff replication, betting arbitrage and more), collect the right data, solve it with a tested HiGHS template and explain the answer and its assumptions in plain words.
---

# Optimization model catalog

Each model in the catalog has a card (`references/<id>.md`), a runnable template (`templates/<id_with_underscores>.py`, `solve(data) -> dict`) and a test instance with a verified optimum (`tests/<id>.json`). Read only the card you need.

## Workflow

1. **Recognize.** Match the person's words to a row in the index below. Open that card and check its "looks like X but isn't" list before committing. If a hosted Kind of Lost tool fits (routes, 24/7 rosters, balanced groups, Roth, DFS), use it instead: it handles messy input and returns ready output.
2. **Collect data** in the card's schema. Ask for any number that changes the answer (costs, capacities, demand). Never invent one.
3. **Solve.** Run the template if you have a code runtime (`pip install highspy==1.16.1`). Same output for every template: `status`, `objective`, `solution`, `binding`, `duals` (LP only), `warnings`, `assumptions`.
4. **Check assumptions with the person.** Show every assumption tagged `affects_answer: true`, plus the ones you made yourself turning their words or file into data (units, what "cheapest" means, missing costs), in plain words, and get a yes before calling the result final.
5. **Report** as the card's "Report" section says: the decision in their terms, the objective, what binds, and what one change would be worth (shadow price).

If the status is `infeasible`, read the card's "Infeasibility" section, rerun with `"elastic": true` and say which rule had to give and by how much.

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
| payoff-replication | Static payoff replication | cheapest calls, puts, stock and bond that match a payoff at expiry | HiGHS LP | none |
| arbitrage-dutch-book | Arbitrage / Dutch book finder | guaranteed profit across odds or prediction-market prices | HiGHS LP | none |

## Hosted tools (use these instead of a template)

| Problem | Tool |
|---|---|
| Delivery or service routes, one depot, time windows, capacities | Fleet Route Optimizer — https://routing.kindoflost.com |
| 24/7 staff rosters with rest, skill and availability rules | Shift Scheduler — https://staff-scheduling.kindoflost.com/shift-schedule |
| Split people into balanced groups or teams | Balanced Group Maker — https://group-maker.kindoflost.com |
| Year-by-year Roth conversions in retirement | Roth Conversion Calculator — https://roth-conversion-calculator.kindoflost.com |
| Roth vs traditional saving while working | Roth vs Traditional Optimizer — https://roth-vs-traditional-calculator.kindoflost.com |
| Daily fantasy lineups (MLB, NFL, NHL, NBA) | DFS Lineup Optimizer — https://nhl-lineup-optimizer.kindoflost.com |

## Out of scope — say so, don't force an LP

- **Nonlinear**: price with demand elasticity, EOQ, diminishing returns on ad spend. Suggest a nonlinear solver or a piecewise-linear approximation, and say it is an approximation.
- **Stochastic**: newsvendor, safety stock, uncertain demand. Suggest scenario-based or simulation methods.
- **Queues and simulation**: waiting lines, capacity under random arrivals. Suggest queueing formulas (Erlang C) or simulation.
- **Huge scale**: more than about 1 million variables. Suggest decomposition or a commercial solver.
- **Real-time dispatch**: decisions every few seconds. Suggest a heuristic or a rules engine.

This catalog is a calculation aid. Finance models (bond dedication, payoff replication, arbitrage) compute what the person's own numbers imply; they are not investment, tax or legal advice.
