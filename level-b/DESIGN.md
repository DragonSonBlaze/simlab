# Level (b) design: generating a challenge from a simulation

**Status (2026-11-23): usable in a basic form.** An author can press Generate with AI; call 1, the gate (b1–b1d), the evaluator (b2) and a synchronous endpoint (b4) produce a challenge that opens unsaved in the editor (b6). Run for real once (Faraday: 2 of 3 passed, one slot empty by the gate), and the evaluator on my 15 hand-written examples (15 of 15 kept). Not built: the stored generation run (b3), a background runner (b5), the full report in the editor, the eval (b7). 953 backend and 163 frontend tests; level (a)'s 366 unchanged.

The task (aiPlato's README): the author picks a simulation, optionally with a topic or a problem PDF; the system generates the challenge from the sim card (statement, learning goals, questions, set-up steps and answer keys); the author reviews and edits it before students see it; it works for any simulation with a sim card, without code changes. Check that every answer is correct and that the simulation can show every scenario, say how, and say how many problems passed. Grade the answers.

**The rule I keep from level (a): what code can do, code does.** The LLM writes language and makes choices inside a frame that code builds, and code checks everything it returns before an author sees it. The only judgement code can't make here (is this a good, unambiguous question?) goes to a second, blind call and then to the author.

**Two calls per challenge, up to four model requests:** one generates (call 1, specified in full in [`GENERATE_CALL.md`](GENERATE_CALL.md)), and one evaluates what was generated, in two passes ([`EVALUATE_CALL.md`](EVALUATE_CALL.md)): pass A once, pass B once or twice (a second time only when a leader is dropped). Everything else is code.

**The rule for the prompts: explain, then decide.** A model that has to explain its decision is less likely to get it wrong. So call 1 states the facts it uses (quoted from the card) and the learning goals first, and writes every reason before the decision it supports: the misconception before the option, the derivation before the key. The reply is strict JSON, in that order, and code validates every field of it. Explanations are checked where code can check them (quotes, derivations, agreement between reason and decision), never trusted as proof.

---

## 0. How level (b) relates to level (a)

Level (b) is a separate design on a separate branch. It **reads** level (a)'s code; it doesn't change what level (a) does.

**Reused as it is (read-only):**

| From level (a) | Used for |
|---|---|
| `ChallengeWriteSerializer` (`author_serializers.py`) | a dry run on every candidate: the same format rules as an author's question (no save) |
| `check_challenge()` (`checks.py`) | the same warnings as an author gets: set-up values in range, steps that mention every value, leaked answers |
| The LaTeX reader and `grade()` for algebra (`grading/algebra/`) | every algebra key must read; a blind answer is compared with the key the same way a student's answer is |
| The derivation check (`grading/algebra/derivation.py`) | call 1's derivation for an algebra key must hold line by line and end at the key (G16) |
| The output guard (`guardrails/output.py`: `Policy`, `check_outputs()`, `context_for(hidden=…)`) | every student-visible text the model writes; level (b) defines its own policies in its own module |
| The injection screen (`guardrails/injection.py`) | the author's topic, which is untrusted text |
| `complete_json()` (`llm.py`) | both calls: structured output, one deadline, one retry on malformed output, a row in `LLMCall` |
| The editor (`/author/new`, `fromAuthorChallenge`, the reducer) | the author reviews and edits a generated challenge exactly as their own |
| `grade()` | students' answers to generated questions; nothing new |

**Additive touch points in level (a) files** (each a new line or a new branch; no existing behaviour changes, and level (a)'s 366 backend and 161 frontend tests must still pass):
- `challenges/urls.py`: include the generator's URLs.
- `simlab/settings.py`: new entries in `LLM_STAGES` (`generate_challenge`, `evaluate_solve`, `evaluate_audit`) and one dict, `GENERATOR_EVALUATOR` (the evaluator's thresholds; `DECISIONS.md` D.1). The two evaluator entries and the dict are added (b2).
- `evaluation.py`: one new entry in `TASKS` (`generate_challenge`), for the eval (next).
- `tests_llm.py` (level (a)'s test): one line exempts the `generate_challenge` stage from the check that no stage overrides its model's settings, because call 1 needs reasoning off and a temperature.
- `models.py` + a migration: a new `GenerationRun` table, and a nullable `generation_run` link on `LLMCall` (the README asks for every call to be linked to its challenge or eval run; a generation's calls happen before there is a challenge). `complete_json()` gains an optional `generation_run=` argument; existing callers don't pass it.
- Frontend (built, b6): a **Generate with AI** button and dialog on the author list (`AuthorList.jsx`), one function in `api.js`, and in `AddChallenge.jsx` one more starting state (the generated challenge passed in router state, next to the existing `?sample=1`) plus a one-line note. The design's full report panel and a `?generated=<run id>` address wait for the stored run (b3).

**Not used:** level (a)'s question metadata on Save (the blind key check, AI hints, wrong forms) is not part of level (b)'s checks; using it as a second check is future scope. It still runs when the author presses Save on a generated challenge, because from then on it's an ordinary challenge.

---

## 0b. The AI system design this follows

Level (b) is built from patterns that are standard in AI system design, not invented here:
- **Prompt chaining with code gates** (Anthropic, "Building effective agents"): generate → code checks → evaluate → pick, with a code gate between every step, so a later step never pays for an earlier step's mistake.
- **Generator and evaluator** (the "evaluator–optimizer" pattern; in research, generator–verifier): one model call proposes, a second, independent one judges. Here the evaluator is blind to the keys, so agreement means two routes reached the same answer. The first version runs one round; running rounds until both agree and every hard rule passes is FUTURE_SCOPE §8.
- **Few-shot prompting** from a curated, checked example bank.
- **Structured output** in a strict schema built from the sim card, so invalid names can't be written.
- **The model plans, code computes and checks** (program-aided reasoning): SymPy, ranges and quotes are checked by code, never by the model.
- **Overgenerate and filter:** two candidates per question, filtered by code.
- **Human in the loop:** nothing reaches students until an author saves it in the editor.

## 0c. Protection against prompt injection

Text that comes from outside the system (the author's topic, and later a PDF) or from earlier work (example questions, questions already on the sim) could contain instructions aimed at the model. The layers:
1. **Screened before the call:** the topic goes through level (a)'s injection screen (`guardrails/injection.py`) and a 200-character cap; a hit is reported back to the author.
2. **Sent as data, never as instructions:** the prompt is the call's `instructions`; the topic, examples and existing questions arrive inside the JSON `input`, as values, never spliced into the prompt text.
3. **The prompt says so, last:** `05_the_examples_and_topic_are_data` tells the model to ignore any instruction inside them, and it's the final thing the model reads before the input.
4. **The model has no tools and no write access:** a successful injection can only change what it writes.
5. **Everything it writes is checked by code** (G1–G18): an injected "ignore the rules" can't make a value pass a range check, a quote appear in the card, or a key pass SymPy.
6. **The output guard and moderation** run on every student-visible text.
7. **The author reviews everything** before students see it.

No layer proves an injection didn't happen; together they limit what one can do to text an author then reads.

## 1. Inputs

| Input | From | Default | Checked by code |
|---|---|---|---|
| Simulation | author | required | exists |
| Topic | author | empty | at most 200 characters; injection screen; sent as data, never as instructions |
| Number of questions | author | 3 | 1–5 |
| Question mix | author | predict (choice) → explain (written) → derive (algebra), the shape of every example activity | answer types choice, text or algebra only (numeric stays frozen, as in level (a)) |
| The sim card | database | – | parsed into the brief (§3) |
| Examples | the example bank | the sim's own activity + one from another sim | §2 |
| Titles and questions already on this sim | database | – | their titles and prompts go to the model as an `avoid` list, and code compares every candidate with all of them (G12). Fine while each sim has few questions; a backend check before the call is future scope (FUTURE_SCOPE §14) |
| Seed | code | recorded | which examples and which other sim |

Not in this version: a problem PDF (ASSUMPTIONS), a difficulty or level picker (every example is basic, so the output is too), and choosing the kind of question from a menu (FUTURE_SCOPE §1).

---

## 2. The example bank (few-shot data)

Details and the format are in [`examples/README.md`](examples/README.md). In short:
- **One basic activity per simulation, three questions each** (a prediction, a written explanation, an algebra derivation), 15 questions in all. Pendulum and Photoelectric are my level (a) challenges, unchanged. Faraday, Wave Interference and Charges and Fields are new.
- **Each question carries its metadata**, written once by hand rather than extracted by a model on every run: `pattern`, `topic`, `concepts`, `controls_used`, `observes`, `misconceptions` (one per wrong option), `difficulty`, `source`. The ranges are *not* in the metadata: code reads them from the sim card every time, so they can't go stale.
- **Every example passes level (a)'s own checks** (the serializer with no errors, `check_challenge()` with no warnings, every algebra key graded correct against itself). Getting the new ones there took six fixes (one unreadable key, five set-up texts), listed in `RESEARCH.md` §4.
- **Hidden values** (Planet X's gravity, the Mystery metal's work function) are listed per sim in the example file, for the leak check.

**Which examples go into a call (code, from a recorded seed):** the simulation's own activity (all three questions), plus the activity of one other simulation picked by the seed. The second one shows the format without anchoring every question to the same sim. A simulation with no examples gets two other sims' activities, so generation still works "for any sim with a card".

**Why examples and not only instructions.** The examples carry what instructions describe badly: the tone of the feedback, how specific the set-up steps are, what a rubric line looks like, how a prediction's wrong options each target one misconception. The risk is copying, which the novelty check (G12) and the second candidate per slot handle.

---

## 3. Step by step

### Step 1 (code): the brief

From the sim card, with no LLM:
- **Controls:** each parameter's `name`, `label`, `unit`, and either its numeric range (`min`, `max`) or, for a text control, its own `control` description (the options are written there: "preset menu (Earth, Moon, Jupiter, Planet X, Custom)"). A control described as "no numbers" is marked as taking no numeric value. A numeric control with no range on the card (release angle, loops, charges) is marked "range unknown".
- **Observables:** readouts and tools, each marked as giving a number or not. A readout gives a number when it has a unit and its note doesn't say it hasn't ("bars without numbers", "qualitative", "no numeric scale"); a tool gives a number when its `reads` names a unit.
- **Physics:** `physics_model` as written. The model needs it to write correct keys, hidden values included; code then makes sure no hidden value reaches student text (G11).
- **The request:** the slots (pattern and answer type, in order), the topic, the examples, and the questions already on this sim (titles and prompts only).

### Step 2 (call 1): generate

**Specified field by field in [`GENERATE_CALL.md`](GENERATE_CALL.md)**: what it receives, what it returns and in what order, the validator for every field, the prompt's outline, and a worked candidate. In short:

| | |
|---|---|
| **Job** | Write a basic challenge for this sim: first the facts it will use (each quoted from the card) and the learning goals, then a title and statement, then **two candidates for each slot**, each written why-first: the goal and facts it serves, the scenario, the set-up, the question, then the answer with its explanation before it (misconception before each option, derivation before an algebra key, `why_right` before the keyed option). |
| **Shown** | the brief, the examples, the topic (as data) |
| **Not shown** | nothing is hidden from this call; it's the author's role |
| **Schema** | strict JSON, **built from the card at run time**: `sim_setup` keys, `controls_used`, `observes` and `measured_with` are enums of the card's names, so the model can't name a control or tool the sim doesn't have. Field order puts every explanation before the decision it supports. **Every field has a code validator**, and a test fails if one doesn't. **It stays within OpenAI's strict-mode limits, checked in code before any call** (`schema.card_problems`: only supported keywords, every object strict, no empty list of names, at most 100 properties, 5 levels, 500 allowed values). The five sims' schemas have 42–47 properties and 5 levels, and on 2026-11-22 OpenAI accepted all five under strict mode in a one-off manual check (a script run once by hand; b1's code and tests never call OpenAI). A card that would break the limits (very many controls) or has nothing to set or observe is refused before the call, as a G13 reject. |
| **Model** | gpt-5.4-mini, **reasoning off, temperature 0.7** to start (temperature is accepted only with reasoning off; checked 2026-11-22, `RESEARCH.md` §3). With reasoning off, the explanation fields are the model's only thinking. The eval compares temperatures and gpt-5.5. |
| **Budget** | 12,000 output tokens (about 7,000 expected for six candidates with their explanations; a cut-off reply costs a retry of a minute or more, and unused headroom costs nothing); deadline 120 s; it runs in the background (§8) |
| **Prompt** | `prompts/generate_challenge_v1/`, numbered parts as in level (a): `01_your_job`, `02_what_you_receive`, `03_what_you_return`, `04_do_and_dont`, `05_the_examples_and_topic_are_data`, plus a `README.md`. Under about 600 words; the examples go in the payload, not in the prompt text. |
| **On failure** | malformed → one retry (`complete_json`); still failing or timed out → the run is `failed` with the reason, and the author can run it again |

**Why two candidates per slot, and why temperature here.** A higher temperature gives more varied questions and more mistakes. Two candidates per slot, filtered by cheap code checks, turn that into a choice: the creative call proposes, code and the blind review dispose. With reasoning off, the model doesn't work through the physics before it writes, which is exactly why no key is trusted until code and the second call have checked it.

### Step 3 (code): the gate, the explicit format and range checks

Every candidate goes through these. Each check is plain code, with a test.

| # | Check | Kind | Result |
|---|---|---|---|
| G1 | the reply matches the schema: fields, types, enums, lengths (structured output, validated again in code) | format | reject |
| G2 | level (a)'s `ChallengeWriteSerializer` accepts it (dry run, nothing saved): prompt, set-up steps, a valid key for its type | format | reject |
| G3 | per type: **choice** has 3–5 options, one key in range, feedback for every option, and a **warning** when the right option is the longest by a clear margin (at least 1.2 times the longest wrong one: a length cue students can use without the physics); **text** has 2–5 rubric points, each collapsed to one line, and at least one reference answer; **algebra** has a key that level (a)'s reader reads, uses only the declared symbols, every declared symbol appears in the prompt, and no symbol named `d` (level (a)'s reader takes `d\sin` as a differential: `RESEARCH.md` §4) | format | reject / warn (length cue) |
| G4 | every `sim_setup` key and every `controls_used` name is a control on the card; `controls_used` isn't empty; every control the question sets in `sim_setup` is listed in `controls_used` | range | reject |
| G5 | every numeric set-up value is within the card's `min`–`max`; a control with no range gets "range unknown" | range | reject / warn |
| G6 | a text set-up value is an option named in that control's description or its label ("Planet X" in the Gravity control, "off" in "Sources on or off"), and isn't made only of generic control words ("slider", "menu", "preset", "button"…); a control that takes no numbers gets no number; a whole-number control (`whole_numbers`: its text says whole numbers, or it's set by buttons with no slider, i.e. Number of pendulums and Loops) gets a whole number | range | reject |
| G7 | the set-up steps mention every set-up value (level (a)'s `check_setup`): a value the steps never mention is a scenario a PhET student can't reproduce | range | reject |
| G8 | every `observes` and `measured_with` name is a readout or tool on the card, and `observes` isn't empty | range | reject |
| G9 | a question that needs a number from the sim (`derive_then_measure`) observes something that gives a number | range | reject |
| G10 | every student-visible text the model wrote passes the output guard with level (b)'s policies (length, markup, tone, no "Right" in a wrong option's feedback, no backstage words; an option may be a single word), **and names no tool or control of another sim**: in the prompt or the set-up steps that's a reject ("time it with the stopwatch" on the photoelectric sim), anywhere else a warning. The other sims' terms are level (a)'s `card_terms` minus its list of ordinary physics words (wavelength, frequency, length…), with spacing collapsed and any term found inside this card's own terms dropped. That fixed the false alarm on Faraday: level (a) strips "(B)" from "Magnetic Field (B) arrows" and leaves a double space, so Faraday's own label looked like Charges and Fields' "field arrows" | content | reject / warn |
| G11 | no hidden value in anything a student reads, **including `sim_setup`**, which the student API sends (a numeric gravity of 14.2 would hand out Planet X's); the algebra key doesn't appear in the prompt or the steps; for a sim with no example file, a possibly hidden number is a warning in `sim_setup`, in every student text of the question and in the plan's title, statement and goals. Choice and written keys are covered by the output guard's leak check | content | reject / warn |
| G12 | not a near-copy of an example or of a question already on this sim (normalised text similarity above a threshold the eval sets) | novelty | reject |
| G13 | the challenge as a whole: a title, a statement, 1–4 goals, every slot filled in the requested order; a candidate whose `scenario` starts "Not possible:" is out, with the model's reason | structure | run fails if not / reject |
| G14 | every fact's `quote` is found on the card word for word, **tolerant of typography**: both sides are Unicode-normalised (NFKC), case-folded, with curly quotes and apostrophes, dashes and the minus sign made plain, invisible characters dropped and spacing collapsed; quote marks and punctuation a model adds around a quote are stripped. It must be at least 3 words, start and end on word boundaries, and sit inside one card field | explanation | reject the fact; a candidate that uses it is out |
| G15 | every reference holds, and each decision agrees with its explanation: `goal` and `facts_used` exist; the keyed option is the one option with no misconception; `why_right` names a real fact; each rubric point names a real fact or `seen` (an observation in the sim) | explanation | reject |
| G16 | an algebra key's `derivation` holds line by line (level (a)'s `derivation.py`, 8 random points), its last line equals the key, and **it does some work**: a derivation whose every line only restates the key is rejected; a line that can't be read with the declared symbols (one with an intermediate, like Faraday's ε = Nε₁) counts as work | explanation | reject |
| G17 | **between the chosen questions** (after picking): every learning goal is served by at least one of them. Reported in the run's report (`challenge.between`); it changes nothing in v1 | between | warn |
| G18 | **between the chosen questions**: none is a near-copy of another. Reported in the run's report (`challenge.between`) for the author; no automatic swap in v1 (FUTURE_SCOPE §19) | between | reject (reported) |

**Never a crash: every known failure exits gracefully.** Bad input doesn't have to be handled well, but it must never raise out of the generator. The rules (fix specification from the b1 review, built in b1c):
- **A reply that can't be read** (not an object; a plan field missing, null or of the wrong type, including an id that isn't text) stops at G1 with a reject, and its candidates aren't checked. **A malformed candidate** is rejected alone, and its twin is still checked.
- **A card that can't be used** (no controls, nothing to observe, a list that isn't a list, an entry that isn't an object, a name that isn't plain text, a duplicate name, a label, unit, control, note or reads that isn't text, or a schema over the strict-mode limits) is a G13 reject before anything else, and level (a)'s code is never called with it. A card with odd but harmless values (a missing range, a range in text) still works.
- **A request that can't be used** (no slots, more than five, a slot out of order, an unknown answer type, a topic that isn't text) is a G13 reject in the gate, and an `error` on the brief, so no call is made.
- **The converters accept anything:** a malformed candidate still turns into a question with empty fields, because pass A and the report still read a rejected candidate (the pick no longer keeps one: empty slots replaced D5 in b2).
- **A last-resort net:** if something unexpected still raises inside a public entry point (`check_reply`, `check_plan`, `check_candidate`, `check_between`, `card_problems`, `build_brief`, `check_inputs`), it's logged with its traceback and turned into a result with the code `INTERNAL`: a reject for a candidate, the plan or the reply, a warning between questions, a G13 reject for a card, an error on the brief. **The net is off while tests run**, so a bug still fails its test loudly, and one test proves known-good input never reaches it.
- **A permanent crash test** (`tests_never_crash.py`) breaks every field of a reply in 16 ways (null, empty, wrong types, huge numbers, NaN, deleting it), plus the card and request variants above, and asserts that nothing raises and every result has the right shape.
- **The runner (b5)** wraps a whole run the same way, so a database error marks the run failed with a reason instead of leaving it "running".

**What these checks don't cover in LaTeX.** I haven't been thorough with LaTeX, and only the routine cases are handled. G11 catches an algebra key in the prompt only when it's written as the same LaTeX (not `ε = NΦ/t`); G3's "every declared symbol appears in the prompt" is fooled by one-letter symbols like `a` (the English word) or `m` (a unit); and G16 can't tell a correct derivation from a wrong key that the model wrote a matching, non-trivial derivation for (that's the blind evaluator's job). FUTURE_SCOPE §16.

Plus one moderation request per run, over all the text the model wrote (fail closed, as in level (a): if moderation can't run, the run is marked and the author is told).

**Reject** means the candidate is out; the other candidate for that slot may still pass. **Warn** means it stays, and the warning goes to the author in the report. Every result, with its reason, is stored in the run.

### Step 4 (call 2): the evaluator, in two passes

**Specified field by field in [`EVALUATE_CALL.md`](EVALUATE_CALL.md); thresholds and definitions in [`DECISIONS.md`](DECISIONS.md). Built in b2.** In short:
- **Pass A, solve blind** (`generator/solve.py`, prompt `solve_blind_v1`): one call answers every candidate that passed the gate, as a strong student would, from the card alone. It never sees a key, feedback, misconception, rubric, reference, derivation or the generator's facts (a test proves it for every example); options arrive shuffled by a recorded permutation. It also reports `one_answer`, `doable` and `clear`, each with a reason before its yes/no. Code compares its answer with the key: choice through the permutation, algebra with level (a)'s `read` and `equivalent` (never `grade()`, which can call an LLM), written `in_substance` (pass B judges it).
- **Pass B, audit with the answer** (`generator/audit.py`, prompt `audit_challenge_v1`): one call grades every slot's leader, part by part (`answer`, `sim_can_show_it`, `sim_needed`, `question`, `value`, and for choice every option, its feedback and the options as a set), plus the challenge (`builds`, `fits_the_sim`, `goals_covered`, flagged pairs). Each part is checks, then reason, then a 1–10 grade, confidence and a one-line fix. The generator's reasoning arrives as claims to check, never as evidence.
- **Code decides** (`generator/verdict.py`): each grade is kept inside the band its checks allow; a "no" counts only with a quote code finds in the question, the challenge or the card; the answer is capped by the comparison and pass B's resolution; the overall is the lowest core part; under 2.5 the question is dropped. Pass B's texts go through the output guard.
- **Fails closed:** if either pass fails, the questions it covered are "not evaluated", never Strong. If pass A fails, pass B isn't called.

### Step 5 (code): pick, then store

**Built in b2 (`generator/evaluate.py`, `report.py`).** Per slot, the candidates that passed the gate are ranked: pass A agreed with the key, then more of pass A's three reports "yes", then fewer gate warnings, then candidate order. Pass B audits every slot's leader in one call. A dropped leader's twin is audited in one more call (all such twins together, with the challenge re-graded for the new set), so a run makes at most one pass A and two pass B calls. **A slot whose candidates were all rejected or dropped stays empty, with the reasons: nothing broken reaches the author's form. This replaces D5.** The challenge is dropped when its grade is under 2.5, more than half its slots are empty, or no question is left; the author can generate again. A hidden value or a broken text in the plan (title, statement, goals: a G10 or G11 reject) stops the run before the evaluator, with no model call. The report (`EVALUATE_CALL.md` §7) is the "how I checked" the README asks for, per challenge; its `slots_passed` count is the "how many passed" number, and `evaluate.author_payload(run)` turns a kept challenge into the editor's form. `generator/tests_feature.py` runs the whole pipeline end to end with fake model replies (24 cases).

### Step 6 (author): review in the level (a) editor, then Save

- **As built (b6):** **Generate with AI** on the author list asks for a sim and a topic, waits for the endpoint (about a minute), then opens `/author/new` with the generated challenge in router state, under a one-line note saying how many questions passed. **As designed, once runs are stored (b3):** the author list shows the run, and **Open in the editor** goes to `/author/new?generated=<run id>`. Either way the editor loads the chosen questions with the same converter it uses for an existing challenge (`fromAuthorChallenge`; the questions have no ids, so Save creates a new challenge). Nothing is saved yet: **a generated challenge is not a `Challenge` until the author presses Save, so no student page can show it.**
- Next to the form, a read-only **"What was checked"** panel (designed, not built: today a one-line note): per question, the checks it passed, its warnings, the blind answer against the key, and pass B's parts with their grades, checks (each "no" with its quoted words highlighted), reasons and one-line fixes; a dropped question or an empty slot shows why.
- The live simulation and the sim card are already next to the form in the editor (level (a)), so the author can try each set-up before publishing. This is the one check that sees the real sim.
- **Save is level (a)'s Save**, unchanged: validation, warnings, the metadata calls, status `ready`. After Save, the page would tell the stored run which challenge it became (`POST …/generations/<id>/saved/`, with b3), so the eval can measure how much the author changed.

**Why not a `draft` status on `Challenge`.** It would change level (a)'s model and every student view (each would have to filter drafts). An unsaved, prefilled editor gives "the author reviews before students see it" with no change to level (a) at all. The cost: an author can't save half-reviewed work as a hidden draft; the run keeps the generated version, so they can reopen it. A real draft status is FUTURE_SCOPE §6.

---

## 4. Hints: not a separate step

**Decision: the generator writes the hints in its one call, as ordinary author fields; there's no separate hint call.**
- The examples already carry feedback for every option and a rubric for every written question, so the model writes them in the same style, in the same call, at no extra cost.
- They're author fields: the author reads and edits them in the editor before Save, and code checks them first (G3: every option has feedback; G10: a wrong option's feedback doesn't confirm it or name the right option; G11: no leaked key).
- After Save, level (a)'s metadata adds its AI suggestions as it does for any challenge; a level (b) hint step would duplicate it.
- One call less, and one eval less.

A hint ladder (hints that get more specific on later tries) is FUTURE_SCOPE §10.

---

## 5. How "every answer is correct" is checked

| Answer type | Check 1 (code, the gate) | Check 2 (independent: pass A, blind) | Check 3 (pass B, with the key) | Check 4 |
|---|---|---|---|---|
| choice | one key, in range, feedback per option, no length cue (G3); the keyed option is the one with no misconception (G15) | pass A's pick, mapped back through the shuffle, must equal the key | `answer` part: the key follows from the card and holds for the real set-up; every option typed (an `also_correct` option breaks it) | the author |
| algebra | the key reads with the declared symbols (G3), ends a derivation that holds and does some work (G16) | pass A's expression must be equivalent (level (a)'s `read` + `equivalent`) | `answer` part, as above | the author |
| written | 2–5 rubric points, references present (G3) | pass A writes its own answer | `answer` part: the references are correct, and the blind answer says the same in substance | the author |

A disagreement code confirmed caps the answer: pass B siding with the key caps it at 6 ("check the key"); siding with the blind answer, neither, or both being defensible caps it at 2, which drops the question. Honest limit: a key that the generator and both passes get wrong the same way still passes; and a written question's drop rests on pass B's judgement alone (the report says so).

## 6. How "the simulation can show every scenario" is checked

PhET simulations are black boxes (the page can't read or set them), so code checks against the sim card, never against the running sim:
- every control, readout and tool named exists (G4, G8; the schema already prevents others);
- every set-up value is reachable: in range (G5), or one of the options the control describes (G6), and never a number on a control with no numbers (G6);
- every set-up value is in the written steps a student follows (G7);
- every number a question needs can be read from something that shows numbers (G9);
- pass A, blind, reports whether a student could do every step and see what's needed (`doable`, with the blocked step quoted), and pass B grades `sim_can_show_it` (steps doable, effect visible and big enough, steps not over-directive) and `sim_needed`;
- the author tries it in the live sim next to the editor before Save.

Known gap: a card that's wrong or incomplete passes. Controls without a range are warned, not passed silently.

---

## 7. Data

A new table, `GenerationRun`:

| Field | Holds |
|---|---|
| `simulation` | the sim |
| `status` | `queued → running → done`, or `failed` |
| `request` | topic, number of questions, mix |
| `seed`, `examples` | which example activities went in |
| `candidates` | both candidates per slot, each with its gate results and its review |
| `chosen` | the questions that open in the editor, in the author API's shape |
| `report` | counts per check, warnings, what failed and why |
| `error` | a short reason when `failed` |
| `challenge` | set after the author saves (nullable) |
| timestamps | for latency |

`LLMCall` gains a nullable link to the run (§0). Nothing about `Challenge`, `Question` or `Attempt` changes.

## 8. API and background work

**As built (b4):** `POST /api/author/generate/` with `{"simulation": id, "topic": optional}`. It runs the whole pipeline **synchronously** (about a minute: brief, call 1, gate, pass A, pick, pass B, twins, report) and returns `{ok, error, payload, summary, report, seed}`: the unsaved challenge in the author API's shape, the "x of y passed" summary and the full report. Nothing is saved. A failure at any stage comes back as `ok: false` with a reason, never a 500. Author permissions and throttling as level (a)'s author API. Every call is logged in `LLMCall`, not yet linked to a run.

**As designed, next (b3, b5):**
- `POST /api/author/generations/` → validates the inputs, creates a `queued` run, starts it in a background thread (the starter's `start_generation` idea), returns its id. The author isn't held on one long request.
- `GET /api/author/generations/<id>/` → status, then the chosen questions and the report. The Generate page polls every 3 seconds, like the student page does for a generating challenge.
- `POST /api/author/generations/<id>/saved/` → links the run to the challenge the author saved.
- A run still `running` after 5 minutes is marked `failed` on the next read (a thread dies with the server).

## 9. Code layout

```
backend/challenges/generator/
  bank.py, brief.py     the example bank; card → controls (ranges, options, whole numbers), observables; the brief   (built, b1)
  schema.py             call 1's reply schema from the card; strict-mode limits                                     (built, b1)
  convert.py            example ↔ reply shape ↔ author API payload, total on bad input                              (built, b1/b1c)
  gate.py, folding.py   G1–G18; quote tolerance                                                                     (built, b1–b1d)
  policies.py           output-guard policies for generated and evaluator text                                      (built)
  validate.py, coverage.py  one check per schema field, for call 1 and both evaluator passes                        (built)
  safety.py             the never-crash net                                                                          (built, b1c)
  criteria.py           the evaluator's criteria, option types, bands, quote verification                           (built, b2)
  solve.py, audit.py    pass A and pass B                                                                            (built, b2)
  verdict.py            grades → caps, overall, drops                                                               (built, b2)
  evaluate.py, report.py  the pick, the run, the report                                                             (built, b2)
  fakes.py, exampleruns.py, harness.py  test helpers (fake clients, example runs)                                   (built)
  examples/             the example bank
  generate.py, views.py, urls.py        call 1 and the synchronous POST /api/author/generate/                       (built, b4)
  runner.py                             the background run                                                           (next)
backend/challenges/management/commands/evaluate_examples.py   passes A and B over the 5 examples (built; not yet run for real)
backend/challenges/prompts/generate_challenge_v1/, solve_blind_v1/, audit_challenge_v1/   draft 1, each run for real
frontend/src/pages/AuthorList.jsx (Generate with AI), AddChallenge.jsx (the generated start), authoring/generated.js   (built, b6)
frontend/src/components/author/GenerationReport.jsx (the full report panel)                                   (next)
```

Tests fake the client: no unit test reaches OpenAI.

## 10. The eval: `manage.py evaluate generate_challenge`

**Cases.** Each of the 5 sims with two requests (no topic; one topic from the case file) = 10 runs, 30 chosen questions from 60 candidates. Plus 5 **cold-start** runs, one per sim, with that sim's own examples left out, to test "any sim with a card".

**Per question, automatic: passed = every reject-level gate check passed, and the evaluator kept it (§3 step 4: not dropped, and evaluated); the report also says how many were Strong.** The headline the README asks for: **"x of 30 generated questions passed every check"**, with a breakdown by check and by sim, and how many challenges had every question pass.

**Seeded defects (no API call, every run).** Each of the 15 examples, broken on purpose in one known way: a wrong key, a value out of range, an option the control doesn't have, a tool the sim doesn't have, a number asked of a readout with no numbers, a hidden value in the prompt, an undeclared symbol in the key, a symbol named `d`, a near-copy; and for call 1's explanation fields, a fact quote that isn't in the card, a misconception on the keyed option, a derivation that doesn't reach the key. **Every broken one must be rejected, and every original must pass.** This measures the checker itself, for free.

**My labels.** For one run, I mark each of the 30 questions pass or fail with one line of why. Agreement between the automatic verdict and mine is the real test of the checks; the number that matters most is **questions the checks passed that I say are wrong** (false accepts).

**Comparisons**, each a run with notes saying what changed:
- **temperature** 0.3 / 0.7 / 1.0 for call 1: pass rate against novelty (similarity to the examples) and variety (how many different controls and topics). This is how the temperature gets chosen;
- **reasoning low, no temperature** for call 1 (the setting every level (a) stage uses) against reasoning off at 0.7: agreement of the keys with pass A's blind answers, pass rate, novelty and time. Reasoning off was chosen to allow a temperature; call 1 also writes the keys, so the eval decides between them;
- gpt-5.4-mini against gpt-5.5 as the generator, and as the reviewer.

**The bar is set before the first run** (decision D6), as I did for level (a)'s evals.

Later: how much the author changed (the generated version against the saved one).

## 11. Cost and time (estimates, to be measured by the eval)

| Call | Input | Output | gpt-5.4-mini | Time |
|---|---|---|---|---|
| 1 generate | ~5,000 tokens (card, examples, request) | ~7,000 (with explanations) | about 3.5 cents | 40–70 s |
| 2 review | ~4,000 | ~2,000 | about 1 cent | 10–20 s |
| moderation | – | – | free | < 1 s |

About 5 cents and one to one and a half minutes per challenge on mini; about 7× the cost with gpt-5.5. The explanation fields roughly double call 1's output; that's the price of "explain, then decide", and the eval can measure whether it pays. Prices from `LLM_PRICES_PER_1M` in level (a)'s settings.

---

## 12. Build steps (one commit each, on `level-b`)

| Step | What | Reaches OpenAI? | Status |
|---|---|---|---|
| b1 | Pure code: the brief, call 1's reply schema, the converters, the gate G1–G18, the validator table, the seeded-defect tests | no | built (`726a467`, `a1b2c09`) |
| b1c | Every known failure exits gracefully; quote tolerance; the permanent crash test | no | built (`2f47e2d`) |
| b1d | The gate tightened (Prompt 1: G4, G6, G7, G8, G10, G11, G16, the length cue, the Wave example) | no | built (`ed60d71`…`107ad8e`) |
| b2 | The evaluator: pass A, pass B, verdict, the pick, the report, coverage, the golden regression; `manage.py evaluate_examples`; then an end-to-end review's fix round (b2f) and the feature tests; then b2g, no drop without evidence and `fits_the_sim` core (DECISIONS D.2) | faked in tests | built (`2a117c2`, `f5a3bae`…`4b0e463`, `6a66ef1`…`c9b7e34`, `299f272`) |
| b3 | `GenerationRun`, the `LLMCall` link, migration | no | next |
| b4 | Call 1 wired: `generate.py` and a synchronous `POST /api/author/generate/` (brief → call 1 → gate → evaluator → the editor's form) | faked in tests; run once for real | built (`15e9f5d`) |
| b5 | Runner and API; the runner wraps the whole run, so any error (including the database) marks it failed with a reason | faked in tests | next |
| b6 | Frontend: a Generate with AI button and dialog on the author list; the result opens unsaved in the editor with a one-line summary (router state, not `?generated=`); the full report panel is next | no | built, basic (`dcbe61a`) |
| b7 | The eval, first real runs | yes, small | next |
| b8 | Docs updated with the results | no | next |

## 13. Where this design came from

My first notes reused level (a)'s Save-time metadata as the key check and added a draft status to `Challenge`. I changed both to keep level (b) separate from level (a): the key check is level (b)'s own blind call, and review happens in the unsaved editor. Using level (a)'s metadata as a second check is in FUTURE_SCOPE §2.

## 14. Open decisions

| # | Decision | Proposal |
|---|---|---|
| D1 | The question mix and patterns | predict (choice) → explain (written) → derive (algebra), as in every example; numeric stays frozen |
| D2 | Temperature and model for call 1 | gpt-5.4-mini, reasoning off, 0.7, compared in the eval with reasoning low and no temperature (the setting every level (a) stage uses), since call 1 also writes the keys; the eval decides |
| D3 | Reviewer model | gpt-5.4-mini at low effort; compare gpt-5.5 |
| D4 | Candidates per slot | 2 |
| D5 | A slot where no candidate passes | **replaced (b2):** the slot stays empty with the reasons; nothing broken reaches the author's form. Was: keep the better one, marked "needs attention", rather than leaving the slot empty |
| D6 | The eval's bar, set before the first run | e.g. at least 24 of 30 questions pass, every seeded defect caught, every example passes, and no false accepts in my labels |
| D7 | The novelty threshold (G12) | set from the examples: no two examples are that similar |
| D8 | The topic input | free text, screened; a list of each sim's topics from the example metadata as suggestions |
