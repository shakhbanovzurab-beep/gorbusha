"""The mail slice's services, built once per process and shared by its channels."""

from dataclasses import dataclass

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.mail.application.changes import MailChanges
from gorbusha.features.mail.application.contacts import MailContacts
from gorbusha.features.mail.application.drafts import MailDrafts
from gorbusha.features.mail.application.leo_assist import LeoAssist
from gorbusha.features.mail.application.leo_reading import LeoReading
from gorbusha.features.mail.application.leo_waiting import LeoWaiting
from gorbusha.features.mail.application.mailbox_access import MailboxGate
from gorbusha.features.mail.application.organizing import MailOrganizing
from gorbusha.features.mail.application.reads import MailReads
from gorbusha.features.mail.application.realtime import MailTopics
from gorbusha.features.mail.application.sending import MailSending
from gorbusha.features.mail.application.sync import MailSync


@dataclass(frozen=True, slots=True)
class MailServices:
    """Everything the mail routes, tasks and Leo's tools call."""

    transactions: Transactions
    ports: PortDirectory
    gate: MailboxGate
    reads: MailReads
    contacts: MailContacts
    changes: MailChanges
    organizing: MailOrganizing
    drafts: MailDrafts
    sending: MailSending
    sync: MailSync
    topics: MailTopics
    reading: LeoReading
    waiting: LeoWaiting
    assist: LeoAssist
