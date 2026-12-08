"""Run the same prompt many times at two temperatures and compare the outputs.

How temperature works, in one function (``probabilities``):

    p(answer) = exp(score / T) / sum(exp(other_score / T))

A low T sharpens the gap between the best answer and the rest; T = 0 is the
limit, where the top answer gets all the probability (greedy decoding). T = 1
uses the model's scores as they are, so lower-scored answers get picked some
of the time.

``FakeModel`` stands in for an LLM: each prompt has a fixed table of whole
answers and scores, and it samples from them with a seeded random generator,
so the lab is repeatable and needs no key. A real model samples one token at a
time, but the effect of temperature is the same idea. Any real client with the
signature ``llm(prompt, temperature) -> text`` can be passed to ``run_many``.
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

HERE = Path(__file__).parent


def probabilities(scores: Sequence[float], temperature: float) -> list[float]:
    """Softmax with temperature. T = 0 means all probability on the top score."""
    if temperature < 0:
        raise ValueError("temperature must be 0 or more")
    if not scores:
        raise ValueError("need at least one score")
    if temperature == 0:
        top = max(range(len(scores)), key=lambda i: scores[i])  # first max wins ties
        return [1.0 if i == top else 0.0 for i in range(len(scores))]
    scaled = [s / temperature for s in scores]
    peak = max(scaled)  # subtract the max so exp() cannot overflow
    weights = [math.exp(s - peak) for s in scaled]
    total = sum(weights)
    return [w / total for w in weights]


class FakeModel:
    """Samples whole answers from a fixed score table per prompt. Seeded."""

    def __init__(self, tables: dict[str, dict[str, float]], seed: int = 26):
        self.tables = tables
        self.rng = random.Random(seed)

    def __call__(self, prompt: str, temperature: float) -> str:
        table = self.tables[prompt]
        answers = list(table)
        if temperature == 0:  # greedy: no randomness at all
            return max(answers, key=lambda a: table[a])
        probs = probabilities(list(table.values()), temperature)
        return self.rng.choices(answers, weights=probs, k=1)[0]


def run_many(llm: Callable[[str, float], str], prompt: str, temperature: float, n: int) -> list[str]:
    """Send the same prompt n times at one temperature."""
    if n < 1:
        raise ValueError("n must be at least 1")
    return [llm(prompt, temperature) for _ in range(n)]


@dataclass
class Summary:
    runs: int
    distinct: int
    top_answer: str
    top_count: int
    usable: Optional[int]  # answers that are one allowed label (None if any text is fine)
    correct: Optional[int]  # answers equal to the expected label (None if no single right answer)

    @property
    def top_share(self) -> float:
        return self.top_count / self.runs


def summarize(outputs: Sequence[str], allowed: Optional[Sequence[str]] = None,
              expected: Optional[str] = None) -> Summary:
    if not outputs:
        raise ValueError("no outputs to summarize")
    counts = Counter(outputs)
    top_answer, top_count = counts.most_common(1)[0]
    usable = sum(1 for o in outputs if o in allowed) if allowed is not None else None
    correct = sum(1 for o in outputs if o == expected) if expected is not None else None
    return Summary(len(outputs), len(counts), top_answer, top_count, usable, correct)


def load_tasks(path: Path = HERE / "prompts.json") -> list[dict]:
    tasks = json.loads(path.read_text(encoding="utf-8"))
    for task in tasks:
        if task["expected"] is not None and task["expected"] not in task["candidates"]:
            raise ValueError(f"{task['id']}: expected answer is not a candidate")
    return tasks


def compare_temperatures(tasks: list[dict], temperatures: Sequence[float] = (0.0, 1.0),
                         n: int = 20, seed: int = 26) -> dict[str, dict[float, Summary]]:
    """For every task and temperature: n runs of the same prompt, summarized."""
    results: dict[str, dict[float, Summary]] = {}
    for task in tasks:
        results[task["id"]] = {}
        for t in temperatures:
            model = FakeModel({task["prompt"]: task["candidates"]}, seed=seed)
            outputs = run_many(model, task["prompt"], t, n)
            results[task["id"]][t] = summarize(outputs, task["allowed"], task["expected"])
    return results
