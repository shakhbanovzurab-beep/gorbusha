"""Mail's own settings: Timeweb Mail and the IMAP/SMTP endpoints (G8.11).

Timeweb's API manages mailboxes; messages are read and sent over IMAP and SMTP. The
provider section is configured by its token and domain together, or not at all: without
them no mailbox is created and the account's mail row says `provider_unavailable`.
"""

from typing import Self

from pydantic import Field, HttpUrl, SecretStr, model_validator

from gorbusha.core.config.sections import SettingsSection


class TimewebMailSettings(SettingsSection):
    """Timeweb's mailbox API and the mail servers the platform connects to."""

    # Токен личного кабинета Timeweb Cloud: только управление ящиками, письма идут по IMAP/SMTP.
    timeweb_token: SecretStr | None = None
    # Домен, на котором создаются ящики аккаунтов: gorbusha.tech.
    timeweb_mail_domain: str | None = None
    # Адрес API из спецификации Timeweb Cloud (servers); на timeweb.cloud живёт сайт, не API.
    timeweb_api_url: HttpUrl = HttpUrl("https://api.timeweb.cloud")
    # Серверы Timeweb Mail; порты проверены на доступность из этой сети.
    timeweb_imap_host: str = "imap.timeweb.ru"
    timeweb_imap_port: int = 993
    timeweb_smtp_host: str = "smtp.timeweb.ru"
    timeweb_smtp_port: int = 465
    # Сколько ящиков один процесс воркеров default держит в IMAP IDLE (ADR 0100): по потоку
    # на ящик; ящики сверх ёмкости берут другие реплики.
    mail_watch_capacity: int = Field(default=300, ge=0, le=2_000)

    @property
    def configured(self) -> bool:
        """Whether a mailbox can be created and its password kept."""
        return self.timeweb_token is not None and self.timeweb_mail_domain is not None

    @model_validator(mode="after")
    def provider_whole(self) -> Self:
        """A token without a domain, or a domain without a token, is a half-configured provider."""
        given = (self.timeweb_token is not None, self.timeweb_mail_domain is not None)
        if any(given) and not all(given):
            message = "TIMEWEB_TOKEN и TIMEWEB_MAIL_DOMAIN задаются вместе"
            raise ValueError(message)
        return self
