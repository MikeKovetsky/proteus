# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""The referee's unchanged SPI controller. Runs on a separate Pico or the RTL bench."""

import hashlib

PAD = 0xFF


class ResponseMismatch(ValueError):
    """A complete transaction returned the wrong data."""


def exercise(card, port):
    """Challenge the actual wire. Every mismatch names the first failing exchange."""
    digest = hashlib.sha256()
    count = 0
    keys = card["key"]
    message = card["message"].encode("ascii")
    read, status = card["read"], card["status"]

    def reset():
        digest.update(b"R")
        port.reset()

    def send(op, payload=b"", clocks=0):
        nonlocal count
        # Use mixed operands and transaction lengths, unlike the probing host.
        tx = bytes([op] + [(count + i * 73) & 255 for i in range(clocks)])
        want = (bytes([PAD]) + payload + bytes([PAD]) * clocks)[:len(tx)]
        got = port.transfer(tx)
        count += 1
        if len(got) != len(want):
            raise ValueError("incomplete response to transaction %d" % count)
        if got != want:
            raise ResponseMismatch("transaction %d MOSI %s expected %s received %s" %
                                   (count, tx.hex(), want.hex(), got.hex()))
        digest.update(bytes([len(tx)]) + tx + got)

    def enter(mode):
        reset()
        for op in keys[:mode]:
            send(op)

    reset()
    send(read, clocks=10)                      # locked
    for op in keys:
        send(op)
    send(read, message, 10)                    # one shot
    send(read, clocks=10)
    for i in range(len(keys)):
        enter(i)
        send(keys[i] ^ 1)
        for op in keys[i + 1:]:
            send(op)
        send(read, clocks=10)                  # any single wrong step keeps it locked
    enter(len(keys))
    reset()
    send(read, clocks=10)                      # reset really cleared progress

    for mode, label in enumerate(card["labels"]):
        for op in range(256):
            enter(mode)
            unlocked = mode == len(keys)
            reply = b""
            next_mode = mode
            if op == status:
                reply = bytes([label])
            elif op == card["clear"]:
                next_mode = 0
            elif unlocked and ((op ^ read) & card["mask"]) == 0:
                reply = message
                next_mode = 0
            elif not unlocked and op == keys[mode]:
                next_mode += 1
            send(op, reply, 9 if reply else (op + mode) % 7)
            send(status, bytes([card["labels"][next_mode]]), 2)
    return count, digest.digest()


class PicoSPI:
    """Only the five SPI/reset pins. No connection to the host link."""

    def __init__(self):
        from machine import Pin, SoftSPI
        from time import sleep_us
        self.pause = sleep_us
        self.cs = Pin(5, Pin.OUT, value=1)
        self.reset_pin = Pin(6, Pin.OUT, value=1)
        self.spi = SoftSPI(baudrate=100000, polarity=0, phase=0, sck=Pin(2), mosi=Pin(3), miso=Pin(4))

    def reset(self):
        self.reset_pin(0)
        self.pause(50)
        self.reset_pin(1)
        self.pause(50)

    def transfer(self, tx):
        rx = bytearray(len(tx))
        self.cs(0)
        try:
            self.pause(10)
            self.spi.write_readinto(tx, rx)
        finally:
            self.cs(1)
            self.pause(10)
        return bytes(rx)


if __name__ == "__main__":
    import json
    import binascii
    with open("card.json") as f:
        private = json.load(f)
    transactions, digest = exercise(private, PicoSPI())
    print("PASS", transactions, "transactions", binascii.hexlify(digest).decode())
