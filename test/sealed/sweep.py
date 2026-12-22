# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""More of the same, after the score: the sealed benches with random traffic in place of their fixed runs.

    python3 test/sealed/sweep.py                  # 40 rounds of each scenario on the golden model
    python3 test/sealed/sweep.py --rounds 400 --seed 7

The checks are the sealed ones. Only what the other side does is drawn: frames, bit times within 0.5%, flipped bits,
register lengths, starting states, delays of 0 to 6 cycles, answers, and queued or spaced commands. Written after the
images were handed in and scored, by the agent that ran the test, so it adds coverage and is not part of the score."""

import argparse
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ["PROTEUS_REPO"] = str(ROOT)
sys.path[:0] = [str(HERE), str(ROOT)]

from bakeoff.cand_table.chip import TableChip  # noqa: E402
from sealed import can, jtag, swd  # noqa: E402
from sealed.codec import ACK_FAULT, ACK_OK, ACK_WAIT  # noqa: E402

STATES = ("Test-Logic-Reset", "Run-Test/Idle", "Select-DR-Scan", "Capture-DR", "Shift-DR", "Exit1-DR", "Pause-DR",
          "Exit2-DR", "Update-DR", "Select-IR-Scan", "Capture-IR", "Shift-IR", "Exit1-IR", "Pause-IR", "Exit2-IR",
          "Update-IR")


def word(rng, bits):
    """Often all zeros, all ones or one lone bit, where carries, stuffing and parity go wrong."""
    kind = rng.random()
    if kind < 0.3:
        return rng.choice((0, (1 << bits) - 1, 1, 1 << bits - 1))
    return rng.getrandbits(bits)


def frame(rng):
    n = rng.randint(0, 8)
    return can.Frame(rng.choice((0, can.MAX_ID, rng.randrange(can.MAX_ID + 1))), word(rng, 8 * n).to_bytes(n, "big")
                     if n else b"")


def sent(base):
    class Random(type(base)):
        def __init__(self, rng):
            self.rng = rng

        def frames(self):
            return [frame(self.rng) for _ in range(7)], [frame(self.rng) for _ in range(6)]
    return Random


class Received(can.CanRx):
    def __init__(self, rng):
        self.rng, self.seed = rng, rng.randrange(1 << 30)

    def traffic(self):
        rng, out = self.rng, []
        for run in range(3):
            said = []
            for _ in range(7):
                one = frame(rng)
                flip = rng.randrange(19, 19 + 8 * len(one.data) + 15) if rng.random() < 0.3 else None
                said.append((one, flip, rng.choice((3, 3, 4, 5, 9, 30))))
            out.append(("run %d" % run, can.BIT * rng.uniform(0.995, 1.005), said))
        return out


class Idcode(jtag.JtagIdcode):
    def __init__(self, rng):
        self.runs = tuple(("run %d" % k, word(rng, 32), rng.choice(STATES), rng.randint(0, 6), rng.randint(1, 3),
                           rng.random() < 0.5) for k in range(5))


class Scan(jtag.JtagScan):
    def __init__(self, rng):
        self.rng = rng

    def devices(self):
        rng, out = self.rng, []
        for run in range(4):
            size, length = rng.randint(2, 8), rng.randint(1, 64)
            code = rng.randrange((1 << size) - 1)
            device = jtag.Device(size, 1, word(rng, 32), {"IDCODE": 32, "BYPASS": 1, "USER": length}, {code: "USER"})
            scans = []
            for _ in range(5):
                bits = rng.randint(1, 64)
                scans.append(jtag.Scan(code, bits, word(rng, bits), word(rng, length)) if rng.random() < 0.7 else
                             jtag.Scan((1 << size) - 1, bits, word(rng, bits)))
            out.append(("run %d" % run, device, rng.choice(STATES), rng.randint(0, 6), scans, rng.random() < 0.5))
        return out


def answer(rng, ack=None):
    ack = ack or rng.choice((ACK_OK, ACK_OK, ACK_OK, ACK_WAIT, ACK_FAULT))
    return swd.Answer(ack, word(rng, 32), rng.random() < 0.3) if ack == ACK_OK else swd.Answer(ack)


class Dpidr(swd.SwdDpidr):
    def __init__(self, rng):
        out = []
        for k in range(5):
            there = rng.random() < 0.85
            said = tuple(answer(rng, ACK_OK) for _ in range(rng.randint(1, 3))) if there else (swd.Answer(ACK_OK),)
            out.append(("run %d" % k, said, rng.randint(0, 6), rng.random() < 0.5, there, rng.random() < 0.5))
        self.runs = tuple(out)


def written(base):
    class Random(type(base)):
        def __init__(self, rng):
            self.rng = rng

        def runs(self):
            rng = self.rng
            return [("run %d" % k, rng.randint(0, 6), rng.random() < 0.5,
                     [swd.Write(rng.randrange(2), 4 * rng.randrange(4), word(rng, 32),
                                rng.choice((ACK_OK, ACK_OK, ACK_OK, ACK_WAIT, ACK_FAULT))) for _ in range(6)])
                    for k in range(3)]
    return Random


class Reads(swd.SwdRead):
    def __init__(self, rng):
        self.rng = rng

    def runs(self):
        rng = self.rng
        return [("run %d" % k, rng.randint(0, 6), rng.random() < 0.5,
                 [swd.Read(rng.randrange(2), 4 * rng.randrange(4), answer(rng)) for _ in range(6)]) for k in range(3)]


DRAWN = {"can_tx_hostcrc": sent(can.CanTxHostCrc()), "can_tx": sent(can.CanTx()), "can_rx": Received,
         "jtag_idcode": Idcode, "jtag_scan": Scan, "swd_dpidr": Dpidr,
         "swd_write_hostparity": written(swd.SwdWriteHostParity()), "swd_write": written(swd.SwdWrite()),
         "swd_read": Reads}


def one(task):
    name, seed, images = task
    runs = []

    def chip():
        runs.append(1)
        return TableChip()

    result = DRAWN[name](random.Random("%s %d" % (name, seed))).run(chip, (Path(images) / (name + ".bin")).read_bytes())
    return name, seed, result.passed, result.detail, result.cycles, len(runs)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", type=Path, default=HERE / "images")
    parser.add_argument("--rounds", type=int, default=40)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=3)
    asked = parser.parse_args()
    tasks = [(name, seed, str(asked.images)) for seed in range(asked.seed, asked.seed + asked.rounds) for name in DRAWN]
    count = {name: [0, 0, 0, 0] for name in DRAWN}
    first = {}
    with ProcessPoolExecutor(asked.jobs) as pool:
        for name, seed, passed, detail, cycles, runs in pool.map(one, tasks, chunksize=9):
            for k, more in enumerate((1, passed, runs, cycles)):
                count[name][k] += more
            if not passed:
                first.setdefault(name, "seed %d: %s" % (seed, detail))
    for name, (rounds, passed, runs, cycles) in count.items():
        print("%-22s %d of %d rounds pass, %d runs, %d clocks  %s" % (name, passed, rounds, runs, cycles,
                                                                      first.get(name, "")))
    whole = [sum(row[k] for row in count.values()) for k in range(4)]
    print("%d of %d rounds pass, %d runs, %d clocks" % (whole[1], whole[0], whole[2], whole[3]))
    return 0 if whole[0] == whole[1] else 1


if __name__ == "__main__":
    sys.exit(main())
