"""`gorbusha agent eval`, `eval cases` and `failures`: the parser of Leo's engineer commands.

The arguments of the evaluation suites (AG-D8), of the donated cases (AG-D13) and of the
failure review, and the commands they make; `cli` mounts them under the `agent` role.
"""

import argparse
from pathlib import Path
from typing import Final
from uuid import UUID

from gorbusha.composition.agent_cases_command import AgentCasesCommand
from gorbusha.composition.agent_eval_command import AgentEvalCommand, default_report, words_file
from gorbusha.composition.agent_failures_command import AgentFailuresCommand
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.i18n.locales import SUPPORTED_LANGUAGES
from gorbusha.features.agent.domain.feedback import Rating

# Границы температуры ходов оценки — те же, что у температуры Leo в админке.
TEMPERATURE_MIN: Final = 0.0
TEMPERATURE_MAX: Final = 2.0


def add_agent(roles: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """`gorbusha agent eval`: Leo's evaluation suites (AG-D8)."""
    agent = roles.add_parser(ProcessRole.AGENT.value, help="engineer commands of Leo")
    tools = agent.add_subparsers(dest="tool", required=True, metavar="TOOL")
    evaluation = tools.add_parser("eval", help="run Leo's evaluation suites, in development only")
    evaluation.add_argument(
        "--scripted", action="store_true", help="the deterministic suites CI runs, without a key"
    )
    evaluation.add_argument(
        "--scenario", action="append", default=[], help="one scenario by id; every one if omitted"
    )
    evaluation.add_argument(
        "--language", action="append", default=[], choices=SUPPORTED_LANGUAGES,
        help="one language; all 16 if omitted",
    )  # fmt: skip
    evaluation.add_argument(
        "--judge-model", help="the judge's model; the standard model if omitted"
    )
    evaluation.add_argument("--no-judge", action="store_true", help="leave the answers ungraded")
    evaluation.add_argument(
        "--temperature", type=temperature_of, metavar="0..2",
        help="the sampling temperature of Leo's turns; the built-in one if omitted",
    )  # fmt: skip
    evaluation.add_argument(
        "--concurrency", type=int, default=4, choices=range(1, 9), metavar="1..8",
        help="cases run at once",
    )  # fmt: skip
    evaluation.add_argument("--report", type=Path, help="the report's directory")
    evaluation.add_argument("--record", metavar="REASON", help="also write the new baseline")
    evaluation.add_argument(
        "--about", type=words_file, metavar="FILE",
        help="the made-up person's \"About you\" in every scenario without its own",
    )  # fmt: skip
    evaluation.add_argument(
        "--platform-layer", type=words_file, metavar="FILE",
        help="a platform layer for every turn of the run",
    )  # fmt: skip
    add_cases(evaluation)
    add_failures(tools)


def add_failures(tools: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """`gorbusha agent failures`: problematic runs for the failure review."""
    failures = tools.add_parser("failures", help="problem runs of Leo; show is audited")
    actions = failures.add_subparsers(dest="action", required=True, metavar="ACTION")
    listed = actions.add_parser("list", help="recent failed, stopped or runaway runs — no text")
    listed.add_argument(
        "--days", type=int, default=7, choices=range(1, 121), metavar="1..120",
        help="how many days back to read",
    )  # fmt: skip
    listed.add_argument(
        "--limit", type=int, default=50, choices=range(1, 501), metavar="1..500",
        help="how many runs to show",
    )  # fmt: skip
    show = actions.add_parser("show", help="one run with messages and tool rounds, audited")
    show.add_argument("run_id", type=UUID)


def add_cases(evaluation: argparse.ArgumentParser) -> None:
    """`gorbusha agent eval cases`: the donated cases where they live (AG-D13)."""
    kinds = evaluation.add_subparsers(dest="cases", required=False, metavar="cases")
    cases = kinds.add_parser("cases", help="donated cases on the host; every read is audited")
    actions = cases.add_subparsers(dest="action", required=True, metavar="ACTION")
    actions.add_parser("list", help="counts by rating, language and model")
    show = actions.add_parser("show", help="one case as JSON")
    show.add_argument("case_id", type=UUID)
    replay = actions.add_parser("replay", help="ask today's model again and judge; scores only")
    replay.add_argument("--rating", choices=[rating.value for rating in Rating])
    replay.add_argument("--language", choices=SUPPORTED_LANGUAGES)
    replay.add_argument("--limit", type=int, default=50, choices=range(1, 501), metavar="1..500")
    replay.add_argument("--judge-model", help="the judge's model; the standard model if omitted")
    replay.add_argument("--report", type=Path, help="the report's directory")


def temperature_of(value: str) -> float:
    """A sampling temperature from 0 to 2; anything else is a usage error."""
    try:
        temperature = float(value)
    except ValueError as error:
        message = f"not a number: {value}"
        raise argparse.ArgumentTypeError(message) from error
    if not TEMPERATURE_MIN <= temperature <= TEMPERATURE_MAX:
        message = f"a temperature is from 0 to 2, not {value}"
        raise argparse.ArgumentTypeError(message)
    return temperature


def agent_eval_command(arguments: argparse.Namespace) -> AgentEvalCommand:
    """The evaluation command from the parsed arguments."""
    return AgentEvalCommand(
        scripted=arguments.scripted,
        scenarios=tuple(arguments.scenario),
        languages=tuple(arguments.language),
        judge_model=arguments.judge_model,
        judge=not arguments.no_judge,
        concurrency=arguments.concurrency,
        report=arguments.report or default_report(),
        record=arguments.record,
        about=arguments.about or "",
        platform_layer=arguments.platform_layer or "",
        temperature=arguments.temperature,
    )


def agent_failures_command(arguments: argparse.Namespace) -> AgentFailuresCommand:
    """The failure-review command from the parsed arguments."""
    return AgentFailuresCommand(
        action=arguments.action,
        run_id=getattr(arguments, "run_id", None),
        days=getattr(arguments, "days", 0),
        limit=getattr(arguments, "limit", 0),
    )


def agent_cases_command(arguments: argparse.Namespace) -> AgentCasesCommand:
    """The cases command from the parsed arguments."""
    replay = arguments.action == "replay"
    return AgentCasesCommand(
        action=arguments.action,
        case_id=getattr(arguments, "case_id", None),
        rating=Rating(arguments.rating) if replay and arguments.rating else None,
        language=arguments.language if replay else None,
        limit=arguments.limit if replay else 0,
        judge_model=arguments.judge_model if replay else None,
        report=(arguments.report if replay else None) or default_report(),
    )
