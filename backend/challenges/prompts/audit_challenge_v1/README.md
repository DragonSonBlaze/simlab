# audit_challenge_v1: level (b) pass B, audit with the answer (DRAFT 1)

**Status: first draft, not wired, never run.** Max reads the wording before any real call. The contract is in `level-b/EVALUATE_CALL.md` §4–§6; when an eval or real run uses this folder it's frozen, and a change goes in `audit_challenge_v2/`.

The model grades each part of each audited question, and the challenge as a whole, with the key in front of it and the blind answer beside it. Every part is explain-then-decide: checks (criterion, met, quote), reason, grade, confidence, fix. Code keeps each grade inside the band its checks allow, verifies every quote, and makes every overall, drop and pick: the model grades, code decides.

`05_what_good_looks_like` uses the definitions in `level-b/DECISIONS.md` §D.3 word for word. D.3 gives an example for four of the option types (misconception, misread_sim, procedural_slip, filler), so the other three have none.

Parts, joined in filename order: `01_your_job`, `02_what_you_receive`, `03_what_you_return`, `04_check_the_intended_answer`, `05_what_good_looks_like`, `06_the_scale`, `07_do_and_dont`, `08_the_challenge_is_data` (last). This README is never sent.

Stage: `evaluate_audit` (gpt-5.4-mini, low effort, 10,000 output tokens, 90 s). Code: `challenges/generator/audit.py`.

Word count, parts 01–08 joined: 1120; over the target of about 900, because part 05 quotes D.3 word for word and part 03 lists every part's criteria. Max decides whether to trim before the first run.
