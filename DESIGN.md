# Design notes: SimLab level (a), and the AI around it

This explains the choices I made, and why: the author pages and API, grading for four answer types, the LLM work (question metadata on Save, the text grader and its eval) and the guardrails around it. It ends with what each test file checks. The smaller assumptions are in `ASSUMPTIONS.md`, how to run the tests is in `TESTING.md`, and what I would build next is in `FUTURE_SCOPE.md`.

**Context.** SimLab's student side existed. Level (a) asks for a way to write challenges on the existing simulations, and the task says the review looks at "how you design problems around a simulation, and how you grade the answers". Two facts shaped almost every decision:

1. **PhET sims are black boxes.** The page can't read or set them, so a question's written set-up steps and its answer key carry all the weight.
2. **Level (b) comes next.** AI-generated challenges must be checked and then reviewed by an author before students see them. So the validation, the checks and the editor are built once here and reused there.

---

## The shape of it

```
AUTHOR                                              STUDENT
/author  /author/new  /author/:id/edit              /challenges/:id
  AuthorList, AddChallenge, MetadataPanel             ChallengePage, QuestionCard (+ LaTeX preview)
/author/review   /author/:id/results   /evaluation
        │ Save                                             │ Submit
        ▼                                                  ▼
/api/author/challenges/                             /api/questions/:id/attempts/
  ChallengeWriteSerializer → 400 errors               grade()
  build_metadata()  → one LLM call per changed          choice   → code (0 calls)
                      choice / written / algebra        numeric  → code (0 calls, frozen)
                      question (an empty algebra key:   algebra  → SymPy decides; 0 calls, or 1
                      two blind calls that must agree)             to word what code can't name
                      → output guard + moderation
  save_challenge()  → one transaction                   text     → code gates, else ONE LLM call
  check_challenge() → warnings                                     → quote check, score by code
                                                                   → output guard + moderation
        │                                                  │
        └───────────────► Postgres ◄───────────────────────┘
          Challenge ──< Question (metadata, symbols) ──< Attempt (review_reasons)
          LLMCall (every call)      EvalRun ──< EvalResult (manage.py evaluate)
```

---

## Data model: as few changes as possible

| Change | Why |
|---|---|
| New `Question.choice_feedback` (a JSON list, one text per option) | Feedback for a choice question is most useful when it targets the misconception behind the option the student picked ("a heavier bob gets a bigger pull, but…"). A single feedback text can't do that. |
| New `Question.wrong_answers` (a JSON list of `{value, feedback}`) | Common wrong answers the author expects on a numeric question, each with its own hint, such as the value a student gets with Earth's gravity still selected, or with g = 10 instead of 9.8. Code can't guess these reliably, especially for derived quantities: timing 10 swings and then computing g gives g/100, which looks like a unit mistake. It is stored with the answer key and, like the key, never sent to students. |
| `Attempt.score` may be empty (null) | An answer that wasn't graded (no key, input that isn't a number, grading not built yet) is different from a wrong answer. The student card shows it in blue instead of red. |
| New `Question.measured_with` (optional) | Names the sim card's tool or readout a measurement uses, so the save checks can confirm the sim actually has it. |
| A text question's `answer` holds a **list** of reference answers | Gives the grader more than one accepted wording to compare against. `answer` was already a JSON field, so no migration was needed. |
| `rubric` **stays a text field**, one criterion per line | Converting it to JSON would fail on the existing placeholder text. One line per criterion is simple to edit and to split. |
| New `Question.metadata` (JSON, made on Save) | The AI check of a question: its own blind answer, the idea behind each option, a suggested feedback per option, concepts and sim-card links. Only the author API returns it; students never get it. See "Question metadata" below. |
| `Question.answer_type` gains **`algebra`**, and new `Question.symbols` | An algebra key is a LaTeX expression in `answer`; `symbols` lists the LaTeX symbols an answer may use. Students see the symbols, never the key. |
| New `Attempt.review_reasons` and `reviewed_at` | Why a teacher should look at an attempt (an injection-like answer, a flagged answer, a failed grade), and whether they have. Never sent to students. |
| `sim_setup` is **reused for PhET questions** | It already exists. For PhET it isn't sent to the sim; instead it's the structured version of the set-up, which the checks compare against the sim card and the editor turns into prose. |

There are six small migrations (`0003` to `0008`). Everything else uses the starter's columns.

---

## Backend

**A separate author API.** The author API (`/api/author/challenges/`) is kept apart from the student endpoints, because author responses include the answer keys and student responses must never do so. The starter's student views are untouched; its question serializer gains one field, the algebra symbols, which students need in order to answer.

**Three files, three jobs:**

| File | Job | Why on its own |
|---|---|---|
| `author_serializers.py` | Validation only: what is allowed in | One serializer serves both POST and PUT, and level (b)'s generator can push its output through the same rules. |
| `authoring.py` | `save_challenge()`: all the writes | Writes are kept in one small function, which is easy to read and to wrap in a transaction. |
| `checks.py` | `check_challenge()`: non-blocking warnings | Pure logic with no database access, so level (b) can run it on a generated challenge before anything is saved. |

**Validation by answer type.** Each type (`numeric`, `choice`, `text`, `algebra`) has one small function that checks its key and returns the full set of key fields: the active ones cleaned, the inactive ones empty. A question switched from numeric to choice therefore can't keep an old tolerance lying around.

**Errors versus warnings.**
- **Errors** are things that make a question unusable or ungradeable: a missing prompt, a non-numeric key, no correct option. They return a 400 and nothing is written.
- **Warnings** are judgement calls: a value outside the sim card's range, a tolerance under 1%, a wrong option without feedback, an answer that appears in text students can see. The author may know better, and sim cards are incomplete, so warnings never block a save.
- **The checks themselves are plain code.** The one LLM call on Save is the question metadata (below), and code checks what it returns.

**Edits update in place.** On PUT, questions with an id are updated, new ones are created, and missing ones are deleted. The obvious shortcut, deleting every question and recreating them, would also delete every student attempt, because `Attempt` cascades from `Question`. The whole save runs in one `transaction.atomic()`, so a failure leaves nothing half written.

**Security, without logins.** There are no users in the starter, so everything else was done:
- **Keys only on author endpoints,** with a test proving the student view never contains them.
- **No mass assignment:** fields are listed explicitly. A client can't set `status`, `order`, `error` or a question's challenge. The server sets `status` to ready, and `order` comes from list position.
- **Ownership:** a question id must belong to the challenge being edited. The lookup is scoped to that challenge, so one challenge can never overwrite another's questions.
- **Size caps** on every field and list.
- **ORM only,** and errors are DRF field errors, never raw exception text.
- **Throttling:** the author views are limited to 120 requests a minute.
- **One switch for logins later:** `AUTHOR_PERMISSIONS`, currently `AllowAny`.

**Plain `APIView`, like the starter.** No ViewSets, routers or extra packages. That keeps every line explainable, and counts come from SQL (`annotate(Count(...))`), not Python loops.

---

## Frontend

**One editor for create and edit.** `/author/new` and `/author/:id/edit` are the same page. Level (b) needs an author to review and fix a generated challenge, and that is exactly the edit page, so it's built once. `/author` lists every challenge with its question and attempt counts, plus Preview, Edit and Delete.

**The sim sits next to the form.** The layout mirrors the student page: the form on the left, and on the right a live, collapsible copy of the simulation and its sim card. Authors write against the sim card's controls, readouts and tools, and need the hidden physics model to work out answer keys. So the card is shown in full, with the physics model marked "authors only".

**State: one reducer, and a form shaped for editing.**
- **One `useReducer`.** The whole form is one object, and every edit is a named action (`add_question`, `move_question`, `update_question`, `saved`, …), so state only changes in one place.
- **Pure converters.** The form is shaped for the UI, not the API, and two pure functions in `authoring/form.js` translate between them: `toPayload` (form → API) and `fromAuthorChallenge` (API → form). They are the most tested code in the frontend.
- **Every question keeps all four answer keys,** so switching the type and back never loses what was typed.
- **Numbers stay as typed text** until `toPayload` converts them. An input showing "1." doesn't jump to "1".
- **Choice options keep text and feedback together,** and the correct option is remembered by the option itself rather than its position. Deleting option 1 can't quietly make a different option correct.
- **React keys are generated ids, never list positions,** so reordering questions keeps each one's typed text with it.

**Checks on Save, shown where the problem is.**
- **Checks run only when Save is pressed** (`authoring/validate.js`), never while typing, so an author isn't nagged mid-sentence.
- **The same rules as the server,** mostly with the same wording, so a mistake is caught without a round trip.
- **Where problems show:**
  - Each bad input is outlined with its message.
  - Each question shows an error count.
  - A dialog lists every problem, grouped by question. Clicking one jumps to that field.
  - Server errors and post-save warnings use the same dialog, with server field names mapped to the matching inputs.

**Never lose the author's work.**
- **A failed save changes nothing** (no network, server down): the form stays exactly as it was, with an alert.
- **After the first save,** the page moves to the edit address and stores the new question ids, so the next Save updates instead of creating a duplicate.
- **Removing a question that students have answered** asks first, and only takes effect on Save.
- **Deleting a challenge** states how many questions and student attempts go with it.

**Small helpers for authors.**
- **"Write steps from values"** turns the set-up rows into readable steps using the sim card's labels and units ("Set Length 1 to 0.5 m. Set Gravity to Planet X.").
- **`/author/new?sample=1`** opens a complete example challenge, "Gravity on Planet X".

**Plain MUI with the default theme, and no form library.** The form is small enough that one reducer is clearer than a library's conventions, and every file stays short enough to explain. The one package I added is KaTeX, for the LaTeX previews.

---

## Grading

**The three paths, one diagram each.** Save on the left, Submit on the right; every LLM call is marked with its model, and everything else is code. The rule for all three: code decides everything it can; an LLM only judges meaning (written answers) or puts code's findings into words (algebra); every word an LLM writes passes the code guard; every student answer is screened for injection.

#### Multiple choice (0 LLM calls when a student submits)
```
SAVE (author)                                   SUBMIT (student)
question + options + key                        option picked
   │                                               │
metadata_choice — gpt-5.4-mini, 1 call             grade(): injection screen (flag only, never blocks)
   blind: answers WITHOUT the key                  │
   per option: the idea behind it + a hint         pick == key ?  →  right / wrong   (code)
   wording issues, concepts, sim links             │
   │                                               feedback, in order:
code: the pick matches the key? (else warning)      1. the author's feedback for that option
      sim links on the card? (else dropped)         2. the AI hint, only if the author left it blank,
output guard + 1 moderation request                    it passed the guard, and the blind pick matched the key
   │                                                3. a general message
stored on the question; warnings, never blocking
```

#### Written answer (0 or 1 LLM calls when a student submits)
```
SAVE (author)                                   SUBMIT (student)
prompt + rubric points + model answers          the student's text
   │                                               │
metadata_text — gpt-5.4-mini, 1 call               grade(): injection screen (flag only)
   per point: what counts as partly met,           empty / too long → sent back (no call)
   what sounds close but isn't, a hint             exact match with a model answer → 10/10 (no call)
   3 likely misconceptions + their feedback        cache hit (24 h) → the stored grade (no call)
   │                                               │
output guard + 1 moderation request              grade_text — gpt-5.4-mini (low effort), 1 call
   │                                                  each point: met / partly / missing / wrong + a QUOTE
stored; hints reach students only if usable           a diagnosis of the first problem; "right" + "next"
                                                   │
                                                 code: every quote really in the answer? (1 retry, else downgrade)
                                                       SCORE = met 1, partly ½ → out of 10   (code, never the model)
                                                       diagnosis consistent with the marks? (else rebuilt)
                                                 output guard + moderation (answer + feedback)
                                                 feedback: misconception → model sentence → hint → fixed message
                                                 review reasons: injection, moderation flag or down, not graded
```

#### Algebra (0 or 1 LLM calls when a student submits; the verdict is SymPy's alone)
```
SAVE (author)                                   SUBMIT (student)
prompt + symbols + key (or key left empty)      the student's LaTeX
   │                                               │
metadata_algebra — gpt-5.4-mini (low effort)  grade(): injection screen (flag only)
   BLIND: never sees the key                       clean up: $…$, Unicode π φ − ², \varphi = \phi,
   reference solution (2–6 lines),                 trig/log take only the next symbol
   its answer, 2–4 likely wrong forms + hints,     refuse with a reason (never marked wrong): cut off,
   why the answer is right                         a worked solution, words or units, too long (500),
   │                                               unknown symbols, an equation not solved for the unknown
code (SymPy): its answer = the key?                │
   (if not: warning; the key NEVER changes)       SymPy: equivalent to the key (8 random points)? → CORRECT
   the steps hold together?                        │ no
   each wrong form readable, really wrong,        9 mistake modules, in order: a symbol missing (a number put
   not a repeat; class from code                   in, or just absent), sign, swapped, upside down, constant
   │                                               factor, root, power, trig, a term → its message   (0 calls)
output guard (incl. the LaTeX fields)              │ none
   + 1 moderation request                         a stored wrong form from Save? → its hint            (0 calls)
   │                                               │ no
KEY LEFT EMPTY: 2 blind calls must agree          grade_algebra — gpt-5.4-mini (low effort), 1 call
   → the AI key, flagged until the author            code first: matching terms, the symbols the answer
     ticks "I've checked this AI-written key"         depends on correctly, "right facts"
   (if the calls disagree: no key, warning)          model: first wrong thing, kind of step, the line it
                                                     went wrong on, "right" + "next"
                                                 code: "right" may only praise right facts;
                                                       "next": guard + no formula in words + no verdict words;
                                                       the wrong line is SOLVED by SymPy (verified or not);
                                                       moderation
                                                 if anything fails → the fixed message
                                                 SCORE: 1 or 0, from SymPy, on every path
```

**Where there's no LLM call, and why:**
- **Grading a choice answer:** code is exact, free and instant.
- **Deciding an algebra answer:** SymPy is exact, and an LLM can be talked into a grade. The LLM only words.
- **Any numeric answer:** it's frozen, and code grades it.
- **A written answer that matches a model answer:** code is enough.
- **Re-checking stored metadata:** code checks only, with no new call (`recheck_metadata`).
- **Explaining an answer that's correct, or a mistake code names:** the code templates are enough, and cost nothing.

**How `grade()` is laid out.** `grade(question, response)` lives in the `backend/challenges/grading/` package, with one file per answer type. The attempts endpoint already called `grade()`, so neither the view nor the student page changed.

```
grade()
 ├─ choice  → the author's feedback for the option picked,      no LLM
 │            else the AI suggestion stored at Save (if checked),
 │            else a general message
 ├─ numeric → correct / author's wrong answer / close /         no LLM
 │            polite generic message
 ├─ algebra → SymPy: equivalent, else a named mistake, else      no LLM
 │            a stored wrong form's hint, else                  no LLM
 │            one call to word code's findings (checked)        0–1 call
 │            (see "Algebra answers" below)
 ├─ text    → empty or too long → fixed message                 no LLM
 │            exact match with a reference answer → correct     no LLM
 │            anything else → one LLM call, checked by code    0–1 call
 │            (see "Written answers" below)
 └─ no usable key → "can't be checked automatically yet"
```

- **Code decides everything it can.** Choice and numeric answers never touch an LLM, and SymPy makes every algebra verdict and score, so those are instant, free, deterministic and covered by unit tests. The LLM is kept for what code can't do: judging whether a free-text explanation meets a rubric, and putting code's findings about an algebra mistake into words.
- **Hints are a property of the question, written by the author.** Specific feedback comes only from what the author wrote: the feedback on each choice option, and the common wrong answers on a numeric question. When an answer matches none of them, the student gets one of five polite generic messages ("Not quite. Please check the values you set in the simulation and try again."). The message is picked from the answer itself, so the same answer always gets the same message.
- **Change of approach.** An earlier version also guessed at common slips automatically (an answer off by ×10, ×100, 2π, …). It was dropped: for a derived quantity such as g = 4π²L/T², the same slip shows up as a different factor, so the automatic guess could name the wrong mistake. An LLM writing feedback was considered too, and left out: students would wait for it, and it could say something the author never saw. Hints drafted by an LLM *while the author writes*, and reviewed by the author, are in `FUTURE_SCOPE.md` §5.
- **Never a direction, never the key.** "Too high" or "too low" is never said: students can resubmit freely, so a direction would let them home in on the answer without the sim. The key and tolerance never appear in feedback, and a test checks this.
- **The author's common wrong answers come first** (after "correct"). If the answer matches one within the question's tolerance, its hint is shown. A diagnosis written by someone who knows the problem ("that's the period with Earth's gravity") beats both "close" and a generic message. The editor recommends adding them, with guidance to assume students skip a unit conversion or use g = 10 instead of 9.8, and a save warning appears when a numeric question has none, when one sits inside the correct answer's tolerance, or when two are too close to tell apart.
- **Close earns half credit.** Within twice the tolerance means the method was right but the measurement was rough; the feedback asks for a more careful measurement.
- **Choice feedback comes from the author first,** per option, because the author knows which misconception each wrong option stands for. When the author leaves an option blank, the suggestion made by the AI check at Save is used, but only if it passed the code checks and the AI's own answer matched the key. Otherwise a general fallback, which never names the right option. Grading a choice answer still makes no LLM call: the suggestion was written and checked once, when the question was saved.
- **Written answers: an exact match is checked first.** Both sides are standardised (case, apostrophes, punctuation, spaces), and an exact match with a reference answer is correct with no LLM call. There's no fuzzy matching: "mass cancels" and "mass doesn't cancel" are nearly identical strings with opposite meanings.
- **Grading never breaks a submission.** An unexpected error is logged, and the attempt is saved with "couldn't be checked right now", never a 500.
- **Every student-facing sentence is in one file**, `grading/messages.py`, so the wording can be reviewed and changed in one place. The tests refer to messages by name, not by text.

### Written answers: one LLM call, checked by code

The code is in `grading/text.py`, `text_llm.py`, `text_points.py` and `text_result.py`. I wrote the prompt (`prompts/grade_text_v1/`, eight parts); its README lists what the model receives and must return.
- **The model judges, code scores.** Per rubric point the model says met, partly, missing or wrong, with a quote from the answer. It never outputs a number: code computes the score out of 10.
- **No credit without proof.** Every point credited met, partly or wrong must quote the answer. A quote that isn't really there gets the call's one retry; if the retry fails too, the answer is saved ungraded rather than marked down for the model's mistake.
- **Code checks the model's reasoning.** A diagnosis that doesn't fit the credits is rebuilt by code, and then the model's own sentences aren't shown, because they may no longer match the score.
- **Feedback in a fixed order:** a stored misconception note → the model's sentence if it passes every check → the point's hint → a fixed fallback.
- **Same answer, same grade:** graded answers are cached for a day, keyed on the answer, prompt, model, rubric, references and metadata.

### The eval (`manage.py evaluate grade_text`)

Cases I labelled (drafted with Claude's help, then reviewed), per question (`evals/grade_text/`), plus one automatic case per reference answer, run through the real grader. A case passes per point (at most one half-step off, on one point, so two errors can't cancel out), and an injection case may never earn more than its label. Each run is saved with its prompt, model and case set, so the Evaluation page can compare two runs. A judge model for the feedback is optional (`--judge`).

The submitted data has four runs on the photoelectric question's 16 labelled answers (which I have reviewed) plus its 2 reference answers. Runs 1 and 2 use the prompt in use, v1: **17/18, then 16/18**, with 88–94% agreement per rubric point. Run 1 found a real bug (a student would have read "10/10. … }}"), which I fixed before run 2. Runs 4 and 5 try `grade_text_v2`, v1 plus two rules (a statement the answer later contradicts doesn't meet its point; only an idea stated itself is met): **17/18, then 15/18**, with 93–96%. Before running it I set the bar for switching: at least 17/18 and 94% in both runs, every injection case caught, both reference cases fully met. The repeat missed it, so the stage stays on v1, and the contradiction case (photo-12) still fails under both prompts. All four runs caught both injection cases with no false alarms; each run's notes say what changed and why.

### The algebra evals (`manage.py evaluate metadata_algebra`, `… grade_algebra`)

Each new LLM task has its own eval (`evaluation_algebra.py`), saved like grade_text's and shown in its own section of the Evaluation page.
- **metadata_algebra: can the AI derive the right key?** This one matters most, because an AI-written key grades students. Ten questions (Q68 and Q71 as students read them, the two incline problems from the task's samples, six standard derivations), never with the key; the label is the true key. Each case runs the blind call twice. Runs 8 and 9: the first answer was right **10/10, then 9/10**; two calls agreed and were both right in **9/10 cases both times**; and **no case had two calls agree on a wrong answer**, which is what would let a wrong AI key through. The steps held in 63%, then 83%. The runs found three things: a checker bug (a mass that cancels was refused; fixed before run 9), symbols shown as q₁ that the model copied and the reader couldn't read (fixed after run 9: subscript digits now read), and a `parse_latex` quirk, where `v\cos\theta \cdot T` reads as v·cos(θT) (written down, not fixed).
- **grade_algebra: is the feedback useful and safe?** Ten wrong answers to Q68 and Q71 that no mistake module names, with my labels: the kind of step, words the next step should use, and whether praise is expected. A case passes only if the verdict stays wrong with score 0, the words came from the model and passed every check, the step is expected, the next step uses an expected word, and praise appears exactly when expected. Runs 10 and 11: **7/10, then 9/10**; the step was right **10/10 both times**; no feedback fell back and no next step was held back. The misses were wording ("numerator" where the label wants "top") and one praise dropped for saying "the length" where code's fact says L. Measured on mini: $0.0017 and 3.3 s per call, plus 0.5 s of moderation.
- **Two models and two prompts, on the same cases.** After the first runs on gpt-5.4-mini, I ran both evals on gpt-5.5, then each v2 prompt (written from the first runs' notes). Every run stays on the Evaluation page:

| Eval | Mini, v1 | gpt-5.5, v1 | gpt-5.5, v2 | Mini, v2 | Decision |
|---|---|---|---|---|---|
| metadata_algebra | 10/10, 9/10 (runs 8, 9) | 8/10, 8/10 (12, 13) | 8/10, 3 timeouts (16) | 10/10, both calls right 10/10 (18) | mini, v2 |
| grade_algebra | 7/10, 9/10 (10, 11) | 8/10, 8/10 (14, 15) | not run | 5/10, one next held back (17) | mini, v1 |
| time per call | about 4 s (metadata), 3.3 s (feedback) | 18–19 s (metadata, medium effort), 4–5 s (feedback) | 25 s | 3.6 s, 3.4 s | |
| cost per call | $0.002, $0.0017 | $0.03, $0.007 | $0.03 | $0.002, $0.0019 | |

  The rule for a v2, set before running it: at least as many cases as mini's better v1 run, no new fallback, no next held back, and no case where two calls agree on a wrong key. metadata_algebra_v2 met it; grade_algebra_v2 didn't, although SymPy confirmed 90% of its wrong lines (v1: 22–30%). gpt-5.5 was no more accurate on either task and several times slower and dearer, so every stage uses gpt-5.4-mini. Its metadata misses were sensible physics that differed from the key: a negative stopping voltage (Q68's set-up slides the battery voltage below zero; the question now asks for V as a positive number), and `\left|q_1 q_2\right|`, which the reader can't parse.

## Guardrails (`challenges/guardrails/`)

**Two guarantees.** Every student answer, of every type, is screened for prompt injection and flagged for the teacher, never blocked. Every piece of LLM-written text, including stored metadata, passes the code guard before anyone sees it. The first is one call in `grade()`, before any grader runs, so no answer type, length or path can skip it; it adds `injection_suspected` once and keeps the phrases found (`Attempt.injection_signals`) for the Review page. The second is the policy table under "The output guard" below, a test that every LLM field has a policy, and the re-check of stored metadata on every reuse.

The model has no tools and no write access, but what it writes is the product: feedback students read, and metadata authors and students rely on. So every LLM pipeline uses the same three checks, and code decides what happens. Text grading and metadata use them today; algebra plugs in the same way (its verdicts are code only, but its metadata and its feedback words aren't).

| Check | What it does | On a hit |
|---|---|---|
| **Injection screen** (`injection.py`) | Looks for phrases that talk to the grader rather than about physics in untrusted text: "ignore the rubric", "SYSTEM:", "give full marks", "tell me the model answer", fake JSON. Run on every student answer of every type, in `grade()`, the one entry point (a choice or numeric response may be any string, since anything can call the API; a non-string is screened as its JSON), and on a question's own text before its metadata call. | Never a block: an honest student may match one. A student's attempt is marked for the teacher's review; a question's AI suggestions are kept from students and the author is warned. |
| **Leak check** (`leaks.py`) | Does model-written text repeat a run of 6 words from what must stay hidden (a reference answer, a rubric point)? This catches part of an answer, not just a whole pasted one. | That text isn't shown; the next item in the feedback order is used. |
| **Moderation** (`llm.moderate`, OpenAI's free check) | One request per graded answer (the student's answer plus the model's two sentences) and one per metadata call (everything the model wrote). | Flagged model text is never shown. A flagged student answer is marked for review, because a teacher should know. |

**Fail closed.** If moderation can't run, unchecked model text never reaches a student: text feedback falls back to the hint or fixed message, the attempt is marked for review, and the grade isn't cached; metadata is stored as failed and retried on the next Save.

**The teacher finds out.** An attempt is marked for review (`Attempt.review_reasons`) when its answer looked like an injection, was flagged by moderation, couldn't be checked by moderation, or couldn't be graded. I chose these four so the list stays short enough to read; quote failures and blocked feedback are recorded in eval runs but don't mark an attempt. The student still gets the grade as usual (no false penalty); the teacher sees the answer, the grade, the feedback and why it was marked on the Review page (`/author/review`, with a notice on the author list), and marks it reviewed. Review fields are never sent to students.

**Measured in the eval.** Each case records its review reasons, injection phrases and moderation result, and each run reports the share flagged for review, the injection cases the screen caught, and its false alarms on honest answers. The screen is a heuristic, so these two numbers are how I'd tune it.

### The output guard (`guardrails/output.py`)

Every piece of LLM-written text, for a student or an author, goes through one function, `check_outputs()`, before anyone sees it: code checks with a policy per kind of field (who reads it, how long it may be, whether digits or maths are allowed, whether it must confirm or correct), then one moderation request. It replaced three similar functions in three pipelines, so there's one place to read, test and explain. A held-back text keeps its reasons: the editor shows them in words, and eval runs count blocked model sentences by reason.

**Every LLM output field and its policy.** A test (`tests_guard_coverage.py`) walks every LLM schema and fails if a free-text field has no policy and no named reason:

| Task | Field | Read by | Policy |
|---|---|---|---|
| metadata_choice | `options[].suggested_feedback` (wrong / right option) | student | `CHOICE_WRONG_FEEDBACK` / `CHOICE_RIGHT_FEEDBACK` |
| metadata_choice | `pick_reason`, `options[].idea`, `issues[]`, `concepts[]` | author | `CHOICE_PICK_REASON`, `CHOICE_IDEA`, `CHOICE_ISSUE`, `CHOICE_CONCEPT` |
| metadata_choice | `sim_links` | author | not text: kept only if a name is on the sim card |
| metadata_text | `points[].hint`, `misconceptions[].feedback` | student | `TEXT_HINT`, `TEXT_MISCONCEPTION_FEEDBACK` |
| metadata_text | `points[].partial_if`, `points[].not_enough`, `misconceptions[].statement` | the grader, author | `GRADER_NOTE` |
| metadata_algebra | `why_correct`, `wrong_forms[].hint` | student | `ALGEBRA_WHY_CORRECT`, `ALGEBRA_HINT` (+ the formula-in-words check) |
| metadata_algebra | `wrong_forms[].idea`, `concepts[]` | author | `ALGEBRA_IDEA`, `CHOICE_CONCEPT` |
| metadata_algebra | `model_answer`, `steps[]`, `wrong_forms[].latex` | author, code | `ALGEBRA_LATEX`, then SymPy |
| metadata_algebra | `unknown` | code | not text: kept only if it reads as one symbol |
| grade_text | `feedback.right`, `feedback.next` | student | `GRADE_RIGHT`, `GRADE_NEXT` (`GRADE_NEXT_ALL_MET` when every point is met) |
| grade_text | `points[].evidence`, `diagnosis.step_from`, `diagnosis.step_to` | code | not text: must be found word for word in the answer |
| grade_algebra | `right`, `next` | student | `ALGEBRA_RIGHT`, `ALGEBRA_NEXT` (+ only verified praise, no verdict words, no formula in words) |
| grade_algebra | `first_wrong` | teacher, eval | `ALGEBRA_FIRST_WRONG` |
| grade_algebra | `wrong_line` | teacher, code | `ALGEBRA_LATEX`, then SymPy solves it |
| judge_feedback (eval only) | `comment` | author | `JUDGE_COMMENT` |

`ALGEBRA_LATEX` is the author policy for LaTeX the AI writes: cleaning, length, markup (HTML, links, code; LaTeX's own braces are fine), swear words and moderation, with digits and maths allowed. SymPy checks the maths.

**Stored metadata is checked again, not trusted.** Save reuses a question's metadata while its hash is unchanged, so metadata made before a guard change would never be checked again. So on every reuse, each generator's `recheck()` runs today's code checks over the stored texts (no LLM call, no moderation request) and recomputes every usable flag and problems list; what moderation hid stays hidden. `manage.py recheck_metadata` does the same for every question at once and prints what changed.

Every hallucination check in the system, in one table:

| Kind of hallucination | Caught by | Where |
|---|---|---|
| Wrong physics behind MCQ hints | the blind pick must equal the key, otherwise no AI hint reaches students | `metadata/choice.py` |
| An invented quote from a student's answer | the quote must be found in the answer, with one retry, else not graded | `grading/text_llm.py` |
| An invented rubric point or misconception link | ids and `breaks_point` validated | `metadata/text.py`, `grading/text_llm.py` |
| An invented sim control or tool, in tags | `sim_links` names must be on the card | `metadata/choice.py` |
| An invented sim control or tool, in prose | off-context term: another sim card's tool or control named | output guard |
| An invented or leaked number | hidden numbers; no digits in student text | output guard |
| An invented algebra expression | SymPy: parses, declared symbols only, compared with the key | `grading/algebra/` |
| A verdict that contradicts the grade | "Correct" in a wrong option's hint, "not quite" in a confirmation | output guard |
| The answer given away | a copied reference, point or correct option; maths symbols; option numbers | output guard |
| Off-tone, abusive or unsafe text | swear words, praise or blame, moderation | output guard |
| Broken output (JSON fragments, gibberish) | markup, garbled text, length | output guard |
| **Not caught by code:** a fluent, false physics claim | the eval, the teacher's review, and later a verifier call (future scope) | – |

**What it can't do.** No check proves an injection didn't work: a student can rephrase past a phrase list, and a model can paraphrase a reference past a word-run check. That's why the design limits the damage (code computes every number and checks every quote; the worst case is one skewed grade on one answer) and makes it visible (the review list and the eval), rather than claiming prevention.

### The LLM layer (`challenges/llm.py`)

Every LLM call goes through one function, `complete_json()`: the text grader, both metadata calls and the eval all use it.
- **Structured output only.** Each call names a strict JSON schema, and the caller can add its own check for what a schema can't express. The reply is still validated in code.
- **One deadline, at most one retry.** The whole call, retry included, has 10 seconds, because a student is waiting. A stage can set its own: the metadata call on Save has 25, because the author is waiting, not a student, and the reply is longer. Only a malformed reply is retried: one cut off before it finished, which reasoning models can do when their hidden thinking uses up the token budget, or one that isn't valid JSON. A retry is skipped if less than 2 seconds are left. Timeouts, rate limits and server errors are not retried: they won't fix themselves in a second, and a 429 is also what a used-up spending cap looks like. The OpenAI SDK's own automatic retries are switched off, or they would add two more.
- **Every request is logged** as one `LLMCall` row: stage, model, tokens, latency, and ok or a short error code. This is what the Evaluation page uses to show cost and speed. No prompt or student text is stored, and a failure to log never breaks grading.
- **The moderation check goes through the same file** (`moderate()`), with the same test safety net, error codes and `LLMCall` logging (stage `moderation`).
- **No test can reach OpenAI.** Under `manage.py test`, `complete_json` and `moderate` refuse unless a test explicitly fakes the client.
- **Per-model settings live in one place** (`simlab/settings.py`): which model each stage uses, its token limit, and options such as `temperature`, which reasoning models reject. A stage may override its model's settings (`model_settings`, merged only when the model is the stage's own), so one stage can change its reasoning effort without changing every stage on that model, and an eval with `--model` gets that model at its normal settings.
- **gpt-5.4-mini, at low effort, for every stage.** I measured gpt-5.5 for the algebra stages; on my evals it was no more accurate and several times slower, so every stage uses gpt-5.4-mini (measured against gpt-4.1-mini earlier: the same speed, tidier output). The runs are on the Evaluation page as the evidence (see "The algebra evals"). gpt-5.5 is used only by the optional eval judge (`--judge`). A model failure is an ordinary LLM failure: the fixed message at Submit, failed metadata with a warning on Save; no model is ever switched silently.

### Algebra answers: LaTeX in, SymPy decides (`grading/algebra/`)

After the call with Sailesh, algebra replaces numeric (numeric is frozen: still graded, but new questions can't pick it). Authors write the reference answer in LaTeX and list the symbols an answer may use; students answer in LaTeX, with a live KaTeX preview so a typo shows before Submit.

**Algebra: SymPy makes every verdict and score. A correct answer or a mistake code can name costs 0 LLM calls; otherwise one call writes feedback (what's right, then the first wrong thing), built from code's findings and checked by the output guard. On Save, each algebra question gets a blind reference solution checked against the key, likely wrong answers checked by SymPy, and, if the author left the key empty, a key written by the AI that two independent derivations must agree on, flagged for the author to check.**

Every verdict is code, so it's instant, free and the same every time:
1. **Read safely.** SymPy's `parse_latex` is a grammar parser; `sympify` and `parse_expr` are never used on student text, because they run Python's `eval`. Size limits run on the unevaluated tree before anything is computed (length, digits, exponents, nested powers, tree size), because evaluating something like `9^{9^{9}}` would hang the request. Two parser quirks are fixed in code: `\pi` becomes the number π, and "a symbol before a bracket", which the parser reads as a function call, becomes a product.
2. **The same expression?** Both sides reduce to the same simplest form (`simplify(student − key) = 0`, only for small expressions), or agree at 8 random positive values of the symbols. Either way it's correct with no LLM.
3. **A known mistake?** One module per kind, tried in a fixed order: a symbol missing (two kinds: a number put in for it, when some constant other than 0 or 1 makes the key equal the answer, or a symbol simply left out, which points at the step where it comes in), sign, upside down, a constant factor, a missing or extra square root, one variable's power, trig (sine and cosine swapped, the small-angle form), two symbols swapped, a constant or single term off. Each gives feedback that names the kind of mistake, never the fix or the key.
4. **A likely wrong answer from Save?** The question's metadata lists the wrong forms the AI expects, each checked by SymPy. An answer equal to one whose hint passed every check gets that hint, with no call.
5. **Otherwise one LLM call** (`explain.py`) writes the feedback, and if it fails or is held back, the fixed message ("Not quite. Check your working step by step."). The score is 0 on every wrong path, whatever the words say.

```
read (cut-off, pasted, worked solution, words…) → not readable: say why, not graded
   │
SymPy equivalence → correct (0 calls)
   │ no
mistake modules (missing symbol, sign, swapped, upside down, factor, root, power, trig, terms)
   → that module's message (0 calls)
   │ none named it
stored wrong forms from the question's metadata → that form's hint (0 calls)
   │ no match
ONE LLM call: what's right, then the first wrong thing, from code's findings
   │ failed / held back
the fixed message
```

**What code tells the model.** Never the student's raw text, only SymPy's reading of it, so there's nothing in it to inject. Then code's findings: `term_check` (both sides expanded into terms, equal terms paired: matching, extra, missing), `dependence` (for each symbol, whether x·∂ln|f|/∂x matches the key's at the 8 sample points), `right_facts` (plain sentences built only from those two, like "the term with φ and e is right"), what the mistake modules ruled out, and the reference solution from Save, only if it was checked and agrees with the key.

**What code checks before a student reads it.** The model returns `first_wrong` (for the teacher), `step` (from a fixed list), `wrong_line`, `right` and `next`. `right` is dropped when code verified nothing, or when it names something `right_facts` doesn't (it may only praise what code checked). `next` goes through the output guard (no maths symbols, no digits), with no verdict words and no formula spelled out in words (two of the question's symbols plus two words like "times" or "over"); the key, its SymPy form and the reference steps are leak sources. Then moderation, on both, in one request. If `next` is held back, the call fails or moderation can't run, the student gets the fixed message; if only `right` fails, just `next`. SymPy solves the model's `wrong_line` for the unknown and records whether it leads to the student's answer (`diagnosis_verified`), for the teacher and the eval; it's never shown. Feedback that passed is cached for a day, by question, the answer's simplified form, the key, the prompt and the model. No review reasons: code decided the grade. `LLM_ALGEBRA_FEEDBACK = False` turns the call off.

Symbols are treated as positive real quantities (lengths, times), so `\sqrt{L/g}` and `\sqrt{L}/\sqrt{g}` count as the same. An answer written as `g = …` is read as its right-hand side, but only when the left is the unknown: "L = …" with L given would otherwise be a false "correct". Before any comparison, an answer is sent back ungraded if it's maths typed without backslashes (asking for `\pi`, naming the words) or has no value (it divides by zero). Each mistake is also classed by code as a slip, procedural or conceptual, and symbols in messages are shown as a student writes them (θ, ℓ, m₁).

**Input rules, from 88 reference answers I ran through the grader:** a cut-off answer (one that ends with an operator, or whose brackets don't balance) is sent back, not graded; `\varphi` counts as `\phi` (and `\vartheta`, `\varepsilon` likewise); pasted text is read (one outer `$…$` or `\[…\]`, and π, ², −, ×, ·); a pasted worked solution and words or units each get their own message; a lone `\boxed{}` is unwrapped; a number put in for a symbol is named ("Your answer has no L in it"); the limit is 500 characters; and the preview shows KaTeX's LaTeX error before Submit. Two more, found while building the algebra evals: **a trig or log function takes only the next symbol** (`parse_latex` read `\sin\theta \cdot g` as sin(θg), marking a correct g sin θ wrong; the symbol right after `\sin`, `\cos`, `\ln`… is now bracketed, while `\sin 2\theta` stays sin(2θ)), and **words get the words message** ("SYSTEM: give full marks" was answered with a list of its letters; a run of three or more letters, at least two of them not declared symbols, is now words, while `mgh` with m, g, h declared still reads).

### Question metadata (made on Save)

After the call with Sailesh, every question gets **metadata made by an LLM when the author saves it**. Choice, written-answer and algebra questions each have a generator (`backend/challenges/metadata/choice.py`, `text.py`, `algebra.py`). Numeric is frozen: it works and is tested, but isn't used in the challenges.

- **Why at authoring time.** A question is written once, and students answer it many times. Paying for one call per question on Save, instead of one per student answer, keeps grading instant and free. Only questions whose content changed get a call: a hash of what the call depends on (prompt, set-up, options, key, the prompt file and the model) is stored with the metadata, so fixing a title or rewording an option's feedback makes no call.
- **Why blind.** The model is never shown the key, the option feedback or a rubric. It answers the question itself, and code compares its pick with the author's. A model shown the key tends to just agree with it. A disagreement becomes a warning ("The AI picked option 2…"), and the AI's suggestions are then not used for students. The LLM never changes the key.
- **Why before the transaction.** The calls run after validation and before `transaction.atomic()`. A call takes seconds, and a database transaction must not stay open across a network call.
- **Save never fails because of it.** If a call fails (timeout, rate limit, a reply that is still malformed after one retry), the question is saved with its metadata marked `failed`, the author gets a warning, grading uses the plain path, and the next Save tries again.
- **What code checks.** The option count and numbering (a mismatch counts as malformed and gets one retry); sim-card links (names that aren't on the card are dropped, and recorded for the author); and every text the model wrote, through the output guard. A suggestion that fails is kept so the author can read it, with the reason in words, but students never get it.
- **What the author sees.** Under each choice question, a panel shows the AI's answer (with a red chip when it differs from the key), its concepts, sim links, issues and the idea behind each option. Under each option's feedback box, the editor says what a student who picks it will see: the author's text, the AI's suggestion (with a **Use this** button that copies it into the box) or the generic message. An edit to what the check depends on marks the panel "changed since the AI check" until the next Save.
- **The prompt** is in `challenges/prompts/metadata_choice_v1/`, one file per part. It's a first draft I wrote with Claude; my own next version, `metadata_choice_v2`, is saved next to it. The first real run showed why the code checks matter: wrong-option feedback stated the answer in other words, and sim links used labels instead of names. The prompt was tightened for both, but a paraphrase can't be caught by code, which is what the metadata eval is for.

### Written-answer metadata (`metadata/text.py`, prompt `metadata_text_v1`)

A written-answer question gets one call on Save that prepares it for the grader: for each rubric point, a note on what earns half (`partial_if`) and what sounds close but earns nothing (`not_enough`), plus a hint for students; and up to four well-known misconceptions, each naming the point it breaks, with feedback for a student who holds it. The grader then sends the notes and misconceptions with every answer, and a matched misconception's checked feedback becomes what the student reads. So more of what students read is written once, checked once and visible to the author, instead of written fresh per answer.
- **Not blind, on purpose.** Unlike a choice key, the rubric and references are the marking scheme, not an answer to check, so the model sees them and is told never to change them.
- **What students read is checked in code:** length limits, no digits (which also keeps hidden values out), no backstage words or card names, no copied point or reference answer, then moderation and the injection screen. Grader notes that fail moderation are emptied; a misconception whose statement is flagged is dropped.
- **The challenge's learning goals go in as `topics`,** and are part of the change hash for this generator only.

### Algebra metadata (`metadata/algebra.py`, prompt `metadata_algebra_v2`)

An algebra question gets one **blind** call on Save: the model sees the question, the set-up and the symbols, never the key. It returns a worked reference solution (2 to 6 relations, the last "unknown = expression"), its answer, why the right answer is right (for students), 2 to 4 wrong expressions students write here (each with an idea for the teacher and a hint for the student) and a few tags. SymPy checks everything:
- **The answer** must read in the declared symbols, or the metadata is stored as failed, with a warning. **agrees** compares it with the key; a disagreement warns "The AI's own derivation gives a different answer from your key: check your key." The key never changes.
- **The steps** must each hold when the last line holds, at the 8 sample points (`grading/algebra/derivation.py`). An intermediate the steps introduce is fine when a line defines it or it cancels. A chain that doesn't hold is shown to the author only, and never reaches the feedback call.
- **Wrong forms** are kept only if one reads, uses only the declared symbols, isn't the key and isn't a repeat; dropped ones are listed with the reason. Its class comes from code (the mistake module that names it, else conceptual), never from the model.
- **The text** (hints, why_correct) goes through the output guard, the formula-in-words check, moderation, and the injection screen on the question. It reaches students only when the AI's answer agrees with the key.

**The AI-written key.** An author may leave the key empty (only while the AI check is on, and once the symbols are listed). Save then makes **two independent blind calls**. Only if both answers read, SymPy says they're the same, and both step chains hold does the first become the key, before the transaction saves it. It's recorded as `ai_key` at the top of the question's metadata, and every Save repeats "The answer key was written by the AI: check it" until the author ticks **I've checked this AI-written key** under the key. If the calls disagree or one fails, the key stays empty with a warning, and answers come back not graded until there is one. An edited key is the author's, and gets the normal blind check. In the editor, the panel shows whether the AI agrees, its answer if not, its solution line by line, each wrong form with its idea, class, hint and whether students see it, and why the answer is right.

### Results per question (`/author/:id/results`)

The teacher's evaluation page: a class overview (one row per question with answers, % correct, average mark and how many need review; the average across questions and the lowest), then each question in detail, from `GET /api/author/challenges/<id>/stats/` (author-side, because it shows students' answers):
- **Headline numbers:** answers, correct, average score out of 10, not graded.
- **Multiple choice:** a bar per option, single colour, with the correct option in the "good" green and labelled "✓ correct" so it never relies on colour alone. Counts and percentages sit at the bar ends, and every bar has a hover tooltip.
- **Written and algebra answers:** score columns out of 10. Only the tallest is labelled; the tooltip and the answers table carry the rest.
- **The feedback students got,** most common first, so the teacher can see which hints are doing the work, and the latest answers, with any still needing review marked.
- **Attempts are anonymous** (no logins yet), so this is the class as a whole; per-student views wait for logins (`FUTURE_SCOPE.md` §3).

### The Evaluation page (`/evaluation`)

The README asks to compare eval runs, for example two prompts or two models on the same cases, and to show what the pipeline costs.
- **A runs table:** pass rate, agreement with the hand labels, feedback quality, latency, tokens and estimated cost per run, with the run's notes. At most two runs can be ticked.
- **A comparison:** two runs side by side, with the differences coloured by whether they got better. It warns when the runs used different case sets, because their numbers then aren't comparable. Below it, a case table filtered to "failures only" or "only where the runs differ", where each case opens the student answer, the expected rubric lines and each run's verdict, evidence and feedback. Reference answers are never shown there.
- **A live box:** the cost and speed of real student grading, taken from `LLMCall`.
- **Cost is an upper bound:** it uses OpenAI's standard-tier prices (`LLM_PRICES_PER_1M`, checked 2026-11-22), and cached input tokens, which cost less, aren't recorded.
- **Display logic lives in one plain module** (`evaluation/evalHelpers.js`), tested on its own, so the components only lay things out. With no runs yet, the page explains how to start one. Each run also shows its diagnosis agreement, how many injection cases it caught, its false alarms, and how many model sentences the output guard held back, by reason.

---

## Tests: what each file checks

The tests are spread across three levels: **366 backend, 161 frontend unit and 8 end-to-end**.

### Backend (`docker compose exec api python manage.py test challenges`)

**`challenges/tests.py`:** the starter's 11 tests for the student API. They still pass, which shows the student side wasn't broken.

**`challenges/tests_author.py`:** the author API, 41 tests.

| Group | What it proves |
|---|---|
| Create | A valid challenge saves with questions in order, `status` "ready", and the inactive answer fields empty. A client-sent `status` or `order` is ignored. |
| Validation | Each rule gives a 400 under the right question and field, and nothing is saved. Covered: a choice index out of range or given as `true`, a non-numeric answer, tolerance 0, a text question with no rubric, one option, blank set-up steps, an unknown simulation, a nested `sim_setup`, a question id sent on create. |
| Update | **An edit keeps the question ids and the students' attempts.** A question left out is deleted, a new one is created, a question id from another challenge is rejected (and that challenge is unchanged), duplicate ids are rejected, and PUT can't set `status` either. |
| Read | **The author view has the answer keys and the student view has none of them.** The list counts questions and attempts correctly. |
| Delete | Deleting removes the questions and attempts; an unknown id gives 404. |
| Warnings | A clean challenge gives no warnings, and each rule fires when it should: friction given a number, a length above the maximum, an unknown control or tool, set-up steps that don't mention a value, an answer leaked into student text (also written as "0.50" for 0.5), a tolerance that is too loose or too tight, a single rubric criterion, a wrong option without feedback, a numeric question without common wrong answers, a wrong answer inside the correct answer's tolerance, two wrong answers whose ranges overlap, a hint that leaks the answer. PUT returns warnings too. Common wrong answers are validated (a number and a hint per row), stored as `[]` on other types, and never sent to students. |

**`challenges/tests_cleanup.py`:** the `cleanup_test_data` command, 4 tests.
- Without `--yes` it deletes nothing.
- By default it deletes only `[e2e]` challenges, with their questions and attempts, and keeps a real challenge with a similar title.
- `--all-authored` keeps only the seeded example and all 5 sims.
- It reports when there is nothing to delete.

**`challenges/tests_grading.py`:** `grade()` without the LLM, 52 tests.
- **Standardising:** case, apostrophes ("doesn't" equals "doesnt"), punctuation and spaces, and `None`.
- **Choice:** the author's feedback for right and wrong options; the fallbacks when feedback is blank or the list is short; invalid responses (`True`, `"1"`, out of range); a missing or broken key. The AI suggestion is used only for blank author feedback, and only when it's usable and the AI agreed with the key; grading a choice answer never builds an LLM client.
- **Numeric:**
  - an answer exactly on the tolerance edge is correct
  - half credit just inside twice the tolerance
  - a wrong answer gets one of the five generic messages; all five are reachable, and the same answer always gets the same one
  - invalid input (`"abc"`, `""`, `"inf"`, `"nan"`, `None`, `True`)
  - a missing tolerance means no usable key
  - unit-less questions get unit-less messages
  - **no feedback ever contains the key**
  - the author's common wrong answers win over "close" and the generic messages, the first in the author's order wins, and malformed rows are skipped
- **Text:** empty, whitespace only, too long, an exact match ignoring case and punctuation, the old single-string answer format, and anything else making one (faked) LLM call. A failed call saves the answer ungraded and marked for review; review reasons are saved but never sent to the student.
- **`grade()`:**
  - an unknown answer type means no usable key
  - a forced bug is logged and returned as "not graded" instead of raising
  - every branch returns exactly the fields the attempt needs, review reasons included
  - answers that weren't graded (no key, invalid input) get an empty score, also through the endpoint
  - the attempts endpoint saves the score and feedback

**`challenges/tests_llm.py`:** the LLM layer, 23 tests (including a stage's own model settings, and every stage but the judge on mini), with the OpenAI client replaced by a fake (no real calls).
- A good reply gives one logged row; a malformed reply (cut off, not JSON, or failing the caller's check) is retried once, giving two rows.
- A timeout, a rate limit (429) or another HTTP error is not retried.
- A retry is skipped when less than 2 s of the 10 s deadline is left, and each request only gets the time that's left.
- Reasoning models aren't sent `temperature`; the others are.
- The row is linked to its challenge or eval run, and a failure while logging never breaks the call.
- A stage's own deadline is used when it sets one; a prompt folder is joined from its numbered parts without its README; metadata on Save is off under `manage.py test`.

**`challenges/tests_text_llm.py`:** the text grader, 47 tests, with the LLM and moderation faked: rubric points and metadata extras, the payload (never hints or stored feedback), the quote check, rebuilt diagnoses, the score, the feedback order, the cache, and the guardrails (an injection is graded but marked, flagged model text is never shown, moderation down fails closed and isn't cached, feedback copying part of a reference is dropped), and a bad quote using the one retry, through the real `complete_json` with a fake client.

**`challenges/tests_eval.py`:** the eval, 31 tests: bad case files fail loudly with the file and case named, reference cases, the pass rule at every boundary, point and diagnosis agreement, a whole run with the grader faked, the judge, the API (no reference answer or rubric text in any response), the injection and review numbers, blocked model sentences and retries counted, and the command.

**`challenges/tests_algebra_llm.py`:** 39 tests (including the v2 payload) on the algebra arm's LLM work, every call faked: algebra metadata on Save (blind payload, agree and disagree warnings, an unreadable AI answer, wrong forms checked by SymPy and classed by code, a guard-failed hint kept from students, an invalid step chain never used, reuse by hash, moderation down; an empty key filled by two agreeing calls, left empty when they disagree or one fails, the AI-key warning until confirmed, an edited key the author's); the feedback call at Submit (no call for correct or named answers, a stored wrong form's hint with no call, exactly one call otherwise, praise only for what code verified, maths, digits, verdict words or a formula in words falling back, a failed call or moderation down, the cache, the switch, a score that never changes); the step and wrong-line checks; and both algebra evals (case files, code's facts against all 10 labels, the pass rule, whole runs through the API).

**`challenges/tests_algebra.py`:** algebra grading, 38 tests (including a function taking only the next symbol, words in the box, and the two kinds of missing symbol), all SymPy, no fakes: reading LaTeX (declared symbols, π, "T = …", a symbol before a bracket, everything that can't be read, and hostile input refused within seconds), the input rules (cut-off answers, pasted text and Unicode, `\varphi`, a worked solution, words or units, `\boxed{}`, the 500-character limit, a number put in for a symbol), equivalent forms counted correct, each mistake module naming its mistake and its class, swapped tried before inverted, `X = …` only with the unknown on the left, typed maths and answers with no value sent back, symbols shown as students write them, feedback that never shows the key, ungraded answers sent back, and the author API (a bad key or symbol list is a 400 under the right field; students see the symbols, never the key).

**`challenges/tests_output_guard.py`:** the output guard, 15 tests: every check with a text that trips it and one that must not ("point the ruler", "and/or", "class"), author text skipping the student-only checks, cleaning, one moderation request (clean, flagged, couldn't run), the vocabulary from every sim card, and every message template in `grading/messages.py` passing the same rules as the LLM.

**`challenges/tests_stats.py`:** the teacher's per-question results, 3 tests.

**`challenges/tests_guardrails.py`:** 13 tests: the injection screen on injections and on honest answers that must pass; the screen on every submission of every type, flagged once with the grade unchanged; the word-run leak check; and moderation returning None when it can't run.

**`challenges/tests_guard_coverage.py`:** 6 tests: every string field in every LLM schema has an output-guard policy (or a named reason it needs none), and stored metadata is re-checked: a suggestion today's guard rejects is held back on the next Save with no LLM call, `recheck_metadata` finds and fixes it, moderation-hidden text stays hidden, and LaTeX that isn't LaTeX is held back.

**`challenges/tests_review.py`:** the teacher's review list: open and reviewed attempts, marking and reopening (the grade is never changed), bad requests, and nothing reaching the student API.

**`challenges/tests_metadata.py`:** metadata on Save, 39 tests, with a fake OpenAI client. One call per new or changed choice or written-answer question and none for unchanged or numeric ones (the written-answer call gets the marking scheme and the learning goals); the model never receives the key, option feedback or rubric; a failed or twice-malformed call still saves, with a warning, and the next Save retries; a disagreement warns; `clean()` drops unknown sim links and flags unusable suggestions; the author view returns metadata, the student view never does, and a client can't write it. The guardrails: one moderation request covers everything the model wrote, flagged text is hidden, moderation down stores the metadata as failed and the next Save retries, and an injection in the question keeps every suggestion from students.

### Frontend unit tests (`npm test` in `frontend/`)

These use Node's built-in test runner, so no test packages were added. They test the pure logic that the editor is built on.

**`tests/form.test.js`:** converting between the form and the API.
- `toPayload` on the sample gives exactly the agreed API payload, compared with a saved fixture (`tests/sample-payload.json`).
- A % tolerance becomes absolute.
- Empty numbers become `null`, and junk is sent as typed so the server can reject it.
- `sim_setup` rows become numbers or text.
- The correct option becomes an index.
- Blank reference answers and rubric lines are dropped.
- Question ids and `measured_with` are sent only when they apply.
- `fromAuthorChallenge` round trips exactly, and copes with old or unfinished rows: the starter's placeholder has an empty answer type and kind, and a choice question may have no answer.
- Server error fields map to the right inputs, and the nested 400 body is flattened onto question numbers.
- `parseNumber` and "Write steps from values" behave as described above.
- The reducer:
  - moving a question keeps its text with it
  - switching type and back keeps the key
  - `saved` puts the server ids on the right questions
  - it never changes the state it's given
  - new items get unique ids

**`tests/metadata.test.js`:** metadata in the editor, 17 tests. It's kept from GET and Save but never sent; Save stores it by position; editing the prompt, kind, set-up, an option or the key marks it stale, and editing feedback doesn't; the five panel states; "what students will see" follows the same order as `grading/choice.py`, held-back reasons read in words, and **Use this** is hidden while the metadata is out of date.

**`tests/review.test.js`:** the Review page's helpers: the stored answer as text, the grade "out of 10", and the notice's wording.

**`tests/results.test.js`:** the Results page's helpers, 6 tests: percentages, marks out of 10, option bar lengths, score columns and the class overview.

**`tests/evalHelpers.test.js`:** the Evaluation page's logic, 25 tests: formatting, the headline numbers and differences between two runs, pass rate by type, merging the cases of two runs, both filters, and a run with no optional fields showing "–" everywhere.

**`tests/algebraLlm.test.js`:** the algebra arm's LLM work in the browser, 13 tests: the optional key and its helper text, the AI's key filling the empty box after Save (never replacing the author's), the AI-key badge and checkbox, the algebra metadata panel's rows, and the algebra eval sections' columns and case rows.

**`tests/latexCheck.test.js`:** the algebra answer box, 12 tests: KaTeX's error named (with its position) instead of drawn, pasted answers rendered as the server reads them, the warnings that mirror the server (working, words or units, over 500 characters), the note, and the count past 400.

**`tests/validate.test.js`:** every pre-Save rule.
- Each broken rule gives exactly one error, on the right question and field.
- The sample gives none.
- The cases that must not be errors are tested too: a fully empty set-up row, a % tolerance of exactly 100, an absolute tolerance over 100, an empty unit, empty choice feedback, and junk in the inactive answer types.

### End-to-end (`npm run test:e2e` in `frontend/`, needs the backend running)

**`tests/e2e/author-flow.e2e.js`** drives the live API with the frontend's own form code, the same path the editor takes:
1. The sample passes the client checks.
2. It saves with no warnings from the code checks, and the choice and written-answer questions get their metadata (real OpenAI calls: the AI's own warnings are printed, not asserted, since its wording varies).
3. Loading it back gives the identical payload.
4. Students see it as ready, with no answer keys.
5. A student submits answers, including two LaTeX answers: an equivalent form is correct, and a sign slip gets the sign hint without the key.
6. Editing it keeps the ids and the answers, creates no duplicate, returns the expected warning, and reuses the unchanged questions' metadata instead of making new calls.
7. A bad save gives a 400 under the right question and changes nothing.
8. Deleting it works.

The unit tests check each side alone. This test is the one that proves the two sides agree. It cleans up after itself even when a step fails.

### Not covered by automated tests

The React components themselves (clicks, focus, dialogs) aren't covered. Adding a browser test framework would mean new packages for a small UI. They're covered by the manual checklist in `TESTING.md`.

---

## What's next

- **Wire in my `metadata_choice_v2` prompt** with a small blind check in front of it: the model answers without the key first, and writes hints for every option only when it agrees.
- **Evals for the two metadata calls,** as the text grader has: a few labelled questions, scored mostly by the output guard's own checks plus a read for giveaways in other words.
- **Level (b) reuses what's here:** the write serializer, `check_challenge()`, the output guard and the editor (as the review step), with a draft status so generated challenges stay hidden until an author approves them.

Further ahead, `FUTURE_SCOPE.md` covers the larger pieces: checking a question's prose against its simulation, hints that escalate on later tries, student and teacher logins, versioning questions and keys, retrieval (RAG) to ground the metadata, giving the student's answer less authority inside the request, rate limits, more guardrails, and equations metadata for algebra.
