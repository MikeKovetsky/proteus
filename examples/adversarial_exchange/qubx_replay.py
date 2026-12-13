# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Optional offline replay through Qubx 5.9.0's SimulatedAccountManager.

One synthetic, unit-priced stock in a fresh account per session. The lab
wire carries no prices, timestamps or trade IDs. Map (order, sequence) to
a stable trade ID and event time, including when the venue repeats a fill.
"""

from importlib.metadata import version
from types import SimpleNamespace
from typing import Iterable

import numpy as np
from qubx.core.account_manager.manager import SimulatedAccountManager
from qubx.core.basics import Deal, Instrument, MarketType, Order, OrderSide, OrderStatus, OrderType
from qubx.core.events import (
    OrderAcceptedEvent, OrderCanceledEvent, OrderCancelRejectedEvent, OrderFilledEvent,
    OrderRejectedEvent,
)

from .client import ACCEPT, CANCELED, FILL, REJECT, TOO_LATE, checked_frames

VERSION = version("qubx")
START = np.datetime64("2026-01-01", "ns")


def _event(stock, frame):
    seq, kind, order_id, amount = frame
    venue_id = f"v{order_id}"
    when = START + np.timedelta64(seq, "us")
    fields = dict(instrument=stock, client_order_id=f"c{order_id}", last_update_time=when)
    if kind == REJECT:
        return OrderRejectedEvent(**fields, reason="Rejected by venue")
    fields["venue_order_id"] = venue_id
    if kind == ACCEPT:
        return OrderAcceptedEvent(**fields, accepted_at=when)
    if kind == FILL:
        deal = Deal(trade_id=f"{venue_id}:{seq}", order_id=venue_id, time=when, amount=float(amount),
                    price=1.0, aggressive=False, fee_amount=0.0, fee_currency="USD")
        return OrderFilledEvent(**fields, fill=deal)
    if kind == CANCELED:
        return OrderCanceledEvent(**fields)
    if kind == TOO_LATE:
        return OrderCancelRejectedEvent(**fields, reason="Already filled")
    raise ValueError("unknown venue event")


def check(frames: Iterable[bytes]) -> dict:
    """Return Qubx's own position, order states and per-event reducer outcomes.

    The wire validator retains every frame. An ignored event is one for
    which Qubx returned an empty ApplyResult. No connectors are attached.
    """
    session = tuple(checked_frames(frames))
    _, _, order_id, qty = session[0]
    stock = Instrument(symbol="LAB", market_type=MarketType.STOCK, exchange="PROTEUS",
                       base="LAB", quote="USD", settle="USD", exchange_symbol="LAB",
                       tick_size=0.01, lot_size=1.0, min_size=1.0)
    now = START
    manager = SimulatedAccountManager(connectors={stock.exchange: None},
                                      base_currencies={stock.exchange: "USD"},
                                      time=SimpleNamespace(time=lambda: now))
    cid = f"c{order_id}"
    # A rejection carries zero and never opens a live order.
    manager.add_order(Order(client_order_id=cid, type=OrderType.LIMIT, instrument=stock,
                            quantity=float(qty), side=OrderSide.BUY, time_in_force="GTC",
                            status=OrderStatus.SUBMITTED, price=1.0, submitted_at=now))
    events, statuses, ignored = [], [], []
    deals = 0
    for tick, frame in enumerate(session, start=3):
        # Receipt time advances even for a replay with an older event time.
        now = START + np.timedelta64(tick, "us")
        event = _event(stock, frame)
        result = manager.apply(event)
        events.append(type(event).__name__)
        statuses.append(manager.get_order(cid, stock.exchange).status.value)
        ignored.append(result.is_empty())
        deals += int(result.deal is not None)
        if frame[1] == ACCEPT:
            # The local gateway sends its cancel before receiving sequence 4.
            manager.transition_order(stock.exchange, cid, OrderStatus.PENDING_CANCEL)
            if manager.get_order(cid, stock.exchange).status != OrderStatus.PENDING_CANCEL:
                raise ValueError("Qubx did not register the pending cancellation")

    shares = float(manager.get_position(stock).quantity)
    if not shares.is_integer():
        raise ValueError("Qubx returned a fractional or nonfinite share count")
    return dict(position=int(shares), status=statuses[-1], version=VERSION, deals=deals,
                events=events, statuses=statuses, ignored=ignored)
