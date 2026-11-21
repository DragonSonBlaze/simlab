// The wording of the two delete confirmations, shared by AuthorList and the editor.
// Both spell out what students lose, because deleting a question also deletes its attempts.

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export const challengeDeleteMessage = (title, questionCount, attemptCount) =>
  `Delete "${title}"? This also deletes its ${plural(questionCount, "question")} and ` +
  `${plural(attemptCount, "student attempt")}. This can't be undone.`;

// A removed question is only deleted on the server when the author saves (the PUT leaves it out).
export const questionDeleteMessage = (attemptCount) =>
  `This question has ${plural(attemptCount, "student attempt")}. ` +
  `${attemptCount === 1 ? "It'll" : "They'll"} be deleted when you save.`;
