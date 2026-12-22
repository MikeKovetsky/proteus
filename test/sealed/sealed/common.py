"""What the three bench modules share: the conversation with the host link, and the checks on a clock line."""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from bakeoff.harness.chip import CH_RX, CH_STATUS, CH_TX
from bakeoff.harness.sim import Sim
from bakeoff.harness.stim import Actor, first_difference, first_of, run, run_until

REPLY_LIMIT = 30000  # cycles (500 us) the bench waits for each reply
QUIET = 6000         # cycles (100 us) it goes on watching after the last one

# The serial clock of the JTAG and SWD scenarios, in cycles.
PERIOD_MIN, PERIOD_MAX = 54, 66
HIGH_MIN, HIGH_MAX = 24, 36
LOW_MIN = 24
STABLE = 6  # the chip's data must hold still from this long before a rising edge to this long after it

Command = Tuple[bytes, bytes, bytes]  # what the host writes, what comes back on channel 1, and on channel 2


def converse(sim: Sim, commands: Sequence[Command], one_by_one: bool, *actors: Actor) -> List[str]:
    """Send the commands and wait for each reply, then watch for QUIET cycles more. Return what went wrong.

    `one_by_one` holds each command back until the reply before it is complete. Otherwise all are queued at once.
    """
    problems: List[str] = []
    if not one_by_one:
        for message, _, _ in commands:
            sim.send(CH_TX, message)
    want_rx = want_status = 0
    for index, (message, rx, status) in enumerate(commands):
        if one_by_one:
            sim.send(CH_TX, message)
        want_rx += len(rx)
        want_status += len(status)
        done = run_until(
            sim,
            lambda s: len(s.from_chip[CH_RX]) >= want_rx and len(s.from_chip[CH_STATUS]) >= want_status,
            REPLY_LIMIT,
            *actors
        )
        if not done:
            problems.append(
                "the reply to command %d is not complete after %d cycles (channel 1 has %d of %d bytes, channel 2 %d of %d)"
                % (index, REPLY_LIMIT, len(sim.from_chip[CH_RX]), want_rx, len(sim.from_chip[CH_STATUS]), want_status)
            )
            break
    run(sim, QUIET, *actors)
    return problems


def check_channels(sim: Sim, commands: Sequence[Command]) -> List[str]:
    problems: List[str] = []
    for ch, part in ((CH_RX, 1), (CH_STATUS, 2)):
        want = b"".join(command[part] for command in commands)
        difference = first_difference(want, sim.received(ch), "expected")
        if difference:
            problems.append("channel %d %s" % (ch, difference))
    return problems


def rises(wave: Sequence[int], pin: int) -> List[int]:
    bit = 1 << pin
    return [c for c in range(1, len(wave)) if wave[c] & bit and not wave[c - 1] & bit]


def falls(wave: Sequence[int], pin: int) -> List[int]:
    bit = 1 << pin
    return [c for c in range(1, len(wave)) if wave[c - 1] & bit and not wave[c] & bit]


def check_clock(wave: Sequence[int], pin: int, name: str) -> List[str]:
    """The clock rules of the sheet: high and low times, the shortest period, and the share of nominal ones."""
    up, down = rises(wave, pin), falls(wave, pin)
    if not up:
        return ["%s never rises" % name]
    problems: List[str] = []
    high: List[str] = []
    k = 0
    for rise in up:
        while k < len(down) and down[k] <= rise:
            k += 1
        cut = k == len(down)  # the run ends in this high phase, so only its length so far is known
        width = (len(wave) if cut else down[k]) - rise
        if width > HIGH_MAX or (width < HIGH_MIN and not cut):
            high.append("%s is high for %d cycles from cycle %d (%d to %d allowed)"
                        % (name, width, rise, HIGH_MIN, HIGH_MAX))
    low: List[str] = []
    k = 0
    for fall in down:
        while k < len(up) and up[k] <= fall:
            k += 1
        if k < len(up) and up[k] - fall < LOW_MIN:
            low.append("%s is low for %d cycles from cycle %d (at least %d)" % (name, up[k] - fall, fall, LOW_MIN))
    periods = [b - a for a, b in zip(up, up[1:])]
    short = ["%s rises %d cycles after its last rise, at cycle %d (at least %d)" % (name, p, up[i + 1], PERIOD_MIN)
             for i, p in enumerate(periods) if p < PERIOD_MIN]
    problems += first_of(high) + first_of(low) + first_of(short)
    nominal = sum(1 for p in periods if PERIOD_MIN <= p <= PERIOD_MAX)
    if periods and 4 * nominal < 3 * len(periods):
        problems.append("only %d of %d %s periods are %d to %d cycles long (three quarters must be)"
                        % (nominal, len(periods), name, PERIOD_MIN, PERIOD_MAX))
    return problems


def check_stable(wave: Sequence[int], pin: int, name: str, clock: str, edges: Sequence[int]) -> List[str]:
    """`pin` must hold one level from STABLE cycles before each of `edges` to STABLE cycles after it."""
    bit = 1 << pin
    moved: List[str] = []
    for edge in edges:
        window = [wave[c] & bit for c in range(max(0, edge - STABLE), min(len(wave), edge + STABLE + 1))]
        if any(level != window[0] for level in window):
            moved.append("%s changes within %d cycles of the rising %s edge at cycle %d" % (name, STABLE, clock, edge))
    return first_of(moved)


def check_never_drives(sim: Sim, pin: int, name: str) -> List[str]:
    driven = [c for c, oe in enumerate(sim.oe_wave) if oe & (1 << pin)]
    return ["the chip drives %s at cycle %d, and it is an input" % (name, driven[0])] if driven else []


def finish(problems: Dict[str, List[str]]) -> Tuple[bool, str]:
    """Turn `{run label: problems}` into the pass flag and the detail a Result carries."""
    flat = ["%s: %s" % (label, problem) for label, found in problems.items() for problem in found]
    return not flat, "; ".join(flat[:4])


def bits_needed(n: int) -> int:
    return (n + 7) // 8


def pack_lsb(bits: Sequence[int]) -> bytes:
    """First bit in bit 0 of the first byte. Unused bits at the top of the last byte are 0."""
    padded = list(bits) + [0] * (-len(bits) % 8)
    return bytes(sum(padded[i + k] << k for k in range(8)) for i in range(0, len(padded), 8))


def pack_msb(bits: Sequence[int]) -> bytes:
    """First bit in bit 7 of the first byte. Unused bits at the bottom of the last byte are 0."""
    padded = list(bits) + [0] * (-len(bits) % 8)
    return bytes(sum(padded[i + k] << (7 - k) for k in range(8)) for i in range(0, len(padded), 8))


def contention(sim: Sim) -> List[str]:
    return ["%d pin-cycles of contention" % sim.contention] if sim.contention else []


