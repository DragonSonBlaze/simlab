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
