// Tests for the Results page's pure helpers (src/authoring/resultsView.js). Run: npm test
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { optionRows, outOf10, percent, scoreColumns, summary } from "../src/authoring/resultsView.js";

const choiceQ = {
  attempts: 4, graded: 3, correct: 2, average_score: 2 / 3,
  options: [
    { index: 0, text: "a", count: 1, is_correct: false },
    { index: 1, text: "b", count: 0, is_correct: false },
    { index: 2, text: "c", count: 2, is_correct: true },
  ],
};

describe("results helpers", () => {
  test("percent and out of 10", () => {
    assert.equal(percent(5, 12), "42%");
    assert.equal(percent(0, 0), "–");
    assert.equal(outOf10(2 / 3), "6.7/10");
    assert.equal(outOf10(1), "10/10");
    assert.equal(outOf10(null), "–");
  });

  test("summary", () => {
    assert.deepStrictEqual(summary(choiceQ).map((s) => s.value), ["4", "2 (50%)", "6.7/10", "1"]);
    assert.deepStrictEqual(summary({ attempts: 0, graded: 0, correct: 0, average_score: null }).map((s) => s.value), ["0", "–", "–", "0"]);
  });

  test("option rows: shares of the valid picks, lengths relative to the most picked, the correct one marked", () => {
    const rows = optionRows(choiceQ);
    assert.deepStrictEqual(rows.map((r) => [r.label, r.count, r.share, r.length, r.isCorrect]), [
      ["Option 1", 1, "33%", 0.5, false],
      ["Option 2", 0, "0%", 0, false],
      ["Option 3", 2, "67%", 1, true],
    ]);
  });

  test("score columns: heights relative to the tallest, and only the tallest labelled", () => {
    const q = { score_distribution: [{ score: 0, count: 1 }, { score: 5, count: 4 }, { score: 10, count: 2 }] };
    const cols = scoreColumns(q);
    assert.deepStrictEqual(cols.map((c) => [c.label, c.height, c.labelled]), [["0", 0.25, false], ["5", 1, true], ["10", 0.5, false]]);
    assert.deepStrictEqual(scoreColumns({ score_distribution: [{ score: 0, count: 0 }] }).map((c) => c.height), [0]);
  });
});
