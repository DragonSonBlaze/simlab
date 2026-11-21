# Testing

Three levels of tests cover the author pages and the author API. Run the commands from the folder named in each section, with both Docker apps running.

| Level | Where | Count | Needs the apps running? | Leaves data behind? |
|---|---|---|---|---|
| Backend unit tests | `backend/challenges/tests*.py` | 113 | the `api` container | no (Django uses a throwaway test database) |
| Frontend unit tests | `frontend/tests/*.test.js` | 98 | the `web` container, or Node on the host | no (pure functions only) |
| End-to-end test | `frontend/tests/e2e/author-flow.e2e.js` | 8 steps | the backend | no (deletes its own challenge, even when a step fails) |

## Backend unit tests

In `backend/`:

```bash
docker compose exec api python manage.py test challenges
```

| File | What it covers |
|---|---|
| `tests.py` | the starter's 11 tests for the student API |
| `tests_author.py` | the author API: create, validation errors (400), update in place keeping student attempts, ownership of question ids, `status` can't be set by the client, the author view has the answer keys and the student view has none, delete with cascade, list counts, and every save warning |
| `tests_cleanup.py` | the `cleanup_test_data` command: dry run, `[e2e]`-only by default, `--all-authored` keeps the seeded examples |
| `tests_llm.py` | the LLM layer with a fake OpenAI client: one retry only on a malformed reply, no retry on timeouts, rate limits or HTTP errors, the 10 s deadline, one logged `LLMCall` row per request |
| `tests_grading.py` | `grade()` without the LLM: text standardising, choice (the author's feedback and fallbacks, invalid responses), numeric (the tolerance edge, the author's common wrong answers first, half credit within 2× the tolerance, the five generic messages, invalid input, no answer key), text (empty, too long, exact match), feedback never containing the key, unexpected errors becoming "not graded", and the attempts endpoint saving the grade |

## Frontend unit tests

In `frontend/`:

```bash
docker compose exec web npm test     # or on the host: npm test
```

| File | What it covers |
|---|---|
| `tests/form.test.js` | converting the form to the API payload and back (`toPayload`, `fromAuthorChallenge`), number parsing, % tolerance, writing set-up steps from values, mapping server errors to form fields, and the form reducer |
| `tests/evalHelpers.test.js` | the Evaluation page's logic: number formatting, headline numbers and their differences between two runs, pass rate by case type, merging two runs' cases, the "failures only" and "only where the runs differ" filters, and every field showing "–" when a run lacks it |
| `tests/validate.test.js` | every pre-Save check in `validate.js`, including the cases that must not raise an error |

Node's built-in test runner is used, so no test packages are installed.

## End-to-end test

This drives the live backend with the frontend's own form code, the way the editor does. In `frontend/`, on the host:

```bash
npm run test:e2e
```

The steps:
1. The sample passes the client checks.
2. Creating it returns 201 with no warnings.
3. Loading it back gives the same payload.
4. Students see it, with no answer keys.
5. A student submits an answer.
6. Editing it keeps the question ids and that answer, and returns warnings.
7. A bad save gives a 400 under the right question and changes nothing.
8. Deleting it returns 204.

Its challenge is titled `[e2e] Gravity on Planet X`.

## Manual check in the browser (http://localhost:5173)

1. **Create:** Add challenge → New challenge (or `/author/new?sample=1`) → Save. You should see "Saved", and the address changes to `/author/<id>/edit`.
2. **Save again:** it updates rather than duplicates. The list shows one row, with its question count.
3. **Warnings:** set Length 1 to 2 in a question and Save. An amber "Saved with warnings" dialog appears, and clicking a warning jumps to its question.
4. **Errors:** click Save on an empty form. A dialog lists every problem, and clicking one jumps to that field.
5. **Student side:** Preview, then answer and Submit. With the sample challenge:
   - Choice: each option shows the author's feedback for it.
   - Numeric: 1.18 is correct (green), 1.25 is close (amber, half credit), 1.419 and 0.59 get the author's hints (Earth's gravity, half a swing), 3 or 11.79 is wrong (red, one of the polite generic messages), and "abc" asks for a number (blue, not graded). The feedback never shows the key or the tolerance.
   - Written: the second model answer in a different case counts as correct. Other text says grading isn't implemented yet; the LLM branch comes next.
6. **Removing an answered question:** the editor warns that its student attempts will be deleted on Save.
7. **Delete:** from the list or the editor header. The message states the question and attempt counts.

## Undoing test data

The browser check and an interrupted end-to-end run can leave challenges in the dev database. In `backend/`:

```bash
docker compose exec api python manage.py cleanup_test_data                      # list "[e2e] …" challenges (dry run)
docker compose exec api python manage.py cleanup_test_data --yes                # delete them
docker compose exec api python manage.py cleanup_test_data --all-authored       # list every non-seeded challenge
docker compose exec api python manage.py cleanup_test_data --all-authored --yes # delete them
```

- **Dry run by default:** without `--yes`, nothing is deleted.
- **Cascade:** deleting a challenge also deletes its questions and their student attempts.
- **Never touched:** the simulations and the seeded placeholder challenge.
- **Real challenges are at risk with `--all-authored`:** it also removes challenges you authored for real, so check its list first.
- **Full reset:** `docker compose down -v` then `docker compose up -d` wipes the whole database and reloads the seed.
