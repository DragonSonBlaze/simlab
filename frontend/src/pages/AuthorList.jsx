import { useCallback, useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import {
  Alert,
  Button,
  CircularProgress,
  List,
  ListItem,
  ListItemText,
  Paper,
  Stack,
  Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import { deleteChallenge, listChallenges } from "../api";
import StatusChip from "../components/StatusChip";
import ConfirmDialog from "../components/author/ConfirmDialog";

const titleOf = (challenge) => challenge.title || `Challenge ${challenge.id}`;

export default function AuthorList() {
  const [challenges, setChallenges] = useState(null); // null = still loading
  const [error, setError] = useState("");
  const [toDelete, setToDelete] = useState(null); // the challenge whose delete dialog is open
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  // Uses the student list endpoint until the author API exists; switch to listAuthorChallenges then.
  const load = useCallback(
    () =>
      listChallenges()
        .then((data) => {
          setChallenges(data);
          setError("");
        })
        .catch(() => setError("Could not load challenges.")),
    []
  );

  useEffect(() => {
    load();
  }, [load]);

  const openDelete = (challenge) => {
    setDeleteError("");
    setToDelete(challenge);
  };

  const closeDelete = () => setToDelete(null);

  const confirmDelete = () => {
    setDeleting(true);
    setDeleteError("");
    deleteChallenge(toDelete.id)
      .then(() => {
        setToDelete(null);
        load();
      })
      // Keep the dialog open and the row in place, so nothing looks deleted when it wasn't.
      .catch(() => setDeleteError("Couldn't delete this challenge. The server may not support it yet."))
      .finally(() => setDeleting(false));
  };

  return (
    <Stack spacing={2}>
      <Stack direction="row" alignItems="center" justifyContent="space-between">
        <Typography variant="h5">Author challenges</Typography>
        <Button variant="contained" component={RouterLink} to="/author/new" startIcon={<AddIcon />}>
          New challenge
        </Button>
      </Stack>
      {error && <Alert severity="error">{error}</Alert>}
      {!error && challenges === null && <CircularProgress />}
      {!error && challenges?.length === 0 && <Typography color="text.secondary">No challenges yet.</Typography>}
      {challenges?.length > 0 && (
        <Paper variant="outlined">
          <List disablePadding>
            {challenges.map((challenge) => (
              <ListItem key={challenge.id} divider>
                <ListItemText primary={titleOf(challenge)} secondary={`#${challenge.id}`} />
                <Stack direction="row" spacing={1} alignItems="center">
                  <StatusChip status={challenge.status} />
                  {/* New tab, so the author keeps their place in the list. */}
                  <Button
                    size="small"
                    component={RouterLink}
                    to={`/challenges/${challenge.id}`}
                    target="_blank"
                    rel="noopener"
                  >
                    Preview
                  </Button>
                  <Button size="small" component={RouterLink} to={`/author/${challenge.id}/edit`}>
                    Edit
                  </Button>
                  <Button size="small" color="error" onClick={() => openDelete(challenge)}>
                    Delete
                  </Button>
                </Stack>
              </ListItem>
            ))}
          </List>
        </Paper>
      )}
      <ConfirmDialog
        open={toDelete !== null}
        title="Delete challenge?"
        // TODO: say "its N questions" once listAuthorChallenges gives us question_count.
        message={
          toDelete &&
          `Delete "${titleOf(toDelete)}"? This also deletes its questions and their student attempts. This can't be undone.`
        }
        busy={deleting}
        error={deleteError}
        onConfirm={confirmDelete}
        onClose={closeDelete}
      />
    </Stack>
  );
}
