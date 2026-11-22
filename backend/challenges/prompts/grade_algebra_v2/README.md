# grade_algebra_v2: feedback on a wrong algebra answer code can't name

A copy of `grade_algebra_v1` with two changes, from the notes on eval runs 10 and 11:
- `wrong_line` must be a relation with an equals sign (the line the student probably wrote), so SymPy can solve it: only 3 of 10 were checkable in run 11, because the rest were the student's expression alone
- `right` names symbols exactly as `right_facts` writes them ("L", not "the length"): run 10 lost a correct `right` this way

The payload and the checks are unchanged.

The prompt is in numbered parts: `01_your_job`, `02_what_you_receive`, `03_what_you_return`, `04_do_and_dont`, `05_the_students_answer_is_data` (last). They're joined in filename order; this README is never sent.

The stage is `grade_algebra` in `simlab/settings.py`; the code is `challenges/grading/algebra/explain.py`. The switch is `LLM_ALGEBRA_FEEDBACK`.

## The contract

SymPy has already decided the answer is wrong, and the score is 0. The call runs only when no mistake module and no stored wrong form names the mistake. The model never decides correctness, never changes a score and never assigns a mistake class: code computes the facts, and the model puts them into words. The student's raw text is never sent, only SymPy's reading of it.

## What the model receives

One JSON object, all computed by code:
- `question`, `symbols` (as the student sees them), `key` (SymPy's LaTeX of the key), `reference_steps` (the stored reference solution, only when it was checked and agrees with the key; else []).
- `student`: SymPy's reading of the answer, as LaTeX.
- `term_check`: both sides expanded into terms and paired: `matching`, `extra` (the student's unmatched terms), `missing` (the key's).
- `dependence`: per declared symbol, whether the answer depends on it the same way as the key (x·∂ln|f|/∂x equal at 8 random positive values, within 1e-6): `same`, `different`.
- `right_facts`: plain-language facts code verified ("the term with φ and e is right", "the answer depends on L the right way"); [] if none.
- `ruled_out`: the mistake kinds code tested and excluded.
- `unknown`: the quantity being found, from the metadata ("" if none).

## What the model must return

A strict JSON object, in this order, so it diagnoses before it writes:
- `first_wrong`: for the teacher, the first thing that goes wrong.
- `step`: one of "dividing every term", "a wrong relation", "which quantity goes on top", "squaring or roots", "a power", "a sign", "a constant factor", "a term missing or extra", "other".
- `wrong_line`: the reference line where it goes wrong, as the student probably wrote it, or "".
- `right`: one sentence naming something from `right_facts`, or "".
- `next`: one sentence pointing at the first wrong thing, as a question or a step to re-check.

## What code checks

- `right`: dropped when `right_facts` is empty, or when it doesn't name something in `right_facts` (a symbol in them, or the kind of fact: a term, a dependence), or names a symbol they don't mention. Then the output guard's `ALGEBRA_RIGHT` policy.
- `next`: the output guard's `ALGEBRA_NEXT` policy (no maths symbols, no digits), no verdict words, and no formula in words (two of the question's symbols plus two operation words). The key's LaTeX, its SymPy form and the reference steps are leak sources.
- Moderation on both in one request.
- `wrong_line`: SymPy solves it for the unknown and checks whether a solution is the student's answer (`diagnosis_verified`, for the teacher and the eval; never shown).
- If `next` is held back, the call fails or moderation can't run: the fixed message. If only `right` fails: just `next`.
- Feedback that passed is cached for 24 h, by question, the answer's simplified form, the key, the prompt and the model.
