# Optimization Model Catalog

A Claude plugin with one skill, `optimization-model-catalog`: a catalog of linear and integer optimization models that an AI can recognize in a person's own words, fill with their data, solve and explain.

Every model has:

- a **card** (`skills/optimization-model-catalog/references/<id>.md`): recognition cues and look-alikes, data schema, formulation, pre-solve checks, infeasibility causes, how to report the answer, variants;
- a **template** (`templates/<id>.py`): `solve(data) -> {status, objective, solution, binding, duals, warnings, assumptions}`, built on the open-source HiGHS solver;
- a **test instance** (`tests/<id>.json`) whose optimum was verified independently (brute force, a second solver library or a hand calculation).

`pytest` solves every test instance and checks the known answer; the GitHub Action runs it on every push.

For routes, 24/7 rosters, balanced groups, Roth planning and DFS lineups, the catalog points to the hosted Kind of Lost tools instead.

## Run the tests

```
pip install -r requirements.txt
pytest -q
```

## Status

40 engine models (production planning, blending, networks, finance, packing, covering, location, assignment, scheduling, timetabling, seating, tax lots, small TSP) plus 31 real-life situation cards (`references/situations/`) that map everyday problems and their messy extras onto the engines.

Finance models compute what the numbers you give them imply. They are not investment, tax or legal advice.

MIT license.
