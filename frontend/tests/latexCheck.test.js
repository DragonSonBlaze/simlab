// Tests for the algebra answer box's pure helpers (src/components/latexCheck.js). Run: npm test
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import {
  COUNT_FROM,
  INPUT_NOTE,
  MAX_LENGTH,
  WARNINGS,
  latexWarnings,
  lengthCount,
  renderLatex,
  unwrapped,
} from "../src/components/latexCheck.js";

describe("renderLatex", () => {
  test("renders valid LaTeX with no error", () => {
    const { html, error } = renderLatex(String.raw`\frac{4\pi^2 L}{T^2}`);
    assert.equal(error, "");
    assert.match(html, /katex/);
  });
  test("a LaTeX error is named, with its position, instead of drawn", () => {
    const { html, error } = renderLatex(String.raw`\frac{L}{T`);
    assert.equal(html, "");
    assert.match(error, /^LaTeX error: /);
    assert.doesNotMatch(error, /KaTeX parse error/);
    assert.match(error, /expected '}' at end of input/);
  });
  test("an unknown command is an error too", () => {
    assert.match(renderLatex(String.raw`\fracc{L}{T}`).error, /^LaTeX error: Undefined control sequence/);
  });
  test("pasted answers render as the server reads them", () => {
    for (const latex of ["$L$", "$$L$$", String.raw`\( L \)`, "\\frac{4π²L}{T²}", "\\frac{hf\u2212\\phi}{e}", "h\u00a0f"]) {
      assert.equal(renderLatex(latex).error, "", latex);
    }
  });
  test("blank renders nothing", () => {
    assert.deepEqual(renderLatex("  "), { html: "", error: "" });
  });
});

describe("latexWarnings", () => {
  test("one final expression has none", () => {
    const fine = [
      String.raw`g = \frac{4\pi^2 L}{T^2}`,
      String.raw`\boxed{g = \frac{4\pi^2L}{T^2}}`,
      String.raw`\[ \frac{4\pi^2 L}{T^2} \]`,
      "$L$",
      "",
    ];
    for (const latex of fine) assert.deepEqual(latexWarnings(latex), [], latex);
  });
  test("working pasted in is a derivation", () => {
    const worked = [
      String.raw`g = L \\ T`,
      String.raw`\begin{aligned} g &= L \end{aligned}`,
      "g = L = T",
      String.raw`T = 2\pi \] \[ g = L`,
    ];
    for (const latex of worked) assert.deepEqual(latexWarnings(latex), ["derivation"], latex);
  });
  test("words and units are named", () => {
    assert.deepEqual(latexWarnings(String.raw`g = \frac{4\pi^2L}{T^2}\ \text{m/s}^2`), ["words_or_units"]);
    assert.deepEqual(latexWarnings(String.raw`L\,\mathrm{m}`), ["words_or_units"]);
  });
  test("over the limit is too long", () => {
    assert.deepEqual(latexWarnings("L".repeat(MAX_LENGTH)), []);
    assert.deepEqual(latexWarnings("L".repeat(MAX_LENGTH + 1)), ["too_long"]);
  });
  test("every warning has a message, and the note says what the checker takes", () => {
    for (const key of ["derivation", "words_or_units", "too_long"]) assert.ok(WARNINGS[key], key);
    assert.match(INPUT_NOTE, /one final expression on one line/);
    assert.match(INPUT_NOTE, /no words or units/);
  });
});

describe("lengthCount", () => {
  test("shows only past the threshold", () => {
    assert.equal(lengthCount("L".repeat(COUNT_FROM)), "");
    assert.equal(lengthCount("L".repeat(430)), "430 / 500");
    assert.equal(lengthCount("L".repeat(501)), "501 / 500");
  });
  test("counts what the server counts: trimmed, one outer delimiter pair removed", () => {
    assert.equal(lengthCount("  $" + "L".repeat(430) + "$  "), "430 / 500");
    assert.equal(unwrapped(String.raw`\( L \)`), "L");
    assert.equal(unwrapped("$$L$$"), "L");
  });
});
