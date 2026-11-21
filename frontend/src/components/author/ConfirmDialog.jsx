import { Alert, Button, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle } from "@mui/material";

// A yes/no dialog for destructive actions (delete challenge, delete question).
// The parent owns `busy` and `error`, so the dialog can stay open while the request runs and show why it failed.
export default function ConfirmDialog({ open, title, message, confirmLabel = "Delete", busy = false, error = "", onConfirm, onClose }) {
  return (
    // Ignore backdrop clicks and Escape while busy, so the request can't be orphaned mid-flight.
    <Dialog open={open} onClose={busy ? undefined : onClose} maxWidth="xs" fullWidth>
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        <DialogContentText>{message}</DialogContentText>
        {error && (
          <Alert severity="error" sx={{ mt: 2 }}>
            {error}
          </Alert>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button onClick={onConfirm} color="error" variant="contained" disabled={busy}>
          {busy ? "Working…" : confirmLabel}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
