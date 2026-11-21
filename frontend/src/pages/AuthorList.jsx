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
import { deleteChallenge, listAuthorChallenges } from "../api";
import StatusChip from "../components/StatusChip";
import ConfirmDialog from "../components/author/ConfirmDialog";
import { challengeDeleteMessage } from "../components/author/deleteMessages";

const titleOf = (challenge) => challenge.title || `Challenge ${challenge.id}`;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export default function AuthorList() {
  const [challenges, setChallenges] = useState(null); // null = still loading
  const [error, setError] = useState("");
  const [toDelete, setToDelete] = useState(null); // the challenge whose delete dialog is open
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  // The author list carries the sim title and the question and attempt counts the delete warning needs.
  const load = useCallback(
    () =>
      listAuthorChallenges()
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
        const deletedId = toDelete.id;
        setChallenges((rows) => rows.filter((row) => row.id !== deletedId));
        setToDelete(null);
      })
      // Keep the dialog open and the row in place, so nothing looks deleted when it wasn't.
      .catch(() => setDeleteError("Couldn't delete this challenge. Try again."))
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
                <ListItemText
                  primary={titleOf(challenge)}
                  secondary={`#${challenge.id} · ${challenge.simulation_title || "No simulation"} · ${plural(
                    challenge.question_count,
                    "question"
                  )} · ${plural(challenge.attempt_count, "student attempt")}`}
                />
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
        message={toDelete && challengeDeleteMessage(titleOf(toDelete), toDelete.question_count, toDelete.attempt_count)}
        busy={deleting}
        error={deleteError}
        onConfirm={confirmDelete}
        onClose={closeDelete}
      />
    </Stack>
  );
}
