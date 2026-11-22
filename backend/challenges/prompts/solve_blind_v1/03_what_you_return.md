Return candidates: one entry per question, with its id. In each entry, in this order:
- facts_needed: the facts you need, each with fact (one plain sentence), source (card, sim or general) and quote (for card, words copied exactly from the card; otherwise empty).
- work: your working, in 1 to 4 short lines.
- your answer, in the field for the question's type; the other two are null: pick (the number of the option you choose) for choice, expression (LaTeX, using only the given symbols and π) for algebra, written (2 to 4 sentences) for text.
- answer_confidence: high, medium or low.
- one_answer: reason, then met (yes, no or unsure), then other_answers (any other answer a careful student could defend, or empty).
- doable: reason, then met, then blocked_step (the step a student can't do, copied exactly, or empty).
- clear: reason, then met, then quote (the unclear words, copied exactly, or empty).
