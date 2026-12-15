"""The account's contacts come from the people it wrote with (ADR 0100)."""

from redis.asyncio import Redis

from gorbusha.features.mail.application.contacts import ContactOrder, MailContacts
from tests.features.mail.test_reads import mirrored
from tests.harness.database_access import DatabaseAccess


async def test_contacts_are_the_correspondents_without_the_account_itself(
    db: DatabaseAccess, valkey: Redis
) -> None:
    org_id, _ = await mirrored(db, valkey)
    contacts = MailContacts(db.transactions)

    recent = await contacts.contacts(org_id, "", ContactOrder.RECENT)
    by_name = await contacts.contacts(org_id, "", ContactOrder.NAME)
    found = await contacts.contacts(org_id, "АНН", ContactOrder.RECENT)
    literal = await contacts.contacts(org_id, "%", ContactOrder.RECENT)

    assert [(item.address, item.messages) for item in recent] == [
        ("news@shop.example", 1),
        ("anna@example.com", 3),
    ]
    assert recent[1].name == "Анна"
    assert [item.address for item in by_name] == ["news@shop.example", "anna@example.com"]
    assert [item.address for item in found] == ["anna@example.com"]
    assert literal == ()
