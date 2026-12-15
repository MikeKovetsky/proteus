# SPDX-License-Identifier: Apache-2.0
"""Lower the flattened Tiny Tapeout top to the Fabric simulator's data format."""

import graphlib
import json
import struct
from pathlib import Path

from bakeoff.cand_table.entry import parse_image_v2
from examples.adversarial_exchange.racer import compile_racer
from examples.adversarial_exchange.venue import compile_venue

HERE = Path(__file__).resolve().parent
NETLIST = HERE.parents[1] / "test/synth/build/generic_netlist.json"
RESOURCES = HERE / "mod/src/main/resources/proteus"
TOP = "tt_um_mikekovetsky_proteus"
OPS = ("AND", "NAND", "ANDNOT", "OR", "NOR", "ORNOT", "XOR", "XNOR", "NOT", "MUX")
SRAM = "RM_IHPSG13_1P_512x32_c2_bm_bist"
RAM_PINS = {"A_MEN": 1, "A_REN": 1, "A_WEN": 1, "A_ADDR": 9, "A_DIN": 32,
            "A_BM": 32, "A_DOUT": 32}
FLOPS = {"$_DFF_NN0_": ("fall", 0), "$_DFF_PN0_": ("rise", 0),
         "$_DFFE_PN0P_": ("rise", 0), "$_DFFE_PN1P_": ("rise", 1)}


def wire(bit):
    # Yosys represents constants as strings. Reject X/Z instead of treating them as 0.
    if bit in ("0", "1"):
        return int(bit)
    if type(bit) is not int or not 2 <= bit < 16384:
        raise ValueError(f"unsupported wire {bit!r}")
    return bit


def ram_ports(pins):
    if (pins["A_CLK"] != [43] or pins["A_BIST_EN"] != ["0"] or
            any(len(pins[key]) != width for key, width in RAM_PINS.items())):
        raise ValueError("unsupported SRAM interface")
    return [wire(bit) for key in RAM_PINS for bit in pins[key]]


def encode(top):
    # The Java loop indexes these eight ports directly, with 0/1 reserved for constants.
    ports = top["ports"]
    names = ("ui_in", "uo_out", "uio_in", "uio_out", "uio_oe", "ena", "clk", "rst_n")
    if (set(ports) != set(names) or
            [bit for name in names for bit in ports[name]["bits"]] != list(range(2, 45)) or
            [len(ports[name]["bits"]) for name in names] != [8] * 5 + [1] * 3):
        raise ValueError("Tiny Tapeout port numbering changed")

    gates = {}
    flops = {"rise": [], "fall": []}
    memories = []
    for name, cell in top["cells"].items():
        kind, pins = cell["type"], cell["connections"]
        if kind == "$scopeinfo":
            continue
        if kind == SRAM:
            memories.append(ram_ports(pins))
            continue
        if any(len(bits) != 1 for bits in pins.values()):
            raise ValueError(f"expected scalar pins on {name}")
        p = {key: wire(bits[0]) for key, bits in pins.items()}
        if kind in FLOPS:
            edge, reset = FLOPS[kind]
            if p["C"] != 43 or ("E" in p) != kind.startswith("$_DFFE"):
                raise ValueError(f"unsupported clock or enable on {name}")
            flops[edge].append([p["Q"], p["D"], p["R"], reset, p.get("E", 1)])
            continue
        op = kind[2:-1]
        if kind != f"$_{op}_" or op not in OPS or 43 in p.values():
            raise ValueError(f"unsupported gate {name}: {kind}")
        y = p["Y"]
        if y in gates:
            raise ValueError(f"multiple drivers of wire {y}")
        gates[y] = [OPS.index(op), y, p["A"], 0 if op == "NOT" else p["B"],
                    p["S"] if op == "MUX" else 0]

    if len(memories) != 2 or not all(flops.values()):
        raise ValueError("expected two SRAMs and both clock edges")
    # A single forward pass settles all combinational logic between sampled edges.
    order = graphlib.TopologicalSorter({y: gate[2:] for y, gate in gates.items()})
    logic = [gates[y] for y in order.static_order() if y in gates]
    groups = (logic, flops["rise"], flops["fall"], memories)
    data = bytearray()
    for group in groups:
        words = [word for entry in group for word in entry]
        data.extend(struct.pack(f">{len(words) + 1}i", len(words), *words))
    return bytes(data), tuple(map(len, groups))


def programs():
    images = {name: compile_venue(name).image for name in ("fill", "cancel")}
    a, b = images["fill"], images["cancel"]
    left, right = (parse_image_v2(image)[1] for image in (a, b))
    different = [i for i, (x, y) in enumerate(zip(left, right)) if x != y]
    if len(a) != len(b) or len(left) != len(right) or different != [15]:
        raise ValueError("expected the same venue with one change in row 15")
    # Compare the entire images too, including headers, machine configs and classifier.
    changes = sum(bin(x ^ y).count("1") for x, y in zip(a, b))
    row_changes = sum(bin(x ^ y).count("1") for x, y in zip(left[15], right[15]))
    if changes != row_changes or changes != 5:
        raise ValueError("expected exactly five changed bits, all in row 15")
    images["racer"] = compile_racer().image
    return images


def assets():
    top = json.loads(NETLIST.read_text())["modules"][TOP]
    circuit, counts = encode(top)
    print("Proteus: %d gates, %d rising and %d falling registers, %d SRAMs" % counts)
    return {"circuit": circuit, **programs()}


def main():
    artifacts = assets()
    RESOURCES.mkdir(parents=True, exist_ok=True)
    for name, data in artifacts.items():
        path = RESOURCES / name
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
        print(f"  {name}: {len(data):,} bytes")


if __name__ == "__main__":
    main()
