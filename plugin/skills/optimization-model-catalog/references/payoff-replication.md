# payoff-replication

## 1. Id / family / solver / redirect
- Id: `payoff-replication`; family: finance / static hedging; solver: HiGHS LP
- Hosted-tool redirect: none
- This is a calculation tool, not investment advice.

## 2. Recognition cues
- "What is the cheapest combination of calls and puts that gives this payoff at expiry?"
- "Replicate / hedge a payoff with listed options, the stock and a bond."
- "Find the cheapest portfolio that pays at least X when the price ends at each level."
- "Super-replicate a digital / binary option with vanilla options."
- "Price this structured note from the option chain."
- "Upper and lower bounds on the value of a payoff given the quotes."

Looks like but isn't:
- Choosing positions to maximise return or minimise risk -> out of scope: nonlinear/stochastic.
- Dynamic hedging over time, delta hedging, paths -> out of scope: simulation/stochastic.
- Matching a stream of bond payments to dates -> `cash-flow-matching`.
- Looking for mispricing across quotes -> `arbitrage-dutch-book`.
- Picking options to buy because you expect a move -> advice; out of scope.

## 3. Data schema
Units: prices and payoffs in the same currency per one unit of each instrument.
```json
{"grid": [0, 90, 95, 100, 105, 110, 120, 150],
 "instruments": [{"name": "Bond", "type": "bond", "price": 1.0, "face": 1},
                 {"name": "Stock", "type": "underlying", "price": 100},
                 {"name": "C95", "type": "call", "strike": 95, "price": 8.0},
                 {"name": "P100", "type": "put", "strike": 100, "price": 5.2, "bid": 5.1, "ask": 5.3}],
 "target": {"type": "digital_call", "strike": 100},
 "mode": "super", "tail_slope": 0, "position_limit": 1000, "elastic": false}
```
`target` is either a list (one payoff per grid point, ascending grid) or `{type: call|put|digital_call|digital_put|straddle|forward|constant, strike, scale}`. `mode`: `match` (equal), `super` (portfolio >= target, min cost), `sub` (portfolio <= target, max value). `price` is used for both sides unless `bid`/`ask` are given; `face` default 1.

## 4. Formulation
- Grid S_1..S_n (include 0 and every strike), payoff matrix a[i,k] of instrument i at S_k: underlying S_k; bond face; call max(S_k-K,0); put max(K-S_k,0).
- Variables: long_i, short_i >= 0 (<= position_limit if given); net position = long - short.
- Cost = sum_i ask_i long_i - bid_i short_i.
- Constraints for each grid point k: portfolio_k = / >= / <= target_k (`payoff[S=100]`).
- Tail: slope beyond the last grid point (underlying + calls net position) =, >= or <= target tail slope (`tail_slope`). Without it a super-replication could fail above the grid.
- Objective: min cost (match, super) or max cost (sub).
- Elastic: gap variables over/under per grid point and for the tail, penalty 1000 per unit.

## 5. Template
`templates/payoff_replication.py`, `solve(data)`. Objective is the portfolio cost (in elastic mode the reported objective is the cost without penalties). `duals['payoff[S=k]']` = implied price of one extra unit of payoff at that terminal price.

## 6. Pre-solve checks
- Errors: missing price/strike, bid above ask, negative price/grid, duplicate grid/instrument names, target length not equal to grid length.
- Warns: grid does not start at 0; a strike is not a grid point (match between points is unchecked); no underlying or call to follow a rising tail; unsorted grid (sorted; target list must be ascending).
- Records: mode default, bond face default, tail slope taken from the last segment of a target list, and the not-advice statement.

## 7. Test instance
`tests/payoff-replication.json`: S=100, zero rates, bond 1, calls 90..110 at 11.5, 8, 5.2, 3.2, 1.8, a put; target digital call at 100, super mode. Optimum 0.56: 0.2 x (C95 - C100). SOURCE: hand-checked (5-wide call spread, cost 0.2*(8.0-5.2)) and scipy `linprog` with one free variable per instrument (0.56). Prices are made up (convex, arbitrage-free).

## 8. Scale
Estimate (not measured): 100 instruments x 500 grid points solves in a few seconds; the LP is dense (instruments x grid). Up to about 2,000 x 2,000 should stay under 60 s but is untested.

## 9. Infeasibility
Usual causes in `match` mode: the instruments cannot span the target (no underlying/calls for a rising tail, missing strikes at a kink, kink not on the grid); `position_limit` too small. `super` is infeasible only if the tail cannot be dominated; `sub` almost never. Elastic: over/under slack at each grid point and on the tail slope, penalty 1000; shows `portfolio_minus_target` where it misses.

## 10. Report
State: the positions (long/short, units) with their cost, the replication check (payoff at each grid price vs target), and the total cost as "the cheapest portfolio under these quotes". For super/sub, say it is an upper/lower bound on value only at the grid points listed. Duals: "one more unit of payoff when the price ends at 105 costs 0.12 today." Always add: calculation, not investment advice; quotes, margin, financing and execution are ignored.

## 11. Variants
- Bounds on value: run `super` and `sub` together for a no-arbitrage price range.
- Transaction costs: use bid/ask (included).
- Limit number of instruments used: MILP with binaries (not in template).
- Minimise worst-case tracking error instead of exact match: elastic with a high penalty.
- Digital payoffs between grid points: add more grid points around the jump.
