"""Conversations, messages, their files, reactions, pins, blocks and read state (G4.1).

A conversation row keeps both accounts: the store in `store_org_id`, the supplier in
`supplier_org_id`, and the names they had when it opened. Every child carries the same
pair, so row-level security admits it to both sides and to nobody else. `last_seq` is the
conversation's gapless counter: a send locks the conversation row, takes the next number
and appends the message in the same transaction.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.crypto.sealed_columns import RowOwner, sealed_column
from gorbusha.core.db.model_base import ModelBase

KINDS = "'direct', 'support'"
MESSAGE_KINDS = "'text', 'image', 'video', 'document', 'audio', 'video_note', 'location', 'call'"
PREVIEW_MAX = 200


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class Conversation(ModelBase):
    """One store-supplier conversation."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(f"kind IN ({KINDS})", name="kind_known"),
        CheckConstraint("length(store_name) BETWEEN 1 AND 120", name="store_name_length"),
        CheckConstraint("length(supplier_name) BETWEEN 1 AND 120", name="supplier_name_length"),
        CheckConstraint("length(store_phone) <= 40", name="store_phone_length"),
        CheckConstraint("length(supplier_phone) <= 40", name="supplier_phone_length"),
        CheckConstraint("last_seq >= 0", name="last_seq_not_negative"),
        CheckConstraint(
            f"last_message_kind IS NULL OR last_message_kind IN ({MESSAGE_KINDS})",
            name="last_kind_known",
        ),
        CheckConstraint(f"length(last_message_text) <= {PREVIEW_MAX}", name="last_text_length"),
        UniqueConstraint("store_org_id", "supplier_org_id", name="uq_conversations_pair"),
        Index("ix_conversations_store", "store_org_id", "last_message_at"),
        Index("ix_conversations_supplier", "supplier_org_id", "last_message_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, server_default="direct")
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    store_name: Mapped[str] = mapped_column(Text)
    store_phone: Mapped[str] = mapped_column(Text, server_default="")
    supplier_name: Mapped[str] = mapped_column(Text)
    supplier_phone: Mapped[str] = mapped_column(Text, server_default="")
    pinned_message_id: Mapped[UUID | None] = mapped_column(Uuid)
    last_seq: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    # Счётчик изменений: новое сообщение, правка, реакция и удаление (ADR 0112).
    revision: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_message_at: Mapped[datetime | None] = moment(nullable=True)
    last_message_kind: Mapped[str | None] = mapped_column(Text)
    last_message_text: Mapped[str] = mapped_column(Text, server_default="")
    # Превью, зашифрованное кольцом Fernet (ADR 0099); тогда last_message_text пуст.
    last_message_sealed: Mapped[bytes | None] = sealed_column(RowOwner(org="store_org_id"))
    last_message_sender_org_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class Message(ModelBase):
    """One message of a conversation."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("seq >= 1", name="seq_positive"),
        CheckConstraint(f"kind IN ({MESSAGE_KINDS})", name="kind_known"),
        CheckConstraint("length(client_id) BETWEEN 1 AND 128", name="client_id_length"),
        CheckConstraint(
            "forwarded_from IS NULL OR length(forwarded_from) <= 120",
            name="forwarded_length",
        ),
        UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
        UniqueConstraint(
            "conversation_id", "sender_user_id", "client_id", name="uq_messages_client"
        ),
        Index("ix_messages_conversation_revision", "conversation_id", "revision"),
        Index("ix_messages_conversation_time", "conversation_id", "created_at"),
        Index("ix_messages_unsealed", "id", postgresql_where=text("sealed_body IS NULL")),
        # Удаляемое сообщение снимает ссылку с ответов на него: без индекса это проход по всей
        # таблице на каждое сообщение, и удаление аккаунта не укладывалось в лимит запроса.
        Index(
            "ix_messages_reply_to", "reply_to_id", postgresql_where=text("reply_to_id IS NOT NULL")
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE")
    )
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    sender_org_id: Mapped[UUID] = mapped_column(Uuid)
    sender_user_id: Mapped[UUID] = mapped_column(Uuid)
    seq: Mapped[int] = mapped_column(Integer)
    # Ревизия беседы, в которой сообщение менялось последний раз; 0 — до ADR 0112.
    revision: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    client_id: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    body: Mapped[dict[str, object]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # Тело, зашифрованное кольцом Fernet (ADR 0099); тогда body — пустой объект.
    sealed_body: Mapped[bytes | None] = sealed_column(RowOwner(org="store_org_id"))
    reply_to_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("messages.id", ondelete="SET NULL")
    )
    forwarded_from: Mapped[str | None] = mapped_column(Text)
    edited_at: Mapped[datetime | None] = moment(nullable=True)
    deleted_at: Mapped[datetime | None] = moment(nullable=True)
    created_at: Mapped[datetime] = moment(default_now=True)


class MessageAttachment(ModelBase):
    """A file of a message, naming the object files holds for it."""

    __tablename__ = "message_attachments"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 500", name="name_length"),
        CheckConstraint("length(content_type) BETWEEN 1 AND 255", name="type_length"),
        CheckConstraint("size_bytes >= 0", name="size_not_negative"),
        CheckConstraint("position BETWEEN 0 AND 9", name="position_range"),
        UniqueConstraint("held_object_id", name="uq_message_attachments_held"),
        Index("ix_message_attachments_message", "message_id", "position"),
        Index("ix_message_attachments_conversation", "conversation_id"),
        Index("ix_message_attachments_user", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    message_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("messages.id", ondelete="CASCADE"))
    conversation_id: Mapped[UUID] = mapped_column(Uuid)
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    held_object_id: Mapped[UUID] = mapped_column(Uuid)
    position: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    name: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    image: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = moment(default_now=True)


class MessageAttachmentRelease(ModelBase):
    """A held object no message names any more, waiting to go back to files."""

    __tablename__ = "message_attachment_releases"
    __table_args__ = (Index("ix_message_attachment_releases_user", "user_id"),)

    held_object_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = moment(default_now=True)


class MessageReaction(ModelBase):
    """One person's emoji on one message; a second choice replaces the first."""

    __tablename__ = "message_reactions"
    __table_args__ = (
        CheckConstraint("length(emoji) BETWEEN 1 AND 32", name="emoji_length"),
        Index("ix_message_reactions_conversation", "conversation_id"),
    )

    message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(Uuid)
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    org_id: Mapped[UUID] = mapped_column(Uuid)
    emoji: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)


class ConversationRead(ModelBase):
    """How far a person has read a conversation."""

    __tablename__ = "conversation_reads"
    __table_args__ = (
        CheckConstraint("last_read_seq >= 0", name="seq_not_negative"),
        Index("ix_conversation_reads_org", "conversation_id", "org_id"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    org_id: Mapped[UUID] = mapped_column(Uuid)
    last_read_seq: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_delivered_seq: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updated_at: Mapped[datetime] = moment(default_now=True)


class ConversationPin(ModelBase):
    """A conversation's place in one account's list: pinned, hidden or neither."""

    __tablename__ = "conversation_pins"
    __table_args__ = (Index("ix_conversation_pins_org", "org_id"),)

    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    pinned: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    hidden: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # Чат скрыт, пока в нём нет сообщений новее этого номера: новое сообщение возвращает его.
    hidden_through_seq: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    updated_at: Mapped[datetime] = moment(default_now=True)


class MessagePin(ModelBase):
    """One message pinned above a conversation; position keeps the order it was added."""

    __tablename__ = "message_pins"
    __table_args__ = (
        CheckConstraint("position >= 0", name="position_not_negative"),
        Index("ix_message_pins_conversation", "conversation_id", "position"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    pinned_by_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    position: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[datetime] = moment(default_now=True)


class ConversationBlock(ModelBase):
    """One account blocked the other in a conversation; either block stops both sides."""

    __tablename__ = "conversation_blocks"

    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = moment(default_now=True)


MESSAGING_MODELS = (
    Conversation,
    Message,
    MessageAttachment,
    MessageAttachmentRelease,
    MessageReaction,
    ConversationRead,
    ConversationPin,
    MessagePin,
    ConversationBlock,
)
