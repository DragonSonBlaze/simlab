import { parseNumber, parseSymbols } from "./form.js";

// Client-side checks run when Save is pressed, before any request. Pure functions, no React.
// All of these block saving. Whitespace-only counts as empty.
//
// Challenge: a sim is picked; title (max 255 chars, the DB limit); statement; at least one
//   learning goal; at least one question.
// Every question: prompt; set-up steps (PhET students can only follow the written steps);
//   set-up rows: a value needs a control, a control needs a value, no control twice.
//   Fully empty rows are fine (toPayload skips them).
// Only the ACTIVE answer type is checked; the other blocks are kept but ignored.
//   numeric: value is a number; tolerance is a number > 0 (and <= 100 in % mode); unit optional (max 50 chars);
//     common wrong answers: a row with a value or a hint needs both, the value is a number, at most 10 rows.
//   choice: at least 2 options; none empty; no duplicates (ignoring case); a correct one is marked.
//   text: a model answer (the first reference); at least one rubric criterion.
//   algebra: a reference answer in LaTeX; no symbol listed twice (the server checks the LaTeX with SymPy).
//
// The server re-checks everything on Save, and adds the non-blocking warnings
// (values out of range, controls not on the sim, hidden values in student text, etc.).
//
// Each issue: {quid, field, message}. quid = the question's uid (null = the challenge).
// `field` names the input, e.g. "numeric.tolerance" or "setup_rows.<row uid>.value", so the editor can mark it.

const MAX_TITLE = 255;
const MAX_UNIT = 50;
const MAX_WRONG_ANSWERS = 10;

const blank = (text) => !String(text ?? "").trim();

function checkChallenge(form, add) {
  if (!form.simulation) add("simulation", "Pick a simulation.");
  if (blank(form.title)) add("title", "Give the challenge a title.");
  else if (form.title.trim().length > MAX_TITLE) add("title", `The title is too long (max ${MAX_TITLE} characters).`);
  if (blank(form.statement)) add("statement", "Write the challenge statement.");
  if (form.learning_goals.every(blank)) add("learning_goals", "Add at least one learning goal.");
  if (form.questions.length === 0) add("questions", "Add at least one question.");
}

function checkSetupRows(rows, sim, add) {
  const label = (param) => sim?.parameters?.find((p) => p.name === param)?.label || param;
  const seen = new Set();
  for (const row of rows) {
    const field = `setup_rows.${row.uid}`;
    if (!row.param && blank(row.value)) continue; // an untouched row; toPayload skips it
    if (!row.param) {
      add(`${field}.param`, "Pick a control for this value.");
      continue;
    }
    if (seen.has(row.param)) add(`${field}.param`, `${label(row.param)} is already set in this question.`);
    seen.add(row.param);
    if (blank(row.value)) add(`${field}.value`, `Enter a value for ${label(row.param)}.`);
  }
}

function checkNumeric({ value, tolerance, tol_mode, unit, wrong_answers }, add) {
  const val = parseNumber(value);
  if (val === null) add("numeric.value", "Enter the correct value.");
  else if (typeof val !== "number") add("numeric.value", "The correct value must be a number (use a dot for decimals).");

  const tol = parseNumber(tolerance);
  if (tol === null) add("numeric.tolerance", "Enter a tolerance.");
  else if (typeof tol !== "number") add("numeric.tolerance", "The tolerance must be a number.");
  else if (tol <= 0) add("numeric.tolerance", "The tolerance must be greater than 0.");
  else if (tol_mode === "pct" && tol > 100) add("numeric.tolerance", "A % tolerance can't be more than 100%.");

  // The unit is optional: a count (loops, swings) has none.
  if (unit.trim().length > MAX_UNIT) add("numeric.unit", `The unit is too long (max ${MAX_UNIT} characters).`);

  checkWrongAnswers(wrong_answers, add);
}

// Fully empty rows are fine: toPayload drops them.
function checkWrongAnswers(rows, add) {
  const filled = rows.filter((row) => !blank(row.value) || !blank(row.feedback));
  for (const row of filled) {
    const field = `numeric.wrong_answers.${row.uid}`;
    if (blank(row.value)) add(`${field}.value`, "Enter the wrong value this hint is for.");
    else if (typeof parseNumber(row.value) !== "number") add(`${field}.value`, "The wrong answer must be a number.");
    if (blank(row.feedback)) add(`${field}.feedback`, "Write the hint a student sees for this wrong answer.");
  }
  if (filled.length > MAX_WRONG_ANSWERS) {
    add("numeric.wrong_answers", `At most ${MAX_WRONG_ANSWERS} common wrong answers.`);
  }
}

function checkChoice({ options, correct }, add) {
  if (options.length < 2) add("choice.options", "Add at least 2 options.");
  const seen = new Set();
  for (const option of options) {
    const field = `choice.options.${option.uid}.text`;
    const text = option.text.trim().toLowerCase();
    // An empty option is an error, not silently dropped: dropping it would shift the correct answer.
    if (!text) add(field, "Write this option's text, or remove the option.");
    else if (seen.has(text)) add(field, "Another option has the same text.");
    seen.add(text);
  }
  if (!options.some((o) => o.uid === correct)) add("choice.correct", "Mark the correct option.");
}

function checkText({ references, rubric }, add) {
  if (blank(references[0])) add("text.references", "Write the model answer (the first reference answer).");
  if (rubric.every(blank)) add("text.rubric", "Add at least one rubric criterion.");
}

function checkAlgebra({ latex, symbols }, add) {
  const list = parseSymbols(symbols);
  // An empty key is allowed when the symbols are listed: the AI derives it on Save (the server says if it's off).
  if (blank(latex) && list.length === 0) add("algebra.latex", "Write the reference answer in LaTeX, or list the symbols and leave it empty.");
  if (new Set(list).size !== list.length) add("algebra.symbols", "A symbol is listed twice.");
  // Whether the LaTeX reads, and uses only these symbols, is checked by the server (SymPy).
}

function checkQuestion(q, sim, add) {
  if (blank(q.prompt)) add("prompt", "Write the question's prompt.");
  if (blank(q.setup_instructions)) {
    add("setup_instructions", "Write the set-up steps. PhET students can only follow the written steps.");
  }
  checkSetupRows(q.setup_rows, sim, add);
  if (q.answer_type === "numeric") checkNumeric(q.numeric, add);
  if (q.answer_type === "choice") checkChoice(q.choice, add);
  if (q.answer_type === "text") checkText(q.text, add);
  if (q.answer_type === "algebra") checkAlgebra(q.algebra, add);
}

// Issues come out in page order (top to bottom), so the first one is the first field to fix.
export function validateForm(form, sim) {
  const issues = [];
  checkChallenge(form, (field, message) => issues.push({ quid: null, field, message }));
  for (const q of form.questions) {
    checkQuestion(q, sim, (field, message) => issues.push({ quid: q.uid, field, message }));
  }
  return issues;
}
