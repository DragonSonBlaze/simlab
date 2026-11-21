# Future scope

If I had more time, these are the things I would have built next, and how I would have approached them. Parts of sections 1 and 5 have since been built, as question metadata on Save; each section says what. What's built and why is in `DESIGN.md`, and the current assumptions and limits are in `ASSUMPTIONS.md`.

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

**Today.** Every try at a question gets the same kind of feedback: the author's hint for a recognised wrong answer, or one of a few polite generic messages. A student who is stuck after several tries sees the same level of help each time.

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

## 10. Question metadata with the relevant equations, and retrieval (RAG)

**Today.** Algebra answers are checked by SymPy against the author's single reference expression, and wrong answers are matched against a fixed set of mistake kinds (sign, upside down, constant factor, square root, power, trig, swapped symbols, a term off). Anything else gets a general nudge. Nothing in a question says which physics relations it rests on.

**With more time, I would have given every question metadata that includes the equations relevant to it**, written in LaTeX and checked with SymPy when the author saves:
- **the relations the question rests on** (for a pendulum, T = 2π√(L/g); for the photoelectric effect, eV = hf − φ), so code can check that the author's key really follows from them, and can work out intermediate results a student might stop at;
- **the likely wrong forms** (Earth's g in place of Planet X's, a missing 2π, L and g swapped inside the root), each with its own feedback, matched by the same SymPy comparison, so more wrong answers get a specific hint instead of the general nudge;
- **the steps of a derivation**, so a multi-line answer could be checked line by line, each line equivalent to the one before.

The LLM would draft this metadata at authoring time, never while a student waits. Code would then check every equation it proposes (it must parse, use the question's symbols and be consistent with the key) before the author sees it, as the current metadata already does.

**And retrieval (RAG)**, as in section 6: the relevant equations and known mistakes for each simulation, from PhET's teacher guides and physics-misconception research, retrieved at Save and put into the same metadata call, so the equations and wrong forms come from sources rather than the model's memory.

**Also on the algebra list:**
- **An LLM step for mistakes code can't name.** Only after every SymPy check has failed, one call would explain the student's working, with the same guardrails as text grading (no copying the key, moderation, an injection screen on the LaTeX).
- **More mistake kinds:** degrees vs radians inside a trig function, a unit conversion slip, and dimensional analysis with `sympy.physics.units` (an answer with the wrong units can't be right).
- **Partial credit** for some mistakes (a sign error or a missing constant could earn half). Every mistake scores 0 today; each module's score is one line to change.
- **Storing the parsed form.** The LaTeX of the key and of each answer is stored today; a canonical SymPy form next to it would let a teacher group identical wrong answers and spot the most common mistake per question.
- **A hard time limit on SymPy,** by running the check in a separate process. Today size limits keep every expression small enough to check quickly.
- **Other input formats** in front of the same checker: a visual math editor that writes LaTeX, plain typed math, or a photo of handwriting transcribed and confirmed by the student.

