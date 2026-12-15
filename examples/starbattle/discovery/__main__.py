# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Recover, compile, freeze, then compare the two possible floating-wire variants."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from bakeoff.cand_table.compiler import compile_text
from ..sources import references, require
from ..stream import emit
from .probe import inputs, summarize
from .schedule import schedule

HERE = Path(__file__).resolve().parent
WIDTH, TAIL = 121, 31  # External framing only.


def digest(data):
    return sha256(data).hexdigest()


def discover(work, local):
    references(work, local, circuit_only=True)
    # No board, expected output, truth table, source program or test fixture.
    clean = work / "extract"
    clean.mkdir()
    for file in ("recover.py", "circuit.py", "factors.py"):
        shutil.copyfile(HERE / file, clean / file)
    subprocess.run(["yosys", "-q", "-p", "read_verilog cells.v puzzle.v; hierarchy -top puzzle; "
                    "proc; flatten; opt; techmap; opt; simplemap; aigmap; opt_clean; "
                    "write_json extract/graph.json"], cwd=work, check=True)
    summary = []
    for mode in (0, 1):
        record = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-S", "-B", "recover.py", "graph.json",
             str(WIDTH), str(TAIL), str(mode)], cwd=clean, text=True))
        model = record["model"]
        layout = schedule(model)
        script = emit(layout)
        compiled = compile_text(script, "recovered.fsm")
        evidence = record["evidence"]
        evidence.update(floating=mode, counts=len(model["counts"]),
                        excluded_pairs=len(model["excluded"]), group_count=len(set(layout.groups)),
                        group_target=layout.group_target, lane_target=layout.lane_target,
                        block_target=layout.target, input_bits=model["width"],
                        responses={name: bytes(w & 255 for w in words).rstrip(b"\0").decode("latin1")
                                   for name, words in layout.replies.items()},
                        block_size=layout.block, lags={str(k): v for k, v in layout.lags.items()},
                        rows=compiled.entries, bytes=len(compiled.image),
                        image_sha256=digest(compiled.image),
                        model_sha256=digest(json.dumps(model, sort_keys=True).encode()))
        settings = (json.dumps(asdict(layout), indent=2) + "\n").encode()
        evidence["settings_sha256"] = digest(settings)
        for suffix, data in (("bin", compiled.image), ("fsm", script.encode()), ("json", settings)):
            (work / f"recovered-{mode}.{suffix}").write_bytes(data)
        summary.append(evidence)
    return summary


def verify(work, local, summary, probe):
    # Import the old solution and the existing bench only after both images
    # have been fixed. Neither the solver nor the compiler gets these fixtures.
    from ..cases import WIN, cases
    from ..program import REGIONS
    from ..verify import (PERIOD, build, check_netlist, compare, reconstructed,
                          simulate, waveform)

    references(work, local)
    report = {"images": summary, "core_clocks_per_puzzle_cycle": PERIOD}
    if probe:
        requests = inputs(WIDTH)
        (work / "boards.txt").write_text("".join(q + "\n" for q in requests))
        reconstructed(work)
        with (work / "ref.txt").open() as frames:
            result = summarize(frames, 4 + WIDTH + TAIL)
        require(result["queries"] == len(requests), "incomplete pin trial")
        report["pin_only"] = result

    original = waveform((work / "example_inputs.vcd").read_text())
    tests = [(f"official-{i}", b) for i, (b, _) in enumerate(original)] + list(cases())
    require(len(set(b for _, b in tests)) == len(tests), "duplicate input")
    boards = "".join(b + "\n" for _, b in tests)
    (work / "boards.txt").write_text(boards)
    build(work)
    traces = []

    def partition(labels):
        return {tuple(i for i, cell in enumerate(labels) if cell == label) for label in set(labels)}

    for mode, receipt in enumerate(summary):
        require(receipt["unique_success"] and receipt["solution_sha256"] == digest(WIN.encode()),
                "discovered solution disagrees with independent fixture")
        settings = (work / f"recovered-{mode}.json").read_bytes()
        require(digest(settings) == receipt["settings_sha256"], "schedule changed after freeze")
        require(partition(json.loads(settings)["groups"]) == partition("".join(REGIONS)),
                "recovered partition differs from the baseline")
        receipt["partition_matches_after_freeze"] = True
        image = (work / f"recovered-{mode}.bin").read_bytes()
        require(digest(image) == receipt["image_sha256"], "image changed after freeze")
        trace, margin = simulate(work, image, boards)
        for i, (_, expected) in enumerate(original):
            compare(tests[i][0], trace[i], expected)
        receipt["min_shift_margin_ticks"] = margin
        traces.append(trace)
    unknown = check_netlist(work, tests, traces)
    report.update(boards=len(tests), board_sha256=digest(boards.encode()),
                  cycles_per_image=sum(map(len, traces[0])),
                  official_cycles_per_image=sum(len(t) for _, t in original),
                  unknown_bits_in_floating_reference=unknown)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    refs = cli.add_mutually_exclusive_group(required=True)
    refs.add_argument("--fetch", action="store_true", help="use hash-pinned public sources")
    refs.add_argument("--reference-dir", type=Path, help="use the same files from disk")
    cli.add_argument("--probe", action="store_true", help="also measure a finite pin-only search")
    cli.add_argument("--out", type=Path, help="save recovered programs to a new directory")
    args = cli.parse_args()
    if args.out and args.out.exists():
        cli.error("--out must be new")
    with tempfile.TemporaryDirectory(prefix="proteus-scan-") as temp:
        work = Path(temp)
        summary = discover(work, args.reference_dir)
        print("Both images frozen. Starting external comparisons.", file=sys.stderr)
        report = verify(work, args.reference_dir, summary, args.probe)
        result = json.dumps(report, indent=2, sort_keys=True)
        if args.out:
            args.out.mkdir(parents=True)
            for f in work.glob("recovered-*"):
                shutil.copyfile(f, args.out / f.name)
            (args.out / "results.json").write_text(result + "\n")
        print(result)


if __name__ == "__main__":
    main()
