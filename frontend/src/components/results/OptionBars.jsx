import { Box, Stack, Tooltip, Typography } from "@mui/material";
import { optionRows } from "../../authoring/resultsView";

// How many students picked each option. One series (the counts), so no legend: the title says it.
// The correct option is the status "good" green AND labelled "✓ correct", never colour alone.
// Marks: bars at most 20px thick, a 4px rounded data-end and a square baseline; text in text colours.
const BAR = "#2a78d6"; // series 1 (validated with the green: passes every palette check)
const CORRECT = "#0ca30c"; // status "good"

export default function OptionBars({ question }) {
  const rows = optionRows(question);
  return (
    <Stack spacing={1.25} role="list" aria-label="How many students picked each option">
      {rows.map((row) => (
        <Box key={row.key} role="listitem">
          <Typography variant="body2" sx={{ mb: 0.5 }}>
            <strong>{row.label}</strong>
            {row.isCorrect && (
              <Typography component="span" variant="body2" color="success.main" sx={{ ml: 1, fontWeight: 600 }}>
                ✓ correct
              </Typography>
            )}
            <Typography component="span" variant="body2" color="text.secondary" sx={{ ml: 1 }}>
              {row.text}
            </Typography>
          </Typography>
          <Tooltip title={`${row.label}: ${row.count} student${row.count === 1 ? "" : "s"} (${row.share})`} placement="top" arrow>
            {/* The whole row is the hover target, bigger than the bar itself. */}
            <Stack direction="row" alignItems="center" spacing={1} sx={{ minHeight: 28, cursor: "default" }}>
              <Box sx={{ flexGrow: 1, borderLeft: 1, borderColor: "divider" }}>
                <Box
                  sx={{
                    height: 20,
                    width: `${Math.max(row.length * 100, row.count ? 1 : 0)}%`,
                    bgcolor: row.isCorrect ? CORRECT : BAR,
                    borderRadius: "0 4px 4px 0",
                  }}
                />
              </Box>
              <Typography variant="body2" color="text.secondary" sx={{ minWidth: 76, textAlign: "right" }}>
                {row.count} · {row.share}
              </Typography>
            </Stack>
          </Tooltip>
        </Box>
      ))}
    </Stack>
  );
}
