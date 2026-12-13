# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Offline exposure experiment, with no brokerage or live trading connection.

The simulated Qubx gate checks individual buys. The host then compares two
portfolio policies over that same committed tape. Only the host queues orders.
Each settlement replays one order through a separate single-order session.
"""

from typing import Callable, Tuple

from examples.qubx_risk_gate.qubx_gate import OP_NEW_ORDER, OrderFrame, ProteusHardwareGate

from .client import position

Settle = Callable[[int, int], Tuple[bytes, ...]]
CAP = 100


def _gated_buys():
    tape = []
    with ProteusHardwareGate() as gate:
        # IDs are assigned by the host. The gate wire carries symbol, price
        # and quantity, so it cannot identify a later fill by itself.
        for order_id, (qty, audit) in enumerate(((60, 0xA0), (60, 0xA0), (128, 0xE4), (1, 0xE2)), 1):
            if audit == 0xE2:
                gate.set_kill_switch(armed=False)
            order = OrderFrame(OP_NEW_ORDER, 1, 128, qty)
            result = gate.submit(order)
            if (result.audits != [audit] or result.passed != (audit == 0xA0)
                    or result.overflow or result.tx_abort):
                raise ValueError("unexpected gate outcome for order %d: %s" % (order_id, result.verdict))
            tape.append(dict(order_id=order_id, qty=qty, passed=result.passed, audit=result.verdict,
                             request=order.to_bytes().hex(), reply=result.raw_tx.hex()))
    return tape


def _policy(tape, settle, reserve):
    # All requests arrive before the first execution report. A deliberately
    # faulty ledger consults only the already filled position, still zero.
    filled = pending = 0
    accepted, blocked = [], []
    for order_id, qty in tape:
        exposure = filled + (pending if reserve else 0)
        if exposure + qty <= CAP:
            accepted.append((order_id, qty))
            pending += qty
        else:
            blocked.append(order_id)

    settlements = []
    for order_id, qty in accepted:
        frames = settle(order_id, qty)
        if not frames or frames[0] != bytes([3, 0x41, order_id, qty]) or position(frames) != qty:
            raise ValueError("expected a matching fill for order %d" % order_id)
        filled += qty
        settlements.append(dict(order_id=order_id, frames=[event.hex() for event in frames],
                                position_after=filled))
    return dict(accepted=[order_id for order_id, _ in accepted], blocked=blocked,
                pending=pending, position=filled, excess=max(0, filled - CAP), settlements=settlements)


def experiment(settle: Settle) -> dict:
    """Return both host histories. 'pending' is the sum just before settling."""
    gate = _gated_buys()
    orders = [(row["order_id"], row["qty"]) for row in gate if row["passed"]]
    naive = _policy(orders, settle, False)
    reserved = _policy(orders, settle, True)
    summary = ("Two 60-unit buys passed the simulated gate before any fills. With a cap of %d, "
               "the filled-only host finished at %d and the reservation-aware host at %d. "
               "The venue replayed one order at a time." % (CAP, naive["position"], reserved["position"]))
    return dict(summary=summary, cap=CAP, gate=gate, naive=naive, reserved=reserved)
