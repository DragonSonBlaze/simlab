import { useCallback, useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { Alert, List, ListItemButton, ListItemText, Paper, Stack, Typography } from "@mui/material";
import { listChallenges } from "../api";
import StatusChip from "../components/StatusChip";
import KindChip from "../components/KindChip";

const inProgress = ["pending", "generating"];

export default function ChallengeList() {
  const [challenges, setChallenges] = useState([]);
  const [error, setError] = useState("");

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

  useEffect(() => {
    if (!challenges.some((challenge) => inProgress.includes(challenge.status))) return undefined;
    const timer = setTimeout(load, 3000);
    return () => clearTimeout(timer);
  }, [challenges, load]);

  return (
    <Stack spacing={2}>
      <Typography variant="h5">Challenges</Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!error && challenges.length === 0 && <Typography color="text.secondary">No challenges yet.</Typography>}
      {challenges.length > 0 && (
        <Paper variant="outlined">
          <List disablePadding>
            {challenges.map((challenge) => (
              <ListItemButton key={challenge.id} component={RouterLink} to={`/challenges/${challenge.id}`} divider>
                <ListItemText
                  primary={challenge.title || `Challenge ${challenge.id}`}
                  secondary={new Date(challenge.created_at).toLocaleString()}
                />
                <Stack direction="row" spacing={1}>
                  <KindChip kind={challenge.simulation_kind} />
                  <StatusChip status={challenge.status} />
                </Stack>
              </ListItemButton>
            ))}
          </List>
        </Paper>
      )}
    </Stack>
  );
}
