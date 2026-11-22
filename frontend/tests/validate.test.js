// Tests for the Save-time checks in src/authoring/validate.js. Run: npm test
// Each rule is broken once on the (valid) sample form and must give exactly that one error,
// on the right question and field.
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { emptyForm, emptyOption } from "../src/authoring/form.js";
import sampleForm from "../src/authoring/sampleForm.js";
import { validateForm } from "../src/authoring/validate.js";

const [choiceQ, numericQ, textQ, algebraQ] = sampleForm.questions;
const sim = { parameters: [{ name: "length", label: "Length 1", unit: "m" }] };

const withQuestion = (index, patch) => ({
  ...sampleForm,
  questions: sampleForm.questions.map((q, i) => (i === index ? { ...q, ...patch } : q)),
});
const numeric = (patch) => withQuestion(1, { numeric: { ...numericQ.numeric, ...patch } });
const choice = (patch) => withQuestion(0, { choice: { ...choiceQ.choice, ...patch } });
const text = (patch) => withQuestion(2, { text: { ...textQ.text, ...patch } });
const row = (param, value) => ({ uid: crypto.randomUUID(), param, value });

// Asserts the form has exactly one issue, at {quid, field}, and returns its message.
function onlyError(form, quid, field) {
  const issues = validateForm(form, sim);
  assert.deepStrictEqual(
    issues.map((i) => ({ quid: i.quid, field: i.field })),
    [{ quid, field }]
  );
  return issues[0].message;
}
const noErrors = (form) => assert.deepStrictEqual(validateForm(form, sim), []);

test("the sample form has no errors", () => noErrors(sampleForm));

describe("an empty form", () => {
  test("gives the challenge-level errors, then the empty question's", () => {
    const issues = validateForm(emptyForm(), sim);
    assert.deepStrictEqual(
      issues.filter((i) => i.quid === null).map((i) => i.field),
      ["simulation", "title", "statement", "learning_goals"]
    );
    // A new question is a choice question now (numeric is frozen): two empty options, none marked.
    assert.deepStrictEqual(
      issues.filter((i) => i.quid !== null).map((i) => i.field.replace(/options\.[^.]+\.text$/, "options.")),
      ["prompt", "setup_instructions", "choice.options.", "choice.options.", "choice.correct"]
    );
  });

  test("with no questions also says so", () => {
    const fields = validateForm({ ...emptyForm(), questions: [] }, sim).map((i) => i.field);
    assert.deepStrictEqual(fields, ["simulation", "title", "statement", "learning_goals", "questions"]);
  });
});

describe("challenge rules", () => {
  test("a simulation is picked", () => onlyError({ ...sampleForm, simulation: null }, null, "simulation"));
  test("title: whitespace only is empty", () => onlyError({ ...sampleForm, title: "   " }, null, "title"));
  test("title: 256 characters is too long", () => onlyError({ ...sampleForm, title: "x".repeat(256) }, null, "title"));
  test("title: 255 characters is fine", () => noErrors({ ...sampleForm, title: "x".repeat(255) }));
  test("statement: whitespace only is empty", () => onlyError({ ...sampleForm, statement: " \n " }, null, "statement"));
  test("at least one non-blank learning goal", () =>
    onlyError({ ...sampleForm, learning_goals: ["", "  "] }, null, "learning_goals"));
  test("at least one question", () => onlyError({ ...sampleForm, questions: [] }, null, "questions"));
});

describe("rules for every question", () => {
  test("prompt: whitespace only is empty", () => onlyError(withQuestion(1, { prompt: "  " }), numericQ.uid, "prompt"));
  test("set-up steps are required", () =>
    onlyError(withQuestion(1, { setup_instructions: "" }), numericQ.uid, "setup_instructions"));

  test("set-up row: a value with no control", () => {
    const bad = row("", "0.7");
    onlyError(withQuestion(1, { setup_rows: [...numericQ.setup_rows, bad] }), numericQ.uid, `setup_rows.${bad.uid}.param`);
  });

  test("set-up row: a control with no value (names the control)", () => {
    const bad = row("length", " ");
    const message = onlyError(
      withQuestion(1, { setup_rows: [numericQ.setup_rows[1], bad] }),
      numericQ.uid,
      `setup_rows.${bad.uid}.value`
    );
    assert.match(message, /Length 1/);
  });

  test("set-up row: the same control twice flags the second row", () => {
    const bad = row("length", "0.7");
    onlyError(withQuestion(1, { setup_rows: [...numericQ.setup_rows, bad] }), numericQ.uid, `setup_rows.${bad.uid}.param`);
  });

  test("set-up row: a fully empty row is fine", () =>
    noErrors(withQuestion(1, { setup_rows: [...numericQ.setup_rows, row("", "")] })));
});

describe("numeric key", () => {
  test("value is required", () => onlyError(numeric({ value: "" }), numericQ.uid, "numeric.value"));
  test("value must be a number (comma decimal)", () => onlyError(numeric({ value: "1,18" }), numericQ.uid, "numeric.value"));
  test("value must be finite", () => onlyError(numeric({ value: "Infinity" }), numericQ.uid, "numeric.value"));
  test("tolerance is required", () => onlyError(numeric({ tolerance: " " }), numericQ.uid, "numeric.tolerance"));
  test("tolerance must be a number", () => onlyError(numeric({ tolerance: "abc" }), numericQ.uid, "numeric.tolerance"));
  test("tolerance can't be 0", () => onlyError(numeric({ tolerance: "0" }), numericQ.uid, "numeric.tolerance"));
  test("tolerance can't be negative", () => onlyError(numeric({ tolerance: "-0.05" }), numericQ.uid, "numeric.tolerance"));
  test("% tolerance can't be over 100", () =>
    onlyError(numeric({ tolerance: "150", tol_mode: "pct" }), numericQ.uid, "numeric.tolerance"));
  test("% tolerance of exactly 100 is fine", () => noErrors(numeric({ tolerance: "100", tol_mode: "pct" })));
  test("an absolute tolerance over 100 is fine", () => noErrors(numeric({ tolerance: "150", tol_mode: "abs" })));
  test("unit is optional (a count has none)", () => noErrors(numeric({ unit: "  " })));
  test("unit: 51 characters is too long", () => onlyError(numeric({ unit: "u".repeat(51) }), numericQ.uid, "numeric.unit"));
});

describe("common wrong answers (numeric only)", () => {
  const wrongRow = (value, feedback) => ({ uid: crypto.randomUUID(), value, feedback });
  const withWrong = (rows) => numeric({ wrong_answers: rows });

  test("the sample's two rows are fine", () => noErrors(sampleForm));
  test("a fully empty row is fine", () => noErrors(withWrong([wrongRow(" ", "")])));
  test("no rows at all is fine", () => noErrors(withWrong([])));

  test("a value needs a hint", () => {
    const bad = wrongRow("1.419", "  ");
    onlyError(withWrong([bad]), numericQ.uid, `numeric.wrong_answers.${bad.uid}.feedback`);
  });

  test("a hint needs a value", () => {
    const bad = wrongRow("", "Check the gravity menu.");
    onlyError(withWrong([bad]), numericQ.uid, `numeric.wrong_answers.${bad.uid}.value`);
  });

  test("the value must be a finite number", () => {
    for (const value of ["1,4", "abc", "Infinity"]) {
      const bad = wrongRow(value, "hint");
      onlyError(withWrong([bad]), numericQ.uid, `numeric.wrong_answers.${bad.uid}.value`);
    }
  });

  test("at most 10 filled rows (empty ones don't count)", () => {
    const rows = (n) => Array.from({ length: n }, (_, i) => wrongRow(String(i + 2), `hint ${i}`));
    noErrors(withWrong([...rows(10), wrongRow("", "")]));
    onlyError(withWrong(rows(11)), numericQ.uid, "numeric.wrong_answers");
  });
});

describe("choice key", () => {
  const [first, second, third] = choiceQ.choice.options;

  test("at least 2 options", () => onlyError(choice({ options: [second] }), choiceQ.uid, "choice.options"));

  test("an option with empty text is an error, not dropped", () => {
    const blank = { ...emptyOption(), feedback: "has feedback" };
    onlyError(choice({ options: [...choiceQ.choice.options, blank] }), choiceQ.uid, `choice.options.${blank.uid}.text`);
  });

  test("duplicate option text, ignoring case and spaces, flags the later one", () => {
    const duplicate = { ...emptyOption(), text: "  it STAYS the same " };
    onlyError(
      choice({ options: [...choiceQ.choice.options, duplicate] }),
      choiceQ.uid,
      `choice.options.${duplicate.uid}.text`
    );
  });

  test("a correct option is marked", () => onlyError(choice({ correct: null }), choiceQ.uid, "choice.correct"));
  test("removing the correct option counts as none marked", () =>
    onlyError(choice({ options: [first, third] }), choiceQ.uid, "choice.correct"));
  test("feedback is optional", () =>
    noErrors(choice({ options: choiceQ.choice.options.map((o) => ({ ...o, feedback: "" })) })));
});

describe("text key", () => {
  test("the model answer (first reference) is required", () =>
    onlyError(text({ references: [" ", "a second one"] }), textQ.uid, "text.references"));
  test("at least one non-blank rubric criterion", () =>
    onlyError(text({ rubric: ["", "  "] }), textQ.uid, "text.rubric"));
});

test("junk in the inactive answer-type blocks is ignored", () => {
  const junkWrong = [{ uid: "w1", value: "abc", feedback: "" }];
  const junkNumeric = { value: "abc", tolerance: "-5", tol_mode: "pct", unit: "", wrong_answers: junkWrong };
  const junkChoice = { options: [emptyOption()], correct: null };
  const junkText = { references: [""], rubric: [""] };
  noErrors({
    ...sampleForm,
    questions: [
      { ...choiceQ, numeric: junkNumeric, text: junkText },
      { ...numericQ, choice: junkChoice, text: junkText },
      { ...textQ, numeric: junkNumeric, choice: junkChoice },
    ],
  });
});

describe("algebra rules", () => {
  const algebra = (patch) => withQuestion(3, { algebra: { ...algebraQ.algebra, ...patch } });

  test("a reference answer is required only when no symbols are listed (else the AI derives it)", () => {
    assert.equal(
      onlyError(algebra({ latex: "  ", symbols: "" }), algebraQ.uid, "algebra.latex"),
      "Write the reference answer in LaTeX, or list the symbols and leave it empty."
    );
    noErrors(algebra({ latex: "  ", symbols: "L, T" }));
  });

  test("no symbol twice", () => {
    assert.equal(onlyError(algebra({ symbols: "L, T, L" }), algebraQ.uid, "algebra.symbols"), "A symbol is listed twice.");
  });

  test("no symbols, or odd LaTeX, is left to the server", () => {
    noErrors(algebra({ symbols: "" }));
    noErrors(algebra({ latex: "\\frac{L}{" }));
  });
});
