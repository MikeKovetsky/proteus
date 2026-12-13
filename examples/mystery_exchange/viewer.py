# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Derive the offline replay from the captured sessions only."""

import json
from pathlib import Path

from . import gateway


def annotate(trace):
    events = [frame["event"] for frame in trace]
    tape = []
    for i, frame in enumerate(trace, 1):
        positions = {c: gateway.position(events[:i], c) for c in ("correct", *gateway.FAULTS)}
        tape.append(dict(**frame, decoded=gateway.decode(frame["event"]), positions=positions))
    return tape


def render(folder, report, accounts=None):
    data = {k: report[k] for k in ("receipt", "receipt_sha256", "proof", "events", "matrix", "mutation")}
    data["fork"] = [annotate(tape) for tape in report["fork"]]
    data["witnesses"] = {name: dict(case, trace=annotate(case["trace"]))
                         for name, case in report["witnesses"].items()}
    data["accounts"] = accounts
    text = json.dumps(data, separators=(",", ":"), sort_keys=True).replace("<", "\\u003c")
    template = Path(__file__).with_name("replay.html.in").read_text(encoding="utf-8")
    (folder / "replay.html").write_text(template.replace("__EVIDENCE__", text), encoding="utf-8")
