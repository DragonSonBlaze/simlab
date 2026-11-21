# Diagnose the first problem

Find `point` from your credits, in this order:
1. Every point is `met`: `type` is `none`, `point` is 0.
2. No point is `met` or `partly`, and the answer isn't about the question: `type` is `off_topic`, `point` is 0.
3. Otherwise, `point` is the first `wrong` point. If there is none, it is the first `missing` point. If there is none, it is the first `partly` point.

Then choose `type` from that point's credit:
- `wrong`: `misconception` if the answer states wrong physics; `contradiction` if it states the point and also its opposite.
- `missing`: `no_reason` if the answer gives the right conclusion with no cause; otherwise `missing_idea`.
- `partly`: `no_reason` if the cause is missing; otherwise `incomplete`.

`misconception_id`: when `type` is `misconception` and the wrong idea matches one in `misconceptions`, its `id`. Otherwise "".

`step_from` and `step_to`: if the answer reasons in steps, quote the student's words just before the reasoning goes wrong (`step_from`) and where it goes wrong (`step_to`), copied exactly like `evidence`. Otherwise both are "".
