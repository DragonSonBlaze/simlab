import { useEffect, useState } from "react";
import { Alert, Box, CircularProgress, Stack, Typography } from "@mui/material";
import { getLlmUsage, getRun, listRuns } from "../evalApi";
import { isNotFound, orderForCompare, toggleSelection } from "../evaluation/evalHelpers";
import LiveUsage from "../components/eval/LiveUsage";
import RunCompare from "../components/eval/RunCompare";
import RunsTable from "../components/eval/RunsTable";
import AlgebraEvalSection from "../components/eval/AlgebraEvalSection";
import { ALGEBRA_TASKS } from "../evaluation/algebraEval";

// The evals: the text-answer grader (every run, a comparison of one or two runs), then the algebra arm's
// two LLM tasks, each in its own section, and live usage.
// This page does all the fetching; the components under components/eval/ only display what they're given.

function NoRunsYet() {
  return (
    <Alert severity="info">
      No evaluation runs yet. Run{" "}
      <Box component="code" sx={{ fontFamily: "monospace" }}>
        docker compose exec api python manage.py evaluate grade_text
      </Box>{" "}
      in backend/.
    </Alert>
  );
}

export default function Evaluation() {
  const [runs, setRuns] = useState([]);
  const [runsStatus, setRunsStatus] = useState("loading"); // loading | ok | missing | error
  const [selected, setSelected] = useState([]); // run ids, at most 2
  const [details, setDetails] = useState({}); // run id -> the run with its results
  const [detailError, setDetailError] = useState("");
  const [usage, setUsage] = useState({ status: "loading", data: null });

  useEffect(() => {
    listRuns()
      .then((data) => {
        setRuns(data);
        setRunsStatus("ok");
        // Start on the latest comparison: the two newest text-grader runs (or the only one).
        setSelected(data.filter((run) => run.task === "grade_text").slice(0, 2).map((run) => run.id));
      })
      // A 404 means the eval API isn't deployed yet: that's "no runs", not a failure.
      .catch((err) => setRunsStatus(isNotFound(err) ? "missing" : "error"));
    getLlmUsage()
      .then((data) => setUsage({ status: "ok", data }))
      .catch((err) => setUsage({ status: isNotFound(err) ? "missing" : "error", data: null }));
  }, []);

  // Fetch the cases of newly ticked runs once; runs already fetched are kept.
  useEffect(() => {
    const missing = selected.filter((id) => !details[id]);
    if (missing.length === 0) return undefined;
    let current = true; // ignore answers that arrive after the selection changed again
    setDetailError("");
    Promise.all(missing.map((id) => getRun(id)))
      .then((list) => {
        if (!current) return;
        setDetails((prev) => ({ ...prev, ...Object.fromEntries(list.map((run, i) => [missing[i], run])) }));
      })
      .catch(() => current && setDetailError("Couldn't load the cases for the selected run."));
    return () => {
      current = false;
    };
    // Only a new selection should trigger a fetch; `details` filling in must not.
  }, [selected]);

  const chosen = selected.map((id) => details[id]).filter(Boolean);
  const stillLoading = chosen.length < selected.length && !detailError;
  const textRuns = runs.filter((run) => run.task === "grade_text");
  const noRuns = runsStatus === "missing" || (runsStatus === "ok" && textRuns.length === 0);

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h5">Evaluation</Typography>
        <Typography color="text.secondary">
          Each run grades the hand-labelled text answers with one prompt and model. Tick one run to see its cases, or
          two to compare them.
        </Typography>
      </Box>

      {runsStatus === "loading" && <CircularProgress />}
      {runsStatus === "error" && (
        <Alert severity="error">Couldn't load the evaluation runs. Is the backend running on port 8000?</Alert>
      )}
      {noRuns && <NoRunsYet />}

      {runsStatus === "ok" && textRuns.length > 0 && (
        <>
          <RunsTable runs={textRuns} selected={selected} onToggle={(id) => setSelected((s) => toggleSelection(s, id))} />
          {selected.length === 0 && (
            <Typography color="text.secondary">Tick a run to see its cases, or two to compare them.</Typography>
          )}
          {detailError && <Alert severity="error">{detailError}</Alert>}
          {stillLoading && <CircularProgress />}
          {!stillLoading && chosen.length > 0 && <RunCompare runs={orderForCompare(chosen)} />}
        </>
      )}

      {runsStatus === "ok" && ALGEBRA_TASKS.map((task) => <AlgebraEvalSection key={task} task={task} runs={runs} />)}

      <LiveUsage status={usage.status} data={usage.data} />
    </Stack>
  );
}
