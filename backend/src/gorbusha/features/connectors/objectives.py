"""Connectors' invariant monitors (plan §3.11): zero is the only healthy value.

A rotated refresh token lost between the provider's answer and the commit means one grant
broke without the person's doing; a refusal of Gorbusha's own application means every grant of
it stops at its next refresh — an expired client secret, most often. An answer saying 80% of
an application's quota is used — Atlassian's 65 000 points an hour, shared by every customer
— warns before the provider starts refusing everyone.
"""

from typing import Final

from gorbusha.core.observability.objectives import InvariantMonitor, NeverIncreases
from gorbusha.features.connectors.infrastructure.metrics import (
    CLIENT_MISCONFIGURED,
    QUOTA_NEAR,
    REFRESH_LOST,
)

MONITORS: Final = (
    InvariantMonitor(
        name="connector_refresh_lost",
        invariant="ADR 0075",
        summary="Новый токен подключения потерян",
        explanation=(
            "Провайдер выдал новый refresh-токен, а записать его в базу не удалось. У таких "
            "провайдеров старый токен уже не работает, поэтому подключение сломается при "
            "следующем вызове, и человеку придётся подключить сервис заново."
        ),
        condition=NeverIncreases(REFRESH_LOST),
    ),
    InvariantMonitor(
        name="connector_client_misconfigured",
        invariant="ADR 0075",
        summary="Провайдер отверг приложение Gorbusha",
        explanation=(
            "Провайдер ответил, что не знает приложение OAuth Gorbusha или его секрет. Каждое "
            "подключение к этому провайдеру перестанет работать при следующем обновлении "
            "токена. Чаще всего истёк секрет приложения, например в Microsoft Entra."
        ),
        condition=NeverIncreases(CLIENT_MISCONFIGURED),
    ),
    InvariantMonitor(
        name="connector_quota_near",
        invariant="ADR 0075",
        summary="Квота приложения у провайдера почти исчерпана",
        explanation=(
            "Провайдер ответил, что приложение Gorbusha израсходовало больше 80% своей квоты: "
            "у Atlassian это 65 000 очков в час на всех клиентов сразу. Когда квота кончится, "
            "провайдер начнёт отказывать всем подключениям, а не одному человеку."
        ),
        condition=NeverIncreases(QUOTA_NEAR),
    ),
)
