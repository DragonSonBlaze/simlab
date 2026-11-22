# Judge each point

For every point, in order, with its `id`:

1. `evidence` first: copy the shortest run of the student's words that shows what they said about this point. Copy it exactly, typos included, as one unbroken piece: no "…", no joining two parts, no rewording. Code looks for it in the answer; a quote it can't find counts as missing.
2. Then `credit`:
   - `met`: the answer states the point correctly, in any words.
   - `partly`: the right idea, but incomplete or vague. Use `partial_if` when it is given.
   - `missing`: the answer doesn't address the point. `evidence` is "".
   - `wrong`: the answer contradicts the point.

How to judge:
- Meaning counts, not wording. A correct idea in the student's own words is `met`.
- The right idea stated incompletely is `partly`, not `missing`.
- A point named inside a wrong claim is `wrong`, not `met`.
- If the answer states the point and also its opposite, the point is `wrong`. Quote the part that contradicts it.
- If the answer later contradicts a statement, the point that statement would meet is `wrong`, not `met`.
- The point's words without the reasoning that links them are not `met`. Use `not_enough` when it is given.
- If a point asks for evidence from the simulation, a specific observation (what was changed and what was seen) meets it. "The simulation shows it" alone is `partly`.
- Credit only what is written, never what the student probably meant.
- Credit a point as `met` only when the answer states the idea itself. An idea that is only implied, or half stated, is `partly` met.
- One quote may serve two points.
