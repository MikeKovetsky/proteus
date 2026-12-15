# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Lower regular and irregular counts, forbidden delays and replies to Proteus."""

from dataclasses import dataclass


@dataclass
class Schedule:
    block: int
    target: int
    lane_target: int
    group_target: int
    groups: list
    lags: dict
    replies: dict


# Machines 0 and 1 share one output register. Only machine 0 clears it,
# during frame reset. Either machine can set it on a count violation.
PINS = """
    in BIT=P0, CLK=P1, EN=P2, RUN=P3
    out BAD=P6
"""


# One feedback tap turns the CRC into a ring with two bits per count.
# crc+=0 rotates one place. crc+=1 rotates and flips the bit rotated out.
def ring(size, target):
    pattern = sum(target << (2 * i) for i in range(size))
    return f"    crc poly={1 << (2 * size - 1)} match={pattern}\n"


# At the head of the ring is a little-endian two-bit count. Add the
# incoming star, carrying into the next bit and remembering any wrap.
COUNT = """
blank:  crc+=0
        crc+=0 => counted
star:   crc+=1 => c: carry
        crc+=0 => counted
carry:  BAD=1 when c, crc+=1
counted:
"""


def regular(schedule):
    return "machine grid\n" + PINS + ring(schedule.block, schedule.lane_target) + f"""
init:   BAD=0, wait RUN
        crc=0, N={len(schedule.groups)}, J={schedule.target}
        K={schedule.block-1}
low:    wait => !RUN: init | !CLK: high
high:   wait => !RUN: init | CLK: sample
sample: => !EN: low
        => !BIT: blank
        J-=1 => star
""" + COUNT + f"""
        N-=1 => kz: endrow
        K-=1 => low
endrow: BAD=1 when !jz, K={schedule.block-1}
        J={schedule.target} => !nz: low
        BAD=1 when !crc
        wait !RUN => init
"""


def indexed(schedule):
    """Two nibble dispatches map a cell index to the distance to its group."""
    groups = schedule.groups
    size = len(set(groups))
    skips = []
    cursor = 0
    for group in groups:
        skips.append((group - cursor) % size)
        cursor = (group + 1) % size
    pages = (len(groups) + 15) // 16
    lines = [
        "machine regions", PINS, ring(size, schedule.group_target),
        "init: wait RUN",
        "crc=0, N=0",
        "low: wait => !RUN: init | !CLK: high",
        "high: wait => !RUN: init | CLK: sample",
        "sample: => !EN: low",
        "S=Nlo, N+=1 => BIT: one",
        "R=0 => lookup",
        "one: R=1",
        "lookup: dispatch S[7:4] => page0 | " +
        " | ".join(f"{i}: page{i}" for i in range(1, pages)),
    ]
    for page in range(pages):
        part = skips[page * 16:(page + 1) * 16]
        choices = ["skip0"] + [f"{i}: skip{k}" for i, k in enumerate(part) if k]
        lines.append(f"page{page}: dispatch S[3:0] => " + " | ".join(choices))
    for k in sorted(set(skips + [0])):
        lines.append(f"skip{k}: K={k}, S=R => rotate")
    lines.append("""
rotate: => kz: ready
        crc+=0, K-=1
        crc+=0 => rotate
ready:  => S==0: blank | star
""" + COUNT + f"""
        S=Nlo
        => !S=={len(groups)}: low
        BAD=1 when !crc
        wait !RUN => init
""")
    return "\n".join(lines)


def delays(schedule):
    """One lap of the ring checks the forbidden backward distances."""
    length = max(schedule.lags)
    steps = []
    for delay in range(length, 0, -1):
        advance = "N+=1, crc+=0" if delay == length else "crc+=0"
        if delay in schedule.lags:
            check = {"any": "c", "skip_first": "c & !S==1", "skip_last": "c & !kz",
                     "first": "c & S==1", "last": "c & kz"}[schedule.lags[delay]]
            steps.extend([f"        {advance} => {check}: hit{delay} | resume{delay}",
                          f"hit{delay}: R=1", f"resume{delay}:"])
        else:
            steps.append("        " + advance)
    return f"""
machine neighbours
    in BIT=P0, CLK=P1, EN=P2, RUN=P3
    out FLAG=P7
    crc poly={1 << (length-1)}
init:   FLAG=0, wait RUN
        crc=0, N=0, J={len(schedule.groups)//schedule.block-1}
        K={schedule.block-1}, R=0
        S=1
low:    wait => !RUN: init | !CLK: high
high:   wait => !RUN: init | CLK: sample
sample: => !EN: low
        => !BIT: clear
""" + "\n".join(steps) + f"""
put:    => c: keep | flip
clear:  => c: flip | keep
flip:   crc+=1 => nextcell
keep:   crc+=0
nextcell: S=0 => kz: newline
        K-=1 => low
newline: K={schedule.block-1}, S=1 => jz: endgrid
        J-=1 => low
endgrid:
        hold 42
        S=Nlo
        => S==0: empty
        => S=={len(schedule.groups)}: full
        S=R
        => S==0: apart | touching
# Three 8-turn slots: start, whether empty/full, then full or touching.
empty:  FLAG=1, hold 8
        FLAG=1, hold 8
        FLAG=0 => done
full:   FLAG=1, hold 8
        FLAG=1, hold 8
        FLAG=1 => done
apart:  FLAG=1, hold 8
        FLAG=0, hold 8
        FLAG=0 => done
touching: FLAG=1, hold 8
        FLAG=0, hold 8
        FLAG=1
done:   wait !RUN => init
"""

# P4 and P5 feed a serial-in, parallel-out register. One puzzle clock
# later its eight bits become success and ASCII[6:0]. O[7] is tied low.
REPORT = """
machine report
    in CLK=P1, RUN=P3, BAD=P6, FLAG=P7
    out DATA=P4, SHIFTCLK=P5
    order msb
init:   DATA=0, SHIFTCLK=0, wait RUN
start:  wait => !RUN: init | FLAG: first
first:  hold 11 => FLAG: special
        hold 8 => BAD: retry
        => FLAG: hint | win
special: hold 8 => FLAG: full | empty
send:   DATA=d, SHIFTCLK=0, shift, K-=1
        SHIFTCLK=1 => kz: sent | send
sent:   SHIFTCLK=0, wait !CLK
        wait CLK
        ret
done:   wait !RUN => init
"""


def report(schedule):
    lines = [REPORT]
    for key, label in (("pass", "win"), ("zeros", "empty"), ("ones", "full"),
                       ("pair", "hint"), ("count", "retry")):
        lines.append(label + ":")
        words = list(schedule.replies[key])
        # The parallel latch holds the last value until the next frame.
        while len(words) > 1 and words[-1] == words[-2]:
            words.pop()
        if len(words) > len(schedule.replies[key]) - 2:
            raise ValueError("reply leaves no time to rearm")
        for word in words:
            if not 0 <= word < 512 or word & 128:
                raise ValueError("reply needs a ninth driven bit")
            value = (word & 127) | ((word >> 8) << 7)
            lines.extend([f"        S={value}, K=8", "        call send"])
        lines.append("        goto done")
    return "\n".join(lines)


def emit(schedule):
    n = len(schedule.groups)
    group_ids = set(schedule.groups)
    if not (16 < n < 256 and 1 < schedule.block <= 15 and n % schedule.block == 0
            and n // schedule.block <= 16 and 1 <= len(group_ids) <= 16
            and group_ids == set(range(len(group_ids))) and 0 <= schedule.target <= 15
            and 0 <= schedule.lane_target <= 3 and 0 <= schedule.group_target <= 3
            and schedule.lags and min(schedule.lags) >= 1 and max(schedule.lags) <= 32):
        raise ValueError("outside counter, delay or dispatch capacity")
    if schedule.replies["count"] != schedule.replies["both"]:
        raise ValueError("more response classes than this serializer can select")
    return "\n".join((regular(schedule), indexed(schedule), delays(schedule), report(schedule)))
