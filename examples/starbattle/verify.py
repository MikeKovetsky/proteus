# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Compile the actual chip and compare nine output bits per puzzle edge.

Run from the repository root after sourcing ~/oss-cad-suite/environment.
With --fetch, two third-party Verilog files and the official waveform
are fetched into a temporary directory and hash checked before use.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from bakeoff.cand_table.compiler import compile_text
from .cases import WIN, cases, classify
from .sources import references, require
from .program import REGIONS, program, source

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PERIOD = 600  # 60 MHz / 600 = 100 kHz


def waveform(text):
    """Read this fixture's scalar and vector VCD changes after each rising edge."""
    require(re.search(r"\$timescale\s*1\s*ps", text), "unexpected timescale")
    identifiers, levels, rows, times = {}, {}, [], []
    time = 0

    def sample():
        if levels.get("clk") == "1":
            if times and times[-1] == time:
                return
            times.append(time)
            rows.append(levels.copy())

    header, body = text.split("$enddefinitions", 1)
    for line in header.splitlines():
        line = line.strip()
        if line.startswith("$var "):
            _, _, _, symbol, name, *_ = line.split()
            identifiers[symbol] = name.split("[")[0]
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("#"):
            sample()
            time = int(line[1:])
        elif line and line[0] in "01xXzZ":
            levels[identifiers[line[1:]]] = line[0]
        elif line and line[0] in "bB":
            value, symbol = line[1:].split()
            levels[identifiers[symbol]] = value
    sample()
    require(times == list(range(5000, 3120000, 10000)), "unexpected sampling times")
    examples = []
    for i in range(2):
        part = rows[i*156:(i+1)*156]
        for tick, r in enumerate(part):
            require(int(r["rst_n"]) == (tick >= 3) and int(r["enable"]) == (4 <= tick < 125),
                    "waveform framing differs")
            require(r["enable"] == "1" or r["I"] == "0", "unexpected idle bit")
        board = "".join(r["I"] for r in part if r["enable"] == "1")
        outputs = [(int(r["success"]) << 8) | int(r["O"], 2) for r in part]
        examples.append((board, outputs))
    return examples


def build(work):
    files = [ROOT / "test/lint/waivers.vlt",
             *(ROOT / "src" / f"{name}.v" for name in
               ("project", "proteus_core", "proteus_fifo", "proteus_table", "proteus_trace")),
             *sorted((ROOT / "test/ihp_sram").glob("*.v")), HERE / "bench.cpp"]
    subprocess.run(["verilator", "--cc", "--exe", "--build", "-O3", "--no-timing",
                    "--x-initial", "unique", "-Wno-STMTDLY", "--timescale", "1ns/1ps",
                    "-DFUNCTIONAL", "--top-module", "tt_um_mikekovetsky_proteus",
                    "-CFLAGS", "-std=c++17 -O3", "-MAKEFLAGS", "OPT_FAST=-O3 OPT_SLOW=-O1",
                    "-j", "2", "--Mdir", work / "obj", "-o", "bench", *files],
                   check=True, cwd=work, stdout=subprocess.DEVNULL)


def reconstructed(work):
    subprocess.run(["iverilog", "-g2012", "-s", "reference", "-o", "ref.vvp",
                    HERE / "reference.v", "puzzle.v", "cells.v"], check=True, cwd=work)
    with (work / "ref.txt").open("w") as log:
        subprocess.run(["vvp", "ref.vvp"], check=True, cwd=work, stdout=log)


def simulate(work, image, boards, period=PERIOD):
    (work / "image.bin").write_bytes(image)
    run = subprocess.run([work / "obj/bench", "image.bin", str(period)], check=True,
                         cwd=work, text=True, input=boards, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE)
    rows = [list(map(int, line.split())) for line in run.stdout.splitlines()]
    require(len(rows) == boards.count("\n") and all(len(r) == 156 for r in rows), "truncated capture")
    margin = int(run.stderr.split("minimum_shift_margin_ticks=")[1])
    require(0 < margin < period, "no stable shift before output latch")
    return rows, margin


def expected(kind, floating):
    text = {"win": b"(* TWO STARS *)", "retry": b"TRY AGAIN", "empty": b"EMPTY SKY",
            "full": b"BIG BANG", "touch": [b'TWO"NOT TOUCH', b'TWO NOT TOUCJ\x02\x10'][floating]}
    flag = 256 if kind == "win" else 0
    return [0]*125 + [flag | b for b in text[kind].ljust(31, b"\0")]


def compare(name, actual, target):
    require(len(actual) == len(target) == 156, f"{name}: incomplete trace")
    if actual != target:
        tick = next(i for i in range(156) if actual[i] != target[i])
        raise ValueError(f"{name} edge {tick+1}: got {actual[tick]}, expected {target[tick]}")


def check_netlist(work, tests, traces):
    """Check both constant ties exactly and all defined bits in four-state simulation."""
    reconstructed(work)
    unknowns = 0
    with (work / "ref.txt").open() as ref:
        for n, (name, _) in enumerate(tests):
            tokens = ref.readline().split()
            require(len(tokens) == 156, f"{name}: incomplete reference frame")
            for tick, token in enumerate(tokens):
                require(len(token) == 27, "wrong output width")
                low, high, raw = token[:9], token[9:18], token[18:]
                mask = int("".join("1" if c in "01" else "0" for c in raw), 2)
                defined = int(raw.replace("x", "0"), 2)
                unknowns += raw.count("x")
                for mode, target in enumerate((low, high)):
                    x = traces[mode][n][tick]
                    require(x == int(target, 2) and (x & mask) == defined,
                            f"{name}: reference mismatch edge {tick+1} mode {mode}")
        require(not ref.read().strip(), "extra reference frames")
    return unknowns


def controls(work):
    """All controls run separately so they never inflate the main test counts."""
    altered = compile_text(source().replace("J=2", "J=1"), "negative.fsm")
    mutated, _ = simulate(work, altered.image, WIN + "\n")
    compare("corrupted row count", mutated[0], expected("retry", 0))

    # The serial data and message routines are unchanged. Only the index
    # table for the eleven regions changes, with no winning bitmap supplied.
    mirror_map = [row[::-1] for row in REGIONS]
    mirror_board = "".join(WIN[i:i+11][::-1] for i in range(0, 121, 11))
    pair = WIN + "\n" + mirror_board + "\n"
    for layout, kinds in [(REGIONS, ("win", "retry")), (mirror_map, ("retry", "win"))]:
        observed, _ = simulate(work, program(layout=layout).image, pair)
        for actual, kind in zip(observed, kinds):
            compare("reflected regions", actual, expected(kind, 0))

    faster, _ = simulate(work, program().image, WIN + "\n", PERIOD // 2)
    require(faster[0][125] != expected("win", 0)[125], "revisit the faster-clock boundary")
    return ["wrong row count rejected winner", "mirrored map reversed which board won",
            "200 kHz missed first reply"]


def verify(work, external=False, local=None):
    samples = []
    if external:
        references(work, local)
        samples = waveform((work / "example_inputs.vcd").read_text())
    tests = [(f"official-{n}", b) for n, (b, _) in enumerate(samples)] + list(cases())
    require(len({b for _, b in tests}) == len(tests), "duplicate test boards")
    kinds = [classify(b) for _, b in tests]
    require(len(set(kinds)) == 5, "test set missed a response")
    boards = "".join(b + "\n" for _, b in tests)
    (work / "boards.txt").write_text(boards)
    build(work)
    summary = dict(boards=len(tests), classes=dict(sorted(Counter(kinds).items())),
                   board_sha256=hashlib.sha256(boards.encode()).hexdigest(),
                   core_clocks_per_puzzle_cycle=PERIOD, cycles_per_image=len(tests)*156,
                   official_cycles_per_image=len(samples)*156, images=[])
    traces = []
    for mode in (0, 1):
        compiled = program(mode)
        trace, margin = simulate(work, compiled.image, boards)
        for i, ((name, _), kind) in enumerate(zip(tests, kinds)):
            compare(name, trace[i], expected(kind, mode))
            if i < len(samples):
                compare(name + " vs VCD", trace[i], samples[i][1])
        traces.append(trace)
        summary["images"].append(dict(
            floating=mode, rows=compiled.entries, bytes=len(compiled.image),
            sha256=hashlib.sha256(compiled.image).hexdigest(), min_shift_margin_ticks=margin))
    if external:
        summary["unknown_bits_in_floating_reference"] = check_netlist(work, tests, traces)
    summary["controls"] = controls(work)
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    refs = cli.add_mutually_exclusive_group()
    refs.add_argument("--fetch", action="store_true", help="check against pinned public sources")
    refs.add_argument("--reference-dir", type=Path, help="directory with the same three files")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="proteus-stars-") as tmp:
        result = verify(Path(tmp), args.fetch or args.reference_dir is not None, args.reference_dir)
    print(json.dumps(result, indent=2))
