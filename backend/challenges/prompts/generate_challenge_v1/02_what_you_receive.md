You receive one JSON object:
- simulation: title, description, controls (each with name, label, unit, range or null, takes_numbers, whole_numbers, and control: how the student changes it and, for a menu, its options), observables (each with name, label and gives_number), physics_model (the physics it follows, hidden values included) and hidden_values.
- request: level, topic (may be empty) and slots, each with pattern and answer_type.
- examples: finished challenges in the shape of your reply. Match their style, length and level. Do not reuse their scenarios.
- avoid: titles and questions already on this simulation. Do not repeat them.
