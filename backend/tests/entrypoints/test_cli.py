"""The `gorbusha` command line: one subcommand per role, a queue for a worker."""

from pathlib import Path

import pytest

from gorbusha.composition.agent_cli import agent_cases_command, agent_eval_command
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.entrypoints.cli import build_parser, command
from gorbusha.features.agent.domain.feedback import Rating

USAGE_ERROR = 2


@pytest.mark.parametrize(
    ("argv", "role"),
    [
        (["api"], "api"),
        (["ws"], "ws"),
        (["workers", "--queue", "meeting"], "workers"),
        (["scheduler"], "scheduler"),
        (["migrate", "current"], "migrate"),
        (["observability", "debug"], "observability"),
        (["agent", "eval", "--scripted"], "agent"),
        (["analytics", "rebuild"], "analytics"),
        (["secrets", "renew"], "secrets"),
    ],
)
async def test_each_role_is_a_subcommand(argv: list[str], role: str) -> None:
    arguments = build_parser().parse_args(argv)

    coroutine = command(arguments, {})
    coroutine.close()

    assert arguments.role == role


def test_the_rebuild_command_takes_a_window_of_days() -> None:
    parser = build_parser()

    assert parser.parse_args(["analytics", "rebuild"]).days == 30
    assert parser.parse_args(["analytics", "rebuild", "--days", "7"]).days == 7
    for days in ("0", "366"):
        with pytest.raises(SystemExit) as raised:
            parser.parse_args(["analytics", "rebuild", "--days", days])
        assert raised.value.code == USAGE_ERROR


def test_a_worker_takes_one_known_queue() -> None:
    parser = build_parser()

    assert TaskQueue(parser.parse_args(["workers", "--queue", "bulk"]).queue) is TaskQueue.BULK
    for argv in (["workers"], ["workers", "--queue", "slow"], ["migrate", "downgrade"], []):
        with pytest.raises(SystemExit) as raised:
            parser.parse_args(argv)
        assert raised.value.code == USAGE_ERROR


def test_a_debug_switch_names_one_target_for_at_most_an_hour() -> None:
    parser = build_parser()
    user = "0190f0f0-0000-7000-8000-0000000000d7"

    arguments = parser.parse_args(["observability", "debug", "--user", user, "--minutes", "60"])
    assert (str(arguments.user), arguments.minutes, arguments.org) == (user, 60, None)
    for argv in (
        ["observability", "debug", "--user", user, "--minutes", "61"],
        ["observability", "debug", "--user", user, "--org", user],
        ["observability", "debug", "--user", "not-an-id"],
    ):
        with pytest.raises(SystemExit) as raised:
            parser.parse_args(argv)
        assert raised.value.code == USAGE_ERROR


def test_an_evaluation_reads_the_person_s_words_and_the_layer_from_files(tmp_path: Path) -> None:
    about, layer = tmp_path / "about.txt", tmp_path / "layer.txt"
    about.write_text("I lead a design team.\n", "utf-8")
    layer.write_text("Name the source of every fact.", "utf-8")
    parser = build_parser()

    evaluation = agent_eval_command(
        parser.parse_args(["agent", "eval", "--about", str(about), "--platform-layer", str(layer)])
    )
    plain = agent_eval_command(parser.parse_args(["agent", "eval"]))
    with pytest.raises(SystemExit) as raised:
        parser.parse_args(["agent", "eval", "--about", str(tmp_path / "missing.txt")])

    assert (evaluation.about, evaluation.platform_layer) == (
        "I lead a design team.",
        "Name the source of every fact.",
    )
    assert (plain.about, plain.platform_layer) == ("", "")
    assert raised.value.code == USAGE_ERROR


def test_an_evaluation_names_its_scenarios_languages_and_report() -> None:
    parser = build_parser()

    arguments = parser.parse_args(
        ["agent", "eval", "--scenario", "greeting", "--language", "ja", "--report", "out",
         "--record", "New policy.", "--no-judge"]
    )  # fmt: skip
    evaluation = agent_eval_command(arguments)

    assert (evaluation.scenarios, evaluation.languages, str(evaluation.report)) == (
        ("greeting",), ("ja",), "out",
    )  # fmt: skip
    assert (evaluation.scripted, evaluation.judge, evaluation.record) == (
        False,
        False,
        "New policy.",
    )
    assert agent_eval_command(parser.parse_args(["agent", "eval"])).report.parts[0] == "agent-eval"
    warm = agent_eval_command(parser.parse_args(["agent", "eval", "--temperature", "0.6"]))
    assert (warm.temperature, evaluation.temperature) == (0.6, None)
    wrong = (
        ["agent", "eval", "--language", "xx"], ["agent", "eval", "--concurrency", "9"],
        ["agent", "eval", "--temperature", "2.5"], ["agent", "eval", "--temperature", "warm"],
    )  # fmt: skip
    for argv in wrong:
        with pytest.raises(SystemExit) as raised:
            parser.parse_args(argv)
        assert raised.value.code == USAGE_ERROR


def test_the_cases_of_the_host_are_listed_shown_or_replayed() -> None:
    parser = build_parser()
    case_id = "0190a3f2-0000-7000-8000-000000000001"

    listed = agent_cases_command(parser.parse_args(["agent", "eval", "cases", "list"]))
    shown = agent_cases_command(parser.parse_args(["agent", "eval", "cases", "show", case_id]))
    replay = agent_cases_command(
        parser.parse_args(
            ["agent", "eval", "cases", "replay", "--rating", "useful", "--language", "ja",
             "--limit", "20", "--report", "out"]
        )
    )  # fmt: skip

    assert (listed.action, listed.case_id, listed.limit) == ("list", None, 0)
    assert (shown.action, str(shown.case_id)) == ("show", case_id)
    assert (replay.rating, replay.language, replay.limit) == (Rating.USEFUL, "ja", 20)
    assert str(replay.report) == "out"
    assert parser.parse_args(["agent", "eval", "--scripted"]).cases is None
