# SPDX-License-Identifier: Apache-2.0
"""Check the actual Minecraft server's results against a separate live RTL run."""

import argparse
import re
import zlib
from pathlib import Path

from examples.minecraft.export import programs
from examples.minecraft.verify import reference


def check_world(log):
    pins, reports = reference(programs())
    observed = set()
    for line in log.splitlines():
        match = re.search(r"\[proteus\] run \d+ result (.*)", line)
        if not match:
            continue
        result = dict(word.split("=", 1) for word in match.group(1).split())
        case = result["policy"], int(result["offset"]), result["replay"] == "true"
        observed.add(case)
        wanted_crc = f"{zlib.crc32(pins[case]):08x}"
        if result["window_crc32"] != wanted_crc or result["invalid"] != "null":
            raise ValueError(f"bad Minecraft pin checksum or invalid session for {case}")
        decision = "filled" if result["verdict"] == "FILL" else "canceled"
        actual = " ".join([result["match"], result["cancel"], result[decision], result["verdict"],
                           result["events"].replace(",", ""), result["reference"], result["sequence_only"],
                           result["no_dedup"]])
        if actual != reports[case] or result["truth"] != result["reference"]:
            raise ValueError(f"{case}: observed {actual}, RTL and Python {reports[case]}")
    required = {("fill", 0, False), ("cancel", 0, False), ("cancel", 1, True), ("fill", -1, False),
                ("cancel", 0, True), ("fill", 0, True)}
    if not required.issubset(observed) or "PROTEUS_PLAYTEST_PASS" not in log:
        raise ValueError(f"playtest incomplete, observed {observed}")
    if "text panels disabled" in log or "could not set panel text" in log:
        raise ValueError("missing in-game readout")
    for marker in ("Refusing to build", "aborted by damage", "run refused: 1 damaged blocks",
                   "repaired 1 blocks", "overhead view requires flight"):
        if marker not in log:
            raise ValueError(f"missing in-world check: {marker}")
    print(f"PASS {len(observed)} distinct in-game schedules, CRC32 of each 3,941-clock trace, UART and positions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    check_world(parser.parse_args().log.read_text())
