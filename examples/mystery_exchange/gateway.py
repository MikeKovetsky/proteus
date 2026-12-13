# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Two resting 100-share buys. The only venue input to search is its learned table."""

from itertools import product

FAULTS = {
    "global_revision": "Deduplicates across orders using only the revision.",
    "duplicate": "Books a replayed execution again.",
    "first_fill": "Treats the first partial fill as the entire execution.",
    "same_quantity": "Mistakes equal-sized fills on the same order for replays.",
}
# Prefer simultaneous edges within a given witness length. Both strict
# orderings are still tried. Action 6 asks the chip to retransmit one byte.
ACTIONS = (1, 4, 0, 2, 3, 5, 6)
SHORT_LIMIT = 3


def decode(event):
    """Decode one byte and reject fields impossible even without prior events."""
    if type(event) is not int or not 0 <= event <= 255:
        raise ValueError("expected a single event byte")
    order = (event >> 7) + 1
    revision = (event >> 5) & 3
    cancel = bool(event & 16)
    lots = event & 15
    if revision == 0:
        valid = not cancel and lots == 0
        kind = "closed"
    elif cancel:
        # A cancellation retires all remaining lots, with one or more
        # lots per unexecuted clip. The first revision starts with ten.
        valid = lots == 10 if revision == 1 else 4 - revision <= lots <= 11 - revision
        kind = "cancel"
    else:
        # Three positive clips split ten lots, so one clip is at most eight.
        valid = 1 <= lots <= 8
        kind = "fill"
    if not valid:
        raise ValueError("invalid event fields in 0x%02x" % event)
    return dict(order=order, revision=revision, kind=kind, qty=lots * 10)


def checked(events):
    """Validate an arbitrary prefix, yielding (decoded event, replay flag).

    A fresh order progresses independently on each revision. Only the last
    wire byte can be replayed. The replay register holds zero at reset.
    Repeated "closed" bytes cannot distinguish new requests from replays.
    Neither books an execution or generates an account notification.
    """
    revisions = [0, 0]
    remaining = [100, 100]
    previous = 0
    try:
        stream = iter(events)
    except TypeError as exc:
        raise ValueError("expected a stream of event bytes") from exc
    for raw in stream:
        event = decode(raw)
        i = event["order"] - 1
        replay = raw == previous
        previous = raw
        if not replay:
            rev, qty = event["revision"], event["qty"]
            if event["kind"] == "closed":
                if remaining[i]:
                    raise ValueError("unexpected closed response for a live order")
            else:
                if not remaining[i] or rev != revisions[i] + 1:
                    raise ValueError("stale, skipped or conflicting order revision")
                revisions[i] = rev
                remaining[i] -= qty
                if event["kind"] == "cancel" or rev == 3:
                    if remaining[i] != 0:
                        raise ValueError("final quantity does not retire the remainder")
                elif remaining[i] < 10 * (3 - rev):
                    raise ValueError("insufficient quantity for future clips")
        yield event, replay


def _history(trace, client):
    shares = 0
    seen = set()
    for event, replay in trace:
        if event["kind"] == "fill":
            oid, rev, qty = event["order"], event["revision"], event["qty"]
            if client == "correct":
                book = not replay
            elif client == "duplicate":
                book = True
            else:
                key = {"global_revision": rev, "first_fill": oid, "same_quantity": (oid, qty)}[client]
                book = key not in seen
                seen.add(key)
            if book:
                shares += qty
        yield shares


def position(events, client="correct"):
    """Net shares booked, including live partial orders. No card or action input."""
    if client != "correct" and client not in FAULTS:
        raise ValueError("unknown trading client")
    path = list(_history(checked(events), client))
    return path[-1] if path else 0


def _run(rows, actions):
    state = previous = 0
    events = []
    for action in actions:
        if action != 6:
            state, value = rows[state][action]
            if value == previous and value & 0x7f:
                raise ValueError("unsolicited duplicate revision on a new race")
            previous = value
        events.append(previous)
    return events


def find(rows):
    """Breadth-first search of every one-, two- and three-command word.

    This bound is tight for these faults. A fill followed by a replay, a
    fill on each order and two fills on one order are always possible in two
    steps. Any equal-quantity collision occurs within one order's three clips,
    all reachable by three strict matches. Its absence is possible.
    """
    if not isinstance(rows, (list, tuple)) or len(rows) != 16 or any(
            not isinstance(row, (list, tuple)) or len(row) != 6 for row in rows):
        raise ValueError("expected 16 states with six race actions each")
    for index, row in enumerate(rows):
        for action, cell in enumerate(row):
            if not isinstance(cell, (list, tuple)) or len(cell) != 2:
                raise ValueError("expected a state and event byte")
            state, raw = cell
            event = decode(raw)
            if type(state) is not int or not 0 <= state < len(rows):
                raise ValueError("invalid next state")
            if event["order"] != 1 + action // 3:
                raise ValueError("reply names the wrong order")
            if index == 0 and event["kind"] == "closed":
                raise ValueError("both resting orders must start live")
            if ((action % 3 == 0 and event["kind"] == "fill") or
                    (action % 3 == 2 and event["kind"] == "cancel")):
                raise ValueError("strict arrival reversed")
    results = {}
    shorter = 0
    for depth in range(1, SHORT_LIMIT + 1):
        for actions in product(ACTIONS, repeat=depth):
            events = _run(rows, actions)
            trace = tuple(checked(events))
            expected = list(_history(trace, "correct"))
            for name, description in FAULTS.items():
                actual = list(_history(trace, name))
                if actual[-1] != expected[-1] and name not in results:
                    results[name] = dict(actions=list(actions), events=events, description=description,
                                         expected=expected[-1], actual=actual[-1], shorter_checked=shorter,
                                         expected_path=expected, actual_path=actual)
        shorter += len(ACTIONS) ** depth
    return results
