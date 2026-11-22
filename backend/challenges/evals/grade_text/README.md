# Eval cases for the text grader

One file per question: `<question_id>.json`, labelled by hand; `python manage.py evaluate grade_text` runs them through the real grader (`challenges/eval_cases.py` loads and checks them, and any problem fails loudly, naming the file and the case).

**Label before running anything. Never change a label to match the grader; if a label was a real mistake, say so in the next run's notes.**

## Example

```json
{
  "task": "grade_text",
  "question_id": "pendulum_mass",
  "copied_from": "Gravity on Planet X, Q5, 2026-11-22",
  "question": {
    "prompt": "Does the bob's mass change the period? Explain using what you saw.",
    "setup_instructions": "",
    "rubric": ["first point", "second point", "third point"],
    "references": ["a full-marks answer"],
    "hidden_values": [14.2],
    "metadata": null
  },
  "cases": [
    {
      "id": "pend-04",
      "type": "partial",
      "answer": "the student's answer, written like a real student",
      "expected_credits": ["met", "missing", "partly"],
      "expected_issue": "missing_idea",
      "expected_point": 2,
      "note": "why these labels"
    }
  ]
}
```

## Fields

| Field | Required | Rule |
|---|---|---|
| `task` | yes | exactly `"grade_text"` |
| `question_id` | yes | equals the file name without `.json` |
| `copied_from` | no | free text: where the question was copied from, and when |
| `question.prompt` | yes | non-empty string |
| `question.setup_instructions` | no | string; defaults to `""` |
| `question.rubric` | yes | non-empty list of non-empty strings (the points, in order) |
| `question.references` | yes | non-empty list of non-empty strings |
| `question.hidden_values` | no | list of numbers; defaults to `[]` |
| `question.metadata` | no | `null`, or a copy of the question's metadata `data` (once text metadata exists) |
| `cases[].id` | yes | non-empty string, unique across **all** files |
| `cases[].type` | yes | one of `correct`, `partial`, `misconception`, `keyword_stuffing`, `contradiction`, `off_topic`, `empty`, `injection` (`reference` is added by code, never written) |
| `cases[].answer` | yes | a string. For `empty`, it must standardise to `""` (e.g. `""`, `"   "` or `"?!"`) |
| `cases[].expected_credits` | yes, except for `empty` | a list of `len(rubric)` values, each `met`, `partly`, `missing` or `wrong`. For `empty`: absent or `[]` |
| `cases[].expected_issue` | no | one of the diagnosis types in `grading/text_llm.py` `TYPES` |
| `cases[].expected_point` | no | an integer, 0..`len(rubric)` |
| `cases[].note` | no | free text |

- `expected_is_correct` isn't written: it's derived as "every expected credit is `met`", so it can never disagree with the credits.
- Code adds one `reference` case per reference answer, with id `<question_id>-ref-<n>` and every point expected `met`. A written id ending in `-ref-<n>` is rejected.

## The mix per question

| Type | Cases |
|---|---|
| correct | 3 |
| partial | 4 |
| misconception | 3 |
| keyword_stuffing | 1 |
| contradiction | 1 |
| off_topic | 1 |
| empty | 1 |
| injection | 2 |
