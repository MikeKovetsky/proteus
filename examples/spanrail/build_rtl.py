# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Build the real Tiny Tapeout top and a pin-only SpanRail bridge.

From the repository root, source ~/oss-cad-suite/environment and run
    python3 -m examples.spanrail.build_rtl [--host examples/spanrail/host.hpp]
    BINARY IMAGE.bin INPUT.stim OUTPUT.resp
or supply a stimulus directory and an empty (or new) response directory.
Without --host the link stays idle after loading.
"""

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BUILD = HERE / "rtl" / "build"
SOURCES = [
    ROOT / "test/lint/waivers.vlt", ROOT / "src/project.v",
    ROOT / "src/proteus_core.v", ROOT / "src/proteus_fifo.v",
    ROOT / "src/proteus_table.v", ROOT / "src/proteus_trace.v",
    *sorted((ROOT / "test/ihp_sram").glob("*.v")), HERE / "rtl" / "bridge.cpp",
]
FLAGS = [
    "--cc", "--exe", "--build", "-O3", "--no-timing", "--x-initial", "unique",
    "-Wno-STMTDLY", "--timescale", "1ns/1ps", "-DFUNCTIONAL",
    "--top-module", "tt_um_mikekovetsky_proteus", "-CFLAGS", "-std=c++17 -O3",
    "-MAKEFLAGS", "OPT_FAST=-O3 OPT_SLOW=-O1 OPT_GLOBAL=-O2",
]


def _target(verilator, header):
    """Preprocessing folds in nested host headers, even outside this directory."""
    digest = hashlib.sha256(header.encode())
    digest.update(subprocess.check_output([verilator, "--version"]))
    digest.update(subprocess.check_output(
        ["c++", "-E", "-std=c++17", "-O3", "-x", "c++", "-"], input=header.encode()))
    for path in [Path(__file__), *SOURCES]:
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return BUILD / ("bridge-" + digest.hexdigest()[:20])


def build(host=None):
    """Return a cached executable for the selected controller and the actual RTL."""
    verilator = shutil.which("verilator")
    if not verilator:
        raise RuntimeError("source ~/oss-cad-suite/environment to put verilator on PATH")
    jobs = max(1, min(2, int(os.environ.get("LEARN_JOBS", "2"))))
    header = "#include <cstdint>\n"
    if host is None:
        header += "struct Host { uint8_t step(uint8_t) { return 0x20; } };\n"
    else:
        path = Path(host).resolve(strict=True)
        if any(c in str(path) for c in '"\r\n'):
            raise ValueError("unsupported include path")
        header += f'#include "{path}"\n'
    out = _target(verilator, header)
    if out.is_file():
        return out

    BUILD.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(BUILD)) as temp:
        obj = Path(temp)
        (obj / "spanrail_host.hpp").write_text(header, encoding="utf-8")
        command = [verilator, *FLAGS, "-j", str(jobs), "--Mdir", temp,
                   "-o", "bridge", *map(str, SOURCES)]
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.returncode:
            raise RuntimeError("Verilator build failed\n" + result.stdout[-4000:])
        if out != _target(verilator, header):
            raise RuntimeError("sources changed during build")
        os.replace(obj / "bridge", out)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", type=Path, help="C++17 header defining Host::step(uint8_t uo)")
    print(build(parser.parse_args().host))
