# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Verify the recorded first run's files and rebuilt image, without the private exam."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from bakeoff.cand_table.compiler import compile_file
from .build_rtl import HERE, ROOT


RESULT_SHA256 = "5612b61b0f4a2da6c7bb7c022b76364f2ace2a26da5130925ed436917cbf4b82"


def checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{path} differs from the first run")
    return data


def verify(artifacts=None):
    records = HERE / "results"
    result = json.loads(checked(records / "result.json", RESULT_SHA256))
    challenge = json.loads(checked(records / "challenge.json", result["challenge_receipt_sha256"]))
    frozen = json.loads(checked(records / "candidate.json", result["candidate_manifest_sha256"]))
    if (result["designer_manifest_sha256"] != challenge["designer_manifest_sha256"] or
            frozen["challenge_receipt_sha256"] != result["challenge_receipt_sha256"] or
            frozen["baseline_commit"] != challenge["baseline"]["candidate"] or
            frozen["rtl_sha256"] != challenge["baseline"]["rtl_sha256"]):
        raise ValueError("the three records describe different runs")
    for name, digest in frozen["sources_sha256"].items():
        checked(ROOT / name, digest)
    image = compile_file(HERE / "spanrail.fsm").image
    if sha256(image).hexdigest() != frozen["artifacts_sha256"]["spanrail.bin"]:
        raise ValueError("rebuilt program differs from the first run")
    if artifacts is not None:
        for name, digest in frozen["artifacts_sha256"].items():
            checked(artifacts / name, digest)
    print(f"Verified three records, {len(frozen['sources_sha256'])} input files "
          f"and the {len(image)}-byte program" + (" plus both original artifacts" if artifacts else ""))
    print(f"Recorded first run {result['passed']}/{result['total']}. No private cases were run.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, help="also check the operator's original bridge and image")
    try:
        verify(parser.parse_args().artifacts)
    except (OSError, ValueError) as exc:
        parser.exit(1, str(exc) + "\n")
