"""The error a refused form answers with; the client turns its code into text (ADR 0008)."""

from http import HTTPStatus

from gorbusha.core.kernel.errors import AppError


def invalid(code: str) -> AppError:
    """422 with the rule's code: the form breaks a rule the client can show."""
    return AppError(code, HTTPStatus.UNPROCESSABLE_ENTITY)
