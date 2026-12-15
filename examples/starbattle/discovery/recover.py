# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Standalone discovery from gates and framing only. Run in a clean directory."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

if __package__:
    from .circuit import require, unroll
    from .factors import extract
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from circuit import require, unroll
    from factors import extract


def recover(module, width, tail, tie):
    return analyze(unroll(module, width, tail, tie), width, tail)


def signature_classes(graph, width):
    """Enumerate replies by blocking each whole waveform as we find it."""
    blocked, isolated = [], []
    while True:
        values = graph.witness([], blocked)
        if values is None:
            return len(blocked), isolated
        require(len(blocked) < 16, "too many distinct response waveforms")
        diff = graph.differs(graph.outputs_for(values))
        blocked.append(diff)
        # Constant inputs are cheap for the backend to recognize. Only
        # separate one when its waveform belongs to no other request.
        bits = values[:width]
        if len(set(bits)) == 1:
            other = [-n if bit else n for bit, n in zip(bits, graph.inputs)]
            if graph.witness([-d for d in diff], [other]) is None:
                isolated.append(other)


def analyze(graph, width, tail):
    start = len(graph.outputs) - tail
    require(all(n == -1 for row in graph.outputs[:start] for n in row),
            "unsupported early output")
    distinct, isolated = signature_classes(graph, width)
    signal = graph.outputs[start][-1]
    fields, edges, counts, separate = extract(graph, signal)
    pins = graph.inputs[:width]
    # The external frame and the success pin are known. Ask for a successful
    # input, then exclude it. The solution is never used by the compiler.
    witness = graph.witness([signal])
    require(witness is not None, "no accepting input")
    different = [-n if bit else n for bit, n in zip(witness, pins)]
    unique = graph.witness([signal], [different]) is None
    example = "".join("1" if x else "0" for x in witness[:width])

    # Partition the remaining frames by the two recovered predicates.
    # A second SAT call asks whether ANY bit on ANY edge can differ within
    # the class. Fail closed on a counterexample or an undecided query.
    responses = {}
    for name, required, clauses in (
            ("zeros", [-n for n in pins], []),
            ("ones", pins, []),
            ("pass", [counts, separate], isolated),
            ("pair", [counts, -separate], isolated),
            ("count", [-counts, separate], isolated),
            ("both", [-counts, -separate], isolated)):
        values = graph.witness(required, clauses)
        require(values is not None, f"unreachable class {name}")
        reply = graph.outputs_for(values)
        require(graph.witness(required, [*clauses, graph.differs(reply)]) is None,
                f"nonconstant response in class {name}")
        responses[name] = reply[start:]
    require(distinct == len(set(map(tuple, responses.values()))), "uncovered response")
    model = dict(width=width, counts=fields, excluded=edges, responses=responses)
    evidence = dict(unique_success=unique, solution_sha256=hashlib.sha256(example.encode()).hexdigest(),
                    constant_classes=len(responses), distinct_replies=distinct,
                    isolated_constant_inputs=len(isolated))
    return model, evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graph", type=Path)
    parser.add_argument("width", type=int)
    parser.add_argument("tail", type=int)
    parser.add_argument("tie", type=int, choices=[0, 1])
    args = parser.parse_args()
    target = json.loads(args.graph.read_text())["modules"]["puzzle"]
    model, evidence = recover(target, args.width, args.tail, args.tie)
    print(json.dumps(dict(model=model, evidence=evidence), sort_keys=True))
