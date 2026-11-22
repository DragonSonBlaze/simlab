import { Accordion, AccordionDetails, AccordionSummary, Alert, Box, Chip, Stack, Typography } from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { metadataStatus, problemText, textMetadataRows } from "../../authoring/metadataView";

// The AI check of a choice question, made by the server on Save. Read-only: the author's own fields
// stay the source of truth, and students never see any of this directly.

const STATUS_CHIP = {
  ok: { label: "AI check done", color: "success" },
  failed: { label: "AI check failed", color: "error" },
  off: { label: "AI check off", color: "default" },
  stale: { label: "Changed since the AI check", color: "warning" },
};

function Links({ links }) {
  const names = [...(links?.controls ?? []), ...(links?.readouts ?? []), ...(links?.tools ?? [])];
  if (names.length === 0) return null;
  return (
    <Typography variant="body2">
      <strong>Uses from the sim:</strong> {names.join(", ")}
    </Typography>
  );
}

// What students may read gets a plain label; what they never see is said outright.
function Shown({ shown, problems }) {
  const reason = shown ? "" : problemText(problems);
  return (
    <Typography component="span" variant="caption" color={shown ? "success.main" : "text.secondary"} sx={{ ml: 0.5 }}>
      {shown ? "(students see this)" : `(not shown to students${reason ? `: ${reason}` : ""})`}
    </Typography>
  );
}

// A written-answer question: the grader's notes and the hint per point, then the known misconceptions.
function TextDetails({ question }) {
  const { points, misconceptions } = textMetadataRows(question);
  return (
    <Stack spacing={1}>
      {points.map((point) => (
        <Box key={point.id}>
          <Typography variant="body2">
            <strong>Point {point.id}:</strong> {point.text}
          </Typography>
          {point.partialIf && (
            <Typography variant="body2" color="text.secondary">
              Half credit if: {point.partialIf}
            </Typography>
          )}
          {point.notEnough && (
            <Typography variant="body2" color="text.secondary">
              Not enough: {point.notEnough}
            </Typography>
          )}
          {point.hint && (
            <Typography variant="body2" color="text.secondary">
              Hint: {point.hint}
              <Shown shown={point.hintShown} problems={point.hintProblems} />
            </Typography>
          )}
        </Box>
      ))}
      {misconceptions.length > 0 && <Typography variant="subtitle2">Known misconceptions</Typography>}
      {misconceptions.map((m) => (
        <Box key={m.id}>
          <Typography variant="body2">
            “{m.statement}” (breaks point {m.point})
          </Typography>
          {m.feedback && (
            <Typography variant="body2" color="text.secondary">
              Feedback: {m.feedback}
              <Shown shown={m.feedbackShown} problems={m.feedbackProblems} />
            </Typography>
          )}
        </Box>
      ))}
    </Stack>
  );
}

export default function MetadataPanel({ question }) {
  const status = metadataStatus(question);
  if (!["choice", "text"].includes(question.answer_type) || status === "none") return null;
  const data = question.metadata.data ?? {};
  const chip = STATUS_CHIP[status];
  const correct = question.choice.options.findIndex((o) => o.uid === question.choice.correct);
  const showData = Boolean(question.metadata.data); // stale still shows the last result, marked as such
  const isText = question.answer_type === "text";

  return (
    <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1, p: 1.5 }}>
      <Stack spacing={1}>
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          <Typography variant="subtitle2">AI check</Typography>
          <Chip size="small" label={chip.label} color={chip.color} variant="outlined" />
        </Stack>

        {status === "stale" && (
          <Typography variant="body2" color="text.secondary">
            Edited since the last AI check. It runs again on Save if the question, options or key changed.
          </Typography>
        )}
        {status === "failed" && (
          <Typography variant="body2" color="text.secondary">
            The check couldn't run ({question.metadata.error || "unknown error"}). It runs again on the next Save.
            Students get your feedback or the generic message meanwhile.
          </Typography>
        )}
        {status === "off" && (
          <Typography variant="body2" color="text.secondary">
            The AI check is turned off on the server.
          </Typography>
        )}

        {showData && isText && <TextDetails question={question} />}
        {showData && isText && data.injection_signals?.length > 0 && (
          <Alert severity="warning" sx={{ py: 0 }}>
            The question's text has phrases that look like instructions to the AI ({data.injection_signals.join(", ")}), so no
            hint or feedback from it is shown to students.
          </Alert>
        )}
        {showData && isText && data.moderation_hidden > 0 && (
          <Alert severity="warning" sx={{ py: 0 }}>
            The moderation check hid {data.moderation_hidden} of the AI's texts. Hidden hints and feedback are never shown to
            students.
          </Alert>
        )}
        {showData && !isText && (
          <>
            <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
              <Typography variant="body2">
                <strong>AI's answer:</strong> option {data.model_pick + 1}
              </Typography>
              {data.model_pick !== correct && (
                <Chip size="small" label="differs from your key" color="error" />
              )}
            </Stack>
            {data.pick_reason && (
              <Typography variant="body2" color="text.secondary">
                {data.pick_reason}
              </Typography>
            )}
            {data.concepts?.length > 0 && (
              <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
                {data.concepts.map((concept) => (
                  <Chip key={concept} size="small" label={concept} />
                ))}
              </Stack>
            )}
            <Links links={data.sim_links} />
            {data.injection_signals?.length > 0 && (
              <Alert severity="warning" sx={{ py: 0 }}>
                The question's text has phrases that look like instructions to the AI ({data.injection_signals.join(", ")}),
                so none of its suggestions are shown to students.
              </Alert>
            )}
            {data.moderation_hidden > 0 && (
              <Alert severity="warning" sx={{ py: 0 }}>
                The moderation check hid {data.moderation_hidden} of the AI's texts. Hidden suggestions are never shown to
                students.
              </Alert>
            )}
            {data.issues?.map((issue) => (
              <Alert key={issue} severity="warning" sx={{ py: 0 }}>
                {issue}
              </Alert>
            ))}
            {data.options?.length > 0 && (
              <Accordion disableGutters elevation={0} sx={{ "&:before": { display: "none" } }}>
                <AccordionSummary expandIcon={<ExpandMoreIcon />} sx={{ px: 0, minHeight: 0 }}>
                  <Typography variant="body2">The idea behind each option</Typography>
                </AccordionSummary>
                <AccordionDetails sx={{ px: 0 }}>
                  <Stack spacing={0.5}>
                    {data.options.map((option, i) => (
                      <Typography key={i} variant="body2">
                        <strong>Option {i + 1}:</strong> {option.idea}
                      </Typography>
                    ))}
                  </Stack>
                </AccordionDetails>
              </Accordion>
            )}
          </>
        )}
      </Stack>
    </Box>
  );
}
