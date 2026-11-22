Return the fields in this order.
- steps: your reference solution, 2 to 6 lines. Each line is one plain relation in LaTeX, such as T^2 = \frac{4\pi^2 L}{g}: no \text, no \sum, no words. Start from the physics relation the question rests on. The last line starts with the unknown's own symbol, such as g = … or V = …, never the word "unknown".
- model_answer: the expression from your last line, using only the given symbols' latex forms.
- unknown: the quantity being found, as one LaTeX symbol.
- why_correct: one sentence for the student on why that answer is right, in words, no symbols or digits.
- wrong_forms: 2 to 4 wrong expressions students actually write for this question, each with "latex" (the given symbols' latex forms only), "idea" (for the teacher: the mistake behind it) and "hint" (for the student: at most 160 characters, naming the step to re-check without giving the answer). Prefer mistakes specific to this physics, such as using the wrong relation or dividing only one term, over generic ones like a flipped sign, which code already checks. If you can think of only two, return two.
- concepts: 1 to 3 short tags.
