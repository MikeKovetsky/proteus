# SPDX-License-Identifier: Apache-2.0
"""Build a portable, offline Star Battle demo. See README.md for reproduction."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zlib

from bakeoff.cand_table.compiler import compile_text
from ..discovery.circuit import unroll
from ..discovery.probe import inputs
from ..sources import references, require

HERE = Path(__file__).resolve().parent
DISCOVERY = HERE.parent / "discovery"
WEB = HERE.parents[1] / "trading-floor" / "dist"
FRAME = 121
TAIL = 31


def encode(data):
    return base64.b64encode(data).decode("ascii")


def compressed(data):
    # Deterministic gzip header across Python versions and operating systems.
    raw = zlib.compress(data, 9)[2:-4]
    return encode(bytes.fromhex("1f8b08000000000002ff") + raw
                  + struct.pack("<II", zlib.crc32(data), len(data)))


def pack_graph(module):
    # Preserve every reachable AND and inverted input, in topological order.
    # The spare symbolic power-up inputs must be dead after the reset prefix.
    graph = unroll(module, FRAME, TAIL, 0)
    live = {abs(n) for row in graph.outputs for n in row}
    for n in reversed(range(len(graph.ops))):
        if n in live and graph.ops[n]:
            live.update(map(abs, graph.ops[n]))
    ids = {i: i for i in range(1, FRAME + 2)}

    def literal(n):
        return ids[abs(n)] * (1 if n > 0 else -1)

    ops = []
    for n in sorted(live - ids.keys()):
        require(graph.ops[n], "free input in observable cone")
        ops.extend(map(literal, graph.ops[n]))
        ids[n] = len(ids) + 1
    words = ops + [literal(n) for row in graph.outputs for n in row]
    return compressed(struct.pack(f"<{len(words)}h", *words))


def blank_image(directory):
    """Keep placement and control flow. Erase the actual data for runtime assembly."""
    stem = directory / "recovered-0"
    receipt = json.loads((DISCOVERY / "results.json").read_text())["images"][0]
    source = stem.with_suffix(".fsm").read_text()
    program = compile_text(source)
    raw = bytearray(program.image)
    require(raw == stem.with_suffix(".bin").read_bytes() and raw[0] == 4
            and hashlib.sha256(raw).hexdigest() == receipt["image_sha256"],
            "rebuild discovery first, program differs from verified image")
    # The two CRC match registers hold the target per column and region.
    for start in (13, 29):
        raw[start:start+4] = bytes(4)
    # Resolve each reply byte by source line, including its first labeled state.
    names = dict(win="pass", hint="pair", empty="zeros", full="ones", retry="count")
    slots = {name: [] for name in names.values()}
    immediates = {}
    current = None
    for number, text in enumerate(source.splitlines(), 1):
        if text.rstrip(":") in names:
            current = text.rstrip(":")
        elif current and re.fullmatch(r"\s*S=\d+, K=8", text):
            key = names[current]
            immediates[current if not slots[key] else f"line{number}"] = (key, len(slots[key]))
            slots[key].append(None)
    pages, row_counts = {}, []
    for row, text in enumerate(program.listing):
        name = text.split()[1]
        pos = 67 + 8 * row + 4  # word B
        if name.startswith("regions.page"):
            page = int(name[12:])
            base = int.from_bytes(raw[pos-4:pos], "little") & 511
            require(page not in pages or pages[page] == base, "inconsistent dispatch")
            pages[page] = base
        if name.startswith("grid.") and "J=" in text:
            row_counts.append(row)
            raw[pos+1] &= 15
        if name.startswith("report.") and name[7:] in immediates:
            key, byte = immediates[name[7:]]
            require(slots[key][byte] is None, "duplicate serializer state")
            slots[key][byte] = row
            raw[pos] = 0
    require(all(None not in group for group in slots.values()) and len(row_counts) == 3,
            "incomplete serializer or missing row counts")
    skips = [pages[i // 16] + i % 16 for i in range(FRAME)]
    require(len(set(skips)) == FRAME, "aliased region table")
    for row in skips:
        raw[67 + row * 8 + 5] &= 240
    return dict(skeleton=encode(raw), regionRows=skips,
                rowCounts=row_counts, slots=slots, digest=receipt["image_sha256"])


def assets(work, reference_dir, programs):
    if programs is None:
        from ..discovery.__main__ import discover
        discover(work, reference_dir)
        programs = work
    else:
        references(work, reference_dir, circuit_only=True)
        (work / "extract").mkdir()
        subprocess.run(["yosys", "-q", "-p", "read_verilog cells.v puzzle.v; hierarchy -top puzzle; "
                        "proc; flatten; opt; techmap; opt; simplemap; aigmap; opt_clean; "
                        "write_json extract/graph.json"], check=True, cwd=work)
    module = json.loads((work / "extract/graph.json").read_text())["modules"]["puzzle"]
    # The same 2,212 pin queries as the Python experiment. No responses.
    requests = b"".join(int(bits, 2).to_bytes(16, "little") for bits in inputs(FRAME))
    circuit = (WEB / "circuit.bin").read_bytes()
    ports = struct.unpack(">217I", circuit[-217*4:])
    require(ports[0] == 216, "SRAM pin map changed")
    return dict(graph=pack_graph(module), queries=compressed(requests),
                wasm=compressed((WEB / "chip.wasm").read_bytes()), ports=ports[1:],
                program=blank_image(programs))


def render(data, inline=False):
    html = (HERE / "page.html").read_text()
    engine = (WEB / "engine.mjs").read_text()
    chip = engine[engine.index("export class Chip"):engine.index("// Sample P7")].replace("export ", "")
    worker = chip + (HERE / "discovery.js").read_text() + (HERE / "sim.js").read_text()
    css = (HERE / "style.css").read_text()
    if not inline:
        font = (WEB / "lib/geist.woff2").read_bytes()
        license_text = (WEB / "lib/geist-LICENSE.txt").read_text()
        css = ("/* " + license_text + " */\n@font-face{font-family:Geist;font-weight:100 900;"
               "src:url(data:font/woff2;base64," + encode(font) + ") format('woff2')}\n" + css)
    values = dict(mode="inline" if inline else "standalone", css=css,
                  payload=json.dumps(data, separators=(",", ":")),
                  worker=worker, controller=(HERE / "controls.js").read_text())
    for key, value in values.items():
        require("{{" + key + "}}" in html, "missing template slot " + key)
        html = html.replace("{{" + key + "}}", value)
    return html


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    refs = cli.add_mutually_exclusive_group(required=True)
    refs.add_argument("--fetch", action="store_true", help="download the pinned circuit")
    refs.add_argument("--reference-dir", type=Path)
    cli.add_argument("--programs", type=Path, help="reuse a verified discovery --out directory")
    cli.add_argument("--out", type=Path, default=HERE / "index.html")
    cli.add_argument("--inline", action="store_true", help="embed inside a themed chat")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="proteus-puzzle-") as temp:
        data = assets(Path(temp), args.reference_dir, args.programs)
    args.out.write_text(render(data, args.inline))
    print(args.out, args.out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
