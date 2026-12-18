# Small school: weekly class timetable or exam timetable

## 1. Id / engines / redirect
- Id: `school-timetable`  Engines: `timetabling` (rooms, sizes, availability, slot preferences), `graph-coloring` (only clashes, fewest exam sessions)  Hosted-tool redirect: none

## 2. In their words
- "Year 7 needs 3 maths and 2 science a week; Mr Kim can't teach Mondays; we have two rooms."
- "Fit the end-of-term exams into as few sessions as possible, no student with two at once."
- "The hall holds 30, the classroom 22; the big group can't go in the small room."
- "Prefer core subjects in the morning."
- "Language academy: teachers part-time, groups by level, few classrooms."
Looks like but isn't:
- Only clashes, no rooms or preferences: `graph-coloring` (simpler, faster).
- Staff on shifts over days: `small-team-days-off` / Shift Scheduler.
- Sports fixtures: `league-court-schedule`.
- University-wide timetable with thousands of events: out of scope for this template (say so).

## 3. Messy extras and how to handle them
| extra | how | status |
|---|---|---|
| Teachers / classes can't be in two places | put both in `events[].groups` | template field |
| Lessons per week | `events[].count` | template field |
| Room too small | `rooms[].capacity` + `events[].size` | template field |
| Teacher unavailable | `unavailable` {teacher: [slots]} | template field |
| Event unavailable (gym only Tue) | `unavailable` {event: [slots]} | template field |
| Mornings preferred | `slot_cost` per slot, or per event per slot; `objective` `min_cost` | template field |
| Compact exam period | `objective` `min_slots` | template field |
| Doesn't all fit | `elastic: true` -> `unscheduled` | template field |
| Science must be in the lab | if the lab is the only room big enough, size does it; otherwise forbid other rooms | custom model: x_esr = 0 for r not in allowed rooms of e; send the extended model to `solve` as algebraic text |
| Not the same subject twice a day | copies per day <= 1 | custom model: sum_{copies k, s in day, r} x_ksr <= 1; send the extended model to `solve` as algebraic text |
| Max lessons per day per class | sum over that day's slots <= k | custom model; send the extended model to `solve` as algebraic text |
| Double periods | pair variables on slots s and s+1 | custom model; send the extended model to `solve` as algebraic text |
| Teacher gaps | penalty on idle periods | custom model (harder MILP); send the extended model to `solve` as algebraic text |
| Exams: no student two in a row | penalty on adjacent slots | custom model; send the extended model to `solve` as algebraic text |
| Students choose electives | each student's set -> events sharing that student clash (group per student or per option block) | data prep |

## 4. Data to collect
- Slots (days x periods), rooms with capacity. Ask.
- Every event: who attends (class, teacher), size, lessons per week. MUST ask; never invent.
- Unavailable slots per teacher/class/event. Ask.
- Preferences as costs, or "just fit it". Ask.
- For exams: which students take which exams (clash list).

## 5. Mapping to the engine input
Lesson types -> `events` with `groups` = [class, teacher], `count` = lessons/week; rooms -> `rooms`; availability -> `unavailable`; preferences -> `slot_cost`. Example (3 days x 2 periods, period 2 costs 1):
```json
{"slots": ["Mon-1","Mon-2","Tue-1","Tue-2","Wed-1","Wed-2"],
 "rooms": [{"name": "Room-A", "capacity": 30}, {"name": "Room-B", "capacity": 22}],
 "events": [
  {"name": "Y7-Math", "groups": ["Y7","MsLopez"], "size": 28, "count": 3},
  {"name": "Y8-Math", "groups": ["Y8","MsLopez"], "size": 20, "count": 2},
  {"name": "Y7-Science", "groups": ["Y7","MrKim"], "size": 28, "count": 2},
  {"name": "Y8-Science", "groups": ["Y8","MrKim"], "size": 20, "count": 2},
  {"name": "Y8-English", "groups": ["Y8","MrsDiaz"], "size": 20, "count": 2}
 ],
 "unavailable": {"MrKim": ["Mon-1","Mon-2"], "MrsDiaz": ["Wed-1","Wed-2"]},
 "objective": "min_cost",
 "slot_cost": {"Mon-1": 0, "Mon-2": 1, "Tue-1": 0, "Tue-2": 1, "Wed-1": 0, "Wed-2": 1}}
```
Runs: status optimal, objective 5 (five lessons land in a period-2 slot; Y8 uses all 6 slots, so it is the tight group).

## 6. Check back with the person
- Is every teacher/class listed in `groups` of each lesson they attend?
- Are the room capacities seats, and is the event size the class size?
- Are preferences really costs to trade off, or hard rules?
- Any lessons that must be in a particular room or not twice a day (those need the custom model)?

## 7. Report in their terms
- Grid day x period x room; per-class and per-teacher timetables; slots used or preference cost.
- Binding: full rooms and fully booked groups (here Y8 every slot) show where one more slot or room would help; re-solve to quote it (no duals, MILP).
- Elastic: name lessons left out and the overloaded group.

## 8. When to switch
- Engine card scale: "80 events x 30 slots x 6 rooms: min_slots 2.7 s"; "150 events x 40 slots x 8 rooms: min_slots 15.4 s"; "a few hundred events for a small school".
- graph-coloring: "about 50-100 nodes proven".
- Only clashes -> `graph-coloring`. Whole university, curriculum rules -> out of scope (dedicated timetabling software or decomposition).
