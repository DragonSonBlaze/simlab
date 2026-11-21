# What you return

One JSON object, in this shape:

{
  "correct": {"hint": ""},
  "wrong": [
    {"number": 1, "misconception": "", "hint": "", "makes_sense_if": ""}
  ]
}

Write the fields in this order: the right physics first, then each wrong option.

- `correct.hint`: why the marked option is right. At most two sentences, under 240 characters. Tie it to something the student can do or watch in the simulation. If the simulation can't show it, explain the physics alone.
- `wrong`: one entry for every option except the marked one, in option order.
  - `number`: that option's number, as in the input.
  - `misconception`: one sentence naming the well-known wrong idea that leads a student to pick this option. If no real idea leads to it, say it comes from a misreading or a guess. The author reads this; students don't.
  - `hint`: why this option is wrong, in one sentence under 120 characters. Name the step in that wrong idea that fails.
  - `makes_sense_if`: a short phrase, under 100 characters, that completes "This would be right if …". It must be a real situation where this answer is true, such as a different set-up of this simulation or a different physical system. Leave it empty if there is no honest one.
