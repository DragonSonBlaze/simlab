Return the fields in this order.
- first_wrong: for the teacher, the first thing that goes wrong, as precisely as you can (for example "divided only the photon-energy term by the charge").
- step: the kind of step that went wrong, from the list in the schema; "other" if none fits.
- wrong_line: if reference_steps is not empty and you can tell where the student went wrong, that line as the student probably wrote it, in LaTeX; otherwise "".
- right: one sentence for the student naming something from right_facts, about the work, not the person. "" if right_facts is empty.
- next: one sentence for the student that points at the first wrong thing as a question or a step to re-check, using the names the student sees.
