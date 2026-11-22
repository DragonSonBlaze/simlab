import { Box, Typography } from "@mui/material";
import "katex/dist/katex.min.css";
import { renderLatex } from "./latexCheck.js";

// How a LaTeX expression renders, as the student or author types it, so a typo shows before Submit.
// On a LaTeX error the plain source is shown with KaTeX's message (it names the position) under it.
// KaTeX accepts far more than the grader reads, so this is a preview, not the grader's reading.
export default function MathPreview({ latex, label = "Preview" }) {
  const text = (latex ?? "").trim();
  if (!text) return null;
  const { html, error } = renderLatex(text);
  return (
    <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1, px: 1.5, py: 0.5, overflowX: "auto" }}>
      <Typography variant="caption" color="text.secondary">
        {label}
      </Typography>
      {error ? (
        <>
          <Typography sx={{ fontFamily: "monospace", whiteSpace: "pre-wrap", wordBreak: "break-word", my: 0.5 }}>{text}</Typography>
          <Typography variant="body2" color="error" sx={{ mb: 0.5 }}>
            {error}
          </Typography>
        </>
      ) : (
        <Box dangerouslySetInnerHTML={{ __html: html }} />
      )}
    </Box>
  );
}
