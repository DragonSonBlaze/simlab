import {
  Button,
  Checkbox,
  Chip,
  FormControlLabel,
  FormHelperText,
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
import { aiKeyState, canUseSuggestion, heldBackReason, studentFeedbackFor } from "../../authoring/metadataView";
import { parseSymbols } from "../../authoring/form";
import MathPreview from "../MathPreview";
import { errorProps, fieldKey } from "./fieldErrors";
import StringListEditor from "./StringListEditor";
import WrongAnswersEditor from "./WrongAnswersEditor";

// Each key editor gets only its own block (q.numeric, q.choice or q.text) and returns the whole new block.
// The other blocks stay untouched in the form, so switching the answer type back restores them.
// quid / errors / onClearError: this question's validation messages ({field: message}); editing a
// field clears its own message, and the full check runs again on the next Save.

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

function NumericKey({ numeric, quid, errors, onClearError, onChange }) {
  // Each edit names the field whose error it clears.
  const set = (patch, field) => {
    onChange({ ...numeric, ...patch });
    onClearError(field);
  };
  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1} alignItems="flex-start">
        {/* Plain text inputs: the form keeps what was typed, and toPayload converts to numbers. */}
        <TextField
          label="Correct value"
          value={numeric.value}
          onChange={(e) => set({ value: e.target.value }, "numeric.value")}
          size="small"
          inputProps={{ inputMode: "decimal" }}
          {...errorProps(errors, quid, "numeric.value")}
        />
        <Stack direction="row" spacing={1} alignItems="flex-start">
          <TextField
            label="Tolerance"
            value={numeric.tolerance}
            onChange={(e) => set({ tolerance: e.target.value }, "numeric.tolerance")}
            size="small"
            inputProps={{ inputMode: "decimal" }}
            {...errorProps(errors, quid, "numeric.tolerance", toleranceHint(numeric))}
            sx={{ width: 160 }}
          />
          <ToggleButtonGroup
            exclusive
            size="small"
            value={numeric.tol_mode}
            // MUI sends null when the selected button is clicked again; ignore it so one mode is always on.
            // Switching mode clears the tolerance error, since the "<= 100%" rule depends on the mode.
            onChange={(_, mode) => mode && set({ tol_mode: mode }, "numeric.tolerance")}
          >
            <ToggleButton value="abs">±</ToggleButton>
            <ToggleButton value="pct">%</ToggleButton>
          </ToggleButtonGroup>
        </Stack>
        <TextField
          label="Unit"
          value={numeric.unit}
          onChange={(e) => set({ unit: e.target.value }, "numeric.unit")}
          size="small"
          sx={{ width: 120 }}
          {...errorProps(errors, quid, "numeric.unit")}
        />
      </Stack>
      <WrongAnswersEditor
        rows={numeric.wrong_answers}
        unit={numeric.unit}
        quid={quid}
        errors={errors}
        onClearError={onClearError}
        onChange={(wrong_answers) => onChange({ ...numeric, wrong_answers })}
      />
    </Stack>
  );
}

// Under an option's feedback box: what a student who picks it will see when the author leaves it blank.
function StudentSees({ question, index, onUse }) {
  const { source, text } = studentFeedbackFor(question, index);
  if (source === "author") return null;
  if (source === "generic") {
    const reason = heldBackReason(question, index);
    return (
      <FormHelperText sx={{ mt: 0 }}>
        Students will see the generic message.{reason ? ` The AI's suggestion was held back: ${reason}.` : ""}
      </FormHelperText>
    );
  }
  if (!canUseSuggestion(question)) {
    return (
      <FormHelperText sx={{ mt: 0 }}>
        The AI's suggestion for this option is re-checked on the next Save, because the question changed.
      </FormHelperText>
    );
  }
  return (
    <Stack direction="row" spacing={1} alignItems="center">
      <FormHelperText sx={{ mt: 0, flexGrow: 1 }}>Students will see the AI's suggestion: “{text}”</FormHelperText>
      {/* Copies it into the box: from then on it's the author's own text. */}
      <Button size="small" onClick={() => onUse(text)}>
        Use this
      </Button>
    </Stack>
  );
}

function ChoiceKey({ question, choice, quid, errors, onClearError, onChange }) {
  const setOption = (uid, patch) => {
    onChange({ ...choice, options: choice.options.map((o) => (o.uid === uid ? { ...o, ...patch } : o)) });
    if ("text" in patch) onClearError(`choice.options.${uid}.text`);
  };
  const addOption = () => {
    onChange({ ...choice, options: [...choice.options, emptyOption()] });
    onClearError("choice.options");
  };
  const removeOption = (uid) => {
    onChange({
      options: choice.options.filter((o) => o.uid !== uid),
      correct: choice.correct === uid ? null : choice.correct,
    });
    onClearError(`choice.options.${uid}.`); // trailing dot: everything under this option
  };
  const setCorrect = (uid) => {
    onChange({ ...choice, correct: uid });
    onClearError("choice.correct");
  };

  return (
    <Stack spacing={1}>
      <Typography variant="body2" color="text.secondary">
        Pick the correct option. Feedback is shown to a student who chooses that option.
      </Typography>
      {/* data-field on the group: "Mark the correct option" and "Add at least 2 options" scroll here. */}
      <RadioGroup
        value={choice.correct ?? ""}
        onChange={(e) => setCorrect(e.target.value)}
        data-field={fieldKey(quid, "choice.correct")}
      >
        <Stack spacing={2} data-field={fieldKey(quid, "choice.options")}>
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
                  {...errorProps(errors, quid, `choice.options.${option.uid}.text`)}
                />
                <TextField
                  label="Feedback if chosen"
                  value={option.feedback}
                  onChange={(e) => setOption(option.uid, { feedback: e.target.value })}
                  size="small"
                  fullWidth
                  multiline
                />
                <StudentSees
                  question={question}
                  index={index}
                  onUse={(text) => setOption(option.uid, { feedback: text })}
                />
              </Stack>
              <IconButton aria-label="Remove option" onClick={() => removeOption(option.uid)}>
                <CloseIcon fontSize="small" />
              </IconButton>
            </Stack>
          ))}
        </Stack>
      </RadioGroup>
      {errors["choice.options"] && <FormHelperText error>{errors["choice.options"]}</FormHelperText>}
      {errors["choice.correct"] && <FormHelperText error>{errors["choice.correct"]}</FormHelperText>}
      <Typography variant="body2" color="text.secondary">
        Recommended: for each wrong option, write feedback that names the misconception behind it, so a student who
        picks it learns why.
      </Typography>
      <Button size="small" startIcon={<AddIcon />} onClick={addOption} sx={{ alignSelf: "flex-start" }}>
        Add option
      </Button>
    </Stack>
  );
}

export const AI_KEY_HELP = "Leave empty and the AI will derive it on Save. You'll be asked to check it.";
export const AI_KEY_CHECKBOX = "I've checked this AI-written key";

// The reference answer in LaTeX, and the symbols an answer may use. The server checks the LaTeX with
// SymPy on Save; students answer in LaTeX too, and an equivalent expression is correct with no LLM.
// Left empty, the AI derives the key on Save; the author is asked to check it until they tick the box.
function AlgebraKey({ question, algebra, quid, errors, onClearError, onChange }) {
  const set = (patch, field) => {
    onChange({ ...algebra, ...patch });
    onClearError(field);
  };
  const symbols = parseSymbols(algebra.symbols);
  const aiKey = aiKeyState({ ...question, algebra });
  return (
    <Stack spacing={1.5}>
      <Typography variant="body2" color="text.secondary">
        Write the reference answer in LaTeX. Any equivalent form a student writes counts as correct; common
        mistakes (a sign, a missing square root, a power, sine for cosine…) get their own feedback.
      </Typography>
      <TextField
        label="Reference answer (LaTeX)"
        value={algebra.latex}
        onChange={(e) => set({ latex: e.target.value }, "algebra.latex")}
        size="small"
        fullWidth
        placeholder="\frac{a}{b}"
        inputProps={{ spellCheck: false, style: { fontFamily: "monospace" } }}
        {...errorProps(errors, quid, "algebra.latex", AI_KEY_HELP)}
      />
      <MathPreview latex={algebra.latex} />
      {aiKey !== "none" && (
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          <Chip
            size="small"
            label={aiKey === "confirmed" ? "AI-written key, checked" : "AI-written key: check it"}
            color={aiKey === "confirmed" ? "success" : "warning"}
            variant="outlined"
          />
          <FormControlLabel
            control={
              <Checkbox
                size="small"
                checked={aiKey === "confirmed"}
                disabled={Boolean(question.metadata?.ai_key_confirmed)}
                onChange={(e) => onChange({ ...algebra, aiKeyConfirmed: e.target.checked })}
              />
            }
            label={AI_KEY_CHECKBOX}
          />
        </Stack>
      )}
      <TextField
        label="Symbols the answer may use"
        value={algebra.symbols}
        onChange={(e) => set({ symbols: e.target.value }, "algebra.symbols")}
        size="small"
        fullWidth
        inputProps={{ spellCheck: false, style: { fontFamily: "monospace" } }}
        {...errorProps(errors, quid, "algebra.symbols", "Comma-separated LaTeX, e.g. L, T, \\theta. Students see this list; \\pi is always allowed.")}
      />
      {symbols.length > 0 && <MathPreview latex={symbols.join(",\\; ")} label="Students see these symbols" />}
    </Stack>
  );
}

function TextKey({ text, quid, errors, onClearError, onChange }) {
  return (
    <Stack spacing={2}>
      <Stack spacing={1}>
        <Typography variant="body2" color="text.secondary">
          Reference answers: the first one is the model answer.
        </Typography>
        <StringListEditor
          items={text.references}
          onChange={(references) => {
            onChange({ ...text, references });
            onClearError("text.references");
          }}
          error={errors["text.references"]}
          data-field={fieldKey(quid, "text.references")}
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
          onChange={(rubric) => {
            onChange({ ...text, rubric });
            onClearError("text.rubric");
          }}
          error={errors["text.rubric"]}
          data-field={fieldKey(quid, "text.rubric")}
          itemLabel="Criterion"
          addLabel="Add criterion"
        />
      </Stack>
    </Stack>
  );
}

export default function AnswerKeyEditor({ question, errors, onClearError, onChange }) {
  const shared = { quid: question.uid, errors, onClearError };
  switch (question.answer_type) {
    case "numeric":
      return <NumericKey numeric={question.numeric} {...shared} onChange={(numeric) => onChange({ numeric })} />;
    case "choice":
      return (
        <ChoiceKey question={question} choice={question.choice} {...shared} onChange={(choice) => onChange({ choice })} />
      );
    case "text":
      return <TextKey text={question.text} {...shared} onChange={(text) => onChange({ text })} />;
    case "algebra":
      return (
        <AlgebraKey question={question} algebra={question.algebra} {...shared} onChange={(algebra) => onChange({ algebra })} />
      );
    default:
      return null;
  }
}
