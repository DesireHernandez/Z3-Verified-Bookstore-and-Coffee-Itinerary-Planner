# Z3-Verified Bookstore & Coffee Itinerary Planner

**CPSC 583-02: Knowledge Representation and Reasoning, Fall 2026**

**Author: Desire Hernandez**

**California State University, Fullerton**

A planner where you describe your ideal bookstore-and-coffee day in plain English, an LLM proposes an itinerary, and the **Z3 SMT solver** checks it against real venue data. If the plan breaks a rule, the system explains exactly which constraints failed, feeds that back to the LLM to repair the plan, and falls back to a Z3-built schedule if the repair loop doesn't converge.

> *"Saturday in LA/Orange County, two indie bookstores and a coffee shop, under $40, done by 5pm."*

---

## Table of Contents

- [Motivation](#motivation)
- [How It Works](#how-it-works)
- [Constraints Verified](#constraints-verified)
- [Repository Structure](#repository-structure)
- [Getting Started](#getting-started)
- [Usage](#usage)
- [Data](#data)
- [Testing](#testing)
- [Evaluation](#evaluation)
- [Limitations](#limitations)
- [Tech Stack](#tech-stack)
- [Acknowledgments](#acknowledgments)

---

## Motivation

Planning one cozy afternoon with friends turns into a pile of tabs, maps, and opening hours. LLMs write appealing itineraries, but they routinely:

- schedule a visit before a shop opens,
- ignore travel time between stops,
- exceed the budget.

An LLM cannot guarantee its plan is correct, so the user still has to double-check everything. This project pairs the LLM's flexibility with a logic solver's guarantees: **the LLM proposes, Z3 verifies.**

## How It Works

```
 User request (plain English)
          |
          v
 [LLM] Parse into structured constraints (JSON)
          |
          v
 [LLM] Propose itinerary  <-----------------------+
          |                                       |
          v                                       |
 [Z3] Verify plan against venue facts             |
          |                                       |
     valid? --- no --> violations (unsat core) -> human-readable
          |                  feedback  ----------+   (repeat up to N times)
         yes                       |
          |                  still invalid after N tries
          v                        v
   Verified itinerary      [Z3] Synthesize a valid schedule (fallback)
```

**Two modes, one rule set.** The same constraint definitions are used in two ways:

1. **Check mode:** the LLM's plan is encoded as fixed values and each rule is a *tracked* constraint. If the result is `unsat`, Z3's **unsat core** identifies the specific rules that conflict.
2. **Solve mode:** venue choice and times become free variables, and Z3 builds a valid schedule directly from the data.

Error messages look like:

> Stop 2 opens at 11:00 AM but arrival is 10:15 AM.

## Constraints Verified

| # | Rule | Description |
|---|------|-------------|
| 1 | Opening hours | Arrive and leave each stop while it is open (supports multiple intervals per day) |
| 2 | Minimum visit | Each stop gets at least a minimum visit time |
| 3 | Travel time | Arrival at the next stop is at least departure plus travel time |
| 4 | Budget | Total estimated cost stays within the budget |
| 5 | Deadline | The day starts after the earliest start and ends before the deadline |
| 6 | Dietary needs | Every coffee shop on the plan offers requested vegan or gluten-free options |
| 7 | Stop counts | Requested number and type of stops |
| 8 | No repeats | No venue appears twice |
| 9 | Known venue | Every venue ID exists in the dataset |

> **Note on the logic:** time is encoded as integer minutes since midnight, so the reasoning is SMT (Booleans plus linear integer arithmetic) rather than purely propositional logic.

## Repository Structure

COMING SOON...

## Getting Started

### Prerequisites

- Python 3.10+
- Access to the NRP-hosted LLM service (API key)
- (Optional, for rebuilding data) OpenRouteService key; Google Places or Yelp key

### Installation

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### Configuration

Copy the example environment file and fill in your keys:

```bash
cp .env.example .env
```

```ini
NRP_API_KEY=your-key-here
NRP_BASE_URL=https://...        # NRP endpoint
NRP_MODEL=model-name
ORS_API_KEY=your-key-here       # only needed to rebuild travel data
PLACES_API_KEY=your-key-here    # only needed to rebuild venue data
```

> Never commit `.env`. It is listed in `.gitignore`.

## Usage

### Command line

```bash
python -m planner "Saturday in Orange County, two indie bookstores and a coffee shop, under $40, done by 5pm"
```

Output includes the itinerary timeline, the verification status, and the iteration history (violations found and repairs made). If the plan came from the solver fallback, it is labeled `z3_fallback`.

### Verifying a plan directly (no LLM)

COMING SOON..

### Web app (stretch goal)

If implemented, COMING SOON...

## Data

| Source | Used for |
|--------|----------|
| OpenStreetMap via Overpass API | Bookstores and coffee shops in LA/Orange County: names, coordinates, hours, dietary tags |
| OpenRouteService | Driving and walking times between venues |
| Google Places or Yelp | Filling gaps in hours, price level, and dietary info |

**Design choices**

COMING SOON...

## Testing

```bash
pytest
```

The suite covers each rule with passing and failing cases, boundary times, closed days, budget and deadline edge cases, message generation, fallback synthesis, and data-loader validation.

## Evaluation

Run the evaluation harness:

```bash
python eval/run_eval.py
```

It runs a set of test requests under three conditions (LLM-only, LLM + Z3 repair loop, Z3 fallback only) and records validity rate (checked by the Z3 verifier as ground truth), iterations, common violations, and latency. Results are saved to `eval/results/`.

| Metric | LLM-only | LLM + Z3 loop | Z3 fallback |
|---|---|---|---|
| % valid plans | | | |
| Avg. iterations | | | |
| Avg. latency (s) | | | |

*(Fill in after running the evaluation.)*

## Limitations

COMING SOON...

## Tech Stack

- **Reasoning:** Z3 (`z3-solver`, Python API)
- **LLM:** NRP-hosted model, called from Python
- **Backend:** Python, Pydantic, pytest (FastAPI, stretch)
- **Data and routing:** Overpass API (OpenStreetMap), OpenRouteService, Google Places or Yelp, pandas
- **Front end (stretch):** React

## Acknowledgments

- CPSC 583-02, Knowledge Representation and Reasoning, Fall 2026
- National Research Platform (NRP) for LLM hosting
- OpenStreetMap contributors, OpenRouteService, and the Z3 team at Microsoft Research

## Author

**Desire Hernandez**, <hernandezdesire2025@gmail.com>
