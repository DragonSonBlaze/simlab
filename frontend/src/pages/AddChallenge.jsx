import { useEffect, useReducer, useState } from "react";
import { Link as RouterLink, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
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
import {
  createChallenge,
  deleteChallenge,
  getAuthorChallenge,
  getSimulation,
  listSimulations,
  updateChallenge,
} from "../api";
import { emptyForm, formFieldFor, fromAuthorChallenge, issuesFromDrf, toPayload } from "../authoring/form";
import {
  addQuestion,
  formReducer,
  load,
  moveQuestion,
  removeQuestion,
  saved,
  setField,
  setGoals,
  updateQuestion,
} from "../authoring/formReducer";
import { formFromGenerated, generatedNote } from "../authoring/generated";
import sampleForm from "../authoring/sampleForm";
import { validateForm } from "../authoring/validate";
import SimulationFrame from "../components/SimulationFrame";
import ConfirmDialog from "../components/author/ConfirmDialog";
import IssuesDialog from "../components/author/IssuesDialog";
import QuestionEditor from "../components/author/QuestionEditor";
import SimCard from "../components/author/SimCard";
import StringListEditor from "../components/author/StringListEditor";
import { challengeDeleteMessage, questionDeleteMessage } from "../components/author/deleteMessages";
import { errorProps, fieldKey } from "../components/author/fieldErrors";

const UNREACHABLE = "Couldn't reach the server. Your work is still in the form.";
const noIssues = { errors: [], warnings: [] };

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
  // location.state.generated (from "Generate with AI" on the list) starts from the generated challenge, unsaved.
  const generated = useLocation().state?.generated;
  const generatedSummary = useLocation().state?.summary;
  const [form, dispatch] = useReducer(formReducer, null, () =>
    !id && generated
      ? formFromGenerated(generated)
      : !id && searchParams.get("sample") === "1"
        ? sampleForm
        : emptyForm()
  );

  const [loadError, setLoadError] = useState("");
  // What's in the database for this challenge, for the delete warning. Updated on load and after each save.
  const [savedCounts, setSavedCounts] = useState({ questions: 0, attempts: 0 });

  const [confirmDelete, setConfirmDelete] = useState(false); // the challenge delete dialog
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [questionToRemove, setQuestionToRemove] = useState(null); // a question with student attempts, awaiting confirm

  const [sims, setSims] = useState([]);
  const [simsError, setSimsError] = useState("");
  const [sim, setSim] = useState(null); // the full card of the picked sim (includes physics_model)
  const [simError, setSimError] = useState("");
  const [showSim, setShowSim] = useState(true);

  const [saving, setSaving] = useState(false);
  const [issues, setIssues] = useState(noIssues); // from the LAST Save only
  // The pop-up listing them. Closing only sets open: false, so the severity (and the title) stay put while it fades out.
  const [dialog, setDialog] = useState({ open: false, severity: "error" });
  const showIssues = (severity) => setDialog({ open: true, severity });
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

  // Students' attempts go with a question, so ask first when there are some.
  const askToRemoveQuestion = (question) => {
    if (question.attempt_count > 0) setQuestionToRemove(question);
    else deleteQuestion(question.uid);
  };

  const removeChallenge = () => {
    setDeleting(true);
    setDeleteError("");
    deleteChallenge(form.id)
      .then(() => navigate("/author"))
      .catch(() => {
        setDeleteError("Couldn't delete this challenge. Try again.");
        setDeleting(false);
      });
  };

  // Edit mode: load the challenge from the author API. The sim card then follows via the effect below.
  // Skipped when the form already is this challenge, i.e. we were just redirected here after a create.
  useEffect(() => {
    if (!id || String(form.id) === id) return undefined;
    let current = true; // ignore the answer if the author has moved on to another challenge
    setLoadError("");
    getAuthorChallenge(id)
      .then((data) => {
        if (!current) return;
        dispatch(load(fromAuthorChallenge(data)));
        setSavedCounts({
          questions: data.questions.length,
          attempts: data.questions.reduce((sum, q) => sum + (q.attempt_count ?? 0), 0),
        });
        setIssues(noIssues);
      })
      .catch((err) => {
        if (!current) return;
        setLoadError(err.response?.status === 404 ? "This challenge doesn't exist." : "Could not load this challenge.");
      });
    return () => {
      current = false;
    };
    // Only a new URL id should trigger a load; form.id changing (after a save) must not.
  }, [id]);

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
      showIssues("error");
      return;
    }

    const payload = toPayload(form);
    setSaving(true);
    try {
      const result = form.id ? await updateChallenge(form.id, payload) : await createChallenge(payload);
      const warnings = withUids(result.warnings ?? [], uids);
      dispatch(saved(result.id, result.question_ids, uids, result.metadata ?? []));
      // Questions kept by id keep their attempts; new ones have none; removed ones are gone.
      setSavedCounts({
        questions: result.question_ids.length,
        attempts: form.questions.reduce((sum, q) => sum + (q.id ? q.attempt_count : 0), 0),
      });
      setIssues({ errors: [], warnings });
      if (warnings.length > 0) showIssues("warning");
      else notify("success", "Saved");
      // The edit route keeps this same editor mounted; its form.id already matches, so nothing reloads.
      if (!form.id) navigate(`/author/${result.id}/edit`, { replace: true });
    } catch (err) {
      if (err.response?.status === 400) {
        // DRF messages like "This field is required." need the field name to make sense in the dialog.
        // The field is then translated to the form's input name, so the dialog can jump to that input.
        const named = issuesFromDrf(err.response.data).map((e) => ({
          ...e,
          field: e.question === null ? e.field : formFieldFor(e.field, form.questions[e.question]),
          message: e.field ? `${e.field}: ${e.message}` : e.message,
        }));
        const errors = withUids(named, uids);
        if (errors.length === 0) errors.push({ quid: null, field: "", message: "The server rejected the save." });
        setIssues({ errors, warnings: [] });
        showIssues("error");
      } else {
        // Network error, 404 or 500. The form state is untouched.
        setIssues(noIssues);
        setUnreachable(true);
        notify("error", UNREACHABLE);
      }
    } finally {
      setSaving(false);
    }
  };

  const isEdit = Boolean(id);
  // In edit mode the form is ready once it holds the challenge from the URL.
  const loaded = !isEdit || String(form.id) === id;

  const saveButton = (
    <Button variant="contained" onClick={save} disabled={saving || !loaded}>
      {/* Save takes seconds when choice questions changed: each gets an AI check on the server. */}
      {saving ? "Saving and checking questions…" : "Save"}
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
        <Button
          color="error"
          onClick={() => {
            setDeleteError("");
            // Fetch the counts again first: students may have answered since the page loaded, and the
            // dialog must say how many attempts the delete really removes. If the fetch fails, the
            // dialog still opens with the counts we have.
            getAuthorChallenge(id)
              .then((data) =>
                setSavedCounts({
                  questions: data.questions.length,
                  attempts: data.questions.reduce((sum, q) => sum + (q.attempt_count ?? 0), 0),
                })
              )
              .catch(() => {})
              .finally(() => setConfirmDelete(true));
          }}
          disabled={!loaded}
        >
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
        {loadError ? <Alert severity="error">{loadError}</Alert> : <CircularProgress />}
      </Stack>
    );
  }

  return (
    <Stack spacing={3}>
      {header}
      {!id && generated && <Alert severity="info">{generatedNote(generatedSummary)}</Alert>}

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
                  onRemove={() => askToRemoveQuestion(q)}
                />
              ))}
              {challengeErrors.questions && <FormHelperText error>{challengeErrors.questions}</FormHelperText>}
              <Button
                startIcon={<AddIcon />}
                onClick={() => {
                  dispatch(addQuestion("choice"));
                  clearError(null, "questions");
                }}
                data-field={fieldKey(null, "questions")}
                sx={{ alignSelf: "flex-start" }}
              >
                Add question
              </Button>
            </Section>

            {unreachable && <Alert severity="error">{UNREACHABLE}</Alert>}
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

      <ConfirmDialog
        open={confirmDelete}
        title="Delete challenge?"
        message={challengeDeleteMessage(form.title || `Challenge ${id}`, savedCounts.questions, savedCounts.attempts)}
        busy={deleting}
        error={deleteError}
        onConfirm={removeChallenge}
        onClose={() => setConfirmDelete(false)}
      />

      <ConfirmDialog
        open={questionToRemove !== null}
        title="Remove this question?"
        message={questionToRemove && questionDeleteMessage(questionToRemove.attempt_count)}
        confirmLabel="Remove"
        onConfirm={() => {
          deleteQuestion(questionToRemove.uid);
          setQuestionToRemove(null);
        }}
        onClose={() => setQuestionToRemove(null)}
      />

      <IssuesDialog
        open={dialog.open}
        severity={dialog.severity}
        issues={dialog.severity === "error" ? issues.errors : issues.warnings}
        questions={form.questions}
        onClose={() => setDialog({ ...dialog, open: false })}
      />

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
