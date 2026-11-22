import { AppBar, Box, Button, Container, Toolbar, Typography } from "@mui/material";
import AddCircleOutlineIcon from "@mui/icons-material/AddCircleOutline";
import AssessmentOutlinedIcon from "@mui/icons-material/AssessmentOutlined";
import FactCheckOutlinedIcon from "@mui/icons-material/FactCheckOutlined";
import ScienceOutlinedIcon from "@mui/icons-material/ScienceOutlined";
import { Navigate, Link as RouterLink, Route, Routes } from "react-router-dom";
import ChallengeList from "./pages/ChallengeList";
import ChallengePage from "./pages/ChallengePage";
import SimulationLibrary from "./pages/SimulationLibrary";
import SimulationDetail from "./pages/SimulationDetail";
import AuthorList from "./pages/AuthorList";
import AddChallenge from "./pages/AddChallenge";
import Evaluation from "./pages/Evaluation";
import Review from "./pages/Review";
import Results from "./pages/Results";

export default function App() {
  return (
    <Box>
      <AppBar position="static">
        <Toolbar>
          <Typography
            variant="h6"
            component={RouterLink}
            to="/"
            sx={{ color: "inherit", textDecoration: "none", flexGrow: 1 }}
          >
            SimLab
          </Typography>
          <Button color="inherit" component={RouterLink} to="/simulations" startIcon={<ScienceOutlinedIcon />}>
            Simulations
          </Button>
          <Button color="inherit" component={RouterLink} to="/evaluation" startIcon={<AssessmentOutlinedIcon />}>
            Evaluation
          </Button>
          <Button color="inherit" component={RouterLink} to="/author" startIcon={<AddCircleOutlineIcon />}>
            Add challenge
          </Button>
          <Button color="inherit" component={RouterLink} to="/author/review" startIcon={<FactCheckOutlinedIcon />}>
            Review
          </Button>
        </Toolbar>
      </AppBar>
      <Container maxWidth="xl" sx={{ py: 3 }}>
        <Routes>
          <Route path="/" element={<ChallengeList />} />
          <Route path="/challenges/:id" element={<ChallengePage />} />
          <Route path="/simulations" element={<SimulationLibrary />} />
          <Route path="/simulations/:id" element={<SimulationDetail />} />
          <Route path="/evaluation" element={<Evaluation />} />
          <Route path="/author" element={<AuthorList />} />
          <Route path="/author/review" element={<Review />} />
          <Route path="/author/:id/results" element={<Results />} />
          {/* One editor for both modes: create when there's no :id, edit when there is. */}
          <Route path="/author/new" element={<AddChallenge />} />
          {/* The hackathon README names /add for the Add Challenge page. */}
          <Route path="/add" element={<Navigate to="/author/new" replace />} />
          <Route path="/author/:id/edit" element={<AddChallenge />} />
        </Routes>
      </Container>
    </Box>
  );
}
