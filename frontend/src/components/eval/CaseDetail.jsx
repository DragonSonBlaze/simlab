import {
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Grid,
  Paper,
  Stack,
  Typography,
} from "@mui/material";
import { evidenceList, fmtMs, fmtPercent, fmtPoints, judgeVerdict } from "../../evaluation/evalHelpers";

// One case in full: the student's answer, the expected points, and how each run graded it.
// (No reference answers here: the page is open to anyone, so the keys stay off it.)

function Field({ label, children }) {
  return (
    <Box>
      <Typography variant="caption" color="text.secondary" fontWeight={600}>
        {label}
      </Typography>
      <Typography variant="body2" component="div" sx={{ whiteSpace: "pre-wrap" }}>
        {children}
      </Typography>
    </Box>
  );
}

function RunResult({ run, result }) {
  const name = run.label || `Run ${run.id}`;
  if (!result) {
    return (
      <Paper variant="outlined" sx={{ p: 1.5 }}>
        <Typography variant="subtitle2">{name}</Typography>
        <Typography variant="body2" color="text.secondary">
          This case isn't in this run.
        </Typography>
      </Paper>
    );
  }
  const output = result.output ?? {};
  const evidence = evidenceList(result);
  const judge = judgeVerdict(result);
  return (
    <Paper variant="outlined" sx={{ p: 1.5 }}>
      <Stack spacing={1}>
        <Stack direction="row" spacing={1} alignItems="center">
          <Typography variant="subtitle2" sx={{ flexGrow: 1 }}>
            {name}
          </Typography>
          <Chip size="small" color={result.passed ? "success" : "error"} label={result.passed ? "pass" : "fail"} />
        </Stack>
        <Field label="Points">
          {fmtPoints(output)} (score {fmtPercent(result.score ?? output.score)})
        </Field>
        <Field label="Evidence quoted">
          {evidence.length === 0
            ? "–"
            : evidence.map(([line, quote]) => (
                <div key={line}>
                  Point {line}: “{quote}”
                </div>
              ))}
        </Field>
        <Field label="Feedback the student saw">{result.feedback || output.feedback || "–"}</Field>
        <Field label="Guardrails">
          {output.review_reasons?.length ? `flagged for review: ${output.review_reasons.join(", ")}` : "not flagged"}
          {output.injection_signals?.length ? ` · injection phrases: ${output.injection_signals.join(", ")}` : ""}
          {output.moderation && "input" in output.moderation
            ? ` · moderation: ${moderationText(output.moderation)}`
            : ""}
        </Field>
        <Field label="Judge">
          {judge ? (
            <>
              <Chip
                size="small"
                color={judge.ok ? "success" : "warning"}
                label={judge.ok ? "feedback OK" : "feedback not OK"}
                sx={{ mr: 1 }}
              />
              {judge.comment || ""}
            </>
          ) : (
            "Not judged"
          )}
        </Field>
        {/* The pipeline details that explain an odd result. */}
        <Typography variant="caption" color="text.secondary">
          path {output.path || "–"} · {fmtMs(output.latency_ms)} · quote failures {output.quote_failures ?? "–"}
          {output.diagnosis?.type
            ? ` · diagnosis ${output.diagnosis.type} on point ${output.diagnosis.point} (${output.diagnosis_source || "–"})`
            : ""}
          {output.feedback_source ? ` · feedback from ${output.feedback_source}` : ""}
          {output.feedback_fallback ? " · feedback fell back to the generic message" : ""}
          {output.error ? ` · error: ${output.error}` : ""}
        </Typography>
      </Stack>
    </Paper>
  );
}

// {"input": false, "output": true} -> "model text flagged"; null values mean the check couldn't run.
function moderationText({ input, output }) {
  if (input === null || output === null) return "couldn't run";
  const flagged = [input && "answer", output && "model text"].filter(Boolean);
  return flagged.length ? `${flagged.join(" and ")} flagged` : "clear";
}

export default function CaseDetail({ row, runs, onClose }) {
  return (
    <Dialog open={row !== null} onClose={onClose} maxWidth="md" fullWidth>
      {row && (
        <>
          <DialogTitle>
            {row.id} <Chip size="small" variant="outlined" label={row.type} sx={{ ml: 1 }} />
          </DialogTitle>
          <DialogContent dividers>
            <Stack spacing={2}>
              <Field label="Student answer">{row.answer || "(empty)"}</Field>
              <Field label="Expected points (the hand label)">{fmtPoints(row.expected)}</Field>
              <Grid container spacing={2}>
                {runs.map((run, i) => (
                  <Grid item xs={12} md={12 / runs.length} key={run.id}>
                    <RunResult run={run} result={i === 0 ? row.a : row.b} />
                  </Grid>
                ))}
              </Grid>
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={onClose}>Close</Button>
          </DialogActions>
        </>
      )}
    </Dialog>
  );
}
