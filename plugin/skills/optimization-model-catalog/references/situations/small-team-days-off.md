# Small team: how many people on which days-off pattern

## 1. Id / engines / redirect
- Id: `small-team-days-off`  Engines: `shift-pattern-cover`  Hosted-tool redirect: Shift Scheduler - https://staff-scheduling.kindoflost.com/shift-schedule (when they need NAMES on a roster, 24/7 shifts, rest rules, skills, vacations)

## 2. In their words
- "The shop is open Monday to Saturday, Saturday is crazy; how many people do I need and which days off do I give them?"
- "Clinic front desk needs 3 on Mondays, 2 midweek; everyone gets two days off."
- "Can I cover the weekend with part-timers instead of another full-timer?"
- "Who gets which day off so we are never short?" (pattern counts first, then names)
- "Cheapest mix of full-time and part-time."
Looks like but isn't:
- Named roster, nights, rest hours, skills, 24/7: Shift Scheduler (hosted) / `shift-scheduler`.
- Headcount to hire month by month: `workforce-planning`.
- Staff needed for a waiting-time target from random arrivals: `queue-sizing-boundary` first, then here.
- Splitting people into balanced teams: Balanced Group Maker.

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Closed days | leave them out of `periods` | data prep |
| Allowed day-off combos | list each as a pattern in `patterns` (`works` = days worked) | template field |
| Simple "5 on, 2 off in a row" | `days_on` (+ `cyclic`) | template field |
| Part-timers | extra patterns with fewer days and lower `cost` | template field |
| Weekend-off is a perk / Saturday off is costly | raise that pattern's `cost` | template field |
| Headcount cap | `max_people` | template field |
| Not enough people possible | `elastic: true` -> `short` per day | template field |
| Coverage by hour (opening rush) | periods = hours, patterns = shift blocks | data prep |
| Different demand each week | periods = 14 or 28 days, patterns over the whole cycle | data prep |
| Two skills (pharmacist vs cashier) with separate staff | run once per skill | data prep |
| Cross-trained people counting for either skill | one cover row per skill and period | custom model: y_p,k people of pattern p on skill k; sum_{p works t} y_p,k >= d_t,k; send the extended model to `solve` as algebraic text |
| Max people on one pattern (fairness) | upper bound y_p <= U_p | custom model (not a field); send the extended model to `solve` as algebraic text |
| Who exactly, vacations, requests | named rostering | out of scope here -> Shift Scheduler |

## 4. Data to collect
- Days (or hours) open. Ask.
- People needed each day. MUST ask; never invent.
- Allowed patterns (which days off can go together), part-time options. Ask.
- Cost per pattern (paid days, or wage). Ask; without it the template minimises headcount (recorded).
- Headcount limit, if any.

## 5. Mapping to the engine input
Open days -> `periods`; staff needed -> `demand`; each allowed schedule -> `patterns[]` {name, works, cost}. Example (store Mon-Sat, cost = paid days; Saturday-off pattern priced +0.5 because the owner dislikes it):
```json
{"periods": ["Mon","Tue","Wed","Thu","Fri","Sat"],
 "demand": {"Mon": 3, "Tue": 2, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5},
 "patterns": [
  {"name": "FT off Mon", "works": ["Tue","Wed","Thu","Fri","Sat"], "cost": 5},
  {"name": "FT off Tue", "works": ["Mon","Wed","Thu","Fri","Sat"], "cost": 5},
  {"name": "FT off Wed", "works": ["Mon","Tue","Thu","Fri","Sat"], "cost": 5},
  {"name": "FT off Thu", "works": ["Mon","Tue","Wed","Fri","Sat"], "cost": 5},
  {"name": "FT off Sat", "works": ["Mon","Tue","Wed","Thu","Fri"], "cost": 5.5},
  {"name": "PT Thu-Fri-Sat", "works": ["Thu","Fri","Sat"], "cost": 3},
  {"name": "PT Fri-Sat", "works": ["Fri","Sat"], "cost": 2}
 ]}
```
Runs: status optimal, objective 20 (5 people: FT off Tue, FT off Wed, FT off Thu, PT Thu-Fri-Sat, PT Fri-Sat; one spare on Friday). Same data with `"integer": false`: objective 20, duals Mon-Thu 1, Sat 2, Fri 0.

## 6. Check back with the person
- Are these really the only allowed day-off combinations?
- Is demand the minimum on the floor, including breaks and lunch cover?
- Is the cost per pattern paid days, wages, or a preference score?
- Same pattern every week, or do people rotate?

## 7. Report in their terms
- "Hire/keep 3 full-timers (off Tue, Wed, Thu) and 2 part-timers (Thu-Sat, Fri-Sat)"; on duty vs needed per day; spare people.
- Binding days = exactly covered; with `integer: false`, the dual says what one more person needed that day costs (Saturday: 2 paid days).
- Next step: put names on the patterns with the Shift Scheduler.

## 8. When to switch
- Engine card scale: "168 hourly periods with 8-hour shifts 0.09 s; 336 periods 0.23 s"; size is not a limit.
- Names, rest rules, 24/7, skills per person, vacations: Shift Scheduler. Monthly hiring: `workforce-planning`. Random arrivals and waiting times: `queue-sizing-boundary`.
