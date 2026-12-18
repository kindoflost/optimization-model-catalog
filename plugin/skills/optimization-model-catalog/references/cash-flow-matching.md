# cash-flow-matching

## 1. Id / family / solver / redirect
- Id: `cash-flow-matching`; family: finance / dedication; solver: HiGHS LP (MILP with `integer_units`)
- Hosted-tool redirect: none

## 2. Recognition cues
- "What is the cheapest set of bonds that pays my liabilities on the dates they are due?"
- "Fund a pension / tuition / structured-settlement payment schedule with bonds."
- "Bond dedication", "immunize by matching cash flows", "build a bond ladder that covers my spending."
- "I need 100 in year 1, 200 in year 2; which bonds should I buy and what does it cost today?"
- "Can I match the payouts exactly instead of using duration matching?"

Looks like but isn't:
- Choosing a portfolio for return vs risk -> out of scope: nonlinear (mean-variance).
- Matching one payoff at future prices with options -> `payoff-replication`.
- Duration/convexity immunisation -> out of scope here (different constraints; mention it).
- Retirement withdrawal / tax planning -> hosted Roth Conversion Calculator https://roth-conversion-calculator.kindoflost.com (taxes), not this.
- Finding mispriced bonds -> `arbitrage-dutch-book`.

## 3. Data schema
Periods are 1..T, equal length; cash flows at period ends; prices paid at time 0.
```json
{"liabilities": [{"period": 1, "amount": 10}, {"period": 2, "amount": 200}],
 "bonds": [{"name": "A", "price": 98, "coupon_rate": 0.05, "maturity": 1, "face": 100, "max_units": 50},
           {"name": "B", "price": 96, "coupon_rate": 0.06, "maturity": 2}],
 "reinvest_rate": 0.02, "initial_cash": 0, "integer_units": false, "elastic": false}
```
`liabilities` may also be a list `[10, 200]` (periods 1..T) or `{"1": 10}`. `coupon_rate` is per period as a fraction of face (required; 0 for zero-coupon). `face` default 100 (recorded). `reinvest_rate` and `initial_cash` default 0 (recorded).

## 4. Formulation
- Sets: periods t=1..T; bonds j with price p_j, face F_j, coupon c_j, maturity m_j.
- Cash flow per unit of bond j in period t: F_j*c_j if t < m_j, F_j*(1+c_j) if t = m_j, else 0.
- Variables: x_j >= 0 (units; integer if `integer_units`), cash_t >= 0 (surplus carried out of period t), uncovered_t >= 0 (elastic only).
- Objective: min sum_j p_j x_j (+ penalty * sum_t uncovered_t).
- Balance, each t: sum_j cf[j,t] x_j + (1+r) cash_{t-1} - cash_t (+ uncovered_t) = L_t, with cash_0 = initial_cash.
- Surplus cash after the last period is left over (cash_T >= 0, not valued).
- No short selling, no borrowing, held to maturity.

## 5. Template
`templates/cash_flow_matching.py`, `solve(data)`. Constraints `liability[t]`; `duals['liability[t]']` = today's cost of one more currency unit of liability in period t (a discount factor).

## 6. Pre-solve checks
- Errors: missing price/coupon_rate/maturity, non-positive price or face, maturity < 1, negative liability, duplicate bond names.
- Warns: bonds maturing after the last liability (their later cash is ignored, no salvage); no bond paying by the first liability date.
- Records assumptions: face 100, reinvest 0%, initial cash 0, hold to maturity.

## 7. Test instance
`tests/cash-flow-matching.json`: liabilities 10 (t1) and 200 (t2), r = 2%, bond A 98 -> 105 at t1, bond B 96 -> 6 at t1, 106 at t2. Optimum 179.97859436 (buy 1.874777 of B only; B's coupon covers t1 and the surplus 1.2487 rolls). SOURCE: hand-checked closed form 96*210.2/112.12 and scipy `linprog` (equality form with cash variables).

## 8. Scale
Estimate: LP of 500 bonds x 40 periods solved in about 0.02 s (measured, dev machine). Thousands of bonds and a few hundred periods are fine; `integer_units` adds branching and is the only way to get slow (estimate: a few hundred bonds fine).

## 9. Infeasibility
Usual causes: no bond pays early enough for an early liability; `max_units` caps too small; all bonds mature after the liability date. Elastic: `uncovered[t]` slack on `liability[t]` at penalty 100 per currency unit (above any cost per unit); the result lists `uncovered_liability` by period.

## 10. Report
Show a table: bond, units to buy (and face amount), cost; total cost today; period-by-period inflows vs liabilities, with surplus carried. Say: "Each extra 1,000 you must pay in period 2 costs about 853 more today" (dual x 1000). If cost per unit of liability in period t is above 1/(1+market rate) to the power t, say matching is expensive there.

## 11. Variants
- Whole bonds only: `integer_units: true`.
- Borrowing allowed at rate b: add debt_t with interest (not in template).
- Sell before maturity at a given price curve: add sale variables (not in template).
- Multiple currencies or inflation-linked liabilities: scale amounts first.
- Minimise cost with tolerance for early funding of surplus: set r higher.
