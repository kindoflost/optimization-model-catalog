# Build a target options payoff at least cost

## 1. Id / engines / redirect
- Id: `build-options-payoff`  Engines: `payoff-replication`  Hosted-tool redirect: none

## 2. In their words
- "I want something that pays 10 dollars if the stock ends between 95 and 105, nothing otherwise. Cheapest way with listed calls?"
- "Replicate this structured note's payoff from the option chain and tell me what it's really worth."
- "Cheapest way to be covered at least this much at every price at expiry."
- "Can I build a digital with vanillas, and what does it cost with the spread?"
- "What's the price range for this payoff given today's bids and asks?"
Looks like but isn't:
- "Which options should I buy because I think it will go up": advice, out of scope.
- Free money across quotes: `arbitrage-dutch-book` / situation `betting-market-arbitrage`.
- A schedule of payments on several dates: `cash-flow-matching` / situation `fund-future-payments`.
- Delta hedging over time, path-dependent payoffs (barriers, Asians): out of scope: dynamic/stochastic.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Bid/ask spread | `bid`, `ask` per instrument (buy at ask, sell at bid) | template field |
| "At least this payoff" vs exact | `mode`: `super` (>= target, min cost), `match`, `sub` (<= target, max value) | template field |
| Price range for the payoff | Run `super` and `sub`; the two objectives bracket it | template field |
| Behaviour above the highest price | `tail_slope` | template field |
| Cap on contracts per leg | `position_limit` (same cap for every instrument) | template field |
| Custom payoff shape | `target` as a list, one value per `grid` point (ascending; include 0 and every strike) | template field |
| Contract multiplier (one contract = 100 shares) | Work per share: quote prices per share and divide the result by the multiplier for contract counts | data prep |
| Whole contracts only | Integer n_i with long_i - short_i = n_i / multiplier; not in template, send the extended model to `solve` as algebraic text | custom model |
| Use at most k legs | Binary b_i, long_i + short_i <= M b_i, sum b_i <= k; not in template | custom model |
| Commissions per contract | Add the commission to ask and subtract from bid before entry | data prep |
| Digital jump between grid points | Add grid points on both sides of the jump | data prep |
| Dividends, early exercise of American options, margin | Ignored by the model; out of scope (pricing model needed) | out of scope |
| Different expiries in one portfolio | Out of scope: static replication is for one expiry | out of scope |

## 4. Data to collect
- Target payoff at expiry: shape and amounts, or a table by stock price **must ask**.
- Option chain for that expiry: strikes, bids, asks (and stock, bond/cash price) **must ask; never quote market prices from memory**.
- Exactly / at least / at most; size limits; commission per contract; contract multiplier.
- Whether whole contracts are required.

## 5. Mapping to the engine input
- `grid` = 0, every strike, and a far point; `target` = payoff per grid point (per share).
- Each listed option = instrument with type, strike, bid, ask (per share).
```json
{"grid": [0, 85, 90, 95, 100, 105, 110, 115, 150],
 "instruments": [
  {"name": "Bond", "type": "bond", "price": 1.0, "face": 1},
  {"name": "Stock", "type": "underlying", "price": 100},
  {"name": "C85",  "type": "call", "strike": 85,  "bid": 16.1, "ask": 16.3},
  {"name": "C90",  "type": "call", "strike": 90,  "bid": 11.9, "ask": 12.1},
  {"name": "C95",  "type": "call", "strike": 95,  "bid": 8.3,  "ask": 8.5},
  {"name": "C100", "type": "call", "strike": 100, "bid": 5.4,  "ask": 5.6},
  {"name": "C105", "type": "call", "strike": 105, "bid": 3.2,  "ask": 3.4},
  {"name": "C110", "type": "call", "strike": 110, "bid": 1.7,  "ask": 1.9},
  {"name": "C115", "type": "call", "strike": 115, "bid": 0.8,  "ask": 1.0}],
 "target": [0, 0, 0, 10, 10, 10, 0, 0, 0],
 "mode": "super", "tail_slope": 0, "position_limit": 50}
```
Runs: status optimal, objective 5.0 per share: long 2 C90, short 2 C95, short 2 C105, long 2 C110 (pays 10 from 95 to 105, 0 at 90 and 110). With 100-share contracts, a 1,000 dollars payout (10 x 100) is 2 contracts per leg and costs 5.0 x 100 = 500 dollars. Prices are illustrative.

## 6. Check back with the person
- Exactly this payoff, or at least this (cheapest cover)?
- What should happen between the grid prices (e.g. at 92.5)? Exact only at grid points.
- Same expiry for everything? American or European options?
- Whole contracts? Commission per contract? Any leg limit?
- Are these live bid/ask quotes, and from when?

## 7. Report in their terms
- Legs: buy/sell, strike, contracts; cost per share and per contract set.
- Payoff check table at each grid price vs target.
- Duals: price today of one extra 1 dollars of payoff if the stock ends at a given level (e.g. 0.18 at 95 and at 105 in this run).
- In super mode: "an upper bound on value at the grid points, under these quotes."
- What is ignored: margin, financing, dividends, early exercise, execution.
- Calculation aid, not investment, tax or legal advice.

## 8. When to switch
- Payoff-replication card scale is an estimate, not measured: 100 instruments x 500 grid points in a few seconds; up to about 2,000 x 2,000 under 60 s but untested.
- Whole contracts or leg limits: custom model above.
- Several expiries, paths, dynamic hedging: out of scope.
- Arbitrage in the quotes themselves: `arbitrage-dutch-book`.

Calculation aid, not investment, tax or legal advice.
