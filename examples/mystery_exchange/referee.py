# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Private challenge generator and Icarus reference hardware, outside the learner.

The reference gets the six clips and six priority bits over a private pipe at
startup. Queries send only commands. Replies are full sampled TX symbols.
"""

import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import subprocess
import tempfile
import time

RTL = Path(__file__).with_name("rtl")


def generate():
    rng = secrets.SystemRandom()

    def clips():
        a, b = sorted(rng.sample(range(1, 10), 2))
        return [10 * a, 10 * (b - a), 10 * (10 - b)]

    return dict(clips=[clips(), clips()],
                ties=["".join(rng.choice("FC") for _ in range(3)) for _ in range(2)],
                nonce=secrets.token_hex(16))


def validate(card):
    if not isinstance(card, dict) or set(card) != {"clips", "ties", "nonce"}:
        raise ValueError("expected a card containing clips, ties and a nonce")
    clips, ties, nonce = card["clips"], card["ties"], card["nonce"]
    if not isinstance(clips, list) or len(clips) != 2:
        raise ValueError("expected clip schedules for two orders")
    for amounts in clips:
        if (not isinstance(amounts, list) or len(amounts) != 3
                or any(type(n) is not int or n <= 0 or n % 10 for n in amounts) or sum(amounts) != 100):
            raise ValueError("each order needs three positive 10-share multiples totaling 100")
    if not isinstance(ties, list) or len(ties) != 2 or any(
            not isinstance(s, str) or len(s) != 3 or set(s) - set("FC") for s in ties):
        raise ValueError("each order needs three tie preferences, F or C")
    if not isinstance(nonce, str) or len(nonce) != 32 or set(nonce) - set("0123456789abcdefABCDEF"):
        raise ValueError("expected 32 hexadecimal characters for the private nonce")


def encode(card):
    validate(card)
    return (json.dumps(card, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def commitment(card):
    return hashlib.sha256(encode(card)).hexdigest()


class Teacher:
    """Live reference. A query begins at reset. Individual actions retain state."""

    def __init__(self, card):
        validate(card)
        clips = card["clips"][0] + card["clips"][1]
        ties = "".join(card["ties"])
        # Program the reference's fixed input straps. None of its state is read.
        bits = sum((n // 10) << (4 * i) for i, n in enumerate(clips))
        policy = sum((c == "F") << i for i, c in enumerate(ties))
        self._settings = b"%06x %02x" % (bits, policy)
        self._proc = None

    def __enter__(self):
        if self._proc is not None:
            raise RuntimeError("reference is already running")
        with tempfile.TemporaryDirectory(prefix="mystery-venue-") as work:
            path = Path(work) / "probe.vvp"
            subprocess.run(["iverilog", "-g2012", "-s", "probe", "-o", path,
                            RTL / "venue.sv", RTL / "probe.sv"], check=True, timeout=30)
            self._proc = subprocess.Popen(["vvp", path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, bufsize=0)
            try:
                if self._line(self._settings) != b"READY":
                    raise RuntimeError("the reference did not start")
            except BaseException:
                self.close()
                raise
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        proc, self._proc = self._proc, None
        if proc is not None:
            proc.stdin.close()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            finally:
                proc.stdout.close()

    def _line(self, commands):
        # Bound each request and collect its response before the next write.
        # Raw pipes avoid a buffered readline blocking past the deadline.
        p = self._proc
        if p is None:
            raise RuntimeError("use Teacher inside a with block")
        if p.stdin.write(commands + b"\n") != len(commands) + 1:
            raise RuntimeError("incomplete command to reference")
        deadline = time.monotonic() + 10
        line = bytearray()
        while not line.endswith(b"\n"):
            wait = max(0.0, deadline - time.monotonic())
            if not select.select([p.stdout], [], [], wait)[0]:
                raise TimeoutError("reference stopped answering")
            data = os.read(p.stdout.fileno(), 4096)
            if not data or len(line) + len(data) > 4096:
                raise RuntimeError("invalid response from reference: %r" % line[:128])
            line.extend(data)
        return bytes(line[:-1])

    def _frames(self, commands):
        frames = []
        for start in range(0, len(commands), 128):
            part = commands[start:start + 128]
            reply = self._line(part)
            if len(reply) != 3 * (len(part) - part.count(b"!")):
                raise RuntimeError("reference lost framing: %r" % reply[:128])
            for i in range(0, len(reply), 3):
                frame = int(reply[i:i + 3], 16)
                if frame & ~0x1FE != 0x200:
                    raise ValueError("invalid start or stop bit in reference response")
                frames.append(frame)
        return frames

    def reset(self):
        self._frames(b"!")

    def step(self, order, offset):
        if type(order) is not int or order not in (1, 2) or type(offset) is not int or not -16 <= offset <= 16:
            raise ValueError("expected order 1 or 2 and a cancel offset from -16 to +16")
        return self._frames(bytes([50 + (order - 1) * 33 + offset]))[0] >> 1 & 255

    def replay(self):
        return self._frames(b"d")[0] >> 1 & 255

    def signals(self, word):
        """Reset and return each 8N1 symbol, with the start bit in bit zero.

        Per order the three symbols are cancel early, tie and cancel late.
        Their offsets are -1, 0 and +1. No information about the card is
        returned other than the bits observed at the TX pin.
        """
        commands = bytearray(b"!")
        for symbol in word:
            if type(symbol) is not int or not 0 <= symbol < 6:
                raise ValueError("expected symbols 0 through 5")
            commands.append(b"123RST"[symbol])
        return self._frames(bytes(commands))

    def query(self, word):
        return bytes(frame >> 1 & 255 for frame in self.signals(word))
