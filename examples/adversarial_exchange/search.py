# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Discover a hidden venue's tie rule and replay a minimal failing schedule."""

from typing import Callable, Tuple

from .client import CLIENTS, position

Run = Callable[[int, bool], Tuple[bytes, ...]]


def _trial(run, client, offset, replay):
    """An independent oracle builds complete legal wire traces from the order.

    It uses arrival order for every strict race. Only at the exact tie are
    both outcomes possible. The venue's chosen profile is never supplied.
    """
    frames = run(offset, replay)
    if not isinstance(frames, (tuple, list)) or not frames or any(
            not isinstance(f, bytes) or len(f) != 4 for f in frames):
        raise ValueError("expected a nonempty sequence of four-byte frames")
    frames = tuple(frames)
    accepted = frames[0]
    order, qty = accepted[2:]
    if accepted[:2] != b"\x03A" or not order or not qty:
        raise ValueError("search requires an accepted order with nonzero ID and quantity")

    fill = b"\x04E" + accepted[2:]
    cancel = b"\x04C" + accepted[2:]
    too_late = b"\x05I" + bytes([order, 0])
    filled = (accepted, fill, too_late) + ((fill,) if replay else ())
    canceled = (accepted, cancel) + ((cancel,) if replay else ())
    if frames == filled and offset >= 0:
        winner, expected = "fill", qty
    elif frames == canceled and offset <= 0:
        winner, expected = "cancel", 0
    else:
        raise ValueError("impossible venue trace at offset %+d, replay=%s: %r" % (offset, replay, frames))
    return dict(offset=offset, replay=replay, winner=winner, expected=expected,
                actual=position(frames, client), frames=[f.hex() for f in frames])


def explore(run: Run, client: str = "sequence", radius: int = 16) -> dict:
    """Probe every (cancel tick minus match tick, replay) pair for one fixed order.

    Minimize over the complete observed grid by distance from the tie, then
    remove replay where possible. Keep only complete, legal sessions. The
    additional witness run checks reproducibility and does not count as a
    distinct trial. All returned evidence is JSON serializable.
    """
    if client not in CLIENTS:
        raise ValueError("unknown gateway %r" % (client,))
    if type(radius) is not int or not 1 <= radius <= 16:
        raise ValueError("radius must be an integer from 1 to 16")
    cases = []
    tie = None
    for offset in range(-radius, radius + 1):
        for replay in (False, True):
            case = _trial(run, client, offset, replay)
            if cases and case["frames"][0] != cases[0]["frames"][0]:
                raise ValueError("order ID or quantity changed during the sweep")
            if offset == 0:
                if tie is not None and case["winner"] != tie:
                    raise ValueError("tie policy changed with replay")
                tie = case["winner"]
            cases.append(case)

    failures = [case for case in cases if case["expected"] != case["actual"]]
    witness = None
    if failures:
        witness = min(failures, key=lambda case: (abs(case["offset"]), case["replay"], case["offset"]))
        repeated = _trial(run, client, witness["offset"], witness["replay"])
        if repeated != witness:
            raise ValueError("the minimized witness did not reproduce exactly")
    return dict(client=client, radius=radius, tie=tie, trials=len(cases), failures=len(failures),
                cases=cases, witness=witness, reproduced=witness is not None)
