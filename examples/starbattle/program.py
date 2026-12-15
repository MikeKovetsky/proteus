# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Generate one Proteus program for the Jane Street Star Battle interface."""

from bakeoff.cand_table.compiler import compile_text
from .stream import Schedule, emit

# Serial cell order. Region names are arbitrary. See README for provenance.
REGIONS = (
    "GGGGGIIFEEJ",
    "GGAGGIFFEEJ",
    "GGAIIIIFFEJ",
    "GGAIBBBJFFJ",
    "AGAIBJJJJJJ",
    "AAAIBBBJDDD",
    "IIIIIIBJDKK",
    "IHHHBBBJDKK",
    "IHHCJJJJDKK",
    "IIHCCJJJDDD",
    "IHHCJJJJJJJ",
)


def source(floating=0, layout=REGIONS):
    """The original, hand-specified baseline. Recovery never imports this file."""
    cells = "".join(layout)
    if len(layout) != 11 or any(len(row) != 11 for row in layout) or set(cells) != set("ABCDEFGHIJK"):
        raise ValueError("expected 11 rows of 11 cells with regions A to K")
    hint = {0: b'TWO"NOT TOUCH', 1: b'TWO NOT TOUCJ\x02\x10'}[floating]
    messages = {"pass": b"(* TWO STARS *)", "zeros": b"EMPTY SKY", "ones": b"BIG BANG",
                "pair": hint, "count": b"TRY AGAIN", "both": b"TRY AGAIN"}
    replies = {name: [byte | (256 if name == "pass" else 0) for byte in text.ljust(31, b"\0")]
               for name, text in messages.items()}
    return emit(Schedule(11, 2, 2, 2, [ord(ch)-65 for ch in cells],
                         {1: "skip_first", 10: "skip_last", 11: "any", 12: "skip_first"}, replies))


def program(floating=0, layout=REGIONS):
    return compile_text(source(floating, layout), "starbattle.fsm")
