# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Recognize exact weight constraints and pair exclusions with decision diagrams."""

from collections import defaultdict
from functools import lru_cache
from itertools import combinations


def indices(mask):
    return [i for i in range(mask.bit_length()) if mask >> i & 1]


class Diagrams:
    """Reduced, ordered binary decision diagrams for small individual factors."""

    def __init__(self, graph):
        self.nodes = [(-1, 0, 0), (-1, 1, 1)]
        self.unique = {}
        self.neg = {0: 1, 1: 0}
        self.joins = {}

        @lru_cache(None)
        def convert(n):
            if n < 0:
                return self.invert(convert(-n))
            if n == 1:
                return 1
            if graph.ops[n] is None:
                return self.node(n-2, 0, 1)
            a, b = graph.ops[n]
            return self.join(convert(a), convert(b))

        self.convert = convert

    def node(self, variable, low, high):
        if low == high:
            return low
        key = (variable, low, high)
        if key not in self.unique:
            if len(self.nodes) >= 500000:
                raise ValueError("decision diagram budget exhausted")
            self.unique[key] = len(self.nodes)
            self.nodes.append(key)
        return self.unique[key]

    def invert(self, n):
        if n not in self.neg:
            x, a, b = self.nodes[n]
            other = self.node(x, self.invert(a), self.invert(b))
            self.neg[n], self.neg[other] = other, n
        return self.neg[n]

    def join(self, a, b):
        if a == b or b == 1 or a == 0:
            return a
        if a == 1 or b == 0:
            return b
        key = (a, b)
        if key not in self.joins:
            x, lo, hi = self.nodes[a]
            y, off, on = self.nodes[b]
            if x < y:
                x, lo, hi = y, a, a
            if x > y:
                off, on = b, b
            self.joins[key] = self.node(x, self.join(lo, off), self.join(hi, on))
        return self.joins[key]

    def weight(self, root, positions):
        # All prefixes of equal weight must give the same residual function.
        # The terminal layer then tells us which weights are accepted.
        levels = [root]
        for i in reversed(positions):
            new = []
            for n in levels:
                v, low, high = self.nodes[n]
                if v != i:
                    low = high = n
                if not new:
                    new.append(low)
                if new[-1] != low:
                    return None
                new.append(high)
            levels = new
        if levels.count(1) == 1 and all(n <= 1 for n in levels):
            return levels.index(1)
        return None

    def value(self, n, bits):
        while n > 1:
            v, low, high = self.nodes[n]
            n = high if bits >> v & 1 else low
        return n

    def exclusions(self, root, positions):
        # Pair probes propose clauses. Canonical node equality checks that
        # their conjunction is the whole function, including denser inputs.
        rebuilt, pairs = 1, []
        for i, j in combinations(positions, 2):
            if not self.value(root, (1 << i) | (1 << j)):
                rebuilt = self.join(rebuilt, self.node(j, 1, self.node(i, 1, 0)))
                pairs.append((i, j))
        if rebuilt != root:
            raise ValueError("unrecognized factor, refusing to approximate")
        return pairs


def extract(graph, signal):
    groups = defaultdict(list)
    for n in graph.factors(signal):
        groups[graph.support[abs(n)]].append(n)
    dd = Diagrams(graph)
    counts, forbidden = [], []
    count_terms, pair_terms = [], []
    for mask, terms in sorted(groups.items()):
        root = 1
        for term in terms:
            root = dd.join(root, dd.convert(term))
        positions = indices(mask)
        target = dd.weight(root, positions)
        if target is not None:
            counts.append((positions, target))
            count_terms.extend(terms)
        else:
            forbidden.extend(dd.exclusions(root, positions))
            pair_terms.extend(terms)
    return counts, sorted(set(forbidden)), graph.conjunction(count_terms), graph.conjunction(pair_terms)
