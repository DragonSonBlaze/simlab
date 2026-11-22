// Pure helpers for the Evaluation page's algebra sections (the metadata_algebra and grade_algebra evals).
// No React here, so they can be tested with plain node (tests/algebraEval.test.js).
import { DASH, fmtCost, fmtMs, fmtPercent } from "./evalHelpers.js";

export const ALGEBRA_TASKS = ["metadata_algebra", "grade_algebra"];

export const TASK_INFO = {
  metadata_algebra: {
    title: "Algebra: can the AI derive the key?",
    about:
      "Each case gives the model a question and its symbols, never the key. A case passes when SymPy says the model's answer is the true key. Every case runs the blind call twice: two agreeing calls are the rule for using an AI-written key.",
    command: "python manage.py evaluate metadata_algebra",
  },
  grade_algebra: {
    title: "Algebra: feedback when code can't name the mistake",
    about:
      "Each case is a wrong answer no mistake module names. A case passes only if the verdict stays wrong with score 0, the words come from the model and pass every check, the step is one expected, the next step mentions an expected word, and praise appears exactly when code verified something.",
    command: "python manage.py evaluate grade_algebra",
  },
};

export const runsForTask = (runs, task) => runs.filter((run) => run.task === task);

// {"too_long": 1, "digits": 2} -> "too_long 1, digits 2"; empty -> "–"
export function fmtCounts(counts) {
  const entries = Object.entries(counts ?? {}).filter(([, n]) => n);
  return entries.length ? entries.map(([key, n]) => `${key} ${n}`).join(", ") : DASH;
}

// Cost and time per case: the task's calls over the run's cases.
export function perCase(run) {
  const cost = run.grading_cost?.estimated_cost_usd;
  return {
    cost: typeof cost === "number" && run.total ? fmtCost(cost / run.total) : DASH,
    latency: fmtMs(run.grading_cost?.avg_latency_ms),
  };
}

// The run table's columns for each task: [label, value] pairs, in order.
export function runColumns(run) {
  const m = run.task_metrics ?? {};
  const pass = run.total ? `${run.passed}/${run.total}` : DASH;
  const { cost, latency } = perCase(run);
  if (run.task === "metadata_algebra") {
    return [
      ["Right key", pass],
      ["Two calls agree, both right", fmtPercent(m.both_right_rate)],
      ["Steps hold", fmtPercent(m.steps_valid_rate)],
      ["Wrong forms kept", m.wrong_forms_kept ?? DASH],
      ["Dropped", fmtCounts(m.wrong_forms_dropped)],
      ["Held back by the guard", fmtCounts(m.guard_held_back)],
      ["Call errors", fmtCounts(m.call_errors)],
      ["Cost per case", cost],
      ["Time per call", latency],
    ];
  }
  return [
    ["Passed", pass],
    ["Step agreement", fmtPercent(m.step_agreement)],
    ["Fallback", `${fmtPercent(m.fallback_rate)}${m.fallback_rate ? ` (${fmtCounts(m.fallback_reasons)})` : ""}`],
    ["Held back", fmtCounts(m.held_back)],
    ["Wrong line verified", m.wrong_lines ? `${fmtPercent(m.diagnosis_verified_rate)} of ${m.wrong_lines}` : DASH],
    ["Cost per answer", cost],
    ["Time per answer", latency],
  ];
}

const CHECK_LABELS = {
  verdict_kept: "the verdict moved",
  from_llm: "the fixed message was shown",
  no_guard_problem: "a check held text back",
  step_expected: "an unexpected step",
  mentions_expected: "no expected word",
  right_as_expected: "praise when none was expected (or the reverse)",
};

// Why a grade_algebra case failed, in words: "" when it passed.
export const failedChecks = (output) =>
  Object.entries(output?.checks ?? {})
    .filter(([, ok]) => !ok)
    .map(([key]) => CHECK_LABELS[key] ?? key)
    .join("; ");

// One row per case, ready for the table.
export function caseRowsFor(run) {
  return (run.results ?? []).map((r) => {
    const o = r.output ?? {};
    if (run.task === "metadata_algebra") {
      const calls = o.calls ?? [];
      return {
        id: r.case,
        passed: r.passed,
        expected: r.expected?.key ?? "",
        answers: calls.map((c) => c.model_answer || `(${c.error || "no answer"})`),
        detail: [
          o.calls_agree ? "the two calls agree" : "the two calls differ",
          calls.some((c) => c.steps_valid === false) ? "a step chain doesn't hold" : "",
        ]
          .filter(Boolean)
          .join("; "),
      };
    }
    return {
      id: r.case,
      passed: r.passed,
      answer: r.input?.answer ?? "",
      feedback: o.feedback ?? "",
      step: o.step ?? DASH,
      firstWrong: o.first_wrong ?? "",
      verified: o.diagnosis_verified === true ? "yes" : o.diagnosis_verified === false ? "no" : DASH,
      detail: r.passed ? "" : failedChecks(o),
    };
  });
}
