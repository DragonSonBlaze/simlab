import { Box, Chip, Paper, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";
import KindChip from "../KindChip";

// Read-only sim card for authors. Markup copied from SimulationDetail, which we don't edit.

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

export default function SimCard({ sim }) {
  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Stack spacing={2.5}>
        <Stack direction="row" spacing={1} alignItems="center">
          <Typography variant="h6">{sim.title}</Typography>
          <KindChip kind={sim.kind} />
        </Stack>
        <Typography variant="body2" color="text.secondary">
          {sim.description}
        </Typography>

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
              {sim.parameters.map((item) => (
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
            {sim.readouts.map((item) => (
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

        {sim.tools.length > 0 && (
          <Section title="Measuring tools">
            <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
              {sim.tools.map((item) => (
                <li key={item.name}>
                  <Typography variant="body2">
                    {item.label}: {item.reads}
                  </Typography>
                </li>
              ))}
            </Box>
          </Section>
        )}

        {/* The hidden physics is what authors compute answer keys from; students never see it. */}
        {sim.physics_model && (
          <Section
            title={
              <Stack direction="row" spacing={1} alignItems="center" component="span">
                <span>Physics model</span>
                <Chip size="small" color="warning" variant="outlined" label="authors only" />
              </Stack>
            }
          >
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
              {sim.physics_model}
            </Typography>
          </Section>
        )}
      </Stack>
    </Paper>
  );
}
