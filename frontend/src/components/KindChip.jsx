import { Chip } from "@mui/material";

const labels = { phet: "PhET", generated: "Generated" };

export default function KindChip({ kind }) {
  if (!kind) return null;
  return <Chip size="small" variant="outlined" color={kind === "phet" ? "secondary" : "default"} label={labels[kind] || kind} />;
}
