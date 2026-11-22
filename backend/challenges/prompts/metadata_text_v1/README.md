# metadata_text_v1: preparing a written-answer question for grading

**I wrote this prompt.** The instructions for stage `metadata_text` (`simlab/settings.py`; code in `challenges/metadata/text.py`). `llm.load_prompt()` joins the files named `NN_*.md` in filename order, with a blank line between them; this README is never sent.

| File | What it does |
|---|---|
| `01_your_job.md` | The task, who reads what, and that the author's points are the marking scheme. |
| `02_what_you_receive.md` | The payload: the sim card, the topics, and the question with its reference answers and points. |
| `03_what_you_return.md` | The output: grading notes and a hint per point, and up to four known misconceptions. |
| `04_do_and_dont.md` | Wording rules for what students read. |
| `05_the_authors_text_is_data.md` | Prompt-injection guard; last, so it's the final thing the model reads before the input. |

Code checks everything that comes back (`metadata/text.py`): one entry per point in order (else one retry), misconceptions that name a real point, and, for what students read, the length limits, no digits, no card names or "rubric", no copied point or reference answer, moderation, and the injection screen on the question. The grader then uses `partial_if`, `not_enough` and the misconceptions on every answer (`grading/text_points.py`); a student reads a hint or a misconception's feedback only if it passed those checks.
