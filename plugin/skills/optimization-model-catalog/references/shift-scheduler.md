# Shift Scheduler (redirect card, no template)

## 1. Id / family / solver / redirect
- Id: `shift-scheduler`  Family: staff rostering (people to shifts over days)  Solver: hosted
- Hosted tool: Shift Scheduler - https://staff-scheduling.kindoflost.com/shift-schedule (also an MCP server: `build_shift_roster`)

## 2. Recognition cues
- "Build next month's roster for 14 nurses, 24/7, three shifts."
- "Guards / firefighters / plant crews / help desk: who works which shift each day?"
- "At least 11 hours off between shifts, max 5 nights in a row, skills per shift."
- "Respect vacations and requested days off, keep nights and weekends fair."
Looks like but isn't:
- Only how many people per day-off pattern, no names: `shift-pattern-cover`.
- Headcount to hire per month: `workforce-planning`.
- Classes or exams into time slots: `timetabling`.
- Shift swaps, payroll, time clocks, appointment booking: not optimization; say so.

## 3. Data to collect
- People: name, skills, contracted hours or shift limits, unavailable days.
- Shifts: name, start, end, skill needed.
- Demand: people needed per shift per day (by skill if it matters).
- Rules: minimum rest between shifts, max consecutive days / nights, fairness wishes.
Never invent a demand figure or a rule the person did not state.

## 4. Report
Roster grid (person x day), coverage vs demand, unfilled posts with the rule that blocked them, and what "optimal" means for the result (the tool's objective, not perfection).
