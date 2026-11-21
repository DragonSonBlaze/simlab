# SimLab Hackathon

> **Start here (submission notes):**
> - [`DESIGN.md`](DESIGN.md): the choices behind the author tool, grading and question metadata, and what each test checks
> - [`ASSUMPTIONS.md`](ASSUMPTIONS.md): where the task left a choice open, what I assumed
> - [`TESTING.md`](TESTING.md): how to run the tests, and a manual browser check
> - [`FUTURE_SCOPE.md`](FUTURE_SCOPE.md): what I would have built with more time

SimLab is a platform for simulation-based physics problems. A student solves a challenge next to a live simulation: they set up the scenario each question describes, experiment, measure, and submit answers.

New to simulation-based learning? Browse the PhET simulations at [phet.colorado.edu/en/simulations](https://phet.colorado.edu/en/simulations) and try a few. Students learn physics by changing what they control and watching what happens. The simulations in this project come from PhET.

The student side is built. **Your task has three levels: a framework to add simulation-based problems, AI that generates more problems from simulations, and, as a stretch, AI that generates the simulations. Every level includes grading students' answers.** Details are in [Your task](#your-task).

| Folder | Stack | Runs at |
|---|---|---|
| `backend/` | Django, Django REST Framework, Postgres | http://localhost:8000 |
| `frontend/` | React, Vite, MUI | http://localhost:5173 |

Both run in Docker. You need only Git and Docker Desktop; setup takes about 15 minutes, most of it the first build.

## Time and help

Plan for about **8 to 12 hours** of work. It is fine if it takes longer. We will meet on Monday to go through what you built.

While you work, you can contact us for help:

| Name | Team | Email |
|---|---|---|
| Sailesh | AI | [email removed] |
| Vysakh | Physics | [email removed] |

When you email Sailesh or Vysakh, cc Khyati Shah ([email removed]).

## Setup

### 1. Install

| Tool | Get it | Check |
|---|---|---|
| Git | [git-scm.com/downloads](https://git-scm.com/downloads) | `git --version` |
| Docker Desktop | [docker.com/products/docker-desktop](https://www.docker.com/products/docker-desktop/) | `docker compose version` |

On Windows, let Docker Desktop use WSL 2 when it asks. Docker Desktop must be running for every step below.

### 2. Clone

```bash
git clone https://github.com/aiplatoorg/hackathon.git
cd hackathon
```

### 3. Add your OpenAI key

Copy the example settings file, from the `hackathon` folder:

```bash
cp backend/.env.example backend/.env
```

Open `backend/.env` and put the key we sent you after `OPENAI_API_KEY=`:

```
OPENAI_API_KEY=sk-...
```

The key is for this project only and has a spending cap. Do not paste it anywhere else. Git ignores `backend/.env`, so the key is never committed.

### 4. Start the backend

```bash
cd backend
docker compose up --build
```

The first build takes 3 to 5 minutes. It starts Postgres, creates the tables, loads the simulation library and a placeholder challenge, and runs the API. It is ready when the log shows `Starting development server at http://0.0.0.0:8000/`.

Check it: http://localhost:8000/api/challenges/ lists one challenge, **Challenge title**, with status `ready`.

Leave this terminal open.

### 5. Start the frontend

In a second terminal, from the `hackathon` folder:

```bash
cd frontend
docker compose up
```

The first start installs packages and takes 1 to 3 minutes. It is ready when the log shows `Local: http://localhost:5173/`.

Open http://localhost:5173. You see the placeholder challenge, and three buttons at the top right: **Simulations**, **Evaluation** and **Add challenge**. Evaluation and Add challenge lead to pages you will build, so they show nothing yet.

### 6. Look around

1. Click **Simulations**. This is the simulation library: five PhET simulations. Open each and play with it; the sim card next to it lists its controls, what students can observe, its measuring tools and the physics behind it.
2. Open **Challenge title**. It is a placeholder that shows where each part of a challenge appears on the page: the problem statement, learning goals, and for each question its set-up steps, the question and the answer box, next to the simulation. It has no real content: what goes in each part is for you to design.
3. Answer a question and click **Submit**. The answer is saved with the simulation's state. It is not graded yet: grading is part of your task.

Code changes reload automatically in both containers; you do not need to restart them while you work.

## Your task

There are three levels. Do them in order. A solid level (a) is worth more than a rough attempt at everything.

**Grading is part of every level.** Implement `grade()` for every question type you use, including measured values and written explanations. Give the student useful feedback.

We want to see how you design problems around a simulation, and how you grade the answers.

**Wherever you use an LLM, make its output reliable and efficient.**

- Do not trust what the LLM returns. It can hallucinate, give wrong answers or describe things the simulation cannot show. Check its output before an author or a student sees it.
- Make it efficient. Choose a suitable model for each step, keep the number of calls and tokens low, and keep authors and students from waiting long.
- Record every call in `LLMCall`. Use it to show what your pipeline costs and how long it takes.
- Keep every prompt in `backend/challenges/prompts/`, not inside the code.

**Evaluate every LLM task.** For each step that uses an LLM (generating problems, checking them, grading, generating simulations), build an evaluation:

- Test cases with expected results, in `backend/challenges/evals/`.
- A way to score the output: rules, an LLM judge, or both. Keep judge prompts in the repo too.
- A command that runs it: `docker compose exec api python manage.py evaluate`. Put the code in `backend/challenges/evaluation.py`.
- Save every run in the `EvalRun` and `EvalResult` tables: the score, each case's output, and the failures.
- Build the **Evaluation** page to show the runs, so we can compare them, for example two prompts or two models on the same cases. In each run's `notes`, say what you changed because of the results.

### Level (a): add simulation-based problems

Build a framework to add a problem on any simulation in the library. Here the simulation and the problem already exist; the author enters the problem.

Build the **Add Challenge** page, frontend and backend. On it, the author:

- picks a simulation from the library;
- writes the problem statement and learning goals;
- adds questions, each with its set-up steps and answer key.

Use it to add two challenges on two different PhET simulations. Grade the answers to them.

### Level (b): generate problems from a simulation

Use AI to generate more problems from the simulations in the library.

- The author picks a simulation. They can also give a topic or a problem PDF.
- Your system generates the challenge from the simulation's sim card: the problem statement, learning goals, questions, set-up steps and answer keys.
- The author can review and edit it before students see it.
- It works for any simulation with a sim card, without code changes.

Check that every answer is correct and that the simulation can show every scenario. Tell us how you checked and how many problems passed. Grade the answers to the generated questions.

### Level (c), stretch: generate the simulation from a problem

Use AI to generate the simulation too.

- The author uploads a problem PDF.
- Your system generates an interactive HTML simulation for it, with its sim card. It follows the simulation contract in `backend/README.md`.
- It saves the simulation in the library as a `Simulation` with `kind` `generated`, and generates the challenge on it, as in level (b).
- It checks that the simulation works before students see it.
- It grades the answers. Generated simulations send their state with each answer, so you can use it.

The problem PDFs to use are in `backend/samples/`:

- `Hackathon_Task1_Block_Held_by_Cord_on_Incline.pdf`
- `Hackathon_Task2_Object_Sliding_Down_Incline.pdf`
- `Hackathon_Task3_Safari_Detour_Vectors.pdf`

The challenge page already runs generated simulations.

### Where your code goes

Every table already exists. Put your code in these files. You can add more.

| File | State | What goes there |
|---|---|---|
| `backend/challenges/add_challenge_views.py` | Empty | Your API endpoint(s) for adding a challenge; register them in `backend/challenges/urls.py` |
| `frontend/src/pages/AddChallenge.jsx` | Empty | The Add Challenge page; the button already links to `/add`, so add the route in `frontend/src/App.jsx` |
| `backend/challenges/grading.py` | Stub | Evaluating a student's answer and giving feedback |
| `backend/challenges/llm.py` | Stub | Your LLM calls |
| `backend/challenges/generation.py` | Stub | Generating and checking challenges (level b) |
| `backend/challenges/pdf.py` | Stub | Reading text from an uploaded PDF |
| `backend/challenges/simulation.py` | Stub | Generating and checking simulations (level c) |
| `backend/challenges/prompts/` | Empty | Your prompts |
| `backend/challenges/evaluation.py` | Stub | Your evaluation pipeline; `python manage.py evaluate` runs it |
| `backend/challenges/evals/` | Empty | Evaluation test cases and judge prompts |
| `frontend/src/pages/Evaluation.jsx` | Empty | The Evaluation page; the button already links to `/evaluation`, so add the route in `frontend/src/App.jsx`. Add the API endpoints it needs. |

- [`backend/README.md`](backend/README.md) describes every table, the API, sim cards and the simulation contract. Read it before you start.
- You decide the question types (multiple choice, numeric, free response, multi-part or others) and how each is graded. Extend `Question`, `frontend/src/components/QuestionCard.jsx` and grading as you need.
- Add any packages you use, such as `openai`, to `backend/requirements.txt`, then run `docker compose up --build` in `backend`.
- You can change the stub signatures, add files and migrations. Keep the student side working with your challenges.

## Submission

When you are done:

1. **Export your database.** In `backend`:

    ```bash
    docker compose exec api python manage.py dumpdata challenges --indent 2 -o challenges/fixtures/submission.json
    ```

    This saves your simulations, challenges, questions, answers and LLM calls to `backend/challenges/fixtures/submission.json`.

2. **Add any other PDFs you used.** The PDFs in `backend/samples/` are already in the repo. If you uploaded other PDFs, copy them into `backend/samples/` too; uploaded files are not saved in git.

3. **Commit and push to your own branch.** From the `hackathon` folder:

    ```bash
    git checkout -b submission-<your-name>
    git add -A
    git status
    git commit -m "Submission"
    git push -u origin submission-<your-name>
    ```

    Check the `git status` output: it must not list `backend/.env`. Do not push to `master`.

We will run your work on a fresh database:

```bash
docker compose down -v
docker compose up --build
docker compose exec api python manage.py loaddata submission
```

Test these three commands before you push. If you changed the tables, commit your migrations, or the data will not load.

## Everyday commands

Run these in `backend/` unless noted.

| Task | Command |
|---|---|
| Start again later | `docker compose up` (in `backend` and in `frontend`) |
| Stop | `Ctrl+C`, or `docker compose down` |
| Backend logs | `docker compose logs -f api` |
| Run tests | `docker compose exec api python manage.py test challenges` |
| Create an admin login | `docker compose exec api python manage.py createsuperuser` |
| Open the admin (simulations, challenges, attempts, LLM calls, evaluation runs) | http://localhost:8000/admin/ |
| Create and apply migrations | `docker compose exec api python manage.py makemigrations` then `migrate` |
| Rebuild after changing `requirements.txt` | `docker compose up --build` |
| Wipe the database | `docker compose down -v` then `docker compose up`; the library and the placeholder challenge load again |
| Reload the library and the placeholder challenge into an empty database | `docker compose exec api python manage.py seed_examples` |
| Reinstall frontend packages after changing `package.json` | `docker compose down -v` then `docker compose up` (in `frontend`) |

## Troubleshooting

| What you see | What to do |
|---|---|
| `Cannot connect to the Docker daemon` or `docker: command not found` | Open Docker Desktop and wait until it is running. |
| `port is already allocated` (8000, 5173 or 5433) | Another app uses that port. Stop it, or change the left-hand number under `ports` in that folder's `docker-compose.yml`. If you change the backend port, also set `VITE_API_URL=http://localhost:<port>/api` in `frontend/.env` and restart the frontend. |
| The challenge list or the library is empty | Run `docker compose exec api python manage.py seed_examples` in `backend`. |
| A PhET simulation stays blank | Wait a few seconds; the files are 1 to 4 MB. Check http://localhost:5173/phet/pendulum-lab-energy.html opens on its own. |
| `ModuleNotFoundError` for a package you added | Run `docker compose up --build` in `backend`. |
| `401` or "API key" error from OpenAI | The key is missing from `backend/.env`. Add it and run `docker compose up` again in `backend`. |
| `429` or "quota" error from OpenAI | The key's spending cap is used up. Tell us and we will raise it. |
| Network or CORS error in the browser | Check http://localhost:8000/api/challenges/ responds, and open the frontend at http://localhost:5173, not 127.0.0.1. |

PhET simulations: PhET Interactive Simulations, University of Colorado Boulder, https://phet.colorado.edu, licensed CC BY-NC 4.0. See `frontend/public/phet/ATTRIBUTION.md`.
