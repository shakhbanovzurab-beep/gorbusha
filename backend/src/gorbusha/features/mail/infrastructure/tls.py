"""TLS to a mail server: its certificate and its name are checked before the password goes out.

`imaplib` and `smtplib` accept any certificate when no context is given, so whoever stands
between Gorbusha and the mail server could read the mailbox's password.
"""

import ssl
from functools import cache


@cache
def mail_tls() -> ssl.SSLContext:
    """The context of every IMAP and SMTP connection; one per process, safe across threads."""
    return ssl.create_default_context()
