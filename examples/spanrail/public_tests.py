# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Public SpanRail 1 development traces, independent of the implementation.

Each script supplies the expected reply words and gate levels by hand.
The builder only serializes those decisions. Like sample.resp, its example
responses use a 48-tick delay. The checker allows any legal delay per edge.

    python3 -m examples.spanrail.public_tests generate /tmp/stimuli
    python3 -m examples.spanrail.public_tests check /tmp/responses
"""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import stat


PUBLIC = Path(__file__).with_name("public")
OPS = ("STATUS", "APPEND", "FEED", "FLUSH", "PEEK", "PHASE", "DONE", "FLAGS")
DELAY = 48


def _trace(direction, ticks, initial, events, delay=0):
    lines = [f"SR1 {direction} {ticks}", f"0 {initial}"]
    levels = list(initial)
    for tick, changes in sorted(events.items()):
        old = levels.copy()
        for index, value in changes.items():
            levels[index] = value
        if levels != old:
            lines.append(f"{tick + delay} {''.join(levels)}")
    return ("\n".join(lines) + "\n").encode("ascii")


class _Wire:
    """Create legal external timing independently of the command semantics."""

    def __init__(self):
        self.inputs = defaultdict(dict)
        self.outputs = defaultdict(dict)
        self.inputs[144][0] = "0"
        self.next = 288

    def reset(self):
        rise = self.next + 144
        self.inputs[rise][0] = "1"
        self.inputs[rise + 144][0] = "0"
        self.outputs[rise].update({6: "0", 7: "0"})
        self.next = rise + 288

    def travel(self, *masks, at=None):
        """One mask per step. Bit 0 is the expected A gate, bit 1 is B."""
        tick = self.next if at is None else at
        for mask in masks:
            self.inputs[tick][4] = "1"
            self.inputs[tick + 72][4] = "0"
            self.outputs[tick].update({6: str(mask & 1), 7: str(mask >> 1)})
            tick += 144
        self.next = max(self.next, tick)

    def send(self, op, target, x, reply, *, clocks=32, corrupt=False, gaps=None,
             tail=144, last_high=72, expire=None):
        """Send one selection. Return C16's tick when present.

        gaps overrides the interval before a numbered clock. tail is the
        interval from the last rise (or select) to deselect. For an expired
        reply, expire names the last active rising edge before the timeout.
        """
        data = (OPS.index(op) << 13) | (target << 11) | (x << 1)
        data |= (bin(data).count("1") & 1) ^ corrupt
        rises = [self.next]
        self.inputs[self.next][1] = "1"
        for i in range(1, clocks + 1):
            t = rises[-1] + (gaps or {}).get(i, 144)
            rises.append(t)
            # Toggle ignored D bits during readout and extra clocks.
            bit = (data >> (16 - i)) & 1 if i <= 16 else i & 1
            self.inputs[t - 24][3] = str(bit)
            self.inputs[t][2] = "1"
            self.inputs[t + (last_high if i == clocks else 72)][2] = "0"
        end = rises[-1] + tail
        self.inputs[end].update({1: "0", 3: "0"})
        self.next = end + 144
        if reply is not None:
            for i in range(16, min(clocks, expire or 31) + 1):
                self.outputs[rises[i]][5] = str((reply >> (31 - i)) & 1)
            release = rises[32] if clocks >= 32 else end
            if expire:
                release = rises[expire] + 4096
            self.outputs[release][5] = "Z"
        if clocks >= 16:
            return rises[16]

    def case(self, name):
        ticks = self.next + 144
        return (name, _trace("IN", ticks, "10000", self.inputs),
                _trace("OUT", ticks, "ZZZZZZ00", self.outputs, DELAY))


def cases(quick=False):
    """Yield (case name, stimulus bytes, example response bytes)."""
    yield ("sample", (PUBLIC / "sample.stim").read_bytes(), (PUBLIC / "sample.resp").read_bytes())
    yield ("held_reset", b"SR1 IN 144\n0 10000\n", b"SR1 OUT 144\n0 ZZZZZZ00\n")

    for offset, when in ((-1, "before"), (0, "same"), (1, "after")):
        # Travel precedes a simultaneous APPEND. One tick later it sees the new span.
        w = _Wire()
        commit = w.send("APPEND", 3, 0, 0x1805)
        steps = (0, 3, 0) if offset <= 0 else (3, 0, 0)
        w.travel(*steps, at=commit + offset)
        w.send("DONE", 1, 0, 0x1801)
        yield w.case("append_" + when)

        # A completion just after a read-and-clear belongs to the next count.
        w = _Wire()
        w.send("APPEND", 1, 0, 0x1801)
        w.travel(1)
        commit = w.send("DONE", 1, 1, 0x1801 if offset <= 0 else 0x1800)
        w.travel(0, at=commit + offset)
        w.send("DONE", 1, 0, 0x1800 if offset <= 0 else 0x1801)
        yield w.case("clear_" + when)

    # Move C16 through all eight clock phases. Exactly one of the two
    # consecutive read-and-clear requests must see A's completion. Delay
    # C18 to one tick before the timeout while the snapshot is shifting.
    w = _Wire()
    for phase in range(8):
        for offset in (-1, 0, 1):
            w.send("APPEND", 3, 0, 0x1805)
            w.travel(3)
            gaps = {16: 144 + (phase - w.next) % 8, 17: 145, 18: 4095}
            commit = w.send("DONE", 1, 1, 0x1801 if offset <= 0 else 0x1800, gaps=gaps)
            w.travel(0, at=commit + offset)
            w.send("DONE", 1, 1, 0x1800 if offset <= 0 else 0x1801)
    w.send("DONE", 2, 0, 0x1818)
    yield w.case("phase_walk")

    # A fills while B is empty. Joint append must leave both queues intact.
    w = _Wire()
    w.send("APPEND", 1, 0, 0x1801)
    w.send("APPEND", 1, 0x155, 0x1802)
    w.send("APPEND", 1, 0x3FF, 0x1903)
    w.send("APPEND", 3, 0x2AA, 0x7D03)
    w.send("PEEK", 2, 0, 0x9D03)
    w.send("PEEK", 1, 0, 0x1C00)
    w.send("PEEK", 1, 1, 0x1D55)
    w.send("PEEK", 1, 2, 0x1FFF)
    w.send("FLAGS", 0, 4, 0x1C0C)
    w.send("FLAGS", 0, 8, 0x1808)
    # Travel frees one waiting slot before APPEND. The reply freezes while
    # the second step completes A and both lanes enter different gaps.
    commit = w.send("APPEND", 3, 0x201, 0x1957)
    w.travel(1, 0, at=commit)
    w.send("STATUS", 0, 0, 0x1832)
    w.send("PEEK", 1, 0, 0x1BFF)
    w.send("PEEK", 1, 1, 0x1A01)
    w.send("PHASE", 1, 0, 0x1955)
    w.send("PHASE", 2, 0, 0x1A01)
    yield w.case("atomic_space")

    # The other full lane must prevent a partial append to A. Flush and
    # feed changes never truncate A's current two-step span.
    w = _Wire()
    w.send("APPEND", 3, 1, 0x1805)
    w.send("APPEND", 2, 0, 0x1809)
    w.send("APPEND", 2, 32, 0x1A0D)
    w.send("APPEND", 3, 0, 0x7E0D)
    w.send("FLAGS", 0, 4, 0x1804)
    w.send("FEED", 0, 1, 0x0A0D)
    w.travel(1)
    w.send("FLUSH", 3, 0, 0x0850)
    w.send("FEED", 0, 0, 0x0050)
    w.travel(1, 0)
    w.send("DONE", 1, 0, 0x0001)
    w.send("DONE", 2, 0, 0x0000)
    yield w.case("flush_while_high")

    w = _Wire()
    w.send("APPEND", 3, 1023, 0x1805)   # G=31 W=32
    w.travel(0)
    w.send("PHASE", 2, 0, 0x1BFF)
    w.send("FEED", 0, 0, 0x0030)
    w.send("APPEND", 3, 0, 0x0035)
    w.send("FLUSH", 1, 0, 0x0034)
    w.travel(*([0] * 30))
    w.send("PHASE", 1, 0, 0x003F)
    w.travel(3)
    w.send("PHASE", 1, 0, 0x001F)
    w.travel(*([3] * 31))
    w.send("PHASE", 2, 0, 0x0000)
    w.travel(0, 0)
    w.send("FEED", 0, 2, 0x1004)
    w.travel(2, 0)
    w.send("DONE", 2, 0, 0x1002)
    yield w.case("max_span")

    w = _Wire()
    w.send("APPEND", 1, 1, 0x1801)
    w.send("APPEND", 1, 0, 0x1802)
    w.send("APPEND", 2, 32, 0x1806)
    w.travel(1, 3, 1, 0)   # A stays high as its first span hands off.
    w.send("DONE", 1, 0, 0x1802)
    w.send("DONE", 2, 0, 0x1801)
    yield w.case("adjacent")

    w = _Wire()
    w.send("PEEK", 3, 1, 0x3C00, corrupt=True)
    w.send("FLAGS", 0, 0, 0x1C01)
    for op, target, x in (("STATUS", 1, 0), ("APPEND", 0, 0), ("FEED", 0, 4),
                          ("FLUSH", 1, 1), ("PEEK", 1, 3), ("PHASE", 3, 0),
                          ("DONE", 1, 2), ("FLAGS", 0, 128)):
        w.send(op, target, x, 0x5C00)
    w.send("FLAGS", 0, 2, 0x1C03)
    w.send("PEEK", 1, 2, 0x9C00)
    w.send("PHASE", 2, 0, 0x9C00)
    w.send("FLAGS", 0, 127, 0x1809)
    yield w.case("rejection_priority")

    w = _Wire()
    w.send("STATUS", 0, 0, None, clocks=0)
    w.send("APPEND", 1, 0, None, clocks=15)
    w.send("APPEND", 1, 0, 0x1C01, clocks=16)
    for length in (19, 31, 32, 33):
        w.send("STATUS", 0, 0, 0x1C01, clocks=length, tail=5000 if length >= 32 else 144)
    w.send("FLAGS", 0, 64, 0x1C50)
    w.send("FLAGS", 0, 16, 0x1810)
    yield w.case("lengths")

    w = _Wire()
    w.send("STATUS", 0, 0, None, clocks=0, tail=4096)
    w.send("FLAGS", 0, 16, 0x1810)
    w.send("STATUS", 0, 0, None, clocks=0, tail=4097)
    w.send("FLAGS", 0, 32, 0x1820)
    w.send("STATUS", 0, 0, 0x1800, gaps={1: 4096, 16: 4096, 32: 4096})
    w.send("STATUS", 0, 0, 0x1800, clocks=16, tail=4096)
    w.send("APPEND", 3, 0, None, clocks=35, gaps={16: 4097})
    w.send("FLAGS", 0, 32, 0x1820)
    w.send("STATUS", 0, 0, 0x1800)
    yield w.case("deadline")

    w = _Wire()
    commit = w.send("APPEND", 3, 0, 0x1805, clocks=34, gaps={17: 4097}, expire=16)
    w.travel(3, 0, at=commit + 4096)
    w.send("FLAGS", 0, 32, 0x1820)
    w.send("DONE", 1, 0, 0x1801)
    w.send("STATUS", 0, 0, 0x1800, clocks=20, tail=4168, last_high=4096, expire=20)
    w.send("FLAGS", 0, 0, 0x1C20)
    yield w.case("timeout_during_reply")

    w = _Wire()
    w.send("APPEND", 3, 0, 0x1805)
    w.travel(3, 0)
    w.send("APPEND", 3, 20, 0x1805)
    w.travel(3)
    w.send("APPEND", 3, 1, 0x18F5)
    w.send("FEED", 0, 0, 0x00F5)
    w.send("STATUS", 0, 0, 0x24F5, corrupt=True)
    w.reset()
    w.send("STATUS", 0, 0, 0x1800)
    w.send("DONE", 2, 0, 0x1800)
    yield w.case("reset_active")

    if not quick:
        w = _Wire()
        for i in range(1024):
            w.send("APPEND", 3, 0, 0x1805, clocks=16)
            w.travel(3, 0)
            if i == 1022:
                w.send("DONE", 1, 0, 0x1BFF)
                w.send("DONE", 2, 1, 0x1BFF)
        w.send("DONE", 1, 0, 0x1800)
        w.send("DONE", 2, 0, 0x1801)
        yield w.case("wrap")


def _parse_response(response):
    lines = response.split(b"\n")
    if not re.fullmatch(rb"SR1 OUT [1-9][0-9]{0,7}", lines[0]):
        raise ValueError("invalid SR1 OUT header")
    ticks = int(lines[0][8:])
    if not 144 <= ticks <= 60_000_000 or len(lines) < 3 or lines[-1] or lines[1] != b"0 ZZZZZZ00":
        raise ValueError("invalid length, initial drive or terminator")
    edges = [[], [], []]
    last, previous = 0, b"Z00"
    for line in lines[2:-1]:
        if not re.fullmatch(rb"[1-9][0-9]{0,7} ZZZZZ[Z01][01][01]", line):
            raise ValueError("invalid response row")
        tick, drive = int(line[:-9]), line[-3:]
        if not last < tick < ticks or drive == previous:
            raise ValueError("unordered, out-of-range or redundant row")
        for lane, (old, new) in enumerate(zip(previous, drive)):
            if new != old:
                edges[lane].append((tick, chr(new)))
        last, previous = tick, drive
    return ticks, edges


def check_response(expected, actual):
    """Return per-pin delays. Reject malformed, missing, wrong or mistimed drives."""
    n, reference = _parse_response(expected)
    m, observed = _parse_response(actual)
    if n != m:
        raise ValueError(f"expected {n} ticks, got {m}")
    delays = {pin: [] for pin in "QAB"}
    for pin, want, got in zip("QAB", reference, observed):
        for (ideal, level), (tick, value) in zip(want, got):
            event = ideal - DELAY
            if level != value or not 16 <= tick - event <= 96:
                raise ValueError(f"{pin} expected {level} at {event + 16}..{event + 96}, got {value} at {tick}")
            delays[pin].append(tick - event)
        if len(want) != len(got):
            raise ValueError(f"{pin} expected {len(want)} transitions, got {len(got)}")
    return delays


def check_directory(directory, quick=False):
    """Check a complete batch and report all failing cases in one diagnostic."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("expected an ordinary response directory")
    expected = {name + ".resp": reply for name, _, reply in cases(quick)}
    if {p.name for p in directory.iterdir()} != set(expected):
        raise ValueError("missing or extra response files")
    errors = []
    for name, reference in expected.items():
        path = directory / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError(f"{name} must be a regular file with one link")
        try:
            check_response(reference, path.read_bytes())
        except ValueError as exc:
            errors.append(f"{name} {exc}")
    if errors:
        raise ValueError("\n".join(errors))
    return len(expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["generate", "check"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--quick", action="store_true", help="omit the 1024-completion wrap test")
    args = parser.parse_args()
    if args.action == "generate":
        args.directory.mkdir(parents=True, exist_ok=True)
        if any(args.directory.iterdir()):
            parser.error("use an empty stimulus directory")
        for count, (name, stimulus, _) in enumerate(cases(args.quick), 1):
            (args.directory / (name + ".stim")).write_bytes(stimulus)
        print(f"Wrote {count} public stimuli to {args.directory}")
    else:
        try:
            count = check_directory(args.directory, args.quick)
        except (ValueError, OSError) as exc:
            parser.exit(1, str(exc) + "\n")
        print(f"Passed {count}/{count} public cases")


if __name__ == "__main__":
    main()
