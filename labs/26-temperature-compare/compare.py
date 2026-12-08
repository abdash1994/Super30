"""Print the temperature 0 vs 1 comparison. No network, no key.

    python compare.py
"""

from __future__ import annotations

from templab import compare_temperatures, load_tasks, probabilities


def _fmt(value, runs):
    return "-" if value is None else f"{value}/{runs}"


def report(n: int = 20, seed: int = 26) -> str:
    tasks = load_tasks()
    results = compare_temperatures(tasks, n=n, seed=seed)
    rows = [
        "| Task | T | Distinct answers | Most common answer | Share | Usable label | Correct |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for task in tasks:
        for t, s in results[task["id"]].items():
            rows.append(
                f"| {task['id']} | {t:g} | {s.distinct} | {s.top_answer} | {s.top_share:.0%} "
                f"| {_fmt(s.usable, s.runs)} | {_fmt(s.correct, s.runs)} |"
            )
    triage = tasks[0]
    rows += ["", f"Answer probabilities for '{triage['id']}':", "",
             "| Answer | T=0 | T=1 |", "| --- | --- | --- |"]
    scores = list(triage["candidates"].values())
    p0, p1 = probabilities(scores, 0), probabilities(scores, 1)
    for answer, a, b in zip(triage["candidates"], p0, p1):
        rows.append(f"| {answer} | {a:.0%} | {b:.0%} |")
    return "\n".join(rows)


if __name__ == "__main__":
    print(report())
