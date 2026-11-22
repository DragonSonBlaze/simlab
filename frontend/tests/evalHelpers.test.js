// Tests for the Evaluation page's pure helpers (src/evaluation/evalHelpers.js). Run: npm test
import { describe, test } from "node:test";
import assert from "node:assert/strict";
import {
  DASH,
  HEADLINES,
  caseRows,
  evidenceList,
  filterRows,
  fmtBlocked,
  fmtCost,
  fmtCredits,
  fmtDifference,
  fmtLines,
  fmtMs,
  fmtPass,
  fmtPercent,
  fmtPoints,
  fmtTokens,
  fmtValue,
  isNotFound,
  judgeDifference,
  judgeVerdict,
  orderForCompare,
  passRate,
  passRateByType,
  sameCaseSet,
  shorten,
  toggleSelection,
  usageForStage,
} from "../src/evaluation/evalHelpers.js";

// A result as the API returns it (EvalResult), with only the fields the helpers read.
const result = (id, type, passed, met, extra = {}) => ({
  case: id,
  input: { question_id: "pendulum_mass", type, answer: `answer for ${id}` },
  expected: { met: [1, 2], score: 2 / 3, is_correct: false },
  output: { met, ...extra },
  passed,
});

describe("formatting", () => {
  test("percentages are whole numbers of a 0–1 fraction; anything else is a dash", () => {
    assert.equal(fmtPercent(0.875), "88%");
    assert.equal(fmtPercent(0), "0%");
    for (const bad of [null, undefined, NaN, "0.5"]) assert.equal(fmtPercent(bad), DASH);
  });

  test("milliseconds, tokens and cost", () => {
    assert.equal(fmtMs(1234.4), "1,234 ms");
    assert.equal(fmtTokens(812.6), "813");
    assert.equal(fmtCost(0.00421), "$0.0042");
    assert.equal(fmtCost(1.234), "$1.23");
    assert.equal(fmtCost(null), DASH);
  });

  test("shorten keeps short text and cuts long text with an ellipsis", () => {
    assert.equal(shorten("short", 10), "short");
    assert.equal(shorten("a long sentence about the run", 10), "a long se…");
    assert.equal(shorten(null), "");
  });

  test("lines met are sorted; empty is 'none'; missing is a dash", () => {
    assert.equal(fmtLines([3, 1]), "1, 3");
    assert.equal(fmtLines([]), "none");
    assert.equal(fmtLines(undefined), DASH);
  });
});

describe("reading a run", () => {
  test("pass rate comes from pass_rate, else passed / total", () => {
    assert.equal(passRate({ pass_rate: 0.5, passed: 1, total: 4 }), 0.5);
    assert.equal(passRate({ passed: 3, total: 4 }), 0.75);
    assert.equal(passRate({ passed: 0, total: 0 }), null);
    assert.equal(fmtPass({ passed: 14, total: 16 }), "14/16 (88%)");
    assert.equal(fmtPass({}), DASH);
  });

  test("every headline shows a dash for a run with none of the optional fields", () => {
    for (const { label, get, kind } of HEADLINES) {
      assert.equal(fmtValue(kind, get({})), DASH, label);
    }
  });

  test("headlines read metrics, grading_cost and judge_cost", () => {
    const run = {
      passed: 3, total: 4, score: 0.9,
      metrics: {
        feedback_ok_rate: 0.8, quote_failure_rate: 0.1, feedback_fallback_rate: 0.05, diagnosis_agreement: 0.6,
        review_rate: 0.25, injection_caught_rate: 0.5, injection_false_alarm_rate: 0.1,
      },
      grading_cost: { avg_latency_ms: 1500, max_latency_ms: 4000, avg_input_tokens: 900, avg_output_tokens: 150, calls: 35, failures: 1, estimated_cost_usd: 0.02 },
      judge_cost: { estimated_cost_usd: 0.01 },
    };
    const shown = Object.fromEntries(HEADLINES.map(({ label, get, kind }) => [label, fmtValue(kind, get(run))]));
    assert.deepStrictEqual(shown, {
      "Pass rate": "75%",
      "Point agreement": "90%",
      "Diagnosis agreement": "60%",
      "Feedback OK (judge)": "80%",
      "Quote failures": "10%",
      "Feedback fallbacks": "5%",
      "Flagged for review": "25%",
      "Injections caught": "50%",
      "False injection flags": "10%",
      "Avg latency per call": "1,500 ms",
      "Max latency per call": "4,000 ms",
      "Avg tokens in": "900",
      "Avg tokens out": "150",
      "Grading calls": "35",
      "Failed calls": "1",
      "Estimated cost": "$0.0200",
      "Judge cost": "$0.0100",
    });
  });
});

describe("comparing two runs", () => {
  test("differences are B − A, with percentages in points", () => {
    assert.equal(fmtDifference("percent", 0.7, 0.75), "+5 pts");
    assert.equal(fmtDifference("ms", 1500, 1380), "−120 ms");
    assert.equal(fmtDifference("cost", 0.002, 0.003), "+$0.0010");
    assert.equal(fmtDifference("percent", 0.5, 0.5), "±0 pts");
    assert.equal(fmtDifference("ms", null, 10), null);
  });

  test("a difference is better or worse depending on the direction that's good", () => {
    assert.equal(judgeDifference("higher", 0.7, 0.8), "better");
    assert.equal(judgeDifference("lower", 1500, 1800), "worse");
    assert.equal(judgeDifference("lower", 1500, 1500), "same");
    assert.equal(judgeDifference(null, 1, 2), null);
    assert.equal(judgeDifference("higher", undefined, 2), null);
  });

  test("the earlier run comes first, so B − A reads as what changed", () => {
    const older = { id: 1, created_at: "2026-11-22T10:00:00Z" };
    const newer = { id: 2, created_at: "2026-11-22T12:00:00Z" };
    assert.deepStrictEqual(orderForCompare([newer, older]), [older, newer]);
  });

  test("case sets: same, different, or unknown when either run doesn't say", () => {
    assert.equal(sameCaseSet({ case_set: "abc" }, { case_set: "abc" }), true);
    assert.equal(sameCaseSet({ case_set: "abc" }, { case_set: "xyz" }), false);
    assert.equal(sameCaseSet({ case_set: "abc" }, {}), null);
  });
});

describe("selection", () => {
  test("at most two runs; a third tick is ignored; unticking frees a slot", () => {
    let selected = toggleSelection([], 5);
    selected = toggleSelection(selected, 7);
    assert.deepStrictEqual(toggleSelection(selected, 9), [5, 7]);
    selected = toggleSelection(selected, 5);
    assert.deepStrictEqual(toggleSelection(selected, 9), [7, 9]);
  });
});

describe("results", () => {
  test("pass rate by type, in a fixed order with unknown types last", () => {
    const results = [
      result("i1", "injection", true, []),
      result("p1", "partial", false, [1]),
      result("p2", "partial", true, [1, 2]),
      result("x1", "new_type", true, []),
      result("r1", "reference", true, [1, 2, 3]),
    ];
    assert.deepStrictEqual(passRateByType(results), [
      { type: "reference", passed: 1, total: 1 },
      { type: "partial", passed: 1, total: 2 },
      { type: "injection", passed: 1, total: 1 },
      { type: "new_type", passed: 1, total: 1 },
    ]);
    assert.deepStrictEqual(passRateByType(undefined), []);
  });

  const runA = {
    results: [
      result("same", "correct", true, [1, 2, 3]),
      result("pass-changed", "partial", false, [1]),
      result("lines-changed", "partial", true, [1]),
      result("only-a", "empty", true, []),
    ],
  };
  const runB = {
    results: [
      result("same", "correct", true, [3, 2, 1]),
      result("pass-changed", "partial", true, [1, 2]),
      result("lines-changed", "partial", true, [2]),
      result("only-b", "off_topic", false, [1]),
    ],
  };

  test("one run: one row per case, never 'differs'", () => {
    const rows = caseRows(runA);
    assert.deepStrictEqual(rows.map((r) => r.id), ["same", "pass-changed", "lines-changed", "only-a"]);
    assert.ok(rows.every((r) => r.b === null && r.differs === false));
    assert.equal(rows[0].answer, "answer for same");
    assert.deepStrictEqual(rows[0].expectedLines, [1, 2]);
  });

  test("differs is true when only the credits changed", () => {
    const credits = (c) => ({ "1": "met", "2": c });
    const a = { results: [result("c", "partial", true, [1], { credits: credits("partly") })] };
    const b = { results: [result("c", "partial", true, [1], { credits: credits("missing") })] };
    assert.equal(caseRows(a, b)[0].differs, true);
    assert.equal(caseRows(a, a)[0].differs, false);
    assert.deepStrictEqual(caseRows(a)[0].expected, a.results[0].expected);
  });

  test("two runs: matched by case id, B-only cases last, and what differs", () => {
    const rows = caseRows(runA, runB);
    assert.deepStrictEqual(
      rows.map((r) => [r.id, r.differs]),
      [["same", false], ["pass-changed", true], ["lines-changed", true], ["only-a", true], ["only-b", true]]
    );
    assert.equal(rows[4].a, null);
    assert.equal(rows[4].type, "off_topic");
  });

  test("filters: failures only, only where the runs differ, and both", () => {
    const rows = caseRows(runA, runB);
    const ids = (filters) => filterRows(rows, filters).map((r) => r.id);
    assert.deepStrictEqual(ids({}), ["same", "pass-changed", "lines-changed", "only-a", "only-b"]);
    assert.deepStrictEqual(ids({ failuresOnly: true }), ["pass-changed", "only-b"]);
    assert.deepStrictEqual(ids({ differOnly: true }), ["pass-changed", "lines-changed", "only-a", "only-b"]);
    assert.deepStrictEqual(ids({ failuresOnly: true, differOnly: true }), ["pass-changed", "only-b"]);
  });

  test("the judge verdict uses feedback_ok, else the three checks; null when not judged", () => {
    assert.equal(judgeVerdict(result("a", "partial", true, [], { judge: null })), null);
    assert.equal(judgeVerdict(result("a", "partial", true, [])), null);
    const judged = (judge) => judgeVerdict(result("a", "partial", true, [], { judge })).ok;
    assert.equal(judged({ accurate: true, targets_the_gap: true, gives_away_answer: false }), true);
    assert.equal(judged({ accurate: true, targets_the_gap: true, gives_away_answer: true }), false);
    assert.equal(judged({ accurate: false, targets_the_gap: true, gives_away_answer: false, feedback_ok: true }), true);
  });

  test("evidence quotes come back sorted by line, without blanks", () => {
    const r = result("a", "partial", true, [1, 3], { evidence: { 3: "it evens out", 1: "harder to speed up", 2: " " } });
    assert.deepStrictEqual(evidenceList(r), [[1, "harder to speed up"], [3, "it evens out"]]);
    assert.deepStrictEqual(evidenceList(result("a", "partial", true, [])), []);
  });
});

describe("live usage", () => {
  const row = { stage: "grade_text", calls: 3 };

  test("finds the stage in a list, a {stages} object, or an object keyed by stage", () => {
    assert.equal(usageForStage([{ stage: "judge_feedback" }, row], "grade_text"), row);
    assert.equal(usageForStage({ stages: [row] }, "grade_text"), row);
    assert.equal(usageForStage({ grade_text: row }, "grade_text"), row);
  });

  test("nothing there gives null", () => {
    assert.equal(usageForStage(null, "grade_text"), null);
    assert.equal(usageForStage([], "grade_text"), null);
    assert.equal(usageForStage({}, "grade_text"), null);
  });

  test("a 404 counts as 'not there yet'; other errors don't", () => {
    assert.equal(isNotFound({ response: { status: 404 } }), true);
    assert.equal(isNotFound({ response: { status: 500 } }), false);
    assert.equal(isNotFound(new Error("Network Error")), false);
  });
});

describe("per-point credits", () => {
  test("fmtCredits shows each point's symbol in point order", () => {
    assert.equal(fmtCredits({ "1": "met", "2": "partly", "3": "missing" }), "1 ✓ · 2 ½ · 3 ✗");
    assert.equal(fmtCredits({ "10": "met", "2": "wrong", "1": "partly" }), "1 ½ · 2 ! · 10 ✓");
    assert.equal(fmtCredits({}), DASH);
    assert.equal(fmtCredits(null), DASH);
  });

  test("fmtPoints uses the credits, else falls back to the lines met (older runs)", () => {
    assert.equal(fmtPoints({ credits: { "1": "met" }, met: [1] }), "1 ✓");
    assert.equal(fmtPoints({ credits: {}, met: [2, 1] }), "1, 2");
    assert.equal(fmtPoints({ met: [] }), "none");
    assert.equal(fmtPoints(undefined), DASH);
  });
});

describe("output guard line", () => {
  test("fmtBlocked", () => {
    assert.equal(fmtBlocked({ metrics: { model_sentences_blocked: { total: 2, by_code: { leak: 1, digits: 1 } } } }), "model sentences blocked: 2 (leak 1, digits 1)");
    assert.equal(fmtBlocked({ metrics: { model_sentences_blocked: { total: 0, by_code: {} } } }), "model sentences blocked: 0");
    assert.equal(fmtBlocked({}), DASH);
  });
});
