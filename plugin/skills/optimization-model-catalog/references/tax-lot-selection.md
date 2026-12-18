# Tax-lot selection (MILP)

## 1. Id / family / solver / redirect
- Id: `tax-lot-selection`  Family: selection with piecewise netting (MILP)  Solver: HiGHS MILP
- Hosted-tool redirect: none (Roth questions: Roth Conversion Calculator / Roth vs Traditional Optimizer, see SKILL.md)

## 2. Recognition cues
- "I need 20k dollars from my brokerage account: which lots should I sell to pay the least tax?"
- "Specific-ID vs FIFO: which shares to sell?"
- "I already have short-term gains this year; can my losing lots offset them?"
- "Tax-loss harvesting: which losers to sell?" (`harvest: true`).
- "Some lots are over a year, some not; rates differ."
Looks like but isn't:
- Which assets to buy / portfolio weights with risk: out of scope (quadratic risk) - not this card.
- Year-by-year Roth conversions: Roth Conversion Calculator (hosted).
- Withdraw order across accounts over many years: multi-period planning, not this card.
- Wash-sale repurchase planning: not modeled (warned).

## 3. Data schema
```json
{"lots": [{"name": "A-2019", "shares": 8, "basis_per_share": 40, "term": "long", "price": 100}],
 "price": 100, "cash_needed": 2000, "fee_per_share": 0,
 "rates": {"short": 0.32, "long": 0.15},
 "realized_ytd": {"short": 600, "long": 0}, "carryover_loss": {"short": 0, "long": 0},
 "whole_shares": true, "harvest": false, "elastic": false, "options": {"time_limit": 30}}
```
- `term`: short (held one year or less) or long - the person's data, never guessed. `basis` (total) accepted instead of `basis_per_share`. `price` per lot or one shared price.
- `rates`: the person's own marginal rates as decimals (add state rate in if wanted). Never defaulted: missing rate for a term present = error.
- `realized_ytd`: gains (+) or losses (-) already realized this year; `carryover_loss`: amounts carried in (positive numbers).

## 4. Formulation
- Variables: q_l shares sold (integer if whole shares); P_t, Q_t >= 0 net gain / net loss of term t; b_t binary (net gain side); TX_t >= 0 taxable amount.
- net[t]: sum_{l in t} g_l q_l + base_t = P_t - Q_t, with g_l = price - fee - basis per share.
- P_t <= M b_t, Q_t <= M (1 - b_t) (only one side non-zero).
- Cross-netting: TX_short >= P_short - Q_long; TX_long >= P_long - Q_short.
- cash: sum_l (price - fee) q_l >= cash_needed; cash_cap (harvest false): <= cash_needed + one share's price.
- Objective: min r_short TX_short + r_long TX_long. Reported objective = tax with the sale minus tax without it (can be negative).
- The binaries are needed: with r_short above r_long, tax is not convex in the gains (a long-term loss is worth more once it offsets short-term gains).

## 5. Template
`templates/tax_lot_selection.py`, `solve(data)`. Solution keys: `sell` {lot: shares}, `proceeds`, `gain_by_lot`, `net_short`, `net_long`, `tax_total_year`, `tax_without_sale`, `tax_from_sale`, `shortfall` (elastic). `binding` = `cash` / `cash_cap` when tight. No duals (MILP).

## 6. Pre-solve checks
- Error: missing shares/price/basis/term per lot, missing cash_needed, missing rate for a term present, non-numbers, repeated lot names.
- Infeasible at once: selling everything raises less than needed (amount short given).
- Records: rates above 1 read as percent; fees 0 if not given; realized_ytd / carryover 0 if not given (affects answer); whole shares; harvest false; rules NOT modeled (3,000 dollars ordinary-income loss deduction, carryforward value, NIIT, state specifics unless in the rates, wash sales).

## 7. Test instance
`tests/tax-lot-selection.json`: 5 lots (3 long, 2 short), price 100, raise 2,000, rates 0.32/0.15, 600 short-term gain already realized. Optimum: extra tax -59.20 (sell B-2022 x6, C-2025 x1, D-2026 x5, E-2021 x8: long-term losses offset short-term gains). SOURCE: brute force over all 27,216 whole-share sales in plain Python with the netting rule coded separately. Illustrative numbers, not advice.

## 8. Scale
Measured on Mario's PC Linux VM, NOT Render: 200 lots 0.3 s; 2,000 lots 15 s (whole shares, random data). Real accounts (tens to hundreds of lots) are instant.

## 9. Infeasibility
Only cause: holdings worth less than the cash needed (after fees). Elastic: sells what is needed up to everything, each dollar not raised costs 10 in the objective (recorded); report `shortfall`. Mismatch between `harvest: false` cap and whole shares cannot make it infeasible (cap allows one extra share).

## 10. Report
- Lots and shares to sell, cash raised, gain/loss per lot, net short and long, tax from the sale vs not selling.
- Say plainly: uses the person's own rates and terms; calculation aid, not tax advice; wash-sale and 3,000 dollars deduction not modeled; confirm with a tax professional before trading.
- Value of a change: rerun with `harvest: true` or a different cash amount and quote the tax change.

## 11. Variants
- Several securities: one price per lot (already supported).
- Keep a minimum position: lower bound on shares kept per security.
- Prefer long-term lots on ties: tiny penalty on short-term shares sold.
- Ordinary-income 3,000 dollars loss deduction: extra variable capped at 3,000 at the ordinary rate (not in template).
- Multi-year selling plan: index by year (multi-period).
