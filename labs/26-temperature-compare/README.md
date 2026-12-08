# Lab 26: the same prompt at temperature 0 and 1, outputs compared

**Result:** 20 runs of the same ticket-triage prompt: at temperature 0, 20/20 identical, correct and usable answers; at temperature 1, 4 different answers, only 10/20 correct and 5 unusable by code. For a subject-line prompt, temperature 1 gives 5 different lines in 20 runs, where temperature 0 repeats one line 20 times.

## The problem

Temperature is the one setting on almost every LLM call, and it is often left at the default without anyone asking what the task needs. Two things go wrong:

1. **A routing or extraction task runs "creative".** The same ticket goes to a different queue on Tuesday than on Monday, and nobody can reproduce the bug.
2. **A drafting task runs "frozen".** Every user gets the same subject line, and "regenerate" returns the same text.

## What this lab does

| File | Job |
| --- | --- |
| `templab.py` | `probabilities` (softmax with temperature; T = 0 puts all probability on the top answer), `FakeModel` (a seeded stand-in for an LLM), `run_many` (same prompt n times; works with any `llm(prompt, temperature) -> text`), `summarize` and `compare_temperatures`. |
| `prompts.json` | Two tasks. `triage`: one right answer (`billing`). `subject_line`: many acceptable answers. Each has a fixed table of candidate answers and scores. |
| `compare.py` | Prints the tables below. |
| `test_templab.py` | 19 tests. No network, no key; the README numbers are pinned. |

`python compare.py` (20 runs per row, seed 26):

| Task | T | Distinct answers | Most common answer | Share | Usable label | Correct |
| --- | --- | --- | --- | --- | --- | --- |
| triage | 0 | 1 | billing | 100% | 20/20 | 20/20 |
| triage | 1 | 4 | billing | 50% | 15/20 | 10/20 |
| subject_line | 0 | 1 | Your plan renews in 7 days | 100% | - | - |
| subject_line | 1 | 5 | Your plan renews in 7 days | 30% | - | - |

Why: the same scores turned into probabilities at each temperature.

| Answer | T=0 | T=1 |
| --- | --- | --- |
| billing | 100% | 68% |
| The billing team should handle this. | 0% | 15% |
| cancellation | 0% | 10% |
| bug | 0% | 7% |

At T = 1 the expected share of `billing` is 68%; this run of 20 got 10 (50%). That gap is sampling noise, which is the point: at T = 1 you cannot know in advance which answer a given call returns.

One more result, in the tests (`test_repeatable_is_not_the_same_as_right`): if the model's top answer is wrong, T = 0 is wrong 20 times out of 20. Temperature 0 makes an answer repeatable, not right; accuracy still comes from the prompt and an eval set (see Lab 13).

## Run it

```bash
pip install -r requirements.txt
pytest -q            # 19 tests, no network, no key
python compare.py    # the tables above
```

To try a real model, pass a function `llm(prompt, temperature) -> text` that calls your client to `run_many(llm, prompt, 0, 20)` and `run_many(llm, prompt, 1, 20)`, then `summarize` both.

## Why it matters to a business

- **Pick temperature per task, and write it down.** Routing, extraction, SQL and anything code parses: 0 (or close to it). Drafts, subject lines, brainstorming: higher, so "regenerate" gives a real alternative.
- **Debugging needs repeatability.** A support bug that happens 1 time in 3 is far more expensive to find than one that happens every time.
- **Low temperature does not replace evals.** It removes variation; it does not fix a prompt whose best guess is wrong.

## Trade-off

The model here is a stand-in: it picks whole answers from a fixed score table, while a real LLM samples one token at a time, so the numbers show the mechanism, not any real model's behaviour. Providers also do not promise identical output at temperature 0 (I have not verified each provider's current wording; check their docs), so code should still validate the answer. Twenty runs is enough to see the difference between 1 and 4 distinct answers, but too few to estimate a percentage precisely, as the 50% vs 68% gap shows.
