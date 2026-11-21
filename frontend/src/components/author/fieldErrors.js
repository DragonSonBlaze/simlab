// Links an input to its validation error (from authoring/validate.js or the server).
// `errors` is a {field: message} map for one question, or for the challenge itself.

// The marker Save uses to find an input on the page: "challenge:title", "<question uid>:numeric.value".
export const fieldKey = (quid, field) => `${quid ?? "challenge"}:${field}`;

// Spread onto a TextField: red outline, the message as helper text, and the data-field marker.
// `helperText` is what shows when there's no error (e.g. a range hint).
export const errorProps = (errors, quid, field, helperText) => ({
  "data-field": fieldKey(quid, field),
  error: Boolean(errors[field]),
  helperText: errors[field] || helperText,
});

// Scrolls to the marked field and focuses its first input. A list-level field (e.g. "choice.correct")
// marks a wrapper, so this focuses the first input inside it.
const FOCUSABLE = 'input:not([aria-hidden="true"]), textarea, button, [tabindex="0"]';
const findMarked = (quid, field) => document.querySelector(`[data-field="${fieldKey(quid, field)}"]`);

export function focusField(quid, field) {
  // Server issues can name API fields no input carries ("answer", "sim_setup.friction"):
  // then go to the whole question card, which QuestionEditor marks as "question".
  const marked = findMarked(quid, field) || (quid && findMarked(quid, "question"));
  if (!marked) return;
  marked.scrollIntoView({ behavior: "smooth", block: "center" });
  const input = marked.matches(FOCUSABLE) ? marked : marked.querySelector(FOCUSABLE);
  input?.focus({ preventScroll: true }); // preventScroll: let the smooth scroll above do the moving
}
