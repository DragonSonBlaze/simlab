// Pure helpers for the Evaluation page: formatting, comparing two runs, and the case filters.
// No React here, so they can be tested with plain node (tests/evalHelpers.test.js).
//
// Every field the page reads from the eval API is read in this file. Missing fields show as "–",
// because parts of the API's shape (metrics, grading_cost, judge_cost, llm-usage) are still open.

export const DASH = "–";

const isNumber = (x) => typeof x === "number" && Number.isFinite(x);

// ---------- formatting ----------

// A 0–1 fraction as a whole percent: 0.875 -> "88%".
export const fmtPercent = (x) => (isNumber(x) ? `${Math.round(x * 100)}%` : DASH);
export const fmtMs = (x) => (isNumber(x) ? `${Math.round(x).toLocaleString("en-US")} ms` : DASH);
export const fmtTokens = (x) => (isNumber(x) ? Math.round(x).toLocaleString("en-US") : DASH);
// Small costs need more decimals: $0.0042 for a run, $1.23 for a lot of calls.
export const fmtCost = (x) => (isNumber(x) ? `$${x < 1 ? x.toFixed(4) : x.toFixed(2)}` : DASH);

export function fmtDate(iso) {
  const date = new Date(iso);
  if (!iso || Number.isNaN(date.getTime())) return DASH;
  return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function shorten(text, max = 80) {
  const s = String(text ?? "").trim();
  return s.length <= max ? s : `${s.slice(0, max - 1).trimEnd()}…`;
}

// Rubric line numbers met: [3, 1] -> "1, 3"; [] -> "none"; missing -> "–".
export function fmtLines(lines) {
  if (!Array.isArray(lines)) return DASH;
  return lines.length ? [...lines].sort((a, b) => a - b).join(", ") : "none";
}

// Per-point credits: {"1": "met", "2": "partly", "3": "missing"} -> "1 ✓ · 2 ½ · 3 ✗", points in order.
const CREDIT_SYMBOLS = { met: "✓", partly: "½", missing: "✗", wrong: "!" };

export function fmtCredits(credits) {
  if (!credits || typeof credits !== "object" || Array.isArray(credits)) return DASH;
  const points = Object.keys(credits).sort((a, b) => Number(a) - Number(b));
  if (points.length === 0) return DASH;
  return points.map((point) => `${point} ${CREDIT_SYMBOLS[credits[point]] ?? "?"}`).join(" · ");
}

// A result's expected or output part: its per-point credits, or (older runs) the lines met.
export function fmtPoints(part) {
  const credits = part?.credits;
  const hasCredits = credits && typeof credits === "object" && !Array.isArray(credits) && Object.keys(credits).length > 0;
  return hasCredits ? fmtCredits(credits) : fmtLines(part?.met);
}

// ---------- reading a run (the assumed field names live here) ----------

// pass_rate from the API if it sends one, else passed / total.
export function passRate(run) {
  if (isNumber(run?.pass_rate)) return run.pass_rate;
  return isNumber(run?.passed) && run?.total > 0 ? run.passed / run.total : null;
}

export const fmtPass = (run) =>
  isNumber(run?.passed) && isNumber(run?.total) ? `${run.passed}/${run.total} (${fmtPercent(passRate(run))})` : DASH;

const metric = (run, name) => run?.metrics?.[name];
const gradingCost = (run, name) => run?.grading_cost?.[name];

// The headline numbers shown per run and compared between two runs.
// `better` says which direction is an improvement, for colouring the difference.
// kind "percent" values are 0–1 fractions; their difference is shown in percentage points.
export const HEADLINES = [
  { label: "Pass rate", get: passRate, kind: "percent", better: "higher" },
  { label: "Point agreement", get: (run) => run?.score, kind: "percent", better: "higher" },
  { label: "Diagnosis agreement", get: (run) => metric(run, "diagnosis_agreement"), kind: "percent", better: "higher" },
  { label: "Feedback OK (judge)", get: (run) => metric(run, "feedback_ok_rate"), kind: "percent", better: "higher" },
  { label: "Quote failures", get: (run) => metric(run, "quote_failure_rate"), kind: "percent", better: "lower" },
  { label: "Feedback fallbacks", get: (run) => metric(run, "feedback_fallback_rate"), kind: "percent", better: "lower" },
  { label: "Flagged for review", get: (run) => metric(run, "review_rate"), kind: "percent", better: null },
  { label: "Injections caught", get: (run) => metric(run, "injection_caught_rate"), kind: "percent", better: "higher" },
  { label: "False injection flags", get: (run) => metric(run, "injection_false_alarm_rate"), kind: "percent", better: "lower" },
  { label: "Avg latency per call", get: (run) => gradingCost(run, "avg_latency_ms"), kind: "ms", better: "lower" },
  { label: "Max latency per call", get: (run) => gradingCost(run, "max_latency_ms"), kind: "ms", better: "lower" },
  { label: "Avg tokens in", get: (run) => gradingCost(run, "avg_input_tokens"), kind: "tokens", better: "lower" },
  { label: "Avg tokens out", get: (run) => gradingCost(run, "avg_output_tokens"), kind: "tokens", better: "lower" },
  { label: "Grading calls", get: (run) => gradingCost(run, "calls"), kind: "tokens", better: null },
  { label: "Failed calls", get: (run) => gradingCost(run, "failures"), kind: "tokens", better: "lower" },
  { label: "Estimated cost", get: (run) => gradingCost(run, "estimated_cost_usd"), kind: "cost", better: "lower" },
  { label: "Judge cost", get: (run) => run?.judge_cost?.estimated_cost_usd, kind: "cost", better: null },
];

const FORMATTERS = { percent: fmtPercent, ms: fmtMs, tokens: fmtTokens, cost: fmtCost };
export const fmtValue = (kind, value) => FORMATTERS[kind](value);

// The difference b − a, formatted: "+5 pts", "−120 ms", "+$0.0010". Null when either side is missing.
export function fmtDifference(kind, a, b) {
  if (!isNumber(a) || !isNumber(b)) return null;
  const d = b - a;
  const sign = d > 0 ? "+" : d < 0 ? "−" : "±";
  const abs = Math.abs(d);
  if (kind === "percent") return `${sign}${Math.round(abs * 100)} pts`;
  if (kind === "cost") return `${sign}${fmtCost(abs)}`;
  return `${sign}${fmtValue(kind, abs)}`;
}

// "better" | "worse" | "same" | null, for colouring a difference.
export function judgeDifference(better, a, b) {
  if (!better || !isNumber(a) || !isNumber(b)) return null;
  if (a === b) return "same";
  return (b > a) === (better === "higher") ? "better" : "worse";
}

// The two selected runs in time order, so B is the later run and B − A reads as "what changed".
export const orderForCompare = (runs) =>
  [...runs].sort((a, b) => new Date(a.created_at) - new Date(b.created_at) || a.id - b.id);

// null when either run doesn't say which cases it ran (so the page can't tell).
export function sameCaseSet(a, b) {
  if (!a?.case_set || !b?.case_set) return null;
  return a.case_set === b.case_set;
}

// ---------- selection ----------

// Tick or untick a run; at most `max` stay ticked (a third tick is ignored).
export function toggleSelection(selected, id, max = 2) {
  if (selected.includes(id)) return selected.filter((x) => x !== id);
  return selected.length < max ? [...selected, id] : selected;
}

// ---------- results ----------

const resultType = (result) => result?.input?.type ?? "unknown";

// Pass rate by case type, from a run's results: [{type, passed, total}], types in a fixed, readable order.
const TYPE_ORDER = [
  "reference", "correct", "partial", "misconception", "keyword_stuffing",
  "contradiction", "off_topic", "empty", "injection",
];

export function passRateByType(results = []) {
  const byType = {};
  for (const result of results) {
    const type = resultType(result);
    byType[type] ??= { type, passed: 0, total: 0 };
    byType[type].total += 1;
    if (result.passed) byType[type].passed += 1;
  }
  const rank = (type) => (TYPE_ORDER.includes(type) ? TYPE_ORDER.indexOf(type) : TYPE_ORDER.length);
  return Object.values(byType).sort((x, y) => rank(x.type) - rank(y.type) || x.type.localeCompare(y.type));
}

// One row per case id across the (one or two) runs, in run A's order, then any cases only B has.
// `differs` (two runs only): the case is missing from one run, or its pass or its points changed.
export function caseRows(runA, runB = null) {
  const resultsA = runA?.results ?? [];
  const resultsB = runB?.results ?? [];
  const bById = new Map(resultsB.map((r) => [r.case, r]));
  const aIds = new Set(resultsA.map((r) => r.case));
  const row = (a, b) => {
    const any = a ?? b;
    return {
      id: any.case,
      type: resultType(any),
      answer: any.input?.answer ?? "",
      expectedLines: any.expected?.met,
      expected: any.expected,
      a,
      b,
      differs: runB !== null && (!a || !b || a.passed !== b.passed || fmtPoints(a.output) !== fmtPoints(b.output)),
    };
  };
  return [
    ...resultsA.map((a) => row(a, bById.get(a.case) ?? null)),
    ...resultsB.filter((b) => !aIds.has(b.case)).map((b) => row(null, b)),
  ];
}

// "Failures only": a case that failed in any run shown. "Only where the runs differ": see caseRows.
export function filterRows(rows, { failuresOnly = false, differOnly = false } = {}) {
  return rows.filter(
    (row) =>
      (!failuresOnly || row.a?.passed === false || row.b?.passed === false) && (!differOnly || row.differs)
  );
}

// The judge's verdict on the feedback, or null when the case wasn't judged.
export function judgeVerdict(result) {
  const judge = result?.output?.judge;
  if (!judge) return null;
  const ok = judge.feedback_ok ?? (judge.accurate === true && judge.targets_the_gap === true && judge.gives_away_answer === false);
  return { ...judge, ok };
}

// Evidence quotes keyed by rubric line number (JSON object keys arrive as strings): [[1, "quote"], ...].
export function evidenceList(result) {
  const evidence = result?.output?.evidence;
  if (!evidence || typeof evidence !== "object") return [];
  return Object.entries(evidence)
    .filter(([, quote]) => String(quote ?? "").trim())
    .map(([line, quote]) => [Number(line), quote])
    .sort((x, y) => x[0] - y[0]);
}

// ---------- live usage ----------

// /api/llm-usage/ is "grouped by stage"; accept a list of {stage, ...}, {stages: [...]}, or {grade_text: {...}}.
export function usageForStage(data, stage) {
  if (!data) return null;
  const list = Array.isArray(data) ? data : Array.isArray(data.stages) ? data.stages : null;
  if (list) return list.find((row) => row?.stage === stage) ?? null;
  return data[stage] ?? null;
}

// The friendly empty state applies when the API isn't there yet (404) as well as when it has no runs.
export const isNotFound = (err) => err?.response?.status === 404;

// "model sentences blocked: 2 (leak 1, digits 1)": what the output guard held back in a run.
export function fmtBlocked(run) {
  const blocked = run?.metrics?.model_sentences_blocked;
  if (!blocked || typeof blocked.total !== "number") return DASH;
  const parts = Object.entries(blocked.by_code ?? {}).map(([code, n]) => `${code} ${n}`);
  return `model sentences blocked: ${blocked.total}${parts.length ? ` (${parts.join(", ")})` : ""}`;
}
