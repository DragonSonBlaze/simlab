import { useState } from "react";
import {
  Checkbox,
  Paper,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Tooltip,
  Typography,
} from "@mui/material";
import {
  fmtCost,
  fmtDate,
  fmtMs,
  fmtPass,
  fmtPercent,
  fmtTokens,
  shorten,
} from "../../evaluation/evalHelpers";

// Every eval run, newest first. Tick one run to see its cases, or two to compare them.

const COLUMNS = [
  "", "Label", "Prompt", "Model", "Date", "Pass", "Line agreement", "Feedback OK", "Quote failures",
  "Latency avg / max", "Tokens in / out", "Est. cost", "Notes",
];

// "backend/challenges/prompts/grade_text_v2.md" -> "grade_text_v2.md": the version is what matters.
const promptName = (prompt) => String(prompt ?? "").split("/").pop() || "–";

export default function RunsTable({ runs, selected, onToggle }) {
  const [expanded, setExpanded] = useState([]); // ids of runs whose notes are shown in full
  const toggleNotes = (id) =>
    setExpanded((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));
  const full = selected.length >= 2;

  return (
    // Many columns: let the table scroll sideways instead of squashing on small screens.
    <TableContainer component={Paper} variant="outlined">
      <Table size="small">
        <TableHead>
          <TableRow>
            {COLUMNS.map((name) => (
              <TableCell key={name} sx={{ whiteSpace: "nowrap" }}>
                {name}
              </TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {runs.map((run) => {
            const isSelected = selected.includes(run.id);
            const cost = run.grading_cost ?? {};
            const notesOpen = expanded.includes(run.id);
            return (
              <TableRow key={run.id} selected={isSelected} hover>
                <TableCell padding="checkbox">
                  {/* At most two runs: the others are disabled until one is unticked. */}
                  <Tooltip title={full && !isSelected ? "Untick a run first (compare at most 2)" : ""}>
                    <span>
                      <Checkbox
                        checked={isSelected}
                        disabled={full && !isSelected}
                        onChange={() => onToggle(run.id)}
                        inputProps={{ "aria-label": `Select run ${run.label || run.id}` }}
                      />
                    </span>
                  </Tooltip>
                </TableCell>
                <TableCell sx={{ fontWeight: 600 }}>{run.label || `Run ${run.id}`}</TableCell>
                <TableCell>{promptName(run.prompt)}</TableCell>
                <TableCell>{run.model || "–"}</TableCell>
                <TableCell sx={{ whiteSpace: "nowrap" }}>{fmtDate(run.created_at)}</TableCell>
                <TableCell sx={{ whiteSpace: "nowrap" }}>{fmtPass(run)}</TableCell>
                <TableCell>{fmtPercent(run.score)}</TableCell>
                <TableCell>{fmtPercent(run.metrics?.feedback_ok_rate)}</TableCell>
                <TableCell>{fmtPercent(run.metrics?.quote_failure_rate)}</TableCell>
                <TableCell sx={{ whiteSpace: "nowrap" }}>
                  {fmtMs(cost.avg_latency_ms)} / {fmtMs(cost.max_latency_ms)}
                </TableCell>
                <TableCell sx={{ whiteSpace: "nowrap" }}>
                  {fmtTokens(cost.avg_input_tokens)} / {fmtTokens(cost.avg_output_tokens)}
                </TableCell>
                <TableCell>{fmtCost(cost.estimated_cost_usd)}</TableCell>
                <TableCell sx={{ minWidth: 220 }}>
                  {run.notes ? (
                    <Typography
                      variant="body2"
                      onClick={() => toggleNotes(run.id)}
                      title={notesOpen ? "Click to shorten" : "Click to read in full"}
                      sx={{ cursor: "pointer", whiteSpace: notesOpen ? "pre-wrap" : "normal" }}
                    >
                      {notesOpen ? run.notes : shorten(run.notes, 60)}
                    </Typography>
                  ) : (
                    "–"
                  )}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </TableContainer>
  );
}
