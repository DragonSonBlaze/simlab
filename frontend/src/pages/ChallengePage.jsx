import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { Alert, Box, CircularProgress, Grid, Paper, Stack, Typography } from "@mui/material";
import { getChallenge, logSimulationEvent } from "../api";
import StatusChip from "../components/StatusChip";
import SimulationFrame from "../components/SimulationFrame";
import LiveValues from "../components/LiveValues";
import QuestionCard from "../components/QuestionCard";

const inProgress = ["pending", "generating"];

export default function ChallengePage() {
  const { id } = useParams();
  const [challenge, setChallenge] = useState(null);
  const [error, setError] = useState("");
  const [simState, setSimState] = useState(null);
  const [activeQuestionId, setActiveQuestionId] = useState(null);
  const simRef = useRef(null);
  const activeQuestionRef = useRef(null);
  const lastParamsRef = useRef(null);
  const suppressUntilRef = useRef(0);
  const timerRef = useRef(null);
  const simulationId = challenge?.simulation?.id;
  const isPhet = challenge?.simulation?.kind === "phet";

  const load = useCallback(
    () =>
      getChallenge(id)
        .then(setChallenge)
        .catch(() => setError("Could not load this challenge.")),
    [id]
  );

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!challenge || !inProgress.includes(challenge.status)) return undefined;
    const timer = setTimeout(load, 3000);
    return () => clearTimeout(timer);
  }, [challenge, load]);

  useEffect(() => () => clearTimeout(timerRef.current), []);

  const handleState = useCallback(
    (state) => {
      setSimState(state);
      const key = JSON.stringify(state.params);
      const previous = lastParamsRef.current;
      lastParamsRef.current = key;
      if (previous === null || key === previous || !simulationId) return;
      if (Date.now() < suppressUntilRef.current) return;
      clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => {
        logSimulationEvent(simulationId, {
          kind: "params_changed",
          question: activeQuestionRef.current,
          params: state.params,
          readouts: state.readouts,
          sim_time: typeof state.time === "number" ? state.time : null,
        }).catch(() => {});
      }, 800);
    },
    [simulationId]
  );

  const handleSetup = (question) => {
    suppressUntilRef.current = Date.now() + 600;
    simRef.current?.setParams(question.sim_setup);
    activeQuestionRef.current = question.id;
    setActiveQuestionId(question.id);
    if (simulationId) {
      logSimulationEvent(simulationId, {
        kind: "setup_applied",
        question: question.id,
        params: question.sim_setup,
      }).catch(() => {});
    }
  };

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!challenge) return <CircularProgress />;

  if (challenge.status !== "ready") {
    return (
      <Paper variant="outlined" sx={{ p: 3 }}>
        <Stack spacing={2}>
          <Stack direction="row" spacing={1} alignItems="center">
            <Typography variant="h5">{challenge.title || `Challenge ${challenge.id}`}</Typography>
            <StatusChip status={challenge.status} />
          </Stack>
          {challenge.status === "failed" ? (
            <Alert severity="error">{challenge.error || "Generation failed."}</Alert>
          ) : (
            <Stack direction="row" spacing={2} alignItems="center">
              <CircularProgress size={24} />
              <Typography>Generating the challenge and simulation. This can take a minute or two.</Typography>
            </Stack>
          )}
        </Stack>
      </Paper>
    );
  }

  return (
    <Grid container spacing={3}>
      <Grid item xs={12} md={5}>
        <Stack spacing={2}>
          <Typography variant="h5">{challenge.title}</Typography>
          <Typography sx={{ whiteSpace: "pre-wrap" }}>{challenge.statement}</Typography>
          {challenge.learning_goals.length > 0 && (
            <Box>
              <Typography variant="subtitle2">You will learn</Typography>
              <Box component="ul" sx={{ mt: 0.5, pl: 3 }}>
                {challenge.learning_goals.map((goal) => (
                  <li key={goal}>
                    <Typography variant="body2">{goal}</Typography>
                  </li>
                ))}
              </Box>
            </Box>
          )}
          {challenge.questions.map((question, index) => (
            <QuestionCard
              key={question.id}
              number={index + 1}
              question={question}
              simState={simState}
              active={question.id === activeQuestionId}
              canAutoSetup={!isPhet}
              onSetup={handleSetup}
            />
          ))}
        </Stack>
      </Grid>
      <Grid item xs={12} md={7}>
        {challenge.simulation ? (
          <Stack spacing={2} sx={{ position: { md: "sticky" }, top: 16 }}>
            <SimulationFrame
              ref={simRef}
              simulation={challenge.simulation}
              onState={handleState}
              height={isPhet ? 620 : 560}
            />
            {isPhet ? (
              <Alert severity="info">
                This is a PhET simulation. Follow the set-up steps in each question, take your measurements in the
                simulation, then enter your answers.
              </Alert>
            ) : (
              <LiveValues simulation={challenge.simulation} state={simState} />
            )}
          </Stack>
        ) : (
          <Alert severity="warning">This challenge has no simulation.</Alert>
        )}
      </Grid>
    </Grid>
  );
}
