"""Hand-written behavioural chips for the self-test: one correct fake per role, with options that plant one fault each.

They are plain Python on the harness's `Script` (bakeoff/harness/fakes.py), not Proteus programs: a task yields once
per clock, sees the pins two cycles late, and what it drives reaches the pads one cycle later, as in the real chip.
"""
from __future__ import annotations

from typing import Dict, Generator, List, Optional, Sequence

from bakeoff.harness.chip import CH_RX, CH_STATUS, CH_TX
from bakeoff.harness.fakes import Script, Task

from . import codec

Bits = Generator[None, None, List[int]]


# ---- CAN --------------------------------------------------------------------------------------------------------


class FakeCanTx(Script):
    """Sends frames on P0 and reads the ACK slot on P1.

    Options: `host_crc` (the host's message is the unstuffed bit sequence), `bit` (cycles per bit), `sample` (where
    in the ACK slot it reads CAN_RX), and faults: `stuff` ("none", "forgetful", "six", "not_last", "wrong_level"),
    `crc_flip`, `crc_init`, `lsb_data`, `rtr`, `dlc_plus`, `always_acked`, `never_acked`, `drives_ack`, `gap` (bits
    from the ACK delimiter to the next SOF), `retransmit`, `error_flag`, `late_edge` (cycles), `double`,
    `silent` (no status), `drive_rx`, `inverted`, `drop_last_bit`, `blip` (cycles of the wrong level at the start of
    some bits), `tail_blip` (one dominant cycle in the end of frame).
    """

    name = "fake_can_tx"

    def stuff(self, bits: Sequence[int]) -> List[int]:
        how = self.opt("stuff")
        if how == "none":
            return list(bits)
        out: List[int] = []
        run, last = 0, -1
        for index, bit in enumerate(bits):
            run = run + 1 if bit == last else 1
            out.append(bit)
            last = bit
            if run == (6 if how == "six" else 5) and not (how == "not_last" and index == len(bits) - 1):
                out.append(bit if how == "wrong_level" else 1 - bit)
                run, last = (0, -1) if how == "forgetful" else (1, out[-1])
        return out

    def receive(self) -> Generator[None, None, List[int]]:
        if self.opt("host_crc"):
            count = yield from self.take()
            bits: List[int] = []
            while len(bits) < count:
                byte = yield from self.take()
                bits += codec.msb_bits(byte, 8)
            bits = bits[:count]
            return bits[:-1] if self.opt("drop_last_bit") else bits
        high = yield from self.take()
        low = yield from self.take()
        size = yield from self.take()
        data = bytearray()
        for _ in range(size):
            data.append((yield from self.take()))
        body = codec.can_body(high << 8 | low, bytes(data))
        if self.opt("lsb_data"):
            body = body[:19] + [bit for byte in data for bit in codec.lsb_bits(byte, 8)]
        if self.opt("rtr"):
            body[12] = 1
        if self.opt("dlc_plus"):
            body[15:19] = codec.msb_bits(min(15, size + 1), 4)
        crc = codec.crc15(body)
        if self.opt("crc_init"):
            crc = codec.crc15([1] * 15 + body)
        if self.opt("crc_flip"):
            crc ^= 1
        return body + codec.msb_bits(crc, 15)

    def main(self) -> Task:
        self.drive(0, 1)
        if self.opt("drive_rx"):
            self.drive(1, 1)
        bit = float(self.opt("bit", 120))
        flip = 1 if self.opt("inverted") else 0
        while True:
            sequence = yield from self.receive()
            again = 1
            while again:
                again -= 1
                wire = self.stuff(sequence) + [1]
                start = self.now
                for k, level in enumerate(wire):
                    if k == 30 and self.opt("late_edge"):
                        yield from self.wait(int(self.opt("late_edge")))
                    if self.opt("blip") and k % 7 == 3 and level == wire[k - 1]:
                        self.drive(0, 1 - level)
                        yield from self.wait(int(self.opt("blip")))
                    self.drive(0, level ^ flip)
                    yield from self.until(start + (k + 1) * bit)
                slot = self.now
                self.drive(0, 0 if self.opt("drives_ack") else 1)
                yield from self.until(slot + int(self.opt("sample", 90)))
                acked = not self.pin(1)
                if self.opt("always_acked"):
                    acked = True
                if self.opt("never_acked"):
                    acked = False
                yield from self.until(slot + bit)
                self.drive(0, 1)
                if not acked and self.opt("error_flag"):
                    self.drive(0, 0)
                    yield from self.wait(6 * bit)
                    self.drive(0, 1)
                if not self.opt("silent"):
                    self.push(CH_STATUS, 0 if acked else 1)
                if (not acked and self.opt("retransmit")) or self.opt("double"):
                    again = 0 if getattr(self, "repeated", False) else 1
                    self.repeated = True
                if self.opt("tail_blip"):
                    yield from self.wait(3 * bit)
                    self.drive(0, 0)
                    yield
                    self.drive(0, 1)
                yield from self.wait(float(self.opt("gap", 11)) * bit)


class FakeCanRx(Script):
    """Receives frames on P1, acknowledges on P0 and reports to the host.

    Options: `sample` (where in a bit it samples), `bit`, and faults: `resync=False`, `no_ack`, `ack_bad` (also
    acknowledges a bad CRC), `ack_late` and `ack_length` (cycles), `ack_early_slot` (in the CRC delimiter),
    `no_destuff`, `forgetful`, `ignore_crc`, `skip_status`, `short_header` (no DLC byte), `lsb_data`, `drop_bad`
    (pushes nothing for a bad frame), `error_flag`, `trailing_stuff=False`.
    """

    name = "fake_can_rx"

    def main(self) -> Task:
        self.drive(0, 1)
        bit = float(self.opt("bit", 120))
        point = int(self.opt("sample", 84))
        resync = self.opt("resync", True)
        while True:
            while self.pin(1):
                yield
            sync = float(self.now)
            raw: List[int] = []
            out: List[int] = []
            run, last = 0, -1
            header_sent = False
            total: Optional[int] = None
            pushed = 0
            before = 0
            while True:
                sample_at = sync + len(raw) * bit + point
                while self.now < sample_at:
                    level = self.pin(1)
                    if before and not level and resync and raw:
                        error = (self.now - sync + bit / 2) % bit - bit / 2
                        sync += error
                        sample_at += error
                    before = level
                    yield
                level = self.pin(1)
                before = level
                raw.append(level)
                if run == 5 and not self.opt("no_destuff"):
                    run, last = (0, -1) if self.opt("forgetful") else (1, level)
                else:
                    run = run + 1 if level == last else 1
                    last = level
                    if total is not None and len(out) == total:
                        break  # this was the CRC delimiter
                    out.append(level)
                if total is not None and len(out) == total and run == 5 and self.opt("trailing_stuff") is False:
                    run = 0
                if len(out) == 19 and total is None:
                    size = min(8, sum(b << (3 - k) for k, b in enumerate(out[15:19])))
                    total = 19 + 8 * size + 15
                    identifier = sum(b << (10 - k) for k, b in enumerate(out[1:12]))
                if total is not None and not header_sent and not self.opt("drop_bad"):
                    header_sent = True
                    self.push(CH_RX, identifier >> 8)
                    self.push(CH_RX, identifier & 0xFF)
                    if not self.opt("short_header"):
                        self.push(CH_RX, size)
                if total is not None and not self.opt("drop_bad"):
                    while pushed < size and len(out) >= 19 + 8 * (pushed + 1):
                        chunk = out[19 + 8 * pushed : 27 + 8 * pushed]
                        order = chunk if self.opt("lsb_data") else chunk[::-1]
                        self.push(CH_RX, codec.from_lsb(order))
                        pushed += 1
            good = codec.crc15(out) == 0
            slot = sync + len(raw) * bit - 2 - 1  # two cycles of synchroniser, one of output register
            if self.opt("ack_early_slot"):
                slot = self.now
            slot += float(self.opt("ack_late", 0))
            if self.opt("drop_bad") and good:
                body = bytes(codec.from_lsb(out[k : k + 8][::-1]) for k in range(19, 19 + 8 * size, 8))
                for byte in bytes([identifier >> 8, identifier & 0xFF, size]) + body:
                    self.push(CH_RX, byte)
            if (good or self.opt("ack_bad")) and not self.opt("no_ack"):
                yield from self.until(slot)
                self.drive(0, 0)
                yield from self.until(slot + float(self.opt("ack_length", bit)))
                self.drive(0, 1)
            elif self.opt("error_flag"):
                yield from self.until(slot + 2 * bit)
                self.drive(0, 0)
                yield from self.wait(6 * bit)
                self.drive(0, 1)
            if not self.opt("skip_status"):
                self.push(CH_STATUS, 0 if good or self.opt("ignore_crc") else 1)
            high = 0
            while high < 7 * bit:  # the ACK delimiter and most of the end of frame
                high = high + 1 if self.pin(1) else 0
                yield


# ---- a clocked bus, for JTAG and SWD ----------------------------------------------------------------------------


class Clocked(Script):
    """One `clock` is a falling edge that brings new data, half a period, a sample, a rising edge and half a period.

    Options: `half` (half a period, in cycles), `sample` (cycles from the program's rising edge to the sample, counted
    in what the chip does and so before the pads' latency), `on_rise` (data changes with the rising edge), `duty`
    (cycles SWCLK or TCK stays high), `free_run` (the clock goes on between commands, which is allowed), `byte_gap`
    (extra low cycles every eighth clock) and `low_sample` (sample this many cycles after the falling edge instead).
    """

    def setup(self) -> None:
        self.half = int(self.opt("half", 30))
        self.count = 0

    def clock(self, outputs: Dict[int, Optional[int]], sample: int) -> Generator[None, None, int]:
        """`outputs` maps a pin to a level, or to None to let go of it. Returns the level sampled on `sample`."""
        self.count += 1
        high = int(self.opt("duty", self.half))
        when = int(self.opt("sample", 0))
        gap = int(self.opt("byte_gap", 0)) if self.count % 8 == 0 else 0
        self.drive(0, 0)
        if not self.opt("on_rise"):
            self.apply(outputs)
        low = 2 * self.half - high + gap
        early = self.opt("low_sample")
        level = 0
        if early is not None:
            yield from self.wait(int(early))
            level = self.pin(sample)
            low -= int(early)
        yield from self.wait(low)
        self.drive(0, 1)
        if self.opt("on_rise"):
            self.apply(outputs)
        yield from self.wait(when)
        if early is None:
            level = self.pin(sample)
        yield from self.wait(high - when)
        return level

    def apply(self, outputs: Dict[int, Optional[int]]) -> None:
        for pin, level in outputs.items():
            if level is None:
                self.float(pin)
            else:
                self.drive(pin, level)


# ---- JTAG -------------------------------------------------------------------------------------------------------


class FakeJtag(Clocked):
    """A JTAG controller on P0 (TCK), P1 (TMS), P2 (TDI), P3 (TDO). `idcode` picks the scenario.

    Faults: `resets` (TMS-high clocks), `shift_extra` (clocks too many or too few in each shift), `msb` (TDO bytes
    packed the other way), `big_endian`, `tms_late` (TMS goes high one bit late), `stay` (never leaves Update-DR),
    `no_ir`, `ir_short` (IR one bit short), `dirty_pad` (unused reply bits are 1), `reset_each`, `tdi_msb`,
    `drive_tdo`, `extra_byte`, `status`, `one_command`, `pause` (goes through Pause-DR half way, which is allowed),
    `swap` (DR before IR), `end_exit` (stops in Exit1-DR), `idle_high` (TCK rests high), `ir_least` (never shifts fewer
    instruction bits than this), `direct` (from Update-IR straight to Select-DR-Scan, which is allowed).
    """

    name = "fake_jtag"

    def walk(self, *levels: int) -> Task:
        for level in levels:
            yield from self.clock({1: level}, 3)

    def shift(self, bits: Sequence[int], dr: bool = True) -> Bits:
        """In a Shift state on entry, in Exit1 afterwards."""
        got: List[int] = []
        count = len(bits)
        half = count // 2 if self.opt("pause") and dr and count > 8 else -1
        for k, bit in enumerate(bits):
            last = k == count - 1
            level = yield from self.clock({1: 1 if last or k == half else 0, 2: bit}, 3)
            got.append(level)
            if k == half and not last:
                yield from self.walk(0, 0, 0, 1, 0)  # Exit1 to Pause, two clocks there, Exit2, Shift
        return got

    def reset_tap(self) -> Task:
        yield from self.walk(*[1] * int(self.opt("resets", 5)))
        yield from self.walk(0)

    def scan_dr(self, bits: Sequence[int]) -> Bits:
        extra = int(self.opt("shift_extra", 0))
        sent = list(bits) + [0] * extra if extra >= 0 else list(bits)[:extra]
        yield from self.walk(*((0, 0) if self.opt("direct") and not self.opt("idcode") else (1, 0, 0)))
        got = yield from self.shift(sent)
        if not self.opt("end_exit"):
            yield from self.walk(1)
            if not self.opt("stay"):
                yield from self.walk(0)
        return (got + [0] * 8)[: len(bits)]

    def scan_ir(self, bits: Sequence[int]) -> Task:
        yield from self.walk(1, 1, 0, 0)
        yield from self.shift(bits[:-1] if self.opt("ir_short") else bits, dr=False)
        yield from self.walk(*((1, 1) if self.opt("direct") else (1, 0)))

    def rest(self) -> None:
        self.drive(0, 1 if self.opt("idle_high") else 0)

    def reply(self, bits: Sequence[int]) -> None:
        pad = 1 if self.opt("dirty_pad") else 0
        padded = list(bits) + [pad] * (-len(bits) % 8)
        out = []
        for k in range(0, len(padded), 8):
            byte = padded[k : k + 8]
            out.append(codec.from_lsb(byte[::-1] if self.opt("msb") else byte))
        for byte in out[::-1] if self.opt("big_endian") else out:
            self.push(CH_RX, byte)
        if self.opt("extra_byte"):
            self.push(CH_RX, 0)
        if self.opt("status"):
            self.push(CH_STATUS, 0)

    def main(self) -> Task:
        self.setup()
        self.drive(0, 0)
        self.drive(1, 1)
        self.drive(2, 0)
        if self.opt("drive_tdo"):
            self.drive(3, 1)
        first = True
        while True:
            if self.opt("idcode"):
                yield from self.take()
                yield from self.reset_tap()
                got = yield from self.scan_dr([int(self.opt("tdi", 0))] * 32)
                self.reply(got)
            else:
                if first or self.opt("reset_each"):
                    yield from self.reset_tap()
                    self.rest()
                size = yield from self.take()
                ir = yield from self.take()
                count = yield from self.take()
                bits: List[int] = []
                while len(bits) < count:
                    byte = yield from self.take()
                    bits += codec.msb_bits(byte, 8) if self.opt("tdi_msb") else codec.lsb_bits(byte, 8)
                got = []
                if self.opt("swap"):
                    got = yield from self.scan_dr(bits[:count])
                if not self.opt("no_ir"):
                    yield from self.scan_ir(codec.lsb_bits(ir, max(size, int(self.opt("ir_least", 0)))))
                if not self.opt("swap"):
                    got = yield from self.scan_dr(bits[:count])
                self.reply(got)
            self.rest()
            first = False
            if self.opt("one_command"):
                return
            while self.opt("free_run") and not self.inbox[CH_TX]:
                yield from self.clock({1: 0}, 3)
            self.rest()
            yield


# ---- SWD --------------------------------------------------------------------------------------------------------


class FakeSwd(Clocked):
    """An SWD host on P0 (SWCLK) and P1 (SWDIO). `mode` is "dpidr", "write", "hostparity" or "read".

    Faults: `ones` (clocks high in each line reset), `ones_after`, `reset_idle`, `select` (the 16-bit sequence, sent
    LSB first), `no_switch`, `turn` (turnaround clocks before the ACK), `turn_back` (the ones after it), `hog` (keeps
    driving through the turnaround), `grab` (drives again before the last turnaround clock), `bad_request_parity`,
    `bad_data_parity`, `park` (level), `stop` (level), `swap_address`, `idle` (idle clocks), `idle_high`, `msb`,
    `ignore_ack` (goes on with the data phase whatever the ACK), `always_ok`, `no_parity_check`, `always_bad_parity`,
    `short` (bits short of the 32), `retry` (repeats a request on WAIT), `ack_msb`, `push_on_error`, `big_endian`.
    """

    name = "fake_swd"

    def send(self, bits: Sequence[int]) -> Task:
        for bit in bits:
            yield from self.clock({1: bit}, 1)

    def listen(self, count: int) -> Bits:
        got: List[int] = []
        for _ in range(count):
            level = yield from self.clock({} if self.opt("hog") else {1: None}, 1)
            got.append(level)
        return got

    def connect(self) -> Task:
        ones = int(self.opt("ones", 50))
        yield from self.send([1] * ones)
        if not self.opt("no_switch"):
            yield from self.send(codec.lsb_bits(int(self.opt("select", 0xE79E)), 16))
            yield from self.send([1] * int(self.opt("ones_after", ones)))
        yield from self.send([0] * int(self.opt("reset_idle", 2)))

    def transfer(self, request: int, data: Optional[int], parity: Optional[int]) -> Generator[None, None, None]:
        bits = codec.lsb_bits(request, 8)
        if self.opt("bad_request_parity"):
            bits[5] ^= 1
        if self.opt("swap_address"):
            bits[3], bits[4] = bits[4], bits[3]
        if self.opt("park") is not None:
            bits[7] = int(self.opt("park"))
        if self.opt("stop") is not None:
            bits[6] = int(self.opt("stop"))
        read = request & 4
        while True:
            yield from self.send(bits)
            yield from self.listen(int(self.opt("turn", 1)))
            ack_bits = yield from self.listen(3)
            ack = codec.from_lsb(ack_bits[::-1] if self.opt("ack_msb") else ack_bits)
            if not (self.opt("retry") and ack == 2):
                break
            yield from self.listen(1)
            yield from self.send([0] * 8)
        status = ack
        go = ack == 1 or self.opt("ignore_ack")
        if go and read:
            got = yield from self.listen(32 - int(self.opt("short", 0)))
            got = got + [0] * int(self.opt("short", 0))
            check = yield from self.listen(1)
            if not self.opt("no_parity_check") and codec.parity(codec.from_lsb(got)) != check[0]:
                status |= 8
            if self.opt("always_bad_parity"):
                status |= 8
            if self.opt("msb"):
                got = got[::-1]
            reply = codec.from_lsb(got).to_bytes(4, "big" if self.opt("big_endian") else "little")
            for byte in reply:
                self.push(CH_RX, byte)
        elif self.opt("push_on_error"):
            for _ in range(4):
                self.push(CH_RX, 0)
        turns = int(self.opt("turn_back", 1))
        if self.opt("grab"):
            yield from self.send([0] * turns)
        else:
            yield from self.listen(turns)
        if go and not read:
            word = codec.lsb_bits(data or 0, 32)
            if self.opt("msb"):
                word = word[::-1]
            check_bit = codec.parity(data or 0) if parity is None else parity & 1
            if self.opt("bad_data_parity"):
                check_bit ^= 1
            yield from self.send(word[: 32 - int(self.opt("short", 0))] + [check_bit])
        yield from self.send([1 if self.opt("idle_high") else 0] * int(self.opt("idle", 8)))
        self.push(CH_STATUS, 1 if self.opt("always_ok") else status)

    def main(self) -> Task:
        self.setup()
        self.drive(0, 0)
        mode = self.opt("mode")
        while True:
            command = yield from self.take()
            if mode == "dpidr":
                yield from self.connect()
                yield from self.transfer(0xA5, None, None)
            else:
                data = 0
                parity = None
                request = command
                if mode != "hostparity":
                    fields = command & 15
                    request = 1 | fields << 1 | codec.parity(fields) << 5 | 1 << 7
                if mode != "read":
                    for k in range(4):
                        byte = yield from self.take()
                        data |= byte << 8 * k
                    if mode == "hostparity":
                        parity = yield from self.take()
                yield from self.transfer(request, data, parity)
            while self.opt("free_run") and not self.inbox[CH_TX]:
                yield from self.clock({1: 0}, 1)
            self.drive(0, 0)
