# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Run the host-assisted SpanRail 1 program on the Verilated Tiny Tapeout top.

Pass either one stimulus and a new response filename, or a stimulus
directory and an empty or new response directory. No expected answers
are needed. With no arguments, print the capture of the published sample.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from bakeoff.cand_table.compiler import compile_file
from .build_rtl import HERE, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stimulus", type=Path, nargs="?")
    parser.add_argument("response", type=Path, nargs="?")
    args = parser.parse_args()
    if bool(args.stimulus) != bool(args.response):
        parser.error("provide both a stimulus and a response path")
    with tempfile.TemporaryDirectory() as folder:
        image = Path(folder) / "spanrail.bin"
        image.write_bytes(compile_file(HERE / "spanrail.fsm").image)
        source = args.stimulus or HERE / "public/sample.stim"
        dest = args.response or Path(folder) / "sample.resp"
        result = subprocess.run([build(HERE / "host.hpp"), image, source, dest])
        if result.returncode:
            raise SystemExit(result.returncode)
        if args.response is None:
            print(dest.read_text(encoding="ascii"), end="")


if __name__ == "__main__":
    main()
