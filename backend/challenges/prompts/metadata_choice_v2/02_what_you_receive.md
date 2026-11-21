# What you receive

One JSON object:
- `simulation`: the sim card. `parameters` are the controls a student can change, `readouts` are what the simulation displays, and `tools` are its measuring tools. `physics_model` says how the simulation behaves, including values that are hidden from students.
- `topics`: the challenge's learning goals, written by the author. Each hint teaches towards one of them.
- `question`: its `kind` (predict, experiment, measure, explain, or empty), the `prompt`, the `setup_instructions` the student follows, the `sim_setup` values, the `options` numbered from 1, and `correct_option`, the number of the option the author marked as correct.
