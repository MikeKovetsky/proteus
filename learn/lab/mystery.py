# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Referee side only. A private card specifies a resettable SPI peripheral.

The card and the controller never enter the isolated learner. The same card
can be used to build a standalone RP2040 target or to plug into the RTL lab.
"""

import hashlib
import json
import secrets


def generate(message=None, codes=None):
    rng = secrets.SystemRandom()
    if message is None:
        message = "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
    if codes is None:
        codes = rng.sample(range(256), 6)
    if not 5 <= len(codes) <= 7:
        raise ValueError("expected 2 to 4 key bytes followed by read, status and clear")
    # Four independently chosen address lines matter, the rest are aliases.
    mask = sum(1 << bit for bit in rng.sample(range(8), 4))
    card = dict(message=message, key=codes[:-3], read=codes[-3], status=codes[-2], clear=codes[-1],
                mask=mask, labels=rng.sample(range(255), len(codes) - 2), nonce=secrets.token_hex(16))
    validate(card)
    return card


def validate(card):
    key, labels = card["key"], card["labels"]
    if not isinstance(key, list) or not isinstance(labels, list) or not isinstance(card["message"], str):
        raise ValueError("expected key and label lists and an ASCII message")
    codes = key + [card["read"], card["status"], card["clear"]]
    if not 2 <= len(key) <= 4 or len(set(codes)) != len(codes) or any(
            type(x) is not int or not 0 <= x <= 255 for x in codes):
        raise ValueError("choose 2 to 4 key bytes plus read, status and clear, all distinct")
    if len(labels) != len(key) + 1 or len(set(labels)) != len(labels) or any(
            type(x) is not int or not 0 <= x < 255 for x in labels):
        raise ValueError("one distinct non-FF status byte per mode is required")
    if not 1 <= len(card["message"]) <= 8 or any(not 32 <= ord(x) < 127 for x in card["message"]):
        raise ValueError("message must contain 1 to 8 printable ASCII characters")
    if len(bytes.fromhex(card["nonce"])) != 16:
        raise ValueError("expected a 128-bit nonce")
    if type(card["mask"]) is not int or not 0 <= card["mask"] <= 255 or bin(card["mask"]).count("1") != 4:
        raise ValueError("the read mask must select four address lines")


def encode(card):
    validate(card)
    return (json.dumps(card, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def commitment(card):
    return hashlib.sha256(encode(card)).hexdigest()


def header(card):
    def array(name, data):
        return "static const uint8_t %s[] = {%s};\n" % (name, ", ".join(str(x) for x in data))

    validate(card)
    return ("// Private RP2040 challenge. Keep off the learner machine.\n"
            + array("key", card["key"]) + array("labels", card["labels"])
            + array("message", card["message"].encode("ascii"))
            + "enum { READ = %(read)d, MASK = %(mask)d, STATUS = %(status)d, CLEAR = %(clear)d };\n" % card)


class Peripheral:
    name = "mystery"

    def __init__(self, card):
        validate(card)
        self.card = card

    def reset(self):
        return 0, None

    def select(self, state):
        return state[0], None

    def sends(self, state):
        pending = state[1]
        return pending[0] if pending else 0xFF

    def byte(self, state, x):
        q, pending = state
        if pending is not None:
            return q, pending[1:]
        c = self.card
        if x == c["status"]:
            return q, bytes([c["labels"][q]])
        if x == c["clear"]:
            return 0, b""
        if q == len(c["key"]):
            if (x & c["mask"]) == (c["read"] & c["mask"]):
                return 0, c["message"].encode("ascii")
        elif x == c["key"][q]:
            return q + 1, b""
        return q, b""

    def deselect(self, state):
        return state[0], None
