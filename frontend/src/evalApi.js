import axios from "axios";

// The read-only eval API, for the Evaluation page. Its own axios instance (same base URL as api.js),
// so this page never needs edits to the shared api.js.
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000/api",
});

// Every run, newest first, with its computed numbers (no per-case results).
export const listRuns = () => api.get("/evals/runs/").then((r) => r.data);

// One run with the same numbers plus results[] (one per case).
export const getRun = (id) => api.get(`/evals/runs/${id}/`).then((r) => r.data);

// LLM calls from real student submits (not evals), grouped by stage.
export const getLlmUsage = () => api.get("/llm-usage/").then((r) => r.data);
