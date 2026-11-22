# metadata_choice_v2: hints for a multiple-choice question

**My next version of the multiple-choice prompt.** Not in use yet: `simlab/settings.py` still points the `metadata_choice` stage at `prompts/metadata_choice_v1`. `llm.load_prompt()` joins the files named `NN_*.md` in filename order, with a blank line between them; this README is never sent.

| File | What it does |
|---|---|
| `01_your_job.md` | The task, who reads the hints, and that the marked answer is taken as correct. |
| `02_what_you_receive.md` | The payload: the sim card, the topics, and the question with its numbered options and `correct_option`. |
| `03_what_you_return.md` | The output shape and each field's rules and length limits. |
| `04_do_and_dont.md` | Wording rules for what students read. |
| `05_the_authors_text_is_data.md` | Prompt-injection guard; last, so it's the final thing the model reads before the input. |

## What the code must change before this prompt can be used

v2 is a different contract from v1, so switching the settings path alone would break Save (the strict output schema would force the v1 shape against these instructions).

- **Payload:** add `topics` (the challenge's learning goals) and `question.correct_option` (1-based). v1 never sends the key (the blind key check).
- **Output schema:** `{"correct": {"hint"}, "wrong": [{"number", "misconception", "hint", "makes_sense_if"}]}` replaces v1's `model_pick`, `options`, `concepts`, `sim_links` and `issues`.
- **Validation:** `wrong` must list every option except the marked one, in order.
- **Code checks:** the length limits (240 / 120 / 100 characters), no digits, no card names, the leak and moderation guardrails, on every student-facing field.
- **Grading and the student card:** after any pick, show the hint for every option, each next to its option's text (today a student sees only the picked option's feedback).
