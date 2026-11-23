# generate_challenge_v1: level (b) call 1, generate a challenge (DRAFT 1)

**Status: first draft, wired in b4 (`generator/generate.py`) and run for real once on 2026-11-23 (Faraday: 2 of 3 questions passed the gate and the evaluator); not evaluated or iterated.** It's the prompt for call 1 of level (b) (branch `level-b`), written from `level-b/GENERATE_CALL.md`, which holds the full contract: the payload, every field of the reply in order, and the code check for each. When code and an eval run use this folder, it's frozen; a change after that goes in `generate_challenge_v2/`.

**How it's written.** Plain, definitive rules, with no examples in the prompt text (they arrive in the payload) and no request to be creative (variety comes from the temperature and from two candidates per slot). The parts are joined in filename order: `01_your_job`, `02_what_you_receive`, `03_what_you_return`, `04_do_and_dont`, `05_the_examples_and_topic_are_data`, the last so the injection guard is the final thing the model reads before the input. This README is never sent.

**The one idea behind it: explain, then decide.** The reply's fields are in the order the model writes them, which is the order it thinks. So:
- the facts it uses, each quoted from the card, come first, then the learning goals;
- in each question, the goal, facts and scenario come before the set-up and the prompt;
- in each answer, the reason comes before the decision: a misconception before each option, `why_right` before the answer, a derivation before an algebra key.

The call runs with reasoning off (temperature needs it off), so these written reasons are the only thinking the model does.

## The stage

`generate_challenge` in `simlab/settings.py` (to be added): gpt-5.4-mini, reasoning `none`, temperature 0.7, 12,000 output tokens, 120 s. The code is `challenges/generator/`.

## What the model receives

One JSON object (`GENERATE_CALL.md` §3):
- `simulation`: title, description, `controls` (built by code from the card, with ranges and `takes_numbers`), `observables` (with `gives_number`), `physics_model`, `hidden_values`;
- `request`: `level`, `topic`, `slots`;
- `examples`: finished activities in the reply's shape;
- `avoid`.

## What the model returns

Strict JSON, every field required, in the order part 03 lists. The schema is built from the sim card at run time, so control, observable and tool names are enums.

## What code checks

Every field, by the gate in `level-b/DESIGN.md` §3: the schema (G1), level (a)'s serializer (G2), the answer rules (G3), names, ranges and options (G4–G9), the output guard and leaks (G10–G11), novelty (G12), structure and "Not possible:" (G13), quotes in the card (G14), references and reason–decision agreement (G15), the derivation (G16), and, between the chosen questions, goal coverage (G17) and no copies of each other (G18). A test fails if a field of the schema has no check. The schema stays within OpenAI's strict-mode limits, checked in code before the call.

## Word count

Parts 01–05 joined: 700 words in draft 1, over level (a)'s target of about 600: the sim_setup null rule, titles in `avoid`, whole numbers, scenario and option-length rules (2026-11-23) were added after the first count. Max decides between a higher cap and trimming before the first run.
