import { useEffect, useReducer, useState } from "react";
import { Link as RouterLink, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
  Alert,
  Button,
  CircularProgress,
  Collapse,
  FormHelperText,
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
import { emptyForm, issuesFromDrf, toPayload } from "../authoring/form";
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
import { validateForm } from "../authoring/validate";
import SimulationFrame from "../components/SimulationFrame";
import IssuesPanel from "../components/author/IssuesPanel";
import QuestionEditor from "../components/author/QuestionEditor";
import SimCard from "../components/author/SimCard";
import StringListEditor from "../components/author/StringListEditor";
import { errorProps, fieldKey, focusField } from "../components/author/fieldErrors";

const UNREACHABLE = "Couldn't reach the server. Your work is still in the form.";
const noIssues = { errors: [], warnings: [] };
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

// Issues arrive with a question index (position in the payload). Swap it for the question's uid,
// so chips and labels stay on the right question if the author reorders after saving.
const withUids = (issues, uids) =>
  issues.map(({ question, field, message }) => ({ quid: uids[question] ?? null, field, message }));

// One question's errors (or the challenge's, quid null) as {field: message}, for marking inputs.
function errorMap(errors, quid) {
  const map = {};
  for (const e of errors) {
    if (e.quid === quid && !(e.field in map)) map[e.field] = e.message; // the first message per field wins
  }
  return map;
}

// A field ending in "." clears everything under it: "numeric." matches "numeric.value" and "numeric.unit".
const fieldMatches = (issueField, field) => (field.endsWith(".") ? issueField.startsWith(field) : issueField === field);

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

  // Editing a field drops that one field's error, so stale red outlines don't linger.
  // There's no live re-check: the full validation runs again on the next Save.
  const clearError = (quid, field) =>
    setIssues((prev) => {
      const errors = prev.errors.filter((e) => !(e.quid === quid && fieldMatches(e.field, field)));
      return errors.length === prev.errors.length ? prev : { ...prev, errors };
    });

  const setChallengeField = (field, value) => {
    dispatch(setField(field, value));
    clearError(null, field);
  };

  const deleteQuestion = (uid) => {
    dispatch(removeQuestion(uid));
    setIssues((prev) => ({ ...prev, errors: prev.errors.filter((e) => e.quid !== uid) }));
  };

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

    // Check everything here first; no request is sent while anything is wrong.
    const invalid = validateForm(form, sim);
    if (invalid.length > 0) {
      setIssues({ errors: invalid, warnings: [] });
      notify("error", `Not saved: ${plural(invalid.length, "thing")} to fix first.`);
      focusField(invalid[0].quid, invalid[0].field); // issues are in page order, so this is the topmost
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
        // DRF messages like "This field is required." need the field name to make sense in the panel.
        const named = issuesFromDrf(err.response.data).map((e) => ({
          ...e,
          message: e.field ? `${e.field}: ${e.message}` : e.message,
        }));
        const errors = withUids(named, uids);
        if (errors.length === 0) errors.push({ quid: null, field: "", message: "The server rejected the save." });
        setIssues({ errors, warnings: [] });
        notify("error", `Not saved: ${plural(errors.length, "error")}`);
        focusField(errors[0].quid, errors[0].field); // does nothing if no input matches the server's field name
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

  const challengeErrors = errorMap(issues.errors, null);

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
                onChange={(e) => setChallengeField("simulation", e.target.value)}
                {...errorProps(
                  challengeErrors,
                  null,
                  "simulation",
                  "Changing the sim keeps your questions. Set-up values the new sim doesn't have are flagged."
                )}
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
                onChange={(e) => setChallengeField("title", e.target.value)}
                {...errorProps(challengeErrors, null, "title")}
                fullWidth
              />
              <TextField
                label="Statement"
                value={form.statement}
                onChange={(e) => setChallengeField("statement", e.target.value)}
                {...errorProps(challengeErrors, null, "statement")}
                multiline
                minRows={3}
                fullWidth
              />
              <Typography variant="subtitle2">Learning goals</Typography>
              <StringListEditor
                items={form.learning_goals}
                onChange={(goals) => {
                  dispatch(setGoals(goals));
                  clearError(null, "learning_goals");
                }}
                error={challengeErrors.learning_goals}
                data-field={fieldKey(null, "learning_goals")}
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
                  errors={errorMap(issues.errors, q.uid)}
                  errorCount={issues.errors.filter((e) => e.quid === q.uid).length}
                  onChange={(patch) => dispatch(updateQuestion(q.uid, patch))}
                  onClearError={(field) => clearError(q.uid, field)}
                  onMove={(dir) => dispatch(moveQuestion(q.uid, dir))}
                  onRemove={() => deleteQuestion(q.uid)}
                />
              ))}
              {challengeErrors.questions && <FormHelperText error>{challengeErrors.questions}</FormHelperText>}
              <Button
                startIcon={<AddIcon />}
                onClick={() => {
                  dispatch(addQuestion("numeric"));
                  clearError(null, "questions");
                }}
                data-field={fieldKey(null, "questions")}
                sx={{ alignSelf: "flex-start" }}
              >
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
