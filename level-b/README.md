# SimLab level (b): generate a challenge from a simulation

**Status (2026-11-23): the gate (b1–b1d) and the evaluator arm (b2) are built and tested with fake clients; no real model call has been made.** Built: the brief, the reply schema, the converters, the gate G1–G18, every known failure exiting gracefully, and the two-pass evaluator (pass A solves blind, pass B audits with the key; code turns their grades into drops, the pick and the report). Next: Max reads the prompt drafts, then the evaluator runs for real on the 5 examples; then the generation run, wiring call 1, the runner, the editor hand-off and the eval. Build steps and commits: `DESIGN.md` §12.

**Separate from level (a).** My level (a) submission is on the branch `submission-manav` and is unchanged. Level (b) lives on the branch `level-b`, which starts from the same commit. It *reads* level (a)'s code as a library (validation, the save checks, the LaTeX reader, the output guard, the LLM layer, the editor) and changes none of level (a)'s behaviour. The few additive touch points (a route, a button, a settings entry) are listed in [`DESIGN.md`](DESIGN.md) §0. Level (a) can be reviewed without reading anything here, and this folder can be read without knowing level (a) in detail.

## The idea in one paragraph

**Examples first.** Each simulation has a small bank of example questions, checked by code, each with a short description of what it uses: the topic, the concepts, the controls it sets, what the student observes. To generate a challenge, code builds a brief from the sim card (every control with its range or its options) and picks examples; **one creative call** writes two candidate questions for each slot in the same shape as the examples; **code checks the format and every value against the card**; **one careful, blind call** answers each surviving candidate without seeing its key and flags anything a student couldn't do in the sim; code keeps the best candidate per slot. The result opens **in the level (a) editor, unsaved**: the author reviews it next to the live simulation, edits it, and publishes it with Save. Until then, no student can see it.

```
author: sim (+ topic, number of questions, mix)
   │
   ▼
CODE   brief: card → controls with ranges/options, observables; pick examples
   │
   ▼
CALL 1 generate (creative: temperature on, reasoning off): facts and goals first,
       then 2 candidates per slot, every reason written before its decision
   │
   ▼
CODE   gate: format, names, ranges, options, observables, keys parse, leaks, novelty
   │
   ▼
CALL 2 evaluate, in two passes (careful: reasoning low, no temperature):
       pass A answers every candidate blind; pass B grades each slot's leader part by part,
       with the key in front of it and the blind answer beside it
   │
   ▼
CODE   compare blind answers with the keys; bands, caps, the overall, drops; the pick;
       a dropped leader's twin gets one more pass B; empty slots stay empty
   │
   ▼
EDITOR the level (a) editor, prefilled and unsaved, with a "what was checked" panel
   │ author edits, then Save (level (a)'s own save, checks and metadata)
   ▼
students see it
```

Two calls per challenge, one to generate and one to evaluate what was generated (pass A once, pass B once or twice: up to four model requests), all logged in `LLMCall`; everything else is code. The generating call explains before it decides (the facts it uses, quoted from the card, then each reason before its answer), in strict JSON, and code validates every field it returns.

## What's here

| File | What it holds |
|---|---|
| [`DESIGN.md`](DESIGN.md) | The system design: inputs, the pipeline step by step, both calls with their checklists, every code check, the hand-off to the author, the data model, the planned code layout, the eval, cost, and the decisions still open |
| [`EVALUATE_CALL.md`](EVALUATE_CALL.md) | Call 2 in full: pass A (solve blind) and pass B (audit with the answer), every field and its code check, the criteria and bands, the caps, the overall, the pick and failing closed |
| [`DECISIONS.md`](DECISIONS.md) | The evaluator's thresholds, its scale, and the definitions of a good question, a wrong option and good feedback |
| [`GENERATE_CALL.md`](GENERATE_CALL.md) | Call 1 in full: the "explain, then decide" philosophy, what it receives, every field it returns in order with the code check for each, the prompt's outline and a worked candidate |
| [`ASSUMPTIONS.md`](ASSUMPTIONS.md) | Where the task left a choice open, what I assumed, and the known limits |
| [`FUTURE_SCOPE.md`](FUTURE_SCOPE.md) | What I would build after this version, and how |
| [`RESEARCH.md`](RESEARCH.md) | What I studied, what I took from it, the temperature check and what checking the examples taught me |
| [`examples/`](examples/) (the JSON files are in [`backend/challenges/generator/examples/`](../backend/challenges/generator/examples/)) | One basic activity of three questions per simulation (15 questions), with metadata. [`examples/README.md`](examples/README.md) explains the format and how they were checked |

## Code layout

```
backend/challenges/generator/        the level (b) package (built: brief, schema, convert, gate, criteria,
                                     solve, audit, verdict, evaluate, report, coverage, safety; next: generate, runner, views)
backend/challenges/generator/examples/   the example bank
backend/challenges/prompts/generate_challenge_v1/, solve_blind_v1/, audit_challenge_v1/   drafts, never run
backend/challenges/management/commands/evaluate_examples.py   the evaluator over the 5 examples (built; not run for real yet)
backend/challenges/evals/generate_challenge/        cases, seeded defects, my labels (next)
frontend/src/pages/GenerateChallenge.jsx             the Generate form and progress (next)
frontend/src/components/author/GenerationReport.jsx  "what was checked", shown in the editor (next)
```

## Reading order

1. This file.
2. [`examples/README.md`](examples/README.md), then one example file, e.g. [`faradays-pickup-coil.json`](../backend/challenges/generator/examples/faradays-pickup-coil.json).
3. [`DESIGN.md`](DESIGN.md), then [`GENERATE_CALL.md`](GENERATE_CALL.md).
4. [`ASSUMPTIONS.md`](ASSUMPTIONS.md), [`RESEARCH.md`](RESEARCH.md), [`FUTURE_SCOPE.md`](FUTURE_SCOPE.md).
