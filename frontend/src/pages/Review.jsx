import { useCallback, useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import {
  Alert,
  Button,
  Chip,
  CircularProgress,
  Paper,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
} from "@mui/material";
import { listReview, setReviewed } from "../api";
import { responseText, scoreText } from "../authoring/reviewView";

// The teacher's review list. The guardrails mark an attempt when its answer looked like an
// instruction to the grader, was flagged (or couldn't be checked) by moderation, or couldn't be
// graded. The student already got their grade; this is where the teacher finds out and checks it.

const REASON_COLOR = {
  injection_suspected: "warning",
  input_flagged: "error",
  moderation_unavailable: "default",
  grading_failed: "info",
};

function ReviewItem({ item, onToggle, busy }) {
  const reviewed = Boolean(item.reviewed_at);
  return (
    <Paper variant="outlined" sx={{ p: 2, opacity: reviewed ? 0.7 : 1 }}>
      <Stack spacing={1}>
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          <Typography variant="subtitle2" sx={{ flexGrow: 1 }}>
            {item.challenge.title || `Challenge ${item.challenge.id}`}, question {item.question.number}
          </Typography>
          <Typography variant="caption" color="text.secondary">
            {new Date(item.created_at).toLocaleString()}
          </Typography>
        </Stack>
        <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
          {item.reasons.map((reason) => (
            <Tooltip key={reason.code} title={reason.label}>
              <Chip size="small" color={REASON_COLOR[reason.code] ?? "default"} label={reason.label} />
            </Tooltip>
          ))}
        </Stack>
        {item.injection_signals?.length > 0 && (
          <Typography variant="caption" color="text.secondary">
            Phrases the screen found: {item.injection_signals.map((name) => name.replaceAll("_", " ")).join(", ")}
          </Typography>
        )}
        <Typography variant="body2" color="text.secondary">
          {item.question.prompt}
        </Typography>
        <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", bgcolor: "action.hover", p: 1, borderRadius: 1 }}>
          {responseText(item.response)}
        </Typography>
        <Typography variant="body2">
          <strong>Grade the student saw:</strong> {scoreText(item.score)}
        </Typography>
        <Typography variant="body2">
          <strong>Feedback:</strong> {item.feedback || "–"}
        </Typography>
        <Stack direction="row" spacing={1} alignItems="center">
          <Button size="small" variant={reviewed ? "text" : "contained"} disabled={busy} onClick={() => onToggle(item, !reviewed)}>
            {reviewed ? "Reopen" : "Mark reviewed"}
          </Button>
          <Button size="small" component={RouterLink} to={`/author/${item.challenge.id}/edit`}>
            Open the challenge
          </Button>
        </Stack>
      </Stack>
    </Paper>
  );
}

export default function Review() {
  const [status, setStatus] = useState("open");
  const [data, setData] = useState(null); // null = loading
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(
    () =>
      listReview(status)
        .then((body) => {
          setData(body);
          setError("");
        })
        .catch(() => setError("Could not load the review list.")),
    [status]
  );

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  const toggle = (item, reviewed) => {
    setBusyId(item.id);
    setReviewed(item.id, reviewed)
      .then(load)
      .catch(() => setError("Could not update that answer. Try again."))
      .finally(() => setBusyId(null));
  };

  return (
    <Stack spacing={2}>
      <Stack direction="row" alignItems="center" spacing={2} flexWrap="wrap" useFlexGap>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          Answers to review
        </Typography>
        <ToggleButtonGroup exclusive size="small" value={status} onChange={(_, value) => value && setStatus(value)}>
          <ToggleButton value="open">Open{data ? ` (${data.open_count})` : ""}</ToggleButton>
          <ToggleButton value="reviewed">Reviewed</ToggleButton>
          <ToggleButton value="all">All</ToggleButton>
        </ToggleButtonGroup>
      </Stack>
      <Typography variant="body2" color="text.secondary">
        These answers were graded as usual, but something about them needs a teacher's eye: phrases that look like
        instructions to the grader, a moderation flag, or a grade that couldn't be given.
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!error && data === null && <CircularProgress />}
      {data?.attempts.length === 0 && <Typography color="text.secondary">Nothing to review.</Typography>}
      {data?.attempts.map((item) => (
        <ReviewItem key={item.id} item={item} onToggle={toggle} busy={busyId === item.id} />
      ))}
    </Stack>
  );
}
