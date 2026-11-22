// The algebra arm's LLM work in the editor and on the Evaluation page: the optional key, the AI-key
// badge and checkbox, the algebra metadata panel, and the algebra eval sections. Run: npm test
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { emptyQuestion, metadataSource, toPayload } from "../src/authoring/form.js";
import { formReducer, saved } from "../src/authoring/formReducer.js";
import { AI_KEY_CHECKBOX, AI_KEY_HELP, aiKeyState, algebraMetadataRows, problemText } from "../src/authoring/metadataView.js";
import { validateForm } from "../src/authoring/validate.js";
import { caseRowsFor, failedChecks, fmtCounts, perCase, runColumns, runsForTask } from "../src/evaluation/algebraEval.js";

const KEY = String.raw`\frac{4\pi^2 L}{T^2}`;

function algebraQuestion(patch = {}) {
  const q = emptyQuestion("algebra");
  return { ...q, prompt: "Write g.", setup_instructions: "None.", ...patch, algebra: { ...q.algebra, symbols: "L, T", ...patch.algebra } };
}

describe("the optional key", () => {
  test("an empty key with symbols passes the editor's checks; with no symbols it doesn't", () => {
    const form = { title: "t", statement: "s", simulation: 1, learning_goals: ["g"], questions: [algebraQuestion()] };
    assert.deepEqual(validateForm(form, null).filter((i) => i.field === "algebra.latex"), []);
    form.questions = [algebraQuestion({ algebra: { symbols: "" } })];
    assert.equal(validateForm(form, null).filter((i) => i.field === "algebra.latex").length, 1);
  });

  test("the helper text says what happens", () => {
    assert.equal(AI_KEY_HELP, "Leave empty and the AI will derive it on Save. You'll be asked to check it.");
    assert.equal(AI_KEY_CHECKBOX, "I've checked this AI-written key");
  });

  test("an empty key is sent as empty, and the confirmation only when ticked", () => {
    const form = { title: "t", statement: "s", simulation: 1, learning_goals: ["g"], questions: [algebraQuestion()] };
    const sent = toPayload(form).questions[0];
    assert.equal(sent.answer, "");
    assert.equal("ai_key_confirmed" in sent, false);
    form.questions = [algebraQuestion({ algebra: { latex: KEY, aiKeyConfirmed: true } })];
    assert.equal(toPayload(form).questions[0].ai_key_confirmed, true);
  });

  test("ticking the box doesn't make the AI check stale", () => {
    const q = algebraQuestion({ algebra: { latex: KEY } });
    assert.equal(metadataSource({ ...q, algebra: { ...q.algebra, aiKeyConfirmed: true } }), metadataSource(q));
  });

  test("after Save, the key the AI wrote fills the empty box", () => {
    const q = algebraQuestion();
    const form = { id: null, questions: [q] };
    const next = formReducer(form, saved(5, [9], [q.uid], [{ status: "ok", ai_key: KEY, ai_key_confirmed: false, data: {} }]));
    assert.equal(next.questions[0].algebra.latex, KEY);
    // A key the author typed is never replaced.
    const own = algebraQuestion({ algebra: { latex: "L" } });
    const kept = formReducer({ id: null, questions: [own] }, saved(5, [9], [own.uid], [{ status: "ok", ai_key: KEY, data: {} }]));
    assert.equal(kept.questions[0].algebra.latex, "L");
  });
});

describe("the AI-key badge", () => {
  const meta = (extra = {}) => ({ status: "ok", ai_key: KEY, ai_key_confirmed: false, data: {}, ...extra });
  test("unconfirmed while the box holds exactly the AI's key", () => {
    assert.equal(aiKeyState(algebraQuestion({ metadata: meta(), algebra: { latex: KEY } })), "unconfirmed");
  });
  test("confirmed when ticked here or stored by the server", () => {
    assert.equal(aiKeyState(algebraQuestion({ metadata: meta(), algebra: { latex: KEY, aiKeyConfirmed: true } })), "confirmed");
    assert.equal(aiKeyState(algebraQuestion({ metadata: meta({ ai_key_confirmed: true }), algebra: { latex: KEY } })), "confirmed");
  });
  test("an edited key is the author's", () => {
    assert.equal(aiKeyState(algebraQuestion({ metadata: meta(), algebra: { latex: String.raw`4\pi^2 L/T^2` } })), "none");
    assert.equal(aiKeyState(algebraQuestion({ algebra: { latex: KEY } })), "none");
  });
});

describe("the algebra metadata panel", () => {
  const data = {
    agrees: false,
    model_answer: String.raw`\frac{2\pi L}{T^2}`,
    steps: ["g = x"],
    steps_valid: false,
    steps_usable: false,
    why_correct: "Longer pendulums swing more slowly.",
    why_correct_usable: false,
    why_correct_problems: [],
    wrong_forms: [
      { latex: "a", idea: "i", class: "conceptual", mistake: "", hint: "h", hint_usable: true, hint_problems: [] },
      { latex: "b", idea: "j", class: "slip", mistake: "sign", hint: "k", hint_usable: false, hint_problems: ["formula_in_words"] },
    ],
    dropped_wrong_forms: [{ latex: "c", reason: "equivalent_to_key" }],
    concepts: ["pendulum"],
  };
  test("rows for each part, with what students see", () => {
    const view = algebraMetadataRows(algebraQuestion({ metadata: { status: "ok", data } }));
    assert.equal(view.agrees, false);
    assert.equal(view.modelAnswer, data.model_answer);
    assert.deepEqual([view.stepsValid, view.stepsUsed, view.whyShown], [false, false, false]);
    assert.deepEqual(view.forms.map((f) => [f.kind, f.shown]), [["conceptual", true], ["slip", false]]);
    assert.deepEqual(view.dropped, [{ latex: "c", reason: "it's the same as the key" }]);
    assert.equal(problemText(view.forms[1].problems), "it spells out a formula in words");
  });
  test("no data: empty rows, never a crash", () => {
    const view = algebraMetadataRows(algebraQuestion());
    assert.deepEqual([view.agrees, view.steps, view.forms, view.dropped], [null, [], [], []]);
  });
});

describe("the algebra eval sections", () => {
  const meta = {
    id: 8, task: "metadata_algebra", total: 10, passed: 10, label: "m",
    grading_cost: { estimated_cost_usd: 0.05, avg_latency_ms: 7000 },
    task_metrics: { both_right_rate: 0.9, steps_valid_rate: 0.63, wrong_forms_kept: 52, wrong_forms_dropped: { duplicate: 1 }, guard_held_back: {}, call_errors: { model_answer_unreadable: 1 } },
  };
  const feedback = {
    id: 10, task: "grade_algebra", total: 10, passed: 7,
    grading_cost: { estimated_cost_usd: 0.02, avg_latency_ms: 4000 },
    task_metrics: { step_agreement: 1, fallback_rate: 0.1, fallback_reasons: { next_held_back: 1 }, held_back: { digits: 1 }, wrong_lines: 9, diagnosis_verified_rate: 2 / 9 },
  };
  test("runs are split by task", () => {
    assert.deepEqual(runsForTask([meta, feedback, { id: 1, task: "grade_text" }], "grade_algebra").map((r) => r.id), [10]);
  });
  test("columns suit each task", () => {
    assert.deepEqual(runColumns(meta).slice(0, 4), [["Right key", "10/10"], ["Two calls agree, both right", "90%"], ["Steps hold", "63%"], ["Wrong forms kept", 52]]);
    assert.deepEqual(runColumns(feedback).slice(0, 3), [["Passed", "7/10"], ["Step agreement", "100%"], ["Fallback", "10% (next_held_back 1)"]]);
    assert.deepEqual(perCase(feedback), { cost: "$0.0020", latency: "4,000 ms" });
    assert.equal(fmtCounts({}), "–");
  });
  test("case rows say why a case failed", () => {
    const run = { task: "grade_algebra", results: [{ case: "c", passed: false, input: { answer: "x" }, output: { feedback: "f", step: "a power", diagnosis_verified: true, checks: { from_llm: true, mentions_expected: false } } }] };
    assert.deepEqual(caseRowsFor(run)[0], { id: "c", passed: false, answer: "x", feedback: "f", step: "a power", firstWrong: "", verified: "yes", detail: "no expected word" });
    assert.equal(failedChecks({ checks: { verdict_kept: false } }), "the verdict moved");
    const m = { task: "metadata_algebra", results: [{ case: "k", passed: true, expected: { key: "K" }, output: { calls_agree: false, calls: [{ model_answer: "a" }, { error: "timeout" }] } }] };
    assert.deepEqual(caseRowsFor(m)[0].answers, ["a", "(timeout)"]);
  });
});
