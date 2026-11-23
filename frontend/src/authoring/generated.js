import { fromAuthorChallenge } from "./form.js";

// A generated payload (the author API's shape, questions without an order) as the editor's starting form.
export function formFromGenerated(payload) {
  return fromAuthorChallenge({
    ...payload,
    id: undefined,
    questions: (payload.questions ?? []).map((q, i) => ({ ...q, id: undefined, order: i + 1, attempt_count: 0 })),
  });
}

export function generatedNote(summary) {
  const s = summary ?? {};
  return `Generated with AI: ${s.passed ?? 0} of ${s.of ?? 0} questions passed the checks (${s.strong ?? 0} Strong, ${s.review ?? 0} Review). Nothing is saved yet: review it and press Save.`;
}
