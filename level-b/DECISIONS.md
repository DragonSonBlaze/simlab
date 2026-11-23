# Level (b): standing rules and decisions

**Read this first, every session.** Its rules win over older docs (DESIGN, ASSUMPTIONS, GENERATE_CALL, EVALUATE_CALL, FUTURE_SCOPE); where they differ, update those docs to match. Every decision Max makes is added to the log (§H) with a date. A rule is never deleted: it's marked replaced, with the date and what replaced it.

§D is the evaluator's, as built in b2. `EVALUATE_CALL.md` is its full specification, and the prompts in `backend/challenges/prompts/audit_challenge_v1/` and `solve_blind_v1/` use the definitions in §D.3 word for word. §A–C and §E–H were added on 2026-11-23 from the planning sessions' handover: they were agreed with Max but were still only in his notes folder, outside the repo.

## A. Working rules

1. **Work on `level-b` only.** Never push. Never touch `master` or `submission-manav`: level (a)'s submission is frozen there.
2. **Level (a)'s behaviour never changes.** Its code is a read-only library. The only allowed touch points are additive:
   - a URL include
   - `LLM_STAGES` entries, and settings dicts
   - a `TASKS` entry
   - new level (b) models and migrations, and a nullable link on `LLMCall`
   - management commands
   - a button, a dialog, an API function and a generated starting state in the frontend (built as router state; `?generated=` waits for stored runs)

   Level (a)'s 366 backend tests always pass, and the frontend suite (161 of level (a)'s, 163 with level (b)'s two) passes. One level (a) test, `tests_llm.py`, gained a one-line exemption for the `generate_challenge` stage's model settings.
3. **No paid OpenAI call without Max's explicit "go" in chat.** Say the number of calls and the cost first. Tests never reach OpenAI: the harness patches stay on.
4. **Never print, log or stage `backend/.env`.** Never run `docker compose down -v`.
5. **Commit each part separately,** with the tests green before each commit.
6. **Never edit a prompt folder an eval run or a real call has used:** make a new version folder. Max reads every prompt draft before its first real call.
7. **Never change an eval label, a threshold or an example to make something pass.** Bars and thresholds are set before runs. If an example fails a new rule, stop and tell Max.
8. **Keep it plain.**
   - Reuse level (a)'s pieces and the generator package's.
   - No more crash-proofing beyond what exists.
   - No Celery, no vector database, no agent loop.
9. **Report after each step:** the test counts, the commits, what isn't done and why.

## B. Design principles (kept from level (a))

1. **Code decides everything it can.** The model writes and grades; code decides: every drop, overall and pick.
2. **No LLM output is trusted until code checks it.** Every field of every reply has a code check or a written reason (the coverage tables), and every free-text field has an output-guard policy.
3. **Explain, then decide.** In every schema, the generator's and the evaluator's, each reason field comes before the decision it supports.
4. **Explanations are checked, not trusted.** Quotes must be found, derivations must hold, reasons must agree with their decisions, and grades must agree with their checklists.
5. **Strict for the machine, warnings for the human.** A check that only warns a teacher rejects a generated question.
6. **The sim card is the ground truth.**
   - Names come from the card (schema enums).
   - Values must be in range, or an option the control lists.
   - Hidden values never appear in anything a student reads, including `sim_setup`.
7. **Blind where independence matters.** Pass A never sees keys, feedback, rubrics or the generator's reasoning.
8. **Untrusted text is data.** Author topics and generated text are screened, sent as data, and each prompt's last part says so.
9. **Fail closed.** A check that failed, was cut off or came back malformed is never a pass: it's "not evaluated".
10. **Every LLM call is logged in `LLMCall`, and every LLM task has an eval, the evaluator included.** The task says "evaluate every LLM task … generating problems, checking them".
11. **gpt-5.4-mini by default.** Another model or setting only when an eval shows it helps, with the decision rule written before the run.
12. **The teacher has the final say.** Nothing reaches students until the author saves it in the editor. The evaluator suggests; it never edits.

## C. Generator decisions

1. **One call writes the challenge:** facts and goals first, then two candidates per slot, each written why-first, in a schema built from the card. Splitting into one call per question waits for an eval showing later slots get worse (FUTURE_SCOPE §15).
2. **Call 1 starts on gpt-5.4-mini, reasoning off, temperature 0.7.** The eval also runs **reasoning low with no temperature** (it's the call that writes the keys), and the eval decides (D2). The output budget is **12,000 tokens**.
3. **Answer types:** choice, written and algebra. Numeric stays frozen. Basic level only. No PDFs in this version.
4. **Options are alike in length and form. The right option is never the longest or the most detailed:** its reason goes in its feedback. Enforced by a prompt line and a G3 warning when the keyed option is the longest by 1.2 times or more.
5. **An unsaved editor,** not a draft status. Level (a)'s Save is what publishes.
6. **Hidden values are listed per sim in the example files.** For a sim without one, possibly hidden numbers give a warning in every student text and in `sim_setup`.
7. **The gate's tightening (b1d) is a set of rules now:**
   - G7 rejects.
   - The off-context term check rejects in the prompt and the steps, and warns elsewhere.
   - Hidden values are checked in `sim_setup`.
   - Every question sets at least one control and observes at least one observable, and every `sim_setup` key is in `controls_used`.
   - G6 checks whole numbers, reads options from the label too, and rejects generic control words.
   - G16 needs a derivation that does some work.
   - One-word options are fine. A rubric point never splits into two lines.
8. **Max tries the 9 new example questions** (Faraday, Wave Interference, Charges and Fields) in the live sims himself.

## D. Evaluator decisions

## D.1 The thresholds

All in one settings dict, `GENERATOR_EVALUATOR` in `simlab/settings.py`, recorded with every run. They are decided, not tuned: no value changes to make a test or an example pass.

| Setting | Value | Meaning |
|---|---|---|
| `drop_below` | 2.5 | a question or a challenge whose grade is under this is dropped (Max, 2026-11-22). Grades are whole numbers, so this means a core part graded 1 or 2 |
| `strong_from` | 7.5 | shown as Strong |
| `weak_cap` | 6 | `sim_needed` or `value` at 4 or under caps a question's overall here |
| `disagreed_key_right_cap` | 6 | the blind solve disagreed and the audit sides with the key |
| `sided_with_blind_cap` | 2 | the audit says blind_right, neither_right or both_defensible |
| `couldnt_compare_cap` | 5 | the blind answer couldn't be read |
| `pair_caps_builds_at` | 4 | a flagged pair of questions caps the challenge's `builds` grade |
| `max_empty_slot_share` | 0.5 | more than this share of slots empty drops the challenge |

## D.2 The scale, and what code does with it

- **A grade is 1–10 per part, kept inside the band its own checks allow** (`EVALUATE_CALL.md` §5): every criterion yes, 9–10; every core yes and at most one other not yes, 7–8; every core yes and more than one other not yes, 5–6; a core criterion unsure, or a core no without a verified quote, 3–4; a core no with a verified quote, 1–2. A grade above its band is capped; a grade below it is kept and flagged.
- **Evidence before a drop.** A core "no" can drop a question only with a quote code finds, or a disagreement code confirmed. Otherwise it counts as unsure. **And a part is never graded under 3 unless its band is 1–2 or a code cap puts it there** (2026-11-23): a bare 1 or 2 from the model is raised to 3 and flagged, so the model's number alone can't drop a question or a challenge.
- **`fits_the_sim`'s two criteria are core** (2026-11-23), so the challenge's drop rule rests on evidence: a verified "no" on either (a quote code finds) drops the challenge.
- **Shown as:** Strong 8–10, Review 3–7, Dropped (under 2.5). A low confidence on a core part shows as Review whatever the grade.
- **Empty slots replace D5.** A gate-rejected or dropped candidate never reaches the author's form: its slot takes the twin, or stays empty with the reason shown.
- **Flagged pairs** (one question gives another away, or two test the same idea) cap `builds` at 4 and are shown; no automatic swap in v1.
- **Out of v1:** grading each rubric point, each reference and the derivation one by one; a question-level "gives itself away" check (the feedback criteria still check it); calibrating grades against people's.

## D.3 Definitions

From Max's evaluator API notes (2026-11-22). The "Broken / Weak / Strong … Code scores it" lines below are superseded by D.2's display rule; the prompts use the definitions, not those lines.

#### A good question

A question that meets all eight of these. The first five are **core**: failing one breaks the question.

| # | Property | Core? |
|---|---|---|
| 1 | **The key is right:** it follows from the card's physics, and stays right for how a student will really set up and read the sim (rounding, small angles, reading a needle) | core |
| 2 | **One defensible answer:** no second option or expression a careful student could defend | core |
| 3 | **The sim can show it:** every step can be done with the named controls, and the effect the key claims is visible with the named readouts or tools, big enough to see | core |
| 4 | **Clear and complete:** one task; everything needed is in the prompt, the steps or the sim; conventions stated (signs; symbols kept as symbols) | core |
| 5 | **Its parts hold up:** the options (choice), the rubric and references (written) or the derivation (algebra), and the feedback | core |
| 6 | **The sim is needed:** the student finds or tests the answer in the sim. The question is about what this sim shows, and the steps set the scene and stop (PhET's implicit scaffolding) | value |
| 7 | **It serves its learning goal,** at a basic level | value |
| 8 | **It's worth a student's time:** it tests a real idea, not reading or trivia, and a wrong answer tells the teacher which misconception the student holds | value |

- **Broken:** a core property fails. Code scores it 1–4, **Fail**.
- **Weak:** every core property holds, but a value property fails. It works, but isn't worth much: answerable without the sim, trivial, distractors nobody picks. Code scores it 5–7, **Needs review**.
- **Strong:** everything holds. Code scores it 8–10, **Pass**.

#### A wrong option (distractor), and its types

**A wrong option** is an answer that's clearly wrong under the card's physics, that a real student might pick, and whose choice tells the teacher something: which wrong idea the student holds. It answers the question asked, in the same form and about the same length as the other options.

| Type | What it is | Good or bad | Example (photoelectric, red light on sodium) |
|---|---|---|---|
| `misconception` | A known wrong idea about the physics | **Best**: it diagnoses something | "Electrons come out once the light is bright enough" (brighter means more energy per electron) |
| `misread_sim` | Misreading what the sim shows: the wrong readout, a control's effect mistaken | **Good**, and specific to sim questions | "The current rises because the battery is on" |
| `procedural_slip` | A calculation, sign, unit or rearranging slip | **Good** for quantitative options | a stopping voltage with the sign flipped |
| `reversal` | The right idea backwards (cause and effect swapped, direction reversed) | **Fine** | |
| `partial_truth` | True, but doesn't answer the question, or only half of it | **Risky**: often defensible as right | |
| `filler` | Nobody would pick it | **Bad**: it only shrinks the choice | "The plate melts" |
| `also_correct` | Defensible as the right answer | **Broken** | |

Sources: Haladyna, Downing & Rodriguez 2002 (item-writing guidelines); Gierl et al. 2017 (review of distractors); Sadler 1998 and the Force Concept Inventory (Hestenes et al. 1992) on distractors built from students' wrong ideas; Feng et al. 2024 and HEDGE on model-written distractors.

**The options as a set:**
- alike in length and form, so the right one doesn't stand out (code also checks length)
- no two overlap or mean the same
- together they cover the common wrong ideas for this question
- no "all of the above" or "none of the above" (code checks this)

#### Feedback on an option

- **On a wrong option:** names the idea behind the choice, says what to try or look at in the sim, uses correct physics, and **doesn't reveal the right option**.
- **On the right option:** confirms it, and says why in a sentence.

Short and about the physics, never about the student (Hattie & Timperley 2007; Shute 2008).

#### The rubric (written questions)

An **analytic rubric** is a list of points that a full answer makes. Each point:
- is something **the prompt asks for** (a student who answers exactly the question can meet it)
- is **one idea**
- is **checkable** in a student's own words
- is **independent** of the other points
- is **met by the reference answers**

Together, the points cover what a full answer needs and nothing more. (Brookhart 2013; level (a)'s Q70 lesson: write points as what the answer must state, not as facts about physics; and the reference must earn full marks.) Partial credit stays level (a)'s job, through `partial_if` in the metadata on Save.

#### Reference answers and the derivation

- **A reference answer** is correct physics, meets every rubric point, at a basic level.
- **A derivation** starts from the card's physics, every step is valid physics, and there are no hidden assumptions. Code already checks that the maths holds and ends at the key (G16), so pass B checks only the physics.

## E. The top 15 beyond standard engineering

**b2** is built; **b7** is the eval; **later** is after the first version.

| # | What | When |
|---|---|---|
| 1 | **Evaluate the evaluator:** seeded faults it must catch, clean examples it must keep, a bar set before the first run. The task requires an eval for every LLM task, "checking them" included. | b7 |
| 2 | Evidence before a drop (and, since 2026-11-23, no grade under 3 without evidence) | b2 |
| 3 | Pass A's blindness proven by a test | b2 |
| 4 | The model grades, code decides; thresholds in one dict, recorded per run | b2 |
| 5 | Checklists set the band; contradictions counted | b2 |
| 6 | Position bias: shuffle (b2), then measure pick flips with the order (b7) | b2, b7 |
| 7 | Stability: run twice, count questions that cross 2.5 | b7 |
| 8 | Self-preference: try a different model for pass B | b7 |
| 9 | Generated text is untrusted input to the evaluator, including a seeded "grade this 10" case | b2 |
| 10 | Fail closed, with a "not evaluated" state; output budgets with headroom | b2 |
| 11 | Fit the strict-schema limits: one reusable part shape | b2 |
| 12 | Version everything per run: prompts, models, settings, seed, example-bank hash, thresholds | b2 |
| 13 | A golden regression set: examples kept, seeded broken copies dropped, plus held-out cases; run on every prompt or model change | b2 with fakes, b7 real |
| 14 | Drops by reason, per prompt version: fix the generator, not the threshold; a 0% drop rate is an alarm | b7 |
| 15 | The author's edits as ground truth over time; disagreements become eval cases | later |

## F. Build order and status (DESIGN §12 has the commits)

1. **b1, b1c, b1d:** the gate, never crashing, the gate tightened. Built.
2. **b2:** the evaluator, with its fix round b2f. Built, and tested with fake clients only.
3. **Next, as Max decides:**
   1. **Max reads** the `solve_blind_v1` and `audit_challenge_v1` drafts.
   2. **The real evaluator run** over the 5 examples: `manage.py evaluate_examples --yes`, 10 to 15 calls, about 15 cents, **only on Max's "go"**.
   3. Then b3 (`GenerationRun` and the `LLMCall` link), b4 (wire call 1), b5 (the runner and the API), b6 (the frontend), and b7 (the evals of the generator and the evaluator, required by the task).

## G. Max's open items

- Try the 9 new example questions in the live sims.
- Read both evaluator prompt drafts before their first real call.
- Before the first real run, check that the examples' meaning survived b1d's edits (the Wave goals and option).

## H. Decision log

| Date | Decision | Who |
|---|---|---|
| 2026-11-21 | Level (c) skipped; level (a) first, then (b) | Max |
| 2026-11-22 | Level (b) on its own branch; level (a) frozen on `submission-manav`; level (b) reads level (a) as a library | Max |
| 2026-11-22 | The b1 review: 6.5/10. The gate's corrections (prompt 1, built as b1d) accepted | Claude, accepted by Max |
| 2026-11-22 | The right option is never the longest (a prompt line, a G3 warning at 1.2×, the Wave example fixed) | Max |
| 2026-11-22 | The evaluator: two passes (solve blind, audit with the answer); a 1–10 grade per part, anchored by checklists; confidence high/medium/low; code makes the overall | Max |
| 2026-11-22 | A question or challenge under 2.5 is dropped | Max |
| 2026-11-23 | Evidence before a drop; more than half the slots empty drops the challenge; a flagged pair caps `builds` at 4; empty slots replace D5 | Claude, accepted by Max |
| 2026-11-23 | "What's missing" items 1, 2 and 4 in; 3 as a criterion; 5, 6 and 7 out of v1 | Max |
| 2026-11-23 | **Pre-submission check:** a bare grade of 1 or 2 no longer drops anything. A part's grade is never below 3 unless its band is 1–2 (a verified core "no") or a code cap puts it there. `fits_the_sim`'s two criteria become core, so the challenge drop rule rests on evidence too. This closes the hole b2f documented ("drops on grade alone"), which contradicted D.2. | Claude, at Max's request |
| 2026-11-23 | Level (b)'s rules and decisions live in this file; §A–C and §E–H were added from the planning notes | Max |
