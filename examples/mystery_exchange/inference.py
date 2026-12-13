# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Isolated learning session. Copied as learn_host.session by probe.py.

The six abstract inputs are the entire alphabet. Every reply is an opaque
octet. This process has no order, quantity, status or arbitration logic.
"""

from .bus import Refused
from .learner import Learner
from .search import Search


class Races:
    def alphabet(self):
        return list(range(6)), []

    def after(self, phase, symbol, reply):
        return 0

    def allows(self, phase, symbol):
        return 0 <= symbol < 6

    def check(self, phase, answers):
        return None

    def encode(self, word, pauses, pause_us):
        return bytes(word)

    def decode(self, word, raw):
        return tuple(raw)


class Coverage(Search):
    def find(self, model):
        self.prepare(model)
        # Repeated actions expose a changed reply even in the one-state
        # hypothesis, where the set of distinguishing suffixes is empty.
        for q in reversed(range(model.n)):
            for a in model.alphabet:
                found = self.test(model, q, (a, a))
                if found:
                    return found
        # Same Wp check as the SPI learner. Here the entire alphabet is
        # explicit. Also probe every two-symbol continuation, including
        # interleavings, so the test doesn't assume independent orders.
        found = self.quick(model)
        if found:
            return found
        for q in range(model.n):
            for a in model.alphabet:
                for b in model.alphabet:
                    found = self.test(model, q, (a, b))
                    if found:
                        return found
        return None


def run(told, link):
    student = Learner(Races(), link, told)
    tests = Coverage(student)
    try:
        model = student.learn(tests)
    except Refused as problem:
        return dict(ok=False, code=problem.code, reason=problem.text)
    return dict(ok=True, rows=[[list(model.step(q, a)) for a in range(6)] for q in range(model.n)],
                stats=dict(states=model.n, queries=student.queries, refinements=student.counterexamples,
                           conformance=tests.tests))
