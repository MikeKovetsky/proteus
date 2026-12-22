# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Shadow mode on a netlist. Each copy of `python3 -m learn shadow` works beside its device on RTL while every
pin of the chip is recorded: the program going in, the bus, the answers on P5 and what the host reads. The same
inputs then go to an IHP netlist, whose outputs must match on every clock.

    python3 test/learn/check_gates.py --models DIR --netlist FILE

DIR holds udp.v and stdcell.v, as in examples/blind_swap/film/README.md. The netlist is test/synth's or the
routed one from a layout artifact. The models have no wire delays, so this checks function and not timing."""

import argparse
import hashlib
import random
import subprocess
import tempfile
from pathlib import Path

from common import ROOT
from examples.blind_swap.film.check_gates import CELL_MODELS
from learn.lab import board, families, jail
from learn.lab import shadow as bench

AFTER = 25  # transactions of the corrected copy, which stays quiet


def recorded(family):
    """[(what the copy did, the pins)] for the first copy, until it is caught, and for the corrected one."""
    table, part = families.device(family, 0), families.part(family, 0)
    seed, seen, out = families.seed(family, 0), [], []
    with board.Board(table.bus, 7) as on:
        for number in range(2):
            on.plug(table)
            result = jail.learn(on, {"bus": table.bus, "seed": seed % 100000 + 1, "shadow": 1, "seen": seen or None})
            on.trace(True)
            coming = bench.traffic(part, random.Random(seed))
            row = bench.beside(on, table, result, coming, enough=1000 if not number else out[0][0]["flagged"] + AFTER)
            on.trace(False)
            if row["faults"] or row["wrong_answers"] or row["flagged"] != row["should_flag"] or \
                    row["outcome"] != (bench.QUIET if number else bench.CAUGHT):
                raise SystemExit("the RTL run did not go as it must: %r" % row)
            out.append((row, on.traced()))
            seen = row["conversations"]
    return out


def replay(pins, models, netlist):
    """How many clocks were equal, or None and what was not."""
    rows = [pins[i:i + 6].hex() for i in range(0, len(pins), 6)]
    with tempfile.TemporaryDirectory(prefix="gates-") as work:
        work = Path(work)
        (work / "pins.hex").write_text("\n".join(rows) + "\n")
        sources = [models / name for name in CELL_MODELS] + sorted((ROOT / "test/ihp_sram").glob("*.v"))
        subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "pins", "-Ppins.CLOCKS=%d" % len(rows),
                        "-o", "pins.vvp", *map(str, sources), str(netlist), str(ROOT / "test/learn/pins.sv")],
                       cwd=work, check=True)
        run = subprocess.run(["vvp", "pins.vvp"], cwd=work, stdout=subprocess.PIPE, universal_newlines=True)
    if run.returncode or "PASS" not in run.stdout:
        return None, run.stdout.strip()[-400:]
    return int(run.stdout.split("PASS")[1].split()[0]), ""


def spoiled(pins):
    """The same recording with the last answer on P5 inverted, which the comparison must notice."""
    pins = bytearray(pins)
    last = max(at for at in range(0, len(pins), 6) if pins[at + 5] & bench.ONLY)
    pins[last + 4] ^= bench.ONLY
    return bytes(pins)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--netlist", type=Path, required=True)
    asked = parser.parse_args()
    models, netlist = asked.models.resolve(), asked.netlist.resolve()
    for name, digest in CELL_MODELS.items():
        if hashlib.sha256((models / name).read_bytes()).hexdigest() != digest:
            raise SystemExit("%s is not the recorded IHP model" % name)
    print("netlist SHA-256 %s" % hashlib.sha256(netlist.read_bytes()).hexdigest(), flush=True)
    whole = 0
    for family in ("spi untraced", "i2c untraced"):
        for number, (row, pins) in enumerate(recorded(family), 1):
            clocks, fault = replay(pins, models, netlist)
            if clocks is None:
                raise SystemExit("the netlist differs from the RTL:\n" + fault)
            if not whole:
                if replay(spoiled(pins), models, netlist)[0] is not None:
                    raise SystemExit("one inverted answer was not noticed")
                print("one inverted answer on P5 is noticed", flush=True)
            whole += clocks
            print("%s, copy %d: %s, %d transactions, %d clocks equal on every output" % (
                family, number, "caught in transaction %d" % row["flagged"] if row["flagged"] else "quiet",
                row["transactions"], clocks), flush=True)
    print("PASS %d clocks" % whole)


if __name__ == "__main__":
    main()
