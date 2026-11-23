import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { formFromGenerated, generatedNote } from "../src/authoring/generated.js";

const choice = (n) => ({
  kind: "predict",
  prompt: `Question ${n}?`,
  setup_instructions: "",
  sim_setup: {},
  answer_type: "choice",
  choices: ["A", "B", "C"],
  correct_index: 1,
  choice_feedback: ["no", "yes", "no"],
});

describe("a generated payload as the editor's starting form", () => {
  test("three questions, in order, with no ids", () => {
    const form = formFromGenerated({ simulation: 2, title: "T", statement: "S", learning_goals: ["g"], questions: [choice(1), choice(2), choice(3)] });
    assert.equal(form.simulation, 2);
    assert.equal(form.title, "T");
    assert.equal(form.questions.length, 3);
    assert.deepEqual(form.questions.map((q) => q.prompt), ["Question 1?", "Question 2?", "Question 3?"]);
    assert.ok(form.questions.every((q) => q.id === undefined));
  });

  test("the note says how many passed", () => {
    assert.match(generatedNote({ passed: 3, of: 3, strong: 2, review: 1 }), /3 of 3 questions passed the checks \(2 Strong, 1 Review\)/);
  });
});
