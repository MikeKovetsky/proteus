# SPDX-License-Identifier: Apache-2.0
"""The legacy zero-write command and the direct-read command must remain distinct."""
import cocotb

from bench import boot
from protocols import i2c
from protocols.wave import US


@cocotb.test()
@cocotb.parametrize(program=["i2c_ctrl", "i2c_ctrl_100k"], direct=[False, True])
async def test_read_command(dut, program, direct):
    mode = i2c.FAST if program == "i2c_ctrl" else i2c.STANDARD
    chip = await boot(dut, program, open_drain=[0, 1])
    i2c.Target(chip.board, 0, 1, {0x50: b"\x11"}, mode, 0)
    chip.send(bytes([0xD0 if direct else 0x50, 0, 1]))
    await chip.expect(ch1=b"\x11", ch2=b"\x00", within=500 * US)
    await chip.quiet([0, 1], 10 * US, 50 * US)
    got, _ = i2c.check(chip.board, 0, 1, mode, chip.board.since)
    expected = "S A1+ 11- P" if direct else "S A0+ Sr A1+ 11- P"
    assert got == [expected], (program, direct, got)
    await chip.finish()
