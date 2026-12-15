# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Directed and random boards. No test vectors enter the chip program."""

from itertools import combinations
import random

from .program import REGIONS

# Public solution in wire order. Used only to construct tests.
WIN = "".join((
    "00000001010", "10000100000", "00000001010", "10100000000",
    "00001010000", "00100000100", "00001000001", "01000010000",
    "00010000001", "00000100100", "01010000000",
))

EMPTY, FULL = "0" * 121, "1" * 121


def flip(board, *cells):
    bits = list(board)
    for i in cells:
        bits[i] = "0" if bits[i] == "1" else "1"
    return "".join(bits)


def swaps():
    """Move two stars to the other corners of a rectangle, preserving both axes."""
    for i, j in combinations((i for i, bit in enumerate(WIN) if bit == "1"), 2):
        a, b = i // 11 * 11 + j % 11, j // 11 * 11 + i % 11
        if WIN[a] == WIN[b] == "0":
            yield flip(WIN, i, j, a, b)


def cases():
    yield "win", WIN
    yield "empty", EMPTY
    yield "full", FULL
    for label, base in (("win", WIN), ("empty", EMPTY), ("full", FULL)):
        for i in range(121):
            yield f"{label}-flip-{i}", flip(base, i)
    for i, board in enumerate(swaps()):
        yield f"rect-{i}", board
    # Move stars along one row or column. These cases isolate column
    # or row errors when source and destination share a region.
    for i, x in enumerate(WIN):
        if x == "1":
            for j, y in enumerate(WIN):
                if y == "0" and (i // 11 == j // 11 or i % 11 == j % 11):
                    yield f"move-{i}-{j}", flip(WIN, i, j)
    rng = random.Random(20261214)
    for i in range(160):
        positions = rng.sample(range(121), (22, 11, 77, 60)[i % 4])
        yield f"random-{i}", flip(EMPTY, *positions)


def classify(board):
    """High-level rules. The gate simulation supplies the independent oracle."""
    stars = {divmod(i, 11) for i, bit in enumerate(board) if bit == "1"}
    if len(stars) == 0:
        return "empty"
    if len(stars) == 121:
        return "full"
    for index in range(11):
        if (sum(r == index for r, c in stars) != 2 or
                sum(c == index for r, c in stars) != 2 or
                sum(REGIONS[r][c] == chr(65 + index) for r, c in stars) != 2):
            return "retry"
    if any(max(abs(r - y), abs(c - x)) <= 1 for (r, c), (y, x) in combinations(stars, 2)):
        return "touch"
    return "win"
