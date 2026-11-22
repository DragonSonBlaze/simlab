# Future scope

If I had more time, these are the things I would have built next, and how I would have approached them. Some of them have since been partly built (sections 1 and 5, as question metadata on Save); each section says what. What's built and why is in `DESIGN.md`, and the current assumptions and limits are in `ASSUMPTIONS.md`.

The order below is roughly the order I'd take them in, after the first four, which matter most:
1. evals for the two metadata calls (section 11)
2. the next multiple-choice prompt and author-approved hints (section 12)
3. student and teacher logins (section 3)
4. level (b), built on what's here (section 14)

---

## 1. Check that a question fits the simulation it's written for

**Today.** The save checks (`backend/challenges/checks.py`) can only check what is stored as structured data:
- the set-up values in `sim_setup`, against the sim card's controls and min/max;
- the optional `measured_with` tool, against the card's tools and readouts;
- whether numeric answers appear in text students can see.

The question's prose is free text, so nothing checks that what it asks for is something the selected sim can actually show. For example, nothing catches a pendulum question asking for a spring constant, or a "measure the voltage" question on a sim with no voltmeter.

**With more time, I would have added metadata to each question and used it to check the question's coherence with the selected sim.** The metadata would be a small structured description stored next to the prose:
- the quantity the question is about, with its unit (a period in s, a stopping voltage in V);
- the controls the student changes, and the controls held fixed;
- the readouts or tools the student uses to observe or measure it.

The checks could then go beyond the set-up values:
- every quantity, control and tool named in the metadata exists on the sim card;
- the answer's unit matches the measured quantity's unit;
- the prompt and set-up steps actually mention what the metadata says (extending today's "set-up steps don't mention this value" warning);
- a "measure" question has something to measure with, and a "predict" question has a control to change.

**Part of this is now built.** Choice questions get LLM-made metadata on Save, and it includes `sim_links`: the controls, readouts and tools the question uses. Code keeps only names that are on the sim card and drops the rest. The author sees the links under the question. The rest is still future scope: the measured quantity and its unit, the controls held fixed, checking the prose against the metadata, and metadata for the other answer types.

**How I would approach the rest.** The author would fill the metadata from dropdowns built from the sim card, the same way set-up values are picked today. Level (b)'s generator would be required to produce it too. I would start with code rules, like the current warnings, so the checks stay fast, free and predictable. A model could later judge whether the prose matches the metadata, as a warning the author can override, never as a block.

## 2. Hints that get more specific on later tries

**Today.** Every try at a question gets the same kind of feedback: the author's hint for an option, the grader's next step for a written answer, the named mistake for an algebra answer, or a polite generic message. A student who is stuck after several tries sees the same level of help each time.

**With more time, I would have added hint levels that escalate with each wrong try**, along these lines:
1. **First wrong try:** the diagnosis only. This is the author's hint for that wrong answer, or the general one.
2. **Second:** point at the set-up, naming the values the question uses (for example "Check that Length 1 is 0.5 m and Gravity is Planet X"). These are already stored in the question's set-up values and are shown to students in the set-up steps, so naming them gives nothing away.
3. **Third:** point at the method, still without the answer (for example "The period depends only on the length and g. Which of those did you set?"). The author would write this line per question.

The answer itself would never be given, so the sim stays the way to find it. Each level's wording would live with the question, next to its answer key. This needs the number of tries per student, which is one reason it depends on student logins (section 3); until then the student page could send its own count of tries.

## 3. Separate student and teacher access

**Today.** There are no logins.
- Anyone can open the author pages, and the author API (`/api/author/challenges/`) is open to anyone who finds it; it's only rate-limited.
- Student answers (`Attempt`) aren't linked to a student.
- The starter's `/api/simulations/<id>/` returns the sim card's `physics_model`, including hidden values such as Planet X's gravity, to anyone.

**With more time, I would have separated student and teacher (author) access, roughly like this:**
- **Logins with roles:** an author (teacher) role and a student role.
- **Lock the author API to authors.** The code already has one place for this: `AUTHOR_PERMISSIONS` in `backend/challenges/add_challenge_views.py` (currently `AllowAny`) becomes an `IsAuthor` permission. The author pages in the frontend are hidden from students.
- **Keep answer keys on the author side only,** as today. Students keep the endpoints they have now, which never include answers, tolerances, rubrics or choice feedback.
- **Serve the hidden physics model only to authors,** with a student version of the sim card that leaves it out.
- **Link each attempt to its student,** so a student sees their own history, a teacher sees their class's results, and feedback can escalate on later tries.
- **Optionally, ownership:** a teacher edits only their own challenges.

## 4. Version questions and answer keys

**Today.** Editing a challenge updates its questions in place, which keeps the students' existing attempts, and the editor warns before a question with attempts is removed. But each `Attempt` records only the answer and the grade given at the moment it was submitted. Nothing records which version of the question it answered.

This matters when a question is edited after students have submitted:
- If the author fixes a wrong answer key, earlier attempts keep the grade they got against the old key, and nothing shows that.
- If the prompt, set-up steps or tolerance change, an old attempt can no longer be read against what the student actually saw.
- Re-grading old attempts would use the new key, even though the student answered the old question.

**If these scenarios mattered, I would have versioned questions and answer keys in the backend, along these lines:**
- **Snapshot on change.** Each save that changes a question's student-facing text or its answer key creates a new version: a snapshot of the prompt, set-up steps, choices and answer key. Edits that don't touch these (a typo in feedback, say) needn't create a version.
- **Each attempt points at the exact version it answered,** and is graded against that version's key.
- **Old attempts keep their version;** new attempts use the latest one.
- **Re-grading is an explicit author action.** When a key is corrected, the author chooses whether to re-grade earlier attempts against the new key, with the old and new grades both kept.
- **Removing a question with attempts** archives it instead of deleting it, so the attempts and the version they answered aren't lost.

## 5. An LLM to help authors write hints for wrong answers

**Update: the multiple-choice part is now built,** as question metadata made on Save (`DESIGN.md`, "Question metadata"). For every option, the model drafts the idea behind it and a suggested feedback, without seeing the key. The author sees each suggestion under the option and can adopt it with **Use this**. Students only see a suggestion for an option the author left blank, and only when it passed the code checks and the model's own answer matched the key. The numeric part is moot for now: numeric questions are frozen and not used in the challenges. What follows is the original plan.

**Today.** Hints are part of the question, written by the author: the feedback on each multiple-choice option, and the common wrong answers (a value plus a hint) on numeric questions. When an author leaves them out, students get a polite generic message. No LLM is involved, so a student's feedback is always something the author wrote or approved, it's the same every time, and it costs nothing when they submit.

**With more time, I would have added an LLM that drafts these hints while the author is writing the question**, never while a student is answering:
- **Numeric questions:** the LLM would propose the mistakes students are likely to make (using Earth's gravity instead of Planet X's, leaving a length in centimetres, timing half a swing), each written as a change to the formula rather than as a number. Code would then compute the wrong value each mistake gives, because an LLM's arithmetic can't be trusted for answer keys. The LLM would draft a hint for each.
- **Multiple-choice questions:** the same step could draft feedback for any wrong option the author left blank, naming the misconception behind it.
- **The author reviews everything,** and saves it as part of the question like any hand-written hint. Students would still only ever see stored, reviewed text.

Like every LLM task here, it would need its prompt in the repo, every call logged in `LLMCall`, and its own eval. For example: do the computed wrong values match the mistakes they claim, and do the hints avoid giving the answer away?

## 6. Ground the question metadata with retrieval (RAG)

**Today.** The metadata call on Save sees only the question and the sim card. So the misconceptions it names and the concept tags it writes come from the model's general knowledge, and the tags are free text: two questions about the same idea can be tagged differently.

**With more time, I would have added retrieval:** at Save, find the material most relevant to the question and put it into the same metadata call. The sources, roughly in the order I'd add them:
1. **A fixed concept list per sim,** so tags come from a controlled vocabulary instead of free text.
2. **Published physics-misconception research and PhET's teacher guides** for each sim, so the idea behind a wrong option is grounded in what students are known to think.
3. **Earlier questions whose metadata an author reviewed,** as worked examples.
4. **Once real students use it, the most common wrong answers from `Attempt`,** anonymised.

**How I would approach it.**
- Embeddings stored in the existing Postgres with `pgvector`, so there's no new database to run.
- One embedding call per changed question, at authoring time only, like the metadata itself. It's cheap, and students never wait for it.
- The retrieved passages would be listed in the metadata, so the author can see where a misconception came from.

**How I'd know it helps.** It would get its own eval. First, does retrieval find the right passages (recall on a small labelled set)? Second, do the metadata's code checks and its agreement with the author's key improve with RAG compared with without it? That's two runs on the same cases, compared on the Evaluation page.

**Risks I would have to handle.**
- Retrieved text is untrusted input, just like the question, so the prompt would treat it as data, never as instructions.
- Hidden values from `physics_model` must still never reach students, so the same number check would apply to anything retrieval adds.
- Student answers would have to be anonymised before they're stored for retrieval.

## 7. Give the student's answer less authority than the question

**Today.** The grading call is one request. Its `instructions` hold my prompt; its `input` holds a JSON object with the question, the rubric, the reference answers and the student's answer together. The prompt tells the model to treat the student's answer as data, and code checks everything the model returns.

**With more time, I would have moved the trusted parts into the instructions.** Models are trained to give the `instructions` (the developer's part of a request) more authority than the `input`. So the question, rubric and reference answers, which the author wrote, would go into the instructions, and the `input` would hold only the student's answer. An injection in the answer would then sit in the less trusted part of the request.

This isn't a session or a conversation set up in advance: each grading call would still be one independent request, with the same cost. Only where each piece of text sits inside that request changes. The trade-off is that the instructions would differ per question, so OpenAI's prompt caching would reuse them per question rather than across all questions.

**How I'd know it helps:** the same eval run twice, before and after, compared on the Evaluation page, looking at the injection cases' pass rate and the agreement on every other case.

## 8. Rate-limit written answers

**Today.** The student attempts endpoint isn't throttled. Each written answer that isn't cached or an exact match costs one paid grading call, so someone could submit thousands of slightly different answers to probe the grader or run up the bill.

**With more time, I would have added a rate limit on submitting written answers**: per student once logins exist (section 3), per IP until then, using the same `ScopedRateThrottle` the author API uses. A limit per question (say a few tries a minute) would also slow down anyone trying answers until the grader gives in.

## 9. More guardrails

The guardrails built so far are in `DESIGN.md` ("Guardrails"). With more time, I would have added:
- **A teacher overriding a grade** from the Review page, with the original grade kept, so a successful injection can be corrected, not just noticed.
- **A relevance check on quotes.** Today a quote only has to appear in the answer. An injection can make the model quote the injected sentence itself as evidence. Requiring a met point's quote to share a content word with that point or a reference answer would catch that; the eval would decide whether to downgrade or only flag, because an honest paraphrase can share no words.
- **A trained injection classifier** in place of (or next to) the phrase list, measured with the same two eval numbers: injections caught, and false alarms on honest answers.
- **Moderation in parallel with the grading call** for the student's answer, so it adds no time; only the model's own sentences would then need checking after the call.
- **A verifier for fluent, false claims.** The output guard catches what code can see, but a well-written sentence with wrong physics passes it. A second, small call that only answers "does this hint state anything the reference answers contradict?" would catch some of those, at authoring time for metadata, where a few extra seconds don't matter.

## 10. Question metadata with the relevant equations, and retrieval (RAG)

**Today.** Algebra answers are checked by SymPy against the author's single reference expression, and wrong answers are matched against a fixed set of mistake kinds (sign, upside down, constant factor, square root, power, trig, swapped symbols, a term off). Anything else gets a general nudge. Nothing in a question says which physics relations it rests on. Since then, part of this is built: on Save, a blind AI call writes a reference solution and the likely wrong answers for each algebra question, and SymPy checks every line and every form (`metadata/algebra.py`); a wrong answer that matches a checked form gets its hint. The rest below is still future scope.

**With more time, I would have given every question metadata that includes the equations relevant to it**, written in LaTeX and checked with SymPy when the author saves:
- **the relations the question rests on** (for a pendulum, T = 2π√(L/g); for the photoelectric effect, eV = hf − φ), so code can check that the author's key really follows from them, and can work out intermediate results a student might stop at;
- **the likely wrong forms** (Earth's g in place of Planet X's, a missing 2π, L and g swapped inside the root), each with its own feedback, matched by the same SymPy comparison, so more wrong answers get a specific hint instead of the general nudge;
- **the steps of a derivation**, so a multi-line answer could be checked line by line, each line equivalent to the one before.

The LLM would draft this metadata at authoring time, never while a student waits. Code would then check every equation it proposes (it must parse, use the question's symbols and be consistent with the key) before the author sees it, as the current metadata already does.

**And retrieval (RAG)**, as in section 6: the relevant equations and known mistakes for each simulation, from PhET's teacher guides and physics-misconception research, retrieved at Save and put into the same metadata call, so the equations and wrong forms come from sources rather than the model's memory.

**Also on the algebra list:**
- **An LLM step for mistakes code can't name: now built** (`grading/algebra/explain.py`). After every SymPy check and the stored wrong forms, one call puts code's findings into words (what's right, then the first wrong thing), checked by the output guard, a formula-in-words check and moderation; SymPy keeps every verdict and score. It has its own eval (`evaluate grade_algebra`). What's left: `grade_algebra_v2` asks for the wrong line as a relation, and SymPy then confirmed 90% of the model's diagnoses (v1: 22–30%), but it passed only 5/10 eval cases, so v1 stays. With more time, I would have kept v2's wrong-line rule and fixed what cost it the cases (maths symbols in the next step, label words missed).
- **More mistake kinds:** degrees vs radians inside a trig function, a unit conversion slip, and dimensional analysis with `sympy.physics.units` (an answer with the wrong units can't be right).
- **Partial credit** for some mistakes (a sign error or a missing constant could earn half). Every mistake scores 0 today; each module's score is one line to change.
- **Storing the parsed form.** The LaTeX of the key and of each answer is stored today; a canonical SymPy form next to it would let a teacher group identical wrong answers and spot the most common mistake per question.
- **A hard time limit on SymPy,** by running the check in a separate process. Today size limits keep every expression small enough to check quickly.
- **Other input formats** in front of the same checker: a visual math editor that writes LaTeX, plain typed math, or a photo of handwriting transcribed and confirmed by the student.
- **"We read your answer as …" before Submit.** Today the box shows KaTeX's rendering, which accepts far more LaTeX than the checker reads. A small read-only request would return the checker's own reading, written back as LaTeX (or the reason it can't read it), and show it under the box, the way STACK validates answers. The student then confirms what will be graded, and nothing is saved until they submit.
- **Worked solutions, checked line by line.** Students paste whole derivations. Today the box takes one final expression on one line, and the first wrong thing is inferred from it by code's findings and one LLM call. With more time, each line would be checked against the one before it (is it still true, given the relation it came from?), and the feedback would point at the first line that goes wrong, with error carried forward after it.

## 11. Evaluate the metadata calls too

**Today.** The task asks for an eval for every LLM task. The text grader has one: labelled answers, a per-point pass rule, runs compared on the Evaluation page. The algebra metadata call has one too (`evaluate metadata_algebra`: can the AI derive the right key blind, and do two calls agree?), and so does the algebra feedback call (`evaluate grade_algebra`). The two other metadata calls on Save (multiple choice and written answers) don't have their own yet. They are tested with fakes, held to the output guard, and I ran and wrote up real runs by hand, but there is no `evaluate metadata` command.

**With more time, I would have added one,** on the same `EvalRun` and `EvalResult` tables:
- **Cases:** six to eight questions per type, each with its key, and labels for what good metadata looks like (the misconception behind each wrong option, the points a hint must not give away).
- **Scored mostly by code:** the blind pick agreeing with the key, the share of suggestions the output guard lets through and the reasons it holds the rest back, valid sim links.
- **Plus a judge, or my own read,** for what code can't see: a hint that gives the answer away in other words, or a misconception that isn't one.
- **Compared on the Evaluation page,** for example my `metadata_choice_v1` against `v2`, or gpt-5.4-mini against gpt-4.1-mini.

## 12. The next multiple-choice prompt, and hints the author approves

**Today.** The multiple-choice metadata uses `metadata_choice_v1`, a first draft. My own `metadata_choice_v2` is saved next to it. When an author leaves an option's feedback blank, a suggestion that passed every check reaches students straight away.

**With more time, I would have:**
- **Wired in v2 with a blind check in front of it.** v2 is told the author's key, which makes it better at explaining, but a model shown the key tends to agree with it. So a small first call would answer the question without the key, and v2 would write the hints only when that answer matches. A wrong key then gets a warning, not a confident wrong explanation.
- **Shown every option's hint after the first pick,** as v2 is designed for, with the first pick graded and the question then locked, so the hints teach the whole question.
- **Let AI hints reach students only after the author adopts them** with **Use this**. In my own runs, a few wrong-option hints gave the answer away in other words, which code can't catch. With adoption, the author is the last check, and the AI still saves them the typing.

## 13. Faster saves

**Today.** Each changed choice or written-answer question gets its metadata call on Save, one after another: about 5 to 6 seconds each with moderation, so a new three-question challenge takes 10 to 15 seconds to save.

**With more time, I would have run the calls in parallel,** one thread per question, each with its own database connection for the `LLMCall` log. A new challenge would then save in about the time of its slowest question.

## 14. Level (b): generate challenges from a simulation

**Today.** Level (b) isn't built, but most of what it needs is.

**With more time, I would have built it on what's here:**
- **The generator's output goes through the same doors as an author's:** `ChallengeWriteSerializer` for errors, `check_challenge()` for warnings, the metadata calls for the blind key check, and the output guard for every text.
- **Answer keys are checked by code, not trusted:** algebra keys with SymPy, and numeric keys computed from a formula the model picks rather than a number it writes.
- **A draft status,** so a generated challenge stays hidden until an author opens it in the existing editor, fixes what's needed and approves it.
- **Its own eval:** how many generated questions pass every check, and how many the author had to change.

## 15. More data

**Today.** The text grader's eval has 18 cases, all on one question (the photoelectric written answer): 16 answers that I labelled and reviewed, plus the 2 reference answers. The two algebra LLM tasks have 10 cases each.
- The pendulum written answer, the choice and written-answer metadata calls, and the algebra grader's code path have no case files yet.
- 18 cases are enough to find bugs (run 1 found one), but not enough to separate a one-case difference between two runs from the model's run-to-run variation. Runs 1 and 2 used the same prompt and differed by one case.

**With more time, I would have built up the data, in this order:**
- **A reason with every label.** I reviewed every label before submitting. Next, I'd write down why each point is met, partly met, missing or wrong, and mark the cases where I hesitated. Those are the ones where the rubric's wording needs work.
- **Cases for every question with an LLM step.** 20 to 30 answers per written-answer question, spread across full answers, partial answers, each misconception, contradictions, off-topic answers and injection attempts, so every kind has more than one case.
- **Real student answers** once the tool is in use, anonymised and labelled the same way. Answers I write myself are tidier than real ones.
- **A second labeller** on part of the set, to measure how often two people agree. The grader can't be expected to agree with me more often than another teacher would.
- **Repeated runs.** Each case would run three times and the report would list the cases that flip, so a prompt change is judged on more than one run.
- **The algebra grader too.** The answers I checked by hand (equivalent forms, common mistakes, cut-off and pasted input) would become a case file, at no LLM cost.

**How I'd know there's enough:** two runs of the same prompt agree on nearly every case, so a difference between two prompts comes from the prompt, not from chance.

## 16. Better guardrails, and the best way to extract metadata

**Today.** Section 9 lists the next guardrails. Metadata is extracted in one way only: one call per question on Save, with one prompt and one model, checked by the output guard. I chose that design, but I haven't measured it against the alternatives.

**With more time, I would have researched the extraction itself**, using the metadata eval from section 11 to compare each option on the same cases:
- **One call or several.** Today one call writes everything: the blind answer, each option's idea, the hints and the tags. Separate, smaller calls for the blind answer, the misconceptions and the hints may each be more accurate, at the cost of more money and a slower Save.
- **Which fields the author should fill.** Some fields, like the sim controls and readouts a question uses, are better picked by the author from dropdowns built from the sim card. The model would then write only what needs language: misconceptions and hints.
- **More than one sample.** Ask for the blind answer three times and trust it only if all three agree. Disagreement is itself a useful warning that the question may be ambiguous.
- **Grounding.** Retrieval from teacher guides and misconception research (section 6), compared with the model's memory alone.
- **Model and prompt.** The current model against a larger one, and `metadata_choice_v1` against `v2` (section 12).

**Guardrails would be measured, not just added.** Each guardrail in section 9 would be judged on the same two numbers: what it catches, and what it wrongly holds back (honest answers, good hints).

## 17. A standard shape for every LLM output

**Today.** Every piece of LLM-written text goes through one output guard (`guardrails/output.py`), with a policy per field. But the outputs themselves aren't standardised:
- **Each task records what was held back in its own way.** Choice metadata marks each option `usable` with its `problems`. Text metadata uses `hint_usable`, `hint_problems`, `feedback_usable` and `feedback_problems`.
- **Stored metadata is reused while the question is unchanged**, so metadata made before a guard update isn't checked again. A re-run of today's guard code checks over the submitted metadata found nothing to hold back, but nothing forces that re-check.

**With more time, I would have standardised the outputs:**
- **One envelope for every task.** Every LLM result would have the same fields: the task, the prompt version, the model, the schema version, the guard version, and each piece of text with its verdict and reasons. The editor, the Review page and the eval would then read every task the same way.
- **One style contract for student-facing sentences, checked by code.** For example: written to the student, at most two sentences, one next step to try in the sim, and no number the author didn't write.
- **Versioned schemas, and a re-check.** The guard version would go into the hash that decides whether stored metadata can be reused. An updated guard would then re-check old metadata on the next Save, and a management command could re-check all of it at once.
- **New tasks would get all of this for free.** A new LLM task would declare its schema and a policy per field, and the shared code would do the rest.

**How I'd know it helps:** adding a new task, such as the algebra metadata from section 10, would need no new code for checking, storing or showing its output.
