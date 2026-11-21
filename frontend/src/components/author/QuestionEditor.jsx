import { useState } from "react";
import { Box, Button, Chip, Divider, IconButton, MenuItem, Paper, Stack, TextField, Typography } from "@mui/material";
import ArrowDownwardIcon from "@mui/icons-material/ArrowDownward";
import ArrowUpwardIcon from "@mui/icons-material/ArrowUpward";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import { KINDS, answerTypesFor, stepsFromSetup } from "../../authoring/form";
import AnswerKeyEditor from "./AnswerKeyEditor";
import ConfirmDialog from "./ConfirmDialog";
import { errorProps, fieldKey } from "./fieldErrors";
import MetadataPanel from "./MetadataPanel";
import SetupValuesEditor from "./SetupValuesEditor";

// One question card. It never changes state itself: every edit goes up through onChange(patch),
// which AddChallenge turns into an update_question action.
// errors: this question's messages from the last Save, {field: message}. Editing a field calls
// onClearError(field) so its red outline goes away; the full check runs again on the next Save.
export default function QuestionEditor({
  question,
  number,
  isFirst,
  isLast,
  sim,
  errors,
  errorCount,
  onChange,
  onClearError,
  onMove,
  onRemove,
}) {
  const [confirmSteps, setConfirmSteps] = useState(false);
  const steps = stepsFromSetup(question.setup_rows, sim);
  const quid = question.uid;

  const setStepsText = (text) => {
    onChange({ setup_instructions: text });
    onClearError("setup_instructions");
  };

  const writeSteps = () => {
    // Don't silently overwrite steps the author wrote by hand.
    if (question.setup_instructions.trim()) setConfirmSteps(true);
    else setStepsText(steps);
  };

  const setAnswerType = (answer_type) => {
    onChange({ answer_type });
    // The old type's key is no longer checked, so drop its errors (trailing dot = everything under it).
    ["numeric.", "choice.", "text.", "algebra."].forEach(onClearError);
  };

  return (
    // Marked as a whole, so a server issue with no matching input can still jump here.
    <Paper variant="outlined" sx={{ p: 2 }} data-field={fieldKey(quid, "question")}>
      <Stack spacing={2}>
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          <Typography variant="subtitle1" sx={{ mr: 1 }}>
            Question {number}
          </Typography>
          <TextField
            select
            label="Kind"
            value={question.kind}
            onChange={(e) => onChange({ kind: e.target.value })}
            size="small"
            // Show "(none)" for kind "" instead of an empty box (MUI treats "" as unfilled by default).
            SelectProps={{ displayEmpty: true }}
            InputLabelProps={{ shrink: true }}
          >
            {/* Kind is optional on the server; older challenges have none. */}
            <MenuItem value="">(none)</MenuItem>
            {KINDS.map((kind) => (
              <MenuItem key={kind} value={kind}>
                {kind}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            select
            label="Answer type"
            value={question.answer_type}
            onChange={(e) => setAnswerType(e.target.value)}
            size="small"
          >
            {answerTypesFor(question.answer_type).map((type) => (
              <MenuItem key={type} value={type}>
                {type === "numeric" ? "numeric (frozen)" : type}
              </MenuItem>
            ))}
          </TextField>
          {errorCount > 0 && <Chip size="small" color="error" label={`${errorCount} error${errorCount > 1 ? "s" : ""}`} />}
          <Box sx={{ flexGrow: 1 }} />
          <IconButton aria-label="Move up" onClick={() => onMove(-1)} disabled={isFirst}>
            <ArrowUpwardIcon fontSize="small" />
          </IconButton>
          <IconButton aria-label="Move down" onClick={() => onMove(1)} disabled={isLast}>
            <ArrowDownwardIcon fontSize="small" />
          </IconButton>
          <IconButton aria-label="Delete question" onClick={onRemove}>
            <DeleteOutlineIcon fontSize="small" />
          </IconButton>
        </Stack>

        <TextField
          label="Prompt"
          value={question.prompt}
          onChange={(e) => {
            onChange({ prompt: e.target.value });
            onClearError("prompt");
          }}
          multiline
          minRows={2}
          fullWidth
          {...errorProps(errors, quid, "prompt")}
        />

        <Stack spacing={1}>
          <TextField
            label="Set-up steps (students see these)"
            value={question.setup_instructions}
            onChange={(e) => setStepsText(e.target.value)}
            multiline
            minRows={2}
            fullWidth
            {...errorProps(errors, quid, "setup_instructions")}
          />
          <Button size="small" onClick={writeSteps} disabled={!steps} sx={{ alignSelf: "flex-start" }}>
            Write steps from values
          </Button>
        </Stack>

        <SetupValuesEditor
          rows={question.setup_rows}
          sim={sim}
          quid={quid}
          errors={errors}
          onClearError={onClearError}
          onChange={(setup_rows) => onChange({ setup_rows })}
        />

        <Divider />
        <Typography variant="subtitle2">Answer key</Typography>
        <AnswerKeyEditor question={question} errors={errors} onClearError={onClearError} onChange={onChange} />
        <MetadataPanel question={question} />
      </Stack>

      <ConfirmDialog
        open={confirmSteps}
        title="Replace the set-up steps?"
        message={`This replaces what's in the box with: "${steps}"`}
        confirmLabel="Replace"
        onConfirm={() => {
          setStepsText(steps);
          setConfirmSteps(false);
        }}
        onClose={() => setConfirmSteps(false)}
      />
    </Paper>
  );
}
