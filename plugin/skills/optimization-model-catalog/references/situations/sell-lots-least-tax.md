# Raise cash from a brokerage account with the least capital-gains tax

## 1. Id / engines / redirect
- Id: `sell-lots-least-tax`  Engines: `tax-lot-selection`  Hosted-tool redirect: none (Roth conversions in retirement: Roth Conversion Calculator - https://roth-conversion-calculator.kindoflost.com; Roth vs traditional saving: Roth vs Traditional Optimizer - https://roth-vs-traditional-calculator.kindoflost.com)

## 2. In their words
- "I need 5,000 dollars for a roof; which shares do I sell to pay the least tax?"
- "My broker lets me pick lots (specific ID); FIFO would sell my oldest, cheapest shares."
- "I already took short-term gains this year; can my losers offset them?"
- "Some lots are under a year, some over; my rates differ."
- "Should I sell a bit more of the losers to harvest losses?"
Looks like but isn't:
- What to buy, portfolio weights with risk: out of scope (quadratic risk model).
- Withdrawal order across IRA / Roth / taxable over many years: multi-period planning, not this card; Roth questions -> hosted Roth tools.
- Wash-sale repurchase planning: not modeled.
- Exact tax return computation: not this card (calculation aid only).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Several funds/stocks, different prices | `lots[].price` per lot | template field |
| Held one year or less vs longer | `lots[].term` short/long - the person's rule and data, collect it | template field |
| Average cost from broker statement | `basis` (total) or `basis_per_share` | template field |
| Their tax rates | `rates` {short, long} as decimals, state folded in if they want - collect, never default | template field |
| Gains/losses already this year | `realized_ytd` {short, long} | template field |
| Loss carried in from past years | `carryover_loss` {short, long} | template field |
| Commission per share | `fee_per_share` | template field |
| Fractional shares | `whole_shares: false` | template field |
| Harvest losses beyond the cash need | `harvest: true` | template field |
| Not enough to sell | `elastic: true` -> `shortfall` | template field |
| Keep at least N shares of a fund | upper bound on shares sold: lower `shares` on those lots or split the lot | data prep |
| Prefer long-term on ties | tiny penalty on short-term shares sold | custom model: + eps * sum_{l short} q_l; send the extended model to `solve` as algebraic text |
| Ordinary-income loss deduction cap | extra variable capped at the person's limit at their ordinary rate | custom model (person's rule, collect it); send the extended model to `solve` as algebraic text |
| Wash-sale rule, NIIT, state specifics | not modeled (warned) | out of scope - confirm with a tax professional |
| Sell over several years | index sales by year | custom model (multi-period); send the extended model to `solve` as algebraic text |

## 4. Data to collect
- Each lot: name, shares, cost basis, short/long (their holding-period rule and dates), current price. MUST ask; never invent.
- Cash needed (after fees). MUST ask.
- Their marginal short- and long-term rates. MUST ask; never default.
- Gains/losses already realized this year and carryovers. Ask; they change the answer.
- Fees; whole shares; harvest or not.

## 5. Mapping to the engine input
Broker lot list -> `lots`; amount -> `cash_needed`; rates -> `rates`; year-to-date -> `realized_ytd`. Example (two holdings):
```json
{"lots": [
  {"name": "FUND-2018", "shares": 50, "basis_per_share": 60, "term": "long", "price": 110},
  {"name": "FUND-2025", "shares": 30, "basis_per_share": 120, "term": "short", "price": 110},
  {"name": "STEEL-2021", "shares": 100, "basis_per_share": 45, "term": "long", "price": 38},
  {"name": "STEEL-2026", "shares": 40, "basis_per_share": 30, "term": "short", "price": 38}
 ],
 "cash_needed": 5000, "fee_per_share": 0,
 "rates": {"short": 0.24, "long": 0.15},
 "realized_ytd": {"short": 1200, "long": 0},
 "carryover_loss": {"short": 0, "long": 0},
 "whole_shares": true, "harvest": false}
```
Runs: status optimal, objective -195.12 (sell FUND-2025 x12 and STEEL-2021 x99, raises 5,082; the losses cut this year's tax from 288 to 92.88).

## 6. Check back with the person
- Are the short/long labels right for each lot under their rules (purchase dates)?
- Are the rates their marginal rates, including state if wanted?
- Any gains/losses already realized this year, or carryovers?
- Will they buy the same security back soon (wash-sale risk, not checked)?
- Is selling slightly over the target OK (whole shares)?

## 7. Report in their terms
- Lots and shares to sell, cash raised, gain/loss per lot, net short and long, tax with the sale vs without.
- `binding` `cash` / `cash_cap` shows if the target drives the plan; re-solve with a different amount or `harvest: true` and quote the tax change (no duals, MILP).
- State: uses their own rates and terms; wash sales and loss-deduction limits not modeled.

## 8. When to switch
- Engine card scale: "200 lots 0.3 s; 2,000 lots 15 s"; real accounts are instant.
- Multi-year selling or account withdrawal order -> custom multi-period model; Roth conversions -> Roth Conversion Calculator; buying decisions with risk -> out of scope.

Calculation aid, not investment, tax or legal advice.
