# The example bank

One basic activity per simulation: a short challenge with three questions (a prediction, a written explanation, an algebra derivation). These are the few-shot examples the generator learns from (`../DESIGN.md` §2), the gold cases for the seeded-defect eval (`../DESIGN.md` §10), and the first thing I wrote for level (b), because everything else depends on them.

## Status

| File | Simulation | Source | Checked by level (a)'s code | Tried in the live sim |
|---|---|---|---|---|
| [`pendulum-lab-energy.json`](../../backend/challenges/generator/examples/pendulum-lab-energy.json) | Pendulum Lab: Energy | my level (a) challenge 27, "Gravity on Planet X", unchanged | yes | yes (level (a)) |
| [`photoelectric-effect.json`](../../backend/challenges/generator/examples/photoelectric-effect.json) | Photoelectric Effect: Experiment | my level (a) challenge 24, "What Frees an Electron?", unchanged | yes | yes (level (a)) |
| [`faradays-pickup-coil.json`](../../backend/challenges/generator/examples/faradays-pickup-coil.json) | Faraday's Electromagnetic Lab: Pickup Coil | new, drafted with Claude | yes | **not yet** |
| [`wave-interference.json`](../../backend/challenges/generator/examples/wave-interference.json) | Wave Interference: Interference | new, drafted with Claude | yes | **not yet** |
| [`charges-and-fields.json`](../../backend/challenges/generator/examples/charges-and-fields.json) | Charges and Fields | new, drafted with Claude | yes | **not yet** |

**"Checked by level (a)'s code"** means each challenge passes `ChallengeWriteSerializer` with no errors and `check_challenge()` with no warnings, and each algebra key is graded correct against itself by level (a)'s grader. It was run on 2026-11-22 against the live database's sim cards, with nothing saved and every LLM call blocked. The six problems it found in the new drafts, and their fixes, are in `../RESEARCH.md` §4.

**Before the new ones are used as examples**, I'll try each set-up in the live sim, check that what each question claims is what the sim shows (for example, that 3 loops is reachable in the Faraday sim, whose card gives no range for Loops, and that the E-field sensor really reads about 9 V/m at 1 m from a +1 nC charge), and reword anything that doesn't sound like me.

## The 15 questions

| Simulation | # | Pattern | Answer type | Topic | Set-up values | Observes | Key |
|---|---|---|---|---|---|---|---|
| Pendulum Lab: Energy | 1 | predict | choice | what sets a pendulum's period | length=0.25, gravity=Earth, friction=None, release_angle=10 | period_trace | option 2 of 4 |
| | 2 | observe_explain | text | mass doesn't change the period | mass=0.5, length=0.7, gravity=Earth, friction=None, release_angle=10 | period_trace | 4 rubric points, 2 references |
| | 3 | derive_then_measure | algebra | measuring g with a pendulum | length=0.5, gravity=Planet X, friction=None, release_angle=10 | period_trace | `\frac{4\pi^2 L}{T^2}` |
| Photoelectric Effect: Experiment | 1 | predict | choice | threshold frequency | target=Sodium, voltage=0, intensity=0, wavelength=650 | current | option 3 of 4 |
| | 2 | observe_explain | text | colour versus brightness | target=Sodium, voltage=0, intensity=10, wavelength=450 | current, electrons | 4 rubric points, 2 references |
| | 3 | derive_then_measure | algebra | stopping voltage | target=Sodium, intensity=100, wavelength=400 | current, battery_voltage | `\frac{hf-\phi}{e}` |
| Faraday's Electromagnetic Lab: Pickup Coil | 1 | predict | choice | a still magnet induces nothing | indicator=light bulb, magnet_strength=100, loops=3 | bulb_brightness | option 3 of 4 |
| | 2 | observe_explain | text | faster motion, bigger emf | indicator=voltmeter, magnet_strength=75, loops=2 | voltmeter | 3 rubric points, 2 references |
| | 3 | derive | algebra | Faraday's law for N loops | indicator=light bulb, magnet_strength=100, loops=1 | bulb_brightness | `\frac{N\Phi}{t}` |
| Wave Interference: Interference | 1 | predict | choice | frequency and the number of nodal lines | wave_type=water, separation=3 | pattern | option 1 of 4 |
| | 2 | observe_explain | text | why nodal lines exist | wave_type=water, separation=3 | pattern | 4 rubric points, 2 references |
| | 3 | derive_then_measure | algebra | wavelength from the reinforcement lines | wave_type=water, separation=4 | pattern, tape_measure | `\frac{s\sin\theta}{n}` |
| Charges and Fields | 1 | predict | choice | inverse-square field | charges=1 | sensor, grid | option 4 of 4 |
| | 2 | observe_explain | text | field between opposite charges | (steps only) | field_arrows, sensor | 4 rubric points, 2 references |
| | 3 | derive_then_measure | algebra | a charge from a field reading | charges=1 | sensor, tape_measure | `\frac{Er^2}{k}` |

The correct option sits in a different position in each sim (2, 3, 3, 1, 4), so the examples don't teach the model that the answer is always in the same place. The right option is never the longest by a clear margin (G3's length cue): Wave Interference's was shortened on 2026-11-23 to "More nodal lines, because a higher frequency gives a shorter wavelength.", with the rest of the reason left in its feedback. Wave Interference's first two goals were merged, so every goal of every example is served by a question (G17).

## The format

Each file is one example activity:

```json
{
  "simulation": {"id": 2, "title": "Faraday's Electromagnetic Lab: Pickup Coil"},
  "source": "where it came from",
  "hidden_values": [{"name": "Planet X gravity", "value": 14.2, "unit": "m/s^2"}],
  "challenge": {
    "title": "…", "statement": "…", "learning_goals": ["…"],
    "questions": [ { "…the author API's question fields…", "meta": { "…" } } ]
  }
}
```

- **`challenge`** is exactly the level (a) author API's payload (`POST /api/author/challenges/`), so level (a)'s serializer can check it, and the generator is asked to return the same shape. Each question has `kind`, `answer_type`, `prompt`, `setup_instructions`, `sim_setup`, `measured_with`, `answer`, `choices`, `choice_feedback`, `rubric` and `symbols`. A text question's `answer` is a list of reference answers; its `rubric` is one point per line.
- **`meta`** is not part of the API payload; it's stripped before any check. It's the description that makes an example findable and a generated question checkable:

| Field | Meaning | Checked by code against |
|---|---|---|
| `pattern` | `predict`, `observe_explain`, `derive`, `derive_then_measure` (later: `find_hidden_value`) | a fixed list |
| `topic` | a few words: what the question is about | – |
| `concepts` | the physics ideas it uses | – |
| `controls_used` | every control the student sets or changes, including ones only described in the steps | the card's parameter names |
| `observes` | the readouts and tools the student looks at | the card's readout and tool names |
| `misconceptions` | for a choice question, one per wrong option, in option order (skipping the right one) | – |
| `difficulty` | `basic` for every example so far | a fixed list |
| `source` | where the question came from | – |
| `note` | anything unusual (e.g. why the wave question uses `s`) | – |

- **No ranges are stored.** Code reads every range and option from the sim card each time, so a changed card can't leave a stale example behind.
- **`hidden_values`** lists values the card keeps from students. The leak check uses them.
- **`facts`** (top level) and **`why`** (per question) are the explanation fields call 1 must also return (`../GENERATE_CALL.md` §4), so the examples show the reply's why-first shape:
  - `facts[]`: `{id, quote, fact}`; each `quote` is copied from the card's `physics_model` or `description` and is found there word for word;
  - `why.goal` (1-based learning goal), `why.facts_used`, `why.scenario` (why this set-up shows the idea);
  - choice: `why.why_right`; text: `why.point_facts`, one per rubric line, each a fact id or `seen`; algebra: `why.derivation` (LaTeX lines that hold, checked by level (a)'s `steps_hold`) and `why.unknown`.
  Code converts an example into the reply's shape (options from `choices`, `choice_feedback` and `meta.misconceptions`, with an empty misconception for the right option).

## How they're used

- **Few-shot, picked by code** from a recorded seed: the sim's own activity plus one other sim's (`../DESIGN.md` §2). A sim with no file of its own gets two other sims' activities.
- **They go in the call's payload as data, not in the prompt text**, so a prompt version doesn't change when the bank does.
- **Novelty:** a generated question that's too close to an example is rejected (`../DESIGN.md` G12).
- **Seeded defects:** each example, broken on purpose in one known way, must be rejected by the gate; each unbroken example must pass.

## Adding a simulation

Write one activity in this format, run it through the same checks, try it in the sim, and drop the file in [`backend/challenges/generator/examples/`](../../backend/challenges/generator/examples/). No code changes: the generator also works for a sim with no file, using other sims' examples.

## Known issues found by the checks (not fixed yet)

- **Faraday, question 1 (predict):** level (a)'s AI check on Save (2026-11-23) said the set-up has the student drag the magnet in and let go, while the prompt asks about the magnet sitting still, so the moment to watch should be stated more clearly.
- **Faraday, question 2 (explain):** in the real evaluator run, the blind pass said the question could have two answers, because which way the needle swings depends on how the meter is wired. The rubric never asks for a direction, so I think the question is fine, but the wording could say "how far" rather than leave direction open.
- The 9 new examples (Faraday, Wave Interference, Charges and Fields) still haven't been tried in the live sims by me.

