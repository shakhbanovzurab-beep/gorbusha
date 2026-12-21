"""What invoices hold of a person: links that expire on their own within three days."""

from typing import Final

from gorbusha.core.account_data.spec import AccountDataSpec, TableCoverage, Treatment

ACCOUNT_DATA: Final = AccountDataSpec(
    owner="invoices",
    tables=(TableCoverage("invoice_links", Treatment.EXPIRES),),
)
