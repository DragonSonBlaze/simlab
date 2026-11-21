# Assumptions and decisions

Where the task left a choice open, this file says what I assumed and why. Each point names where to change it if the assumption turns out to be wrong. The reasons behind the larger design choices are in `DESIGN.md`, and how to run the tests is in `TESTING.md`.

It covers what is built so far:
- the author pages (`/author`)
- the author API (`/api/author/challenges/`)
- the save checks
- grading without the LLM
- the tests

The LLM grading of written answers and its eval will be added here when they land.

---

## Users and access

- **No logins or roles.** The starter has no authentication and the task doesn't ask for any. "Author" and "student" are just different pages.
- **Answer keys are only on the author API.** `/api/author/challenges/` returns answers, tolerances, rubrics and choice feedback. The student endpoints never do; `test_author_get_has_keys_and_student_get_has_none` checks this.
- **One place to lock the author API down later:** `AUTHOR_PERMISSIONS` in `backend/challenges/add_challenge_views.py`, currently `AllowAny`. Swap in an `IsAuthor` permission once logins exist.
- **The author API is throttled** to 120 requests a minute per client (`ScopedRateThrottle`, scope `author`). Without logins it's the only brake on a script hammering it. The student endpoints are not throttled.
- **Attempts are anonymous.** `Attempt` has no student field, so there's no per-student history. That's left as the starter has it.

## PhET simulations

- **PhET sims are black boxes.** The page can't read or set their state. So:
  - students set the sim up from the written `setup_instructions`, which is why set-up steps are required on every question;
  - students type in what they measure, and grading trusts the reported value.
- **`sim_setup` still holds the set-up as values on PhET questions** (for example `{"length": 0.5, "gravity": "Planet X"}`). Students don't get an automatic set-up button on PhET; that's the starter's behaviour. The save checks use these values instead (see below), and the editor's "Write steps from values" button turns them into prose.
- **`sim_setup` is sent to students**, as the starter's `QuestionSerializer` already does. So a hidden value must never go there. The answer-leak check covers it.
- **Sim cards are loose:** some parameters have no min/max, and `control` is free text. The checks only warn when the card has the information, and never block a save because of the card.

## Questions

- **One question form for every type.** The answer type only switches the answer-key section. The editor keeps all three keys while you switch, so nothing typed is lost. Only the active type's key is saved, and the server empties the others.
- **`kind` is optional:** predict, experiment, measure, explain, or none. A missing `kind` is saved as none.
- **Order comes from the question's position in the list**, never from the client.
- **Numeric:**
  - The tolerance is stored as an absolute ± in the question's unit, as the starter's `tolerance` field is.
  - The editor also accepts a % tolerance and converts it using the answer value before sending.
  - The unit is optional, because a count (loops, nodal lines) has none.
  - New column `wrong_answers`: common wrong answers the author expects, each with a hint. They're recommended, not required: the author is asked to assume students may skip a unit conversion or use g = 10 instead of 9.8, work out the value each mistake gives, and write a hint that points at the mistake without giving the answer. They're never sent to students. A hint matches answers within the question's tolerance of its value.
- **Choice:**
  - Exactly one correct option, 2 to 10 options, no two the same (ignoring case and surrounding spaces).
  - The editor tracks the correct option by the option itself, not its position, so deleting an earlier option can't silently move the right answer. The API still receives and stores a 0-based index.
  - New column `choice_feedback`: one feedback text per option, shown to a student after they pick it. Each wrong option's feedback should target the misconception behind it. A blank is allowed, but a wrong option without feedback gets a warning.
  - Anything calling the API must send `choice_feedback` as a list the same length as `choices` (blanks allowed). The editor always does.
  - `choice_feedback` is never sent with the question to students, because it would give the correct option away.
- **Text (written answers):**
  - `answer` holds a list of reference answers; the first is the model answer. No migration was needed, since `answer` is already a JSON field.
  - `rubric` stays a text field with one criterion per line. Blank lines are dropped.
  - Fewer than 2 criteria gets a warning, because partial credit then isn't possible.
- **New optional column `measured_with`:** the name of the tool or readout on the sim card used to measure the answer (for example `period_trace`). It's checked against the card.

## Saving

- **Checks run when Save is pressed, not while typing.** The form checks itself first, so obvious mistakes never reach the server. Each bad field is outlined, and a dialog lists every problem. Editing a field clears only that field's mark; everything is checked again on the next Save.
- **The server is the authority on validation.** It repeats every check the form makes, because anything can call the API directly, including a level (b) generator. The form's checks are only there to be quick.
- **Errors block the save; warnings don't.**
  - **Errors** (HTTP 400, nothing is written):
    - a missing field
    - a numeric key that isn't a number, or a tolerance of 0 or less
    - fewer than 2 options, or no correct one
    - a text question with no model answer or no rubric
    - a question id from another challenge
  - **Warnings** (saved anyway; the author decides):
    - a set-up value outside the sim card's min/max
    - a control that isn't on the card
    - a number for a control that has no numbers (pendulum friction)
    - set-up steps that don't mention a set-up value
    - a `measured_with` tool not on the card
    - a tolerance above 20% or under 1% of the answer
    - a numeric answer written anywhere students can see it
    - the rubric and feedback points above
  - A warning is a judgement call. A tight tolerance can be deliberate, and a sim card can be incomplete. So the author keeps the final say.
- **The save checks are code rules only, with no LLM call.** Saving is fast and costs nothing. Code can't tell whether the prose makes sense or whether an answer key is physically right; that is the author's job here, and level (b)'s problem to solve for generated keys.
- **The server tidies what it stores:** text is trimmed, blank learning goals and blank extra reference answers are dropped, and the rubric keeps only its non-blank lines.
- **A saved challenge is `ready` and students see it straight away.** There's no draft or review step yet; level (b) needs one for generated challenges. The status is set by the server, never by the client, and a save also clears any old generation `error`.
- **Edits update questions in place**, matched by id, so students' attempts survive an edit. A question id must belong to the challenge being edited, and a create (POST) may not carry question ids at all.
- **Removing a question deletes its attempts** (the starter's cascade). The editor asks first, shows how many attempts there are, and the removal only happens on the next Save. Deleting a challenge works the same way.
- **Each save is one database transaction:** a challenge is never half saved.
- **Size limits** on every text and list (for example 50 questions, 10 options, 20 set-up values, 255 characters for a title), so one request can't store anything huge.

## Tests and test data

- **The end-to-end test runs against the live dev database**, not a copy, because it checks the real running API and the real frontend code together. It titles its challenge `[e2e] …` and deletes it at the end, even when a step fails.
- **`manage.py cleanup_test_data` assumes:**
  - test challenges either start with `[e2e]`, or (with `--all-authored`) are anything except the seeded examples;
  - the seeded examples are the challenges listed in `challenges/fixtures/examples.json`.

  It never touches the simulations. It only lists unless given `--yes`.
- **Backend and frontend unit tests leave nothing behind:** Django tests use a throwaway database, and the frontend tests only call pure functions.

## Known limits

- **Hidden values can be read from `/api/simulations/<id>/`.** It returns the sim card's `physics_model`, including values such as Planet X's gravity. That's the starter's design (its `test_sim_card` asserts it), so it was left alone. The author page shows the physics model on purpose, marked "authors only", because authors need it to write answer keys.
- **Measured answers are only as honest as the student.** A PhET sim can't report what it shows, so the grader can't tell a real measurement from a calculated one.
- **`measured_with` has no input in the editor yet.** It is saved, loaded and checked, but an author can only set it through the API (the sample challenge carries one).
- **Server error messages start with the API field name** in the dialog (for example "answer: Mark the correct option."). The right input is still outlined; the wording is just less friendly than the form's own messages.
- **The server reports choice errors once for the whole option list**, not per option, and reports a question's answer-key errors only after its basic fields (prompt, set-up steps) are valid. The form's own checks catch these first, so an author rarely sees this.
- **Attempts don't record which version of a question they answered.** Edits update questions in place, so after an edit an old attempt's grade may reflect the old answer key. How I would have added versioning with more time is in `FUTURE_SCOPE.md`.
- **The checks can't tell whether a question's prose fits the sim**, only its structured set-up values and `measured_with`. `FUTURE_SCOPE.md` sketches how question metadata could close that gap, and how student and teacher access could be separated.
- **Written answers are only partly graded.** Empty, too-long and exact-match answers are graded in code. Any other written answer is saved with "Grading is not implemented yet" until the LLM branch is built.
- **The student-facing feedback messages are a first draft** (`backend/challenges/grading/messages.py`). They follow the rules below but will be reworded.

## Grading (code only, no LLM)

- **Choice and numeric answers never use an LLM.** Code decides them instantly and for free, so they need unit tests but no eval.
- **Choice:**
  - The student's answer must be an option index sent as a whole number.
  - The feedback is the author's text for the option picked. If that text is blank, a general "correct" or "try it in the sim" message is shown, which never names the right option.
  - There's no partial credit.
- **Numeric:**
  - The answer box takes a plain number. "1,2" or "1.2 s" is rejected with a request for a number, not guessed at.
  - **Correct:** within the tolerance. The edge itself counts, with a tiny allowance for floating-point error.
  - **The author's common wrong answers:** next, in the author's order. The first one within the tolerance gives its hint.
  - **Close:** within twice the tolerance, for half credit.
  - **Wrong:** anything else gets one of five polite generic messages, such as "Not quite. Please check the values you set in the simulation and try again." The message is chosen from the answer, so resubmitting the same value gives the same message.
- **Hints are a property of the question.** Specific feedback only comes from what the author wrote. No automatic guessing at slips, and no LLM writing feedback for choice or numeric answers.
- **Feedback never reveals the key or the tolerance, and never says "too high" or "too low".** Students can resubmit freely, so a direction would let them home in on the answer without using the sim.
- **Written answers are compared after standardising both sides:** lowercase; apostrophes removed, so "doesn't" equals "doesnt"; other punctuation turned into spaces; spaces collapsed. Only an exact match counts. There's no fuzzy matching, because "mass cancels" and "mass doesn't cancel" look almost the same.
- **A written answer over 1,500 characters is sent back** to be shortened rather than graded.
- **A question with no usable answer key** (such as the starter's placeholder) is saved with "can't be checked automatically yet".
- **An answer that wasn't graded has an empty score, not 0:** no usable key, input that isn't an answer ("abc" in a number box, an empty explanation), or grading not built yet. The student card colours results green (correct), amber (close), red (wrong) and blue (saved but not graded), so these never look like a wrong answer.
- **A bug inside grading never becomes an error page.** It's logged, and the student is told the answer is saved but couldn't be checked right now.
