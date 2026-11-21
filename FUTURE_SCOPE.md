# Future scope

If I had more time, these are the things I would have built next, and how I would have approached them. None of them is built. What's built and why is in `DESIGN.md`, and the current assumptions and limits are in `ASSUMPTIONS.md`.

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

**How I would approach it.** The author would fill the metadata from dropdowns built from the sim card, the same way set-up values are picked today. Level (b)'s generator would be required to produce it too. I would start with code rules, like the current warnings, so the checks stay fast, free and predictable. A model could later judge whether the prose matches the metadata, as a warning the author can override, never as a block.

## 2. Hints that get more specific on later tries

**Today.** Every try at a question gets the same kind of feedback: the author's hint for a recognised wrong answer, a hint for a common slip (a factor of 10, the wrong unit, half a cycle), or a general "check the set-up and measure again". A student who is stuck after several tries sees the same level of help each time.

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

**Today.** Hints are part of the question, written by the author: the feedback on each multiple-choice option, and the common wrong answers (a value plus a hint) on numeric questions. When an author leaves them out, students get a polite generic message. No LLM is involved, so a student's feedback is always something the author wrote or approved, it's the same every time, and it costs nothing when they submit.

**With more time, I would have added an LLM that drafts these hints while the author is writing the question**, never while a student is answering:
- **Numeric questions:** the LLM would propose the mistakes students are likely to make (using Earth's gravity instead of Planet X's, leaving a length in centimetres, timing half a swing), each written as a change to the formula rather than as a number. Code would then compute the wrong value each mistake gives, because an LLM's arithmetic can't be trusted for answer keys. The LLM would draft a hint for each.
- **Multiple-choice questions:** the same step could draft feedback for any wrong option the author left blank, naming the misconception behind it.
- **The author reviews everything,** and saves it as part of the question like any hand-written hint. Students would still only ever see stored, reviewed text.

Like every LLM task here, it would need its prompt in the repo, every call logged in `LLMCall`, and its own eval. For example: do the computed wrong values match the mistakes they claim, and do the hints avoid giving the answer away?
