# SimLab level (b): generate a challenge from a simulation

This is level (b) of SimLab: an author picks a simulation, and AI drafts a challenge from its sim card. Level (b) reuses level (a)'s code as a library (validation, the save checks, the LaTeX reader, the output guard, the LLM layer, `grade()`) and changes none of its behaviour. Level (a) alone is on the `submission-manav` branch. Level (c), generating the simulation from a problem, isn't attempted. For setup and the big picture, see the [root README](../README.md).

## In short

**An author can generate a challenge with AI, in a basic form.** On the author list, **Generate with AI** asks for a simulation and an optional topic; about a minute later the challenge opens in the level (a) editor, **unsaved**, with a note saying how many of its questions passed the checks. The author reviews it and presses Save as usual; nothing reaches students before that. Behind the button: one generating call, the 18 code checks, the two-pass evaluator and code that decides keep or drop.

**Where it stands:** it has been run for real (2026-11-23, Faraday: 2 of 3 questions passed, the third slot empty because the code checks rejected both its versions; see "The real runs"), and checked in the browser: the button generates a challenge and the editor opens it, unsaved, with its summary. The evaluator has been run on 15 hand-written examples (15 of 15 kept). There's no eval over many generated challenges yet, so no "x of N generated questions passed" figure beyond that one try; the generation runs synchronously (no stored run, no background job); and the "what was checked" panel in the editor is a one-line note, not the full report.

## Status

| Part | Status |
|---|---|
| Design, assumptions, research, the example bank (15 questions over the 5 sims) | done |
| The gate: 18 code checks on everything the generator writes (G1–G18) | built and tested |
| The evaluator: pass A solves blind, pass B audits with the key, code decides | built and tested with fake model replies |
| End-to-end tests of the whole pipeline (card → brief → reply → gate → evaluator → report) | built: `tests_feature.py`, 24 cases |
| Every known failure exits gracefully (a permanent crash test) | built |
| The evaluator on the real model | **works** (run 3, 2026-11-23): all 15 example questions graded, 15 of 15 kept (10 Strong, 5 Review), every key confirmed by the blind pass, no failed call. Runs 1 and 2 found two format problems, fixed in between: see "The real runs" below |
| Call 1, the generating call, against the real model | **built** (b4): `POST /api/author/generate/`; run once for real |
| The "Generate with AI" button and the editor hand-off | **built, basic** (b6), and checked in the browser: the result opens unsaved in the editor with a one-line summary |
| Storing a generation run, a background runner, the full report in the editor | **designed, not built**: the endpoint is synchronous (about a minute) |
| The eval ("how many problems passed", over many generated challenges) | **designed, not built**; one real generation so far |

Tests: 953 backend and 163 frontend tests pass (level (a)'s 366 backend tests unchanged). No unit test reaches OpenAI.

## How it works

```mermaid
flowchart TD
    A["Author picks a sim<br/>(+ topic, number of questions)"] --> B["CODE · brief<br/>card → controls with ranges or options,<br/>observables, physics; pick examples"]
    B --> C["CALL 1 · generate<br/>facts and goals first, then 2 candidates per slot,<br/>every reason before its decision · strict JSON"]
    C --> D["CODE · the gate, G1–G18<br/>format · names · ranges · options · observables ·<br/>keys parse · quotes on the card · leaks · copies"]
    D --> E["CALL 2a · pass A, solve blind<br/>answers every candidate without the key;<br/>options shuffled"]
    E --> F["CODE · compare with the key<br/>agreed / disagreed / couldn't compare"]
    F --> G["CODE · pick a leader per slot"]
    G --> H["CALL 2b · pass B, audit with the key<br/>grades each leader part by part,<br/>and the challenge as a whole"]
    H --> I["CODE · verdict<br/>bands · caps · overall · drop under 2.5"]
    I -->|"a leader dropped"| J["CALL 2b again · its twin"]
    J --> I
    I --> K["CODE · the report<br/>how each question was checked; how many passed"]
    K --> L["The level (a) editor, unsaved,<br/>with a 'what was checked' panel"]
    L -->|"the author edits and presses Save"| M["Students see it"]

    classDef built fill:#e6f4ea,stroke:#2e7d32,color:#1b1b1b
    classDef llm fill:#e8f0fe,stroke:#1a73e8,color:#1b1b1b
    classDef next fill:#fff4e5,stroke:#e8710a,color:#1b1b1b,stroke-dasharray: 5 3
    class B,D,F,G,I,K,L,M built
    class C,E,H,J llm
```

Green: code, built and tested. Blue: model calls, built and run for real. (The orange style marks steps not built yet; none of these are.)

The diagram is the design; the status table above says which parts exist. **The rule throughout: what code can do, code does.** The model writes and grades; code decides. Every name the generator uses comes from a list built from the sim card, so it can't invent a control. Every value is checked against the card's ranges and options. Every algebra key is checked by SymPy. Every "no" the evaluator gives needs a quote code finds in the question or the card, or it counts as "unsure". Nothing reaches students until an author saves it.

### How one question is graded

```mermaid
flowchart LR
    P["Pass B, one part<br/>(e.g. 'the sim can show it')"] --> C1["checks:<br/>each criterion yes / no / unsure,<br/>with a quote"]
    C1 --> V{"Code verifies<br/>each quote"}
    V -->|"found"| BND["The band its checks allow<br/>all yes → 9–10<br/>core yes, 1 other not → 7–8<br/>core yes, more not → 5–6<br/>core unsure → 3–4<br/>core no, quote verified → 1–2"]
    V -->|"not found"| U["the 'no' counts<br/>as 'unsure'"] --> BND
    BND --> CAP["grade capped<br/>at the band's top"]
    CAP --> ANS["the answer part is also capped by<br/>pass A vs the key, and pass B's verdict"]
    ANS --> OV["overall = the lowest core part"]
    OV --> D{"under 2.5?"}
    D -->|"yes"| DR["Dropped, with the part that set it"]
    D -->|"no"| KP["Kept · Strong 8–10 · Review 3–7"]
```

### How each slot gets its question

```mermaid
flowchart TD
    S["A slot: 2 candidates"] --> G{"passed the gate?"}
    G -->|"neither"| E["Empty slot, with the reasons"]
    G -->|"one or both"| L["Leader: agreed with pass A first,<br/>then pass A's reports, then fewer warnings"]
    L --> B["Pass B audits the leader"]
    B -->|"kept"| K["The slot's question"]
    B -->|"dropped"| T{"a twin that<br/>passed the gate?"}
    T -->|"yes"| TB["Pass B audits the twin"] -->|"kept"| K
    TB -->|"dropped"| E
    T -->|"no"| E
    E --> CH{"more than half<br/>the slots empty?"}
    CH -->|"yes"| X["The challenge is dropped:<br/>nothing opens in the editor"]
```

## The real runs

**Run 1 (2026-11-23), the evaluator on the 5 example activities:** 15 calls, about $0.24.
- Pass A, blind, answered all 15 questions; it matched every choice and algebra key (10 of 10), and the 5 written ones went to pass B to compare in substance.
- Pass B failed on all 10 calls: its format was a free list of parts, so the model left most of them out; the validator rejected every reply, and every question ended "not evaluated" (failing closed, as designed: nothing was kept or dropped wrongly).
- The fix: every part is now a named, required field, so strict mode won't let the model skip one.

**Run 2 (2026-11-23), after making every part a named, required field:** 15 calls, about $0.33.
- Pass A again answered all 15 questions (5 of 5 calls); OpenAI accepted pass B's larger format under strict mode (112 properties, checked live first).
- Every pass B reply now had every part, so the format fix worked. The validator still rejected all 10, for a narrower reason: the model put some criteria in the wrong part (written-answer criteria on an algebra question; "no giveaway" on the right option's feedback; one part's criterion inside another's).
- The fix: a criterion in the wrong part is ignored and flagged (it can't affect a grade, since only a part's own criteria count), and the prompt now says which criteria each part checks.

**Run 3 (2026-11-23), after that fix: it works.** 10 calls (one pass A and one pass B per example), no failure, no retry, about $0.18; pass A 5–7 s and pass B 15–17 s per call.
- **All 15 example questions were graded and kept: 15 of 15 passed** (`slots_passed`). These are hand-written examples, not AI-generated questions: the run shows the evaluator works, not yet how good the generator is. 10 are Strong (9–10) and 5 are Review (4). All 5 challenges were kept, each graded 10 for how its questions build, fit the sim and cover the goals.
- **Every key was confirmed by two independent routes:** pass A, blind, matched all 10 choice and algebra keys, and pass B agreed with every key, including the 5 written questions in substance. No disagreement, nothing it couldn't compare.
- **All 5 Reviews come from the model skipping checks, not from a flaw it found.**
  - In 3 algebra questions it used the written-question criteria for the answer, even though the prompt says not to. Code ignored those, so the real ones counted as missing, which means "unsure", which means a 4.
  - In 1 choice question it left out "no giveaway" on three wrong options' feedback. Its reasons said the feedback doesn't give the answer away, but a missing core check is "unsure" by design.
  - The rule did its job: no grade was kept above what its checks support. The fix would be a format with exactly one list of criteria per part and per question type (FUTURE_SCOPE §19).
- **One question for a person:** pass A judged the Faraday written question to have two answers (which way the needle swings depends on how the meter is wired). The rubric never asks for a direction, so I think the question is fine.
- **The model grades high.** Almost every part it graded was 9 or 10. These examples were chosen to be good, so that's expected here, but it's the first thing to watch when it grades generated questions (calibration: FUTURE_SCOPE §19).

**All three runs cost about $0.74 in total.**

**Run 4 (2026-11-23), the first AI-generated challenge, through `POST /api/author/generate/` on Faraday:** 3 calls (generate, pass A, pass B), no failure, about $0.05.
- The generator wrote "Induced Current in a Pickup Coil": two candidates for each of three questions.
- **2 of 3 questions passed, both Strong (10):** a prediction ("If the magnet is strong but held still near the coil, what happens to the bulb?") and an explanation ("What do you observe when the magnet moves slowly, and what changes when it moves faster? Explain why.").
- **The third slot is empty:** the code checks rejected both algebra versions before any model graded them: one used `\Delta\Phi` (not one LaTeX symbol) and its set-up steps left out a value; the other's derivation didn't hold line by line. That's the gate doing its job: nothing broken reached the editor.
- One run is a demonstration, not an eval: the "how many passed" figure over many generations is the next step.


## Run it

From `backend/`, with the containers up (setup is in the [root README](../README.md)):

```bash
docker compose exec api python manage.py test challenges.generator    # level (b)'s tests, no OpenAI call
docker compose exec api python manage.py test challenges              # everything, level (a)'s 366 included
docker compose exec api python manage.py evaluate_examples            # what a real run would do, no call
docker compose exec api python manage.py evaluate_examples --yes      # the evaluator on the 5 examples: 10–15 calls, about 25 cents
```

To generate with AI: open http://localhost:5173/author and press **Generate with AI** (about a minute and 5 cents per challenge), or `curl -X POST http://localhost:8000/api/author/generate/ -H 'Content-Type: application/json' -d '{"simulation": 2}'`.

## Where to look first

- **The evaluator's design** ([`EVALUATE_CALL.md`](EVALUATE_CALL.md)): a blind pass, an audit with the key, and code that keeps every grade inside what its own checklist allows. It checks that every answer is correct and that the simulation can show every scenario.
- **The gate** ([`DESIGN.md`](DESIGN.md) §3 step 3): 18 checks, all code, built from the sim card, so the same code works for any sim with a card.
- **The examples** ([`examples/README.md`](examples/README.md)): 15 hand-checked questions that are the few-shot data, the base for tests that break them on purpose, and the reference for copies.
- **The tests:** `tests_feature.py` runs the whole pipeline end to end; `tests_seeded_defects.py` breaks every example in 14 ways and checks each is caught; `tests_never_crash.py` breaks every field of a reply in 16 ways.

## The documents

| File | What it holds |
|---|---|
| [`DESIGN.md`](DESIGN.md) | The system design: inputs, the pipeline step by step, every code check, the evaluator, the hand-off to the author, the data, the code layout, the eval, cost, the build steps and the open decisions |
| [`GENERATE_CALL.md`](GENERATE_CALL.md) | Call 1 in full: "explain, then decide", what it receives, every field it returns with its code check, the prompt's outline, a worked candidate |
| [`EVALUATE_CALL.md`](EVALUATE_CALL.md) | Call 2 in full: pass A and pass B, every field and its code check, the criteria and bands, the caps, the overall, the pick, failing closed, the report |
| [`DECISIONS.md`](DECISIONS.md) | The evaluator's thresholds, its scale, and the definitions of a good question, a wrong option and good feedback |
| [`ASSUMPTIONS.md`](ASSUMPTIONS.md) | Where the brief left a choice open, what I assumed, and the known limits |
| [`RESEARCH.md`](RESEARCH.md) | What I studied and what I took from it |
| [`FUTURE_SCOPE.md`](FUTURE_SCOPE.md) | What I would build next, and how |
| [`examples/README.md`](examples/README.md) | The example bank's format and how it was checked; the files are in [`backend/challenges/generator/examples/`](../backend/challenges/generator/examples/) |

## Code layout

```
backend/challenges/generator/
  brief.py, bank.py, schema.py, convert.py     the brief from the card, the example bank, call 1's format, conversions
  gate.py, folding.py, policies.py, safety.py  the 18 checks, quote tolerance, text policies, the never-crash net
  validate.py, coverage.py                     every field of every model reply has a code check (tested)
  criteria.py, solve.py, audit.py, verdict.py  the evaluator: criteria and bands, pass A, pass B, grades → decisions
  evaluate.py, report.py                       the pick, the run, the report
  generate.py, views.py, urls.py               call 1 and POST /api/author/generate/ (the whole pipeline, synchronous)
  examples/                                    the example bank (5 JSON files)
  tests_*.py                                   level (b)'s tests
backend/challenges/prompts/generate_challenge_v1/, solve_blind_v1/, audit_challenge_v1/   the three prompts (drafts)
backend/challenges/management/commands/evaluate_examples.py                             the evaluator over the examples
frontend/src/pages/AuthorList.jsx (Generate with AI), AddChallenge.jsx (opens the result unsaved), authoring/generated.js
```

## Reading order

1. This file.
2. [`examples/README.md`](examples/README.md), then one example, e.g. [`faradays-pickup-coil.json`](../backend/challenges/generator/examples/faradays-pickup-coil.json).
3. [`DESIGN.md`](DESIGN.md), then [`GENERATE_CALL.md`](GENERATE_CALL.md) and [`EVALUATE_CALL.md`](EVALUATE_CALL.md).
4. [`ASSUMPTIONS.md`](ASSUMPTIONS.md), [`RESEARCH.md`](RESEARCH.md), [`FUTURE_SCOPE.md`](FUTURE_SCOPE.md).
