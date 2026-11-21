import { Paper, Table, TableBody, TableCell, TableRow, Typography } from "@mui/material";

const formatValue = (value) => {
  if (typeof value === "number") return Number(value.toPrecision(4));
  return value ?? "—";
};

export default function LiveValues({ simulation, state }) {
  if (!state) {
    return (
      <Typography variant="body2" color="text.secondary">
        Waiting for the simulation…
      </Typography>
    );
  }

  const rows = [
    ...(simulation?.parameters || []).map((item) => ({
      key: `p-${item.name}`,
      label: item.label || item.name,
      value: state.params[item.name],
      unit: item.unit,
    })),
    ...(simulation?.readouts || []).map((item) => ({
      key: `r-${item.name}`,
      label: item.label || item.name,
      value: state.readouts[item.name],
      unit: item.unit,
    })),
  ];

  return (
    <Paper variant="outlined" sx={{ p: 2 }}>
      <Typography variant="subtitle2" gutterBottom>
        Live values
      </Typography>
      <Table size="small">
        <TableBody>
          {rows.map((row) => (
            <TableRow key={row.key}>
              <TableCell>{row.label}</TableCell>
              <TableCell align="right">
                {formatValue(row.value)} {row.unit}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );
}
