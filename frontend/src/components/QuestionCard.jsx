import { useState } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  FormControlLabel,
  InputAdornment,
  Radio,
  RadioGroup,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { submitAttempt } from "../api";
import MathPreview from "./MathPreview";
import { INPUT_NOTE, WARNINGS, latexWarnings, lengthCount } from "./latexCheck.js";

const kindLabels = {
  predict: "Predict",
  experiment: "Experiment",
  measure: "Measure",
  explain: "Explain",
};

// Colour of the feedback: green when correct, amber when close (partial credit), red when wrong,
// and blue when the answer wasn't graded (score null: no key yet, or input like "abc").
function resultSeverity(result) {
  if (result.is_correct) return "success";
  if (result.score === null || result.score === undefined) return "info";
  return result.score > 0 ? "warning" : "error";
}

export default function QuestionCard({ number, question, simState, active, canAutoSetup, onSetup }) {
  const [response, setResponse] = useState("");
  const [result, setResult] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const hasSetup = canAutoSetup && Object.keys(question.sim_setup || {}).length > 0;

  const handleSubmit = async () => {
    setSubmitting(true);
    setError("");
    try {
      const value = question.answer_type === "choice" ? Number(response) : response;
      setResult(await submitAttempt(question.id, { response: value, sim_state: simState || {} }));
    } catch {
      setError("Could not submit. Try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card variant="outlined" sx={{ borderColor: active ? "primary.main" : undefined }}>
      <CardContent>
        <Stack spacing={1.5}>
          <Stack direction="row" spacing={1} alignItems="center">
            <Typography variant="subtitle1" fontWeight={600}>
              Q{number}
            </Typography>
            {question.kind && (
              <Chip size="small" variant="outlined" label={kindLabels[question.kind] || question.kind} />
            )}
          </Stack>
          <Typography sx={{ whiteSpace: "pre-wrap" }}>{question.prompt}</Typography>

          {question.setup_instructions && (
            <Box sx={{ bgcolor: "action.hover", borderRadius: 1, px: 1.5, py: 1 }}>
              <Typography variant="caption" color="text.secondary" fontWeight={600}>
                SET UP
              </Typography>
              <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                {question.setup_instructions}
              </Typography>
            </Box>
          )}

          {hasSetup && (
            <Stack direction="row">
              <Button size="small" variant="outlined" onClick={() => onSetup(question)}>
                Set up in simulation
              </Button>
            </Stack>
          )}

          {question.answer_type === "choice" && (
            <RadioGroup value={response} onChange={(event) => setResponse(event.target.value)}>
              {question.choices.map((choice, index) => (
                <FormControlLabel key={index} value={String(index)} control={<Radio />} label={choice} />
              ))}
            </RadioGroup>
          )}

          {question.answer_type === "numeric" && (
            <TextField
              size="small"
              type="number"
              label="Your answer"
              value={response}
              onChange={(event) => setResponse(event.target.value)}
              InputProps={{
                endAdornment: question.unit ? <InputAdornment position="end">{question.unit}</InputAdornment> : null,
              }}
            />
          )}

          {question.answer_type === "text" && (
            <TextField
              multiline
              minRows={3}
              label="Your answer"
              value={response}
              onChange={(event) => setResponse(event.target.value)}
            />
          )}

          {question.answer_type === "algebra" && (
            <Stack spacing={1}>
              <TextField
                label="Your answer (LaTeX)"
                value={response}
                onChange={(event) => setResponse(event.target.value)}
                placeholder="\frac{a}{b}"
                inputProps={{ spellCheck: false, style: { fontFamily: "monospace" } }}
              />
              {question.symbols?.length > 0 && (
                <MathPreview latex={question.symbols.join(",\\; ")} label="Use only these symbols (\pi is fine too)" />
              )}
              <MathPreview latex={response} label="Preview" />
              <AlgebraNotes latex={response} />
            </Stack>
          )}

          {!["choice", "numeric", "text", "algebra"].includes(question.answer_type) && (
            <Box sx={{ border: 1, borderStyle: "dashed", borderColor: "divider", borderRadius: 1, px: 1.5, py: 1.5 }}>
              <Typography color="text.secondary">Answer here</Typography>
            </Box>
          )}

          <Stack direction="row">
            <Button variant="contained" onClick={handleSubmit} disabled={submitting || response === ""}>
              {submitting ? "Checking…" : "Submit"}
            </Button>
          </Stack>

          {error && <Alert severity="error">{error}</Alert>}
          {result && <Alert severity={resultSeverity(result)}>{result.feedback}</Alert>}
        </Stack>
      </CardContent>
    </Card>
  );
}

// Under the preview: what the checker takes, a live count near the limit, and the server's reasons as
// warnings. Only warnings: Submit stays enabled and the server decides.
function AlgebraNotes({ latex }) {
  const count = lengthCount(latex);
  const warnings = latexWarnings(latex);
  return (
    <Stack spacing={0.5}>
      <Stack direction="row" justifyContent="space-between" spacing={2}>
        <Typography variant="caption" color="text.secondary">
          {INPUT_NOTE}
        </Typography>
        {count && (
          <Typography variant="caption" color={warnings.includes("too_long") ? "error" : "text.secondary"} sx={{ whiteSpace: "nowrap" }}>
            {count}
          </Typography>
        )}
      </Stack>
      {warnings.map((key) => (
        <Alert key={key} severity="warning" sx={{ py: 0 }}>
          {WARNINGS[key]}
        </Alert>
      ))}
    </Stack>
  );
}
