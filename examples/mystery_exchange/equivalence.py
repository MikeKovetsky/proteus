# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Read a learned table, then check it against the revealed rules independently."""

from collections import deque

from .gateway import decode


def run(rows, actions):
    q = previous = 0
    events = []
    for a in actions:
        if a != 6:
            q, previous = rows[q][a]
        events.append(previous)
    return events, q


def reach(rows):
    paths = {0: []}
    queue = deque([0])
    while queue:
        state = queue.popleft()
        for a, (target, _) in enumerate(rows[state]):
            if target not in paths:
                paths[target] = paths[state] + [a]
                queue.append(target)
    if len(paths) != len(rows):
        raise ValueError("unreachable learned state")
    return paths


def read_rules(rows):
    """Query only the learned machine. No settings from the fixture enter here."""
    clips, ties = [], []
    for order, base in enumerate((0, 3), start=1):
        q, amounts, policy = 0, [], ""
        for rev in range(1, 4):
            cancel, together, match = rows[q][base:base + 3]
            if together not in (cancel, match) or cancel == match:
                raise ValueError("ambiguous simultaneous response")
            event = decode(match[1])
            if (event["order"], event["revision"], event["kind"]) != (order, rev, "fill"):
                raise ValueError("expected an execution when match arrives first")
            amounts.append(event["qty"])
            policy += "F" if together == match else "C"
            q = match[0]
        clips.append(amounts)
        ties.append(policy)
    return dict(clips=clips, ties=ties)


def contract(card, progress, action):
    """Direct post-reveal specification, separate from the Verilog and the learner."""
    i, relative = divmod(action, 3)
    revision = progress[i]
    if revision == 3:
        return progress, i << 7
    amounts = card["clips"][i]
    cancel = relative == 0 or (relative == 1 and card["ties"][i][revision] == "C")
    shares = sum(amounts[revision:]) if cancel else amounts[revision]
    after = list(progress)
    after[i] = 3 if cancel else revision + 1
    byte = (i << 7) + ((revision + 1) << 5) + 16 * int(cancel) + shares // 10
    return tuple(after), byte


def prove(card, rows):
    """Walk the product from reset across all finite race histories.

    Replay is a separate specified register. Examine it in the hardware suite.
    The model proof here only covers the six order/race symbols.
    """
    initial = ((0, 0), 0)
    seen, queue = {initial}, deque([initial])
    while queue:
        progress, state = queue.popleft()
        for action, (target, actual) in enumerate(rows[state]):
            after, expected = contract(card, progress, action)
            if actual != expected:
                raise ValueError("learned transition disagrees with reveal at %s symbol %d" % (progress, action))
            pair = (after, target)
            if pair not in seen:
                seen.add(pair)
                queue.append(pair)
    # Cancel both remaining orders. The two responses distinguish every
    # pair of progress states. This is also a black-box successor check.
    ids = {tuple(run(rows, path + [0, 3])[0][-2:]) for path in reach(rows).values()}
    if not len(rows) == len(seen) == len(ids) == 16:
        raise ValueError("incomplete or nonminimal venue")
    return dict(pairs=len(seen), transitions=6 * len(seen), distinct_signatures=len(ids))


def audit_queries(rows, stats, log):
    total = 0
    pairs = set()
    for query, reply in log:
        word = bytes.fromhex(query)
        if any(a >= 6 for a in word) or bytes(run(rows, word)[0]).hex() != reply:
            raise ValueError("learned model contradicts recorded UART response")
        q = 0
        for a, b in zip(word, word[1:]):
            pairs.add((q, a, b))
            q = rows[q][a][0]
        total += len(word)
    if (stats["states"], stats["queries"], stats["frames"]) != (len(rows), len(log), total):
        raise ValueError("incomplete query log")
    if not rows or len(pairs) != 36 * len(rows):
        raise ValueError("missing two-action probe from a learned state")
