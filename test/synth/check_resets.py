# SPDX-License-Identifier: Apache-2.0
"""Check the reset tree in the flattened generic Yosys netlist, before mapping."""
import json
import re
import sys


def check(module):
    reset = module["ports"]["rst_n"]["bits"]
    clock = module["ports"]["clk"]["bits"]
    first, second = module["netnames"]["rst_sync"]["bits"]
    stages = {first: ["1"], second: [first]}
    seen = set()
    flops = 0
    for name, cell in module["cells"].items():
        kind = cell["type"]
        if not any(tag in kind for tag in ("FF", "LATCH", "$_SR_", "$mem")):
            continue
        if not re.fullmatch(r"\$_DFF(?:_[NP]N[01]|E_[NP]N[01][NP])_", kind):
            raise ValueError(f"{name}: unexpected storage cell {kind}")
        ports = cell["connections"]
        q, = ports["Q"]
        if q in stages:
            if kind != "$_DFF_PN0_" or ports["D"] != stages[q] or q in seen:
                raise ValueError(f"{name}: broken reset synchronizer")
            seen.add(q)
        expected = reset if q in stages else [second]
        if ports["R"] != expected or ports["C"] != clock:
            raise ValueError(f"{name}: unexpected reset or clock source {ports}")
        flops += 1
    if len(seen) != 2 or flops <= 2:
        raise ValueError("missing synchronizer or downstream registers")
    return flops


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as source:
        top = json.load(source)["modules"]["tt_um_mikekovetsky_proteus"]
    print(f"Verified asynchronous reset connectivity on {check(top)} flip-flops")
