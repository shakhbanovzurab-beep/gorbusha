"""The order state machine (G2.1)."""

import pytest

from gorbusha.features.orders.domain.orders import (
    ActorSide,
    OrderStatus,
    allows,
    clamps_quantity,
    next_statuses,
)


def test_the_supplier_moves_the_order_forward_and_may_cancel_before_shipping() -> None:
    assert allows(OrderStatus.SENT, OrderStatus.PROCESSING, ActorSide.SUPPLIER)
    assert allows(OrderStatus.PROCESSING, OrderStatus.PACKED, ActorSide.SUPPLIER)
    assert allows(OrderStatus.PACKED, OrderStatus.SHIPPED, ActorSide.SUPPLIER)
    assert allows(OrderStatus.SHIPPED, OrderStatus.DELIVERED, ActorSide.SUPPLIER)
    assert allows(OrderStatus.PACKED, OrderStatus.CANCELLED, ActorSide.SUPPLIER)
    assert not allows(OrderStatus.SHIPPED, OrderStatus.CANCELLED, ActorSide.SUPPLIER)
    assert not allows(OrderStatus.DELIVERED, OrderStatus.PROCESSING, ActorSide.SUPPLIER)


def test_the_store_receives_a_shipped_order_and_cancels_only_before_shipping() -> None:
    assert allows(OrderStatus.SHIPPED, OrderStatus.DELIVERED, ActorSide.STORE)
    assert allows(OrderStatus.SENT, OrderStatus.CANCELLED, ActorSide.STORE)
    assert not allows(OrderStatus.SHIPPED, OrderStatus.CANCELLED, ActorSide.STORE)
    assert not allows(OrderStatus.SENT, OrderStatus.PROCESSING, ActorSide.STORE)


def test_a_terminal_order_has_no_next_status() -> None:
    assert next_statuses(OrderStatus.DELIVERED, ActorSide.SUPPLIER) == frozenset()
    assert next_statuses(OrderStatus.CANCELLED, ActorSide.STORE) == frozenset()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(0, 1), (-5, 1), (1, 1), (9999, 9999), (10_000, 9999)],
)
def test_quantity_is_clamped(raw: int, expected: int) -> None:
    assert clamps_quantity(raw) == expected
