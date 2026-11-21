import {
  Button,
  IconButton,
  Radio,
  RadioGroup,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import { emptyOption, parseNumber } from "../../authoring/form";
import StringListEditor from "./StringListEditor";

// Each key editor gets only its own block (q.numeric, q.choice or q.text) and returns the whole new block.
// The other blocks stay untouched in the form, so switching the answer type back restores them.

const short = (x) => Number(x.toPrecision(2)); // 4.2408 -> 4.2, for hints only

// The converted tolerance, so the author sees both forms: "±0.05 s = ±4.2%".
function toleranceHint({ value, tolerance, tol_mode, unit }) {
  const val = parseNumber(value);
  const tol = parseNumber(tolerance);
  if (typeof val !== "number" || typeof tol !== "number" || val === 0) return " ";
  const u = unit.trim() ? ` ${unit.trim()}` : "";
  if (tol_mode === "pct") return `±${tol}% = ±${short((Math.abs(val) * tol) / 100)}${u}`;
  return `±${tol}${u} = ±${short((tol / Math.abs(val)) * 100)}%`;
}

function NumericKey({ numeric, onChange }) {
  const set = (patch) => onChange({ ...numeric, ...patch });
  return (
    <Stack direction={{ xs: "column", sm: "row" }} spacing={1} alignItems="flex-start">
      {/* Plain text inputs: the form keeps what was typed, and toPayload converts to numbers. */}
      <TextField
        label="Correct value"
        value={numeric.value}
        onChange={(e) => set({ value: e.target.value })}
        size="small"
        inputProps={{ inputMode: "decimal" }}
      />
      <Stack direction="row" spacing={1} alignItems="flex-start">
        <TextField
          label="Tolerance"
          value={numeric.tolerance}
          onChange={(e) => set({ tolerance: e.target.value })}
          size="small"
          inputProps={{ inputMode: "decimal" }}
          helperText={toleranceHint(numeric)}
          sx={{ width: 160 }}
        />
        <ToggleButtonGroup
          exclusive
          size="small"
          value={numeric.tol_mode}
          // MUI sends null when the selected button is clicked again; ignore it so one mode is always on.
          onChange={(_, mode) => mode && set({ tol_mode: mode })}
        >
          <ToggleButton value="abs">±</ToggleButton>
          <ToggleButton value="pct">%</ToggleButton>
        </ToggleButtonGroup>
      </Stack>
      <TextField label="Unit" value={numeric.unit} onChange={(e) => set({ unit: e.target.value })} size="small" sx={{ width: 100 }} />
    </Stack>
  );
}

function ChoiceKey({ choice, onChange }) {
  const setOption = (uid, patch) =>
    onChange({ ...choice, options: choice.options.map((o) => (o.uid === uid ? { ...o, ...patch } : o)) });
  const removeOption = (uid) =>
    onChange({
      options: choice.options.filter((o) => o.uid !== uid),
      correct: choice.correct === uid ? null : choice.correct,
    });

  return (
    <Stack spacing={1}>
      <Typography variant="body2" color="text.secondary">
        Pick the correct option. Feedback is shown to a student who chooses that option.
      </Typography>
      <RadioGroup value={choice.correct ?? ""} onChange={(e) => onChange({ ...choice, correct: e.target.value })}>
        <Stack spacing={2}>
          {choice.options.map((option, index) => (
            <Stack key={option.uid} direction="row" spacing={1} alignItems="flex-start">
              <Radio value={option.uid} inputProps={{ "aria-label": `Option ${index + 1} is correct` }} />
              <Stack spacing={1} sx={{ flexGrow: 1 }}>
                <TextField
                  label={`Option ${index + 1}`}
                  value={option.text}
                  onChange={(e) => setOption(option.uid, { text: e.target.value })}
                  size="small"
                  fullWidth
                />
                <TextField
                  label="Feedback if chosen"
                  value={option.feedback}
                  onChange={(e) => setOption(option.uid, { feedback: e.target.value })}
                  size="small"
                  fullWidth
                  multiline
                />
              </Stack>
              <IconButton aria-label="Remove option" onClick={() => removeOption(option.uid)}>
                <CloseIcon fontSize="small" />
              </IconButton>
            </Stack>
          ))}
        </Stack>
      </RadioGroup>
      <Button
        size="small"
        startIcon={<AddIcon />}
        onClick={() => onChange({ ...choice, options: [...choice.options, emptyOption()] })}
        sx={{ alignSelf: "flex-start" }}
      >
        Add option
      </Button>
    </Stack>
  );
}

function TextKey({ text, onChange }) {
  return (
    <Stack spacing={2}>
      <Stack spacing={1}>
        <Typography variant="body2" color="text.secondary">
          Reference answers: the first one is the model answer.
        </Typography>
        <StringListEditor
          items={text.references}
          onChange={(references) => onChange({ ...text, references })}
          itemLabel="Reference answer"
          addLabel="Add reference answer"
          multiline
        />
      </Stack>
      <Stack spacing={1}>
        <Typography variant="body2" color="text.secondary">
          Rubric: one criterion per box.
        </Typography>
        <StringListEditor
          items={text.rubric}
          onChange={(rubric) => onChange({ ...text, rubric })}
          itemLabel="Criterion"
          addLabel="Add criterion"
        />
      </Stack>
    </Stack>
  );
}

export default function AnswerKeyEditor({ question, onChange }) {
  switch (question.answer_type) {
    case "numeric":
      return <NumericKey numeric={question.numeric} onChange={(numeric) => onChange({ numeric })} />;
    case "choice":
      return <ChoiceKey choice={question.choice} onChange={(choice) => onChange({ choice })} />;
    case "text":
      return <TextKey text={question.text} onChange={(text) => onChange({ text })} />;
    default:
      return null;
  }
}
