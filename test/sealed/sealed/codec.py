"""Reference encoders for the three protocols, written from the public standards.

Nothing here is shared with the chip, its compiler or the project's own codecs. `selftest.py` checks each function
against published vectors (the CRC catalogue's CRC-15/CAN entry, a CAN frame captured from real hardware, the
figures of Arm's ADIv5 specification and the request bytes debug probes send).
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

# ---- CAN 2.0A ---------------------------------------------------------------------------------------------------

CAN_POLY = 0x4599  # x^15 + x^14 + x^10 + x^8 + x^7 + x^4 + x^3 + 1


def msb_bits(value: int, width: int) -> List[int]:
    return [(value >> k) & 1 for k in range(width - 1, -1, -1)]


def lsb_bits(value: int, width: int) -> List[int]:
    return [(value >> k) & 1 for k in range(width)]


def from_lsb(bits: Sequence[int]) -> int:
    return sum(bit << k for k, bit in enumerate(bits))


def crc15(bits: Sequence[int]) -> int:
    """The CAN CRC sequence: initial value 0, no final inversion, bits in the order they go on the wire."""
    crc = 0
    for bit in bits:
        feedback = bit ^ (crc >> 14)
        crc = (crc << 1) & 0x7FFF
        if feedback:
            crc ^= CAN_POLY
    return crc


def can_body(identifier: int, data: bytes) -> List[int]:
    """SOF, identifier, RTR, IDE, r0, DLC and data of a data frame, unstuffed. 0 is dominant."""
    bits = [0] + msb_bits(identifier, 11) + [0, 0, 0] + msb_bits(len(data), 4)
    for byte in data:
        bits += msb_bits(byte, 8)
    return bits


def can_sequence(identifier: int, data: bytes) -> List[int]:
    """`can_body` and its CRC sequence: every bit that gets stuffed, still unstuffed."""
    body = can_body(identifier, data)
    return body + msb_bits(crc15(body), 15)


def can_stuff(bits: Sequence[int]) -> List[int]:
    """After five equal bits comes one of the opposite level. A stuff bit counts towards the next run."""
    out: List[int] = []
    run = 0
    last = -1
    for bit in bits:
        run = run + 1 if bit == last else 1
        out.append(bit)
        last = bit
        if run == 5:
            last = 1 - bit
            out.append(last)
            run = 1
    return out


def can_destuff(bits: Sequence[int]) -> Tuple[List[int], Optional[int]]:
    """Undo `can_stuff`. Also return the index of the first stuffing error, or None."""
    out: List[int] = []
    run = 0
    last = -1
    for index, bit in enumerate(bits):
        if run == 5:
            if bit == last:
                return out, index
            last, run = bit, 1
            continue
        run = run + 1 if bit == last else 1
        last = bit
        out.append(bit)
    return out, None


def can_field(index: int, n_data: int) -> str:
    """The name of unstuffed bit `index` of a frame with `n_data` data bytes."""
    names = [("SOF", 1), ("ID", 11), ("RTR", 1), ("IDE", 1), ("r0", 1), ("DLC", 4)]
    names += [("data byte %d" % k, 8) for k in range(n_data)] + [("CRC", 15)]
    for name, width in names:
        if index < width:
            return name if width == 1 else "%s bit %d" % (name, width - 1 - index)
        index -= width
    return "the bits after the CRC"


# ---- SWD, Arm ADIv5 ---------------------------------------------------------------------------------------------

SWD_SELECT = lsb_bits(0xE79E, 16)  # the JTAG-to-SWD select sequence, least significant bit first
ACK_OK, ACK_WAIT, ACK_FAULT = 1, 2, 4


def parity(value: int) -> int:
    """Even parity: 1 when `value` has an odd number of 1s."""
    return bin(value).count("1") & 1


def swd_request(ap: int, read: int, address: int) -> int:
    """The eight request bits as a byte whose bit 0 goes first. `address` is the register address: 0, 4, 8 or 0xC."""
    a2, a3 = (address >> 2) & 1, (address >> 3) & 1
    fields = ap | read << 1 | a2 << 2 | a3 << 3
    return 1 | fields << 1 | parity(fields) << 5 | 1 << 7


def swd_command(ap: int, read: int, address: int) -> int:
    """The compact command byte of the sheet: bit 0 APnDP, bit 1 RnW, bit 2 A[2], bit 3 A[3]."""
    return ap | read << 1 | ((address >> 2) & 3) << 2


# ---- JTAG, IEEE 1149.1 ------------------------------------------------------------------------------------------

# state: (next state when TMS is 0, next state when TMS is 1)
TAP = {
    "Test-Logic-Reset": ("Run-Test/Idle", "Test-Logic-Reset"),
    "Run-Test/Idle": ("Run-Test/Idle", "Select-DR-Scan"),
    "Select-DR-Scan": ("Capture-DR", "Select-IR-Scan"),
    "Capture-DR": ("Shift-DR", "Exit1-DR"),
    "Shift-DR": ("Shift-DR", "Exit1-DR"),
    "Exit1-DR": ("Pause-DR", "Update-DR"),
    "Pause-DR": ("Pause-DR", "Exit2-DR"),
    "Exit2-DR": ("Shift-DR", "Update-DR"),
    "Update-DR": ("Run-Test/Idle", "Select-DR-Scan"),
    "Select-IR-Scan": ("Capture-IR", "Test-Logic-Reset"),
    "Capture-IR": ("Shift-IR", "Exit1-IR"),
    "Shift-IR": ("Shift-IR", "Exit1-IR"),
    "Exit1-IR": ("Pause-IR", "Update-IR"),
    "Pause-IR": ("Pause-IR", "Exit2-IR"),
    "Exit2-IR": ("Shift-IR", "Update-IR"),
    "Update-IR": ("Run-Test/Idle", "Select-DR-Scan"),
}
