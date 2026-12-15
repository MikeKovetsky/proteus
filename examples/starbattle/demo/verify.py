# SPDX-License-Identifier: Apache-2.0
"""Exercise the bundled worker, with optional independent gate and RTL checks."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import random
import subprocess
import tempfile

from ..cases import WIN
from ..sources import references, require
from ..verify import build, compare, reconstructed, simulate, waveform
from .pack import HERE, DISCOVERY


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fetch", action="store_true")
    group.add_argument("--reference-dir", type=Path)
    parser.add_argument("--html", type=Path, default=HERE / "index.html")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="verify-star-demo-") as path:
        work = Path(path)
        refs = args.fetch or args.reference_dir is not None
        published = []
        if refs:
            references(work, args.reference_dir)
            published = waveform((work / "example_inputs.vcd").read_text())
        rng = random.Random(0xC051)
        extra = [f"{rng.getrandbits(121):0121b}" for _ in range(5)]
        run = subprocess.check_output(["node", HERE / "check.cjs", args.html], text=True,
                                      input=json.dumps(extra + [b for b, _ in published]))
        result = json.loads(run)
        image = base64.b64decode(result["image"])
        original = json.loads((DISCOVERY / "results.json").read_text())["images"][0]
        require(hashlib.sha256(image).hexdigest() == original["image_sha256"], "program changed")
        rows = result["results"]
        require(rows[0]["board"] == WIN, "solver found a different board")
        require(len(rows) == 10 + len(published) == len(set(r["board"] for r in rows)),
                "incorrect test set")
        boards = "".join(r["board"] + "\n" for r in rows)
        faults = [r for r in rows if "fault" in r]
        require(len(faults) == 5, "incomplete fault set")
        print(f"Demo worker passed {len(rows)} boards, five single-bit faults and five repairs.")
        if not refs:
            return
        (work / "boards.txt").write_text(boards)
        reconstructed(work)
        gate = [[int(x[:9], 2) for x in line.split()]
                for line in (work / "ref.txt").read_text().splitlines()]
        build(work)
        rtl, _ = simulate(work, image, boards)
        require(len(gate) == len(rows) == len(rtl), "incomplete comparison")
        for i, record in enumerate(rows):
            compare(f"gates {i}", record["words"], gate[i])
            compare(f"RTL {i}", record["words"], rtl[i])
        for record, (_, expected) in zip(rows[-len(published):], published):
            compare("published waveform", record["words"], expected)
        for r in faults:
            # Flip the same bit in the binary before sending it to Verilator.
            # The browser injects the fault after loading the SRAMs.
            bad = bytearray(image)
            fault = r["fault"]
            bad[67 + fault["row"] * 8 + 4] ^= fault["mask"]
            words, _ = simulate(work, bad, r["board"] + "\n")
            compare("damage", r["damagedWords"], words[0])
        print(f"Fresh Icarus and Verilator comparisons passed {len(rows)*156} edges each. "
              "Verilator also matched all 780 fault edges.")


if __name__ == "__main__":
    main()
