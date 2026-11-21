import { Alert, AlertTitle, Box, Stack, Typography } from "@mui/material";

// Errors (block saving) and warnings (don't) from the LAST Save. Nothing here re-checks live.
// Each issue is {quid, field, message}; quid is the question's uid (null = the challenge itself),
// so the label follows the question if the author reorders after saving.
// `field` isn't shown: client fields are internal keys, and server errors put the field in the message.

function IssueList({ issues, questions }) {
  const where = (issue) => {
    if (!issue.quid) return "Challenge";
    const index = questions.findIndex((q) => q.uid === issue.quid);
    return index === -1 ? "A deleted question" : `Question ${index + 1}`;
  };
  return (
    <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
      {issues.map((issue, i) => (
        <li key={i}>
          <Typography variant="body2">
            <strong>{where(issue)}</strong>: {issue.message}
          </Typography>
        </li>
      ))}
    </Box>
  );
}

export default function IssuesPanel({ errors, warnings, questions }) {
  if (errors.length === 0 && warnings.length === 0) return null;
  return (
    <Stack spacing={1}>
      {errors.length > 0 && (
        <Alert severity="error">
          <AlertTitle>
            {errors.length} error{errors.length > 1 ? "s" : ""}. Nothing was saved.
          </AlertTitle>
          <IssueList issues={errors} questions={questions} />
        </Alert>
      )}
      {warnings.length > 0 && (
        <Alert severity="warning">
          <AlertTitle>
            {warnings.length} warning{warnings.length > 1 ? "s" : ""}. Saved anyway; worth a look.
          </AlertTitle>
          <IssueList issues={warnings} questions={questions} />
        </Alert>
      )}
    </Stack>
  );
}
