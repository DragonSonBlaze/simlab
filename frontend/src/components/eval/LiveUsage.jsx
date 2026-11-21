import { Box, CircularProgress, Grid, Paper, Stack, Typography } from "@mui/material";
import { fmtCost, fmtMs, fmtTokens, usageForStage } from "../../evaluation/evalHelpers";

// What grading real student answers costs and how long it takes: the LLM calls made outside evals,
// for the grade_text stage. The page fetches /api/llm-usage/ and passes it in.
// status: "loading" | "ok" | "missing" (API not there yet) | "error".

function Stat({ label, value }) {
  return (
    <Grid item xs={6} sm={4} md={3}>
      <Typography variant="caption" color="text.secondary">
        {label}
      </Typography>
      <Typography variant="body1" fontWeight={600}>
        {value}
      </Typography>
    </Grid>
  );
}

export default function LiveUsage({ status, data }) {
  const usage = usageForStage(data, "grade_text");

  let body;
  if (status === "loading") body = <CircularProgress size={24} />;
  else if (status === "missing") body = <Typography color="text.secondary">The usage API isn't available yet.</Typography>;
  else if (status === "error") body = <Typography color="text.secondary">Couldn't load live usage.</Typography>;
  else if (!usage || !usage.calls) {
    body = <Typography color="text.secondary">No student text answers have been graded by the LLM yet.</Typography>;
  } else {
    body = (
      <Grid container spacing={2}>
        <Stat label="LLM calls" value={fmtTokens(usage.calls)} />
        <Stat label="Avg latency per call" value={fmtMs(usage.avg_latency_ms)} />
        <Stat label="Max latency per call" value={fmtMs(usage.max_latency_ms)} />
        <Stat label="Failed calls" value={fmtTokens(usage.failures)} />
        <Stat label="Avg tokens in" value={fmtTokens(usage.avg_input_tokens)} />
        <Stat label="Avg tokens out" value={fmtTokens(usage.avg_output_tokens)} />
        <Stat label="Estimated cost" value={fmtCost(usage.estimated_cost_usd)} />
      </Grid>
    );
  }

  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Stack spacing={1.5}>
        <Box>
          <Typography variant="h6">Live grading</Typography>
          <Typography variant="body2" color="text.secondary">
            Text answers from real students graded by the LLM (eval runs not included).
          </Typography>
        </Box>
        {body}
      </Stack>
    </Paper>
  );
}
