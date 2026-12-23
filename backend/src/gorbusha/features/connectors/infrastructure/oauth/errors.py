"""Why a call to a provider's OAuth endpoints did not succeed."""


class RevocationFailedError(Exception):
    """The provider did not confirm the revocation; the task tries again."""
