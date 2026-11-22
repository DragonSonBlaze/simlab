# Level (b) decisions

Decisions for the evaluator arm, agreed with Max on 2026-11-22/23. `EVALUATE_CALL.md` is the full specification; the prompts in `backend/challenges/prompts/audit_challenge_v1/` and `solve_blind_v1/` use the definitions in §D.3 word for word.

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
- **Evidence before a drop.** A core "no" can drop a question only with a quote code finds, or a disagreement code confirmed. Otherwise it counts as unsure.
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
