import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { Box, Paper } from "@mui/material";

const SimulationFrame = forwardRef(function SimulationFrame({ simulation, onState, height = 560 }, ref) {
  const frameRef = useRef(null);
  const isPhet = simulation.kind === "phet";

  useImperativeHandle(ref, () => ({
    setParams(params) {
      frameRef.current?.contentWindow?.postMessage({ source: "simlab", type: "set_params", params }, "*");
    },
  }));

  useEffect(() => {
    if (isPhet || !onState) return undefined;
    const handleMessage = (event) => {
      if (event.source !== frameRef.current?.contentWindow) return;
      const data = event.data;
      if (!data || data.source !== "simlab" || data.type !== "state") return;
      onState({ params: data.params || {}, readouts: data.readouts || {}, time: data.time });
    };
    window.addEventListener("message", handleMessage);
    return () => window.removeEventListener("message", handleMessage);
  }, [isPhet, onState]);

  const frameProps = isPhet
    ? { src: simulation.embed_path, sandbox: "allow-scripts allow-same-origin", allow: "fullscreen" }
    : { srcDoc: simulation.html, sandbox: "allow-scripts" };

  return (
    <Paper variant="outlined" sx={{ overflow: "hidden" }}>
      <Box
        component="iframe"
        ref={frameRef}
        title={simulation.title || "Simulation"}
        {...frameProps}
        sx={{ width: "100%", height, border: 0, display: "block" }}
      />
    </Paper>
  );
});

export default SimulationFrame;
