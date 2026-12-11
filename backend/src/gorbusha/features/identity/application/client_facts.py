"""Who sent a request: the facts the sign-in log, the sessions and the captcha record."""

from dataclasses import dataclass
from ipaddress import ip_address


@dataclass(frozen=True, slots=True)
class ClientFacts:
    """Who sent the request, for the sign-in log, the sessions and the captcha."""

    address: str
    user_agent: str | None

    @property
    def ip(self) -> str | None:
        """The address when it is an IP address; None for a client without one."""
        try:
            return str(ip_address(self.address))
        except ValueError:
            return None
