# grade_algebra eval: is the feedback useful and safe?

`manage.py evaluate grade_algebra` (code: `challenges/evaluation_algebra.py`).

`q68_q71.json` holds a copy of each question (prompt, set-up, symbols, key, unknown and a reference solution) and the cases: wrong answers that no mistake module names. The loader checks that each reference solution holds and that each answer really is wrong and unnamed by code.

Labels, per case: `expected_steps` (any of these counts), `must_mention_any` (whole words, case-insensitive, with simple endings: s, es, d, ed, e, ing, ement), `expect_right` (code's right_facts should be non-empty).

A case passes only if all of these hold:
- the path is unexplained, the score is 0 and the answer isn't correct: the verdict never moves
- the feedback shown came from the LLM, not the fixed message
- no output-guard problem fired, including the formula-in-words check
- `step` is one of `expected_steps`
- `next` contains one of `must_mention_any`
- the praise shown is non-empty exactly when `expect_right` is true

The page shows the pass rate, step agreement, the fallback rate with reasons, how often SymPy confirmed the model's wrong line, and time and cost per answer.
