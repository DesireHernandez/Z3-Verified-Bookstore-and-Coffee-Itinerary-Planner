# Documentation:

## 1. Where the schema lives

| Thing | Format | Location |
|---|---|---|
| Schema definitions (`Venue`, `Stop`, `Plan`, `UserConstraints`) | Python (Pydantic classes) | `planner/models.py` |
| Venue data | JSON | `data/venues.json` |
| Travel times | JSON | `data/travel_matrix.json` |
| LLM output (constraints, plans) | JSON text, parsed into the Pydantic models at runtime | not stored |

The JSON examples in the project plan only show the *shape* of the data. The Pydantic classes are the real definitions, and `data_loader.py` validates the JSON against them.

---

## 2. Constraint specification (rule table)

The English form column was added so each formal rule can be read in plain language. Fixes made to the first draft:

| Rule | Problem in draft | Fix |
|---|---|---|
| 1. Opening hours | Only described the opening-time half | Arrive at or after opening **and** leave at or before closing; the whole visit must fit inside one open interval |
| 2. Minimum visit | Said "after" the minimum | "At least" the minimum (`>=`) |
| 4. Budget | Said each item's cost must be under the budget | The **sum** of all stops' costs must be within the budget |
| 6. Dietary | Formal form was ambiguous | Added parentheses: `forall i: (type = cafe AND diet requested) -> tag` |
| 7. Counts | Left blank | Exactly the requested number of each type (change `=` to `>=` if minimums are preferred) |

A notation key (`i`, `v_i`, `a_i`, `d_i`, `T(x, y)`, `n`) goes above the table in the report.

---

## 3. Dataset design decisions

### Bookstore fields
- `price_level` and `est_cost` can be 0 because browsing is free. Nominal purchase estimates ($8-15) were used for most bookstores so the budget rule is actually exercised, and one free bookstore (`bk_005`) covers the zero-cost case.
- `diet` is filled in with all-`false` values instead of `null` or `{}`. Code like `venue.diet["vegan"]` would otherwise raise a `KeyError`. Rule 6 only applies to cafes, so these values never affect bookstores.
### Dietary keys
Keys kept: `vegan`, `vegetarian`, `gluten_free` (optionally `dairy_free`).

Cut: `sugar_free`, `low_carb`, `keto`, `caffeine_free`. There is almost no source data for these, so every value would be a guess.

**Unknown vs. false.** Use `bool | None`:
- `true`: verified the venue offers it
- `false`: verified the venue does not
- `null`: not verified
The Z3 rule treats `null` as "does not satisfy" (safe default), so unverified cafes are excluded when a diet is requested.

**Consistency rule:** if `vegan` is true then `vegetarian` must be true.

### Nut-free (decision: not included as a verified constraint)
It is an allergy, not a preference, so a wrong label has safety consequences. Almost no structured data exists, and "nut-free" is rarely a property of a whole cafe. If added later: name it `nut_free_options`, default to `null`, only set `true` from the venue's own allergen information, and add a disclaimer to the README and report ("confirm allergies directly with the venue"). Otherwise list it as future work.

### Type string
`"coffee shop"` was changed to `"cafe"` to match `num_cafes` and the constraint spec. Whichever string is used, the loader, rules, and prompts must all use the same one.

### Price level
Scale is 0-3 (not 3-6), so it maps cleanly to `$ / $$ / $$$`.

---

## 4. Edge cases covered by the mini dataset

| Edge case | Venue(s) | What it tests |
|---|---|---|
| Closed Mondays | `bk_001`, `bk_003` | A missing `mon` key means closed; a Monday plan must violate `open_i` |
| Midday break | `bk_004` | Mon-Thu closed 12:00-12:30; Fri-Sun closed 11:30-12:00 |
| Open every day | `bk_002`, `bk_005` | Control venues |
| Free venue | `bk_005` | `est_cost = 0` |
| Vegan-free cafe | `ca_002`, `ca_003` | Rejected for vegan requests |
| Vegan and gluten-free | `ca_004` | The only venue satisfying both |
| Gluten-free, not vegan | `ca_003` | Diet flags are independent |
| Unknown diet data | `ca_005` | `null` is excluded when any diet is requested |
| Budget violation | `ca_001` | Two $15 bookstores + $12 = $42 > $40 |
| Early closing | all cafes | Weekend cafes close at 2:00 PM |
| Indie filter | `bk_002`, `bk_005` | `indie = false` |
| Very far venue | to do | Lives in the travel matrix: give one venue (e.g. `ca_005`) a 60+ minute travel time to the others |

**Still to do:** coordinates are `0.0` placeholders; fill them from Google Maps or OSM. Costs, diet values, and `indie` flags are test data until verified against real menus.

---

## 5. Lunch-break case study

**Data.** A day maps to a list of open intervals, so a break is just a gap, for example `"sat": [["09:00", "11:30"], ["12:00", "18:00"]]`.

**Rule.** The visit must fit entirely inside **one** interval:

Checking arrival and departure separately is wrong: a visit that starts in the first interval and ends in the second has both endpoints "open" but crosses the closed gap.

**Test cases** (example store open 10:00-1:00 PM and 2:00-6:00 PM, times in minutes):

| Case | Arrive | Depart | Expected |
|---|---|---|---|
| Morning visit | 600 | 690 | Valid |
| Afternoon visit | 840 | 930 | Valid |
| Ends exactly at break start | 720 | 780 | Valid (boundary) |
| Starts exactly after break | 840 | 900 | Valid (boundary) |
| Arrives during break | 795 | 870 | `open_i` violated |
| Straddles the break | 750 | 870 | `open_i` violated |
| Ends inside the break | 720 | 810 | `open_i` violated |

**Error message** should show the full day's hours so the LLM can repair from it alone:

> Stop 1 (Example Books) is closed from 1:00 PM to 2:00 PM on Saturday. Your visit 12:30 PM-2:30 PM spans the break. Open periods: 10:00 AM-1:00 PM, 2:00 PM-6:00 PM.

**Report example flow:** tempting request, bad LLM plan, `unsat` with core `open_1`, feedback message, repaired plan, `sat`, then confirm the Z3 fallback also schedules around the break.

---

## 6. Time format: HHMM bug and the fix

**Problem found.** The first draft of `venues.json` stored times as HHMM integers (`1130` = 11:30 AM), but the schema and Z3 rules expect minutes since midnight. Read as minutes, `1130` is 6:50 PM, so every opening-hours check would be silently wrong.

**Why minutes since midnight.** Z3 treats times as plain integers and does arithmetic on them. HHMM breaks arithmetic:

| Operation | HHMM | Minutes |
|---|---|---|
| 10:45 to 11:15 (30 min) | 1115 - 1045 = 70 | 675 - 645 = 30 |
| 11:45 + 30 min travel | 1175 (not a valid time) | 735 (12:15) |

Rules 2 (minimum visit) and 3 (travel time) need subtraction and addition, and minutes also keep the constraints in linear integer arithmetic, which Z3 handles well.

**Decision: strings at the edges, minutes inside.**
- JSON files, LLM input and output, and error messages use `"HH:MM"` strings (or clock text like `11:30 AM`).
- Pydantic objects and Z3 use integer minutes.
**Helper module** `planner/timeutils.py` (imported by `models.py`, `messages.py`, `loop.py`, and tests; separate to avoid circular imports):

**Conversion on load** (in `planner/models.py`): a Pydantic `field_validator("hours", mode="before")` on `Venue` converts any string times with `to_minutes` and passes integers through unchanged. The same pattern applies to `Stop.arrive` / `Stop.depart` when parsing LLM output.

**Tests** (`tests/test_timeutils.py`): round trips plus edges, e.g. `to_clock(0) == "12:00 AM"` and `to_clock(720) == "12:00 PM"`.

---

## 7. Testing the helper functions (`timeutils`)

### How I test

Every function in `planner/` gets a matching pytest file in `tests/` (`planner/timeutils.py` is tested by `tests/test_timeutils.py`). Tests are written as small functions that start with `test_` and use plain `assert` statements. For each function we cover:

1. **Normal cases:** typical inputs, such as `"11:30"` giving 690.
2. **Edge cases:** midnight (`0`), noon (`720`), and the last minute of the day (`1439`).
3. **Round trips:** converting to minutes and back should return the original value.

The same pattern applies to the later modules: for each Z3 rule, at least one passing plan and one failing plan, plus the boundary times.

### Test file: `tests/test_timeutils.py`

| Test | What it checks |
|---|---|
| `test_to_minutes_basic` | `"00:00"` is 0, `"11:30"` is 690, `"18:00"` is 1080 |
| `test_to_clock_basic` | 690 is `"11:30 AM"`, 1080 is `"6:00 PM"` |
| `test_to_clock_edges` | 0 is `"12:00 AM"`, 720 is `"12:00 PM"`, 1439 is `"11:59 PM"` |
| `test_round_trip` | `to_minutes("HH:MM")` returns the original minutes for several values |

### How to run

Always run from the **project root**, using `python -m pytest` so the `planner` package is importable and pytest uses the same Python that has it installed:

Requirements: pytest must be installed for the same Python (`python -m pip install pytest`).

### Result

```
collected 4 items
tests/test_timeutils.py::test_to_minutes_basic PASSED
tests/test_timeutils.py::test_to_clock_basic   PASSED
tests/test_timeutils.py::test_to_clock_edges   PASSED
tests/test_timeutils.py::test_round_trip       PASSED
4 passed
```

`planner/timeutils.py` works as specified, including the midnight and noon edges. The `CallSpec2` warning is from the `anyio` plugin installed in the global Python environment, not from this project, and is safe to ignore (a virtual environment would remove it).

### Problems hit and how they were fixed

| Symptom | Cause | Fix |
|---|---|---|
| `can't open file 'test_timeutilis.py'` | Typo in the filename (extra "i") | Use the real name, `test_timeutils.py`; run `dir tests` to check |
| `ImportError ... circular import` | Line 1 of the test imported from `test_timeutils` (the test file itself) | Import from the package: `from planner.timeutils import to_clock, to_minutes` |
| `collected 0 items` | The test functions were missing from the saved file | Add functions named `test_...` at the left margin and save |

---

## 8. Data loading tests: failures, fixes, and passes

### Files added
- `planner/models.py`: Pydantic classes (`Venue`, `Stop`, `Plan`, `UserConstraints`) with validators that convert `"HH:MM"` strings to minutes
- `planner/data_loader.py`: `load_venues()` reads `data/venues.json` into `Venue` objects
- `tests/test_data.py`: data validation tests

### Tests

| Test | What it checks |
|---|---|
| `test_all_venues_load` | Every venue in `venues.json` passes Pydantic validation (at least 8 loaded) |
| `test_hours_are_minutes` | Every open interval satisfies `0 <= start < end <= 1440` |
| `test_vegan_implies_vegetarian` | A venue marked vegan is also marked vegetarian |
| `test_types_are_known` | `type` is only `"bookstore"` or `"cafe"` |

### Failures and fixes

First run: **3 failed, 4 passed** (the 4 passing were the `timeutils` tests).

| # | Failure | Cause | Fix |
|---|---|---|---|
| 1 | All 3 data tests: `ValidationError: diet Input should be a valid dictionary (input_value=None)` | Bookstores in the original draft had `"diet": null`, but the model expects a dict | Added a `field_validator("diet", mode="before")` to `Venue` that turns `None` into `{}`. Rules use `venue.diet.get(key)` so missing keys return `None` instead of raising `KeyError` |
| 2 | `test_hours_are_minutes`: `assert 1930 <= 1440` | `hours` still contained HHMM numbers (`1930`), so the validator passed them through as minutes | Replaced `venues.json` with times written as `"HH:MM"` strings (`"19:30"`); the validator converts them to minutes on load |
| 3 | `test_vegan_implies_vegetarian`: `vegan: True, vegetarian: False` on `ca_001` | Data inconsistency in the original draft | Set `vegetarian: true` for Coffee Up Roastery |
| 4 | (caught before it failed) `"type": "coffee shop"` | The spec and rules use `"cafe"` | Changed all cafe types to `"cafe"` and added `test_types_are_known` so a mismatch is caught immediately |

**Takeaway:** failures 2 and 3 were real data problems that the tests caught, which is the purpose of the data tests. Failure 1 was a mismatch between the model and the JSON.

### Result after fixes

```
collected 8 items
tests/test_data.py::test_all_venues_load            PASSED
tests/test_data.py::test_hours_are_minutes          PASSED
tests/test_data.py::test_vegan_implies_vegetarian   PASSED
tests/test_data.py::test_types_are_known            PASSED
tests/test_timeutils.py::test_to_minutes_basic      PASSED
tests/test_timeutils.py::test_to_clock_basic        PASSED
tests/test_timeutils.py::test_to_clock_edges        PASSED
tests/test_timeutils.py::test_round_trip            PASSED
8 passed
```

---

## 9. Travel matrix and Z3 verifier (Phase 1)

### Files added
- `data/travel_matrix.json`: driving minutes for all 45 venue pairs. Stored once per pair as `"a|b": minutes`; `load_travel()` in `data_loader.py` makes it symmetric. Values are **test data**, arranged as two clusters (6-13 min inside, 30-42 min between) plus one far venue (`ca_005`, 62+ min from all others)
- `planner/rules.py`: builds one tracked Z3 constraint per rule per stop, each with a label (`open_2`, `travel_3`, `budget_total`, ...) and a human-readable message
- `planner/verifier.py`: `verify_plan(plan, venues, travel, uc)` returns `valid` or a list of violations
- `tests/test_travel_data.py` and `tests/test_verifier.py`

### How verification works
1. **Facts:** the plan's arrival, departure, and venue values are asserted as plain equalities on Z3 integer variables (`a_i == 600`, etc.).
2. **Rules:** each rule is added with `assert_and_track(expr, Bool(label))`, so Z3 can name which rules conflict.
3. **Check:** `unsat` means the plan breaks at least one rule, and `solver.unsat_core()` returns the labels.
4. **Find all violations:** a core may contain only **one** of several broken rules, since one false rule is enough for `unsat`. So the verifier removes the rules in each core and re-checks, repeating until `sat`. This gives every violation instead of just the first.
5. **Messages:** each violated label is mapped to its message, e.g. `Stop 2 (Example Cafe) opens at 11:00 AM but arrival is 10:15 AM.`

### Design decisions
- **Same rules, two modes.** `rules.py` is written so the fallback scheduler can reuse it: for check mode the plan values are fixed facts, and for solve mode they will become free variables.
- **Unknown diet data counts as not satisfied.** `venue.diet.get(key) is not True` covers both `False` and `None`.
- **Unknown venue IDs** are a violation (`unknown_venue_i`), so an LLM that invents a shop is caught, and the other rules skip that stop.
- **Opening hours** require the whole visit to fit inside **one** interval (`Or` of `And(a >= start, d <= end)`), which handles midday breaks.

### Test cases (`tests/test_verifier.py`)

| Test | Expected violation(s) |
|---|---|
| Known-good Saturday plan | none (valid) |
| Monday visit to a venue closed Mondays | `open_1` |
| Arrival before opening | `open_1` (message says "opens at 10:00 AM but arrival is 9:00 AM") |
| Visit straddling Lido's lunch break (11:15-12:15) | `open_1` |
| Visits ending exactly at break start, starting exactly at break end | valid (boundaries) |
| Visit ending inside the break | `open_1` |
| 10-minute visit | `dur_1` |
| Arriving 4 min before travel allows | `travel_2` (message gives the earliest legal arrival) |
| $24 plan with a $20 budget | `budget_total` |
| Vegan requested, non-vegan cafe | `diet_2` |
| Vegan requested, cafe with unknown (`null`) diet | `diet_1` |
| Vegan + gluten-free requested, `ca_004` | valid |
| 2 cafes requested, plan has 1 | `count_cafe` |
| Same venue twice | `distinct` |
| Invented venue ID | `unknown_venue_1` |
| End time past the deadline / start before earliest start | `deadline` / `start` |
| Two independent problems at once | both reported (tests the repeated-core loop) |

29 passed

---

## 10. Z3 fallback scheduler (solve mode)

### Files added
- `planner/synthesizer.py`: `synthesize(venues, travel_minutes, constraints)` builds a valid plan with Z3
- `tests/test_synthesizer.py`

### How it works
- Venue choice, arrival, and departure for each stop are **free Z3 variables**; the rules are the same ones the verifier uses, grouped by kind (opening, duration, travel, budget, diet, counts, distinct, window).
- **Stage 1:** feasibility check with each rule group tracked. If `unsat`, the unsat core names which groups conflict and these are returned as plain-English reasons (for example "the budget is too low for the requested stops").
- **Stage 2:** `Optimize` minimizes the finish time so plans are tidy.
- Each stop's stay is exactly the minimum visit time for its venue type.
- Variable names were made descriptive on request (`chosen_venue`, `arrival`, `departure`, `rule_groups`, ...) so others can read the code.

### Tests

| Test | What it checks |
|---|---|
| `test_synthesized_plan_passes_verifier` | A plan built by Z3 is accepted by the independent verifier |
| `test_vegan_gluten_free_picks_the_only_matching_cafe` | Diet filter picks `ca_004` |
| `test_avoids_venues_closed_on_monday` | `bk_001` and `bk_003` are never chosen on Monday |
| `test_impossible_budget_explains_why` | No plan; reasons mention the budget |
| `test_impossible_deadline_returns_no_plan` | No plan; reasons are non-empty |

### Result
```
5 passed (34 total across the suite)
```
No failures on the first run. Key result for the report: two separate code paths (check mode and solve mode) agree on what a valid plan is.

---

## 11. LLM loop

### Files added
- `planner/llm_client.py`: `NRPClient` (OpenAI-compatible NRP endpoint) and `MockLLM` (canned replies for offline tests)
- `planner/prompts.py` plus `prompts/parser.txt` and `prompts/proposer.txt`: system prompts kept as editable text files
- `planner/loop.py`: parse request, propose, verify, feed back violations, repair, Z3 fallback
- `planner/__main__.py`: CLI (`python -m planner "..."`)
- `tests/test_loop.py`: 6 tests using the mock LLM (no API calls)

### Result

40 passed (4 data, 6 loop, 5 synthesizer, 4 timeutils, 2 travel data, 19 verifier)

---

## 12. First real run and the `$` quoting bug

### Problems found

| Symptom | Cause | Fix |
|---|---|---|
| `budget: 0.0` and "$0.00" violations | PowerShell expanded `$40` inside double quotes to an empty string, so the model received "under , done by 5pm" | Use single quotes for requests containing `$` |
| `finish_reason=length`, `content: None` | `qwen3-small` writes its reasoning first and used the whole 3000-token cap | Raised `max_tokens`; reasoning is much shorter once the prompt is correct |
| `ReadTimeout` after 60 s | Long prompt plus long reasoning | Timeout raised to 180 s; a failed call now counts as one failed iteration instead of crashing |
| Parser accepted a $0 budget | No sanity check on parsed constraints | `parse_request` rejects budget <= 0, empty requests, and inverted time windows, and retries with the error message |

### Result
Request: *Saturday in Orange County, two bookstores and a coffee shop, under $40, done by 5pm*

- Parsed: `day=sat, bookstores=2, cafes=1, budget=39.99, 09:00-17:00`
- Iteration 1: plan verified OK by Z3
- Plan: CedarHouse Coffee 9:00-9:30, Arvida Book Co. 9:39-10:09, Beach Town Books 10:45-11:15 (cost $12)
- Hand-checked against the data: hours, travel times (9 and 36 min), and cost all agree with the verifier

Lesson for the report: input to the LLM can be silently corrupted before it arrives. Checking the model's parsed constraints (as Z3 checks its plan) made the problem visible instead of producing a wrong plan.

---

## 13. Second evaluation run (gemma-small-e4b, 16 requests)

16 requests: the original 12 plus 4 tighter ones. Output: `eval/results/eval_gemma-small-e4b.csv`.

| Metric | Result |
|---|---|
| Requests parsed | 16/16 |
| LLM-only valid on first try | 13/16 |
| LLM + Z3 repair loop valid | 14/16 |
| Final valid (loop + fallback) | 14/16 |
| Z3 alone valid | 14/16 |

All 14 feasible requests ended with a verified plan; the 2 impossible requests got the correct "impossible" verdict.

Findings:
- First case where the repair loop mattered: the Friday 3-bookstore request. The first plan had a visit crossing Lido Village Books' midday closure; Z3 flagged the opening-hours rule and the next plan was valid (confirm in the CSV: `iterations = 2`).
- The first plan for the 3-bookstore + 2-cafe-by-11am request used 5-minute visits (minimum-visit violation).
- On impossible requests the model resubmitted invalid plans; its reasoning recognized the impossibility but the JSON-only format left no way to say so. Z3 returned explanations.
- The difference between LLM-only (13/16) and the loop (14/16) is one request, so the sample is too small for a general claim.
- Not directly comparable with the qwen3-small run (12 requests).

---

## 14. Model comparison (16 requests, same list)

| | qwen3-small | gemma-small-e4b |
|---|---|---|
| Requests parsed | 16/16 | 16/16 |
| LLM-only valid on first try | 14/16 | 13/16 |
| LLM + Z3 loop valid | 14/16 | 14/16 |
| Final valid (loop + fallback) | 14/16 | 14/16 |
| Z3 alone valid | 14/16 | 14/16 |

14 requests feasible, 2 impossible (both models gave the correct "impossible" verdict through the fallback's reasons).

Findings:
- The larger model needed no repair; the smaller model needed one repair, which brought it to the same final result.
- Z3 alone matches the full pipeline on this dataset; the LLM's contribution is parsing natural language and flexibility, the solver's is the guarantee.
- Differences are one request, so no strong claim; single run per model, and LLM output varies between runs.

---
