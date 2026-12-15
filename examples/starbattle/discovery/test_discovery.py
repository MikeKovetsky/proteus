# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Small independent circuits for recovery, rejection and lowering tests."""

from itertools import product
import unittest

from bakeoff.cand_table.compiler import compile_text
from ..stream import emit
from .circuit import Graph
from .factors import extract
from .recover import analyze
from .schedule import schedule


def other_circuit():
    """A 25-bit device with a different mask, population and forbidden gap."""
    graph = Graph(25)
    v = graph.inputs
    both = graph.both

    def mux(flag, hi, lo):
        return -both(-both(flag, hi), -both(-flag, lo))

    def one(group):
        none, single = 1, -1
        for bit in group:
            single = mux(bit, none, single)
            none = both(-bit, none)
        return single

    masks = [v[i:i+5] for i in range(0, 25, 5)] + [v[i::5] for i in range(5)]
    masks += [[v[5*r + (i-r) % 5] for r in range(5)] for i in range(5)]
    groups = graph.conjunction(one(m) for m in masks)
    spacing = graph.conjunction(-both(a, b) for a, b in zip(v, v[6:]))
    win = both(groups, spacing)
    empty = graph.conjunction(-x for x in v)
    full = graph.conjunction(v)
    # Distinct first characters and a held success bit, no string constants.
    graph.outputs = [(-1,) * 9] * 29
    graph.outputs.append((empty, full, groups, win, -1, -1, -1, -1, win))
    graph.outputs.extend([(-1,) * 8 + (win,)] * 30)
    return graph


class TestDiscovery(unittest.TestCase):
    def test_different_device(self):
        model, evidence = analyze(other_circuit(), 25, 31)
        code = schedule(model)
        self.assertEqual((code.block, code.target, code.lane_target, code.group_target), (5, 1, 1, 1))
        self.assertEqual(code.lags, {6: "any"})
        self.assertEqual(code.groups, [(i//5 + i%5) % 5 for i in range(25)])
        self.assertEqual(code.replies["pass"][0], 268)
        self.assertEqual(evidence["distinct_replies"], 5)
        self.assertLessEqual(compile_text(emit(code)).entries, 512)

    def test_hidden_extra_bit(self):
        graph = other_circuit()
        graph.outputs[-1] = (graph.inputs[0], *graph.outputs[-1][1:])
        with self.assertRaisesRegex(ValueError, "nonconstant response"):
            analyze(graph, 25, 31)

    def test_pair_probes_are_not_proof(self):
        graph = Graph(4)
        a, b, c, d = graph.inputs
        # No singleton or pair exposes the forbidden triple.
        signal = -graph.conjunction([a, b, c])
        with self.assertRaisesRegex(ValueError, "unrecognized factor"):
            extract(graph, signal)

    def test_truth_table(self):
        graph = Graph(6)
        a, b, c, d, e, f = graph.inputs
        signal = graph.conjunction([-graph.both(a, b), -graph.both(d, e), -graph.both(b, f)])
        counted, pairs, _, _ = extract(graph, signal)
        self.assertFalse(counted)
        graph.outputs = [(signal,)]
        for row in product((False, True), repeat=6):
            self.assertEqual(graph.outputs_for(row)[0], not any(row[i] and row[j] for i, j in pairs))
