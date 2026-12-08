import math

import pytest

from compare import report
from templab import (
    FakeModel,
    compare_temperatures,
    load_tasks,
    probabilities,
    run_many,
    summarize,
)

SCORES = [2.5, 1.0, 0.6, 0.2]


# --- the maths -----------------------------------------------------------

def test_probabilities_sum_to_one():
    for t in (0, 0.5, 1, 2):
        assert math.isclose(sum(probabilities(SCORES, t)), 1.0)


def test_temperature_zero_puts_everything_on_the_top_answer():
    assert probabilities(SCORES, 0) == [1.0, 0.0, 0.0, 0.0]
    assert probabilities([0.1, 3.0, 2.0], 0) == [0.0, 1.0, 0.0]


def test_temperature_one_is_plain_softmax():
    p = probabilities(SCORES, 1)
    assert round(p[0], 3) == 0.679


def test_higher_temperature_flattens_the_distribution():
    tops = [probabilities(SCORES, t)[0] for t in (0.25, 0.5, 1, 2, 5)]
    assert tops == sorted(tops, reverse=True)
    assert tops[-1] < 0.4


def test_large_scores_do_not_overflow():
    assert probabilities([1000.0, 999.0], 0.01)[0] == pytest.approx(1.0)


@pytest.mark.parametrize("bad", [-0.1, -1])
def test_negative_temperature_is_refused(bad):
    with pytest.raises(ValueError):
        probabilities(SCORES, bad)


def test_empty_scores_are_refused():
    with pytest.raises(ValueError):
        probabilities([], 1)


# --- running the same prompt many times ----------------------------------

TABLE = {"p": {"yes": 2.0, "no": 1.0, "maybe": 0.5}}


def test_temperature_zero_is_identical_every_run_whatever_the_seed():
    for seed in (1, 2, 3):
        assert set(run_many(FakeModel(TABLE, seed), "p", 0, 50)) == {"yes"}


def test_temperature_one_varies_but_same_seed_repeats():
    a = run_many(FakeModel(TABLE, 7), "p", 1, 50)
    b = run_many(FakeModel(TABLE, 7), "p", 1, 50)
    assert a == b
    assert len(set(a)) > 1


def test_run_many_works_with_any_llm_function():
    calls = []

    def fake_llm(prompt, temperature):
        calls.append((prompt, temperature))
        return "ok"

    assert run_many(fake_llm, "hi", 0.7, 3) == ["ok", "ok", "ok"]
    assert calls == [("hi", 0.7)] * 3


def test_run_many_needs_at_least_one_run():
    with pytest.raises(ValueError):
        run_many(FakeModel(TABLE), "p", 0, 0)


def test_repeatable_is_not_the_same_as_right():
    wrong_on_top = {"p": {"bug": 2.0, "billing": 1.5}}
    s = summarize(run_many(FakeModel(wrong_on_top), "p", 0, 20), ["bug", "billing"], "billing")
    assert s.distinct == 1
    assert s.correct == 0


# --- summary -------------------------------------------------------------

def test_summarize_counts_usable_and_correct():
    s = summarize(["billing", "bug", "The billing team.", "billing"], ["billing", "bug"], "billing")
    assert (s.runs, s.distinct, s.top_answer, s.top_count) == (4, 3, "billing", 2)
    assert (s.usable, s.correct) == (3, 2)
    assert s.top_share == 0.5


def test_summarize_without_labels_leaves_them_empty():
    s = summarize(["a", "b"])
    assert s.usable is None and s.correct is None


def test_summarize_refuses_no_outputs():
    with pytest.raises(ValueError):
        summarize([])


def test_load_tasks_checks_expected_is_a_candidate(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('[{"id": "x", "expected": "z", "candidates": {"a": 1}}]')
    with pytest.raises(ValueError):
        load_tasks(bad)


# --- the numbers quoted in the README ------------------------------------

def test_readme_numbers():
    r = compare_temperatures(load_tasks(), n=20, seed=26)
    t0, t1 = r["triage"][0.0], r["triage"][1.0]
    assert (t0.distinct, t0.usable, t0.correct) == (1, 20, 20)
    assert (t1.distinct, t1.usable, t1.correct) == (4, 15, 10)
    s0, s1 = r["subject_line"][0.0], r["subject_line"][1.0]
    assert (s0.distinct, s1.distinct) == (1, 5)
    assert s1.top_count == 6


def test_report_prints_both_tables():
    text = report()
    assert "| triage | 0 | 1 | billing | 100% | 20/20 | 20/20 |" in text
    assert "| billing | 100% | 68% |" in text
