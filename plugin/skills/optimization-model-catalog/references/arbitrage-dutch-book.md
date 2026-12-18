# arbitrage-dutch-book

## 1. Id / family / solver / redirect
- Id: `arbitrage-dutch-book`; family: finance / betting; solver: HiGHS LP
- Hosted-tool redirect: none
- This is a calculation tool, not betting or investment advice.

## 2. Recognition cues
- "Two sites quote different odds on the same game; is there a guaranteed profit?"
- "The Yes prices of all outcomes add up to less than 1; how much can I lock in?"
- "Is there a Dutch book in this prediction market?"
- "Can I hedge across sportsbooks so I win whatever happens?"
- "I buy on one exchange and sell on another; do fees kill it?"
- "Given these contracts and prices, prove nobody can make risk-free money."

Looks like but isn't:
- Betting on what you think is likely (edge, Kelly sizing) -> out of scope: stochastic/nonlinear.
- Cheapest portfolio matching a target payoff -> `payoff-replication`.
- Picking DFS lineups -> hosted DFS Lineup Optimizer https://nhl-lineup-optimizer.kindoflost.com.
- Outcomes that are not mutually exclusive and exhaustive (parlays, overlapping seasons) -> list the joint states first; if impossible, out of scope.
- Arbitrage over time or with liquidity that moves -> out of scope: dynamic.

## 3. Data schema
Money in one currency. Exactly one state happens.
```json
{"states": ["A wins", "B wins", "Draw"],
 "contracts": [
   {"name": "AB", "ask": 0.55, "pays_in": ["A wins", "B wins"], "amount": 1, "fee": 0.01, "max_size": 100},
   {"name": "Draw@X", "ask": 0.45, "bid": 0.40, "payoff": {"Draw": 1}}],
 "fee": 0.01, "default_max_size": 100, "budget": null, "allow_short_at_price": false}
```
`payoff` is a dict by state, or a list in state order, or use `pays_in` (+ `amount`, default 1). `price` = `ask` if only one is given. Selling needs a `bid` (or `allow_short_at_price`). `fee` is per contract traded, each side.

## 4. Formulation
- Variables: buy_j in [0, cap_j], sell_j in [0, cap_j] (only where a bid exists), g free.
- Upfront cash C = sum_j (ask_j + fee_j) buy_j - sum_j (bid_j - fee_j) sell_j.
- Payoff in state s: P_s = sum_j pay[j,s] (buy_j - sell_j).
- Constraint, each state: P_s - C - g >= 0 (`state[s]`); optional `budget`: C <= budget.
- Objective: max g, the guaranteed profit.
- g >= 0 always (do nothing). If max g above 0 there is an arbitrage; if 0, none exists.
- Certificate when g = 0: a second LP finds state probabilities q >= 0, sum 1, with E_q[pay_j] <= ask_j + fee_j and >= bid_j - fee_j for every contract (Farkas). These are returned as `implied_probabilities`.
- Size caps are needed or profit is unbounded (scale), so they are part of the answer.

## 5. Template
`templates/arbitrage_dutch_book.py`, `solve(data)`. Returns `arbitrage_found`, `buy`, `sell`, `upfront_cash_paid`, `payoff_by_state`, `profit_by_state`, `at_size_cap`; objective = guaranteed profit. `duals['state[s]']` are weights on the worst states (absolute values sum to 1).

## 6. Pre-solve checks
- Errors: no payoff, payoff naming an unknown state, list of the wrong length, negative price or fee, bid above ask, duplicate names, non-positive max_size.
- Warns: contract priced above its best payoff; a state no contract pays in.
- Records: default size cap (profit scales with it), default fee 0, sell only with a bid, one state occurs, not advice. `elastic` is accepted and ignored (note recorded).

## 7. Test instance
`tests/arbitrage-dutch-book.json`: states A, B, C; contracts AB 0.55, C 0.32 (cap 200), A 0.30, B 0.30, C2 ask 0.45 / bid 0.40; fee 0.01; cap 100. Optimum 17. SOURCE: hand-checked (100 sets of AB + C cost 0.89 for 1: 11; second 100 C vs selling 100 C2: 0.39 - 0.33 = 0.06 each: 6) and scipy `linprog` matrix form (17.0). Verified that raising prices removes the arbitrage and the template returns objective 0 with implied probabilities (0.31, 0.31, 0.38).

## 8. Scale
Measured: 2,000 contracts x 6 states solved in 0.06 s (dev machine). Estimate: tens of thousands of contracts and up to about 200 states are fine; state count (rows) matters more than contracts.

## 9. Infeasibility
Normally never infeasible (the empty portfolio works). A negative `budget` (demanding net cash in) can make it infeasible; reported as status infeasible. If a result looks "too good", causes are: states not truly exclusive and exhaustive, a payoff typo, or stale quotes. Elastic is not applicable.

## 10. Report
If arbitrage: list trades (buy N of X at ask, sell M of Y at bid), cash paid today, payoff in every state, guaranteed profit and which positions hit their size cap ("profit is limited by the 100-contract cap on AB, not by price"). Say fees were included and what was ignored (counterparty, settlement rules, price moves, limits). If none: "No guaranteed profit at these quotes and fees" and show implied probabilities as proof. Dual meaning: states with large weight are the ones where the book is tight. Always say: calculation, not advice.

## 11. Variants
- Percentage fees or fee on winnings: replace flat fee with an expression of price/payoff (not in template).
- Limit exposure per venue: add venue budget rows.
- Many mutually exclusive outcomes per market: use `pays_in` to avoid long lists.
- Minimum acceptable profit: add `g >= m` and test feasibility.
- Integer contract sizes: MILP (not in template).
