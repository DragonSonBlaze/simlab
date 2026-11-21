# SimLab Backend

Django + Django REST Framework + Postgres. See the [root README](../README.md) for setup and the task.

## What is already here

- A **simulation library**: five PhET simulations, each cut down to one experiment. Each has a sim card (below). Simulations you generate (level c) are added to the same table with `kind` `generated`.
- **A placeholder challenge**, "Challenge title", on the pendulum simulation. Its text only names each part (problem statement, learning goal, set-up steps, question) to show where it appears on the challenge page. It loads automatically into an empty database from `challenges/fixtures/examples.json` (`python manage.py seed_examples` loads it again).
- The student API: challenge list and detail, saving answers, logging simulation interactions.

## Your files

| File | State | What goes there |
|---|---|---|
| `challenges/add_challenge_views.py` | Empty | API endpoint(s) for adding a challenge. Register them in `challenges/urls.py`. |
| `challenges/grading.py` | Stub | `grade(question, response)`: evaluate a student's answer. The attempts endpoint saves what it returns: a dict with any of `is_correct`, `score` and `feedback`. Until you implement it, answers are saved ungraded. |
| `challenges/llm.py` | Stub | `complete_json(stage, instructions, payload, challenge=None)`: call the LLM and return its JSON. Record each call in `LLMCall`. |
| `challenges/generation.py` | Stub | `start_generation(challenge_id)`: start generation without blocking the request. `run_generation(challenge_id)`: run the whole pipeline and set `Challenge.status`. `author_challenge(challenge, source_text)`: produce the challenge content and questions. `save_challenge(challenge, authored)`: write them to the tables. |
| `challenges/pdf.py` | Stub | `extract_text(pdf_file)`: return the text of an uploaded PDF. |
| `challenges/simulation.py` | Stub | `build_simulation(challenge, spec)`: return the HTML of a generated simulation. `check_simulation(simulation)`: return a list of problems found in a simulation (empty when it is fine). |
| `challenges/prompts/` | Empty | Your prompts. |
| `challenges/evaluation.py` | Stub | `run_evaluation(task=None)`: evaluate your LLM tasks. `python manage.py evaluate [task]` runs it. |
| `challenges/evals/` | Empty | Evaluation test cases and judge prompts. |

You can change the stub signatures, add files, packages (`requirements.txt`, then `docker compose up --build`) and migrations.

## Tables

All tables exist already (`challenges/models.py`).

| Table | Holds |
|---|---|
| `Simulation` | The library. `kind` is `phet` or `generated`. PhET: `embed_path` (the file under `frontend/public/phet/`). Generated: `html`. Both: the sim card fields below. |
| `Challenge` | `title`, `simulation`, `source_pdf` and `source_text` (if made from a PDF), `status` (`pending` → `generating` → `ready` or `failed`), `error`, `statement`, `learning_goals` |
| `Question` | Ordered questions of a challenge; see below |
| `Attempt` | A student's answer, the simulation state when they submitted (generated simulations only), and your grade: `is_correct`, `score`, `feedback` |
| `SimulationEvent` | Interactions with a generated simulation: `setup_applied`, `params_changed` |
| `LLMCall` | One row per LLM call: `stage`, `model`, `input_tokens`, `output_tokens`, `latency_ms`, `ok`, `error`. Link it to its `challenge`, or to its `eval_run` during an evaluation. |
| `EvalRun` | One evaluation run: `task` (which LLM task), `label` and `config` (for example the model and prompt used), `total`, `passed`, `score`, `notes` |
| `EvalResult` | One test case in a run: `case`, `input`, `expected`, `output`, `passed`, `score`, `feedback` (for example the judge's reason) |

### Sim cards

Every simulation describes itself with these `Simulation` fields. Use them to write and to generate problems the simulation can really show. Open **Simulations** in the app to see them next to the running simulation.

| Field | Content |
|---|---|
| `description` | What the simulation shows, in a few sentences |
| `parameters` | Controls: `{"name", "label", "unit", "min", "max", "default", "control"}`. `control` says how the student changes it. |
| `readouts` | What students can observe: `{"name", "label", "unit", "note"}` |
| `tools` | Measuring tools: `{"name", "label", "reads"}` |
| `physics_model` | The physics the simulation follows, including hidden values (for example PhET's Planet X gravity or Mystery metal). Not sent to students. |

### Questions

| Field | Meaning |
|---|---|
| `kind` | Optional label shown on the question: `predict`, `experiment`, `measure` or `explain`. Empty hides it. |
| `prompt` | The question shown to the student |
| `setup_instructions` | How the student sets up the simulation for this question. Shown above the question. Needed for PhET simulations, which the page cannot control. |
| `sim_setup` | Generated simulations only: parameter values that the **Set up in simulation** button sends to the simulation, e.g. `{"launch_angle": 45}` |
| `answer_type` | `numeric`, `choice` or `text`. Any other value (the placeholder uses an empty one) shows an "Answer here" box with no input. |
| `answer` | `numeric`: a number; `choice`: zero-based index into `choices`; `text`: a model answer |
| `tolerance`, `unit` | `numeric` only. `tolerance` is absolute. |
| `choices` | `choice` only |
| `rubric` | `text` only: what a complete answer must contain |

These three answer types are a starting point. You decide which question types your challenges need and how each is graded; change these fields, add migrations and extend the question card as your design requires.

## PhET simulations

The files are in `frontend/public/phet/` and are served by the frontend at `/phet/<file>`. Each is a PhET simulation cut down to one experiment (see `ATTRIBUTION.md` there). Embed one with an iframe:

```html
<iframe src="/phet/pendulum-lab-energy.html" sandbox="allow-scripts allow-same-origin"></iframe>
```

PhET simulations do not report their state to the page and cannot be set up from it. Students set them up by following `setup_instructions` and type in what they measure. To see what a simulation can do, open it in the app (Simulations) or directly at http://localhost:5173/phet/pendulum-lab-energy.html.

## Generated simulation contract

A generated simulation's `html` is one self-contained HTML document: inline CSS and JavaScript, no external files or network requests. The page runs it in a sandboxed iframe (`allow-scripts` only) about 560px tall, and the two talk through `postMessage`.

The simulation must:

1. Show an animated view of the system and a control for every entry in `parameters`, plus Play, Pause and Reset.
2. Show every entry in `readouts`, updating live.
3. Post its state to the page when it loads, whenever a parameter changes, and at most 4 times a second while running:

    ```json
    {"source": "simlab", "type": "state", "params": {"launch_angle": 45}, "readouts": {"range": 38.2}, "time": 2.1}
    ```

4. Accept parameter changes from the page and apply them as if the student moved the controls:

    ```json
    {"source": "simlab", "type": "set_params", "params": {"launch_angle": 30}}
    ```

`params` and `readouts` use the `name`s from `parameters` and `readouts`.

## API

Already built:

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/api/simulations/` | `?kind=phet` or `?kind=generated` optional | The library, without `html` |
| GET | `/api/simulations/<id>/` | | One simulation with its full sim card and the challenges using it |
| GET | `/api/challenges/` | | All challenges with `status` and `simulation_kind` |
| GET | `/api/challenges/<id>/` | | Challenge with its simulation and questions (answers, rubrics and `physics_model` hidden) |
| POST | `/api/questions/<id>/attempts/` | JSON: `response`, `sim_state` | The saved attempt, graded by `grade()` |
| POST | `/api/simulations/<id>/events/` | JSON: `kind`, `question`, `params`, `readouts`, `sim_time` | The saved event |

You add the endpoint(s) for creating challenges.
