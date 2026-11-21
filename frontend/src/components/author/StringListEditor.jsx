import { Button, FormHelperText, IconButton, Stack, TextField } from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import CloseIcon from "@mui/icons-material/Close";

// An add/remove list of strings: learning goals, reference answers, rubric criteria.
// onChange always gets the whole new list, so the parent dispatches one action.
// `error` is a message about the list as a whole (e.g. "Add at least one rubric criterion").
// Other props (like data-field) go on the wrapper, so Save can scroll to the list.
export default function StringListEditor({ items, onChange, itemLabel, addLabel = "Add", multiline = false, error, ...rest }) {
  const setItem = (index, text) => onChange(items.map((item, i) => (i === index ? text : item)));
  const removeItem = (index) => onChange(items.filter((_, i) => i !== index));

  return (
    <Stack spacing={1} {...rest}>
      {items.map((item, index) => (
        // Index keys are safe here: the inputs are controlled and the list is never reordered.
        <Stack key={index} direction="row" spacing={1} alignItems="flex-start">
          <TextField
            label={`${itemLabel} ${index + 1}`}
            value={item}
            onChange={(e) => setItem(index, e.target.value)}
            size="small"
            fullWidth
            multiline={multiline}
            minRows={multiline ? 2 : undefined}
          />
          {/* Keep at least one box, so there's always somewhere to type. */}
          <IconButton aria-label="Remove" onClick={() => removeItem(index)} disabled={items.length === 1}>
            <CloseIcon fontSize="small" />
          </IconButton>
        </Stack>
      ))}
      {error && <FormHelperText error>{error}</FormHelperText>}
      <Button size="small" startIcon={<AddIcon />} onClick={() => onChange([...items, ""])} sx={{ alignSelf: "flex-start" }}>
        {addLabel}
      </Button>
    </Stack>
  );
}
