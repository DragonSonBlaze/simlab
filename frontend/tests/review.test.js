// Tests for the Review page's pure helpers (src/authoring/reviewView.js). Run: npm test
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import { openCountText, responseText, scoreText } from "../src/authoring/reviewView.js";

describe("review helpers", () => {
  test("responseText shows any stored answer as text", () => {
    assert.equal(responseText("Mass cancels."), "Mass cancels.");
    assert.equal(responseText(2), "2");
    assert.equal(responseText("   "), "(empty)");
    assert.equal(responseText(null), "(empty)");
    assert.equal(responseText(undefined), "(empty)");
  });

  test("scoreText matches the student's 'out of 10'", () => {
    assert.equal(scoreText(1), "10/10");
    assert.equal(scoreText(0.8333), "8.3/10");
    assert.equal(scoreText(0), "0/10");
    assert.equal(scoreText(null), "not graded");
  });

  test("openCountText", () => {
    assert.equal(openCountText(0), "");
    assert.equal(openCountText(1), "1 answer needs review");
    assert.equal(openCountText(3), "3 answers need review");
  });
});
