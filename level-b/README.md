# SimLab level (b): generate a challenge from a simulation

**Status (2026-11-23): the generator's pure-code core is built and tested; nothing calls the model yet.** b1 built the brief, the reply schema, the converters, the gate G1–G18, the field validator table and the seeded-defect tests; b1c made every known failure exit gracefully; b1d tightened the gate. Next: the evaluator arm (call 2), then wiring call 1, the pick, the runner, the editor hand-off and the eval. This folder is the design, the assumptions, the research behind them and the example questions the generator will learn from. The build follows it, one step per commit.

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
CALL 2 review (careful: reasoning on, blind to the keys): answer each, flag weak spots
   │
   ▼
CODE   compare blind answers with the keys; keep the best candidate per slot
   │
   ▼
EDITOR the level (a) editor, prefilled and unsaved, with a "what was checked" panel
   │ author edits, then Save (level (a)'s own save, checks and metadata)
   ▼
students see it
```

Two requests per challenge, one to generate and one to evaluate what was generated, both logged in `LLMCall`; everything else is code. The generating call explains before it decides (the facts it uses, quoted from the card, then each reason before its answer), in strict JSON, and code validates every field it returns.

## What's here

| File | What it holds |
|---|---|
| [`DESIGN.md`](DESIGN.md) | The system design: inputs, the pipeline step by step, both calls with their checklists, every code check, the hand-off to the author, the data model, the planned code layout, the eval, cost, and the decisions still open |
| [`GENERATE_CALL.md`](GENERATE_CALL.md) | Call 1 in full: the "explain, then decide" philosophy, what it receives, every field it returns in order with the code check for each, the prompt's outline and a worked candidate |
| [`ASSUMPTIONS.md`](ASSUMPTIONS.md) | Where the task left a choice open, what I assumed, and the known limits |
| [`FUTURE_SCOPE.md`](FUTURE_SCOPE.md) | What I would build after this version, and how |
| [`RESEARCH.md`](RESEARCH.md) | What I studied, what I took from it, the temperature check and what checking the examples taught me |
| [`examples/`](examples/) (the JSON files are in [`backend/challenges/generator/examples/`](../backend/challenges/generator/examples/)) | One basic activity of three questions per simulation (15 questions), with metadata. [`examples/README.md`](examples/README.md) explains the format and how they were checked |

## Planned code layout (not created yet)

```
backend/challenges/generator/        the level (b) package: brief, generate, gate, review, pick, runner, views
backend/challenges/generator/examples/   the example bank (moved here from level-b/examples/ at build time)
backend/challenges/prompts/generate_challenge_v1/   numbered prompt parts, like level (a)'s
backend/challenges/prompts/review_challenge_v1/
backend/challenges/evals/generate_challenge/        cases, seeded defects, my labels
frontend/src/pages/GenerateChallenge.jsx             the Generate form and progress
frontend/src/components/author/GenerationReport.jsx  "what was checked", shown in the editor
```

## Reading order

1. This file.
2. [`examples/README.md`](examples/README.md), then one example file, e.g. [`faradays-pickup-coil.json`](../backend/challenges/generator/examples/faradays-pickup-coil.json).
3. [`DESIGN.md`](DESIGN.md), then [`GENERATE_CALL.md`](GENERATE_CALL.md).
4. [`ASSUMPTIONS.md`](ASSUMPTIONS.md), [`RESEARCH.md`](RESEARCH.md), [`FUTURE_SCOPE.md`](FUTURE_SCOPE.md).
