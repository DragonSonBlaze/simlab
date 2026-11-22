// Pure helpers for the Results page. No React here, so they can be tested with plain node.

const isNumber = (x) => typeof x === "number" && Number.isFinite(x);

// A share as a whole percent: (5, 12) -> "42%"; nothing to divide by -> "–".
export const percent = (count, total) => (total > 0 ? `${Math.round((count / total) * 100)}%` : "–");

// A 0–1 score out of 10, as students see it: 0.6667 -> "6.7/10"; null -> "–".
export const outOf10 = (score) => (isNumber(score) ? `${Number((score * 10).toFixed(1))}/10` : "–");

// The headline numbers for one question.
export function summary(q) {
  return [
    { label: "Answers", value: String(q.attempts ?? 0) },
    { label: "Correct", value: q.attempts ? `${q.correct} (${percent(q.correct, q.attempts)})` : "–" },
    { label: "Average score", value: outOf10(q.average_score) },
    { label: "Not graded", value: String((q.attempts ?? 0) - (q.graded ?? 0)) },
  ];
}

// Multiple choice: one row per option, with its share of the valid picks and a 0–1 bar length
// relative to the most-picked option (so the longest bar fills the track).
export function optionRows(q) {
  const options = q.options ?? [];
  const picks = options.reduce((sum, o) => sum + o.count, 0);
  const most = Math.max(1, ...options.map((o) => o.count));
  return options.map((o) => ({
    key: o.index,
    label: `Option ${o.index + 1}`,
    text: o.text,
    count: o.count,
    share: percent(o.count, picks),
    length: o.count / most,
    isCorrect: o.is_correct,
  }));
}

// Scores out of 10 as columns: heights relative to the tallest; only the tallest is labelled
// (the axis, tooltip and table carry the rest).
export function scoreColumns(q) {
  const rows = q.score_distribution ?? [];
  const most = Math.max(0, ...rows.map((r) => r.count));
  return rows.map((r) => ({
    key: r.score,
    label: String(r.score),
    count: r.count,
    height: most ? r.count / most : 0,
    labelled: most > 0 && r.count === most,
  }));
}

// The class overview at the top of the page: one row per question, the average across the questions
// that have graded answers, and the question with the lowest average (where the class struggled most).
export function overview(questions = []) {
  const rows = questions.map((q) => ({
    id: q.id,
    number: q.number,
    type: q.answer_type || "–",
    answers: q.attempts ?? 0,
    correct: q.attempts ? percent(q.correct, q.attempts) : "–",
    average: outOf10(q.average_score),
    needsReview: q.needs_review ?? 0,
  }));
  const scored = questions.filter((q) => isNumber(q.average_score));
  const mean = scored.length ? scored.reduce((sum, q) => sum + q.average_score, 0) / scored.length : null;
  const lowest = scored.length ? scored.reduce((low, q) => (q.average_score < low.average_score ? q : low)) : null;
  return {
    rows,
    tiles: [
      { label: "Answers", value: String(rows.reduce((sum, r) => sum + r.answers, 0)) },
      { label: "Average across questions", value: outOf10(mean) },
      { label: "Lowest average", value: lowest ? `Question ${lowest.number} (${outOf10(lowest.average_score)})` : "–" },
      { label: "Need review", value: String(rows.reduce((sum, r) => sum + r.needsReview, 0)) },
    ],
  };
}
