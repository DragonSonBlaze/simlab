# metadata_algebra eval: can the AI derive the right key?

`manage.py evaluate metadata_algebra` (code: `challenges/evaluation_algebra.py`). This matters most of the algebra evals, because an AI-written key grades students.

Each case in `questions.json` is `{id, question, setup, symbols, key}`. The model gets the question, the set-up and the symbols, never the key (the same blind call as on Save). The label is the true key.

- **Pass:** the first call's `model_answer` is the same expression as the key (SymPy).
- **Two calls:** each case runs the blind call twice. "Two calls agree, both right" is the rule for using an AI-written key, so it's the run's headline number.
- **Also reported:** how often the worked steps hold, wrong forms kept and dropped (with the reason), what the output guard held back, call errors, and cost and time.

The loader checks every key reads in its symbols.
