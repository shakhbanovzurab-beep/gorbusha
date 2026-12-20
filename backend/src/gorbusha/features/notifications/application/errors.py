"""Mapping notification rule failures to the API envelope."""

from http import HTTPStatus

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.notifications.domain.errors import NotificationRuleError


def invalid(error: NotificationRuleError) -> AppError:
    """A 422 with the rule's stable code."""
    return AppError(error.code, HTTPStatus.UNPROCESSABLE_CONTENT)
