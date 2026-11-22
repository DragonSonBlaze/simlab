import { Box, Stack, Tooltip, Typography } from "@mui/material";
import { scoreColumns } from "../../authoring/resultsView";

// How the graded answers scored, out of 10. One series, so no legend. Columns at most 20px wide with a
// 2px gap, a 4px rounded top and a square baseline; only the tallest column is labelled, the tooltip
// gives every count, and the answers table below lists the answers themselves.
const BAR = "#2a78d6";
const HEIGHT = 120;

export default function ScoreColumns({ question }) {
  const columns = scoreColumns(question);
  return (
    <Box role="img" aria-label={columns.map((c) => `${c.label} out of 10: ${c.count}`).join(", ")}>
      <Stack direction="row" alignItems="flex-end" sx={{ height: HEIGHT + 20, borderBottom: 1, borderColor: "divider", gap: "2px" }}>
        {columns.map((c) => (
          <Tooltip key={c.key} title={`${c.label}/10: ${c.count} answer${c.count === 1 ? "" : "s"}`} placement="top" arrow>
            <Stack alignItems="center" justifyContent="flex-end" sx={{ flex: 1, height: "100%", cursor: "default" }}>
              {c.labelled && (
                <Typography variant="caption" color="text.secondary">
                  {c.count}
                </Typography>
              )}
              <Box sx={{ width: "100%", maxWidth: 20, height: c.height * HEIGHT, bgcolor: BAR, borderRadius: "4px 4px 0 0" }} />
            </Stack>
          </Tooltip>
        ))}
      </Stack>
      <Stack direction="row" sx={{ gap: "2px", mt: 0.5 }}>
        {columns.map((c) => (
          <Typography key={c.key} variant="caption" color="text.secondary" sx={{ flex: 1, textAlign: "center" }}>
            {c.label}
          </Typography>
        ))}
      </Stack>
      <Typography variant="caption" color="text.secondary">
        Score out of 10
      </Typography>
    </Box>
  );
}
