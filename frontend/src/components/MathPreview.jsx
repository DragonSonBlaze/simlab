import { Box, Typography } from "@mui/material";
import katex from "katex";
import "katex/dist/katex.min.css";

// How a LaTeX expression reads, as the student or author types it, so a typo shows before Submit.
// KaTeX escapes everything it renders and, with trust off, runs no commands like \href, so the
// HTML is safe to insert. A LaTeX error is shown in red instead of thrown.
export default function MathPreview({ latex, label = "Preview" }) {
  const text = (latex ?? "").trim();
  if (!text) return null;
  const html = katex.renderToString(text, {
    throwOnError: false,
    displayMode: true,
    trust: false,
    maxSize: 20,
    maxExpand: 200,
  });
  return (
    <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1, px: 1.5, py: 0.5, overflowX: "auto" }}>
      <Typography variant="caption" color="text.secondary">
        {label}
      </Typography>
      <Box dangerouslySetInnerHTML={{ __html: html }} />
    </Box>
  );
}
