import { Fragment, useRef } from "react";
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  List,
  ListItemButton,
  ListItemText,
  ListSubheader,
} from "@mui/material";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import { focusField } from "./fieldErrors";

// The pop-up after Save: errors (nothing was saved) or warnings (saved anyway).
// Each issue is {quid, field, message}; quid is the question's uid (null = the challenge itself),
// so the groups follow the questions if the author reorders after saving.

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// "Challenge" first, then "Question 1", "Question 2"... in the form's current order.
function groupIssues(issues, questions) {
  const groups = [];
  const add = (label, items) => items.length > 0 && groups.push({ label, items });
  add("Challenge", issues.filter((issue) => !issue.quid));
  questions.forEach((q, index) => add(`Question ${index + 1}`, issues.filter((issue) => issue.quid === q.uid)));
  add("Deleted questions", issues.filter((issue) => issue.quid && !questions.some((q) => q.uid === issue.quid)));
  return groups;
}

export default function IssuesDialog({ open, severity, issues, questions, onClose }) {
  // The field to jump to once the dialog has finished closing. Focusing earlier doesn't stick:
  // the open dialog keeps focus inside itself.
  const target = useRef(null);
  const groups = groupIssues(issues, questions);
  const isError = severity === "error";

  const goTo = (issue) => {
    target.current = issue;
    onClose();
  };

  const afterClose = () => {
    if (target.current) focusField(target.current.quid, target.current.field);
    target.current = null;
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth="sm"
      fullWidth
      // Don't jump back to the Save button on close: Close leaves the page where it was,
      // and a clicked problem gets the focus instead.
      disableRestoreFocus
      TransitionProps={{ onExited: afterClose }}
    >
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        {isError ? <ErrorOutlineIcon color="error" /> : <WarningAmberIcon color="warning" />}
        {isError ? `Fix ${plural(issues.length, "problem")} before saving` : `Saved with ${plural(issues.length, "warning")}`}
      </DialogTitle>
      <DialogContent dividers>
        <Alert severity={severity} sx={{ mb: 1 }}>
          {isError
            ? "Nothing was saved. Click a problem to jump to it."
            : "Your challenge was saved. These are worth a look; click one to jump to it."}
        </Alert>
        <List dense component="div">
          {groups.map((group) => (
            <Fragment key={group.label}>
              <ListSubheader component="div" disableSticky>
                {group.label}
              </ListSubheader>
              {group.items.map((issue, i) => (
                <ListItemButton key={i} onClick={() => goTo(issue)}>
                  <ListItemText primary={issue.message} />
                </ListItemButton>
              ))}
            </Fragment>
          ))}
        </List>
      </DialogContent>
      <DialogActions>
        {isError ? (
          <>
            <Button onClick={onClose}>Close</Button>
            <Button variant="contained" onClick={() => goTo(groups[0]?.items[0])} disabled={groups.length === 0}>
              Go to first problem
            </Button>
          </>
        ) : (
          <Button variant="contained" onClick={onClose}>
            OK
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
