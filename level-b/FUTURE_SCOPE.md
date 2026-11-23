# Level (b): future scope

What I would build after the first version of level (b), and how. Level (a)'s future scope is in the root `FUTURE_SCOPE.md`.

## 0. Make it usable: generate a challenge with AI

**Today.** Nobody can generate a question with AI: call 1 (the generating call) has never been wired to the model, and there's no command, endpoint or button. Everything around it is built and tested.

**With more time, I would have done, in this order:**
1. **Wire call 1:** a `generate_challenge` stage in settings (reasoning off, temperature 0.7, 12,000 output tokens, 120 s) and a small `generate.py`: build the brief, send call 1 through `complete_json` with the per-sim format, then the gate, the evaluator and the report.
2. **A command,** `manage.py generate_challenge --sim <id> [--topic …]`, printing the report ("x of 3 passed, and how each was checked") and the challenge. Then run it on the five sims for the README's "how many problems passed" (about 15 runs, under a dollar).
3. **An endpoint** (`POST /api/author/generate/`) returning the unsaved challenge and its report.
4. **A "Generate with AI" button** on the author list: pick a sim and a topic, wait a minute or two, and the result opens in the level (a) editor, unsaved, with the report beside it; the author edits and presses Save. Nothing reaches students before that.

## 1. Ask the author what kind of question they want, and pick the examples at run time

**First version.** Every request gets the same mix (a prediction, an explanation, a derivation), and the examples are the sim's one activity plus another sim's.

**With more time, I would have asked the author first.** Once the bank has many examples per sim, the Generate form would ask what they want: which pattern (predict, observe and explain, derive, derive then measure, find a hidden value), which concept or control, which answer type, how hard. Code would then pick the examples whose metadata matches (pattern, concepts, controls), so the few-shot examples are the closest ones rather than the same three every time. Matching would start as plain tag overlap in code; embeddings only if tags stop being enough. When the bank has nothing close, I would generate one or two examples on the spot, check them with the same gate and review, and only then use them as examples.

## 1b. Richer metadata for each question

**First version.** Each example and each generated question carries a small description: its pattern, topic, concepts, the controls it uses, what the student observes, the misconception behind each wrong option, and difficulty `basic`. Call 1 adds the facts it rests on and the goal it serves.

**With more time, I would have described every question in much more detail**, because each piece is either something code can check, something that helps choose examples, or something that helps a teacher. What could be recorded:

| Group | What | How it's filled | What it's for |
|---|---|---|---|
| **The experiment** | independent variable (the control changed), dependent variable (what's observed), controlled variables (what's held fixed), the number of set-up steps | the model proposes; **code checks** every name against the card, and that the changed control isn't also listed as held fixed | checks that a question is a fair test; picks examples by what they vary |
| **The sim** | controls and values, observables, tools, the precision of each reading, hidden values used | code, from the set-up and the card | feasibility checks; tolerances if numeric questions return |
| **The physics** | the relations used (in LaTeX), constants, the answer's unit, where a relation holds (small angles, above the threshold frequency) | the model proposes; **SymPy and code check** | derive keys instead of only comparing them; catch a right formula used in the wrong range |
| **Knowledge components** | the specific skills needed ("relate photon energy to wavelength", "rearrange for a variable"), and the skills it assumes | the model proposes, the author confirms | a skills-by-questions table (a Q-matrix) shows which skills a sim's bank covers and which it misses; research finds LLM tags only moderately match people's, so the author's confirmation matters |
| **Cognitive level** | Bloom's level (remember, understand, apply, analyse…), the number of reasoning steps, the kind of thinking (predict, observe, explain, derive, measure) | the model proposes, the author confirms | balance a challenge; ask for "an analyse-level question" (FUTURE_SCOPE §1). Research finds models often imitate the verbs of a level rather than reach it, so this is a request to check, not a guarantee |
| **Representations** | what the student reads or makes: a number, a graph, a pattern, words, a formula | the model proposes; code checks against the observables | variety across a challenge |
| **Curriculum** | the topic, the subtopic, the standard it supports (an AP Physics learning objective or an NGSS performance expectation), prerequisites | the model proposes, the author confirms | finding questions by syllabus; ordering a sequence |
| **Misconceptions** | the misconception behind each wrong option or rubric point, and its source (a known list, the model, a teacher) | the model proposes, with its source | richer feedback; prefer well-known misconceptions over invented ones |
| **Difficulty** | predicted, then measured: % correct, how well it separates strong and weak students, time taken, attempts | predicted by the model; **measured by code** from attempts (the Results page already counts them) | replace guesses with data; rank examples |
| **Language** | reading level, length, unusual words | code | keep basic questions readable |
| **Provenance** | the model, prompt version, examples used, temperature, seed, the checks passed, the author's edits | code | reproduce a run; measure what authors change |

Code-checkable fields would be required in call 1's reply, with a validator each. Fields only people can judge (skills, Bloom's level, standards) would be suggestions the author confirms, and they'd feed example selection (§1) only after confirmation.

## 2. Level (a)'s metadata as a second check

**First version.** Level (b) has its own two-pass evaluator (pass A blind, pass B with the key). Level (a)'s Save-time metadata (a blind key check for choice, a blind derivation for algebra checked by SymPy, misconceptions and hints for written answers) only runs when the author saves.

**With more time, I would have run it on each chosen question before the author opens the editor**, and shown the result in the report: a second, independent answer for every choice and algebra key, and wrong forms and hints the author can see before publishing. It's already built and evaluated for algebra, so it would mostly be wiring, plus a second cost per question.

## 3. A bigger, curated example bank

**With more time, I would have grown the bank to 10–20 examples per sim**, written by teachers, and picked the best few by evidence: how much an author changed a generated question before saving it, and once students answer, the Results page's numbers (questions nearly everyone gets right or wrong teach least). Generated questions that authors save with few changes would become candidates for the bank, after a person reviews them.

## 4. Measurement questions with keys computed by code

**With more time, I would have reopened numeric questions for generated challenges only**, with the key never written by the model: the model picks the relation and the set-up, and code computes the value (for example, the stopping voltage for calcium at 250 nm, 1240/250 − 2.87 = 2.09 V), with a tolerance from the tool's precision. The level (a) numeric grader already handles tolerance, common wrong answers and half credit.

## 5. A structured version of the card's physics

**With more time, I would have turned each card's `physics_model` into data once per sim:** its relations in LaTeX, its constants and hidden values, each with a quote from the card that code checks word for word, and each relation checked by SymPy. Then code could derive an algebra key from the relations a question cites, instead of only comparing it with a blind answer, which closes the "both calls make the same mistake" gap.

## 6. A draft status

**With more time, I would have added `draft` to `Challenge`**, so an author could save a half-reviewed generated challenge without publishing it. It needs every student view to skip drafts, and a test that proves it; I kept it out of the first version so level (a)'s model and views don't change.

## 7. Problem PDFs

Read the PDF's text, screen it like the topic, and use it as the scenario. The three sample PDFs fit level (c)'s generated sims rather than the PhET ones, so I would build this together with level (c).

## 8. A generator–evaluator loop that runs until both agree

**First version.** One generating call and one evaluating call. A slot where neither candidate passes stays empty, with the reasons; nothing is sent back to the generator.

**With more time, I would have closed the loop:** the generator and the evaluator would go back and forth until the evaluator is satisfied and every hard rule is met.
- **Round 1** is today's pipeline: generate, the code gate, the blind evaluation.
- **Each later round** sends the generator only what failed. That is code's list of broken rules (G1–G18, by name) and the evaluator's objections (its blind answer where it disagreed with the key, the weak spots it quoted). The generator rewrites only those questions, and the gate and the evaluator run again on the new versions.
- **It stops when** every question passes the gate and the evaluator agrees with every key and raises no core "no" with a verified quote, or after a fixed number of rounds (say three). It then shows the author what's still open.
- **The hard rules stay code's.** The evaluator can't overrule the gate, and the generator can't argue a rule away: a question that breaks a rule is rewritten or dropped.
- **The evaluator stays blind** in every round: it never sees the keys or the generator's reasons, so agreement means two independent routes reached the same answer, not one model persuading the other.
- **Guarding against a loop that just agrees with itself:** the evaluator is a different model where possible; the eval records the rounds needed and checks that late-round agreement is still right against my labels; and a question that changes its key between rounds is flagged for the author.

This is the "evaluator–optimizer" pattern (Anthropic, "Building effective agents"), which suits tasks with clear criteria; here code supplies the criteria. The eval would compare it with simply asking for more candidates per slot, on pass rate, cost and time.

## 9. Claim-level checking

Split each generated question into small claims ("a 650 nm photon carries about 1.9 eV") and check each against the card, with the quote it rests on, in the style of FActScore. The first version's weak-spot list is a lighter version of this.

## 10. Hints that get more specific

The generated feedback is one hint per option or rubric point. A ladder (a nudge, then a pointer to the sim, then the idea) would come from the same call, checked by the same guard.

## 11. Fix level (a)'s `d` limit

Treat a declared single-letter symbol `d` as a symbol, not a differential, in level (a)'s LaTeX reader, so `d\sin\theta` reads as d·sin θ. Level (b) avoids `d` until then.

## 12. A judge for pedagogy, tuned on my labels

An LLM judge with yes/no questions (tests the stated goal; can be done in the sim alone; one defensible answer; plausible wrong options), kept fixed across runs and trusted only once it agrees with my labels.

## 13. Check set-ups in the running sim (level (c))

Generated simulations report their state over `postMessage`, so a headless browser could apply each question's set-up and confirm the readouts change as the question claims. This is the real version of "the simulation can show every scenario"; PhET sims can't be checked this way.

## 14. Check for repeats on the backend before calling the model

**First version.** Every question already on the sim goes to call 1 as an `avoid` list, and code compares each candidate with all of them (G12). That's fine while a sim has a handful of questions; with hundreds, the list would fill the request and cost tokens on every call.

**With more time, I would have checked on the backend before the call.**
- **Same request, already answered:** if a challenge (or an unsaved generation run) already exists for the same sim, the same topic and the same mix of question kinds, the author is shown it first, with "generate a new one anyway". No call is made unless they ask.
- **A short, relevant `avoid` list:** only the questions on this sim with the same pattern and the closest topic (by the example-style metadata: pattern, controls used, concepts), capped at about ten, instead of all of them.
- **The repeat check stays in code and sees everything:** G12 compares candidates with every question on the sim, so the model's list can be short without missing a repeat. With many questions, a small embedding index would replace the word-similarity check.

## 15. One call per question, if one call is asked for too much

**First version.** One call writes the whole challenge: facts, goals and two candidates for each of three questions, each with its reasons, about 7,000 output tokens with reasoning off.

**With more time, and if the eval showed quality dropping on the later questions,** I would have split it: one call for the plan (facts, goals, title, statement), then one call per question slot, run in parallel, each given the plan. Each call is shorter and more focused, and a failed slot can be redone alone; the cost is more calls and the risk that the questions fit together less well. The eval would decide, by comparing pass rates per slot position.

## 16. Thorough LaTeX checks

**First version.** The algebra checks reuse level (a)'s reader and catch the common cases (DESIGN §3 step 3).

**With more time, I would have made them thorough:**
- **An algebra key leaked in any form:** read every expression-like span in the prompt and set-up steps (after `=` or `:`), turn Unicode Greek into LaTeX, and compare each with the key using the grader's equivalence check, instead of matching the key's exact LaTeX.
- **A derivation that does work: now built** (G16 rejects a derivation whose every line only restates the key).
- **Symbols mentioned as maths:** a declared symbol counts as mentioned only next to maths (an `=`, a digit, a backslash) or in the key, so `a` the word and `m` the unit don't count.
- **The `d` limit** (§11).

## 17. Time to iterate on the prompts

**First version.** I didn't get to tweak the prompts much: I had to make quick calls to finish in the hackathon's time. `generate_challenge_v1` is a first draft, written to the design and checked against the format, but never run on real cases or improved from an eval.

**With more time, I would have iterated on it the way I did for level (a)'s prompts:** run the eval, read every failure, change one thing in a new version folder (`generate_challenge_v2`), and keep the change only if the numbers improve, with each run's notes saying what changed and why.

## 18. A full record of every generation run

**First version.** What the hackathon asks for is there: every call is a row in `LLMCall` (stage, model, tokens, latency, outcome), linked to its run, and the eval's runs are saved in `EvalRun` and `EvalResult` and shown on the Evaluation page.

**With more time, I would have recorded enough to replay any run exactly:** a hash of the prompt folder, the exact input sent, the model and its settings (temperature, seed), and the raw reply, stored with the run. A bad generation could then be reproduced and explained, and real replies could be turned into eval cases. This is beyond what the hackathon needs.

## 19. The evaluator, beyond v1

- **Grade each rubric point, each reference and the derivation's physics one by one** (out of v1): add `rubric[]`, `rubric_as_a_set`, `references[]` parts to pass B's schema with the criteria already written in my evaluator notes, banded the same way.
- **A question-level "gives itself away" check** (out of v1; the feedback criteria cover it for now): one more criterion on the `question` part, with the quote of the giveaway.
- **Calibration** (out of v1): grade the same 30 questions myself, compare per part, and move a band or a criterion only where the evaluator and I disagree systematically.
- **A third pass B call** to re-grade the challenge when a twin is dropped in the twins call, instead of marking the challenge "not evaluated".
- **A G18 swap:** when two chosen questions copy each other or one gives another away, swap the later one for its twin and re-audit.
- **A moderation request for the evaluator's own texts,** in the runner's per-run request.
- **A cheaper pass A for twins:** solve only the leaders first, and the twins only when one is dropped.
- **Another model as the evaluator** (gpt-5.5), compared in the eval on how often its verdicts match mine.
- **One exact list of criteria per part and per question type** in pass B's format (an algebra answer's criteria enum lists only its three; the right option's feedback has no `no_giveaway`). Run 3 showed the model still mixing criteria between parts despite the prompt; a format built per question would make that impossible, as named fields did for missing parts, and would also cut the enum count from about 487 to about 120.
- **Watch for grade inflation:** run 3 graded almost every part 9–10 on good examples. On generated questions, compare its grades with mine before trusting the Strong label.

