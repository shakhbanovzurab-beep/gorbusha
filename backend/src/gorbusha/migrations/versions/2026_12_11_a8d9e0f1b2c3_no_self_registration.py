"""Nobody registers on their own: registration, emailed codes and social sign-in go (ADR 0095).

The admin opens every account and hands its password over, so the pending registrations,
the links to social accounts, the password reset links and the check whether a company's INN
is taken have nothing left to serve. The admin's two new actions, opening an account and
assigning a password, join the audit log. The downgrade restores the tables empty.
"""

from alembic import op

from gorbusha.core.db.migration_scope import (
    MigrationScope,
    drop_function,
    grant_to_application,
    open_function,
    revoke_from_application,
)

revision: str = "a8d9e0f1b2c3"
down_revision: str | None = "z7c8d9e0f1a2"
branch_labels: str | None = None
depends_on: str | None = None

TABLES = ("pending_registrations", "user_identities", "password_reset_tokens")
INN_CHECK = "registered_company_inn"
AUDIT_TABLE = "operator_audit_events"
AUDIT_CHECK = "ck_operator_audit_events_action_known"
AUDIT_BEFORE = (
    "'operator_roles_changed', 'account_blocked', 'account_unblocked', 'account_banned', "
    "'account_transfer_requested', 'account_transfer_cancelled', 'files_listed', 'file_restored', "
    "'meetings_listed', 'meeting_restored', 'eval_case_read', 'room_closed', "
    "'room_participant_removed'"
)
AUDIT_AFTER = AUDIT_BEFORE + ", 'account_opened', 'password_assigned'"
# Таблицы, какими их оставила последняя миграция до этой (снимок схемы на её голове).
RESTORED: tuple[str, ...] = (
    """
    CREATE TABLE password_reset_tokens (
        token_hash bytea NOT NULL,
        user_id uuid NOT NULL,
        created_at timestamp with time zone DEFAULT now() NOT NULL,
        expires_at timestamp with time zone NOT NULL,
        used_at timestamp with time zone,
        CONSTRAINT ck_password_reset_tokens_token_hash_length CHECK ((length(token_hash) = 32))
    )
    """,
    """
    CREATE TABLE pending_registrations (
        id uuid NOT NULL,
        email text NOT NULL,
        email_hmac bytea NOT NULL,
        password_hash text NOT NULL,
        full_name text NOT NULL,
        country text NOT NULL,
        language text NOT NULL,
        consent_cross_border boolean NOT NULL,
        consent_marketing boolean NOT NULL,
        consent_ip inet,
        consent_user_agent text,
        code_hash bytea NOT NULL,
        attempts integer DEFAULT 0 NOT NULL,
        resends integer DEFAULT 0 NOT NULL,
        user_id uuid,
        last_sent_at timestamp with time zone NOT NULL,
        expires_at timestamp with time zone NOT NULL,
        created_at timestamp with time zone DEFAULT now() NOT NULL,
        timezone text,
        account_kind text DEFAULT 'supplier'::text NOT NULL,
        inn text DEFAULT ''::text NOT NULL,
        company_name text DEFAULT ''::text NOT NULL,
        legal_name text DEFAULT ''::text NOT NULL,
        kpp text DEFAULT ''::text NOT NULL,
        ogrn text DEFAULT ''::text NOT NULL,
        company_address text DEFAULT ''::text NOT NULL,
        company_city text DEFAULT ''::text NOT NULL,
        company_phone text DEFAULT ''::text NOT NULL,
        CONSTRAINT ck_pending_registrations_attempts_bounded CHECK (((attempts >= 0) AND
            (attempts <= 5))),
        CONSTRAINT ck_pending_registrations_ck_pending_registrations_account_kind CHECK
            ((account_kind = ANY (ARRAY['supplier'::text, 'store'::text]))),
        CONSTRAINT ck_pending_registrations_ck_pending_registrations_compa_5bcf CHECK
            ((length(company_name) <= 60)),
        CONSTRAINT ck_pending_registrations_ck_pending_registrations_inn_length CHECK
            ((length(inn) = ANY (ARRAY[0, 10, 12]))),
        CONSTRAINT ck_pending_registrations_ck_pending_registrations_legal_20ed CHECK
            ((length(legal_name) <= 200)),
        CONSTRAINT ck_pending_registrations_country_code CHECK ((country ~ '^[A-Z]{2}$'::text)),
        CONSTRAINT ck_pending_registrations_email_hmac_length CHECK ((length(email_hmac) = 32)),
        CONSTRAINT ck_pending_registrations_full_name_length CHECK (((length(full_name)
            >= 1) AND (length(full_name) <= 80))),
        CONSTRAINT ck_pending_registrations_language_known CHECK ((language = ANY
            (ARRAY['en'::text, 'fr'::text, 'de'::text, 'ru'::text, 'nl'::text,
            'it'::text, 'es'::text, 'pt-BR'::text, 'ar'::text, 'tr'::text, 'ko'::text,
            'hi'::text, 'vi'::text, 'zh-Hant'::text, 'ja'::text, 'id'::text]))),
        CONSTRAINT ck_pending_registrations_resends_bounded CHECK (((resends >= 0) AND
            (resends <= 3))),
        CONSTRAINT ck_pending_registrations_timezone_length CHECK (((timezone IS NULL)
            OR ((length(timezone) >= 1) AND (length(timezone) <= 64))))
    )
    """,
    """
    CREATE TABLE user_identities (
        id uuid NOT NULL,
        user_id uuid NOT NULL,
        provider text NOT NULL,
        subject text NOT NULL,
        email_verified_by_provider boolean NOT NULL,
        linked_at timestamp with time zone DEFAULT now() NOT NULL,
        last_used_at timestamp with time zone DEFAULT now() NOT NULL,
        CONSTRAINT ck_user_identities_provider_known CHECK ((provider = ANY
            (ARRAY['yandex'::text, 'vk'::text, 'google'::text, 'github'::text]))),
        CONSTRAINT ck_user_identities_subject_length CHECK (((length(subject) >= 1) AND
            (length(subject) <= 256)))
    )
    """,
    """
    ALTER TABLE ONLY password_reset_tokens
        ADD CONSTRAINT pk_password_reset_tokens PRIMARY KEY (token_hash)
    """,
    """
    ALTER TABLE ONLY pending_registrations
        ADD CONSTRAINT pk_pending_registrations PRIMARY KEY (id)
    """,
    """
    ALTER TABLE ONLY user_identities
        ADD CONSTRAINT pk_user_identities PRIMARY KEY (id)
    """,
    """
    CREATE INDEX ix_password_reset_tokens_expires ON password_reset_tokens USING btree (expires_at)
    """,
    """
    CREATE INDEX ix_password_reset_tokens_user ON password_reset_tokens USING btree (user_id)
    """,
    """
    CREATE INDEX ix_pending_registrations_expires ON pending_registrations USING btree (expires_at)
    """,
    """
    CREATE UNIQUE INDEX uq_user_identities_subject ON user_identities USING btree (provider,
        subject)
    """,
    """
    CREATE UNIQUE INDEX uq_user_identities_user ON user_identities USING btree (user_id, provider)
    """,
    """
    ALTER TABLE ONLY password_reset_tokens
        ADD CONSTRAINT fk_password_reset_tokens_user_id_users FOREIGN KEY (user_id)
            REFERENCES users(id) ON DELETE CASCADE
    """,
    """
    ALTER TABLE ONLY user_identities
        ADD CONSTRAINT fk_user_identities_user_id_users FOREIGN KEY (user_id) REFERENCES
            users(id) ON DELETE CASCADE
    """,
)
INN_CHECK_SQL = """
CREATE FUNCTION registered_company_inn(candidate text)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
    SELECT EXISTS (
        SELECT 1 FROM organizations WHERE inn = candidate AND inn <> ''
    )
$$
"""


def upgrade(scope: MigrationScope) -> None:
    """Drop what registration kept and admit the admin's account actions."""
    for table in TABLES:
        revoke_from_application(scope, table)
        op.drop_table(table)
    drop_function(INN_CHECK, ("text",))
    op.drop_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, type_="check")
    op.create_check_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, f"action IN ({AUDIT_AFTER})")


def downgrade(scope: MigrationScope) -> None:
    """Restore the tables empty and the INN check; the new actions' rows go first."""
    op.execute(
        "DELETE FROM operator_audit_events WHERE action IN ('account_opened', 'password_assigned')"
    )
    op.drop_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, type_="check")
    op.create_check_constraint(op.f(AUDIT_CHECK), AUDIT_TABLE, f"action IN ({AUDIT_BEFORE})")
    op.execute(INN_CHECK_SQL)
    open_function(INN_CHECK, ("text",), (scope.application_role,))
    for statement in RESTORED:
        op.execute(statement)
    for table in TABLES:
        grant_to_application(scope, table)
