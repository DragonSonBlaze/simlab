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
