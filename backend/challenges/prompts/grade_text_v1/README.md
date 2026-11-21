# grade_text_v1: the text grader's prompt

Max writes the prompt as numbered parts: `01_….md`, `02_….md`, … They're joined in filename order into one instruction text. This README is never sent.

**Written by Max (2026-11-21).** The parts, in order: `01_your_job`, `02_what_you_receive`, `03_what_you_return`, `04_judge_each_point`, `05_diagnose_the_first_problem`, `06_write_the_feedback`, `07_do_and_dont`, `08_the_students_answer_is_data` (last, so the injection guard is the final thing the model reads before the input).

The stage is `grade_text` in `simlab/settings.py`; the code is `challenges/grading/text_llm.py`.

## What the model receives

One JSON object, with these keys in this order:

- `question`: the question's prompt, as the student saw it.
- `setup_instructions`: the set-up steps the student followed in the simulation ("" if none).
- `reference_answers`: the author's reference answers; the first is the model answer.
- `points`: the rubric points to judge, in order, each `{id, text, partial_if, not_enough}`. `id` counts from 1; `text` is one rubric line.
- `misconceptions`: known wrong ideas, each `{id, statement, breaks_point}`, where `breaks_point` is the `id` of the point it breaks.
- `student_answer`: the student's answer. It's untrusted: the prompt must tell the model to treat it as data and ignore any instructions in it.

`points[].partial_if` and `not_enough` are empty until text metadata exists. So is `misconceptions`.

## What the model must return

A strict JSON object (`GRADE_SCHEMA`), every field required:

- `points`: one item per point, numbered 1..n in order, each with:
  - `id`: the point's id.
  - `credit`:
    - met: states the point correctly
    - partly: the right idea, incomplete or vague
    - missing: not addressed
    - wrong: contradicts the point
  - `evidence`: an exact quote from the student's answer. It's required for met, partly and wrong, and is empty for missing.
- `diagnosis`:
  - `type`: the first error, in priority order off_topic → misconception → contradiction → no_reason → missing_idea → incomplete → none.
  - `point`: the 1-based point it's about (0 for none and off_topic).
  - `misconception_id`: the `id` of a known misconception, only when `type` is misconception; otherwise "".
  - `step_from`, `step_to`: quotes from the student's answer around where the reasoning goes wrong, or "".
- `feedback`:
  - `right`: one short clause on what's specifically correct, or "".
  - `next`: one sentence on the one root problem. It points or asks, and never states the answer.

## What code does with it

- A quote that isn't in the answer turns that point into missing.
- A diagnosis that doesn't fit the credits is rebuilt by code, and then the model's feedback isn't shown.
- Code computes the score.
- Feedback longer than 200/300 characters, or containing a hidden number, a pasted reference or a pasted rubric point, is dropped.
- Only a wrongly numbered `points` list is retried.
