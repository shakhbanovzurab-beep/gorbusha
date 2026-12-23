"""The certificates T-Bank's API is trusted by, and nothing else is.

T-Bank is signed by the Russian Trusted CA of the Ministry of Digital Development, which no
public list includes. In the image's system store it would vouch for every server the process
talks to — mail, webhooks, the model providers; here it vouches only for the acquirer.
"""

import ssl
from importlib.resources import files  # nosemgrep — ниже Python 3.7 код не работает
from typing import Final

PACKAGE: Final = "gorbusha.features.billing.infrastructure"
CERTIFICATES: Final = ("russian_trusted_root_ca.crt", "russian_trusted_sub_ca.crt")


def tbank_tls() -> ssl.SSLContext:
    """The default checks plus the acquirer's own authority."""
    context = ssl.create_default_context()
    for name in CERTIFICATES:
        certificate = files(PACKAGE).joinpath("certificates", name)
        context.load_verify_locations(cadata=certificate.read_text(encoding="ascii"))
    return context
