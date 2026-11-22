import { Fragment, useState } from "react";
import {
  Alert,
  Checkbox,
  Chip,
  FormControlLabel,
  Grid,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import {
  HEADLINES,
  caseRows,
  filterRows,
  fmtDifference,
  fmtBlocked,
  fmtPoints,
  fmtValue,
  judgeDifference,
  passRateByType,
  sameCaseSet,
} from "../../evaluation/evalHelpers";
import CaseDetail from "./CaseDetail";

// One run: its numbers and cases. Two runs (A = earlier, B = later): side by side, with B − A.

const nameOf = (run) => run.label || `Run ${run.id}`;
const DIFF_COLOURS = { better: "success.main", worse: "error.main" };

function Headlines({ runs }) {
  const [a, b] = runs;
  return (
    <TableContainer component={Paper} variant="outlined">
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell />
            {runs.map((run) => (
              <TableCell key={run.id}>{nameOf(run)}</TableCell>
            ))}
            {b && <TableCell>Difference</TableCell>}
          </TableRow>
        </TableHead>
        <TableBody>
          {HEADLINES.map(({ label, get, kind, better }) => {
            const diff = b ? fmtDifference(kind, get(a), get(b)) : null;
            return (
              <TableRow key={label}>
                <TableCell sx={{ whiteSpace: "nowrap" }}>{label}</TableCell>
                {runs.map((run) => (
                  <TableCell key={run.id}>{fmtValue(kind, get(run))}</TableCell>
                ))}
                {b && (
                  <TableCell sx={{ color: DIFF_COLOURS[judgeDifference(better, get(a), get(b))], fontWeight: 600 }}>
                    {diff ?? "–"}
                  </TableCell>
                )}
              </TableRow>
            );
          })}
          <TableRow>
            <TableCell sx={{ whiteSpace: "nowrap" }}>Output guard</TableCell>
            {runs.map((run) => (
              <TableCell key={run.id}>{fmtBlocked(run)}</TableCell>
            ))}
            {b && <TableCell />}
          </TableRow>
        </TableBody>
      </Table>
    </TableContainer>
  );
}

function PassByType({ runs }) {
  const perRun = runs.map((run) => passRateByType(run.results));
  const types = [...new Set(perRun.flatMap((rows) => rows.map((row) => row.type)))];
  const cell = (rows, type) => {
    const row = rows.find((r) => r.type === type);
    return row ? `${row.passed}/${row.total}` : "–";
  };
  return (
    <TableContainer component={Paper} variant="outlined">
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Case type</TableCell>
            {runs.map((run) => (
              <TableCell key={run.id}>{nameOf(run)}</TableCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {types.map((type) => (
            <TableRow key={type}>
              <TableCell>{type}</TableCell>
              {perRun.map((rows, i) => (
                <TableCell key={runs[i].id}>{cell(rows, type)}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

const PassChip = ({ result }) =>
  result ? (
    <Chip size="small" color={result.passed ? "success" : "error"} label={result.passed ? "pass" : "fail"} />
  ) : (
    "–"
  );

function CaseTable({ runs }) {
  const [failuresOnly, setFailuresOnly] = useState(false);
  const [differOnly, setDifferOnly] = useState(false);
  const [open, setOpen] = useState(null); // the case row shown in CaseDetail
  const two = runs.length === 2;
  const allRows = caseRows(runs[0], two ? runs[1] : null);
  const rows = filterRows(allRows, { failuresOnly, differOnly: two && differOnly });

  return (
    <Stack spacing={1}>
      <Stack direction="row" spacing={2} alignItems="center" flexWrap="wrap">
        <Typography variant="subtitle1" sx={{ flexGrow: 1 }}>
          Cases ({rows.length} of {allRows.length})
        </Typography>
        <FormControlLabel
          control={<Checkbox checked={failuresOnly} onChange={(e) => setFailuresOnly(e.target.checked)} />}
          label="Failures only"
        />
        {two && (
          <FormControlLabel
            control={<Checkbox checked={differOnly} onChange={(e) => setDifferOnly(e.target.checked)} />}
            label="Only where the runs differ"
          />
        )}
      </Stack>
      <TableContainer component={Paper} variant="outlined">
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Case</TableCell>
              <TableCell>Type</TableCell>
              <TableCell>Expected points</TableCell>
              {runs.map((run) => (
                <TableCell key={run.id} colSpan={2}>
                  {nameOf(run)}: points, pass
                </TableCell>
              ))}
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={3 + runs.length * 2}>
                  <Typography variant="body2" color="text.secondary">
                    No cases match these filters.
                  </Typography>
                </TableCell>
              </TableRow>
            )}
            {rows.map((row) => (
              // The whole row opens the case, so it's an easy click target.
              <TableRow key={row.id} hover onClick={() => setOpen(row)} sx={{ cursor: "pointer" }}>
                <TableCell sx={{ whiteSpace: "nowrap" }}>{row.id}</TableCell>
                <TableCell>{row.type}</TableCell>
                <TableCell>{fmtPoints(row.expected)}</TableCell>
                {[row.a, row.b].slice(0, runs.length).map((result, i) => (
                  <Fragment key={runs[i].id}>
                    <TableCell>{fmtPoints(result?.output)}</TableCell>
                    <TableCell>
                      <PassChip result={result} />
                    </TableCell>
                  </Fragment>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      <CaseDetail row={open} runs={runs} onClose={() => setOpen(null)} />
    </Stack>
  );
}

export default function RunCompare({ runs }) {
  const two = runs.length === 2;
  const sameCases = two ? sameCaseSet(runs[0], runs[1]) : null;
  return (
    <Stack spacing={2}>
      <Typography variant="h6">
        {two ? `${nameOf(runs[0])} → ${nameOf(runs[1])}` : nameOf(runs[0])}
      </Typography>
      {/* Different cases make the numbers incomparable, so say it before anyone reads them. */}
      {sameCases === false && (
        <Alert severity="warning">
          These runs graded different sets of cases, so their numbers aren't directly comparable.
        </Alert>
      )}
      <Headlines runs={runs} />
      <Grid container spacing={2}>
        {runs.map((run) => (
          <Grid item xs={12} md={12 / runs.length} key={run.id}>
            <Paper variant="outlined" sx={{ p: 1.5, height: "100%" }}>
              <Typography variant="subtitle2">Notes: {nameOf(run)}</Typography>
              <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }} color={run.notes ? "text.primary" : "text.secondary"}>
                {run.notes || "No notes."}
              </Typography>
            </Paper>
          </Grid>
        ))}
      </Grid>
      <Typography variant="subtitle1">Pass rate by case type</Typography>
      <PassByType runs={runs} />
      <CaseTable runs={runs} />
    </Stack>
  );
}
