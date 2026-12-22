# SPDX-FileCopyrightText: © 2026 Mike Kovetsky
# SPDX-License-Identifier: Apache-2.0
"""Run a learned copy beside the device it was learned from, before it replaces anything.

The original keeps answering. The chip holds the same table that would replace it, with one change: its answer
goes to P5, which nothing else uses, and never to the bus. On SPI three machines share the chip.

    copy      the generated target, answering on P5
    check     compares P5 with the original's MISO as SCK rises, while CS is low
    record    sends the live conversation to the host

On I2C one machine checks and records, since it has to follow the bytes anyway to know whose turn SDA is.

Channel 1 carries the conversation as the tags below. Channel 2 carries MISMATCH. A conversation that broke the
copy is a counterexample. Given back as told["seen"], the learner starts from it (search.py) and the next copy
answers it correctly.

On I2C the original must be the only target on the bus, because nothing on the wires says which target answered.

Nothing here stalls the bus. If the host reads too slowly, the chip drops bytes and raises OVERFLOW, and that
recording is not a counterexample."""

from . import clone_i2c, clone_spi
from . import table as T
from .bus import Refused
from .i2c import ACK, NACK, START, STOP
from .spi import DESELECT, SELECT

PREDICT = 5
MISMATCH = 0xBD
TRAPPED = 0xEE  # the copy met an input that the host was told not to learn
# On channel 1. A BYTE is followed by its value. On I2C it is a byte the target acknowledged, REFUSED one it
# did not, and the first after BEGIN is an address.
RESET, BYTE, BEGIN, END, READ_ACK, READ_NACK, REFUSED = range(7)
LONGEST = 4096  # symbols kept since the last reset. A mismatch in a longer conversation is flagged and teaches nothing
J1, K7, K8 = 0x1000, 0x700, 0x800
S = 3  # the byte bus's source for S

SPI_KHZ = 2000   # at most, when three machines share the 60 MHz clock
# The slowest I2C decision that is in time when two machines share the turns: half of clone_i2c's allowance, less
# the turns that the wait before SDA changes then takes as well
I2C_ROOM = ((400, 12), (100, 72))


class Slower:
    """The bus as a machine sees it that gets one turn in `machines`."""

    def __init__(self, bus, machines, serve):
        self.clock_khz = bus.clock_khz // machines
        self.serve = serve


# ---- the monitors

def spi_check(t):
    """A SCK, B MISO, C CS, D the prediction. Each bit is compared one turn after SCK is seen high, when the
    controller samples it. One MISMATCH a transaction, then quiet until CS rises."""
    off, rise, fall, compare = t.node(), t.node(), t.node(), t.node()
    miss, quiet = t.node(dst=T.PUSH2, imm=MISMATCH), t.node()
    t.when(off, (T.C,), (rise, off))
    t.when(rise, (T.C, T.A), (rise, off, compare, off))
    t.when(compare, (T.B, T.D_IN), (fall, miss, miss, fall))
    t.when(fall, (T.C, T.A), (rise, off, fall, off))
    t.go(miss, quiet)
    t.when(quiet, (T.C,), (quiet, off))
    return off


def spi_record(t):
    """A SCK, B MOSI, C CS, D nRESET with the C guard, so that a reset also ends a transaction."""
    off, rise, fall = t.node(), t.node(), t.node()
    begin = t.node(dst=T.PUSH1, kj=T.K_LOAD, imm=K7 | BEGIN)
    take = t.node(shift=1, din=T.DIN_B, kj=T.K_DEC)
    tag = t.node(dst=T.PUSH1, imm=BYTE)
    value = t.node(src=S, dst=T.PUSH1, kj=T.K_LOAD, imm=K7)
    end = t.node(dst=T.PUSH1, imm=END)
    reset, held = t.node(dst=T.PUSH1, imm=RESET), t.node()
    t.when(off, (T.C, T.D_IN), (reset, reset, begin, off))
    t.go(begin, rise)
    t.when(rise, (T.C, T.A), (rise, end, take, end))
    t.when(take, (T.KZ,), (fall, tag))
    t.when(fall, (T.C, T.A), (rise, end, fall, end))
    t.go(tag, value)
    t.go(value, fall)
    t.go(end, off)
    t.go(reset, held)
    t.when(held, (T.D_IN,), (held, off))
    return off


def i2c_monitor(t):
    """A SCL, B SDA, C the prediction, D nRESET. The target answers for the ninth bit of each byte written and
    for the eight bits of each byte read, so those are compared as SCL rises."""
    scl, sda, predicted, nreset = T.A, T.B, T.C, T.D_IN

    reset, held = t.node(dst=T.PUSH1, imm=RESET), t.node()

    def wait(node, low, high):
        return t.when(node, (nreset, scl), (reset, low, reset, high))

    def alive(node, then):
        return t.when(node, (nreset,), (reset, then))

    # between messages: START is SDA falling while SCL is high, STOP is SDA rising
    look, level, was_low, low_again, was_high, high_again = [t.node() for _ in range(6)]
    begin = t.node(dst=T.PUSH1, kj=T.J_LOAD, imm=J1 | BEGIN)  # J = 1 through the address
    end = t.node(dst=T.PUSH1, imm=END)
    eight = t.node(kj=T.K_LOAD, imm=K8)
    t.go(reset, held)
    t.when(held, (nreset,), (held, look))
    wait(look, look, level)
    t.when(level, (sda,), (was_low, was_high))
    t.when(was_high, (scl, sda), (look, begin, look, high_again))
    t.when(was_low, (scl, sda), (look, low_again, look, end))
    alive(high_again, was_high)
    alive(low_again, was_low)
    t.go(end, look)
    t.go(begin, eight)

    # a byte written, which a START or a STOP can cut short
    fell, rise, one, one_again, zero, zero_again, over = [t.node() for _ in range(7)]
    take = t.node(shift=1, din=T.DIN_B, kj=T.K_DEC)
    t.go(eight, fell)
    wait(fell, rise, fell)
    wait(rise, rise, take)
    t.when(take, (sda,), (zero, one))
    t.when(one, (scl, sda), (over, begin, over, one_again))
    t.when(zero, (scl, sda), (over, zero_again, over, end))
    alive(one_again, one)
    alive(zero_again, zero)
    ninth, answer = t.node(), t.node()
    t.when(over, (T.KZ,), (rise, ninth))
    wait(ninth, ninth, answer)
    miss = t.node(dst=T.PUSH2, imm=MISMATCH)
    taken, refused = t.node(dst=T.PUSH1, imm=BYTE), t.node(dst=T.PUSH1, imm=REFUSED)
    taken_value, refused_value = t.node(src=S, dst=T.PUSH1), t.node(src=S, dst=T.PUSH1)
    t.when(answer, (sda, predicted), (taken, miss, miss, refused))
    t.when(miss, (sda,), (taken, refused))
    t.go(taken, taken_value)
    t.go(refused, refused_value)
    t.go(refused_value, look)
    # after an address, its last bit says who sends the next byte
    address = t.node(kj=7, imm=K8)  # K = 8, J = 0
    t.when(taken_value, (T.JZ,), (address, eight))

    # a byte read
    sends, up, more, last, last_low, reply = [t.node() for _ in range(6)]
    bit = t.node(shift=1, din=T.DIN_B, kj=T.K_DEC)
    wrong = t.node(dst=T.PUSH2, imm=MISMATCH)
    kept = t.node(dst=T.PUSH1, kj=T.K_LOAD, imm=K8 | READ_ACK)
    ended = t.node(dst=T.PUSH1, imm=READ_NACK)
    t.dispatch(address, T.DISP_SLICE2, 0, (fell, sends, fell, sends))
    wait(sends, up, sends)
    wait(up, up, bit)
    t.when(bit, (sda, predicted), (more, wrong, wrong, more))
    t.go(wrong, more)
    t.when(more, (T.KZ,), (sends, last))
    wait(last, last_low, last)
    wait(last_low, last_low, reply)
    t.when(reply, (sda,), (kept, ended))
    t.go(kept, sends)
    t.go(ended, look)
    return look


# ---- the images

def spi_image(bus, model):
    rate = Slower(bus, 3, SPI_KHZ * bus.clock_khz // 60000)
    t, depth, rules = clone_spi._build(rate, model)
    khz = min(rate.serve, clone_spi.most_khz(depth, rate.clock_khz))
    limits = dict([(name, 3 * turns) for name, turns in clone_spi.timing(depth).items()])
    t.machine(spi_check(t))
    t.machine(spi_record(t))
    others = (T.config((0, 0, 0, 0), (0, 2, 3), in_d=PREDICT),
              T.config((0, 0, 0, 0), (0, 1, 3), in_d=clone_spi.IN_D, guard_c=True))
    return khz, limits, t.pack(), dict(outs=(PREDICT, 0, 0, 0), ins=clone_spi.INS, in_d=clone_spi.IN_D, tcam=rules,
                               guard_c=True, others=others)


def i2c_image(bus, model):
    t, _, slow = clone_i2c.build(model, alone=True)
    fits = [khz for khz, room in I2C_ROOM if slow <= room and bus.clock_khz == 60000]
    if not fits:
        raise Refused("too fast", "beside the original this copy cannot follow I2C at 100 kHz")
    t.machine(i2c_monitor(t))
    others = (T.config((0, 0, 0, 0), (0, 1, PREDICT), in_d=4),)
    return fits[0], None, t.pack(), dict(outs=(PREDICT, 0, 0, 0), ins=clone_i2c.INS, others=others)


def program(bus, model):
    """The copy and its monitor in one image, and the fastest controller they can follow. The copy alone can be
    written where this cannot, so a refusal comes back as a reason."""
    made = {"image": None, "entries": None, "khz": None, "spi_timing": None, "reason": ""}
    try:
        made["khz"], made["spi_timing"], packed, wiring = (spi_image if bus.NAME == "spi" else i2c_image)(bus, model)
        made["entries"] = packed.top
        if packed.top > T.DEPTH:
            raise Refused("table", "the copy and its monitor need %d table entries and the chip has %d"
                          % (packed.top, T.DEPTH))
        made["image"] = packed.image(**wiring)
    except Refused as refusal:
        made["reason"] = refusal.text
    return made


# ---- the host's side

class Watch:
    """Turns what the chip sends into the symbols the learner uses, and keeps the conversations that may have
    broken the copy.

    The two channels have no common order. A MISMATCH can be read before the bytes that led to it, or after the
    device's next reset. So the conversation it belongs to is not guessed. Every one it can belong to goes to the
    learner, and one in which the copy was right changes nothing there."""

    def __init__(self, name):
        self.spi = name == "spi"
        self.pending = []
        self.word = []          # since the device's last reset
        self.whole = False      # no: the recording did not start at a reset, or grew too long
        self.ended = []         # whole conversations that a reset ended, from the last one before this feed on
        self.open = False       # inside a transaction
        self.address = False
        self.mismatched = False  # ever
        self.waiting = False    # a mismatch whose transaction is not over yet
        self.trapped = False
        self.lost = False       # OVERFLOW: the chip dropped bytes that this host did not read in time
        self.caught = []
        self.transactions = 0
        self.resets = 0

    def add(self, symbol):
        if len(self.word) >= LONGEST:
            self.whole = False
        elif self.whole:
            self.word.append(symbol)

    def feed(self, conversation, status, overflow=False):
        """All that was read since the last call. Read channel 1 until it is empty after every byte of channel 2,
        so that a MISMATCH never comes before the start of its transaction."""
        if overflow:
            self.lost = True
        if self.lost:
            self.mismatched = self.mismatched or MISMATCH in status
            return
        self.ended = self.ended[-1:]
        for byte in conversation:
            self.pending.append(byte)
            tag = self.pending[0]
            if tag > REFUSED:
                raise Refused("link", "the recording is not in step")
            if tag in (BYTE, REFUSED) and len(self.pending) < 2:
                continue
            self.take(*self.pending)
            self.pending = []
        for byte in status:
            if byte == MISMATCH:
                self.mismatched = self.waiting = True
            elif byte == TRAPPED:
                self.trapped = True
        if self.waiting and not self.open:
            self.settle()

    def settle(self):
        self.waiting = False
        for word in self.ended + ([self.word] if self.whole else []):
            if word and list(word) not in self.caught:
                self.caught.append(list(word))

    def take(self, tag, value=0):
        if tag == RESET:
            if self.whole:
                self.ended.append(self.word)
            if self.waiting:
                self.settle()
            self.word, self.whole, self.open = [], True, False
            self.resets += 1
        elif tag == BEGIN:
            self.open = self.address = True
            if self.spi:
                self.add(SELECT)
        elif tag == END:
            if self.open:
                self.add(DESELECT if self.spi else STOP)
                self.transactions += 1
            self.open = False
        elif not self.open:
            return
        elif tag in (BYTE, REFUSED):
            self.add(value + START if self.address and not self.spi else value)
            self.address = False
        else:
            self.add(ACK if tag == READ_ACK else NACK)

    def conversations(self):
        """What to give the learner as told["seen"]: conversations from a reset of the device, one of which broke
        the copy. Empty until that transaction is over, and where no whole recording of it exists."""
        return [] if self.lost else self.caught
