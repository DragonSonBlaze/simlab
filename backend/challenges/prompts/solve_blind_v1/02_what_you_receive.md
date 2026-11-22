You receive one JSON object:
- simulation: title, description, controls (each with name, label, unit, range or null, takes_numbers, whole_numbers, and control: how the student changes it and, for a menu, its options), observables (each with name, label and gives_number) and physics_model.
- challenge: title, statement and learning_goals.
- candidates: the questions, each with id, slot, answer_type (choice, text or algebra), kind, setup_instructions, prompt, and options (numbered from 0) for choice or symbols for algebra.
