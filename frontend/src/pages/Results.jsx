import { useEffect, useState } from "react";
import { Link as RouterLink, useParams } from "react-router-dom";
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Button,
  Chip,
  CircularProgress,
  Grid,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { getChallengeStats } from "../api";
import { responseText } from "../authoring/reviewView";
import { outOf10, overview, summary } from "../authoring/resultsView";
import OptionBars from "../components/results/OptionBars";
import ScoreColumns from "../components/results/ScoreColumns";

// Per-question results for the teacher: what students submitted, how they scored, and the feedback
// they were given. Attempts are anonymous (no logins yet), so this is the class as a whole.

function Stat({ label, value }) {
  return (
    <Grid item xs={6} sm={3}>
      <Typography variant="caption" color="text.secondary">
        {label}
      </Typography>
      <Typography variant="h6">{value}</Typography>
    </Grid>
  );
}

// The whole challenge at a glance; each row jumps to its question below.
function Overview({ questions }) {
  const { rows, tiles } = overview(questions);
  const jump = (id) => document.getElementById(`question-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Stack spacing={2}>
        <Typography variant="subtitle1">Class overview</Typography>
        <Grid container spacing={2}>
          {tiles.map((t) => (
            <Stat key={t.label} {...t} />
          ))}
        </Grid>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Question</TableCell>
              <TableCell>Type</TableCell>
              <TableCell align="right">Answers</TableCell>
              <TableCell align="right">Correct</TableCell>
              <TableCell align="right">Average</TableCell>
              <TableCell align="right">Need review</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.id} hover onClick={() => jump(r.id)} sx={{ cursor: "pointer" }}>
                <TableCell>Question {r.number}</TableCell>
                <TableCell>{r.type}</TableCell>
                <TableCell align="right">{r.answers}</TableCell>
                <TableCell align="right">{r.correct}</TableCell>
                <TableCell align="right">{r.average}</TableCell>
                <TableCell align="right">{r.needsReview || "–"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Stack>
    </Paper>
  );
}

function QuestionResults({ q }) {
  return (
    <Paper variant="outlined" sx={{ p: 2, scrollMarginTop: 16 }} id={`question-${q.id}`}>
      <Stack spacing={2}>
        <Stack direction="row" spacing={1} alignItems="center">
          <Typography variant="subtitle1">Question {q.number}</Typography>
          <Chip size="small" variant="outlined" label={q.answer_type || "no type"} />
        </Stack>
        <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: "pre-wrap" }}>
          {q.prompt}
        </Typography>
        <Grid container spacing={2}>
          {summary(q).map((s) => (
            <Stat key={s.label} {...s} />
          ))}
        </Grid>

        {q.attempts === 0 ? (
          <Typography color="text.secondary">No answers yet.</Typography>
        ) : (
          <>
            {q.options ? (
              <Stack spacing={1}>
                <Typography variant="subtitle2">How many students picked each option</Typography>
                <OptionBars question={q} />
                {q.invalid > 0 && (
                  <Typography variant="caption" color="text.secondary">
                    {q.invalid} submission{q.invalid === 1 ? "" : "s"} picked no valid option.
                  </Typography>
                )}
              </Stack>
            ) : (
              <Stack spacing={1}>
                <Typography variant="subtitle2">Scores of the graded answers</Typography>
                <ScoreColumns question={q} />
              </Stack>
            )}

            <Stack spacing={1}>
              <Typography variant="subtitle2">Feedback students got</Typography>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>Feedback</TableCell>
                    <TableCell align="right">Students</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {q.feedback.map((f) => (
                    <TableRow key={f.text}>
                      <TableCell>{f.text}</TableCell>
                      <TableCell align="right">{f.count}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Stack>

            <Accordion disableGutters variant="outlined">
              <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                <Typography variant="subtitle2">Latest answers ({q.answers.length})</Typography>
              </AccordionSummary>
              <AccordionDetails sx={{ p: 0 }}>
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Answer</TableCell>
                      <TableCell>Score</TableCell>
                      <TableCell>Feedback</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {q.answers.map((a) => (
                      <TableRow key={a.id}>
                        <TableCell sx={{ whiteSpace: "pre-wrap", maxWidth: 360 }}>
                          {q.options ? q.options[a.response]?.text ?? responseText(a.response) : responseText(a.response)}
                          {a.flagged && <Chip size="small" color="warning" label="needs review" sx={{ ml: 1 }} />}
                        </TableCell>
                        <TableCell sx={{ whiteSpace: "nowrap" }}>{a.score === null ? "not graded" : outOf10(a.score)}</TableCell>
                        <TableCell>{a.feedback || "–"}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </AccordionDetails>
            </Accordion>
          </>
        )}
      </Stack>
    </Paper>
  );
}

export default function Results() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setData(null);
    getChallengeStats(id)
      .then(setData)
      .catch(() => setError("Could not load the results."));
  }, [id]);

  return (
    <Stack spacing={2}>
      <Stack direction="row" alignItems="center" spacing={1} flexWrap="wrap" useFlexGap>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          Class results{data ? `: ${data.challenge.title || `Challenge ${data.challenge.id}`}` : ""}
        </Typography>
        <Button component={RouterLink} to={`/author/${id}/edit`}>
          Edit
        </Button>
        <Button component={RouterLink} to="/author">
          All challenges
        </Button>
      </Stack>
      <Typography variant="body2" color="text.secondary">
        Every student answer, per question: how the class did, and the feedback each answer got. Answers aren't linked to
        students yet, so this is the class as a whole.
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!error && data === null && <CircularProgress />}
      {data && <Overview questions={data.questions} />}
      {data?.questions.map((q) => (
        <QuestionResults key={q.id} q={q} />
      ))}
    </Stack>
  );
}
