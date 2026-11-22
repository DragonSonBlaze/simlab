// Pure functions for the author form. No React here, so they can be tested with plain node.
// The form is shaped for the UI; toPayload / fromAuthorChallenge translate to and from the API.

export const uid = () => crypto.randomUUID();

export const KINDS = ["predict", "experiment", "measure", "explain"];
export const ANSWER_TYPES = ["numeric", "choice", "text", "algebra"];
// What a question can be switched to. Numeric is frozen (algebra replaced it), so it's offered only
// to a question that already is numeric; the server still grades those.
export const NEW_ANSWER_TYPES = ["choice", "text", "algebra"];
export const answerTypesFor = (current) =>
  NEW_ANSWER_TYPES.includes(current) ? NEW_ANSWER_TYPES : [...NEW_ANSWER_TYPES, current];

// "L, T, \theta" -> ["L", "T", "\theta"]: the symbols an algebra answer may use, as LaTeX.
export const parseSymbols = (text) =>
  String(text ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

export const emptyOption = () => ({ uid: uid(), text: "", feedback: "" });
export const emptySetupRow = () => ({ uid: uid(), param: "", value: "" });
// A wrong answer the author expects on a numeric question, with the hint a student gets for it.
export const emptyWrongAnswer = () => ({ uid: uid(), value: "", feedback: "" });

// Every question carries all three key blocks, so switching answer_type never loses typed work.
export const emptyQuestion = (answer_type = "choice") => ({
  uid: uid(),
  id: null,
  attempt_count: 0,
  kind: "measure",
  answer_type,
  prompt: "",
  setup_instructions: "",
  setup_rows: [],
  measured_with: "",
  // One empty wrong-answer row to start with, so the author sees the option (empty rows are never sent).
  numeric: { value: "", tolerance: "", tol_mode: "abs", unit: "", wrong_answers: [emptyWrongAnswer()] },
  // `correct` holds the option's uid, not its index, so removing an earlier option can't move the right answer.
  choice: { options: [emptyOption(), emptyOption()], correct: null },
  text: { references: [""], rubric: [""] },
  // The reference answer in LaTeX, and the symbols an answer may use, typed as "L, T". Empty LaTeX:
  // the AI derives the key on Save. aiKeyConfirmed: the author ticked "I've checked this AI-written key".
  algebra: { latex: "", symbols: "", aiKeyConfirmed: false },
  // Made by the server on Save (the AI check); shown to the author, never sent back.
  metadata: {},
  metadataStale: false, // edited since the last AI check, in a way that makes the next Save re-run it
});

export const emptyForm = () => ({
  id: null,
  simulation: null,
  title: "",
  statement: "",
  learning_goals: [""],
  questions: [emptyQuestion()],
});

// "" -> null, "1.5" -> 1.5, "abc" -> "abc". Text that isn't a number goes to the server as-is,
// so the server returns the field error. (Careful: Number("") is 0, hence the explicit check.)
export function parseNumber(text) {
  const s = String(text ?? "").trim();
  if (s === "") return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : s;
}

const nonEmpty = (list) => list.map((s) => s.trim()).filter(Boolean);

// Rows -> {param: value}. Numbers become Numbers; anything else stays a trimmed string ("Planet X").
function simSetupFromRows(rows) {
  const setup = {};
  for (const row of rows) {
    if (!row.param) continue;
    setup[row.param] = parseNumber(row.value) ?? "";
  }
  return setup;
}

// The API stores only an absolute tolerance, so a % tolerance is converted using the answer value.
function absoluteTolerance({ value, tolerance, tol_mode }) {
  const tol = parseNumber(tolerance);
  if (tol_mode !== "pct" || typeof tol !== "number") return tol;
  const val = parseNumber(value);
  if (typeof val !== "number") return null; // can't convert without a value; the answer's own error says why
  return Number(((Math.abs(val) * tol) / 100).toPrecision(6)); // toPrecision trims float noise like 0.0589500001
}

// Fully empty rows are dropped. A value that isn't a number is sent as-is, so the server returns the error.
function wrongAnswersPayload(rows) {
  return rows
    .filter((row) => row.value.trim() || row.feedback.trim())
    .map((row) => ({ value: parseNumber(row.value), feedback: row.feedback.trim() }));
}

function answerKeyPayload(q) {
  if (q.answer_type === "numeric") {
    return {
      answer: parseNumber(q.numeric.value),
      tolerance: absoluteTolerance(q.numeric),
      unit: q.numeric.unit.trim(),
      wrong_answers: wrongAnswersPayload(q.numeric.wrong_answers),
    };
  }
  if (q.answer_type === "choice") {
    const index = q.choice.options.findIndex((o) => o.uid === q.choice.correct);
    return {
      choices: q.choice.options.map((o) => o.text.trim()),
      answer: index === -1 ? null : index,
      choice_feedback: q.choice.options.map((o) => o.feedback.trim()),
      wrong_answers: [], // only numeric questions have them
    };
  }
  if (q.answer_type === "algebra") {
    const key = { answer: q.algebra.latex.trim(), symbols: parseSymbols(q.algebra.symbols), wrong_answers: [] };
    // Write-only: the server stores the confirmation in the metadata, while the key is still the AI's.
    return q.algebra.aiKeyConfirmed ? { ...key, ai_key_confirmed: true } : key;
  }
  // text: references[0] is the model answer; the rubric column is text, one criterion per line.
  return { answer: nonEmpty(q.text.references), rubric: nonEmpty(q.text.rubric).join("\n"), wrong_answers: [] };
}

function questionPayload(q, order) {
  const payload = {
    order,
    kind: q.kind,
    answer_type: q.answer_type,
    prompt: q.prompt.trim(),
    setup_instructions: q.setup_instructions.trim(),
    sim_setup: simSetupFromRows(q.setup_rows),
    ...answerKeyPayload(q), // only the active answer type's key
  };
  if (q.id !== null) payload.id = q.id; // lets the server update in place and keep student attempts
  if (q.kind === "measure" && q.measured_with) payload.measured_with = q.measured_with;
  return payload;
}

// What the AI check depends on, mirroring the server's source_hash (backend/challenges/metadata/common.py):
// kind, prompt, set-up, options and key. Option feedback isn't in it, so editing feedback (or "Use this")
// doesn't make the metadata stale, and the server doesn't re-run the check for it either.
export function metadataSource(q) {
  // ai_key_confirmed isn't in the server's hash either: ticking it never re-runs the check.
  const { order, measured_with, choice_feedback, wrong_answers, id, ai_key_confirmed, ...source } = questionPayload(q, 0);
  return JSON.stringify(source);
}

// Never includes `metadata`: the server makes it, and ignores any a client sends.
export function toPayload(form) {
  return {
    simulation: form.simulation,
    title: form.title.trim(),
    statement: form.statement.trim(),
    learning_goals: nonEmpty(form.learning_goals),
    questions: form.questions.map(questionPayload),
  };
}

const asText = (value) => (value === null || value === undefined ? "" : String(value));
const orBlank = (list) => (list.length ? list : [""]);

function questionFromApi(q) {
  // Older rows (like the starter's placeholder) have answer_type "" or something unknown.
  // "text" is the safest editor for them: it shows the prompt and asks for a model answer and rubric.
  const answer_type = ANSWER_TYPES.includes(q.answer_type) ? q.answer_type : "text";
  const question = {
    ...emptyQuestion(answer_type),
    id: q.id,
    attempt_count: q.attempt_count ?? 0,
    kind: q.kind ?? "", // "" is allowed: the Kind dropdown shows it as "(none)"
    prompt: q.prompt ?? "",
    setup_instructions: q.setup_instructions ?? "",
    setup_rows: Object.entries(q.sim_setup ?? {}).map(([param, value]) => ({ uid: uid(), param, value: asText(value) })),
    measured_with: q.measured_with ?? "",
    metadata: q.metadata ?? {},
  };
  if (answer_type === "numeric") {
    const wrong = (q.wrong_answers ?? []).map((w) => ({ uid: uid(), value: asText(w.value), feedback: w.feedback ?? "" }));
    question.numeric = {
      value: asText(q.answer),
      tolerance: asText(q.tolerance),
      tol_mode: "abs",
      unit: q.unit ?? "",
      wrong_answers: wrong.length ? wrong : [emptyWrongAnswer()], // keep one row to type into
    };
  } else if (answer_type === "algebra") {
    question.algebra = {
      latex: typeof q.answer === "string" ? q.answer : "",
      symbols: (q.symbols ?? []).join(", "),
      aiKeyConfirmed: false,
    };
  } else if (answer_type === "choice") {
    const options = (q.choices ?? []).map((text, i) => ({ uid: uid(), text, feedback: q.choice_feedback?.[i] ?? "" }));
    question.choice = { options, correct: options[q.answer]?.uid ?? null };
  } else {
    // A text answer may be a list or a single string; anything else (e.g. null) means no answer yet.
    const references = typeof q.answer === "string" ? [q.answer] : Array.isArray(q.answer) ? q.answer : [];
    question.text = { references: orBlank(references), rubric: orBlank((q.rubric ?? "").split("\n").filter(Boolean)) };
  }
  return question;
}

export function fromAuthorChallenge(data) {
  return {
    id: data.id,
    simulation: data.simulation,
    title: data.title ?? "",
    statement: data.statement ?? "",
    learning_goals: orBlank(data.learning_goals ?? []),
    questions: [...(data.questions ?? [])].sort((a, b) => a.order - b.order).map(questionFromApi),
  };
}

// Prose steps from the rows, using the sim card's labels and units: "Set Length 1 to 0.5 m."
export function stepsFromSetup(rows, sim) {
  return rows
    .filter((row) => row.param && row.value.trim())
    .map((row) => {
      const card = sim?.parameters?.find((p) => p.name === row.param);
      const value = row.value.trim();
      const unit = card?.unit && typeof parseNumber(value) === "number" ? ` ${card.unit}` : "";
      return `Set ${card?.label || row.param} to ${value}${unit}.`;
    })
    .join(" ");
}

// Flattens DRF's nested 400 body into {question: index or null, field, message}, the shape of server warnings.
// e.g. {"questions": [{}, {"answer": ["A valid number is required."]}]} -> question 1, field "answer".
export function issuesFromDrf(data) {
  const found = [];
  const walk = (value, path) => {
    if (typeof value === "string") found.push({ path, message: value });
    else if (Array.isArray(value)) value.forEach((v, i) => (typeof v === "string" ? walk(v, path) : walk(v, [...path, i])));
    else if (value && typeof value === "object") Object.entries(value).forEach(([k, v]) => walk(v, [...path, k]));
  };
  walk(data, []);
  return found.map(({ path, message }) => {
    const index = Number(path[1]);
    if (path[0] === "questions" && path.length > 1 && Number.isInteger(index)) {
      return { question: index, field: path.slice(2).join("."), message };
    }
    return { question: null, field: path.join("."), message };
  });
}

// Server 400s name API fields ("answer", "tolerance"); the form's inputs are named differently.
// Translating them lets the issues dialog jump to, and outline, the right input.
// `question` is the form question the error belongs to (its active answer type decides what "answer" means).
// Unknown names (sim_setup, id...) are returned as they are; the dialog then jumps to the question card.
const ANSWER_FIELD = { numeric: "numeric.value", choice: "choice.correct", text: "text.references", algebra: "algebra.latex" };
const API_TO_FORM = {
  tolerance: "numeric.tolerance",
  unit: "numeric.unit",
  wrong_answers: "numeric.wrong_answers",
  choices: "choice.options",
  choice_feedback: "choice.options",
  rubric: "text.rubric",
  symbols: "algebra.symbols",
};

export function formFieldFor(apiField, question) {
  const name = apiField.split(".")[0]; // "answer.0" (one item of a text answer list) -> "answer"
  if (name === "answer") return ANSWER_FIELD[question?.answer_type] ?? apiField;
  return API_TO_FORM[name] ?? apiField;
}
