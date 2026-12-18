# Prediction-market and sportsbook arbitrage across venues

## 1. Id / engines / redirect
- Id: `betting-market-arbitrage`  Engines: `arbitrage-dutch-book`  Hosted-tool redirect: none (DFS lineups: DFS Lineup Optimizer https://nhl-lineup-optimizer.kindoflost.com)

## 2. In their words
- "Kalshi has Team A Yes at 50 cents and a sportsbook has Team B at +115. Is that a lock?"
- "Polymarket and Kalshi disagree on the election market; can I buy both sides for under a dollar after fees?"
- "The book limits me to 200 dollars on this line. How much of each do I put on?"
- "All the Yes prices in this multi-outcome market add up to 0.96; how much can I lock in?"
- "If the game is postponed the book voids but the exchange may settle differently. Does the arb survive?"
Looks like but isn't:
- "I think this side is underpriced; how much should I bet?" (edge, Kelly): out of scope: stochastic/nonlinear, and advice.
- Daily fantasy lineups: DFS Lineup Optimizer (hosted).
- Building a given payoff from options: `payoff-replication` / situation `build-options-payoff`.
- Parlays or overlapping markets where outcomes are not one exclusive list: list the joint states first; if that is not possible, out of scope.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Flat fee per contract | `fee` per contract or top level | template field |
| Fee as % of winnings (buy side) | Lower the payoff in the winning state: 1 - f x (1 - ask). The person's venue fee formula; collect it, do not assume one | data prep |
| Fee formula with rounding or caps | The person's venue rule; approximate as a flat per-contract fee and say so | data prep |
| Sportsbook decimal odds o, stake limit L | Contract with `ask` 1 (one dollar staked), payoff o in the winning state, `max_size` L | data prep |
| American odds (+115 / -130) | Convert to decimal first: +115 -> 2.15, -130 -> 1 + 100/130 | data prep |
| Size or liquidity limits | `max_size` per contract, `default_max_size` | template field |
| Total money available | `budget` (net cash paid up front) | template field |
| Selling / laying a side | Give a `bid`; without it only buying is allowed | template field |
| Settlement-rule mismatch (void, postponement, different resolution source) | Add each mismatch case as its own state and give each contract its payoff there: refund = stake back, the other venue's rule as the person reads it | data prep |
| Money locked until settlement | Add the cost of capital per contract to `fee` | data prep |
| Cap per venue (exposure, account balance) | Row sum_{j in venue} (ask_j + fee_j) buy_j <= cap_v; not in template, send the extended model to `solve` as algebraic text | custom model |
| Whole contracts / minimum bet | Integer buy_j; not in template | custom model |
| One-time withdrawal or deposit fee per venue | Binary per venue with fixed cost; not in template | custom model |
| Price moves while placing legs, account limits, counterparty failure | Execution and counterparty risk | out of scope |
| Whether a venue is legal or allowed for them | The person's rule; collect it, not a calculation | out of scope |

## 4. Data to collect
- The exact event and the full list of outcomes that can happen, including void/postponed cases **must ask**.
- For each venue and leg: price (ask, and bid if they can sell), fee rule, size limit **must ask; never quote live prices**.
- Each venue's settlement rule for every case, in the person's reading **must ask**.
- Money available per venue and in total.

## 5. Mapping to the engine input
- `states` = every way the event can end, including mismatch cases.
- Exchange contract: ask + fee, payoff 1 in its winning state (and refund value in void states).
- Sportsbook bet: ask 1 per dollar staked, payoff = decimal odds in its winning state, 1 in void states.
```json
{"states": ["Team A wins", "Team B wins"], "fee": 0,
 "contracts": [
  {"name": "Exchange 1: A-Yes", "ask": 0.50, "fee": 0.01, "pays_in": ["Team A wins"], "max_size": 300},
  {"name": "Exchange 2: B-Yes", "ask": 0.47, "fee": 0.01, "pays_in": ["Team B wins"], "max_size": 300},
  {"name": "Book Z: B moneyline, 1 dollars stake at 2.15", "ask": 1.0, "fee": 0, "payoff": {"Team B wins": 2.15}, "max_size": 200}]}
```
Runs: status optimal, objective 7.465 (buy 300 A-Yes, stake 139.53 dollars on Book Z; pays 300 either way for 292.53; A-Yes at its size cap).

Same venues with a third state "Game voided" (Exchange 1 refunds 0.50 per contract, Exchange 2 B-Yes pays 0, Book Z refunds the stake): payoffs `{"Team A wins": 1, "Game voided": 0.50}`, `{"Team B wins": 1, "Game voided": 0}`, `{"Team B wins": 2.15, "Game voided": 1.0}`. Runs: status optimal, objective 0, no arbitrage (the fee is lost on a void), implied probabilities 0.153 / 0.133 / 0.713 returned as proof. The void rules are illustrative, not any venue's real rule.

## 6. Check back with the person
- What happens on each venue if the event is postponed, cancelled, or resolved by a different source?
- What exactly is the fee: per contract, % of profit, rounded how?
- How much will each venue actually let you put on at this price?
- How much cash do you have on each venue right now?
- Can you place all legs at once, or will prices move between them?

## 7. Report in their terms
- Legs: venue, side, contracts or stake, price, fee.
- Cash out today, payout in every outcome, locked profit in dollars and as % of cash.
- What limits it: "profit stops at 7.47 dollars because Exchange 1 caps you at 300 contracts."
- If none: "no locked profit at these prices and fees"; show implied probabilities as the proof.
- What is ignored: execution, account limits, counterparty, legality, tax.
- Calculation aid, not investment, tax or legal advice.

## 8. When to switch
- Arbitrage card: 2,000 contracts x 6 states in 0.06 s (measured); tens of thousands of contracts and up to about 200 states fine (estimate).
- Per-venue caps, whole contracts, per-venue fixed fees: custom model above.
- Betting on a view (edge, Kelly): out of scope.
- Many linked markets where states cannot be listed: out of scope.

Calculation aid, not investment, tax or legal advice.
