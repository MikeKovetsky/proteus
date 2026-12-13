# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Optional offline adapter for the unmodified Qubx 5.9.0 account manager.

The venue's one-byte fill means the stale cancel lost. Expand that into a
fill and a cancel rejection. This ordering is an adapter choice. On replay
deliver both again with the same timestamps, order IDs and trade IDs, and
do not initiate another cancellation. No connectors or live accounts.
"""

from types import SimpleNamespace

import numpy as np
from qubx.core.account_manager.manager import SimulatedAccountManager
from qubx.core.basics import Deal, Instrument, MarketType, Order, OrderSide, OrderStatus, OrderType
from qubx.core.events import (OrderAcceptedEvent, OrderCanceledEvent, OrderCancelRejectedEvent,
                              OrderFilledEvent, OrderPartiallyFilledEvent)

from ..adversarial_exchange.qubx_replay import START, VERSION
from .gateway import checked


def _notifications(stock, event, when, rejection_earlier):
    oid, rev = event["order"], event["revision"]
    venue_id = "v%d" % oid
    fields = dict(instrument=stock, client_order_id="c%d" % oid, venue_order_id=venue_id)
    if event["kind"] == "cancel":
        return [OrderCanceledEvent(**fields, last_update_time=when)]
    # The adapter uses a synthetic $1 trade, zero fees and separate clocks
    # for logical event time and receipt time. Clip three finishes the buy.
    later = when + np.timedelta64(1, "us")
    fill_at, rejected_at = (later, when) if rejection_earlier else (when, later)
    deal = Deal(trade_id="%s:%d" % (venue_id, rev), order_id=venue_id, time=fill_at,
                amount=float(event["qty"]), price=1.0, aggressive=False, fee_amount=0.0, fee_currency="USD")
    cls = OrderFilledEvent if rev == 3 else OrderPartiallyFilledEvent
    fill = cls(**fields, last_update_time=fill_at, fill=deal)
    reject = OrderCancelRejectedEvent(**fields, last_update_time=rejected_at, reason="Stale cancel")
    return [fill, reject]


def _integer(value):
    if not float(value).is_integer():
        raise ValueError("nonintegral quantity in Qubx account")
    return int(value)


def check(events, *, rejection_first=False, rejection_earlier=False):
    """Vary delivery order (first) independently of synthetic event time (earlier)."""
    events = tuple(events)
    trace = tuple(checked(events))
    stock = Instrument(symbol="LAB", market_type=MarketType.STOCK, exchange="PROTEUS", base="LAB",
                       quote="USD", settle="USD", exchange_symbol="LAB", tick_size=0.01,
                       lot_size=1.0, min_size=1.0)
    now = START
    manager = SimulatedAccountManager(connectors={stock.exchange: None},
                                      base_currencies={stock.exchange: "USD"},
                                      time=SimpleNamespace(time=lambda: now))
    for oid in (1, 2):
        cid = "c%d" % oid
        manager.add_order(Order(client_order_id=cid, type=OrderType.LIMIT, instrument=stock,
                                quantity=100.0, side=OrderSide.BUY, time_in_force="GTC",
                                status=OrderStatus.SUBMITTED, price=1.0, submitted_at=now))
        manager.apply(OrderAcceptedEvent(instrument=stock, client_order_id=cid, venue_order_id="v%d" % oid,
                                         last_update_time=now, accepted_at=now))

    def order(cid):
        return manager.get_order(cid, stock.exchange)

    def position():
        return _integer(manager.get_position(stock).quantity)

    observations, changes = [], []
    deals = 0
    original_time = START
    for i, (event, replay) in enumerate(trace):
        now = START + np.timedelta64(3 * (i + 1), "us")
        cid = "c%d" % event["order"]
        before = order(cid).status.value
        updates = []
        if event["kind"] != "closed":
            if not replay:
                manager.transition_order(stock.exchange, cid, OrderStatus.PENDING_CANCEL)
                if order(cid).status != OrderStatus.PENDING_CANCEL:
                    raise ValueError("Qubx did not register the pending cancel")
                # Both events have occurred by the first delivery. Preserve
                # their timestamps across delivery permutations and resends.
                original_time = now - np.timedelta64(1, "us")
            # Qubx 5.9.0 preserves a pending cancel on a partial fill. A
            # rejection restores the pre-pending lifecycle state. A replay
            # may then advance that state while the deal is deduplicated.
            messages = _notifications(stock, event, original_time, rejection_earlier)
            if rejection_first:
                messages.reverse()
            for message in messages:
                result = manager.apply(message)
                booked = result.deal is not None
                deals += int(booked)
                updates.append(dict(type=type(message).__name__, ignored=result.is_empty(), booked=booked,
                                    event_time_us=int((message.last_update_time - START) / np.timedelta64(1, "us")),
                                    received_us=int((now - START) / np.timedelta64(1, "us")),
                                    status=order(cid).status.value))
                now += np.timedelta64(1, "us")
        after = order(cid).status.value
        if replay and before != after:
            changes.append(i)
        observations.append(dict(event=events[i], order=event["order"], replay=replay, before=before,
                                 after=after, position=position(), booked=any(u["booked"] for u in updates),
                                 updates=updates))
    orders = [order("c1"), order("c2")]
    return dict(version=VERSION, rejection_first=rejection_first, position=position(), deals=deals,
                statuses=[o.status.value for o in orders], filled=[_integer(o.filled_quantity) for o in orders],
                observations=observations, status_changes_on_replay=changes)
