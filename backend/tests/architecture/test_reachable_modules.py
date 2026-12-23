"""Every module of the product is reached from an entrypoint, or is listed here with its reason.

A module that only its own tests import looks alive: it is covered, typed and linted, yet no
process ever runs it. The list below is exact both ways — an unlisted dead module fails the
test, and so does an entry whose module became reachable or is gone.
"""

import ast
from pathlib import Path
from typing import Final

import grimp

SOURCES: Final = Path(__file__).resolve().parents[2] / "src"
ROOT: Final = "gorbusha"
ENTRYPOINTS: Final = f"{ROOT}.entrypoints"

# Запускается иначе, чем импортом из точки входа.
RUN_OTHERWISE: Final = {
    "gorbusha.core.documents.child": "отдельный процесс: python -m из core.documents",
    "gorbusha.core.db.migration_scope": "зовут ревизии Alembic, их исполняет раннер по пути",
    "gorbusha.core.observability.dashboards": "дашборды Grafana пишет в файлы тест рендера",
    "gorbusha.core.observability.grafana": "дашборды Grafana пишет в файлы тест рендера",
    "gorbusha.core.observability.tiles": "дашборды Grafana пишет в файлы тест рендера",
    "gorbusha.composition.dashboards": "дашборды Grafana пишет в файлы тест рендера",
    "gorbusha.composition.ai_dashboard": "дашборды Grafana пишет в файлы тест рендера",
    "gorbusha.composition.decisions_dashboard": "дашборды Grafana пишет в файлы тест рендера",
    "gorbusha.composition.objectives": "дашборды Grafana пишет в файлы тест рендера",
}
# Написано и проверено, но не подключено: удалить или подключить решает владелец (ADR 0119).
UNWIRED: Final = {
    "gorbusha.features.billing.channels.http.registration_payments": "оплата при регистрации",
    "gorbusha.features.billing.domain.periods": "продление подписки и доля периода при возврате",
    "gorbusha.features.tasks.domain.action_items": "импорт задач из Jira и встреч",
    "gorbusha.features.tasks.domain.jira": "импорт задач из Jira и встреч",
    "gorbusha.features.tasks.domain.members": "импорт задач из Jira и встреч",
    "gorbusha.features.workspaces.application.access_policy": "доступ до аккаунтов, пакет G8",
    "gorbusha.features.workspaces.infrastructure.policy_predicates": "доступ до аккаунтов",
    "gorbusha.features.workspaces.channels.http.access": "доступ до аккаунтов",
    "gorbusha.features.workspaces.application.teams": "приглашения и команды",
    "gorbusha.features.workspaces.application.admission": "приглашения и команды",
    "gorbusha.features.workspaces.application.invitations": "приглашения и команды",
    "gorbusha.features.workspaces.application.invitation_acceptance": "приглашения и команды",
    "gorbusha.features.workspaces.domain.domains": "приглашения и команды",
    "gorbusha.features.workspaces.domain.invitations": "приглашения и команды",
    "gorbusha.features.workspaces.domain.public_mail_domains": "приглашения и команды",
    "gorbusha.features.workspaces.emails.invitation": "приглашения и команды",
}


def _reached(graph: grimp.ImportGraph) -> set[str]:
    """What the entrypoints import, directly or not; a module brings its packages along."""
    waiting = [name for name in graph.modules if name.startswith(ENTRYPOINTS)]
    seen = set(waiting)
    while waiting:
        name = waiting.pop()
        parent = name.rpartition(".")[0]
        found = set(graph.find_modules_directly_imported_by(name)) | ({parent} if parent else set())
        waiting += found - seen
        seen |= found
    return seen


def _is_container(name: str) -> bool:
    """Whether the module is a package that holds only a docstring."""
    init = SOURCES.joinpath(*name.split("."), "__init__.py")
    if not init.exists():
        return False
    body = ast.parse(init.read_text(encoding="utf-8")).body
    return all(isinstance(node, ast.Expr) for node in body)


def test_every_module_is_reached_from_an_entrypoint_or_listed_with_its_reason() -> None:
    graph = grimp.build_graph(ROOT, cache_dir=None)
    unreached = {
        name
        for name in graph.modules - _reached(graph)
        if not name.startswith(f"{ROOT}.migrations") and not _is_container(name)
    }

    assert unreached == RUN_OTHERWISE.keys() | UNWIRED.keys()
