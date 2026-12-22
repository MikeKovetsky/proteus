"""Judge a folder of compiled Proteus images against the sealed scenarios.

    python3 run.py IMAGES                      # IMAGES/<scenario>.bin, one per scenario
    python3 run.py IMAGES --json result.json   # where to write the result (default: result.json in this folder)
    python3 run.py --list                      # the scenario names

Each image runs on the project's golden model inside the project's harness, both imported from the Proteus repository
(PROTEUS_REPO, or ../proteus beside this folder). A missing or malformed image counts as a failure. The exit status is
0 only when every scenario passes. The JSON records the SHA-256 of every image, of SCENARIOS.md, of the benches, and of
the golden model and harness files used, so a result can be tied to what was judged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional, TextIO

sys.dont_write_bytecode = True

from sealed import HERE, REPO, can, jtag, swd  # noqa: E402

from bakeoff.cand_table.chip import TableChip  # noqa: E402
from bakeoff.harness.sim import Bench  # noqa: E402

MACHINES, RULES, ENTRIES = 4, 16, 512
USED = ("bakeoff/cand_table/chip.py", "bakeoff/cand_table/entry.py", "bakeoff/cand_table/compiler.py",
        "bakeoff/harness/sim.py", "bakeoff/harness/chip.py", "bakeoff/harness/stim.py")


def discover() -> List[Bench]:
    return [bench for module in (can, jtag, swd) for bench in module.BENCHES]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check_image(image: bytes) -> Optional[str]:
    """Why this is not an image the chip can load, by the format in docs/isa.md section 3.2, or None."""
    if len(image) < 3:
        return "the image is %d bytes long" % len(image)
    machines = image[0] & 0x7F
    if not 1 <= machines <= MACHINES:
        return "the image has %d machines (1 to %d)" % (machines, MACHINES)
    position = 1 + 16 * machines
    if image[0] & 0x80:
        rules = image[position] if position < len(image) else RULES + 1
        if rules > RULES:
            return "the image has more than %d classifier rules, or is cut short" % RULES
        position += 1 + 3 * rules
    entries = int.from_bytes(image[position : position + 2], "little")
    if not 1 <= entries <= ENTRIES:
        return "the image has %d entries (1 to %d)" % (entries, ENTRIES)
    if len(image) != position + 2 + 8 * entries:
        return "the image is %d bytes long, its header says %d" % (len(image), position + 2 + 8 * entries)
    return None


def judge_one(bench: Bench, path: Path) -> Dict[str, object]:
    row: Dict[str, object] = {"scenario": bench.name, "status": "missing", "reason": "no file %s" % path.name,
                              "bytes": 0, "sha256": None, "cycles": 0}
    if not path.is_file():
        return row
    image = path.read_bytes()
    row.update(bytes=len(image), sha256=sha256(image))
    wrong = check_image(image)
    if wrong:
        row.update(status="invalid", reason=wrong)
        return row
    try:
        result = bench.run(TableChip, image)
    except Exception:
        row.update(status="error", reason=traceback.format_exc(limit=3).strip().splitlines()[-1])
        return row
    row.update(status="pass" if result.passed else "fail", reason=result.detail, cycles=result.cycles)
    return row


def judge(images: Path, result_path: Path, out: TextIO) -> int:
    rows = []
    for bench in discover():
        row = judge_one(bench, images / (bench.name + ".bin"))
        rows.append(row)
        print("%-22s %-8s %5d bytes  %s" % (bench.name, row["status"], row["bytes"], row["reason"]), file=out, flush=True)
    passed = sum(1 for row in rows if row["status"] == "pass")
    print("\n%d of %d scenarios pass" % (passed, len(rows)), file=out)
    report = {
        "passed": passed,
        "total": len(rows),
        "scenarios": rows,
        "sheet_sha256": sha256((HERE / "SCENARIOS.md").read_bytes()),
        "benches": {str(path.relative_to(HERE)): sha256(path.read_bytes())
                    for path in [HERE / "run.py"] + sorted((HERE / "sealed").glob("*.py"))},
        "judged_with": {name: sha256((REPO / name).read_bytes()) for name in USED},
    }
    result_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if passed == len(rows) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("images", type=Path, nargs="?", help="the folder with <scenario>.bin files")
    parser.add_argument("--json", type=Path, default=HERE / "result.json", help="where to write the result")
    parser.add_argument("--list", action="store_true", help="print the scenario names and stop")
    args = parser.parse_args()
    if args.list:
        print("\n".join(bench.name for bench in discover()))
        return 0
    if args.images is None or not args.images.is_dir():
        parser.error("no folder of images given")
    return judge(args.images, args.json, sys.stdout)


if __name__ == "__main__":
    sys.exit(main())
