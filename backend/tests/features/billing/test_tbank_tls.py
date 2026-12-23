"""The Ministry's authority vouches for T-Bank's API and for no other server."""

import ssl

from gorbusha.features.billing.infrastructure.tbank_tls import tbank_tls
from gorbusha.features.mail.infrastructure.tls import mail_tls


def authorities(context: ssl.SSLContext) -> str:
    """The names of the authorities the context trusts, as one text."""
    return "\n".join(str(certificate["subject"]) for certificate in context.get_ca_certs())


def test_only_the_acquirer_is_checked_against_the_russian_authority() -> None:
    acquirer = tbank_tls()

    assert "Russian Trusted Root CA" in authorities(acquirer)
    assert "Russian Trusted Sub CA" in authorities(acquirer)
    assert acquirer.verify_mode is ssl.CERT_REQUIRED
    assert acquirer.check_hostname is True
    assert "Russian Trusted" not in authorities(mail_tls())
