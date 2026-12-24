"""`gorbusha`: the one console command of the backend image (target architecture §5).

    gorbusha api                     public API on HTTP_PORT
    gorbusha ws                      WS gateway on HTTP_PORT
    gorbusha workers --queue QUEUE   worker of one task queue
    gorbusha scheduler               scheduled loops
    gorbusha migrate upgrade         apply migrations to the database
    gorbusha migrate current         log the database's revision
    gorbusha ai kill-switch ACTION   engage, release or report the AI kill switch
    gorbusha ai rebuild-spend-counters   sum the AI spend counters again from the cost rows
    gorbusha email check --to ADDRESS    send a check mail of each kind through SMTP
    gorbusha identity admin-password-hash   print the bcrypt hash of the admin's password
    gorbusha observability debug --user ID --reason TEXT   DEBUG lines of one account for a while
    gorbusha analytics rebuild --days N   rebuild and reconcile the dashboard projection
    gorbusha files bucket-rules   put ADR 0055's bucket lifecycle and CORS rules
    gorbusha secrets renew   re-encrypt every stored secret under the active FERNET_KEY
    gorbusha agent eval [--scripted] [--scenario ID] [--language CODE] [--record REASON]
                                   Leo's evaluation suites, in development only
    gorbusha agent eval cases list|show ID|replay   donated cases on the host, every read audited
    gorbusha agent failures list|show ID    problematic runs; a trace read is audited

Every long-running role also serves `/livez`, `/readyz` and `/metrics` on OPS_PORT. The
settings come from the environment only (`.env.example`, section 2). One process runs
one role on one uvloop event loop.
"""

import argparse
import os
from collections.abc import Coroutine, Mapping, Sequence
from typing import Any
from uuid import UUID

import uvloop

from gorbusha.composition.agent_cases_command import run_agent_cases
from gorbusha.composition.agent_cli import (
    add_agent,
    agent_cases_command,
    agent_eval_command,
    agent_failures_command,
)
from gorbusha.composition.agent_eval_command import run_agent_eval
from gorbusha.composition.agent_failures_command import run_agent_failures
from gorbusha.composition.ai_command import KillSwitchAction, KillSwitchCommand, run_kill_switch
from gorbusha.composition.ai_rebuild import run_rebuild
from gorbusha.composition.analytics_command import run_analytics_rebuild
from gorbusha.composition.decisions_command import add_decisions, decisions_command, run_decisions
from gorbusha.composition.email_command import MailCheckCommand, run_mail_check
from gorbusha.composition.files_command import run_bucket_rules
from gorbusha.composition.identity_command import run_admin_password_hash
from gorbusha.composition.migrate import MigrateAction, run_migrate
from gorbusha.composition.observability_command import DebugCommand, run_debug_switch
from gorbusha.composition.process import run_process
from gorbusha.composition.roles import api_role, scheduler_role, workers_role, ws_role
from gorbusha.composition.secrets_command import run_renew_secrets
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.i18n.locales import SUPPORTED_LANGUAGES
from gorbusha.core.kv.debug_switches import LONGEST
from gorbusha.core.observability.debug_logs import DebugScope
from gorbusha.core.tasks.queues import TaskQueue

PROGRAM = "gorbusha"


def build_parser() -> argparse.ArgumentParser:
    """The command line: one subcommand per role."""
    parser = argparse.ArgumentParser(prog=PROGRAM, description="Gorbusha backend process.")
    roles = parser.add_subparsers(dest="role", required=True, metavar="ROLE")
    roles.add_parser(ProcessRole.API.value, help="serve the public API")
    roles.add_parser(ProcessRole.WS.value, help="serve the WebSocket gateway")
    workers = roles.add_parser(ProcessRole.WORKERS.value, help="run the tasks of one queue")
    workers.add_argument(
        "--queue", required=True, choices=[queue.value for queue in TaskQueue], help="task queue"
    )
    roles.add_parser(ProcessRole.SCHEDULER.value, help="run the scheduled loops")
    migrate = roles.add_parser(ProcessRole.MIGRATE.value, help="migrate the database")
    migrate.add_argument(
        "action", choices=[action.value for action in MigrateAction], help="what to do"
    )
    ai = roles.add_parser(ProcessRole.AI.value, help="operator commands of the AI port")
    tools = ai.add_subparsers(dest="tool", required=True, metavar="TOOL")
    switch = tools.add_parser("kill-switch", help="pause or resume expensive AI calls")
    switch.add_argument(
        "action", choices=[action.value for action in KillSwitchAction], help="what to do"
    )
    switch.add_argument("--reason", help="why, for engage; written to the log")
    switch.add_argument("--hours", type=float, default=24.0, help="how long engage holds")
    tools.add_parser("rebuild-spend-counters", help="sum the spend counters from the cost rows")
    email = roles.add_parser(ProcessRole.EMAIL.value, help="operator commands of the mail")
    mail_tools = email.add_subparsers(dest="tool", required=True, metavar="TOOL")
    check = mail_tools.add_parser("check", help="send a check mail of each kind")
    check.add_argument("--to", required=True, dest="recipient", help="where the check mail goes")
    check.add_argument(
        "--locale", default="en", choices=SUPPORTED_LANGUAGES, help="language of the mail"
    )
    identity = roles.add_parser(ProcessRole.IDENTITY.value, help="operator commands of accounts")
    account_tools = identity.add_subparsers(dest="tool", required=True, metavar="TOOL")
    account_tools.add_parser(
        "admin-password-hash", help="print the bcrypt hash of the admin's password"
    )
    add_observability(roles)
    add_agent(roles)
    add_decisions(roles)
    add_analytics(roles)
    files = roles.add_parser(ProcessRole.FILES.value, help="operator commands of the buckets")
    bucket_tools = files.add_subparsers(dest="tool", required=True, metavar="TOOL")
    bucket_tools.add_parser("bucket-rules", help="put the lifecycle and CORS rules on the bucket")
    secrets = roles.add_parser(ProcessRole.SECRETS.value, help="operator commands of secrets")
    secret_tools = secrets.add_subparsers(dest="tool", required=True, metavar="TOOL")
    secret_tools.add_parser("renew", help="re-encrypt stored secrets under the active key")
    return parser


def add_observability(roles: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """`gorbusha observability debug`: DEBUG lines of one account or company for a while."""
    observability = roles.add_parser(
        ProcessRole.OBSERVABILITY.value, help="operator commands of logs and telemetry"
    )
    tools = observability.add_subparsers(dest="tool", required=True, metavar="TOOL")
    debug = tools.add_parser("debug", help="DEBUG lines of one account or company for a while")
    target = debug.add_mutually_exclusive_group()
    target.add_argument("--user", type=UUID, help="the account's id")
    target.add_argument("--org", type=UUID, help="the company's id")
    longest = int(LONGEST.total_seconds() // 60)
    debug.add_argument(
        "--minutes", type=int, default=15, choices=range(1, longest + 1), metavar=f"1..{longest}",
        help="how long the switch holds",
    )  # fmt: skip
    debug.add_argument("--reason", help="why, for switching on; written to the log")
    debug.add_argument("--off", action="store_true", help="end the switch now")


def add_analytics(roles: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """`gorbusha analytics rebuild`: rebuild and reconcile the dashboards (G6.5)."""
    analytics = roles.add_parser(
        ProcessRole.ANALYTICS.value, help="operator commands of the dashboard projection"
    )
    tools = analytics.add_subparsers(dest="tool", required=True, metavar="TOOL")
    rebuild = tools.add_parser("rebuild", help="rebuild the last days and reconcile them")
    rebuild.add_argument(
        "--days", type=int, default=30, choices=range(1, 366), metavar="1..365",
        help="how many business days, today included",
    )  # fmt: skip


def debug_command(arguments: argparse.Namespace) -> DebugCommand:
    """The debug switch command from the parsed arguments."""
    if arguments.user is not None:
        scope, target = DebugScope.USER, arguments.user
    elif arguments.org is not None:
        scope, target = DebugScope.ORG, arguments.org
    else:
        scope, target = None, None
    return DebugCommand(scope, target, arguments.minutes, arguments.reason, off=arguments.off)


def command(arguments: argparse.Namespace, environ: Mapping[str, str]) -> Coroutine[Any, Any, int]:
    """The coroutine that runs the chosen role and returns the exit code."""
    role = ProcessRole(arguments.role)
    match role:
        case ProcessRole.API:
            return run_process(role, environ, api_role)
        case ProcessRole.WS:
            return run_process(role, environ, ws_role)
        case ProcessRole.WORKERS:
            return run_process(role, environ, workers_role(TaskQueue(arguments.queue)))
        case ProcessRole.SCHEDULER:
            return run_process(role, environ, scheduler_role)
        case (
            ProcessRole.OBSERVABILITY
            | ProcessRole.AGENT
            | ProcessRole.DECISIONS
            | ProcessRole.SECRETS
        ):
            return engineer_command(role, arguments, environ)
        case (
            ProcessRole.MIGRATE
            | ProcessRole.AI
            | ProcessRole.EMAIL
            | ProcessRole.IDENTITY
            | ProcessRole.FILES
            | ProcessRole.ANALYTICS
        ):
            return one_shot(role, arguments, environ)


def engineer_command(
    role: ProcessRole, arguments: argparse.Namespace, environ: Mapping[str, str]
) -> Coroutine[Any, Any, int]:
    """The coroutine of an engineer's command: debug lines, Leo's evaluation, policies, secrets."""
    if role is ProcessRole.SECRETS:
        return run_renew_secrets(environ)
    if role is ProcessRole.DECISIONS:
        return run_decisions(environ, decisions_command(arguments))
    if role is ProcessRole.AGENT and getattr(arguments, "cases", None) is not None:
        return run_agent_cases(environ, agent_cases_command(arguments))
    if role is ProcessRole.AGENT and getattr(arguments, "tool", None) == "failures":
        return run_agent_failures(environ, agent_failures_command(arguments))
    if role is ProcessRole.AGENT:
        return run_agent_eval(environ, agent_eval_command(arguments))
    return run_debug_switch(environ, debug_command(arguments))


def one_shot(
    role: ProcessRole, arguments: argparse.Namespace, environ: Mapping[str, str]
) -> Coroutine[Any, Any, int]:
    """The coroutine of a one-shot command: migrations, an AI, mail, account or bucket command."""
    if role is ProcessRole.MIGRATE:
        return run_migrate(environ, MigrateAction(arguments.action))
    if role is ProcessRole.EMAIL:
        return run_mail_check(environ, MailCheckCommand(arguments.recipient, arguments.locale))
    if role is ProcessRole.IDENTITY:
        return run_admin_password_hash()
    if role is ProcessRole.FILES:
        return run_bucket_rules(environ)
    if role is ProcessRole.ANALYTICS:
        return run_analytics_rebuild(environ, arguments.days)
    return ai_command(arguments, environ)


def ai_command(
    arguments: argparse.Namespace, environ: Mapping[str, str]
) -> Coroutine[Any, Any, int]:
    """The coroutine of an operator's AI command."""
    if arguments.tool == "rebuild-spend-counters":
        return run_rebuild(environ)
    command = KillSwitchCommand(
        KillSwitchAction(arguments.action), arguments.reason, arguments.hours
    )
    return run_kill_switch(environ, command)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the role named on the command line; the console script exits with the result."""
    arguments = build_parser().parse_args(argv)
    # Окружение читается один раз, здесь; дальше настройки передаются явно.
    return uvloop.run(command(arguments, dict(os.environ)))
