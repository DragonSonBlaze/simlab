# Level (b): research

What I studied before designing level (b), what I took from it, and two things I checked myself: which models accept a temperature, and what level (a)'s checks found in the example questions.

## 1. What a good question generator looks like

From the systems and papers in §6:

1. **The answer is computed or checked by code, not trusted.** The systems used most for randomised STEM questions (PrairieLearn, STACK) produce each question's values and its answer in code, together.
2. **Every question is tested before students see it.** STACK runs tests on each variant; PrairieLearn's guide for its AI-drafted questions says to preview several variants and submit test answers before using them.
3. **Constrain first, check second.** It's cheaper to make bad output impossible (a schema that only allows the card's names) than to catch it afterwards.
4. **The checker is separate from the generator, and blind.** Chain-of-Verification found that verification questions answered independently, away from the draft, were the most accurate variant.
5. **Rules beat a model at rule-shaped checks.** On 19 item-writing flaws in multiple-choice questions, a rule-based checker found 91% of the flaws people found; GPT-4 found 79%.
6. **The common failure is a plausible question that's underspecified**, with two defensible answers (Geisler and Kortemeyer, on AI-generated physics practice problems).
7. **A person approves, and sees what was checked.**
8. **It's measured with pass/fail and a reason, against a bar set in advance** (Hamel Husain's "critique shadowing").
9. **It suits how students learn with sims.** PhET's research on implicit scaffolding: the sim guides through what it lets students change and see, and over-directive written activities cut exploration. So the patterns ask a student to change one thing and observe, and set-up steps set the scene and stop.

## 2. Practices, and where each one is used

| Practice | Source | In this design |
|---|---|---|
| Prompt chaining with code gates between steps | Anthropic, "Building effective agents" | generate → gate → review → pick; no second call is paid for a candidate code already rejected |
| Few-shot examples from real, reviewed questions | – | the example bank, one activity per sim |
| Templates whose answer follows from the variables | GSM-Symbolic, PrairieLearn | the schema is built from the card; ranges come from code |
| The model plans, code computes | PAL | algebra keys checked by SymPy; numeric keys computed by code (future scope) |
| Independent, blind verification | Chain-of-Verification | the review never sees the keys |
| Several samples, keep what survives | self-consistency | two candidates per slot, filtered by code and the review |
| Small, checkable claims with quotes | FActScore, VeriScore | every "no" in pass B's checks must quote the question, the challenge or the card word for word, or it counts as unsure |
| Binary pass/fail with a reason | Husain | the eval's verdict per question, and my labels |
| Untrusted input is data | level (a) | the topic is screened and sent as data |
| Versioned prompts, never edited after an eval | level (a) | `generate_challenge_v1/`, a new folder per change |

## 3. Temperature: which models accept it

I wanted the generating call to be a little creative, so I checked which of our models accept a `temperature` setting. Four tiny calls on 2026-11-22 (a few tokens each, made directly, so they aren't in `LLMCall`):

| Model and settings | `temperature: 0.9` |
|---|---|
| gpt-5.4-mini, reasoning `low` (every level (a) stage) | rejected: "Unsupported parameter: 'temperature' is not supported with this model." |
| gpt-5.4-mini, reasoning `none` | accepted |
| gpt-5.5, reasoning `none` | accepted |
| gpt-4.1-mini (no reasoning) | accepted |

**What I took from it:** temperature and reasoning are a trade. The creative call runs with reasoning off and a temperature (variety, but no thinking before it writes); the review runs with reasoning on and no temperature (careful). Code sits between them, so the creative call's mistakes are caught rather than trusted. The eval compares temperatures 0.3, 0.7 and 1.0 on pass rate, novelty and variety, rather than me picking one by feel.

**Variety without temperature.** The seed (which other sim's examples go in) and the list of questions already on the sim also push the model towards new questions, and both are recorded, so a run can be explained afterwards.

## 4. What checking the examples taught me

I ran all 15 example questions through level (a)'s own checks: the serializer, `check_challenge()`, and the algebra grader on each key. Nothing was saved, and the LLM functions were blocked for the run. The 6 level (a) questions passed straight away. The 9 new ones, drafted with Claude, had **six problems** before they passed:

| Found by | Problem | Fix |
|---|---|---|
| serializer (error) | the wave key `\frac{d\sin\theta}{n}` was read as using a symbol "dsin" | the separation is called `s`: `\frac{s\sin\theta}{n}` |
| `check_challenge()` (warning) ×2 | Charges and Fields: the set-up steps never named the "Charges" control | "From the Charges box, drag…" |
| `check_challenge()` (warning) ×3 | Wave Interference: "Choose water" never named the "Wave type" control | "Set the Wave type to water" |

**The `d` problem is a level (a) limit.** SymPy's LaTeX reader treats `d` before a letter as a differential (as in `dx`). I tested it: `g\sin\theta`, `N\Phi/t` and `s\sin\theta/n` all read correctly, but `d\sin\theta` and even `d \cdot \sin\theta` don't, so a student who types the natural answer is told "Your answer uses dsin". Level (a) is frozen, so level (b) avoids it: the gate rejects algebra keys that use `d`, and fixing the reader is future scope.

**Why this matters for the design.** These were careful, hand-checked drafts, and code still found six problems in nine questions. A model writing at a higher temperature will make more. That's the strongest argument I have for the gate checking format and ranges explicitly, before any second call and before an author sees anything.

## 5. Which model for which step

Level (a) measured gpt-5.5 against gpt-5.4-mini on its algebra evals: no more accurate, and 5–6× slower. So mini is the starting point everywhere, and anything else has to win in the eval.

| Step | Start with | Compare | Why |
|---|---|---|---|
| Call 1, generate | gpt-5.4-mini, reasoning off, temperature 0.7 | temperatures 0.3 / 1.0; gpt-5.5 at reasoning off; and reasoning low with no temperature (the level (a) setting), because this call also writes the keys | the one step where a larger model might write better questions; it runs in the background, so time matters less |
| Call 2, review | gpt-5.4-mini, reasoning low | gpt-5.5, reasoning low | a reviewer on a different model shares fewer blind spots with the generator |
| Moderation | omni-moderation-latest | – | free, as in level (a) |
| Eval judge (later) | gpt-5.5, fixed | – | a judge must stay the same across runs |

## 6. Explain, then decide: what the research says

The prompt for call 1 asks the model to state its facts and reasons before every decision (`GENERATE_CALL.md` §1). The evidence for that, and its limits:

- **Reasoning written out before an answer makes answers more accurate.** This is chain-of-thought (Wei et al., 2022). With reasoning off, which our temperature setting needs, the only reasoning the model does is what it writes, so the reason fields have to come before the decision fields.
- **Strict JSON can cost reasoning, and key order matters.** Tam et al. ("Let Me Speak Freely?", EMNLP 2024) found reasoning got worse under strict formats, JSON mode most of all. Answering in plain language first and converting afterwards was about as good as no format at all. They also note that the order of keys can interfere with reasoning. OpenAI's structured outputs write keys in the schema's order, so a schema with `answer` before `why` makes the model decide first and justify afterwards. Ours puts every reason first, as level (a)'s prompts already did (quote before credit; idea before feedback).
- **Naming the error before writing the option works for distractors.** Distractor research that names the error behind each option before writing it did best, which is why each option's `misconception` comes before its `text`.
- **An explanation isn't proof.** Turpin et al. (NeurIPS 2023) showed models' explanations can be shaped by things they never mention, sounding plausible while hiding the real reason. Anthropic (2025) found reasoning models often leave out hints they used. So the design doesn't trust explanations: code checks the parts it can (quotes found in the card, derivations that hold, the keyed option being the one with no misconception), and the evaluate call checks the answer blind.
- **No "check yourself" field.** A model asked in the same reply whether its answer is right tends to agree with itself. Checking is left to code and the separate, blind call.

## 7. How generation like this works, according to the research

- **Two traditions, now combined.** Automatic item generation began with templates (item models): the values and the answer come from code, as in PrairieLearn, STACK and GSM-Symbolic. LLMs write fluent, varied questions, but can't be trusted on the answer. Current systems combine them: the LLM writes, inside a frame that code builds and checks. Our design is this hybrid.
- **Few-shot examples are the strongest lever.** For maths distractors, in-context learning with a few example questions chosen as input worked best (Feng et al., NAACL 2024). The examples carry the format, the level and the style better than instructions do.
- **LLM distractors are valid but not quite real.** The same work found model-written distractors close to human ones on correctness, but they didn't reliably match the mistakes real students make. Human-in-the-loop tools like HEDGE have the model propose the errors first, then the distractors, then a teacher edits. Our order (misconception, then option, then the author) follows that.
- **Generate more, then filter.** Studies of controllable generation (Elkins et al., 2023, with teachers rating questions generated by Bloom's level and difficulty) found the questions useful, but recommend filtering out bad ones, at some cost to variety. Our version is two candidates per slot and a code gate.
- **Asking for a cognitive level only partly works.** Teachers found Bloom-controlled questions useful (Elkins et al.). But a 2026 benchmark (CogBench) argues models mostly imitate a level's verbs rather than reach it. And a 2024 study across five LLMs found automated evaluation didn't match human evaluation. That's why the level and difficulty stay at "basic" for now, set by the examples.
- **The common failure is an underspecified question** with two defensible answers (Geisler and Kortemeyer). The evaluate call looks for exactly that.
- **Rules beat models at rule-shaped checks** (91% against 79% of item-writing flaws: Moore et al., 2023), and **LLM judges agree with people less than rules or trained classifiers do** (CogBench; the five-LLM study). So the code gate decides; the model's review is advice.
- **Tagging questions with skills is only moderately reliable.** LLM-generated knowledge components matched people's for 56% of chemistry questions and 35% of e-learning questions (Moore et al., Learning @ Scale 2024). Recent work pairs a model's proposed skills table with validation from real student answers. So any richer metadata from the model is a suggestion for the author (FUTURE_SCOPE §1b).

## 8. Sources

Systems:
- PrairieLearn, how a question's `server.py` generates values and grades: https://docs.prairielearn.com/question/server/ · its AI question generation: https://docs.prairielearn.com/question/ai-generation/
- STACK, question tests: https://eclass.srv.ualberta.ca/question/type/stack/doc/doc.php/Authoring/Testing.md
- PhET, implicit scaffolding (Podolefsky, Moore, Perkins): https://arxiv.org/pdf/1306.6544 · activity design guide: https://phet.colorado.edu/files/guides/TeacherGuide_ActivityDesign_en.pdf

Papers and guides:
- Chain-of-Verification (Dhuliawala et al., ACL Findings 2024): https://arxiv.org/abs/2309.11495
- PAL: Program-aided Language Models (Gao et al., ICML 2023): https://arxiv.org/abs/2211.10435
- Self-consistency (Wang et al., ICLR 2023): https://arxiv.org/abs/2203.11171
- FActScore (Min et al., 2023): https://arxiv.org/abs/2305.14251 · VeriScore (2024): https://arxiv.org/abs/2406.19276
- Moore et al., multiple-choice quality with GPT-4 and rules (2023): https://arxiv.org/abs/2307.08161
- Geisler and Kortemeyer, validating AI-generated physics practice problems: https://arxiv.org/abs/2508.03085 (I read the summary, not the full paper)
- GSM-Symbolic (2024): https://arxiv.org/abs/2410.05229
- Anthropic, "Building effective agents": https://www.anthropic.com/research/building-effective-agents
- Hamel Husain, LLM-as-a-judge: https://hamel.dev/blog/posts/llm-judge/
- OpenAI community, GPT-5 and `temperature`: https://community.openai.com/t/temperature-in-gpt-5-models/1337133 (confirmed by my own check in §3)
- Chain-of-thought prompting (Wei et al., 2022): https://arxiv.org/abs/2201.11903
- Tam et al., "Let Me Speak Freely?" (EMNLP 2024 Industry): https://arxiv.org/abs/2408.02442
- Turpin et al., "Language Models Don't Always Say What They Think" (NeurIPS 2023): https://arxiv.org/abs/2305.04388 · Anthropic, "Reasoning models don't always say what they think" (2025): https://www.anthropic.com/research/reasoning-models-dont-say-think
- Feng et al., distractor generation for maths MCQs (Findings of NAACL 2024): https://aclanthology.org/2024.findings-naacl.193 · HEDGE (Lee et al., 2024): https://arxiv.org/pdf/2405.00864.pdf · McNichols et al. (2023): https://arxiv.org/html/2308.03234v2
- Elkins et al., "How Useful are Educational Questions Generated by LLMs?" (2023): https://arxiv.org/abs/2304.06638 · Bloom-level generation across five LLMs (2024): https://arxiv.org/abs/2408.04394 · CogBench (NeurIPS 2026): https://neurips.cc/virtual/2026/poster/139467
- Moore et al., generating and tagging knowledge components (Learning @ Scale 2024): https://arxiv.org/abs/2405.20526 · Human–AI Q-matrix refinement (2026): https://arxiv.org/pdf/2604.16398
- Reviews of question generation in education: Dong et al. (PeerJ CS, 2025): https://peerj.com/articles/cs-3203 · Tan et al. on LLM item generation (2025): https://files.eric.ed.gov/fulltext/EJ1476463.pdf
