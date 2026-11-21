import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import {
  Alert,
  Card,
  CardActionArea,
  CardContent,
  Grid,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { listSimulations } from "../api";
import KindChip from "../components/KindChip";

export default function SimulationLibrary() {
  const [simulations, setSimulations] = useState([]);
  const [kind, setKind] = useState("all");
  const [error, setError] = useState("");

  useEffect(() => {
    listSimulations(kind === "all" ? undefined : kind)
      .then((data) => {
        setSimulations(data);
        setError("");
      })
      .catch(() => setError("Could not load simulations."));
  }, [kind]);

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} justifyContent="space-between" alignItems={{ sm: "center" }}>
        <div>
          <Typography variant="h5">Simulations</Typography>
          <Typography color="text.secondary">Open a simulation to try it out and read what it can do.</Typography>
        </div>
        <ToggleButtonGroup size="small" exclusive value={kind} onChange={(event, value) => value && setKind(value)}>
          <ToggleButton value="all">All</ToggleButton>
          <ToggleButton value="phet">PhET</ToggleButton>
          <ToggleButton value="generated">Generated</ToggleButton>
        </ToggleButtonGroup>
      </Stack>
      {error && <Alert severity="error">{error}</Alert>}
      <Grid container spacing={2}>
        {simulations.map((simulation) => (
          <Grid item xs={12} sm={6} lg={4} key={simulation.id}>
            <Card variant="outlined" sx={{ height: "100%" }}>
              <CardActionArea component={RouterLink} to={`/simulations/${simulation.id}`} sx={{ height: "100%" }}>
                <CardContent>
                  <Stack spacing={1}>
                    <Stack direction="row" spacing={1} alignItems="center" justifyContent="space-between">
                      <Typography variant="subtitle1" fontWeight={600}>
                        {simulation.title || `Simulation ${simulation.id}`}
                      </Typography>
                      <KindChip kind={simulation.kind} />
                    </Stack>
                    <Typography variant="body2" color="text.secondary">
                      {simulation.description}
                    </Typography>
                  </Stack>
                </CardContent>
              </CardActionArea>
            </Card>
          </Grid>
        ))}
      </Grid>
    </Stack>
  );
}
