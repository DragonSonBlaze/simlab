// End-to-end test of the author flow: the frontend's own form code against the LIVE backend.
// Needs the backend running. Run on the host, in frontend/:  npm run test:e2e
// (Inside the web container, set E2E_API_URL=http://host.docker.internal:8000/api.)
//
// It creates one challenge titled "[e2e] …", and deletes it at the end even if a step fails.
// If a run is killed half-way, remove leftovers with (in backend/):
//   docker compose exec api python manage.py cleanup_test_data --yes
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { fromAuthorChallenge, issuesFromDrf, toPayload } from "../../src/authoring/form.js";
import sampleForm from "../../src/authoring/sampleForm.js";
import { validateForm } from "../../src/authoring/validate.js";

const API = process.env.E2E_API_URL || "http://localhost:8000/api";
// The cleanup command matches this prefix, so it never touches real challenges.
const TITLE = `[e2e] ${sampleForm.title}`;
const KEY_FIELDS = ["answer", "tolerance", "rubric", "choice_feedback", "measured_with", "wrong_answers", "metadata"];
// The AI check's warnings (backend/challenges/metadata/messages.py) depend on a real model's answer,
// so the steps below assert only the code checks' warnings, and print the AI's.
const isAiWarning = (w) => /^(AI check:|The AI )/.test(w.message);

async function call(method, url, body) {
  const res = await fetch(API + url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  return { status: res.status, data: text ? JSON.parse(text) : null };
}

// The steps run in order and share this state, like an author working through the editor.
const form = { ...sampleForm, title: TITLE };
const payload = toPayload(form);
let id = null;
let questionIds = [];
let savedPayload = null; // what the editor would hold after loading the saved challenge
let firstMetadata = null; // every question's metadata from the POST

describe("author flow against the live API", () => {
  before(async () => {
    const res = await fetch(`${API}/author/challenges/`).catch(() => null);
    assert.ok(res?.ok, `The backend isn't reachable at ${API}. Start it in backend/ with docker compose up -d.`);
  });

  after(async () => {
    if (id !== null) await call("DELETE", `/author/challenges/${id}/`);
  });

  test("the sample passes the client-side checks", () => {
    assert.deepEqual(validateForm(form, null), []);
  });

  test("POST creates the challenge with no warnings, and the choice and written-answer questions get metadata", async () => {
    const { status, data } = await call("POST", "/author/challenges/", payload);
    assert.equal(status, 201, JSON.stringify(data));
    id = data.id;
    questionIds = data.question_ids;
    assert.equal(questionIds.length, payload.questions.length);
    assert.deepEqual(data.warnings.filter((w) => !isAiWarning(w)), []);
    const ai = data.warnings.filter(isAiWarning);
    if (ai.length) console.log("AI check warnings (not asserted):", ai);
    // Choice, written-answer and algebra questions get metadata (numeric doesn't). Each status is "ok",
    // or "failed" if OpenAI was down (the save still works), or "off" if LLM_METADATA_ON_SAVE=0.
    assert.equal(data.metadata.length, payload.questions.length);
    for (const index of [0, 2, 3]) {
      assert.ok(["ok", "failed", "off"].includes(data.metadata[index].status), JSON.stringify(data.metadata[index]));
    }
    assert.deepEqual(data.metadata[1], {}); // numeric
    // Algebra: a blind derivation checked by SymPy. The key the author gave is never changed.
    if (data.metadata[3].status === "ok") assert.equal(data.metadata[3].schema, "algebra_v1");
    firstMetadata = data.metadata;
  });

  test("loading it back into the form gives the same payload, now with question ids", async () => {
    const { status, data } = await call("GET", `/author/challenges/${id}/`);
    assert.equal(status, 200);
    savedPayload = toPayload(fromAuthorChallenge(data));
    const expected = { ...payload, questions: payload.questions.map((q, i) => ({ ...q, id: questionIds[i] })) };
    assert.deepEqual(savedPayload, expected);
  });

  test("students see it as ready, on the home page, with no answer keys", async () => {
    const detail = await call("GET", `/challenges/${id}/`);
    assert.equal(detail.data.status, "ready");
    for (const q of detail.data.questions) {
      for (const key of KEY_FIELDS) assert.ok(!(key in q), `the student view leaks "${key}"`);
    }
    const home = await call("GET", "/challenges/");
    assert.ok(home.data.some((c) => c.id === id));
  });

  test("a student can submit an answer", async () => {
    const { status } = await call("POST", `/questions/${questionIds[1]}/attempts/`, { response: "1.18", sim_state: {} });
    assert.equal(status, 201);
    // Algebra: an equivalent LaTeX form is correct (SymPy, no LLM); a sign slip is named, not solved.
    const algebra = (response) => call("POST", `/questions/${questionIds[3]}/attempts/`, { response, sim_state: {} });
    const right = await algebra("4\\pi^2 L/T^2");
    assert.equal(right.data.is_correct, true, JSON.stringify(right.data));
    const sign = await algebra("-\\frac{4\\pi^2 L}{T^2}");
    assert.equal(sign.data.score, 0);
    assert.match(sign.data.feedback, /sign/);
    assert.doesNotMatch(sign.data.feedback, /frac|pi/);
  });

  test("editing keeps the question ids and the student's attempt, and returns warnings", async () => {
    const edited = structuredClone(savedPayload);
    edited.questions[1].prompt += " (edited)";
    edited.questions[1].sim_setup.length = 2; // above the pendulum's 1 m maximum
    const { status, data } = await call("PUT", `/author/challenges/${id}/`, edited);
    assert.equal(status, 200, JSON.stringify(data));
    assert.deepEqual(data.question_ids, questionIds);
    // The choice and written-answer questions didn't change, so their metadata is reused, not made again.
    for (const index of [0, 2]) {
      if (firstMetadata[index].status === "ok") assert.deepEqual(data.metadata[index], firstMetadata[index]);
    }
    assert.ok(
      data.warnings.some((w) => w.question === 1 && /max/i.test(w.message)),
      `expected an above-max warning, got ${JSON.stringify(data.warnings)}`
    );

    const list = await call("GET", "/author/challenges/");
    assert.equal(list.data.filter((c) => c.title === TITLE).length, 1, "the edit created a duplicate");
    assert.equal(list.data.find((c) => c.id === id).attempt_count, 3, "the student's attempts were lost");
  });

  test("a bad save is rejected under the right question and changes nothing", async () => {
    const bad = structuredClone(savedPayload);
    bad.questions[1].tolerance = 0;
    const { status, data } = await call("PUT", `/author/challenges/${id}/`, bad);
    assert.equal(status, 400);
    const issues = issuesFromDrf(data);
    assert.ok(issues.some((i) => i.question === 1 && i.field === "tolerance"), JSON.stringify(issues));

    const after = await call("GET", `/author/challenges/${id}/`);
    assert.ok(after.data.questions[1].prompt.endsWith("(edited)"));
    assert.equal(after.data.questions[1].tolerance, payload.questions[1].tolerance);
  });

  test("DELETE removes the challenge", async () => {
    const { status } = await call("DELETE", `/author/challenges/${id}/`);
    assert.equal(status, 204);
    assert.equal((await call("GET", `/author/challenges/${id}/`)).status, 404);
    id = null; // nothing left for the after() hook to clean up
  });
});
