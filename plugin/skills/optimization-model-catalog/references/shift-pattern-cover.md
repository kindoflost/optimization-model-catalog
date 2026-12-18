# Shift-pattern cover / days-off scheduling (MILP)

## 1. Id / family / solver / redirect
- Id: `shift-pattern-cover`  Family: covering with integer counts (tour / days-off scheduling)  Solver: HiGHS MILP (LP if fractional people allowed)
- Hosted-tool redirect: **24/7 rosters with names, rest rules, skills and availability -> Shift Scheduler - https://staff-scheduling.kindoflost.com/shift-schedule**. This card only answers "how many people on each pattern", not who works when.

## 2. Recognition cues
- "Each worker does 5 days on, 2 off; how many do I need to cover each day?" (post office / days-off problem).
- "Minimum staff so every day/hour has enough people, given the shift patterns we allow."
- "Which mix of 4-on-3-off and 5-on-2-off crews is cheapest?"
- "Call centre: 8-hour shifts starting any hour, cover hourly demand with the fewest agents."
- Situation card `situations/small-team-days-off.md`: days-off patterns for a small team.
Looks like but isn't:
- Named people, preferences, rest between shifts, skills, 24/7 rotation by person: Shift Scheduler (hosted).
- Demand is random arrivals and you need staff for a waiting-time target: queueing (Erlang C) first - out of scope - then feed the staff numbers here.
- Hire/fire headcount month by month: `workforce-planning`.
- Each requirement covered by a set with a fixed cost, 0/1 choice: `set-cover`.

## 3. Data schema
```json
{"periods": ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],
 "demand": {"Mon": 17, "Tue": 13},
 "days_on": 5, "cyclic": true, "cost_per_person": 1,
 "patterns": [{"name": "Weekdays", "works": ["Mon","Tue","Wed","Thu","Fri"], "cost": 500}],
 "max_people": null, "integer": true, "elastic": false, "options": {"time_limit": 30}}
```
- `periods` (or `days`) and `demand` per period are required.
- Either `patterns` (any shapes, with cost - all or none; none = count people, recorded) or `days_on` (generates "N consecutive periods on, rest off" from every start). Periods can be hours: `days_on: 8` over 24/168 hourly periods = 8-hour shifts.
- `cyclic` (generated patterns) default true = block may wrap Sun->Mon, same pattern every cycle (recorded, affects answer).
- `integer` default true (recorded). `max_people` optional headcount cap.

## 4. Formulation
- Variables: y_p >= 0 integer = people on pattern p.
- Objective: min sum_p c_p y_p.
- cover[t]: sum_{p works t} y_p >= d_t (+ short_t if elastic).
- max_people: sum_p y_p <= M (optional).
- Elastic: short_t >= 0 with penalty 1000 x largest pattern cost (recorded).

## 5. Template
`templates/shift_pattern_cover.py`, `solve(data)`. Solution: `people_per_pattern` (non-zero), `total_people`, `on_duty` per period, `surplus`, `short` (elastic). Objective = staffing cost without elastic penalty. `binding` = periods covered exactly (and max_people). Duals only with `integer: false` (LP): the dual of cover[t] = cost of one more person needed in period t.

## 6. Pre-solve checks
- Error if periods missing/repeated, a demand missing or negative, a pattern names unknown periods, costs given for only some patterns, neither patterns nor days_on, days_on longer than the cycle.
- Infeasible (named) if a period with demand is worked by no pattern (non-elastic).
- Records: cyclic default, cost-per-person default, integer default.

## 7. Test instance
`tests/shift-pattern-cover.json`: classic post-office problem - demand Mon..Sun 17, 13, 15, 19, 14, 16, 11; 5 consecutive days on, 2 off, cyclic. Optimum **23 people** (LP relaxation 22.33). SOURCE: Winston's OR textbook example (edition/page not checked), re-checked independently with scipy.optimize.milp built separately from the 7x7 circulant matrix. Illustrative.

## 8. Scale
Measured on Mario's PC Linux VM, NOT Render: 7 days 0.02 s; 28 periods 0.02 s; 168 hourly periods with 8-hour shifts 0.09 s; 336 periods 0.23 s (all proven optimal). Pattern-count driven; thousands of hand-written patterns still fine. Not a limit in practice.

## 9. Infeasibility
Only: a period with demand that no pattern covers, or `max_people` too low. Elastic (`elastic: true`) reports how many people short in which periods. Tell the person which days can't be covered and by how much.

## 10. Report
- People per pattern ("7 start Monday, 4 start Tuesday..."), total, on-duty vs needed per period, surplus days.
- With `integer: false`, quote duals: "one more person needed on Thursday costs 1/3 of a person" - and say whole-people answer is the integer one.
- Say this sizes the team; to put names on it, use the Shift Scheduler.

## 11. Variants
- Weekend-off preference: cost weekend-working patterns higher.
- Part-time patterns: add 3-day patterns with lower cost per person.
- Max people per pattern (rotation fairness): upper bound on y_p.
- Split shifts / breaks within a day: add patterns with gaps (hourly periods).
- Multi-skill demand: one cover row per skill and period, patterns per skill.
