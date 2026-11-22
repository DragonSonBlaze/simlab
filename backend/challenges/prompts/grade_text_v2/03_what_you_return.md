# What you return

One JSON object, in this shape:

{
  "points": [{"id": 1, "evidence": "", "credit": "met | partly | missing | wrong"}],
  "diagnosis": {"type": "off_topic | misconception | contradiction | no_reason | missing_idea | incomplete | none",
                "point": 0, "misconception_id": "", "step_from": "", "step_to": ""},
  "feedback": {"right": "", "next": ""}
}

Work in this order: judge every point, then diagnose from your judgements, then write feedback from your diagnosis.
