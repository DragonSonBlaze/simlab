// Tests for question metadata in the editor: form.js / formReducer.js handling, and metadataView.js.
// The feedback order must match backend/challenges/grading/choice.py. Run: npm test
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { fromAuthorChallenge, toPayload } from "../src/authoring/form.js";
import { formReducer, saved, updateQuestion } from "../src/authoring/formReducer.js";
import { canUseSuggestion, heldBackReason, metadataStatus, problemText, studentFeedbackFor, textMetadataRows } from "../src/authoring/metadataView.js";
import sampleForm from "../src/authoring/sampleForm.js";

const [choiceQ] = sampleForm.questions; // 3 options; the 2nd is correct

// Stored metadata as the server returns it, with suggestions "AI 1", "AI 2", "AI 3".
const meta = ({ pick = 1, agrees = true, usable = true, status = "ok" } = {}) => ({
  status,
  schema: "choice_v1",
  error: "",
  data: {
    model_pick: pick,
    agrees,
    pick_reason: "Mass cancels.",
    options: [0, 1, 2].map((i) => ({ idea: `idea ${i + 1}`, suggested_feedback: `AI ${i + 1}`, usable })),
    concepts: ["period is independent of mass"],
    sim_links: { controls: ["mass"], readouts: [], tools: [] },
    dropped_links: [],
    issues: [],
  },
});

// The choice question with blank feedback on every option, and the given metadata.
const blankWith = (metadata, patch = {}) => ({
  ...choiceQ,
  choice: { ...choiceQ.choice, options: choiceQ.choice.options.map((o) => ({ ...o, feedback: "" })) },
  metadata,
  ...patch,
});

// The sample form after a Save that returned metadata for the choice question.
const savedForm = () =>
  formReducer(sampleForm, saved(7, [1, 2, 3], sampleForm.questions.map((q) => q.uid), [meta(), {}, {}]));

describe("metadata in the form", () => {
  test("toPayload never sends metadata, even when the form holds some", () => {
    const payload = toPayload(savedForm());
    for (const q of payload.questions) {
      assert.equal("metadata" in q, false);
      assert.equal("metadataStale" in q, false);
    }
  });

  test("fromAuthorChallenge keeps each question's metadata, and {} when there is none", () => {
    const api = {
      id: 7,
      simulation: 1,
      title: "T",
      statement: "S",
      learning_goals: ["g"],
      questions: [
        { id: 1, order: 0, answer_type: "choice", prompt: "p", choices: ["a", "b"], answer: 1, metadata: meta() },
        { id: 2, order: 1, answer_type: "text", prompt: "q", answer: ["x"], rubric: "r" },
      ],
    };
    const form = fromAuthorChallenge(api);
    assert.deepStrictEqual(form.questions[0].metadata, meta());
    assert.equal(form.questions[0].metadataStale, false);
    assert.deepStrictEqual(form.questions[1].metadata, {});
  });

  test("saved stores the metadata by position, and clears stale", () => {
    let form = savedForm();
    assert.deepStrictEqual(form.questions[0].metadata, meta());
    assert.deepStrictEqual(form.questions[1].metadata, {});
    form = formReducer(form, updateQuestion(choiceQ.uid, { prompt: "changed" }));
    assert.equal(form.questions[0].metadataStale, true);
    form = formReducer(form, saved(7, [1, 2, 3], form.questions.map((q) => q.uid), [meta({ pick: 2 }), {}, {}]));
    assert.equal(form.questions[0].metadataStale, false);
    assert.equal(form.questions[0].metadata.data.model_pick, 2);
  });

  test("editing what the AI check depends on marks it stale", () => {
    const edits = {
      prompt: { prompt: "A new prompt" },
      kind: { kind: "experiment" },
      "set-up steps": { setup_instructions: "New steps." },
      "an option's text": {
        choice: { ...choiceQ.choice, options: choiceQ.choice.options.map((o, i) => (i ? o : { ...o, text: "New" })) },
      },
      "the key": { choice: { ...choiceQ.choice, correct: choiceQ.choice.options[0].uid } },
    };
    for (const [name, patch] of Object.entries(edits)) {
      const form = formReducer(savedForm(), updateQuestion(choiceQ.uid, patch));
      assert.equal(form.questions[0].metadataStale, true, name);
    }
  });

  test("editing option feedback (or Use this) doesn't mark it stale: the server doesn't re-run for it", () => {
    const options = choiceQ.choice.options.map((o, i) => (i ? o : { ...o, feedback: "AI 1" }));
    const form = formReducer(savedForm(), updateQuestion(choiceQ.uid, { choice: { ...choiceQ.choice, options } }));
    assert.equal(form.questions[0].metadataStale, false);
  });

  test("a question without metadata never becomes stale", () => {
    const form = formReducer(sampleForm, updateQuestion(choiceQ.uid, { prompt: "changed" }));
    assert.equal(form.questions[0].metadataStale, false);
  });
});

describe("metadataStatus", () => {
  test("covers all five states", () => {
    assert.equal(metadataStatus({ metadata: {} }), "none");
    assert.equal(metadataStatus({}), "none");
    assert.equal(metadataStatus({ metadata: { status: "something new" } }), "none");
    assert.equal(metadataStatus({ metadata: { status: "off" } }), "off");
    assert.equal(metadataStatus({ metadata: meta() }), "ok");
    assert.equal(metadataStatus({ metadata: { status: "failed", error: "timeout" } }), "failed");
    assert.equal(metadataStatus({ metadata: meta(), metadataStale: true }), "stale");
  });
});

describe("studentFeedbackFor: same order as grading/choice.py", () => {
  test("the author's feedback comes first, even when a suggestion exists", () => {
    const q = { ...choiceQ, metadata: meta() };
    assert.deepStrictEqual(studentFeedbackFor(q, 0), { source: "author", text: choiceQ.choice.options[0].feedback });
  });

  test("blank feedback uses a usable suggestion when the AI agreed with the key", () => {
    assert.deepStrictEqual(studentFeedbackFor(blankWith(meta()), 0), { source: "ai", text: "AI 1" });
    assert.deepStrictEqual(studentFeedbackFor(blankWith(meta()), 1), { source: "ai", text: "AI 2" });
  });

  test("otherwise the generic message", () => {
    const cases = {
      "the AI disagreed": meta({ pick: 2, agrees: false }),
      "an unusable suggestion": meta({ usable: false }),
      "a failed check": { status: "failed", error: "timeout", data: null },
      "the check off": { status: "off" },
      "no metadata": {},
    };
    for (const [name, metadata] of Object.entries(cases)) {
      assert.deepStrictEqual(studentFeedbackFor(blankWith(metadata), 0), { source: "generic", text: "" }, name);
    }
  });

  test("the key changed in the form since the check: generic, like the server after Save", () => {
    const q = blankWith(meta(), { choice: { ...blankWith({}).choice, correct: choiceQ.choice.options[2].uid } });
    assert.equal(studentFeedbackFor(q, 0).source, "generic");
  });
});

describe("textMetadataRows", () => {
  const textQ = sampleForm.questions[2];

  test("lines the notes and hints up with the rubric, and says what students see", () => {
    const metadata = {
      status: "ok",
      data: {
        points: [
          { id: 1, partial_if: "Half.", not_enough: "", hint: "What else grows?", hint_usable: true },
          { id: 2, partial_if: "", not_enough: "Words only.", hint: "Hidden one.", hint_usable: false },
        ],
        misconceptions: [{ id: "m1", statement: "Heavier is faster.", breaks_point: 2, feedback: "Try it.", feedback_usable: true }],
      },
    };
    const rows = textMetadataRows({ ...textQ, text: { ...textQ.text, rubric: ["First", " ", "Second"] }, metadata });
    assert.deepStrictEqual(rows.points.map((p) => [p.id, p.text, p.hintShown]), [[1, "First", true], [2, "Second", false]]);
    assert.equal(rows.points[0].partialIf, "Half.");
    assert.equal(rows.points[1].notEnough, "Words only.");
    assert.deepStrictEqual(rows.misconceptions, [{ id: "m1", statement: "Heavier is faster.", point: 2, feedback: "Try it.", feedbackShown: true, feedbackProblems: [] }]);
  });

  test("no metadata gives no rows", () => {
    assert.deepStrictEqual(textMetadataRows({ ...textQ, metadata: {} }), { points: [], misconceptions: [] });
  });
});

describe("held-back reasons", () => {
  test("problemText turns the guard's codes into words, once each", () => {
    assert.equal(problemText(["digits", "leak", "digits"]), "it contains a number; it copies the answer");
    assert.equal(problemText([]), "");
    assert.equal(problemText(["something_new"]), "something_new");
  });

  test("heldBackReason only for a suggestion students don't get", () => {
    const metadata = meta();
    metadata.data.options[0] = { ...metadata.data.options[0], usable: false, problems: ["off_context_term"] };
    const q = { ...choiceQ, metadata };
    assert.equal(heldBackReason(q, 0), "it names a tool this simulation doesn't have");
    assert.equal(heldBackReason(q, 1), "");
    assert.equal(heldBackReason({ ...choiceQ, metadata: {} }, 0), "");
  });

  test("textMetadataRows carries the reasons", () => {
    const textQ = sampleForm.questions[2];
    const metadata = { status: "ok", data: { points: [{ id: 1, hint: "x", hint_usable: false, hint_problems: ["digits"] }], misconceptions: [] } };
    assert.deepStrictEqual(textMetadataRows({ ...textQ, metadata }).points[0].hintProblems, ["digits"]);
  });
});

describe("Use this", () => {
  test("is offered only while the metadata is up to date", () => {
    const q = { ...choiceQ, metadata: meta() };
    assert.equal(canUseSuggestion(q), true);
    assert.equal(canUseSuggestion({ ...q, metadataStale: true }), false);
    const edited = formReducer(savedForm(), updateQuestion(choiceQ.uid, { prompt: "changed" }));
    assert.equal(canUseSuggestion(edited.questions[0]), false);
  });
});
