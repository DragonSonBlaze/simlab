Return the fields in this order.
- first_wrong: for the teacher, the first thing that goes wrong, as precisely as you can (for example "divided only the photon-energy term by the charge").
- step: the kind of step that went wrong, from the list in the schema; "other" if none fits.
- wrong_line: if reference_steps is not empty and you can tell where the student went wrong, the line the student probably wrote, as a relation with an equals sign: for example, a student who mis-solved T^2 = \frac{4\pi^2 L}{g} probably wrote g = \frac{4\pi^2 L}{T}. Never the student's expression alone. Otherwise "".
- right: one sentence for the student naming something from right_facts, about the work, not the person. Name each symbol exactly as right_facts writes it ("L", not "the length"). "" if right_facts is empty.
- next: one sentence for the student that points at the first wrong thing as a question or a step to re-check, using the names the student sees.
