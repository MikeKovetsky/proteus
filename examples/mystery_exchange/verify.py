# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Run identical order schedules against the independent venue and its replacement."""

import hashlib
from itertools import product

from bakeoff.cand_table import entry
from examples.adversarial_exchange.racer import RADIUS

from . import equivalence, gateway, silicon


def symbol(order, offset):
    return 3 * (order - 1) + 1 + (offset > 0) - (offset < 0)


def request(action):
    return (0, 0) if action == 6 else (1 + action // 3, action % 3 - 1)


class Comparison:
    def __init__(self, teacher, pair, rows):
        self.teacher, self.pair, self.rows = teacher, pair, rows
        self.digest = hashlib.sha256()
        self.events = self.resets = 0

    def execute(self, schedule):
        self.teacher.reset()
        self.pair.reset()
        self.resets += 1
        self.digest.update(b"\xff")
        q = last = 0
        trace = []
        for order, offset in schedule:
            if order:
                q, last = self.rows[q][symbol(order, offset)]
                actual = self.pair.step(order, offset)
                original = self.teacher.step(order, offset)
            else:
                actual = self.pair.replay()
                original = self.teacher.replay()
            if original != last or original != actual["event"]:
                raise ValueError("wire mismatch on %s at step %d: teacher %02x, table %02x, chip %02x" %
                                 (schedule, len(trace), original, last, actual["event"]))
            self.events += 1
            self.digest.update(bytes([order, offset + RADIUS, original]))
            trace.append(dict(order=order, offset=offset, original=original, state=q, **actual))
        return trace

    def matrix(self):
        # For every reachable learned state and every timing, verify the
        # output and the successor signature both with and without a resend.
        count = 0
        for path in equivalence.reach(self.rows).values():
            prefix = [request(a) for a in path]
            for order in (1, 2):
                for offset in range(-RADIUS, RADIUS + 1):
                    race = prefix + [(order, offset)]
                    suffix = [(1, -1), (2, -1)]
                    self.execute(race + suffix)
                    self.execute(race + [(0, 0)] + suffix)
                    count += 1
        return dict(races=count, held_out=count - 6 * len(self.rows),
                    wire_events=self.events, sessions=self.resets, sha256=self.digest.hexdigest())

    def short_words(self):
        # Recheck all 399 independent histories, including every shorter
        # candidate the host search ruled out. Keep the actual wire bytes.
        corpus = []
        for n in range(1, gateway.SHORT_LIMIT + 1):
            for actions in product(range(7), repeat=n):
                trace = self.execute([request(a) for a in actions])
                events = [t["event"] for t in trace]
                position = sum(gateway.decode(t["event"])["qty"] for t in trace
                               if t["order"] and gateway.decode(t["event"])["kind"] == "fill")
                if gateway.position(events) != position:
                    raise ValueError("reference ledger disagrees with actual fills")
                corpus.append(dict(actions=list(actions), events=events, expected=position))
        return corpus

    def examples(self):
        witnesses = gateway.find(self.rows)
        for name, w in witnesses.items():
            trace = self.execute([request(a) for a in w["actions"]])
            events = [t["event"] for t in trace]
            if (events != w["events"] or gateway.position(events, name) != w["actual"]
                    or gateway.position(events) != w["expected"] or w["actual"] == w["expected"]):
                raise ValueError("witness did not reproduce on the replacement")
            w["trace"] = trace
        # One isolated change: move the second cancel across the match.
        # The first match, retransmission and last cancel are held fixed.
        fork = [self.execute([(1, 1), (1, delta), (0, 0), (1, -1)])
                for delta in range(-RADIUS, RADIUS + 1)]
        return witnesses, fork


def one_bit(image, expected):
    """Corrupt one immediate in packed SRAM. Require a valid but different UART byte."""
    _, entries, _ = entry.parse_image_v2(image)
    for i, pair in enumerate(entries):
        fields = dict(zip(entry.FIELDS, entry.unpack(*pair)))
        if (fields["src"], fields["dst"], fields["imm"]) != (entry.SRC_IMM, entry.DST_N, expected):
            continue
        pos = len(image) - entry.ENTRY_BYTES * (len(entries) - i) + 4
        broken = bytearray(image)
        broken[pos] ^= 1
        with silicon.Pair(bytes(broken)) as replacement:
            replacement.reset()
            capture = replacement.step(1, 1)
        if capture["event"] == expected ^ 1:
            return dict(row=i, bit=32, expected=expected, observed=capture["event"], trace=capture)
    raise ValueError("the controller did not detect the single-bit mutation")


def check(teacher, rows, image):
    with silicon.Pair(image) as pair:
        lab = Comparison(teacher, pair, rows)
        matrix = lab.matrix()
        corpus = lab.short_words()
        witnesses, fork = lab.examples()
        return dict(matrix=matrix, corpus=corpus, witnesses=witnesses, fork=fork,
                    mutation=one_bit(image, rows[0][2][1]), events=lab.events,
                    sessions=lab.resets, sha256=lab.digest.hexdigest())
