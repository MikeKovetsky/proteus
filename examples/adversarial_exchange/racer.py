# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""The second Proteus generates both arrivals. One loaded image covers the grid."""

from bakeoff.cand_table.compiler import compile_text

RADIUS = 16
MATCH_CLOCK = 32


def source():
    # Each comparison takes a turn. For a negative offset, take the early
    # exit, raise CANCEL and pad to the fixed MATCH clock. For a positive
    # offset set MATCH and continue comparing until CANCEL is due.
    lines = [
        "machine racer",
        "    in ARMED=P2",
        "    out MATCH=P0, CANCEL=P1",
        "idle: MATCH=0, CANCEL=0",
        "    wait rx0",
        "    S=pop0",
        "    dispatch S[7:4] => idle | 0: valid | 1: valid | 2: last",
        "last: => S==32: valid | idle",
        "valid: wait !ARMED",
        "    wait ARMED",
        "    hold 11",
    ]
    for index in range(RADIUS):
        lines.append("    => S==%d: early%d" % (index, index))
    lines += ["    => S==16: together",
              "    MATCH=1 => S==17: late"]
    for index in range(18, 32):
        lines.append("    => S==%d: late" % index)
    lines += ["    nop",  # index 32 needs one more turn before asserting CANCEL
              "late: CANCEL=1 => settle",
              "together: MATCH=1, CANCEL=1 => settle"]
    for index in range(RADIUS):
        lines.append("early%d: CANCEL=1, hold %d => hit" % (index, RADIUS - index))
    lines += ["hit: MATCH=1",
              "settle: hold 3000",
              "    MATCH=0, CANCEL=0",
              "    wait !ARMED",
              "    goto idle"]
    return "\n".join(lines) + "\n"


def compile_racer():
    return compile_text(source(), "racer.fsm")
