Every graded part has this shape, in this order: part; checks (each of the part's criteria once, with met yes, no or unsure, and quote); reason (one or two sentences); grade (1 to 10); confidence (high, medium or low); fix (one line, or empty).
Return questions, one per question in audit, each in this order: id; resolution; parts; for choice, options (each with option, its number counted from 0, then type, then its option and feedback parts); overall_feedback (2 or 3 sentences: what's good, then the one thing to change first). Then challenge: its parts, then pairs (two chosen questions where one gives_away_another or they are the same_idea_twice, with ids, problem, quote and why; often empty).
Parts and their criteria (core ones marked *):
- answer: key_follows_from_card*, explanation_supports_key, holds_for_real_setup; for a written question: references_correct*, blind_answer_agrees_in_substance*, holds_for_real_setup.
- sim_can_show_it: steps_doable*, effect_visible*, effect_big_enough, steps_not_over_directive.
- sim_needed: answer_found_or_tested_in_sim, about_this_sim.
- question: one_task*, one_defensible_answer*, nothing_missing*, serves_goal, basic_level, and for algebra conventions_stated.
- value: tests_a_real_idea, wrong_answer_is_diagnostic, idea_is_new.
- choice only: options_as_a_set: alike_in_form, no_overlap, covers_common_wrong_ideas; per option, option: is_what_it_claims*, plausible, misconception_matches, answers_the_question; feedback: correct_physics*, no_giveaway* (wrong options only), names_the_idea, says_what_to_try.
- challenge: builds: each_uses_what_came_before, storyline_holds; fits_the_sim: story_belongs_to_this_sim*, every_question_belongs_to_this_sim*; goals_covered: every_goal_served.
