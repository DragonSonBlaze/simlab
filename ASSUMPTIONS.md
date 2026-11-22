# Assumptions and decisions

Where the task left a choice open, this file says what I assumed and why, and where to change it if the assumption turns out to be wrong. The reasons behind the larger design choices are in `DESIGN.md`, how to run the tests is in `TESTING.md`, and what I would build next is in `FUTURE_SCOPE.md`.

It covers everything I built for level (a):
- the author pages and API, and the save checks
- grading for choice, numeric (frozen), algebra and written answers
- question metadata made by an LLM on Save, for choice and written-answer questions
- the text grader and its eval
- the output guard, the injection screen and the teacher's review list
- the Results and Evaluation pages
- the two challenges I submitted
- the tests

---

## Users and access

- **No logins or roles.** The starter has no authentication and the task doesn't ask for any. "Author" and "student" are just different pages.
- **Answer keys are only on the author API.** `/api/author/challenges/` returns answers, tolerances, rubrics and choice feedback. The student endpoints never do; `test_author_get_has_keys_and_student_get_has_none` checks this.
- **One place to lock the author API down later:** `AUTHOR_PERMISSIONS` in `backend/challenges/add_challenge_views.py`, currently `AllowAny`. Swap in an `IsAuthor` permission once logins exist.
- **The author API is throttled** to 120 requests a minute per client (`ScopedRateThrottle`, scope `author`). Without logins it's the only brake on a script hammering it. The student endpoints are not throttled.
- **Attempts are anonymous.** `Attempt` has no student field, so there's no per-student history. That's left as the starter has it.
- **The teacher pages are open too.** Review (`/author/review`), Results (`/author/:id/results`) and Evaluation (`/evaluation`) show students' answers, so they would sit behind the same author login as the editor once logins exist.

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
- **The save checks are code rules only.** Code can't tell whether the prose makes sense or whether an answer key is physically right. For choice questions, the AI check made on Save (see "Question metadata") now gives a second opinion on the key and flags unclear wording, as warnings only; for other types it's still the author's job, and level (b)'s problem to solve for generated keys.
- **The server tidies what it stores:** text is trimmed, blank learning goals and blank extra reference answers are dropped, and the rubric keeps only its non-blank lines.
- **A saved challenge is `ready` and students see it straight away.** There's no draft or review step yet; level (b) needs one for generated challenges. The status is set by the server, never by the client, and a save also clears any old generation `error`.
- **Edits update questions in place**, matched by id, so students' attempts survive an edit. A question id must belong to the challenge being edited, and a create (POST) may not carry question ids at all.
- **Removing a question deletes its attempts** (the starter's cascade). The editor asks first, shows how many attempts there are, and the removal only happens on the next Save. Deleting a challenge works the same way.
- **Each save is one database transaction:** a challenge is never half saved.
- **Saving an algebra question waits for its metadata call** when the question changed: measured, 4.0 s on average (3.0–6.5 s) for the call plus 0.9 s for moderation, so about 5 s with a key. With an empty key it makes two calls, about 10 s. The calls for a challenge's questions run one after another.
- **Size limits** on every text and list (for example 50 questions, 10 options, 20 set-up values, 255 characters for a title), so one request can't store anything huge.

## Question metadata (made by an LLM on Save)

After the call with Sailesh, LLM-made metadata on each question is the default, because a question is written once and its cost is paid once.

- **One call per changed question, on Save,** and only for answer types that have a generator: choice and written answers. Numeric questions get empty metadata (`{}`). A question whose prompt, set-up, options or rubric, references and key haven't changed (and with the same prompt file and model) reuses its stored metadata, so editing a title or an option's feedback makes no call.
- **Save never fails because of it.** A failed call (timeout, rate limit, a reply still malformed after one retry, a missing key) saves the question with metadata `{"status": "failed", …}` and a warning; the next Save tries again. I chose this over blocking Save, which would stop all authoring whenever OpenAI is down.
- **A blind key check.** The model never sees the answer key, the option feedback or a rubric. It answers the question itself, and code compares its pick with the author's key. If they differ, the author gets a warning and students never see the AI's suggestions for that question. The LLM never changes the key.
- **Students see AI text only when it passed the output guard and the model agreed with the key,** and only for an option whose author feedback is blank. The author's own feedback always wins. The guard rejects, among other things, anything over 300 characters, any digit, a hidden number, a copied answer and, on a wrong option, the correct option's text (only when that text is at least 2 words, so "Yes"/"No" options don't misfire). A paraphrase of the answer can't be caught by code; the prompt forbids it, and a metadata eval would measure it (future scope).
- **The model sees the sim card's `physics_model`,** because answering needs it. Its numbers are kept out of student text by the check above.
- **Sim-card links are kept only if they are exact `name`s on the card.** The rest are dropped and recorded in `dropped_links`, without a warning: it's the model's mistake, not the author's.
- **The metadata is never sent to students,** and any `metadata` a client sends is ignored. Only the author API returns it (read-only).
- **`LLMCall.challenge` is empty for a create.** The calls run before the challenge exists, so only calls made on an edit are linked to their challenge.
- **On by default; `LLM_METADATA_ON_SAVE=0` turns it off** (metadata `{"status": "off"}`). It is always off under `manage.py test`, so no unit test can reach OpenAI. The end-to-end test does make a real call.
- **The multiple-choice prompt in use is `metadata_choice_v1`,** a first draft I wrote with Claude. My own `metadata_choice_v2` is saved next to it and is the next version; it needs a blind check in front of it and a different output shape, so it isn't wired in yet. The written-answer prompts (`grade_text_v1`, `metadata_text_v1`) are mine.
- **With metadata turned off, Save keeps stored metadata** while it still fits the question (same change hash); a question that changed gets `{"status": "off"}`.
- **The model is gpt-5.4-mini, at low reasoning effort, for every stage.** I measured gpt-5.5 for the algebra stages; on my evals it was no more accurate and several times slower, so every stage uses gpt-5.4-mini (measured against gpt-4.1-mini earlier: the same speed, tidier output). On the algebra evals, gpt-5.5 at medium effort passed 8/10 twice on deriving keys (mini: 10/10, 9/10) at 17–37 s per call (mini: about 4 s), and 8/10 twice on algebra feedback (mini: 7/10, 9/10). gpt-4.1-mini also tended to link every control on the sim card, not just the ones the question uses. gpt-5.5 is used only by the optional eval judge.

## Guardrails and review

- **The model has no tools and no write access,** so the risk is what it writes. **Every piece of LLM-written text goes through one output guard** (`guardrails/output.py`) before anyone sees it, with a policy per kind of field: empty or too long or too short, code or markup, garbled text, swear words, praise or blame aimed at the student, the model talking about itself, words students never see (rubric, card names), hidden numbers, digits, maths symbols, option numbers, a verdict that contradicts the grade ("Correct" on a wrong option), a copied answer (whole, or a run of 6 words), and tools or controls from another simulation's card. Then one moderation request. Author-facing text gets the safety checks but not the student-only ones.
- **Code can't catch a fluent, false physics claim.** A well-written sentence that states wrong physics passes every check. That's left to the eval, the teacher's review and the author reading the metadata panel.
- **My own message templates pass the same rules as the LLM.** A test runs every template in `grading/messages.py` through the guard, and all of them pass.
- **Moderation fails closed.** If it can't run, unchecked model text is never shown: written-answer feedback uses the hint or a fixed message, and metadata is stored as failed and retried on the next Save.
- **Every student answer, of every type, is screened for prompt injection and flagged for the teacher, never blocked. Every piece of LLM-written text, including stored metadata, passes the code guard before anyone sees it.** The screen runs once in `grade()`, before any grader, so a choice, numeric or algebra answer, or a written answer too long to grade, is screened like any other.
- **The injection screen never blocks.** It's a phrase list, so it can't prove an injection and an honest student may match it. A hit marks the attempt for review and keeps the phrases found; the student still gets their grade.
- **Stored metadata isn't trusted because it passed once.** Each time Save reuses it, today's code checks run over it again (no LLM call), and `manage.py recheck_metadata` does it for every question.
- **What marks an attempt for review:** injection-like phrases in the answer, the moderation check flagging the answer, the moderation check not running, or the answer not being graded (a failed LLM call or a bug). Blocked feedback and quote failures don't, to keep the list short; they're recorded in eval runs.
- **The teacher can mark a flagged attempt reviewed, but not change its grade** (future scope). Without logins, the Review page is open like the other author pages.
- **The question's own text is screened too.** An author is trusted, but text pasted from elsewhere (or generated in level (b)) isn't. On a hit, none of that question's AI suggestions reach students, and the author is warned.
- **Moderation is free** (`omni-moderation-latest`), so its calls are logged in `LLMCall` with a price of 0.

## Numeric questions are frozen

Numeric grading (the tolerance, the author's common wrong answers, half credit, the generic messages) works and is tested, but after the call with Sailesh the challenges don't use it: algebra replaces it. It stays in the code rather than being deleted, which would cost time and put the migrations at risk. The editor no longer offers numeric for new questions; a question that already is numeric keeps it. Numeric questions get no metadata.

## Algebra answers

- **LaTeX only, for now,** for both the author's reference answer and the student's answer. Both are stored as the LaTeX typed (`Question.answer`, `Attempt.response`); storing a parsed form too is future scope.
- **The author lists the symbols an answer may use** (`Question.symbols`, LaTeX like `L, T, \theta`). Students see this list, never the key. The key must use only these symbols, or Save gives an error. `\pi` is always the number π; `e` is a symbol (in the photoelectric question it's the electron's charge).
- **Symbols are positive real quantities,** so roots and powers simplify the way physics expects.
- **"Correct" means equivalent:** the difference simplifies to zero, or both sides agree at 8 random positive values (relative tolerance 1e-8). A fixed random seed keeps the result the same on every submit.
- **`X = …` is accepted only with the unknown on the left:** X must be a single symbol that isn't one of the allowed symbols ("g = …" in a question that gives L and T). "L = …" with L given is sent back ungraded, not marked correct.
- **Not graded (sent back with a reason, score empty):** bad LaTeX, a symbol the question doesn't use, too large to check, maths typed without backslashes ("4*pi^2*L/T^2" asks for `\pi`), an expression with no value (it divides by zero), or a given symbol on the left of "=".
- **A missing symbol is one of two kinds.** If some constant (not 0 or 1) put in for it makes the key equal the answer, the student put in a number: "Keep the symbols as symbols: don't put in numbers." Otherwise they left it out (hf − φ, the division by e forgotten): "Check the step where e comes in."
- **A function takes only the next symbol:** `\sin\theta g` is g sin θ, and `\sin 2\theta` is sin(2θ). Anything longer needs brackets.
- **Words in the box get the words message,** not a list of letters, when a run of three or more letters has at least two that aren't declared symbols.
- **Each recognised mistake has a class**, assigned by code: a slip (sign, a constant factor, a term), procedural (upside down, a square root, two symbols swapped, a trig function) or conceptual (a variable's power).
- **Symbols in messages are shown as a student writes them** (θ, φ, ℓ, m₁), never as LaTeX or a SymPy name.
- **Every recognised mistake scores 0, slips included.** Partial credit (for a sign or a constant factor, say) is a decision for later; each mistake module can set its own score.
- **An answer that can't be read** (bad LaTeX, a symbol the question doesn't use, too large to check) is sent back ungraded with a reason, never marked wrong.
- **An LLM words the feedback only when code can't name the mistake.** After the mistake modules and the wrong forms stored at Save, one call turns code's findings into what's right and the first thing to re-check; if it fails or is held back, the student gets the fixed message. The score is 0 either way.
- **An empty key is allowed only while the AI check is on,** and only with the symbols listed. The AI's key is used only if two blind derivations agree and both hold, and the author is asked to check it on every Save until they tick the box. Until there's a key, answers aren't graded.

## The two challenges I submitted

- **"What Frees an Electron?"** (Photoelectric Effect): a prediction (red light at full brightness), an explanation (why dim blue light frees electrons when bright red doesn't) and an algebra question (the stopping voltage, `\frac{hf-\phi}{e}`).
- **"Gravity on Planet X"** (Pendulum Lab): a prediction (four times the length), an explanation using forces (why the mass doesn't change the period) and an algebra question (g in terms of L and T), which the student then uses with their own Planet X measurement.
- **Each challenge uses all three graded types** I kept after the call with Sailesh: multiple choice, a written answer and algebra.
- **Planet X's gravity stays hidden.** It's never in a prompt, a set-up step or a hint, so the only way to it is measuring.
- **Friction is set to None in the pendulum questions,** because the sim's friction term depends on the mass and would muddy the mass comparison.
- **The photoelectric hints quote numbers a student can work out** (a 650 nm photon carries about 1.9 eV) **or that are textbook values** (sodium needs about 2.5 eV). The sim card hides only the Mystery metal's value, and that never appears.
- **The expected readings were worked out from the sim's own physics:** about 1.68 s for the mass question, about 1.18 s on Planet X at 0.50 m (which gives g ≈ 14.2), and zero current for red light on sodium at any brightness.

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
- **Written answers are graded live** with my prompt (`prompts/grade_text_v1/`): about 3.5–6.5 s per answer including moderation. The eval has 16 labelled answers for the photoelectric question, drafted with Claude; its agreement numbers are only as good as those labels, which is why each run's notes say so.
- **A written-answer question's metadata uses the challenge's learning goals** (as `topics`), so editing a learning goal makes every written-answer question's metadata again on the next Save. Choice questions don't use them.
- **Saving a new challenge makes its metadata calls one after another:** about 5.5 s per changed choice or written-answer question, including moderation (11 s for the sample challenge).
- **Code can't catch a giveaway in other words.** The checks catch copied words (a whole point or reference, or a run of 6 words), digits and backstage words, but a hint or misconception feedback that restates a point in other words gets through; the metadata eval has to measure it.
- **Grading a written answer takes about 1 s more** because of the moderation request after the grading call (0.7–1.5 s measured).
- **Saving takes a few seconds when a choice question changed:** about 4 s per changed choice question, one after another. The Save button says "Saving and checking questions…" meanwhile.
- **The algebra box takes one final expression in LaTeX.** A pasted worked solution is sent back with its own message; checking a derivation line by line is future scope (`FUTURE_SCOPE.md` §10).
- **Absolute-value bars aren't read** (`\left|q_1 q_2\right|`): the parser can't take them, so such an answer is sent back as unreadable. The AI wrote one in a metadata eval run.
- **The measured value of g isn't graded.** Numeric questions are frozen, so the pendulum challenge asks for the formula, not the number.
- **The choice and written-answer metadata calls have no eval of their own.** They're tested with fakes and were checked by hand on real runs; the algebra metadata call has one.
- **Costs on the Evaluation page are estimates,** from OpenAI's standard-tier prices in `LLM_PRICES_PER_1M` (`backend/simlab/settings.py`, checked 2026-11-22). Cached tokens aren't recorded, so the cost shown is an upper bound. Tokens and latency are always shown.

## Grading

- **Choice and numeric answers never use an LLM.** Code decides them instantly and for free, so they need unit tests but no eval.
- **Algebra: SymPy makes every verdict and score. A correct answer or a mistake code can name costs 0 LLM calls; otherwise one call writes feedback (what's right, then the first wrong thing), built from code's findings and checked by the output guard. On Save, each algebra question gets a blind reference solution checked against the key, likely wrong answers checked by SymPy, and, if the author left the key empty, a key written by the AI that two independent derivations must agree on, flagged for the author to check.** Both algebra LLM tasks have an eval.
- **Written answers use one LLM call,** after code has handled the empty, the too long and the exact matches. Code checks every quote, computes the score and picks what the student reads (see `DESIGN.md`).
- **Choice:**
  - The student's answer must be an option index sent as a whole number.
  - The feedback is the author's text for the option picked. If that text is blank, the AI check's suggestion is used when it passed the checks and the AI agreed with the key (see "Question metadata"). Otherwise a general "correct" or "try it in the sim" message is shown, which never names the right option.
  - Grading a choice answer makes no LLM call.
  - There's no partial credit.
- **Numeric:**
  - The answer box takes a plain number. "1,2" or "1.2 s" is rejected with a request for a number, not guessed at.
  - **Correct:** within the tolerance. The edge itself counts, with a tiny allowance for floating-point error.
  - **The author's common wrong answers:** next, in the author's order. The first one within the tolerance gives its hint.
  - **Close:** within twice the tolerance, for half credit.
  - **Wrong:** anything else gets one of five polite generic messages, such as "Not quite. Please check the values you set in the simulation and try again." The message is chosen from the answer, so resubmitting the same value gives the same message.
- **Hints are a property of the question.** Specific feedback comes from what the author wrote, or, for a blank choice option, from the AI suggestion checked and stored when the question was saved, which the author can see and adopt. No automatic guessing at slips. The one place an LLM writes feedback while a student waits is an algebra mistake code can't name, and then only from code's findings, checked before it's shown.
- **Feedback never reveals the key or the tolerance, and never says "too high" or "too low".** Students can resubmit freely, so a direction would let them home in on the answer without using the sim.
- **Written answers are compared after standardising both sides:** lowercase; apostrophes removed, so "doesn't" equals "doesnt"; other punctuation turned into spaces; spaces collapsed. Only an exact match counts. There's no fuzzy matching, because "mass cancels" and "mass doesn't cancel" look almost the same.
- **A written answer over 1,500 characters is sent back** to be shortened rather than graded.
- **A question with no usable answer key** (such as the starter's placeholder) is saved with "can't be checked automatically yet".
- **An answer that wasn't graded has an empty score, not 0:** no usable key, input that isn't an answer ("abc" in a number box, an empty explanation), or grading not built yet. The student card colours results green (correct), amber (close), red (wrong) and blue (saved but not graded), so these never look like a wrong answer.
- **A bug inside grading never becomes an error page.** It's logged, and the student is told the answer is saved but couldn't be checked right now.
