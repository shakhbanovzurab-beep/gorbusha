"""The order services Leo's order writes share."""

from dataclasses import dataclass

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.drafts import Drafts
from gorbusha.features.orders.application.orders import OrdersView
from gorbusha.features.orders.application.send import DraftSender


@dataclass(frozen=True, slots=True)
class OrderServices:
    """The order services one bound toolset shares."""

    views: OrdersView
    drafts: Drafts
    sender: DraftSender
    transactions: Transactions
    ports: PortDirectory
    items: ActionItems
