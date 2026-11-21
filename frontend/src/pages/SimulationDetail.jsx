import { useEffect, useState } from "react";
import { Link as RouterLink, useParams } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Grid,
  Link,
  Paper,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  Typography,
} from "@mui/material";
import { getSimulation } from "../api";
import KindChip from "../components/KindChip";
import LiveValues from "../components/LiveValues";
import SimulationFrame from "../components/SimulationFrame";

const range = (item) => {
  if (item.min === undefined && item.max === undefined) return "";
  return `${item.min ?? ""} to ${item.max ?? ""}`;
};

function Section({ title, children }) {
  return (
    <Box>
      <Typography variant="subtitle2" gutterBottom>
        {title}
      </Typography>
      {children}
    </Box>
  );
}

export default function SimulationDetail() {
  const { id } = useParams();
  const [simulation, setSimulation] = useState(null);
  const [simState, setSimState] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setSimulation(null);
    setSimState(null);
    getSimulation(id)
      .then(setSimulation)
      .catch(() => setError("Could not load this simulation."));
  }, [id]);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!simulation) return <CircularProgress />;

  const isPhet = simulation.kind === "phet";

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
        <Button component={RouterLink} to="/simulations" size="small">
          All simulations
        </Button>
        <Typography variant="h5">{simulation.title}</Typography>
        <KindChip kind={simulation.kind} />
        {isPhet && (
          <Button size="small" href={simulation.embed_path} target="_blank" rel="noreferrer">
            Open full screen
          </Button>
        )}
      </Stack>
      <Typography color="text.secondary">{simulation.description}</Typography>

      <Grid container spacing={3}>
        <Grid item xs={12} lg={8}>
          <Stack spacing={2}>
            <SimulationFrame simulation={simulation} onState={setSimState} height={isPhet ? 640 : 560} />
            {!isPhet && <LiveValues simulation={simulation} state={simState} />}
          </Stack>
        </Grid>

        <Grid item xs={12} lg={4}>
          <Paper variant="outlined" sx={{ p: 2 }}>
            <Stack spacing={2.5}>
              <Typography variant="h6">Sim card</Typography>

              <Section title="Controls">
                <Table size="small">
                  <TableHead>
                    <TableRow>
                      <TableCell>Control</TableCell>
                      <TableCell>Range</TableCell>
                      <TableCell>Default</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {simulation.parameters.map((item) => (
                      <TableRow key={item.name}>
                        <TableCell>
                          {item.label || item.name}
                          {item.unit ? ` (${item.unit})` : ""}
                          {item.control && (
                            <Typography variant="caption" display="block" color="text.secondary">
                              {item.control}
                            </Typography>
                          )}
                        </TableCell>
                        <TableCell>{range(item)}</TableCell>
                        <TableCell>{item.default ?? ""}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </Section>

              <Section title="What students can observe">
                <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
                  {simulation.readouts.map((item) => (
                    <li key={item.name}>
                      <Typography variant="body2">
                        {item.label || item.name}
                        {item.unit ? ` (${item.unit})` : ""}
                        {item.note ? ` — ${item.note}` : ""}
                      </Typography>
                    </li>
                  ))}
                </Box>
              </Section>

              {simulation.tools.length > 0 && (
                <Section title="Measuring tools">
                  <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
                    {simulation.tools.map((item) => (
                      <li key={item.name}>
                        <Typography variant="body2">
                          {item.label}: {item.reads}
                        </Typography>
                      </li>
                    ))}
                  </Box>
                </Section>
              )}

              {simulation.physics_model && (
                <Section title="Physics model">
                  <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
                    {simulation.physics_model}
                  </Typography>
                </Section>
              )}

              <Section title="Challenges using this simulation">
                {simulation.challenge_ids.length === 0 ? (
                  <Typography variant="body2" color="text.secondary">
                    None yet.
                  </Typography>
                ) : (
                  <Stack direction="row" spacing={1.5} flexWrap="wrap">
                    {simulation.challenge_ids.map((challengeId) => (
                      <Link key={challengeId} component={RouterLink} to={`/challenges/${challengeId}`} variant="body2">
                        Challenge {challengeId}
                      </Link>
                    ))}
                  </Stack>
                )}
              </Section>
            </Stack>
          </Paper>
        </Grid>
      </Grid>
    </Stack>
  );
}
