import { Chip } from "@mui/material";

const colors = {
  pending: "default",
  generating: "info",
  ready: "success",
  failed: "error",
};

export default function StatusChip({ status }) {
  return <Chip size="small" label={status} color={colors[status] || "default"} />;
}
