# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Hash-pinned public circuit and test waveform. No expected answers."""

import hashlib
from urllib.request import urlopen

ORIGINAL = "janestreet/asic-puzzle-2026/ffd53e0ba24e2fc1c1b12dc824e8eac5888c19a9"
EXTRACTION = "sraghup7/jane-street-asic-puzzle-2026/044d28569c84d0957060229a787ca0f71823eddc/build"
FILES = {
    "example_inputs.vcd": (ORIGINAL, "bcd26d7c199967452d466fe3e24b5e201ae19d9c97283096399d961d027dce37"),
    "cells.v": (EXTRACTION, "ff369cfdeddccfec910d072196f7a6b2c57ee1917ba652a160816c0c3a31806e"),
    "puzzle.v": (EXTRACTION, "9ae42296e57be5944367e4fc987f44266c4f452570b9bf6f406de90b0154db66"),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def references(work, local, *, circuit_only=False):
    for name, (repo, digest) in FILES.items():
        if circuit_only and name.endswith(".vcd"):
            continue
        if local:
            data = (local / name).read_bytes()
        else:
            with urlopen(f"https://raw.githubusercontent.com/{repo}/{name}", timeout=30) as stream:
                data = stream.read(1_000_000)
        require(hashlib.sha256(data).hexdigest() == digest, f"unexpected content for {name}")
        (work / name).write_bytes(data)
