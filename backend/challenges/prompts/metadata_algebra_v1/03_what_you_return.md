Return the fields in this order.
- steps: your reference solution, 2 to 6 lines. Each line is one relation in LaTeX, starting from the physics relation the question rests on. The last line is "unknown = expression".
- model_answer: the expression from your last line, using only the given symbols.
- unknown: the quantity being found, as one LaTeX symbol.
- why_correct: one sentence for the student on why that answer is right, in words, no symbols or digits.
- wrong_forms: 2 to 4 wrong expressions students actually write for this question, each with "latex" (given symbols only), "idea" (for the teacher: the mistake behind it) and "hint" (for the student: at most 160 characters, naming the step to re-check without giving the answer). Prefer mistakes specific to this physics, such as using the wrong relation or dividing only one term, over generic ones like a flipped sign, which code already checks. If you can think of only two, return two.
- concepts: 1 to 3 short tags.
