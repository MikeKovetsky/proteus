# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Write dist/beside-data.js: one learned SPI copy at work beside its original, caught, and corrected.

Every byte comes from the pins of an RTL simulation. MISO (P2) carries the original's answer and P5 the copy's,
both read as SCK rises. The device is the one `python3 -m learn shadow` shows first.

    source ~/oss-cad-suite/environment
    python3 examples/trading-floor/beside_data.py          write it (about two minutes)
    python3 examples/trading-floor/beside_data.py --check  compare a fresh run with the file"""

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from learn.lab import board, families, jail, judge, shadow  # noqa: E402

FAMILY, NUMBER = "spi untraced", 0
OUT = HERE / "dist" / "beside-data.js"
SCK, MOSI, MISO, CS, COPY = 1, 2, 4, 8, 1 << shadow.PREDICT


def heard(records):
    """Per transaction, [what the controller sent, the original's answer, the copy's], a list of bytes each."""
    out, bits, last = [], [], None
    for _, line, *_ in records:
        if last is not None:
            if last & CS and not line & CS:
                bits = []
            if not line & CS and line & SCK and not last & SCK:
                bits.append(line)
            if line & CS and not last & CS and bits:
                rows = []
                for pin in (MOSI, MISO, COPY):
                    ones = "".join("1" if bit & pin else "0" for bit in bits)
                    rows.append(["%02X" % int(ones[i:i + 8], 2) for i in range(0, len(ones), 8)])
                out.append(rows)
        last = line
    return out


def shown(on, table, result, coming):
    on.plug(table)
    if not on.load(result["shadow"]["image"]):
        raise SystemExit("the shadow does not load")
    control = judge.CONTROLLER["spi"](on, result["shadow"]["khz"])
    control.reset()
    on.log(True)
    for transaction in coming:
        for s in transaction:
            control.op(s)
    records = on.records()
    on.log(False)
    on.far(0, 0)
    return heard(records)


def main():
    seed = families.seed(FAMILY, NUMBER)
    part, table = families.part(FAMILY, NUMBER), families.device(FAMILY, NUMBER)
    with board.Board("spi", 7) as on:
        on.plug(table)
        told = {"bus": "spi", "seed": seed % 100000 + 1, "shadow": 1}
        first = jail.learn(on, told)
        caught = shadow.beside(on, table, first, shadow.traffic(part, random.Random(seed)))
        second = jail.learn(on, dict(told, seen=caught["conversations"]))
        quiet = shadow.beside(on, table, second, shadow.traffic(part, random.Random(seed)))
        verdict = judge.judge(on, table, second)["verdict"]
        coming = []
        for transaction in shadow.traffic(part, random.Random(seed)):
            coming.append(transaction)
            if len(coming) == caught["flagged"]:
                break
        before, after = shown(on, table, first, coming), shown(on, table, second, coming)
    if [row[:2] for row in before] != [row[:2] for row in after]:
        raise SystemExit("the two runs do not show the same conversation")
    wrong = [i + 1 for i, (_, device, copy) in enumerate(before) if device != copy]
    if wrong != [caught["flagged"]] or any(device != copy for _, device, copy in after):
        raise SystemExit("the pins do not tell the story of the monitor")
    if caught["outcome"] != shadow.CAUGHT or quiet["outcome"] != shadow.QUIET or verdict != judge.EXACT:
        raise SystemExit("the run did not end as shown")
    data = {
        "khz": first["shadow"]["khz"], "flagged": caught["flagged"], "quiet": quiet["transactions"],
        "states": [first["stats"]["states"], second["stats"]["states"]],
        "queries": [first["stats"]["queries"], second["stats"]["queries"]],
        "events": len(caught["conversations"][-1]), "verdict": verdict,
        "rows": [[sent, device, copy, fixed] for (sent, device, copy), (_, _, fixed) in zip(before, after)],
    }
    text = "// Made by beside_data.py from pins in an RTL simulation.\nwindow.BESIDE = %s;\n" % json.dumps(data)
    if "--check" in sys.argv[1:]:
        if OUT.read_text() != text:
            raise SystemExit("a fresh run differs from %s" % OUT.name)
        print("the page's data matches a fresh run")
        return
    OUT.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
