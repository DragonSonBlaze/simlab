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
    hintProblems: p.hint_problems ?? [],
  }));
  const misconceptions = (data.misconceptions ?? []).map((m) => ({
    id: m.id,
    statement: m.statement || "",
    point: m.breaks_point,
    feedback: m.feedback || "",
    feedbackShown: m.feedback_usable === true,
    feedbackProblems: m.feedback_problems ?? [],
  }));
  return { points, misconceptions };
}

// Why the output guard held an AI text back, in words (codes from backend guardrails/output.py).
export const PROBLEM_LABELS = {
  empty: "it's empty",
  too_long: "it's too long",
  too_short: "it's too short",
  too_many_sentences: "it has too many sentences",
  markup: "it contains code or markup",
  gibberish: "it looks garbled",
  profanity: "it contains a swear word",
  person_judgement: "it praises or blames the student",
  ai_self_reference: "it talks about itself or its instructions",
  backstage: "it mentions something students never see",
  hidden_number: "it contains a hidden value",
  digits: "it contains a number",
  math: "it contains maths symbols",
  option_reference: "it refers to an option by number",
  verdict_contradiction: "it says right where it should say wrong (or the reverse)",
  leak: "it copies the answer",
  off_context_term: "it names a tool this simulation doesn't have",
  moderation_flagged: "the moderation check flagged it",
  moderation_unavailable: "the moderation check couldn't run",
  injection_in_question: "the question's text looks like instructions to the AI",
  formula_in_words: "it spells out a formula in words",
};

// "contains a number; copies the answer", or "" when there's no reason to give.
export const problemText = (problems = []) =>
  [...new Set(problems)].map((code) => PROBLEM_LABELS[code] ?? code).join("; ");

// Why a choice option's AI suggestion doesn't reach students, or "" (no suggestion, or it does).
export function heldBackReason(q, optionIndex) {
  const option = q.metadata?.data?.options?.[optionIndex];
  if (q.metadata?.status !== "ok" || !option || option.usable) return "";
  return problemText(option.problems);
}

// "Use this" only on a suggestion that still matches the question: after an edit the question,
// options or key may have changed, so the old suggestion is re-checked on the next Save instead.
export const canUseSuggestion = (q) => metadataStatus(q) !== "stale";

// --- Algebra ---

export const AI_KEY_HELP = "Leave empty and the AI will derive it on Save. You'll be asked to check it.";
export const AI_KEY_CHECKBOX = "I've checked this AI-written key";

// "none" (the key is the author's), "unconfirmed" (the AI wrote it and nobody has checked it yet) or
// "confirmed". It's the AI's only while the box still holds exactly what the AI wrote.
export function aiKeyState(q) {
  const meta = q.metadata ?? {};
  const latex = (q.algebra?.latex ?? "").trim();
  if (!meta.ai_key || latex !== meta.ai_key) return "none";
  return meta.ai_key_confirmed || q.algebra?.aiKeyConfirmed ? "confirmed" : "unconfirmed";
}

// Why a wrong form the AI suggested was dropped, in words (codes from metadata/algebra.py).
export const DROP_REASONS = {
  unreadable: "it couldn't be read",
  unknown_symbols: "it uses a symbol the question doesn't",
  equivalent_to_key: "it's the same as the key",
  duplicate: "it repeats another form",
};

// An algebra question's metadata, ready for the editor's panel. "Shown" means students may see it:
// the server marked it usable (the AI's answer agrees with the key and the text passed every check).
export function algebraMetadataRows(q) {
  const data = q.metadata?.data ?? {};
  return {
    agrees: data.agrees ?? null, // true, false, or null when there was no key to compare with
    modelAnswer: data.model_answer ?? "",
    steps: data.steps ?? [],
    stepsValid: data.steps_valid === true,
    stepsUsed: data.steps_usable === true,
    whyCorrect: data.why_correct ?? "",
    whyShown: data.why_correct_usable === true,
    whyProblems: data.why_correct_problems ?? [],
    forms: (data.wrong_forms ?? []).map((f) => ({
      latex: f.latex ?? "",
      idea: f.idea ?? "",
      kind: f.class ?? "",
      mistake: f.mistake ?? "",
      hint: f.hint ?? "",
      shown: f.hint_usable === true,
      problems: f.hint_problems ?? [],
    })),
    dropped: (data.dropped_wrong_forms ?? []).map((d) => ({ latex: d.latex ?? "", reason: DROP_REASONS[d.reason] ?? d.reason })),
    concepts: data.concepts ?? [],
    secondCall: data.second_call ?? null,
  };
}
