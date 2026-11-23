import { useCallback, useEffect, useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import {
  Alert,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  MenuItem,
  TextField,
  List,
  ListItem,
  ListItemText,
  Paper,
  Stack,
  Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import AutoAwesomeIcon from "@mui/icons-material/AutoAwesome";
import { deleteChallenge, generateChallenge, listAuthorChallenges, listReview, listSimulations } from "../api";
import { openCountText } from "../authoring/reviewView";
import StatusChip from "../components/StatusChip";
import ConfirmDialog from "../components/author/ConfirmDialog";
import { challengeDeleteMessage } from "../components/author/deleteMessages";

const titleOf = (challenge) => challenge.title || `Challenge ${challenge.id}`;
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// "Generate with AI": pick a simulation and an optional topic; on success the editor opens with the result, unsaved.
function GenerateDialog({ open, onClose }) {
  const navigate = useNavigate();
  const [sims, setSims] = useState([]);
  const [simId, setSimId] = useState("");
  const [topic, setTopic] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (open && sims.length === 0) listSimulations().then(setSims).catch(() => setError("Could not load simulations."));
  }, [open, sims.length]);

  const run = () => {
    setBusy(true);
    setError("");
    generateChallenge(simId, topic.trim())
      .then((body) => {
        if (body.ok) navigate("/author/new", { state: { generated: body.payload, summary: body.summary } });
        else setError(body.error || "Nothing usable was generated. Try again.");
      })
      .catch((e) => setError(e.response?.data?.error || "The request failed. Try again."))
      .finally(() => setBusy(false));
  };

  return (
    <Dialog open={open} onClose={busy ? undefined : onClose} fullWidth maxWidth="sm">
      <DialogTitle>Generate with AI</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <TextField select label="Simulation" value={simId} onChange={(e) => setSimId(e.target.value)} disabled={busy}>
            {sims.map((s) => (
              <MenuItem key={s.id} value={s.id}>
                {s.title}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            label="Topic (optional)"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            disabled={busy}
            inputProps={{ maxLength: 200 }}
          />
          {busy && (
            <Stack direction="row" spacing={2} alignItems="center">
              <CircularProgress size={24} />
              <Typography>This takes a minute or two</Typography>
            </Stack>
          )}
          {error && <Alert severity="error">{error}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button variant="contained" onClick={run} disabled={busy || simId === ""}>
          Generate
        </Button>
      </DialogActions>
    </Dialog>
  );
}

export default function AuthorList() {
  const [generating, setGenerating] = useState(false);
  const [challenges, setChallenges] = useState(null); // null = still loading
  const [error, setError] = useState("");
  const [toDelete, setToDelete] = useState(null); // the challenge whose delete dialog is open
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [reviewCount, setReviewCount] = useState(0); // answers the guardrails marked for a teacher

  useEffect(() => {
    // A failure here only hides the notice; the list itself still loads.
    listReview("open")
      .then((body) => setReviewCount(body.open_count))
      .catch(() => setReviewCount(0));
  }, []);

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
        <Stack direction="row" spacing={1}>
          <Button variant="outlined" startIcon={<AutoAwesomeIcon />} onClick={() => setGenerating(true)}>
            Generate with AI
          </Button>
          <Button variant="contained" component={RouterLink} to="/author/new" startIcon={<AddIcon />}>
            New challenge
          </Button>
        </Stack>
      </Stack>
      {reviewCount > 0 && (
        <Alert
          severity="warning"
          action={
            <Button color="inherit" size="small" component={RouterLink} to="/author/review">
              Review
            </Button>
          }
        >
          {openCountText(reviewCount)}: the grader marked them for a teacher to check.
        </Alert>
      )}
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
                  <Button size="small" component={RouterLink} to={`/author/${challenge.id}/results`}>
                    Results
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
      <GenerateDialog open={generating} onClose={() => setGenerating(false)} />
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
