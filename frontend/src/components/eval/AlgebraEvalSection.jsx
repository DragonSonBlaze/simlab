import { useState } from "react";
import {
  Alert,
  Box,
  Chip,
  CircularProgress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { getRun } from "../../evalApi";
import { TASK_INFO, caseRowsFor, runColumns, runsForTask } from "../../evaluation/algebraEval";
import { fmtDate } from "../../evaluation/evalHelpers";
import MathPreview from "../MathPreview";

// One algebra eval task: its runs with the numbers that suit it, and a run's cases on click.
function CaseTable({ run }) {
  const rows = caseRowsFor(run);
  const isMetadata = run.task === "metadata_algebra";
  return (
    <TableContainer sx={{ border: 1, borderColor: "divider", borderRadius: 1 }}>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Case</TableCell>
            <TableCell>{isMetadata ? "True key" : "Answer"}</TableCell>
            <TableCell>{isMetadata ? "The two answers" : "Feedback the student reads"}</TableCell>
            {!isMetadata && <TableCell>Step</TableCell>}
            {!isMetadata && <TableCell>Wrong line verified</TableCell>}
            <TableCell>Result</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.id}>
              <TableCell>{row.id}</TableCell>
              <TableCell sx={{ minWidth: 140 }}>
                <MathPreview latex={isMetadata ? row.expected : row.answer} label="" />
              </TableCell>
              <TableCell sx={{ minWidth: 220 }}>
                {isMetadata ? (
                  row.answers.map((a, i) => <MathPreview key={i} latex={a} label={`Call ${i + 1}`} />)
                ) : (
                  <Stack spacing={0.5}>
                    <Typography variant="body2">{row.feedback}</Typography>
                    {row.firstWrong && (
                      <Typography variant="caption" color="text.secondary">
                        For the teacher: {row.firstWrong}
                      </Typography>
                    )}
                  </Stack>
                )}
              </TableCell>
              {!isMetadata && <TableCell>{row.step}</TableCell>}
              {!isMetadata && <TableCell>{row.verified}</TableCell>}
              <TableCell>
                <Chip size="small" label={row.passed ? "pass" : "fail"} color={row.passed ? "success" : "error"} variant="outlined" />
                {row.detail && (
                  <Typography variant="caption" color="text.secondary" display="block">
                    {row.detail}
                  </Typography>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export default function AlgebraEvalSection({ task, runs }) {
  const info = TASK_INFO[task];
  const own = runsForTask(runs, task);
  const [open, setOpen] = useState(null); // the run whose cases are shown
  const [status, setStatus] = useState("idle"); // idle | loading | error

  const toggle = (id) => {
    if (open?.id === id) return setOpen(null);
    setStatus("loading");
    getRun(id)
      .then((run) => {
        setOpen(run);
        setStatus("idle");
      })
      .catch(() => setStatus("error"));
  };

  const columns = own.length ? runColumns(own[0]).map(([label]) => label) : [];
  return (
    <Stack spacing={1.5}>
      <Box>
        <Typography variant="h6">{info.title}</Typography>
        <Typography variant="body2" color="text.secondary">
          {info.about}
        </Typography>
      </Box>
      {own.length === 0 ? (
        <Alert severity="info">
          No runs yet. Run{" "}
          <Box component="code" sx={{ fontFamily: "monospace" }}>
            docker compose exec api {info.command}
          </Box>{" "}
          in backend/.
        </Alert>
      ) : (
        <TableContainer sx={{ border: 1, borderColor: "divider", borderRadius: 1 }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Run</TableCell>
                {columns.map((label) => (
                  <TableCell key={label}>{label}</TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {own.map((run) => (
                <TableRow key={run.id} hover selected={open?.id === run.id} onClick={() => toggle(run.id)} sx={{ cursor: "pointer" }}>
                  <TableCell sx={{ minWidth: 200 }}>
                    <Typography variant="body2">
                      <strong>#{run.id}</strong> {run.label}
                    </Typography>
                    <Typography variant="caption" color="text.secondary" display="block">
                      {fmtDate(run.created_at)} · {run.prompt} · {run.model}
                    </Typography>
                    {run.notes && (
                      <Typography variant="caption" color="text.secondary" display="block" sx={{ whiteSpace: "pre-wrap" }}>
                        {run.notes}
                      </Typography>
                    )}
                  </TableCell>
                  {runColumns(run).map(([label, value]) => (
                    <TableCell key={label}>{value}</TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
      {status === "loading" && <CircularProgress size={24} />}
      {status === "error" && <Alert severity="error">Couldn't load the run's cases.</Alert>}
      {open && <CaseTable run={open} />}
    </Stack>
  );
}
