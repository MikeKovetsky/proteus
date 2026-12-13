# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Three lab gateways consuming one complete order session on the event wire."""

from typing import Iterable, Iterator

CLIENTS = ("correct", "sequence", "duplicate")
ACCEPT, FILL, CANCELED, TOO_LATE, REJECT = b"AECIJ"


def checked_frames(frames: Iterable[bytes]) -> Iterator[bytes]:
    """Check a complete session, yielding every wire event including replays."""
    try:
        stream = iter(frames)
        first = next(stream, None)
    except TypeError as exc:
        raise ValueError("expected a stream of four-byte events") from exc
    if not isinstance(first, bytes) or len(first) != 4 or first[0] != 3:
        raise ValueError("expected an acceptance or rejection at sequence 3")
    _, kind, order, qty = first
    if kind == REJECT:
        end = object()
        if qty or next(stream, end) is not end:
            raise ValueError("rejection must have zero quantity and end the session")
        yield first
        return
    if kind != ACCEPT or not order or not qty:
        raise ValueError("invalid order acceptance")
    yield first

    state = "live"
    terminal = None
    for frame in stream:
        if not isinstance(frame, bytes) or len(frame) != 4:
            raise ValueError("expected a four-byte event")
        seq, kind, event_order, amount = frame
        if event_order != order:
            raise ValueError("event for a different order")
        if state == "live":
            if seq != 4 or kind not in (FILL, CANCELED) or amount != qty:
                raise ValueError("expected a full fill or cancellation at sequence 4")
            terminal = frame
            state = "await rejection" if kind == FILL else "closed"
        elif state == "await rejection":
            if seq != 5 or kind != TOO_LATE or amount != 0:
                raise ValueError("expected a too-late cancel rejection at sequence 5")
            state = "closed"
        elif state == "closed" and frame == terminal:
            state = "replayed"
        else:
            raise ValueError("unexpected event or conflicting replay after closure")
        yield frame

    if state in ("live", "await rejection"):
        raise ValueError("truncated session while %s" % state)


def position(frames: Iterable[bytes], client: str = "correct") -> int:
    """Return the gateway's position in shares or raise ValueError for an invalid session.

    The gateway has a pending cancellation before it receives event 4. Every
    variant checks the transport. Only the two named fault injections change
    how the gateway books well-formed events.
    """
    if client not in CLIENTS:
        raise ValueError("unknown gateway %r" % (client,))
    shares = 0
    seen = set()
    for seq, kind, order, amount in checked_frames(frames):
        # Fault injection: claim the pending cancel's sequence number as a
        # successful cancel without checking whether the matching engine won.
        if client == "sequence" and seq == 4:
            continue
        # Fault injection: apply the same execution twice on reconnect.
        if kind == FILL and (client == "duplicate" or (order, seq) not in seen):
            seen.add((order, seq))
            shares += amount
    return shares
