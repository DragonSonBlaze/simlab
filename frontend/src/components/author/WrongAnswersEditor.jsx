import { Button, FormHelperText, IconButton, InputAdornment, Stack, TextField, Typography } from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import { emptyWrongAnswer } from "../../authoring/form";
import { errorProps, fieldKey } from "./fieldErrors";

// Common wrong answers for a numeric question. When a student's answer matches one (within the
// question's tolerance), the grader shows that row's hint instead of a generic "not quite".

const MAX_ROWS = 10; // the server's limit too

const GUIDANCE =
  "Think about the mistakes students commonly make: skipping a unit conversion (cm to m), using g = 10 instead " +
  "of 9.8, leaving Earth's gravity selected. Work out the answer each mistake gives, and write a hint that " +
  "points at the mistake without giving the correct answer.";

// rows: [{uid, value, feedback}]; values stay strings until toPayload, like the correct value.
// errors / onClearError: this question's validation messages, keyed "numeric.wrong_answers.<row uid>.value|feedback".
export default function WrongAnswersEditor({ rows, unit, quid, errors, onClearError, onChange }) {
  const setRow = (uid, patch, field) => {
    onChange(rows.map((row) => (row.uid === uid ? { ...row, ...patch } : row)));
    onClearError(`numeric.wrong_answers.${uid}.${field}`);
    onClearError("numeric.wrong_answers"); // a server error about the list as a whole
  };
  const removeRow = (uid) => {
    onChange(rows.filter((row) => row.uid !== uid));
    onClearError(`numeric.wrong_answers.${uid}.`); // trailing dot: both of this row's fields
    onClearError("numeric.wrong_answers");
  };

  return (
    // Marked as a whole, so a server error about wrong_answers jumps here.
    <Stack spacing={1} data-field={fieldKey(quid, "numeric.wrong_answers")}>
      <Typography variant="subtitle2">Common wrong answers (recommended)</Typography>
      <Typography variant="body2" color="text.secondary">
        {GUIDANCE}
      </Typography>
      {rows.map((row) => (
        <Stack key={row.uid} direction={{ xs: "column", sm: "row" }} spacing={1} alignItems="flex-start">
          <TextField
            label="Wrong value"
            value={row.value}
            onChange={(e) => setRow(row.uid, { value: e.target.value }, "value")}
            size="small"
            inputProps={{ inputMode: "decimal" }}
            InputProps={{ endAdornment: unit.trim() ? <InputAdornment position="end">{unit.trim()}</InputAdornment> : null }}
            sx={{ width: { sm: 180 }, flexShrink: 0 }}
            {...errorProps(errors, quid, `numeric.wrong_answers.${row.uid}.value`)}
          />
          <TextField
            label="Hint for this mistake"
            value={row.feedback}
            onChange={(e) => setRow(row.uid, { feedback: e.target.value }, "feedback")}
            size="small"
            fullWidth
            multiline
            {...errorProps(errors, quid, `numeric.wrong_answers.${row.uid}.feedback`)}
          />
          <IconButton aria-label="Remove wrong answer" onClick={() => removeRow(row.uid)}>
            <CloseIcon fontSize="small" />
          </IconButton>
        </Stack>
      ))}
      {errors["numeric.wrong_answers"] && <FormHelperText error>{errors["numeric.wrong_answers"]}</FormHelperText>}
      <Button
        size="small"
        startIcon={<AddIcon />}
        onClick={() => onChange([...rows, emptyWrongAnswer()])}
        disabled={rows.length >= MAX_ROWS}
        sx={{ alignSelf: "flex-start" }}
      >
        Add a common wrong answer
      </Button>
    </Stack>
  );
}
