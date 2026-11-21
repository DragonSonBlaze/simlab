import { Button, IconButton, MenuItem, Stack, TextField, Typography } from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";
import { emptySetupRow } from "../../authoring/form";
import { errorProps } from "./fieldErrors";

// Hint under the value box: the range if the card has one ("0.1 to 1 m"), else how the control works.
function hintFor(param) {
  if (!param) return " ";
  if (param.min !== undefined || param.max !== undefined) {
    return `${param.min ?? "?"} to ${param.max ?? "?"}${param.unit ? ` ${param.unit}` : ""}`;
  }
  return param.control || " ";
}

// The structured set-up for one question: param -> value rows, with params from the sim card.
// The server checks these on Save (out of range, not on the card, number for a no-number control).
// errors / onClearError: validation messages for this question, keyed "setup_rows.<row uid>.param|value".
export default function SetupValuesEditor({ rows, sim, quid, errors, onClearError, onChange }) {
  const parameters = sim?.parameters ?? [];
  // Any edit to a row clears that row's errors; the full check runs again on the next Save.
  const setRow = (uid, patch) => {
    onChange(rows.map((row) => (row.uid === uid ? { ...row, ...patch } : row)));
    onClearError(`setup_rows.${uid}.`); // trailing dot: both the control and the value
  };
  const removeRow = (uid) => {
    onChange(rows.filter((row) => row.uid !== uid));
    onClearError(`setup_rows.${uid}.`); // trailing dot: both the control and the value
  };

  return (
    <Stack spacing={1}>
      <Typography variant="subtitle2">Set-up values</Typography>
      {!sim && (
        <Typography variant="body2" color="text.secondary">
          Pick a simulation first to choose its controls.
        </Typography>
      )}
      {rows.map((row) => {
        const param = parameters.find((p) => p.name === row.param);
        // After a sim change, a row may name a param the new sim doesn't have. Keep it visible by its raw name.
        const unknown = row.param && !param;
        return (
          <Stack key={row.uid} direction="row" spacing={1} alignItems="flex-start">
            <TextField
              select
              label="Control"
              value={row.param}
              onChange={(e) => setRow(row.uid, { param: e.target.value })}
              size="small"
              sx={{ minWidth: 180 }}
              {...errorProps(errors, quid, `setup_rows.${row.uid}.param`, unknown ? "Not on this sim" : " ")}
              error={unknown || Boolean(errors[`setup_rows.${row.uid}.param`])}
            >
              {parameters.map((p) => (
                <MenuItem key={p.name} value={p.name}>
                  {p.label || p.name}
                </MenuItem>
              ))}
              {unknown && <MenuItem value={row.param}>{row.param}</MenuItem>}
            </TextField>
            <TextField
              label="Value"
              value={row.value}
              onChange={(e) => setRow(row.uid, { value: e.target.value })}
              size="small"
              fullWidth
              {...errorProps(errors, quid, `setup_rows.${row.uid}.value`, hintFor(param))}
            />
            <IconButton aria-label="Remove value" onClick={() => removeRow(row.uid)}>
              <CloseIcon fontSize="small" />
            </IconButton>
          </Stack>
        );
      })}
      <Button
        size="small"
        startIcon={<AddIcon />}
        onClick={() => onChange([...rows, emptySetupRow()])}
        disabled={!sim}
        sx={{ alignSelf: "flex-start" }}
      >
        Add value
      </Button>
    </Stack>
  );
}
