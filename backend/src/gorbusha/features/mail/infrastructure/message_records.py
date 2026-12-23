"""Mail folders, messages and attachments of an account's mailbox (G8.12)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

ROLES = "'inbox', 'sent', 'drafts', 'trash', 'spam', 'archive', 'other'"
FOLDER_ICONS = (
    "'folder', 'briefcase', 'star', 'heart', 'flag', 'bookmark', 'receipt', 'truck',"
    " 'package', 'users', 'tag', 'archive'"
)
COLORS = "'gray', 'red', 'orange', 'yellow', 'green', 'teal', 'blue', 'violet', 'pink'"
# Поисковый вектор без языка (`simple`): поиск одинаков на всех 16 языках платформы.
SEARCH = (
    "to_tsvector('simple'::regconfig, ((((((COALESCE(subject, ''::text) || ' '::text) "
    "|| COALESCE(from_name, ''::text)) || ' '::text) || COALESCE(from_address, ''::text)) "
    "|| ' '::text) || \"left\"(COALESCE(body_text, ''::text), 200000)))"
)


class Folder(ModelBase):
    """A folder of the account's mailbox, with its IMAP cursor."""

    __tablename__ = "mail_folders"
    __table_args__ = (
        CheckConstraint(f"role IN ({ROLES})", name="role_known"),
        CheckConstraint("length(name) BETWEEN 1 AND 200", name="name_length"),
        CheckConstraint(f"icon IN ({FOLDER_ICONS})", name="icon_known"),
        CheckConstraint(f"color IN ({COLORS})", name="color_known"),
        CheckConstraint("length(separator) BETWEEN 1 AND 4", name="separator_short"),
        UniqueConstraint("org_id", "name", name="uq_mail_folders_org_name"),
        UniqueConstraint("org_id", "remote_name", name="uq_mail_folders_org_remote"),
        Index("ix_mail_folders_org_role", "org_id", "role"),
        Index("ix_mail_folders_parent_id", "parent_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text)
    # Имя папки на сервере IMAP (modified UTF-7); `name` — то же имя, прочитанное человеком.
    remote_name: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, server_default="other")
    # `name` — полный путь; вложенность — по родителю и разделителю сервера.
    # Иконка и цвет хранятся только на платформе.
    parent_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("mail_folders.id", ondelete="SET NULL")
    )
    separator: Mapped[str] = mapped_column(Text, server_default="/")
    icon: Mapped[str] = mapped_column(Text, server_default="folder")
    color: Mapped[str] = mapped_column(Text, server_default="gray")
    uid_validity: Mapped[int | None] = mapped_column(BigInteger)
    uid_next: Mapped[int | None] = mapped_column(BigInteger)
    last_uid: Mapped[int] = mapped_column(BigInteger, server_default="0")
    unread: Mapped[int] = mapped_column(Integer, server_default="0")
    total: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(ModelBase):
    """One message of a folder: its headers, flags, text and the HTML as the sender wrote it."""

    __tablename__ = "mail_messages"
    __table_args__ = (
        UniqueConstraint("folder_id", "uid", name="uq_mail_messages_folder_uid"),
        CheckConstraint("uid > 0", name="uid_positive"),
        CheckConstraint("length(from_address) BETWEEN 3 AND 254", name="from_length"),
        CheckConstraint("length(subject) <= 1000", name="subject_length"),
        CheckConstraint("length(snippet) <= 500", name="snippet_length"),
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
        Index("ix_mail_messages_org_folder_time", "org_id", "folder_id", "sent_at"),
        Index("ix_mail_messages_org_thread", "org_id", "thread_key"),
        Index(
            "ix_mail_messages_unread",
            "org_id",
            "seen",
            postgresql_where=text("NOT seen AND NOT deleted"),
        ),
        Index(
            "ix_mail_messages_subject_trgm",
            "subject",
            postgresql_using="gin",
            postgresql_ops={"subject": "gin_trgm_ops"},
        ),
        Index(
            "ix_mail_messages_from_name_trgm",
            "from_name",
            postgresql_using="gin",
            postgresql_ops={"from_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_mail_messages_snippet_trgm",
            "snippet",
            postgresql_using="gin",
            postgresql_ops={"snippet": "gin_trgm_ops"},
        ),
        Index("ix_mail_messages_search", "search", postgresql_using="gin"),
        Index(
            "ix_mail_messages_attachments",
            "org_id",
            "sent_at",
            postgresql_where=text("has_attachments AND NOT deleted"),
        ),
        Index("ix_mail_messages_org_message_id", "org_id", "message_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    folder_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("mail_folders.id", ondelete="CASCADE"))
    uid: Mapped[int] = mapped_column(BigInteger)
    message_id: Mapped[str | None] = mapped_column(Text)
    in_reply_to: Mapped[str | None] = mapped_column(Text)
    # Message-ID цепочки через пробел, как в заголовке References.
    reference_ids: Mapped[str | None] = mapped_column(Text)
    thread_key: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(Text, server_default="")
    from_name: Mapped[str] = mapped_column(Text, server_default="")
    from_address: Mapped[str] = mapped_column(Text)
    to_addresses: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    cc_addresses: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    size_bytes: Mapped[int] = mapped_column(Integer, server_default="0")
    seen: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    starred: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    deleted: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    draft: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    answered: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # Рассылка: List-Unsubscribe, List-Id или Precedence bulk/list.
    bulk: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    has_attachments: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    snippet: Mapped[str] = mapped_column(Text, server_default="")
    body_text: Mapped[str] = mapped_column(Text, server_default="")
    body_html: Mapped[str | None] = mapped_column(Text)
    search: Mapped[str | None] = mapped_column(TSVECTOR, Computed(SEARCH, persisted=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Attachment(ModelBase):
    """A file of a message, kept in the database's object storage."""

    __tablename__ = "mail_attachments"
    __table_args__ = (
        CheckConstraint("length(filename) BETWEEN 1 AND 255", name="filename_length"),
        CheckConstraint("length(content_type) BETWEEN 1 AND 200", name="content_type_length"),
        CheckConstraint("size_bytes >= 0", name="size_non_negative"),
        Index("ix_mail_attachments_org_message", "org_id", "message_id"),
        # Каскад удаляемого письма ищет вложения по нему одному, без организации.
        Index("ix_mail_attachments_message", "message_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("mail_messages.id", ondelete="CASCADE")
    )
    filename: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    object_key: Mapped[str] = mapped_column(Text)
    content_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
