# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""The sealed test's images on the whole chip, judged by the same benches.

    python3 test/sealed/whole_chip.py                                 # the RTL, loaded and read through its pins
    python3 test/sealed/whole_chip.py --models DIR --netlist FILE     # and the same pins on an IHP netlist

run.py judges on the golden model. Here the benches are the same files, and only the thing they judge changes: src/ in
Verilator, reset and loaded over the nibble link, with commands and replies going through ui_in and uo_out while the
protocol runs. With --netlist, every pin of those runs is replayed on the netlist and every output must match on every
clock (test/learn/check_gates.py says where the files come from). Functional models only: no wire delays."""

import argparse
import ctypes as C
import hashlib
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
os.environ["PROTEUS_REPO"] = str(ROOT)
sys.path[:0] = [str(HERE), str(ROOT), str(ROOT / "test" / "learn")]

from bakeoff.harness.sim import Sim  # noqa: E402
from learn.lab.board import OPTIONS, SOURCES  # noqa: E402
from sealed import can, jtag, swd  # noqa: E402

BENCHES = {bench.name: (module, bench) for module in (can, jtag, swd) for bench in module.BENCHES}
ROOM, HAS_BYTE, RUNNING, OVERFLOW = 0x10, 0x20, 0x40, 0x80
DATA, STATUS, LOADER = 0, 1, 2  # ports of the host link
PACE = 16  # clocks between two bytes on one channel, as the sheet has it


def build(out):
    sources = [ROOT / name for name in SOURCES] + sorted((ROOT / "test/ihp_sram").glob("*.v")) + [HERE / "chip.cpp"]
    subprocess.run(["verilator", *(o for o in OPTIONS if o != "--savable"), "-j", "2", "--Mdir", str(out / "obj"), "-o",
                    str(out / "chip.so"), *map(str, sources)], check=True, stdout=subprocess.DEVNULL)
    return out / "chip.so"


class Chip:
    """What Sim expects of a chip, up to the end of loading. PinSim does the rest."""

    def __init__(self, library, seed):
        self.lib = C.CDLL(str(library))
        self.lib.chip_new.restype = C.c_void_p
        self.lib.chip_said.restype = C.c_size_t
        self.h = C.c_void_p(self.lib.chip_new(seed))
        self.pull, self.ui, self.pads = 0xFF, 0, 0

    def clock(self, uio, rst_n=1):
        self.pads = self.lib.chip_clock(self.h, rst_n, self.ui, uio)

    def status(self):
        return self.pads & 0xFF

    def reset(self):
        for _ in range(10):
            self.clock(self.pull, 0)

    def load(self, image):
        """The clock after the last strobe is the bench's first, so that it misses nothing the program does."""
        self.ui = LOADER << 4
        for _ in range(5):
            self.clock(self.pull)
        left = 2 * len(image)
        for byte in image:
            while not self.status() & ROOM:
                self.clock(self.pull)
            for nibble in (byte & 15, byte >> 4):
                self.ui = self.ui & 0xF0 | nibble
                self.clock(self.pull)
                self.ui ^= 0x40
                left -= 1
                for _ in range(4 if left else 0):
                    self.clock(self.pull)

    def said(self):
        at = C.POINTER(C.c_uint8)()
        size = self.lib.chip_said(self.h, C.byref(at))
        return C.string_at(at, size)


class PinSim(Sim):
    """The harness's pins and bench drivers round the real chip, whose synchronisers and pad registers are its own."""

    def __init__(self, chip, image, pull=0xFF):
        chip.pull = pull
        super().__init__(chip, image, pull)
        self._pads()
        self.link = self._link()

    def _pads(self):
        self._oe = self.chip.pads >> 16 & 0xFF
        self._out = self.chip.pads >> 8 & 0xFF & self._oe

    def tick(self):
        next(self.link)
        line = self.peek()
        clash = self._oe & self._bench_mask & (self._out ^ self._bench_val)
        self.contention += bin(clash).count("1")
        self.chip_drove_high |= self._out
        self.wave.append(line)
        self.oe_wave.append(self._oe)
        self.chip.clock(line)
        self._pads()
        self.cycle += 1
        return line

    def _link(self):
        """The host, one step a clock: waits for RUNNING, then moves bytes on both ports in turn."""
        chip = self.chip

        def wait(clocks):
            for _ in range(clocks):
                yield

        for _ in range(2000):
            if chip.status() & RUNNING:
                break
            yield
        else:
            raise RuntimeError("the program does not run")
        moved = {}

        def due(channel):
            if self.cycle - moved.get(channel, -PACE) < PACE:
                return False
            moved[channel] = self.cycle
            return True

        while True:
            for port, inward in ((DATA, 1), (STATUS, 2)):
                chip.ui = chip.ui & 0xCF | port << 4
                yield from wait(4)
                if chip.status() & OVERFLOW:
                    raise RuntimeError("OVERFLOW")
                if port == DATA and self.to_chip[0] and chip.status() & ROOM and due(0):
                    byte = self.to_chip[0].popleft()
                    for nibble in (byte & 15, byte >> 4):
                        chip.ui = chip.ui & 0xF0 | nibble
                        yield
                        chip.ui ^= 0x40
                        yield from wait(4)
                if chip.status() & HAS_BYTE and due(inward):
                    low = chip.status() & 15
                    chip.ui ^= 0x80
                    yield from wait(4)
                    byte = low | (chip.status() & 15) << 4
                    chip.ui ^= 0x80
                    yield from wait(4)
                    self.from_chip[inward].append(byte)


def judged(task):
    """One image under its bench on the RTL: (name, passed, detail, clocks watched, every pin on every clock of each run)."""
    name, images, library = task
    module, bench = BENCHES[name]
    chips = []

    def make():
        chips.append(Chip(library, len(chips) + 1))
        return chips[-1]

    module.Sim = PinSim
    result = bench.run(make, (Path(images) / (name + ".bin")).read_bytes())
    return name, result.passed, result.detail, result.cycles, [chip.said() for chip in chips]


def replayed(task):
    from check_gates import replay
    name, pins, models, netlist = task
    return (name,) + replay(pins, models, netlist)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", type=Path, default=HERE / "images")
    parser.add_argument("--models", type=Path)
    parser.add_argument("--netlist", type=Path)
    parser.add_argument("--jobs", type=int, default=3)
    asked = parser.parse_args()
    if bool(asked.models) != bool(asked.netlist):
        parser.error("--models and --netlist go together")
    with tempfile.TemporaryDirectory(prefix="sealed-") as work, ProcessPoolExecutor(asked.jobs) as pool:
        library = build(Path(work))
        rows = list(pool.map(judged, [(name, str(asked.images), str(library)) for name in BENCHES]))
        for name, passed, detail, clocks, runs in rows:
            print("%-22s %-5s %d runs, %7d clocks  %s" % (name, "pass" if passed else "FAIL", len(runs), clocks, detail))
        good = sum(row[1] for row in rows)
        print("RTL through the pins: %d of %d scenarios pass, %d runs, %d clocks" % (
            good, len(rows), sum(len(row[4]) for row in rows), sum(row[3] for row in rows)), flush=True)
        if good < len(rows) or not asked.netlist:
            return 0 if good == len(rows) else 1
        from check_gates import CELL_MODELS
        models, netlist = asked.models.resolve(), asked.netlist.resolve()
        for name, digest in CELL_MODELS.items():
            if hashlib.sha256((models / name).read_bytes()).hexdigest() != digest:
                raise SystemExit("%s is not the recorded IHP model" % name)
        print("netlist SHA-256 %s" % hashlib.sha256(netlist.read_bytes()).hexdigest(), flush=True)
        spoiled = bytearray(rows[0][4][0][:6 * 20000])  # one output inverted while the chip drives it
        at = max(i for i in range(0, len(spoiled), 6) if spoiled[i + 5] & 1)
        spoiled[at + 4] ^= 1
        tasks = [("one inverted output", bytes(spoiled), models, netlist)]
        # Each run is a chip of its own from power-up, so each is replayed on its own.
        tasks += sorted(((row[0], pins, models, netlist) for row in rows for pins in row[4]), key=lambda t: -len(t[1]))
        equal, bad = {}, 0
        for name, clocks, fault in pool.map(replayed, tasks):
            if name == "one inverted output":
                bad += clocks is not None
                print("%s: %s" % (name, "NOT noticed" if clocks is not None else "noticed"), flush=True)
            elif clocks is None:
                bad += 1
                print("%s: %s" % (name, fault), flush=True)
            else:
                equal.setdefault(name, []).append(clocks)
        for name in BENCHES:
            print("%-22s %d runs, %d clocks equal on every output" % (
                name, len(equal.get(name, [])), sum(equal.get(name, []))))
        whole = sum(map(sum, equal.values()))
        print("%s %d clocks" % ("FAIL" if bad else "PASS", whole))
        return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
