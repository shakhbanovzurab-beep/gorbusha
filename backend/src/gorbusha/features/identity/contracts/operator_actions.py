"""What the admin's audit log names: the admin's actions on a person's data (nfr-17, ADR 0049)."""

from enum import StrEnum


class OperatorAction(StrEnum):
    """What the admin did; the audit log keeps it for 12 months (nfr-17)."""

    ACCOUNT_BLOCKED = "account_blocked"
    ACCOUNT_UNBLOCKED = "account_unblocked"
    ACCOUNT_TRANSFER_REQUESTED = "account_transfer_requested"
    ACCOUNT_TRANSFER_CANCELLED = "account_transfer_cancelled"
    FILES_LISTED = "files_listed"
    FILE_RESTORED = "file_restored"
    MEETINGS_LISTED = "meetings_listed"
    MEETING_RESTORED = "meeting_restored"
    # Владелец прочёл оценочный случай Leo на хосте (AG-D13): строка называет случай, не его текст.
    EVAL_CASE_READ = "eval_case_read"
    # Администратор закрыл комнату звонка или удалил из неё участника (meetings MR-D10).
    ROOM_CLOSED = "room_closed"
    ROOM_PARTICIPANT_REMOVED = "room_participant_removed"
    # Администратор открыл аккаунт или выдал человеку новый пароль (ADR 0095).
    ACCOUNT_OPENED = "account_opened"
    # Имя действия аудита, не пароль: S105 и B105 срабатывают на слово password.
    PASSWORD_ASSIGNED = "password_assigned"  # noqa: S105  # nosec B105
    # Администратор удалил аккаунт сразу, без окна в 7 дней (ADR 0095).
    ACCOUNT_DELETED = "account_deleted"
    # Leo администратора прочёл переписку аккаунтов или разговоры человека с Leo (ADR 0098
    # LO-D6): строка называет разговор, не его текст.
    CONVERSATION_READ = "conversation_read"
    LEO_THREADS_LISTED = "leo_threads_listed"
    LEO_THREAD_READ = "leo_thread_read"
