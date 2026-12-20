"""Rule failures of notifications, as stable codes the HTTP layer maps to 422."""


class NotificationRuleError(ValueError):
    """A notification, subscription or preference value breaks a rule."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
