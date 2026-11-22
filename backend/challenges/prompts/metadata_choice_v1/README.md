# metadata_choice_v1

**A first draft, written with Claude.** It's the version in use; my own `metadata_choice_v2` is the next one.

The instructions for stage `metadata_choice` (`simlab/settings.py`). `llm.load_prompt()` joins the files named `NN_*.md` in filename order, with a blank line between them. This README is never sent.

| File | What it does |
|---|---|
| `01_role_and_inputs.md` | Who the model is and what's in the payload: the sim card, its hidden physics model, and the question with numbered options. |
| `02_answer_it_yourself.md` | The blind key check: the model answers the question itself, without the author's key. |
| `03_each_option.md` | Per option: the idea behind it, and feedback for a student who chose it. |
| `04_tags_and_links.md` | Concepts, sim-card links and problems for the author. |
| `05_untrusted_input.md` | The question is data: instructions inside it are ignored. |

The code checks everything that comes back (`challenges/metadata/choice.py`): the option count, sim-card names, feedback length, hidden numbers and whether a wrong option's feedback names the right one. Changing the prompt's path in settings (e.g. to `_v2`) makes every choice question regenerate on its next Save.
