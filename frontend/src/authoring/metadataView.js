// Pure helpers for showing a question's metadata (the AI check made on Save) in the editor.
// No React here, so they can be tested with plain node.

const STATUSES = ["off", "ok", "failed"];

// "none" | "off" | "ok" | "failed" | "stale"
export function metadataStatus(q) {
  const status = q.metadata?.status;
  if (!STATUSES.includes(status)) return "none";
  return q.metadataStale ? "stale" : status;
}

const correctIndex = (q) => q.choice.options.findIndex((o) => o.uid === q.choice.correct);

// What a student who picks option `optionIndex` will see, in the same order as the server's
// grading/choice.py: the author's feedback → else the AI's checked suggestion → else a generic message.
// The AI's text counts only when the check ran, the AI's own pick matches the key and it passed the code checks.
export function studentFeedbackFor(q, optionIndex) {
  const own = q.choice.options[optionIndex]?.feedback?.trim();
  if (own) return { source: "author", text: own };

  const meta = q.metadata ?? {};
  const data = meta.data ?? {};
  const option = data.options?.[optionIndex];
  const suggestion = typeof option?.suggested_feedback === "string" ? option.suggested_feedback.trim() : "";
  if (
    meta.status === "ok" &&
    data.agrees === true &&
    data.model_pick === correctIndex(q) &&
    option?.usable === true &&
    suggestion
  ) {
    return { source: "ai", text: suggestion };
  }
  return { source: "generic", text: "" };
}

// A written-answer question's metadata, lined up with its rubric for the editor's panel.
// hintShown / feedbackShown: what students may read (the server's checks marked it usable).
export function textMetadataRows(q) {
  const data = q.metadata?.data ?? {};
  const rubric = (q.text?.rubric ?? []).map((line) => line.trim()).filter(Boolean);
  const points = (data.points ?? []).map((p, i) => ({
    id: p.id ?? i + 1,
    text: rubric[i] ?? "",
    partialIf: p.partial_if || "",
    notEnough: p.not_enough || "",
    hint: p.hint || "",
    hintShown: p.hint_usable === true,
  }));
  const misconceptions = (data.misconceptions ?? []).map((m) => ({
    id: m.id,
    statement: m.statement || "",
    point: m.breaks_point,
    feedback: m.feedback || "",
    feedbackShown: m.feedback_usable === true,
  }));
  return { points, misconceptions };
}
