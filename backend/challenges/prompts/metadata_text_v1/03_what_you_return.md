# What you return

One JSON object, in this shape:

{
  "points": [
    {"id": 1, "partial_if": "", "not_enough": "", "hint": ""}
  ],
  "misconceptions": [
    {"id": "m1", "statement": "", "breaks_point": 1, "feedback": ""}
  ]
}

Write the fields in this order: every point first, then the misconceptions.

- `points`: one entry per point, in the same order, with the same `id`.
  - `partial_if`: what an answer says when it has the right idea but states it incompletely or vaguely. That earns half. One sentence, under 200 characters. Leave it empty if the point is all or nothing.
  - `not_enough`: what sounds close but earns nothing, such as the point's words without the reasoning, or the conclusion without its cause. One sentence, under 200 characters. Leave it empty if nothing comes close.
  - `hint`: a question that turns a student towards this point without stating it. One sentence, under 160 characters. When you can, tie it to something the student can try or watch in the simulation.
- `misconceptions`: up to four well-known wrong ideas that students write for this question. Leave the list empty if none is well known.
  - `id`: "m1", "m2", … in order.
  - `statement`: the wrong idea, in one sentence, the way a student would put it. The grader matches answers against it.
  - `breaks_point`: the `id` of the point this idea contradicts.
  - `feedback`: what a student who holds this idea reads. At most two sentences, under 300 characters. Say why the idea fails, and point to something in the simulation that tests it, without stating the point.
