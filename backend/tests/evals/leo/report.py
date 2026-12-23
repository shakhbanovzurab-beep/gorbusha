"""A run's figures: what was right, how fast, in how many rounds, at what cost."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

from tests.evals.leo.cases import LOAD, Case, Verdict
from tests.evals.leo.long_tasks import Played
from tests.evals.leo.turns import Trace, percentile, share


@dataclass(frozen=True, slots=True)
class Outcome:
    """One scenario in one language: the turn and what the checks found."""

    case: Case
    language: str
    trace: Trace
    verdict: Verdict

    def row(self) -> dict[str, Any]:
        trace, verdict = self.trace, self.verdict
        return {
            "case": self.case.id,
            "language": self.language,
            "kind": self.case.kind,
            "question": self.case.questions[self.language],
            "outcome": trace.outcome,
            "rounds": len(trace.calls),
            "tools": list(trace.tools),
            "right": verdict.right,
            "findings": [*verdict.tools, *verdict.facts, *verdict.ending],
            "invented": list(verdict.invented),
            "worked_out": list(verdict.worked_out),
            "cost_usd": str(trace.cost),
            "failed_calls": [call.failed for call in trace.calls if call.failed],
            "waterfall": trace.waterfall(),
            "calls": [call.arguments for step in trace.calls for call in step.calls],
            "answer": trace.answer,
        }


def long_row(played: Played) -> dict[str, Any]:
    """A long task's end: what the rows lack, the cards approved, and what it took."""
    trace = played.trace
    return {
        "task": played.task.id, "right": not played.findings, "findings": played.findings,
        "outcome": trace.outcome, "cards": played.cards, "rounds": len(trace.calls),
        "tools": list(trace.tools), "seconds": trace.waterfall()["total"],
        "cost_usd": str(trace.cost), "answer": trace.answer,
    }  # fmt: skip


def figures(outcomes: Sequence[Outcome]) -> dict[str, Any]:
    """The run's summary, by the package's targets."""
    count = len(outcomes)
    if not count:
        return {"cases": 0}
    rounds = [float(len(each.trace.calls)) for each in outcomes]
    falls = [each.trace.waterfall() for each in outcomes]
    plain, one_tool = [], []
    for each, fall in zip(outcomes, falls, strict=True):
        if fall["first_text"] is None:
            continue
        if len(each.trace.calls) == 1:
            plain.append(fall["first_text"])
        elif len(each.trace.calls) == 2:
            one_tool.append(fall["first_text"])
    texts = [fall["first_text"] for fall in falls if fall["first_text"] is not None]
    read = sum(fall["input_tokens"] for fall in falls)
    return {
        "cases": count,
        "tool_choice": share(sum(not each.verdict.tools for each in outcomes), count),
        "right": share(sum(each.verdict.right for each in outcomes), count),
        "facts": share(sum(not each.verdict.facts for each in outcomes), count),
        "with_ungrounded_number": sum(bool(each.verdict.invented) for each in outcomes),
        "with_own_arithmetic": sum(bool(each.verdict.worked_out) for each in outcomes),
        "loaded_toolset": share(sum(LOAD in each.trace.tools for each in outcomes), count),
        "rounds_median": median(rounds) if rounds else None,
        "rounds_p95": percentile(rounds, 0.95),
        "first_event_p95": percentile([f["first_event"] for f in falls if f["first_event"]], 0.95),
        "first_text_p50": percentile(texts, 0.5),
        "first_text_p95": percentile(texts, 0.95),
        "first_text_no_tools": [len(plain), percentile(plain, 0.5), percentile(plain, 0.95)],
        "first_text_one_round": [
            len(one_tool), percentile(one_tool, 0.5), percentile(one_tool, 0.95)
        ],
        "total_p50": percentile([f["total"] for f in falls], 0.5),
        "total_p95": percentile([f["total"] for f in falls], 0.95),
        "overhead_p50": percentile([f["overhead"] for f in falls], 0.5),
        "overhead_p95": percentile([f["overhead"] for f in falls], 0.95),
        "cached_share": share(sum(f["cached_tokens"] for f in falls), read),
        "input_tokens_mean": read / count if count else 0,
        "cost_usd": str(sum((each.trace.cost for each in outcomes), start=0)),
        "outcomes": {
            name: sum(each.trace.outcome == name for each in outcomes)
            for name in sorted({each.trace.outcome for each in outcomes})
        },
    }  # fmt: skip


def write(outcomes: Sequence[Outcome], directory: Path, about: dict[str, Any]) -> dict[str, Any]:
    """The report's files; the summary is returned."""
    directory.mkdir(parents=True, exist_ok=True)
    summary = about | figures(outcomes)
    body = {"summary": summary, "cases": [each.row() for each in outcomes]}
    # Прочитанное инструментами — отдельно: ответы перепроверяются без новых вызовов модели.
    read = {f"{each.case.id}/{each.language}": each.trace.read() for each in outcomes}
    (directory / "read.json").write_text(json.dumps(read, ensure_ascii=False, indent=1), "utf-8")
    (directory / "report.json").write_text(json.dumps(body, ensure_ascii=False, indent=1), "utf-8")
    return summary


def lines(outcomes: Sequence[Outcome]) -> list[str]:
    """One line a scenario, for the terminal."""
    return [
        f"{'ok ' if each.verdict.right and not each.verdict.tools else 'BAD'} "
        f"{each.case.id}/{each.language} r={len(each.trace.calls)} "
        f"t={each.trace.waterfall()['total']} {'>'.join(each.trace.tools)} "
        f"{[*each.verdict.tools, *each.verdict.facts, *each.verdict.ending] or ''} "
        f"{('?' + str(list(each.verdict.invented))) if each.verdict.invented else ''}"
        for each in outcomes
    ]
