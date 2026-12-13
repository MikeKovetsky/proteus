# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Compile the single-machine venue. Only the simultaneous decision varies."""

from pathlib import Path

from bakeoff.cand_table.compiler import Result, compile_text

SOURCE = Path(__file__).with_suffix(".fsm")


def compile_venue(tie: str) -> Result:
    if tie not in ("fill", "cancel"):
        raise ValueError("tie must be 'fill' or 'cancel'")
    source = SOURCE.read_text(encoding="utf-8")
    slot = "MATCH & CANCEL: fill"
    if source.count(slot) != 1:
        raise ValueError("expected exactly one tie decision in venue.fsm")
    return compile_text(source.replace(slot, "MATCH & CANCEL: " + tie), str(SOURCE))
