# Optimization Model Catalog

A Claude plugin (folder `plugin/`) with one skill, `optimization-model-catalog`: a catalog of linear and integer optimization models that an AI can recognize in a person's own words, fill with their data, solve and explain.

Every model has:

- a **card** (`plugin/skills/optimization-model-catalog/references/<id>.md`): recognition cues and look-alikes, data schema, formulation, pre-solve checks, infeasibility causes, how to report the answer, variants;
- a **template** (`templates/<id>.py`, repository root; not shipped in the plugin, which holds only text files, and run by the hosted solver): `solve(data) -> {status, objective, solution, binding, duals, warnings, assumptions}`, built on the open-source HiGHS solver;
- a **test instance** (`plugin/skills/optimization-model-catalog/tests/<id>.json`) whose optimum was verified independently (brute force, a second solver library or a hand calculation).

`pytest` solves every test instance and checks the known answer; the GitHub Action runs it on every push.

## Hosted solver and what it sends

The plugin declares one remote MCP connector, `kol-lp-solver` (https://optimization.kindoflost.com/solver/mcp), run by Kind of Lost. Every solve goes through it: the model and the data you give it are sent to that server over HTTPS, solved with HiGHS or OR-Tools CP-SAT, and the result is sent back. Nothing else is sent. Free, no sign-up. Privacy policy: https://optimization.kindoflost.com/privacy. Terms: https://optimization.kindoflost.com/terms.

For routes, 24/7 rosters, balanced groups, Roth planning and DFS lineups, the catalog points to the hosted Kind of Lost tools instead.

## Tests

The known-answer tests in `tests/` run in the GitHub Action on every push.

## Status

40 engine models (production planning, blending, networks, finance, packing, covering, location, assignment, scheduling, timetabling, seating, tax lots, small TSP) plus 31 real-life situation cards (`plugin/skills/optimization-model-catalog/references/situations/`) that map everyday problems and their messy extras onto the engines.

Finance models compute what the numbers you give them imply. They are not investment, tax or legal advice.

MIT license.
