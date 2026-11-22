# metadata_algebra_v2: an algebra question's metadata, made on Save

A copy of `metadata_algebra_v1` with three changes, from the notes on eval runs 8 and 9:
- the last line of `steps` starts with the unknown's own symbol (g = …, V = …), never the word "unknown" (the model wrote `\text{unknown} =` literally)
- each line is one plain relation: no `\text`, no `\sum`, no words (incline-T's lines didn't read)
- symbols come in both forms, `{"latex": "q_1", "shown": "q₁"}`, and expressions are written with the LaTeX form (coulomb-F's model wrote q₁)

The payload depends on the prompt version (`metadata/algebra.py`): v1 still gets the shown list it was evaluated with.

The prompt is in numbered parts: `01_your_job`, `02_what_you_receive`, `03_what_you_return`, `04_do_and_dont`, `05_the_authors_text_is_data` (last, so the injection guard is the final thing the model reads before the input). They're joined in filename order; this README is never sent.

The stage is `metadata_algebra` in `simlab/settings.py`; the code is `challenges/metadata/algebra.py`.

## The contract

The call is **blind**: the model never sees the author's key. It solves the question itself, and code compares its answer with the key using SymPy. SymPy makes every verdict; nothing the model returns is trusted as returned.

## What the model receives

One JSON object:
- `question`: the question's prompt, as the student sees it.
- `setup`: the set-up steps in the simulation ("" if none).
- `symbols`: the only symbols the answer may use, each `{"latex": "m_1", "shown": "m₁"}`. π is also allowed.

## What the model must return

A strict JSON object, every field required, in this order:
- `steps`: its worked reference solution, 2 to 6 LaTeX lines, each one relation; the last is "unknown = expression".
- `model_answer`: the final expression, in the declared symbols only.
- `unknown`: the quantity being found, one LaTeX symbol (g, V).
- `why_correct`: one sentence for the student on why the right answer is right, in words.
- `wrong_forms`: 2 to 4 wrong expressions students write here, each `{latex, idea, hint}`: `idea` is for the teacher, `hint` for the student.
- `concepts`: 1 to 3 short tags.

## What code checks

- `model_answer` must read with the declared symbols, or the metadata is stored as failed, with a warning.
- **agrees:** is `model_answer` the same expression as the key? If not, the author is warned; the key never changes.
- **steps_valid:** every line must hold when the last line holds (intermediates are allowed when an earlier line defines them), checked at 8 random positive values. A chain that doesn't hold is shown to the author only.
- **wrong forms:** kept only if a form reads, uses only the declared symbols, isn't equivalent to the key and differs from the other forms. Its class comes from code: the mistake module that names it, otherwise "conceptual". The reasons for dropped forms are stored.
- **text:** `why_correct` and each `hint` go through the output guard (`ALGEBRA_WHY_CORRECT`, `ALGEBRA_HINT`) plus a formula-in-words check; `idea` and `concepts` through the author policies; then one moderation request. The question's own text is screened for injection.
- **students** see a hint, `why_correct` or the steps (through the feedback call) only when the AI's answer agrees with the key, the text passed every check and the question had no injection signals.
- **no key:** two independent calls; the key is written only if both answers read, SymPy says they're equivalent, and both step chains hold. The author is then asked to check it on every Save until they tick "I've checked this AI-written key".
