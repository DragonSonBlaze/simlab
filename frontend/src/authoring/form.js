// Pure functions for the author form. No React here, so they can be tested with plain node.
// The form is shaped for the UI; toPayload / fromAuthorChallenge translate to and from the API.

export const uid = () => crypto.randomUUID();

export const KINDS = ["predict", "experiment", "measure", "explain"];
export const ANSWER_TYPES = ["numeric", "choice", "text"];

export const emptyOption = () => ({ uid: uid(), text: "", feedback: "" });
export const emptySetupRow = () => ({ uid: uid(), param: "", value: "" });

// Every question carries all three key blocks, so switching answer_type never loses typed work.
export const emptyQuestion = (answer_type = "numeric") => ({
  uid: uid(),
  id: null,
  attempt_count: 0,
  kind: "measure",
  answer_type,
  prompt: "",
  setup_instructions: "",
  setup_rows: [],
  measured_with: "",
  numeric: { value: "", tolerance: "", tol_mode: "abs", unit: "" },
  // `correct` holds the option's uid, not its index, so removing an earlier option can't move the right answer.
  choice: { options: [emptyOption(), emptyOption()], correct: null },
  text: { references: [""], rubric: [""] },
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

function answerKeyPayload(q) {
  if (q.answer_type === "numeric") {
    return { answer: parseNumber(q.numeric.value), tolerance: absoluteTolerance(q.numeric), unit: q.numeric.unit.trim() };
  }
  if (q.answer_type === "choice") {
    const index = q.choice.options.findIndex((o) => o.uid === q.choice.correct);
    return {
      choices: q.choice.options.map((o) => o.text.trim()),
      answer: index === -1 ? null : index,
      choice_feedback: q.choice.options.map((o) => o.feedback.trim()),
    };
  }
  // text: references[0] is the model answer; the rubric column is text, one criterion per line.
  return { answer: nonEmpty(q.text.references), rubric: nonEmpty(q.text.rubric).join("\n") };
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
  const base = emptyQuestion(q.answer_type);
  const question = {
    ...base,
    id: q.id,
    attempt_count: q.attempt_count ?? 0,
    kind: q.kind,
    prompt: q.prompt ?? "",
    setup_instructions: q.setup_instructions ?? "",
    setup_rows: Object.entries(q.sim_setup ?? {}).map(([param, value]) => ({ uid: uid(), param, value: asText(value) })),
    measured_with: q.measured_with ?? "",
  };
  if (q.answer_type === "numeric") {
    question.numeric = { value: asText(q.answer), tolerance: asText(q.tolerance), tol_mode: "abs", unit: q.unit ?? "" };
  } else if (q.answer_type === "choice") {
    const options = (q.choices ?? []).map((text, i) => ({ uid: uid(), text, feedback: q.choice_feedback?.[i] ?? "" }));
    question.choice = { options, correct: options[q.answer]?.uid ?? null };
  } else if (q.answer_type === "text") {
    const references = typeof q.answer === "string" ? [q.answer] : q.answer ?? [];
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

// Only the obvious blockers, to skip a pointless request. Everything else is the server's job.
// Same shape as server warnings: {question: index or null, field, message}.
export function requiredErrors(form) {
  const errors = [];
  if (!form.simulation) errors.push({ question: null, field: "simulation", message: "Pick a simulation." });
  if (!form.title.trim()) errors.push({ question: null, field: "title", message: "Give the challenge a title." });
  if (form.questions.length === 0) errors.push({ question: null, field: "questions", message: "Add at least one question." });
  form.questions.forEach((q, i) => {
    if (!q.prompt.trim()) errors.push({ question: i, field: "prompt", message: "Write the question's prompt." });
  });
  return errors;
}

// Flattens DRF's nested 400 body into the same {question, field, message} list.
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
