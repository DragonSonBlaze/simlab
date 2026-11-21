# SimLab Frontend

React + Vite + MUI + axios. Talks to the backend in `../backend`; its README describes the task, the tables and the simulation contract.

## Run

```bash
docker compose up
```

Open `http://localhost:5173`. The backend must be running at `VITE_API_URL` (default `http://localhost:8000/api`; override it in `.env`, see `.env.example`).

Without Docker: Node 20 or newer, `npm install`, `npm run dev`.

## What you build

`src/pages/AddChallenge.jsx` is empty. Build the Add Challenge page there: the author uploads a PDF, the page sends it to your backend endpoint and shows progress until the challenge is ready. The "Add challenge" button at the top right already links to `/add`; add the route for your page in `src/App.jsx`. API calls go in `src/api.js`.

## Already built

| Route | File | Purpose |
|---|---|---|
| `/` | `src/pages/ChallengeList.jsx` | All challenges with their status and simulation kind; refreshes while any is generating |
| `/challenges/:id` | `src/pages/ChallengePage.jsx` | Solve a challenge next to its simulation; shows progress while it is generating |
| `/simulations` | `src/pages/SimulationLibrary.jsx` | The simulation library |
| `/simulations/:id` | `src/pages/SimulationDetail.jsx` | Play with one simulation and read its sim card |

| File | Purpose |
|---|---|
| `src/components/SimulationFrame.jsx` | Shows a simulation: a PhET file by its `embed_path`, or a generated simulation's HTML in a sandboxed iframe that sends `set_params` and receives `state` messages |
| `src/components/LiveValues.jsx` | Shows a generated simulation's current parameters and readouts |
| `src/components/QuestionCard.jsx` | One question: set-up steps, "Set up in simulation" (generated simulations), answer input, submit, feedback |
| `src/components/KindChip.jsx`, `src/components/StatusChip.jsx` | Small labels |

The PhET files are in `public/phet/` and are served at `/phet/<file>`.

The challenge page saves each answer with the simulation state at that moment, and logs students' interactions with generated simulations to the backend.
