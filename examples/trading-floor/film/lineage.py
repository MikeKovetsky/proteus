# SPDX-License-Identifier: Apache-2.0
"""Reproduce the two generations in A Copy of a Copy with the film's fixed venue.

Run with the repository on PYTHONPATH. The experiment is deterministic. The
card is public so anyone can check the claims. Only the referee sees it during
discovery. A fresh isolated learner gets a reset/query interface at each pass.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from examples.mystery_exchange import equivalence, probe, referee, silicon, verify

CARD = dict(clips=[[10, 30, 60], [70, 10, 20]], ties=["FFC", "FFC"],
            nonce="2cc84927f3fc36523f703c1dbaf2c9f9")


class OnWire:
    """Adapt the P7 level changes of a simulated Proteus to the UART probe."""

    def __init__(self, pair):
        self.pair = pair

    def signals(self, word):
        self.pair.reset()
        frames = []
        for symbol in word:
            order, delay = divmod(symbol, 3)
            trace = self.pair.step(order + 1, delay - 1)
            # Pair also checks the start, stop, bit period and line stability.
            frame = 0
            for i in range(10):
                sample = trace["start"] + 20 * i + 10
                level = next(v for tick, v in reversed(trace["pins"]) if tick <= sample)
                frame |= ((level >> 7) & 1) << i
            if frame != 512 | (trace["event"] << 1):
                raise ValueError("unexpected serial frame")
            frames.append(frame)
        return frames


def learn(teacher, dest, name):
    rows, stats, log = probe.learn(teacher)
    equivalence.audit_queries(rows, stats, log)
    image = silicon.compile_model(rows).image
    (dest / f"{name}.bin").write_bytes(image)
    (dest / f"{name}.json").write_text(json.dumps([rows, stats, log]))
    print(name, stats, sha256(image).hexdigest(), flush=True)
    return rows, image


def change_tie(rows):
    """Change order one's first tie, for every state of order two."""
    changed = deepcopy(rows)
    for q, path in equivalence.reach(rows).items():
        if all(a >= 3 for a in path):
            changed[q][1] = list(changed[q][0])
    return changed


def repeat(dest, teacher_image, name):
    with silicon.Pair(teacher_image) as pair:
        rows, image = learn(OnWire(pair), dest, name)
    # Compare after the program has been generated. Identical binaries are
    # a property of this fixed case and compiler, not required in general.
    if image != teacher_image:
        raise ValueError("program differs from the film's recorded result")
    return rows, image


def check(dest, name, card, model):
    rows, image = model
    equivalence.prove(card, rows)
    with referee.Teacher(card) as reference:
        result = verify.check(reference, rows, image)
    if (result["events"], result["sessions"]) != (12888, 2547):
        raise ValueError("unexpected comparison coverage")
    (dest / f"{name}-result.json").write_text(json.dumps(result))
    print(name, result["events"], "matched replies in", result["sessions"], "sessions")
    return {k: result[k] for k in ("events", "sessions", "matrix", "sha256")}


def main(dest):
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "card.json").write_bytes(referee.encode(CARD))
    with referee.Teacher(CARD) as original:
        rows, first = learn(original, dest, "A")
    # No reference venue is running during either of the following passes.
    second = repeat(dest, first, "B")
    changed = change_tie(rows)
    modified = silicon.compile_model(changed).image
    if modified == first:
        raise ValueError("intervention did not change the program")
    (dest / "A2.bin").write_bytes(modified)
    new_second = repeat(dest, modified, "B2")

    # Only now compare against the original and a separately configured
    # referee for the changed rule. The latter is NOT the original venue.
    other = deepcopy(CARD)
    other["ties"][0] = "CFC"
    equivalence.prove(other, changed)
    report = {"baseline": check(dest, "B", CARD, second),
              "changed": check(dest, "B2", other, new_second)}
    trials = {}
    for name, image in [("A", first), ("B", second[1]), ("A2", modified), ("B2", new_second[1])]:
        captures = []
        with silicon.Pair(image) as pair:
            for offset in (-1, 0, 1):
                pair.reset()
                captures.append(pair.step(1, offset))
        expected = [58, 58 if name.endswith("2") else 33, 33]
        if [r["event"] for r in captures] != expected:
            raise ValueError(f"unexpected first order results on {name}")
        trials[name] = captures
    report["trials"] = trials
    (dest / "lineage.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Order 1 checked on both generations. Only the tie changed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new output directory")
    main(parser.parse_args().output)
