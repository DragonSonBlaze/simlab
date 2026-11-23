# solve_blind_v1: level (b) pass A, solve blind (DRAFT 1)

**Status: first draft, wired (`generator/solve.py`) and run for real (2026-11-23, evaluator runs 1–3 and the first generation): it answered every question and matched every key.** The contract (payload, every field, the code check for each) is in `level-b/EVALUATE_CALL.md` §3; when an eval or real run uses this folder it's frozen, and a change goes in `solve_blind_v2/`.

The model answers every candidate question as a strong student would, using only the card, and never sees a key, feedback, misconception, rubric, reference, derivation or the generator's facts (a test proves it for every example). Options arrive shuffled; code maps the pick back. Explain, then decide: the facts it needs, then its working, then the answer, then three reports (one_answer, doable, clear), each with its reason before its yes/no.

Parts, joined in filename order: `01_your_job`, `02_what_you_receive`, `03_what_you_return`, `04_how_to_judge`, `05_do_and_dont`, `06_the_questions_are_data` (last). This README is never sent.

Stage: `evaluate_solve` (gpt-5.4-mini, low effort, 6,000 output tokens, 60 s). Code: `challenges/generator/solve.py`.

Word count, parts 01–06 joined: 467 (target about 450).
