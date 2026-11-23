import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000/api",
});

export const listSimulations = (kind) =>
  api.get("/simulations/", { params: kind ? { kind } : {} }).then((res) => res.data);

export const getSimulation = (id) => api.get(`/simulations/${id}/`).then((res) => res.data);

export const listChallenges = () => api.get("/challenges/").then((res) => res.data);

export const getChallenge = (id) => api.get(`/challenges/${id}/`).then((res) => res.data);

export const submitAttempt = (questionId, payload) =>
  api.post(`/questions/${questionId}/attempts/`, payload).then((res) => res.data);

export const logSimulationEvent = (simulationId, payload) =>
  api.post(`/simulations/${simulationId}/events/`, payload).then((res) => res.data);

// Author endpoints: full challenges with answer keys, for the editor. Students never call these.
export const listAuthorChallenges = () => api.get("/author/challenges/").then((r) => r.data);
export const getAuthorChallenge = (id) => api.get(`/author/challenges/${id}/`).then((r) => r.data);
export const createChallenge = (payload) => api.post("/author/challenges/", payload).then((r) => r.data);
export const updateChallenge = (id, payload) => api.put(`/author/challenges/${id}/`, payload).then((r) => r.data);
export const deleteChallenge = (id) => api.delete(`/author/challenges/${id}/`);

// The teacher's review list: attempts the guardrails marked (injection phrases, a flagged or unchecked
// answer, a failed grading call). status: "open" (default), "reviewed" or "all".
export const listReview = (status = "open") =>
  api.get("/author/review/", { params: { status } }).then((r) => r.data);
export const setReviewed = (attemptId, reviewed) =>
  api.post(`/author/review/${attemptId}/`, { reviewed }).then((r) => r.data);

// Per-question results for the teacher: option counts, scores, the feedback students got, latest answers.
export const getChallengeStats = (id) => api.get(`/author/challenges/${id}/stats/`).then((r) => r.data);

// Level (b): "Generate with AI". Takes a minute or two and saves nothing; the payload goes to the editor.
export const generateChallenge = (simulationId, topic) =>
  api.post("/author/generate/", { simulation: simulationId, topic: topic || "" }, { timeout: 300000 }).then((r) => r.data);
