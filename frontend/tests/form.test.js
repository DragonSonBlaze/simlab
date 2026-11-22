// Tests for the pure form logic (src/authoring/form.js and formReducer.js). Run: npm test
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  emptyForm,
  emptyOption,
  emptyQuestion,
  formFieldFor,
  fromAuthorChallenge,
  issuesFromDrf,
  parseNumber,
  stepsFromSetup,
  toPayload,
  answerTypesFor,
  parseSymbols,
} from "../src/authoring/form.js";
import {
  addQuestion,
  formReducer,
  moveQuestion,
  removeQuestion,
  saved,
  setField,
  setGoals,
  updateQuestion,
} from "../src/authoring/formReducer.js";
import sampleForm from "../src/authoring/sampleForm.js";

// The agreed API payload for the sample challenge: exactly what Save must send.
const expectedPayload = JSON.parse(readFileSync(new URL("./sample-payload.json", import.meta.url), "utf8"));

const [choiceQ, numericQ, textQ, algebraQ] = sampleForm.questions;
const sim = {
  parameters: [
    { name: "length", label: "Length 1", unit: "m" },
    { name: "gravity", label: "Gravity", unit: "m/s^2" },
  ],
};
// The sample with one question swapped for a changed copy.
const withQuestion = (index, patch) => ({
  ...sampleForm,
  questions: sampleForm.questions.map((q, i) => (i === index ? { ...q, ...patch } : q)),
});
const row = (param, value) => ({ uid: crypto.randomUUID(), param, value });

describe("toPayload", () => {
  test("the sample form gives the agreed payload", () => {
    assert.deepStrictEqual(toPayload(sampleForm), expectedPayload);
  });

  test("a % tolerance is converted to absolute using the value", () => {
    const form = withQuestion(1, { numeric: { ...numericQ.numeric, tolerance: "5", tol_mode: "pct" } });
    assert.equal(toPayload(form).questions[1].tolerance, 0.05895);
  });

  test("a % tolerance without a numeric value can't be converted, so it's null", () => {
    const form = withQuestion(1, { numeric: { ...numericQ.numeric, value: "", tolerance: "5", tol_mode: "pct" } });
    assert.equal(toPayload(form).questions[1].tolerance, null);
  });

  test("an empty number is null and junk is sent as-is for the server to reject", () => {
    const form = withQuestion(1, { numeric: { ...numericQ.numeric, value: "", tolerance: "abc" } });
    const q = toPayload(form).questions[1];
    assert.equal(q.answer, null);
    assert.equal(q.tolerance, "abc");
  });

  test("sim_setup: numbers become Numbers, text stays text, rows without a control are skipped", () => {
    const form = withQuestion(1, { setup_rows: [row("length", " 0.5 "), row("gravity", " Planet X "), row("", "7")] });
    assert.deepStrictEqual(toPayload(form).questions[1].sim_setup, { length: 0.5, gravity: "Planet X" });
  });

  test("choice: the correct option's uid becomes its index; none marked becomes null", () => {
    assert.equal(toPayload(sampleForm).questions[0].answer, 1);
    const form = withQuestion(0, { choice: { ...choiceQ.choice, correct: null } });
    assert.equal(toPayload(form).questions[0].answer, null);
  });

  test("text: blank references and criteria are dropped", () => {
    const form = withQuestion(2, { text: { references: ["model", " "], rubric: ["a", "", "b"] } });
    const q = toPayload(form).questions[2];
    assert.deepStrictEqual(q.answer, ["model"]);
    assert.equal(q.rubric, "a\nb");
  });

  test("id is sent only once a question has one", () => {
    assert.equal("id" in toPayload(sampleForm).questions[0], false);
    assert.equal(toPayload(withQuestion(0, { id: 12 })).questions[0].id, 12);
  });

  test("measured_with is sent only for a measure question", () => {
    assert.equal(toPayload(withQuestion(1, { kind: "experiment" })).questions[1].measured_with, undefined);
  });
});

describe("fromAuthorChallenge", () => {
  test("API data -> form -> payload gives the same payload back", () => {
    const apiQuestions = expectedPayload.questions.map((q, i) => ({ ...q, id: 10 + i, attempt_count: 0 }));
    const form = fromAuthorChallenge({ id: 7, status: "ready", ...expectedPayload, questions: apiQuestions });
    const withIds = expectedPayload.questions.map((q, i) => ({ ...q, id: 10 + i }));
    assert.deepStrictEqual(toPayload(form), { ...expectedPayload, questions: withIds });
  });

  test("a text answer stored as a single string becomes a one-item list", () => {
    const form = fromAuthorChallenge({
      id: 1,
      simulation: 1,
      title: "t",
      statement: "s",
      learning_goals: [],
      questions: [{ id: 3, order: 0, kind: "explain", answer_type: "text", prompt: "p", answer: "model", rubric: "" }],
    });
    assert.deepStrictEqual(form.questions[0].text, { references: ["model"], rubric: [""] });
    assert.deepStrictEqual(form.learning_goals, [""]);
  });
});

describe("fromAuthorChallenge with old or unfinished rows", () => {
  // The shape of the starter's placeholder challenge (id 1 in the dev DB).
  const placeholder = {
    id: 1,
    simulation: 1,
    title: "Challenge title",
    statement: "Problem statement.",
    learning_goals: ["Learning goal"],
    status: "ready",
    questions: [
      {
        id: 1, order: 1, kind: "", prompt: "Question.", setup_instructions: "Set-up steps.", sim_setup: {},
        answer_type: "", answer: null, tolerance: null, unit: "", choices: [], choice_feedback: [],
        rubric: "", measured_with: "", attempt_count: 0,
      },
    ],
  };

  test("an empty answer_type opens as text, with kind kept as (none)", () => {
    const q = fromAuthorChallenge(placeholder).questions[0];
    assert.equal(q.answer_type, "text");
    assert.equal(q.kind, "");
    assert.deepStrictEqual(q.text, { references: [""], rubric: [""] });
  });

  test("an unknown answer_type also opens as text", () => {
    const data = { ...placeholder, questions: [{ ...placeholder.questions[0], answer_type: "numeric_formula" }] };
    assert.equal(fromAuthorChallenge(data).questions[0].answer_type, "text");
  });

  test("the placeholder converts back to a payload without throwing", () => {
    const q = toPayload(fromAuthorChallenge(placeholder)).questions[0];
    assert.deepStrictEqual(q, {
      order: 0, kind: "", answer_type: "text", prompt: "Question.", setup_instructions: "Set-up steps.",
      sim_setup: {}, answer: [], rubric: "", wrong_answers: [], id: 1,
    });
  });

  test("a choice question with a null answer has no correct option", () => {
    const data = {
      ...placeholder,
      questions: [{ ...placeholder.questions[0], answer_type: "choice", choices: ["a", "b"], choice_feedback: [] }],
    };
    const q = fromAuthorChallenge(data).questions[0];
    assert.equal(q.choice.correct, null);
    assert.deepStrictEqual(q.choice.options.map((o) => [o.text, o.feedback]), [["a", ""], ["b", ""]]);
  });
});

describe("common wrong answers (numeric questions)", () => {
  const withWrong = (wrong_answers) => withQuestion(1, { numeric: { ...numericQ.numeric, wrong_answers } });
  const wrongRow = (value, feedback) => ({ uid: crypto.randomUUID(), value, feedback });

  test("values become Numbers, hints are trimmed, fully empty rows are dropped", () => {
    const form = withWrong([wrongRow(" 1.419 ", " Earth's gravity. "), wrongRow("", "  "), wrongRow("0.59", "Half a swing.")]);
    assert.deepStrictEqual(toPayload(form).questions[1].wrong_answers, [
      { value: 1.419, feedback: "Earth's gravity." },
      { value: 0.59, feedback: "Half a swing." },
    ]);
  });

  test("a non-numeric value is sent as-is, and a missing one as null, for the server to reject", () => {
    const form = withWrong([wrongRow("abc", "hint"), wrongRow("", "hint without a value")]);
    assert.deepStrictEqual(
      toPayload(form).questions[1].wrong_answers.map((w) => w.value),
      ["abc", null]
    );
  });

  test("choice and text questions send [] even if the hidden numeric block has rows", () => {
    const rows = [wrongRow("1", "hint")];
    const form = {
      ...sampleForm,
      questions: [
        { ...choiceQ, numeric: { ...choiceQ.numeric, wrong_answers: rows } },
        numericQ,
        { ...textQ, numeric: { ...textQ.numeric, wrong_answers: rows } },
      ],
    };
    const payload = toPayload(form);
    assert.deepStrictEqual(payload.questions[0].wrong_answers, []);
    assert.deepStrictEqual(payload.questions[2].wrong_answers, []);
  });

  test("loading turns them into string rows that convert back unchanged", () => {
    const apiQuestion = { ...expectedPayload.questions[1], id: 5, attempt_count: 0 };
    const q = fromAuthorChallenge({ ...expectedPayload, id: 1, questions: [apiQuestion] }).questions[0];
    assert.deepStrictEqual(q.numeric.wrong_answers.map((w) => [w.value, w.feedback]), [
      ["1.419", expectedPayload.questions[1].wrong_answers[0].feedback],
      ["0.59", expectedPayload.questions[1].wrong_answers[1].feedback],
    ]);
  });

  test("a numeric question saved without any (or before the field existed) gets one empty row to type into", () => {
    const { wrong_answers, ...withoutField } = expectedPayload.questions[1];
    for (const apiQuestion of [withoutField, { ...withoutField, wrong_answers: [] }]) {
      const form = fromAuthorChallenge({ ...expectedPayload, id: 1, questions: [{ ...apiQuestion, id: 5 }] });
      assert.equal(form.questions[0].numeric.wrong_answers.length, 1);
      assert.deepStrictEqual(toPayload(form).questions[0].wrong_answers, []);
    }
  });
});

describe("formFieldFor (server 400 field -> form input)", () => {
  const numericQuestion = { answer_type: "numeric" };
  const choiceQuestion = { answer_type: "choice" };
  const textQuestion = { answer_type: "text" };

  test("answer depends on the question's active answer type", () => {
    assert.equal(formFieldFor("answer", numericQuestion), "numeric.value");
    assert.equal(formFieldFor("answer", choiceQuestion), "choice.correct");
    assert.equal(formFieldFor("answer", textQuestion), "text.references");
    assert.equal(formFieldFor("answer.0", textQuestion), "text.references");
  });

  test("the other key fields map to their inputs", () => {
    assert.equal(formFieldFor("tolerance", numericQuestion), "numeric.tolerance");
    assert.equal(formFieldFor("unit", numericQuestion), "numeric.unit");
    assert.equal(formFieldFor("choices", choiceQuestion), "choice.options");
    assert.equal(formFieldFor("choice_feedback", choiceQuestion), "choice.options");
    assert.equal(formFieldFor("rubric", textQuestion), "text.rubric");
    assert.equal(formFieldFor("wrong_answers", numericQuestion), "numeric.wrong_answers");
    assert.equal(formFieldFor("wrong_answers.1.value", numericQuestion), "numeric.wrong_answers");
  });

  test("names the form already uses, and unknown names, pass through unchanged", () => {
    assert.equal(formFieldFor("prompt", textQuestion), "prompt");
    assert.equal(formFieldFor("setup_instructions", textQuestion), "setup_instructions");
    assert.equal(formFieldFor("sim_setup", textQuestion), "sim_setup");
    assert.equal(formFieldFor("id", textQuestion), "id");
    assert.equal(formFieldFor("answer", undefined), "answer"); // an index the form doesn't have
  });
});

describe("parseNumber", () => {
  test("empty is null, numbers parse, anything else stays trimmed text", () => {
    assert.equal(parseNumber(""), null);
    assert.equal(parseNumber("   "), null);
    assert.equal(parseNumber("0"), 0);
    assert.equal(parseNumber(" 1.5 "), 1.5);
    assert.equal(parseNumber("-2e3"), -2000);
    assert.equal(parseNumber(" abc "), "abc");
    assert.equal(parseNumber("1,5"), "1,5");
    assert.equal(parseNumber("Infinity"), "Infinity");
  });
});

describe("stepsFromSetup", () => {
  test("uses the sim card's labels, and adds units only to numbers", () => {
    assert.equal(stepsFromSetup(numericQ.setup_rows, sim), "Set Length 1 to 0.5 m. Set Gravity to Planet X.");
  });

  test("skips incomplete rows and falls back to the raw control name", () => {
    const rows = [row("length", ""), row("", "3"), row("friction", "Lots")];
    assert.equal(stepsFromSetup(rows, sim), "Set friction to Lots.");
  });
});

describe("issuesFromDrf", () => {
  test("flattens DRF's nested 400 body onto question indexes and field paths", () => {
    const body = {
      title: ["This field is required."],
      questions: [{}, { answer: ["A valid number is required."], choices: { 1: ["Bad."] } }],
    };
    assert.deepStrictEqual(issuesFromDrf(body), [
      { question: null, field: "title", message: "This field is required." },
      { question: 1, field: "answer", message: "A valid number is required." },
      { question: 1, field: "choices.1", message: "Bad." },
    ]);
  });
});

describe("formReducer", () => {
  test("move_question keeps each question's text with it, and ignores moves past the ends", () => {
    const moved = formReducer(sampleForm, moveQuestion(choiceQ.uid, 1));
    assert.deepStrictEqual(moved.questions.map((q) => q.uid), [numericQ.uid, choiceQ.uid, textQ.uid, algebraQ.uid]);
    assert.equal(moved.questions[1].prompt, choiceQ.prompt);
    assert.equal(formReducer(sampleForm, moveQuestion(choiceQ.uid, -1)), sampleForm);
  });

  test("switching answer type and back keeps the typed key", () => {
    let form = formReducer(sampleForm, updateQuestion(choiceQ.uid, { answer_type: "numeric" }));
    form = formReducer(form, updateQuestion(choiceQ.uid, { answer_type: "choice" }));
    assert.deepStrictEqual(form.questions[0].choice, choiceQ.choice);
  });

  test("saved sets the challenge id and puts question ids on the right questions by uid", () => {
    const uids = sampleForm.questions.map((q) => q.uid);
    let form = formReducer(sampleForm, addQuestion()); // added while the request ran: no id yet
    form = formReducer(form, moveQuestion(textQ.uid, -1)); // moved while the request ran
    form = formReducer(form, saved(42, [1, 2, 3, 4], uids));
    assert.equal(form.id, 42);
    assert.deepStrictEqual(form.questions.map((q) => q.id), [1, 3, 2, 4, null]);
  });

  test("add, remove, set_field and set_goals", () => {
    let form = formReducer(emptyForm(), addQuestion());
    assert.equal(form.questions.length, 2);
    assert.equal(form.questions[1].answer_type, "choice"); // numeric is frozen: new questions start as choice
    form = formReducer(form, removeQuestion(form.questions[0].uid));
    assert.equal(form.questions.length, 1);
    form = formReducer(form, setField("title", "Hi"));
    form = formReducer(form, setGoals(["a", "b"]));
    assert.equal(form.title, "Hi");
    assert.deepStrictEqual(form.learning_goals, ["a", "b"]);
  });

  test("never changes the state it was given", () => {
    const before = JSON.stringify(sampleForm);
    formReducer(sampleForm, updateQuestion(choiceQ.uid, { prompt: "changed" }));
    formReducer(sampleForm, saved(1, [9, 9, 9], sampleForm.questions.map((q) => q.uid)));
    assert.equal(JSON.stringify(sampleForm), before);
  });

  test("new questions and options get unique uids", () => {
    assert.notEqual(emptyQuestion().uid, emptyQuestion().uid);
    assert.notEqual(emptyOption().uid, emptyOption().uid);
  });
});

describe("algebra questions", () => {
  test("toPayload sends the LaTeX key and the symbols as a list", () => {
    const payload = toPayload(sampleForm).questions[3];
    assert.equal(payload.answer_type, "algebra");
    assert.equal(payload.answer, "\\frac{4\\pi^2 L}{T^2}");
    assert.deepStrictEqual(payload.symbols, ["L", "T"]);
    assert.equal("rubric" in payload, false);
  });

  test("parseSymbols splits on commas and drops blanks", () => {
    assert.deepStrictEqual(parseSymbols(" L ,T,, \\theta , "), ["L", "T", "\\theta"]);
    assert.deepStrictEqual(parseSymbols(""), []);
  });

  test("fromAuthorChallenge round trip", () => {
    const api = {
      id: 3, simulation: 1, title: "T", statement: "S", learning_goals: ["g"],
      questions: [{ id: 9, order: 0, kind: "explain", answer_type: "algebra", prompt: "p", setup_instructions: "s",
        answer: "2\\pi\\sqrt{L/g}", symbols: ["L", "g"] }],
    };
    const q = fromAuthorChallenge(api).questions[0];
    assert.deepStrictEqual(q.algebra, { latex: "2\\pi\\sqrt{L/g}", symbols: "L, g", aiKeyConfirmed: false });
    const back = toPayload(fromAuthorChallenge(api)).questions[0];
    assert.equal(back.answer, "2\\pi\\sqrt{L/g}");
    assert.deepStrictEqual(back.symbols, ["L", "g"]);
  });

  test("numeric is offered only to a question that already is numeric", () => {
    assert.deepStrictEqual(answerTypesFor("choice"), ["choice", "text", "algebra"]);
    assert.deepStrictEqual(answerTypesFor("numeric"), ["choice", "text", "algebra", "numeric"]);
    assert.equal(emptyQuestion().answer_type, "choice");
  });

  test("server errors on the key and the symbols map to the algebra inputs", () => {
    const algebraQuestion = { answer_type: "algebra" };
    assert.equal(formFieldFor("answer", algebraQuestion), "algebra.latex");
    assert.equal(formFieldFor("symbols", algebraQuestion), "algebra.symbols");
  });
});
