# Fund known future payments at least cost today (tuition, pension, settlement)

## 1. Id / engines / redirect
- Id: `fund-future-payments`  Engines: `cash-flow-matching`  Hosted-tool redirect: none (retirement withdrawals with taxes: Roth Conversion Calculator https://roth-conversion-calculator.kindoflost.com)

## 2. In their words
- "Four years of tuition, about 30k dollars a year rising. What bonds do I buy today so the money is there each fall?"
- "Build a Treasury ladder that pays our pension checks for the next 10 years."
- "The settlement pays out on fixed dates; what is the cheapest way to pre-fund it?"
- "I don't want to sell anything early; just hold to maturity and pay the bills."
- "Can I buy whole 1,000 dollars bonds only?"
Looks like but isn't:
- Retirement spending plan with taxes and Roth conversions: Roth Conversion Calculator (hosted).
- Picking bonds for best return or least risk: out of scope: nonlinear (mean-variance).
- Matching duration instead of cash: out of scope here (immunisation; say so).
- Hedging a payoff at one future date with options: `payoff-replication` / situation `build-options-payoff`.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Whole bonds only | `integer_units: true` (MILP, no discount-factor duals) | template field |
| Face value per bond (1,000 not 100) | `face` per bond | template field |
| Limit per issue or per issuer | `max_units` per bond (per issuer across several bonds: custom row sum x_j <= cap) | template field |
| Cash already set aside | `initial_cash` | template field |
| Leftover cash earns something | `reinvest_rate` (per period) | template field |
| Payments rise with inflation | Scale each liability by their assumed growth before entry (their assumption; collect it) | data prep |
| Semester payments / uneven dates | Use equal periods (e.g. half-years) with zero liabilities in gaps; convert coupon_rate to per-period | data prep |
| Bond pays twice a year | Use half-year periods and half the annual coupon | data prep |
| Bonds that mature after the last payment | Allowed, but cash after the last period is ignored (template warns) | template field |
| Selling bonds before maturity | Sale variables with a price curve; not in template, send the extended model to `solve` as algebraic text | custom model |
| Borrowing to bridge a gap | debt_t with interest in each balance row; not in template | custom model |
| Taxes on coupons, account type | The person's tax rule, collect it; net coupons before entry only if they give the rate | data prep |
| Default risk / credit quality limits | Cap lower-quality bonds with `max_units`; pricing default risk is out of scope | out of scope |

## 4. Data to collect
- Payment schedule: amount and date of each payment **must ask**.
- Candidate bonds/CDs/Treasuries with price, coupon, maturity, face, and quantity available **must ask; never quote market prices from memory**.
- Rate on idle cash between dates; cash on hand now.
- Whole bonds or fractional; any issuer limits.
- Tax situation if coupons are taxed (their rule, collect it).

## 5. Mapping to the engine input
- `liabilities` = list of payment amounts for periods 1..T (equal-length periods).
- Each candidate = a bond with `price`, `coupon_rate` (per period, fraction of face), `maturity` (period number), `face`, optional `max_units`.
```json
{"liabilities": [30000, 30000, 31000, 32000],
 "bonds": [
  {"name": "T-1y zero", "price": 962, "coupon_rate": 0.0,   "maturity": 1, "face": 1000},
  {"name": "T-2y 3%",   "price": 985, "coupon_rate": 0.03,  "maturity": 2, "face": 1000},
  {"name": "T-3y 3.5%", "price": 980, "coupon_rate": 0.035, "maturity": 3, "face": 1000},
  {"name": "Corp-3y 5%","price": 1010,"coupon_rate": 0.05,  "maturity": 3, "face": 1000, "max_units": 10},
  {"name": "T-4y 4%",   "price": 978, "coupon_rate": 0.04,  "maturity": 4, "face": 1000}],
 "reinvest_rate": 0.02, "initial_cash": 0, "integer_units": true}
```
Runs: status optimal, objective 111015 (40 x 1y zero, 15 x 2y, 29 x 3y, 30 x 4y; surplus 12665 carried after year 1). Same data with `integer_units: false`: status optimal, objective 110642.90, duals (today's cost of 1 dollars due) 0.962, 0.928, 0.883, 0.834 for years 1-4. Prices are illustrative, not market data.

## 6. Check back with the person
- Exact payment dates and amounts, and how much they rise each year (your assumption)?
- Whole bonds only? Any limit per issuer or on corporate bonds?
- What does idle cash earn between payments?
- Will you ever sell early, or strictly hold to maturity?
- Are coupons taxed in this account? (Your rule; give the rate if so.)

## 7. Report in their terms
- Shopping list: bond, how many, face amount, cost; total to invest today.
- Year-by-year table: money coming in vs payment, surplus carried.
- From the fractional run: "each extra 1,000 dollars due in year 4 costs about 834 dollars today."
- What is ignored: early sale, default, taxes unless entered, reinvestment beyond the stated rate.
- Calculation aid, not investment, tax or legal advice.

## 8. When to switch
- Cash-flow-matching card: 500 bonds x 40 periods in about 0.02 s (measured); thousands of bonds fine; `integer_units` slows it (a few hundred bonds fine, estimate).
- Retirement withdrawals with taxes: Roth Conversion Calculator.
- Return/risk trade-off or duration immunisation: out of scope.
- Selling early or borrowing: custom model above.

Calculation aid, not investment, tax or legal advice.
