import { emptyQuestion, uid } from "./form.js";

// "Gravity on Planet X" on the pendulum sim (id 1). Loaded by /author/new?sample=1 for dev and demos.
// Its toPayload output must equal tests/sample-payload.json (checked by npm test).

const massOptions = [
  {
    uid: uid(),
    text: "It gets shorter",
    feedback: "A heavier bob gets a bigger pull, but it's also harder to speed up. Compare the two effects.",
  },
  { uid: uid(), text: "It stays the same", feedback: "Right: mass cancels, so T = 2π√(L/g) has no m in it." },
  {
    uid: uid(),
    text: "It gets longer",
    feedback: "Gravity pulls harder on a heavier bob too. Time 10 swings at each mass and compare.",
  },
];

const predictMass = {
  ...emptyQuestion("choice"),
  kind: "predict",
  prompt: "You double the mass of the bob and keep the length the same. What happens to the period?",
  setup_instructions: "One pendulum, Earth gravity. Set Length 1 to 0.50 m.",
  setup_rows: [
    { uid: uid(), param: "length", value: "0.5" },
    { uid: uid(), param: "gravity", value: "Earth" },
  ],
  choice: { options: massOptions, correct: massOptions[1].uid },
};

// The key is computed, not guessed: T = 2π√(0.5 / 14.2) = 1.179 s (Planet X g = 14.2, hidden from students).
const measurePeriod = {
  ...emptyQuestion("numeric"),
  kind: "measure",
  prompt: "Switch to Planet X. Measure the period of the pendulum.",
  setup_instructions:
    "Gravity menu: Planet X. Set Length 1 to 0.50 m. Release from 10° or less and turn on Period Trace.",
  setup_rows: [
    { uid: uid(), param: "length", value: "0.5" },
    { uid: uid(), param: "gravity", value: "Planet X" },
  ],
  measured_with: "period_trace",
  numeric: {
    value: "1.179",
    tolerance: "0.05",
    tol_mode: "abs",
    unit: "s",
    // Each value is what a typical mistake gives, worked out the same way as the key:
    // Earth's gravity, 2π√(0.5 / 9.81) = 1.419 s; timing only half a swing, 1.179 / 2 = 0.59 s.
    wrong_answers: [
      {
        uid: uid(),
        value: "1.419",
        feedback: "That's the period with Earth's gravity. Check that the Gravity menu is set to Planet X.",
      },
      {
        uid: uid(),
        value: "0.59",
        feedback: "Period Trace shows a full swing, there and back. Check you didn't time only half of it.",
      },
    ],
  },
};

const explainMass = {
  ...emptyQuestion("text"),
  kind: "explain",
  prompt: "Explain why changing the mass doesn't change the period. Use what you saw in the simulation.",
  setup_instructions: "No new set-up. You can change Mass 1 and watch Period Trace.",
  text: {
    references: [
      "Gravity pulls harder on a heavier bob, but it also has more inertia, so its acceleration is the same. Mass cancels, so T = 2π√(L/g) has no m. Period Trace showed the same period at 0.5 kg and 1.5 kg.",
      "The mass cancels out, so the period stays the same.",
    ],
    rubric: [
      "Heavier bob: bigger force but more inertia, so mass cancels",
      "Period depends only on length and g",
      "Cites evidence from the sim",
    ],
  },
};

// The derivation behind the challenge, checked by SymPy: any equivalent form is correct.
const writeG = {
  ...emptyQuestion("algebra"),
  kind: "explain",
  prompt: "Write g in terms of the pendulum's length L and its period T, so you can work out Planet X's gravity from your measurement.",
  setup_instructions: "No new set-up. Start from the formula for a pendulum's period.",
  algebra: { latex: "\\frac{4\\pi^2 L}{T^2}", symbols: "L, T" },
};

const sampleForm = {
  id: null,
  simulation: 1,
  title: "Gravity on Planet X",
  statement:
    "Your probe has landed on Planet X and its gravity sensor is broken. Use the pendulum to work out how strong gravity is there.",
  learning_goals: [
    "Mass does not change a pendulum's period",
    "Measure a period with Period Trace",
    "Use T = 2π√(L/g) to find g",
  ],
  questions: [predictMass, measurePeriod, explainMass, writeG],
};

export default sampleForm;
