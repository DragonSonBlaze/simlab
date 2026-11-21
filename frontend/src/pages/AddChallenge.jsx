import { useEffect, useReducer, useState } from "react";
import { Link as RouterLink, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  Alert,
  Button,
  CircularProgress,
  Collapse,
  Grid,
  MenuItem,
  Paper,
  Snackbar,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import { createChallenge, getSimulation, listSimulations, updateChallenge } from "../api";
import { emptyForm, issuesFromDrf, requiredErrors, toPayload } from "../authoring/form";
import {
  addQuestion,
  formReducer,
  moveQuestion,
  removeQuestion,
  saved,
  setField,
  setGoals,
  updateQuestion,
} from "../authoring/formReducer";
import sampleForm from "../authoring/sampleForm";
import SimulationFrame from "../components/SimulationFrame";
import IssuesPanel from "../components/author/IssuesPanel";
import QuestionEditor from "../components/author/QuestionEditor";
import SimCard from "../components/author/SimCard";
import StringListEditor from "../components/author/StringListEditor";

const UNREACHABLE = "Couldn't reach the server. Your work is still in the form.";
const noIssues = { errors: [], warnings: [] };
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// Issues arrive with a question index (position in the payload). Swap it for the question's uid,
// so chips and labels stay on the right question if the author reorders after saving.
const withUids = (issues, uids) =>
  issues.map(({ question, field, message }) => ({ quid: uids[question] ?? null, field, message }));

function Section({ title, children }) {
  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Stack spacing={2}>
        <Typography variant="h6">{title}</Typography>
        {children}
      </Stack>
    </Paper>
  );
}

// The one editor for both create (/author/new) and edit (/author/:id/edit).
export default function AddChallenge() {
  const { id } = useParams(); // undefined in create mode
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  // ?sample=1 starts from the sample challenge instead of an empty form (dev and demos).
  const [form, dispatch] = useReducer(formReducer, null, () =>
    !id && searchParams.get("sample") === "1" ? sampleForm : emptyForm()
  );

  const [sims, setSims] = useState([]);
  const [simsError, setSimsError] = useState("");
  const [sim, setSim] = useState(null); // the full card of the picked sim (includes physics_model)
  const [simError, setSimError] = useState("");
  const [showSim, setShowSim] = useState(true);

  const [saving, setSaving] = useState(false);
  const [issues, setIssues] = useState(noIssues); // from the LAST Save only
  const [unreachable, setUnreachable] = useState(false);
  const [toast, setToast] = useState({ open: false, severity: "success", message: "" });
  const notify = (severity, message) => setToast({ open: true, severity, message });

  useEffect(() => {
    listSimulations()
      .then(setSims)
      .catch(() => setSimsError("Could not load simulations."));
  }, []);

  // The list has no physics_model, so fetch the full card whenever the picked sim changes.
  useEffect(() => {
    setSim(null);
    setSimError("");
    if (!form.simulation) return undefined;
    let current = true; // ignore a slow response for a sim the author has already switched away from
    getSimulation(form.simulation)
      .then((data) => current && setSim(data))
      .catch(() => current && setSimError("Could not load this simulation."));
    return () => {
      current = false;
    };
  }, [form.simulation]);

  const save = async () => {
    const uids = form.questions.map((q) => q.uid);
    setUnreachable(false);

    const required = requiredErrors(form);
    if (required.length > 0) {
      setIssues({ errors: withUids(required, uids), warnings: [] });
      notify("error", `Not saved: ${plural(required.length, "thing")} to fix first.`);
      return;
    }

    const payload = toPayload(form);
    console.log("Save payload", payload); // keep during dev: shows exactly what the server receives
    setSaving(true);
    try {
      const result = form.id ? await updateChallenge(form.id, payload) : await createChallenge(payload);
      const warnings = withUids(result.warnings ?? [], uids);
      dispatch(saved(result.id, result.question_ids, uids));
      setIssues({ errors: [], warnings });
      notify(warnings.length ? "warning" : "success", warnings.length ? `Saved with ${plural(warnings.length, "warning")}` : "Saved");
      // The edit route keeps this same editor mounted; its form.id already matches, so nothing reloads.
      if (!form.id) navigate(`/author/${result.id}/edit`, { replace: true });
    } catch (err) {
      if (err.response?.status === 400) {
        const errors = withUids(issuesFromDrf(err.response.data), uids);
        if (errors.length === 0) errors.push({ quid: null, field: "", message: "The server rejected the save." });
        setIssues({ errors, warnings: [] });
        notify("error", `Not saved: ${plural(errors.length, "error")}`);
      } else {
        // Network error, 404 (no author API yet) or 500. The form state is untouched.
        setIssues(noIssues);
        setUnreachable(true);
        notify("error", UNREACHABLE);
      }
    } finally {
      setSaving(false);
    }
  };

  const isEdit = Boolean(id);
  // Loading an existing challenge is step 8. Until then, edit mode only works right after a create here.
  const loaded = !isEdit || String(form.id) === id;

  const saveButton = (
    <Button variant="contained" onClick={save} disabled={saving || !loaded}>
      {saving ? "Saving…" : "Save"}
    </Button>
  );

  const header = (
    <Stack direction="row" alignItems="center" spacing={1}>
      <Typography variant="h5" sx={{ flexGrow: 1 }}>
        {isEdit ? `Edit challenge #${id}` : "Add challenge"}
      </Typography>
      {/* New tab, so the editor stays open. */}
      {form.id ? (
        <Button component={RouterLink} to={`/challenges/${form.id}`} target="_blank" rel="noopener">
          Preview as student
        </Button>
      ) : (
        <Typography variant="body2" color="text.secondary">
          Save first to preview
        </Typography>
      )}
      {isEdit && (
        <Button color="error" disabled>
          Delete
        </Button>
      )}
      {saveButton}
    </Stack>
  );

  if (!loaded) {
    return (
      <Stack spacing={3}>
        {header}
        <Alert severity="info">Opening a saved challenge for editing isn't built yet (step 8).</Alert>
      </Stack>
    );
  }

  return (
    <Stack spacing={3}>
      {header}

      <Grid container spacing={3}>
        <Grid item xs={12} md={7}>
          <Stack spacing={2}>
            <Section title="1. Simulation">
              {simsError && <Alert severity="error">{simsError}</Alert>}
              <TextField
                select
                label="Simulation"
                // Wait for the list, or MUI warns that the sample's sim id isn't an option yet.
                value={sims.length ? form.simulation ?? "" : ""}
                onChange={(e) => dispatch(setField("simulation", e.target.value))}
                helperText="Changing the sim keeps your questions. Set-up values the new sim doesn't have are flagged."
                fullWidth
              >
                {sims.map((s) => (
                  <MenuItem key={s.id} value={s.id}>
                    {s.title}
                  </MenuItem>
                ))}
              </TextField>
            </Section>

            <Section title="2. Challenge">
              <TextField
                label="Title"
                value={form.title}
                onChange={(e) => dispatch(setField("title", e.target.value))}
                fullWidth
              />
              <TextField
                label="Statement"
                value={form.statement}
                onChange={(e) => dispatch(setField("statement", e.target.value))}
                multiline
                minRows={3}
                fullWidth
              />
              <Typography variant="subtitle2">Learning goals</Typography>
              <StringListEditor
                items={form.learning_goals}
                onChange={(goals) => dispatch(setGoals(goals))}
                itemLabel="Goal"
                addLabel="Add goal"
              />
            </Section>

            <Section title="3. Questions">
              {form.questions.length === 0 && <Typography color="text.secondary">No questions yet.</Typography>}
              {form.questions.map((q, index) => (
                <QuestionEditor
                  key={q.uid}
                  question={q}
                  number={index + 1}
                  isFirst={index === 0}
                  isLast={index === form.questions.length - 1}
                  sim={sim}
                  errorCount={issues.errors.filter((e) => e.quid === q.uid).length}
                  onChange={(patch) => dispatch(updateQuestion(q.uid, patch))}
                  onMove={(dir) => dispatch(moveQuestion(q.uid, dir))}
                  onRemove={() => dispatch(removeQuestion(q.uid))}
                />
              ))}
              <Button startIcon={<AddIcon />} onClick={() => dispatch(addQuestion("numeric"))} sx={{ alignSelf: "flex-start" }}>
                Add question
              </Button>
            </Section>

            {unreachable && <Alert severity="error">{UNREACHABLE}</Alert>}
            <IssuesPanel errors={issues.errors} warnings={issues.warnings} questions={form.questions} />
            <Stack direction="row" justifyContent="flex-end">
              {saveButton}
            </Stack>
          </Stack>
        </Grid>

        <Grid item xs={12} md={5}>
          {/* Sticky so the sim stays in view while the author scrolls the form, as on ChallengePage.
              It scrolls on its own, so a long sim card isn't cut off below the screen. */}
          <Stack
            spacing={2}
            sx={{ position: { md: "sticky" }, top: 16, maxHeight: { md: "calc(100vh - 32px)" }, overflowY: { md: "auto" } }}
          >
            {!form.simulation && <Typography color="text.secondary">Pick a simulation to see it here.</Typography>}
            {simError && <Alert severity="error">{simError}</Alert>}
            {form.simulation && !sim && !simError && <CircularProgress />}
            {sim && (
              <>
                <Stack direction="row" spacing={1}>
                  <Button size="small" onClick={() => setShowSim(!showSim)}>
                    {showSim ? "Hide simulation" : "Show simulation"}
                  </Button>
                  {sim.embed_path && (
                    <Button size="small" href={sim.embed_path} target="_blank" rel="noreferrer">
                      Open full screen
                    </Button>
                  )}
                </Stack>
                {/* Collapse keeps the sim mounted when hidden, so it doesn't restart.
                    flexShrink 0: the column has a max height, and without it the Collapse shrinks to 0 px. */}
                <Collapse in={showSim} sx={{ flexShrink: 0 }}>
                  <SimulationFrame simulation={sim} height={380} />
                </Collapse>
                <SimCard sim={sim} />
              </>
            )}
          </Stack>
        </Grid>
      </Grid>

      <Snackbar
        open={toast.open}
        autoHideDuration={4000}
        onClose={(_, reason) => reason !== "clickaway" && setToast({ ...toast, open: false })}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        <Alert severity={toast.severity} variant="filled" onClose={() => setToast({ ...toast, open: false })}>
          {toast.message}
        </Alert>
      </Snackbar>
    </Stack>
  );
}
