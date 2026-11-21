// Pure helpers for the teacher's Review page. No React here, so they can be tested with plain node.

// What the student submitted, as text: answers are stored as JSON (a string, a number or an option index).
export function responseText(response) {
  if (response === null || response === undefined) return "(empty)";
  const text = typeof response === "string" ? response : JSON.stringify(response);
  return text.trim() ? text : "(empty)";
}

// The grade the student saw: 0.8333 -> "8.3/10"; null -> "not graded".
export function scoreText(score) {
  if (typeof score !== "number" || !Number.isFinite(score)) return "not graded";
  return `${Number((score * 10).toFixed(1))}/10`;
}

// The notice on the author list: "1 answer needs review", "3 answers need review"; "" for none.
export function openCountText(count) {
  if (!count) return "";
  return count === 1 ? "1 answer needs review" : `${count} answers need review`;
}
