"""What a person consents to: the kinds of the consent journal and the text's version."""

from enum import StrEnum
from typing import Final

# Версия текста согласия на обработку данных и на трансграничную передачу (журнал согласий).
CONSENT_VERSION: Final = "2026-10-14"


class ConsentKind(StrEnum):
    """What a person consented to; each change is a row of the consent journal."""

    PERSONAL_DATA = "personal_data"
    CROSS_BORDER = "cross_border"
    MARKETING = "marketing"
    IMPROVE_MODELS = "improve_models"
    SHARE_LOCATION = "share_location"


# Решение владельца 2026-12-21 (ADR 0110): эти согласия действуют, пока человек сам их не выключит.
# Остальные виды без записи в журнале не даны.
GRANTED_UNTIL_REFUSED: Final = frozenset({ConsentKind.IMPROVE_MODELS, ConsentKind.SHARE_LOCATION})
