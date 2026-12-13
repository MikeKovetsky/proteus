# SPDX-License-Identifier: Apache-2.0
"""10BASE-T pin regressions. Deterministic waveforms, not a conformance test."""
import random

import cocotb

from bench import boot, now
from protocols import crc, eth10
from protocols.wave import US


PATTERNS = ("nominal", "alternating", "reversed", "groups", "step", "uniform", "extremes")


def waveform(pattern):
    amplitude = eth10.RECEIVE_JITTER
    rng = random.Random(97)
    return {
        "nominal": lambda n: 0,
        "alternating": lambda n: amplitude if n // 2 % 2 else -amplitude,
        "reversed": lambda n: -amplitude if n // 2 % 2 else amplitude,
        "groups": lambda n: amplitude if n // 8 % 2 else -amplitude,
        "step": lambda n: -amplitude if n < 128 else amplitude,
        "uniform": lambda n: amplitude * rng.uniform(-1, 1),
        "extremes": lambda n: rng.choice((-amplitude, amplitude)),
    }[pattern]


@cocotb.test()
@cocotb.parametrize(offset_ns=list(range(17)), ppm=[-400, -200, 0, 200, 400], pattern=list(PATTERNS))
async def test_eth_rx_phase(dut, offset_ns, ppm, pattern):
    chip = await boot(dut, "eth10_rx", pulled_low=[2])
    frame = crc.with_crc(crc.CRC32_ETHERNET, bytes(range(60)))

    events, _ = eth10.send(2, frame, now() + US + offset_ns, ppm=ppm, jitter=waveform(pattern))
    await chip.board.play(events)
    await chip.expect(ch1=frame, ch2=bytes([0, 64, 0]), within=20 * US)
    await chip.finish()


@cocotb.test()
async def test_reacquire_after_idle_pulses_and_missing_fcs(dut):
    chip = await boot(dut, "eth10_rx", pulled_low=[2])
    start = now() + US
    events = [(start, {2: 1}), (start + 100, {2: 0})]
    start += eth10.IFG
    data, status = bytearray(), bytearray()
    for i, payload in enumerate((b"truncated", b"\xff" * 60, b"\x00\xaa" * 48)):
        frame = crc.with_crc(crc.CRC32_ETHERNET, payload)
        if i == 0:
            frame = frame[:-4]
        more, end = eth10.send(2, frame, start, ppm=(0, -371, 359)[i],
                               jitter=waveform(("nominal", "groups", "reversed")[i]))
        events.extend(more)
        data.extend(frame)
        status.extend([int(i == 0), len(frame), 0])
        start = end + eth10.IFG + 0.5
    player = chip.board.play(events)
    await chip.expect(ch1=bytes(data), ch2=bytes(status), within=500 * US)
    await player
    await chip.finish()
