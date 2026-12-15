# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Why a single autonomous Proteus image cannot cover all of SpanRail 1.

Assume one wire per pad, a fixed image, no assistance after loading, and
a fixed readback level on released Q. Consider a round with no changes
to the host FIFOs. A machine sees only its selected pins and its own
state. Other machines can communicate through the pads, but cannot write
its registers or the running SRAM. Only one machine acts per clock.

First disable both feeds. Reset, append (gap 0, width 1) to A and move
one step one tick after the append. Gate A must go high. Five alternatives
each change just *one* input and must leave A low.

    R    skip the second reset, so feed is still disabled
    S    split the append into two short selections
    C    delay clock 16 by one tick, so travel happens before the append
    D    flip the parity bit, so the append fails
    P    advance travel by one tick, again before the append

All five inputs are therefore indispensable across the chip. One machine
has at most four. With Q pulled low this also rules out multiple machines:
the only reply bit driven in these six cases is 0, so before the first A
rise there is no pad feedback revealing which case was sent. The machine
raising A must make the same decision on a variant changing a wire it
cannot read. A already drives low, so even a toggle has the same effect.

For either pull, another family tests the first Q enable after reset.
STATUS clocks 1, 3 and 5 arrive exactly at their respective deadlines.
Each clock delayed by just one tick, or S asserted one tick earlier,
instead causes timeout and forbids Q driving at all. Before the first Q
enable the three output pads have identical levels. Even hidden data in
the released Q register cannot help: no pin operation depends on that
data to decide output *enable*. The enabling machine must itself see
each distinguishing input tick.

The three critical C ticks are 4241 apart. For three or four machines
these occupy three distinct turns modulo the machine count. A machine
sees at most two phases, its normal inputs and optional B.half. For two
machines both phases of C are required, using B.half and one normal
input. S must then be sampled normally. Shifting the family by one tick
forces the other machine to do the same. That leaves only two input
slots chip-wide for R, D and P. The phase count is independent of the
fixed synchronizer delay. If both samples see the same tick it only
gets harder. test_limits.py enumerates these input-map constraints.

Without a host the two receive FIFOs can only lose bytes, and the two
transmit FIFOs can only gain bytes. Every successful operation consumes
one of at most 16 transfers, even allowing arbitrary preloaded contents.
The protocol's R pin does not reset these FIFOs. If all continuations
pass, at least one consumes a transfer by the argument above. Follow that
one and try again after a protocol reset. By round 17 one must fail.
This fits well inside the trace length limit.

Run 'python3 -m examples.spanrail.limits --out DIR' for the public stimuli.
Supply '--image FILE' for a concrete counterexample on the frozen TableChip
model under these assumptions. Only necessary conditions on the outputs
are checked. This is separate from grading an assisted implementation.
"""
import argparse
from copy import deepcopy
from itertools import chain
from pathlib import Path
from typing import NamedTuple

from bakeoff.cand_table.chip import FIFO_DEPTH, TableChip
from bakeoff.harness.sim import Sim


WIRES = "RSCDP"
CASES = ("rise", *WIRES)
R, S, C, D, P, Q, A, B = (1 << i for i in range(8))
COMMIT = 6560
STEP = COMMIT + 1
ROUND = 7040
SECOND_RESET = 3200
DEADLINES = {f"phase{phase}_{late}": (phase, late)
             for phase in (0, 1) for late in ("ok", "S", "C1", "C3", "C5")}
STATUS = 14658  # tick of the unshifted STATUS commit
LONG_ROUND = 15104


def waveform(case):
    """One legal round, encoded as byte samples with R in bit 0."""
    if case not in CASES and case not in DEADLINES:
        raise ValueError(case)
    samples = bytearray(ROUND if case in CASES else LONG_ROUND)

    def high(pin, start, end):
        for t in range(start, end):
            samples[t] |= pin

    high(R, 0, 160)
    if case in DEADLINES:
        phase, late = DEADLINES[case]
        high(S, 320 + phase - (late == "S"), STATUS + phase + 160)
        tick = 320 + phase
        for i in range(1, 17):
            tick += 4096 if i in (1, 3, 5) else 145 if i in (2, 4) else 160
            # A late edge shortens the high time by one to the legal 72.
            high(C, tick + (late == f"C{i}"), tick + 73)
        return bytes(samples)

    high(S, 320, 3040)
    if case != "R":
        high(R, SECOND_RESET, 3360)
    high(S, 3520, 4960)
    high(S, 5120 if case == "S" else 4960, 6720)
    high(P, COMMIT if case == "P" else STEP, 6672)

    # FEED(0), then APPEND(A, 0). Leave extra room to split the latter.
    for first, word in ((480, 0x4001), (3680, 0x2800 ^ (case == "D"))):
        for i in range(16):
            tick = first + 160 * i
            if first == 3680 and i >= 8:
                tick += 480
            high(C, tick + int(tick == COMMIT and case == "C"), tick + 80)
            if word & (0x8000 >> i):
                high(D, tick - 40, tick + 80)
    return bytes(samples)


def stimulus(sequence):
    """Serialize one or more rounds without reloading the chip between them."""
    rounds = [waveform(case) for case in sequence]
    rows = [f"SR1 IN {sum(map(len, rounds))}"]
    last = None
    for tick, value in enumerate(chain.from_iterable(rounds)):
        if value != last:
            symbols = f"{value:05b}"[::-1]
            rows.append(f"{tick} {symbols}")
            last = value
    return ("\n".join(rows) + "\n").encode("ascii")


def witness_cases():
    """Public examples with 48 ticks of latency, usable for any implementation."""
    for case in CASES:
        rows = [f"SR1 OUT {ROUND}", "0 ZZZZZZ00",
                "2928 ZZZZZ000", "3088 ZZZZZZ00"]  # FEED reply bit 15
        if case != "S":  # Split selections never reach a commit.
            rows.append(f"{COMMIT + 48 + (case == 'C')} ZZZZZ000")
            if case == "rise":
                rows.append(f"{STEP + 48} ZZZZZ010")
            rows.append("6768 ZZZZZZ10" if case == "rise" else "6768 ZZZZZZ00")
        yield "witness_" + case, stimulus((case,)), ("\n".join(rows) + "\n").encode("ascii")


def deadline_cases():
    """Two phases of STATUS with exact and one-tick-late clocks."""
    for case, (phase, late) in DEADLINES.items():
        rows = [f"SR1 OUT {LONG_ROUND}", "0 ZZZZZZ00"]
        if late == "ok":
            rows.extend((f"{STATUS + phase + 48} ZZZZZ000",
                         f"{STATUS + phase + 208} ZZZZZZ00"))
        yield "witness_" + case, stimulus((case,)), ("\n".join(rows) + "\n").encode("ascii")


class _NoHost(Sim):
    def _host(self):
        # Sim normally drains output FIFOs even if the bench sends no bytes.
        pass


def _remaining(sim):
    rx0, tx1, tx2, rx3 = sim.chip.fifo
    return len(rx0) + len(rx3) + 2 * FIFO_DEPTH - len(tx1) - len(tx2)


class Failure(NamedTuple):
    sequence: tuple
    tick: int
    reason: str


def _trial(sim, case):
    raised = False
    deadline = case in DEADLINES
    if deadline:
        phase, late = DEADLINES[case]
        commit = STATUS + phase
    last = None
    for tick, value in enumerate(waveform(case)):
        if value != last:
            for i in range(len(WIRES)):
                sim.set(i, (value >> i) & 1)
            last = value
        pads = sim.tick()
        if tick < (144 if deadline else SECOND_RESET):
            continue
        oe = sim.oe_wave[-1]
        if (oe & ~Q) != (A | B):
            return tick, "inputs must be released and both gates driven"
        if pads & (B | (oe & Q)):
            return tick, "B and any driven reply bit must be low"
        if deadline:
            if pads & A:
                return tick, "STATUS cannot raise A"
            if oe & Q:
                if late != "ok" or not commit + 16 <= tick < commit + 160 + 96:
                    return tick, "unexpected Q enable"
            elif late == "ok" and commit + 96 <= tick < commit + 160 + 16:
                return tick, "STATUS must enable Q"
            continue
        if pads & A:
            if case != "rise" or tick < STEP + 16:
                return tick, "unexpected A rise"
            raised = True
        elif raised or (case == "rise" and tick >= STEP + 96):
            return tick, "A must be high"
    return None


def counterexample(image, warmup=1024, pull_q=1):
    """Branch the frozen model at round boundaries with R,S,C,D,P,Q,A,B on P0..P7.

    Sim supplies the same tick to both sample phases. The input-map argument
    above also covers a fixed one-tick offset and other pad assignments.
    """
    sim = _NoHost(TableChip(), image, pull=A | B | (Q if pull_q else 0))
    for i in range(len(WIRES)):
        sim.set(i, int(i == 0))
    sim.run(warmup)
    path = ()
    for _ in range(_remaining(sim) + 1):
        sim.wave.clear()
        sim.oe_wave.clear()
        progress = None
        for case in (CASES + tuple(DEADLINES) if pull_q else CASES):
            branch = deepcopy(sim)
            failure = _trial(branch, case)
            if failure:
                tick, reason = failure
                return Failure(path + (case,), sim.cycle - warmup + tick, reason)
            if _remaining(branch) < _remaining(sim):
                progress = branch, case
        if not progress:
            raise AssertionError("all cases passed without consuming FIFO capacity")
        sim, case = progress
        path += (case,)
    raise AssertionError("hostless FIFO transfer bound exceeded")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", type=Path, help="single autonomous image to challenge")
    parser.add_argument("--pull-q", type=int, choices=[0, 1], default=1)
    parser.add_argument("--out", type=Path, help="write SpanRail 1 stimulus files")
    args = parser.parse_args()
    traces = {case: (case,) for case in chain(CASES, DEADLINES)}
    print("Six gate witnesses and ten deadline witnesses.")
    if args.image:
        fail = counterexample(args.image.read_bytes(), pull_q=args.pull_q)
        traces["counterexample"] = fail.sequence
        print(f"Counterexample {' '.join(fail.sequence)}, tick {fail.tick}, {fail.reason}")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for name, sequence in traces.items():
            (args.out / f"{name}.stim").write_bytes(stimulus(sequence))


if __name__ == "__main__":
    main()
