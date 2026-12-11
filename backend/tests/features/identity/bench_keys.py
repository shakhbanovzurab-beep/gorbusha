"""The keys and cookie policy every identity bench signs and seals with."""

from pydantic import SecretStr

from gorbusha.features.identity.channels.http.cookies import CookiePolicy
from gorbusha.features.identity.settings import TokenKey

DIRECTORY_KEY = b"directory-key-of-the-tests-32-bytes!"
SIGNING_KEYS = (TokenKey("k1", SecretStr("signing-key-of-the-identity-tests-32b")),)
COOKIES = CookiePolicy(secure=True, domain=None)
