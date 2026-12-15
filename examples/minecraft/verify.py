# SPDX-License-Identifier: Apache-2.0
"""Compare the packaged simulator with two live Verilated Proteus instances."""

import argparse
import hashlib
import io
import json
import os
import struct
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from bakeoff.cand_table.entry import parse_image_v2
from examples.adversarial_exchange.bench import Pair
from examples.adversarial_exchange.client import CLIENTS, position
from examples.minecraft.export import HERE, assets

START, END = -814, 3126
SAMPLES = END - START + 1
CASES = [(policy, offset, replay)
         for policy in ("fill", "cancel")
         for offset in range(-16, 17)
         for replay in (False, True)]


def reference(images):
    """Sample the last settled value at each tick of the RTL pin log."""
    expected = {}
    reports = {}
    for policy in ("fill", "cancel"):
        with Pair(images[policy], images["racer"]) as pair:
            for case in CASES:
                if case[0] != policy:
                    continue
                _, offset, replay = case
                trial = pair.trial(offset, replay)
                if (trial.match, trial.cancel) != (32, 32 + offset):
                    raise ValueError(f"unexpected request timing {case}")
                levels = dict(trial.pins)
                line = levels[min(levels)]
                samples = bytearray()
                for tick in range(START, END + 1):
                    line = levels.get(tick, line)
                    samples.append(line)
                expected[case] = bytes(samples)
                values = (trial.match, trial.cancel, trial.decision, trial.winner.upper(),
                          b"".join(trial.frames).hex(),
                          *(position(trial.frames, client) for client in CLIENTS))
                reports[case] = " ".join(map(str, values))
    changed = [(offset, replay) for policy, offset, replay in CASES if policy == "fill"
               and expected["fill", offset, replay] != expected["cancel", offset, replay]]
    if changed != [(0, False), (0, True)]:
        raise ValueError(f"unexpected cross-policy changes: {changed}")
    return expected, reports


class PinMismatch(ValueError):
    def __init__(self, case, tick, observed, expected):
        self.tick = tick
        super().__init__(f"{case}, clock {tick:+d}: got {observed:02x}, RTL {expected:02x}")


def compare(actual, expected, cases=CASES):
    if len(actual) != len(cases) * SAMPLES:
        raise ValueError(f"wrong output size: {len(actual)}")
    for i, case in enumerate(cases):
        observed = actual[i * SAMPLES:(i + 1) * SAMPLES]
        if observed != expected[case]:
            tick = next(j for j, value in enumerate(observed) if value != expected[case][j])
            raise PinMismatch(case, tick + START, observed[tick], expected[case][tick])


def check_memory(data, expected, images):
    """Inspect SRAM after two uninterrupted races, checking the same trace as sliced runs."""
    stream = io.BytesIO(data)
    for policy in ("fill", "cancel"):
        compare(stream.read(SAMPLES), expected, [(policy, 0, True)])
        for name in (policy, "racer"):
            rows = parse_image_v2(images[name])[1]
            observed = struct.unpack(">512Q", stream.read(512 * 8))
            for i, (lo, hi) in enumerate(rows):
                if observed[i] != (lo | (hi << 32)):
                    raise ValueError(f"{name} SRAM row {i} differs from compiler output")
    if stream.read(1):
        raise ValueError("trailing data after SRAMs")
    print("PASS uninterrupted replay and all 450 programmed SRAM rows across two races")


def verify(jar):
    images = assets()
    with ZipFile(jar) as archive:
        for name in archive.namelist():
            if name.endswith(("fillexpected", "cancelexpected", "report.json", "Probe.class")):
                raise ValueError(f"test data leaked into mod: {name}")
        for name, data in images.items():
            if archive.read(f"proteus/{name}") != data:
                raise ValueError(f"stale {name} in {jar}")
    with tempfile.TemporaryDirectory() as tmp:
        # The probe runs against exactly the release JAR. No Minecraft or Fabric
        # classes, test traces or precomputed answers appear on its classpath.
        subprocess.run(["javac", "-cp", jar, "-d", tmp, HERE / "Probe.java"], check=True)
        cmd = ["java", "-Xmx128m", "-XX:ActiveProcessorCount=2",
               "-cp", os.pathsep.join([tmp, str(jar)]), "Probe"]
        log = Path(tmp, "observations.txt")
        output = subprocess.check_output([*cmd, log])
        end = SAMPLES * len(CASES)
        actual = output[:end]
        expected, reports = reference(images)
        compare(actual, expected)
        print(f"PASS {len(CASES)}/132 sessions, {len(actual):,} paired pin samples, "
              "64 unchanged strict schedules and 2 reversed ties")
        observations = log.read_text().splitlines()
        if len(observations) != len(CASES):
            raise ValueError("expected one observed UART stream per race")
        for case, observed in zip(CASES, observations):
            wanted = reports[case]
            if observed != wanted:
                raise ValueError(f"{case}: observed {observed}, reference {wanted}")
        print("PASS 132 UART streams and 396 gateway positions across irregular tick budgets")
        check_memory(output[end:], expected, images)

        # Shadow just the fill image on the test classpath, leaving the JAR intact.
        override = Path(tmp, "proteus", "fill")
        override.parent.mkdir(exist_ok=True)
        override.write_bytes(images["cancel"])
        faulty = subprocess.check_output([*cmd, "negative"])
        if faulty != expected["cancel", 0, False]:
            raise ValueError("swapped image did not reproduce the cancel-first RTL trace")
        try:
            compare(faulty, expected, [("fill", 0, False)])
        except PinMismatch as error:
            if error.tick != 36:
                raise
            print(f"PASS negative control caught the swapped image at the first tie ({error})")
        else:
            raise ValueError("the comparison missed a swapped program")

    # Tie the result to the exact local download and its four inputs. No capture
    # files are needed to reproduce this check from the RTL and Java sources.
    receipt = {
        "jar_sha256": hashlib.sha256(jar.read_bytes()).hexdigest(),
        "inputs_sha256": {k: hashlib.sha256(v).hexdigest() for k, v in images.items()},
        "sessions": len(CASES),
        "samples": len(actual),
        "positions": len(observations) * len(CLIENTS),
        "first_clock": START,
        "last_clock": END,
        "matching_pins_sha256": hashlib.sha256(actual).hexdigest(),
        "swapped_image_first_mismatch_clock": 36,
    }
    path = jar.with_suffix(".verified.json")
    path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jar", type=Path)
    verify(parser.parse_args().jar)
