# SPDX-FileCopyrightText: © 2026 Ken Pettit (ihp-um-janestreet-prism, Apache-2.0)
# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""
Cut the phantom Metal4 out of an IHP SRAM's LEF.

The LEF puts one obstruction across the gap between the VDD! and VDDARRAY! pieces of every supply column
(y 39.085 to 45.205 on the 512x32). The GDS has no metal there. Our power stripes feed both pieces, so each one
crosses the gap by design. OpenROAD 26Q4, in LibreLane 3.1.0.dev6 and later, checks power shapes against macro
obstructions and reports every crossing as a short (PSM-0043, then PSM-0069 stops the flow).

trim() removes only the parts of an obstruction that fill such a gap: same layer, one supply pin ending at or
below its bottom edge and another starting at or above its top edge, over the same x range. Pins and all other
obstructions stay.
Adapted from trim_sram_lef.py in Ken Pettit's ihp-um-janestreet-prism.

    python3 librelane_plugin_proteus/trim_sram_lef.py in.lef out.lef
"""
import re
import sys

TOLERANCE = 0.005  # um, one manufacturing grid step


def _rects(section, layer):
    """The (x1, y1, x2, y2) of every RECT on a layer in one PIN section."""
    found, current = [], None
    for line in section.splitlines():
        words = line.split()
        if words[:1] == ["LAYER"]:
            current = words[1].rstrip(";")
        elif words[:1] == ["RECT"] and current == layer:
            found.append(tuple(float(w) for w in words[1:5]))
    return found


def trim(text, layer="Metal4"):
    """The LEF without the phantom metal, and the (x1, x2) of each gap that was cut."""
    pins = []
    for name, body in re.findall(r"^\s*PIN\s+(\S+)\s*\n(.*?)^\s*END\s+\1\s*$", text, re.S | re.M):
        if re.search(r"^\s*USE\s+(POWER|GROUND)\s*;", body, re.M):
            pins += _rects(body, layer)
    obs = re.search(r"^\s*OBS\s*\n(.*?)^\s*END\s*$", text, re.S | re.M)
    if not obs:
        return text, []

    def near(a, b):
        return abs(a - b) <= TOLERANCE

    lines, cuts, current = [], [], None
    for line in obs.group(1).splitlines(keepends=True):
        words = line.split()
        if words[:1] == ["LAYER"]:
            current = words[1].rstrip(";")
        if words[:1] != ["RECT"] or current != layer:
            lines.append(line)
            continue
        x1, y1, x2, y2 = (float(w) for w in words[1:5])
        gaps = sorted(
            (low[0], low[2])
            for low in pins
            for high in pins
            if low[3] <= y1 + TOLERANCE and high[1] >= y2 - TOLERANCE
            and near(low[0], high[0]) and near(low[2], high[2]) and low[0] >= x1 - TOLERANCE and low[2] <= x2 + TOLERANCE
        )
        if not gaps:
            lines.append(line)
            continue
        cuts += gaps
        left = x1
        indent = line[: len(line) - len(line.lstrip())]
        for a, b in gaps + [(x2, x2)]:
            if a > left + TOLERANCE:
                lines.append(f"{indent}RECT {left:.3f} {words[2]} {a:.3f} {words[4]} ;\n")
            left = max(left, b)
    if not cuts:
        return text, []
    return text[: obs.start(1)] + "".join(lines) + text[obs.end(1):], cuts


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf8") as f:
        trimmed, gaps = trim(f.read())
    with open(sys.argv[2], "w", encoding="utf8") as f:
        f.write(trimmed)
    print(f"{len(gaps)} supply gaps cut")
