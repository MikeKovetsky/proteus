#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate the mod's block textures, block models, blockstates and names.

Standard library only. Run from anywhere; writes into ../src/main/resources/assets/proteus.
The output is committed, so building the mod never runs this script.
"""
import json
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "src/main/resources/assets/proteus"

FONT = {
    "A": ["010", "101", "111", "101", "101"], "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"], "D": ["110", "101", "101", "101", "110"],
    "E": ["111", "100", "110", "100", "111"], "F": ["111", "100", "110", "100", "100"],
    "I": ["111", "010", "010", "010", "111"], "K": ["101", "101", "110", "101", "101"],
    "L": ["100", "100", "100", "100", "111"], "M": ["101", "111", "111", "101", "101"],
    "N": ["110", "101", "101", "101", "101"], "O": ["010", "101", "101", "101", "010"],
    "P": ["110", "101", "110", "100", "100"], "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"], "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"], "V": ["101", "101", "101", "101", "010"],
    "W": ["101", "101", "111", "111", "101"], "X": ["101", "101", "010", "101", "101"],
    "Y": ["101", "101", "010", "010", "010"], "!": ["010", "010", "010", "000", "010"],
    "+": ["000", "010", "111", "010", "000"], "-": ["000", "000", "111", "000", "000"],
    "0": ["111", "101", "101", "101", "111"], "1": ["010", "110", "010", "010", "111"],
    "2": ["110", "001", "010", "100", "111"], "3": ["110", "001", "010", "001", "110"],
    "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "110", "001", "110"],
    "6": ["011", "100", "111", "101", "111"], "7": ["111", "001", "010", "010", "010"],
    "8": ["111", "101", "111", "101", "111"], "9": ["111", "101", "111", "001", "110"],
    " ": ["000"] * 5,
}


def png(path, pixels):
    """pixels: 16 rows of 16 (r, g, b) tuples."""
    raw = b"".join(b"\x00" + b"".join(struct.pack("BBBB", *p, 255) for p in row) for row in pixels)

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 6, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def rgb(h):
    return ((h >> 16) & 255, (h >> 8) & 255, h & 255)


def mix(a, b, t):
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def canvas(fill):
    return [[fill for _ in range(16)] for _ in range(16)]


def border(px, color, width=1):
    for i in range(16):
        for w in range(width):
            px[w][i] = px[15 - w][i] = px[i][w] = px[i][15 - w] = color


def text(px, s, color, y=None, scale=1):
    width = (len(s) * 4 - 1) * scale
    x0 = (16 - width) // 2
    y0 = (16 - 5 * scale) // 2 if y is None else y
    for n, ch in enumerate(s):
        for r, line in enumerate(FONT[ch]):
            for c, bit in enumerate(line):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            px[y0 + r * scale + dy][x0 + (n * 4 + c) * scale + dx] = color


def tile(base, label, on, scale=1, glyph_y=None, edge=None):
    if on:
        fill = mix(base, (255, 255, 255), 0.15)
        px = canvas(fill)
        border(px, mix(base, (255, 255, 255), 0.65))
        text(px, label, (255, 255, 255), glyph_y, scale)
    else:
        fill = mix(base, (12, 14, 20), 0.72)
        px = canvas(fill)
        border(px, edge or mix(base, (12, 14, 20), 0.45))
        text(px, label, mix(base, (20, 20, 24), 0.25), glyph_y, scale)
    return px


def cube(name, texture):
    path = OUT / "models/block" / (name + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"parent": "minecraft:block/cube_all", "textures": {"all": "proteus:block/" + texture}}, indent=2) + "\n")


def blockstate(block, variants):
    path = OUT / "blockstates" / (block + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"variants": {k: {"model": "proteus:block/" + v} for k, v in variants.items()}}, indent=2) + "\n")




def emit(name, px):
    png(OUT / "textures/block" / (name + ".png"), px)
    cube(name, name)


# Must match proteus.mod.Blocks: ten gate ops in Netlist order, then rising and falling flops.
CELLS = [
    ("AN", 0x2F6FD6), ("NA", 0x4058C8), ("AB", 0x38A0E0),
    ("OR", 0x2FAE55), ("NO", 0x1F8A48), ("OB", 0x86C83A),
    ("XO", 0xA050E0), ("XN", 0x7A44C8),
    ("NT", 0xB8BCC8), ("MX", 0xE69A28),
    ("FF", 0xE04040), ("FN", 0xE0409C),
]
variants = {}
for k, (label, color) in enumerate(CELLS):
    for on in (False, True):
        name = "cell_%d_%s" % (k, "on" if on else "off")
        emit(name, tile(rgb(color), label, on))
        variants["kind=%d,lit=%s" % (k, str(on).lower())] = name
blockstate("cell", variants)

# SRAM row: empty, holds data, accessed on the last clock, tie-policy row with data.
MEM = [(0x30343C, None), (0x2AA7B8, "bits"), (0xFFFFFF, "bits"), (0xF2C230, "bits")]
variants = {}
for s, (color, pattern) in enumerate(MEM):
    base = rgb(color)
    px = canvas(mix(base, (10, 10, 14), 0.55 if s == 0 else 0.35))
    border(px, mix(base, (0, 0, 0), 0.6))
    if pattern:
        for y in range(2, 14, 3):
            for x in range(2, 14):
                if (x * 7 + y * 3 + x * y) % 5 < 3:
                    px[y][x] = base if s else px[y][x]
                    px[y + 1][x] = mix(base, (0, 0, 0), 0.3)
    name = "memory_%d" % s
    emit(name, px)
    variants["state=%d" % s] = name
blockstate("memory", variants)

# Pads: ui (host nibbles), uo (status), uio (P0..P7 bus).
PADS = [("UI", 0x4A8CFF), ("UO", 0xFF9A3C), ("IO", 0xF0F0F0)]
variants = {}
for g, (label, color) in enumerate(PADS):
    for on in (False, True):
        name = "pad_%d_%s" % (g, "on" if on else "off")
        px = tile(rgb(color), label, on, glyph_y=6)
        for i in range(4, 12):
            px[2][i] = px[13][i] = (200, 170, 60) if not on else (255, 230, 120)
        emit(name, px)
        variants["group=%d,lit=%s" % (g, str(on).lower())] = name
blockstate("pad", variants)

# Bus lanes P0..P7.
LANES = [0x3CE060, 0xFF4848, 0xFFD23C, 0x9CFF5A, 0xFF5AC8, 0x707880, 0x707880, 0x46E6FF]
LANE_LABEL = ["P0", "P1", "P2", "P3", "P4", "P5", "P6", "P7"]
variants = {}
for n, color in enumerate(LANES):
    base = rgb(color)
    for on in (False, True):
        name = "lane_%d_%s" % (n, "on" if on else "off")
        if on:
            px = canvas(mix(base, (255, 255, 255), 0.1))
            for y in (0, 15):
                for x in range(16):
                    px[y][x] = mix(base, (255, 255, 255), 0.6)
            text(px, LANE_LABEL[n], (255, 255, 255))
        else:
            px = canvas((22, 24, 30))
            for y in range(6, 10):
                for x in range(16):
                    px[y][x] = mix(base, (22, 24, 30), 0.55)
            text(px, LANE_LABEL[n], mix(base, (22, 24, 30), 0.2))
        emit(name, px)
        variants["lane=%d,lit=%s" % (n, str(on).lower())] = name
blockstate("lane", variants)

# Verdict lamps.
LAMPS = [("FIL", 0x40FF70), ("CXL", 0xFF4040), ("ARM", 0xFFD030)]
variants = {}
for c, (label, color) in enumerate(LAMPS):
    for on in (False, True):
        name = "lamp_%d_%s" % (c, "on" if on else "off")
        emit(name, tile(rgb(color), label, on))
        variants["color=%d,lit=%s" % (c, str(on).lower())] = name
blockstate("lamp", variants)

# Operator controls. Two text rows per face.
CONTROLS = [
    ("RUN", ("RDY", "BSY"), 0x30D060),
    ("TIE", ("FIL", "CXL"), 0xF2C230),
    ("RPL", ("OFF", "ON"), 0x46B4FF),
    ("-1", ("-1", "-1"), 0xE0E0E0),
    ("+1", ("+1", "+1"), 0xE0E0E0),
    ("SKY", ("VEW", "VEW"), 0xB080FF),
]
variants = {}
for r, (top, bottoms, color) in enumerate(CONTROLS):
    for on in (False, True):
        name = "control_%d_%s" % (r, "on" if on else "off")
        base = rgb(color)
        px = canvas(mix(base, (16, 16, 20), 0.25 if on else 0.7))
        border(px, mix(base, (255, 255, 255), 0.5) if on else mix(base, (0, 0, 0), 0.3))
        ink = (255, 255, 255) if on else mix(base, (255, 255, 255), 0.4)
        text(px, top, ink, 2)
        text(px, bottoms[1 if on else 0], ink, 9)
        emit(name, px)
        variants["role=%d,lit=%s" % (r, str(on).lower())] = name
blockstate("control", variants)

# Offset dial: -16..+16.
variants = {}
for v in range(33):
    off = v - 16
    label = ("+%d" % off if off > 0 else str(off)) if off else "0"
    base = rgb(0xFF4848 if off < 0 else 0x3CE060 if off > 0 else 0xF2C230)
    px = canvas((18, 20, 26))
    border(px, base)
    text(px, "DT", mix(base, (255, 255, 255), 0.3), 2)
    text(px, label, (255, 255, 255), 9)
    name = "dial_%d" % v
    emit(name, px)
    variants["value=%d" % v] = name
blockstate("dial", variants)

# Installation marker.
px = canvas((20, 22, 30))
border(px, (242, 194, 48), 2)
text(px, "P", (242, 194, 48), None, 2)
emit("marker", px)
blockstate("marker", {"": "marker"})

names = {
    "block.proteus.cell": "Proteus Gate / Register Cell",
    "block.proteus.memory": "Proteus SRAM Row",
    "block.proteus.pad": "Proteus Pad",
    "block.proteus.lane": "Proteus Bus Lane",
    "block.proteus.lamp": "Proteus Verdict Lamp",
    "block.proteus.control": "Proteus Operator Control",
    "block.proteus.dial": "Proteus Offset Dial",
    "block.proteus.marker": "Proteus Installation Marker",
}
(OUT / "lang").mkdir(parents=True, exist_ok=True)
(OUT / "lang/en_us.json").write_text(json.dumps(names, indent=2) + "\n")
print("wrote assets under", OUT)
