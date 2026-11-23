# Level (b): assumptions and known limits

Where the task left a choice open, what I assumed, and the limits I know of. Level (a)'s own assumptions are in the root `ASSUMPTIONS.md` and still hold for everything level (a) does.

## Scope

- **Level (b) is separate from level (a).** Level (a) is frozen on `submission-manav`. Level (b) builds on the same code on its own branch, reads level (a)'s code as a library, and changes none of its behaviour; the few additive touch points are in `DESIGN.md` §0.
- **Usable in a basic form:** Generate with AI on the author list runs call 1, the gate and the evaluator synchronously (about a minute) and opens the result unsaved in the editor. It has been run for real once; there's no eval over many generations yet (FUTURE_SCOPE §0).
- **Built so far: the generator's pure-code core** (the brief, the reply schema, the converters, the gate G1–G18, the crash-proofing and the example bank), all tested with no model call. The model calls, the pick, the editor hand-off and the eval are next. **Level (c) isn't attempted:** aiPlato's README calls it a stretch, and a solid level (a) and (b) come first.
- **No problem PDFs in this version.** The author can give a topic. The three sample PDFs (a block on an incline, a block sliding down an incline, vector addition) match none of the five PhET sims, so there is nothing to test PDF-guided generation on until level (c) adds sims for them.
- **Question types: multiple choice, written and algebra.** Numeric stays frozen, as in level (a). A question that uses a measurement is written the level (a) way: the student derives the formula, then uses it with their own measurement (like "Gravity on Planet X").
- **Basic level.** Every example is an introductory activity (late high school or first-year college), so generated challenges are too. A level picker waits until there are examples at other levels.

## The examples

- **Each simulation has one example activity of three questions** (a prediction, a written explanation, an algebra derivation). With a larger bank I would pick the best few per sim; with three per sim, all of them are used.
- **Pendulum and Photoelectric use my level (a) challenges, unchanged.** Faraday, Wave Interference and Charges and Fields are new, drafted for this branch with Claude. All 15 pass level (a)'s checks. I still need to try the 9 new ones in the live sims before they're used as examples.
- **An example's metadata is written once, by hand**, not extracted by a model on every run. Ranges are never stored in it: code reads them from the sim card each time.

## The sim card is the ground truth

- **Physics:** the card's `physics_model` is the only physics source the checks trust. Generated keys are checked against it by a blind second call and by code, not against outside sources.
- **"The simulation can show every scenario" is checked against the card, not the running sim.** PhET sims are black boxes: the page can't read or set them. So code checks that every control, readout and tool named is on the card, every value is in range or is an option the control describes, and every number a question needs comes from something that shows numbers. The author then tries the set-ups in the live sim that sits next to the editor. A card that's wrong or incomplete would pass the code checks.
- **Menu options are read from the control's own description.** A text value counts as valid if it appears word for word in that control's `control` text ("Planet X" in "preset menu (Earth, Moon, Jupiter, Planet X, Custom)"). This needs no change to the cards, and it works for any sim whose card lists its options.
- **Controls without a range** (release angle, loops, the charges) can't be range-checked; a value there gets a warning, not a silent pass.
- **Hidden values** (Planet X's gravity, the Mystery metal's work function) are listed per sim in its example file. For a sim without an example file, any number in `physics_model` that isn't shown elsewhere on the card is treated as possibly hidden and gets a warning in student text.

## The author

- **"Before students see it" means until the author presses Save.** A generated challenge is stored as a generation run, not a `Challenge`, so no student page can return it. It opens in the level (a) editor, unsaved; Save is level (a)'s Save. An author who leaves without saving can reopen the generated version from the run.
- **The author is the last check.** The design shows them what was checked and every "no" the evaluator found, with its quote, but it doesn't replace their judgement, and they can change anything.
- **The topic is untrusted text:** at most 200 characters, screened for injection, and sent to the model as data, never as instructions. The layers of injection protection are in `DESIGN.md` §0c.
- **Each sim has only a few questions, for now.** So call 1 is sent the prompts of every question already on the sim, to avoid repeating them, and code compares each candidate with all of them (G12). With many questions per sim this wouldn't scale; a backend check before the call is future scope (`FUTURE_SCOPE.md` §14).

## The model calls

- **Several LLM calls per generated challenge are fine.** I checked this with Sailesh. Generation is author-time work, done once per challenge, not per student answer, so a few calls and a minute or so of waiting are acceptable. The design still keeps it to two: a creative one that writes two candidates per question, and a careful, blind one that answers them without the keys. A repair call for a failed question is future scope.
- **Explaining makes the model more careful, but an explanation isn't proof.** Call 1 writes the facts it uses and every reason before its decision, because a model that must explain its choice makes fewer mistakes. A model's explanation can also sound right without being why it answered, so code checks the parts it can (quotes from the card, derivations, reason and decision agreeing). The rest goes to the evaluate call and the author.
- **Temperature needs reasoning off.** gpt-5.4-mini rejects `temperature` at reasoning effort `low` and accepts it at `none` (checked with tiny calls on 2026-11-22; gpt-5.5 and gpt-4.1-mini accept it too). So the creative call runs with reasoning off, and the careful one with reasoning on and no temperature.
- **One provider.** The reviewer is a separate, blind call, possibly on a different model, but from the same provider as the generator, so their mistakes may be more alike than two vendors' would be.
- **Level (a)'s metadata on Save is not one of level (b)'s checks.** It still runs when the author saves a generated challenge, as for any challenge.

## Scale, language and LaTeX

- **Small scale.** I don't expect many questions per sim, so I've left scalability alone on purpose: every existing title and question on a sim goes to the model, and the repeat check compares with all of them (FUTURE_SCOPE §14).
- **English only.** Questions, topics and answers are in English. The repeat check (G12, G18) compares English words; text in other scripts isn't supported.
- **LaTeX isn't covered thoroughly.** The algebra checks catch the common cases, not every way LaTeX can be written: an algebra key written into a prompt in another form (`ε = NΦ/t` rather than the key's LaTeX), one-letter symbols that are also English words or units, and a wrong key with a matching derivation all pass the code checks. Details in `DESIGN.md` §3 step 3; future scope §16.

## Known limits

- **A wrong key that both calls agree on passes.** Choice and algebra keys are compared with an independent blind answer, but two calls can share a mistake. Written answers have no automatic key check: the blind answer is shown to the author next to the references.
- **The symbol `d`.** Level (a)'s LaTeX reader takes `d` followed by a command (`d\sin\theta`) as a differential, so a student's natural answer would be read as a symbol "dsin". I found this while checking the examples. Level (a) is frozen, so level (b) avoids it: the gate rejects algebra keys that use `d`, and the wave example calls the separation `s`.
- **Similarity to the examples is measured on the text.** A question that copies an example's idea in new words passes the novelty check; the review and the author catch that.
- **Generation runs in a background thread.** A server restart loses a running generation; it's marked failed after 5 minutes, and the author starts it again.
- **Quotes must be real quotes.** A fact's quote must be at least 3 words (one or two words match almost anywhere on a card and prove nothing), start and end on whole words, and come from one card field. Typography doesn't matter: curly or straight quotes, dashes, the minus sign, odd spaces and punctuation around the quote are all tolerated.
- **Smaller gaps the b1 review found, left as they are** (none is a crash; every crash exits gracefully, `DESIGN.md` §3 step 3):
  - the copy check (G12) compares whole prompts, so an example's first sentence plus a new one, or the same sentences reordered, can pass;
  - a slot's two versions aren't compared with each other, and challenge titles aren't compared with existing ones (only sent to the model to avoid);
  - a control with only a minimum or only a maximum on its card is treated as having no range (a warning, not a reject);
  - G6 accepts any word of the control's description or label ("Planet" for "Planet X"), as long as it isn't a generic control word;
  - the right option standing out by its length is a warning only; preferring a slot's other version without it waits for the pick step (b4).
- **One expected warning on the examples:** the Pendulum statement's "its gravity sensor is broken" names "sensor", another sim's tool, so G10 warns. It's honest story text in my level (a) challenge, and a warning (not a reject) is the right outcome.
- **A level (a) limit level (b) works around:** level (a)'s output guard reads every sim card in the database, so one badly typed card saved by an admin could make it fail for other sims. Level (a) is frozen; in level (b) the safety net turns that into a clean `INTERNAL` reject.
- **The evaluator is the same provider, and for now the same model, as the generator** (gpt-5.4-mini). Pass A is blind and pass B sees the generator's reasoning only as claims, but the two may still share blind spots. Comparing gpt-5.5 as the evaluator is part of the eval.
- **Grades aren't calibrated yet.** The 1–10 grades are anchored by checklists and bands, not yet checked against a teacher's grades on the same questions.
- **Written questions are checked in substance only** in v1: pass B judges whether the references are correct and whether the blind answer says the same thing. There's no per-point rubric grading, and a written question's drop rests on pass B's judgement alone.
- **The evaluator's own rules** (`EVALUATE_CALL.md` §12): a "no" counts only with a quote code finds (at least 3 characters, whole words, inside one text); a flagged pair caps the challenge only with a verified quote; every field both passes return has a code check or a named reason.
- **The prompts are first drafts:** `generate_challenge_v1` (700 words, run for real once), `solve_blind_v1` (467 words) and `audit_challenge_v1` (1,161 words, over its target of about 900, because it quotes the definitions word for word). The two evaluator prompts ran for real on 2026-11-23 (`README.md`, "The real runs"); I didn't have time to iterate on any of them (FUTURE_SCOPE §17).
- **What the first working run showed** (run 3, `README.md`): the evaluator kept all 15 example questions; its 5 Reviews came from the model leaving out or misplacing required checks, which code counts as "unsure" on purpose, not from a flaw it found. The model also grades high (mostly 9–10). Both are reasons the grades aren't calibrated yet, and why a teacher's labels on real generated questions come before trusting a Strong.

