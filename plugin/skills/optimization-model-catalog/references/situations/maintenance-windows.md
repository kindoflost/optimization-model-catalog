# Maintenance windows for vehicles or aircraft: bays, crews, due limits, flights

## 1. Id / engines / redirect
- Id: `maintenance-windows`  Engines: `parallel-machines` (one visit per vehicle, any free bay), `job-shop` (work order passes through several bays/crews in order) (+ time-indexed custom model for crews and calendars)  Hosted-tool redirect: none (multi-task projects with crews: Project Scheduler - https://gantt.kindoflost.com)

## 2. In their words
- "Five planes are coming due for 100-hour inspections; we have two hangar bays; when does each go in?"
- "Truck 12's PM is due in 3 days and it's booked on a run Thursday."
- "Bay 2 is taken Monday morning by an outside job."
- "The engine swap can only be done in Bay 1 (the one with the hoist)."
- "Inspection first, then repairs, then a test run with a different crew."
Looks like but isn't:
- How often to do maintenance (intervals, failure risk): out of scope (reliability / replacement models, simulation).
- Routing technicians to field sites: Fleet Route Optimizer - https://routing.kindoflost.com.
- Assigning mechanics to shifts with rest rules: Shift Scheduler.
- Big overhaul with many dependent tasks: Project Scheduler (hosted).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Hangar bays / service lanes | `machines` | template field |
| Work duration | `jobs[].duration` (whole units, e.g. 8-h shifts); per bay if bays differ: {bay: time} | template field |
| Vehicle not back until | `release` | template field |
| Must be back for a booked flight/run | `deadline` (hard) | template field |
| Planned return date (soft) | `due` + `weight` (how costly a day late is) | template field |
| Due in flight hours / km, not dates | convert: date = now + remaining hours / planned hours per day (person's utilisation, collect it) | data prep |
| Legal/OEM limit can't be exceeded | `deadline`; `elastic: true` only to show the gap, never as a plan | template field |
| Only some bays can do the job | `jobs[].machines` | template field |
| Bay blocked some days | dummy job, `machines` [that bay], `release` start, `deadline` end, `weight` 0 | data prep |
| Several steps in order (inspect -> repair -> test) | `job-shop` `operations` | template field |
| Crew limit across bays (2 crews, 3 bays) | cumulative resource | custom model: CP-SAT AddCumulative(intervals, crew_j, Crews), or time-indexed sum_{j active at t} crew_j <= Crews_t; send the extended model to `solve` as algebraic text |
| Aircraft away on flights in several gaps | allowed windows per vehicle | custom model: time-indexed x_jt (start j at t) only for t with [t, t+p_j) inside a free window; send the extended model to `solve` as algebraic text |
| Shop closed nights/weekends | count only working shifts in the time unit, or dummy jobs on every bay | data prep |
| Parts arrive later | later `release` | template field |
| Combine two checks in one visit | merge into one job | data prep |

## 4. Data to collect
- Vehicles/aircraft with the check due and work content (duration). MUST ask; never invent.
- When each is free (release) and when it must be back (deadline from the flight/run schedule). MUST ask.
- Due limits in hours/km plus planned utilisation per day. Ask.
- Bays, which jobs each bay can do, blocked periods. Ask.
- Crews per shift and crew needed per job (if crews are the limit -> custom model).
- Cost of a late return (weights). Ask.

## 5. Mapping to the engine input
Bays -> `machines`; each visit -> `jobs` {duration, release, due, deadline, weight, machines}; booked bay time -> dummy job. Example (`parallel-machines`, time unit = 8-h shift, Bay 2 booked shifts 0-2, engine swap only in Bay 1):
```json
{"machines": ["Bay-1", "Bay-2"],
 "jobs": [
  {"name": "N101 100h check", "duration": 2, "release": 0, "deadline": 4, "due": 3, "weight": 3},
  {"name": "N102 annual", "duration": 4, "release": 1, "deadline": 8, "due": 6, "weight": 2},
  {"name": "N103 100h check", "duration": 2, "release": 3, "deadline": 7, "due": 5, "weight": 3},
  {"name": "N104 engine swap", "duration": 5, "release": 0, "deadline": 9, "due": 9, "weight": 1, "machines": ["Bay-1"]},
  {"name": "N105 100h check", "duration": 2, "release": 2, "deadline": 9, "due": 6, "weight": 3},
  {"name": "BAY-2 booked", "duration": 2, "release": 0, "deadline": 2, "due": 2, "weight": 0, "machines": ["Bay-2"]}
 ],
 "objective": "weighted_tardiness"}
```
Runs: status optimal, objective 22 (Bay 1: N104, N103, N105; Bay 2: booked, N101, N102; every deadline met, four with zero slack).

## 6. Check back with the person
- Are deadlines true limits (flight booked, legal limit) and dues just targets?
- Planned hours per day used to turn hour limits into dates?
- Are crews or bays the real bottleneck? (Crews -> custom model.)
- Can work be split across visits or done overnight?

## 7. Report in their terms
- Bay calendar (date/shift in, out) per aircraft/vehicle; late returns vs planned and weighted total.
- `binding` deadlines = aircraft returned exactly on time for their flight: any slip cancels a flight.
- What-if: a third bay, one more crew, moving one flight; re-solve and quote the change (no shadow prices, CP).
- Infeasible -> rerun elastic to show which deadline and by how much; then the person must move a flight or add capacity.

## 8. When to switch
- Engine card scale: parallel-machines "60x5 6.4 s (proven)", "100x10 hit 30 s"; job-shop "10x10 0.6 s", "15x15 hit 30 s". Tardiness objectives are harder.
- Crew limits, multiple availability windows -> custom CP-SAT / time-indexed model. Many dependent tasks per overhaul -> Project Scheduler. Maintenance intervals under failure risk -> out of scope (reliability models, simulation).
