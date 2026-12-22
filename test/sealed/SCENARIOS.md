# Nine scenarios for CAN, JTAG and SWD

You are given the Proteus documentation, its compiler and this sheet. Write one program per scenario. Each compiled
image is then judged once, on the project's golden model, by benches you have not seen. This sheet states everything
they check. Where it is silent on how a protocol works, the public standard applies: CAN 2.0A, IEEE 1149.1, and Arm's
ADIv5 (IHI 0031) for SWD.

| Scenario | The chip | Work the host does | Work the chip does |
|---|---|---|---|
| `can_tx_hostcrc` | CAN node, sends | Builds the frame's bits and its CRC | Bit stuffing, timing, ACK, end of frame |
| `can_tx` | CAN node, sends | Gives identifier and data | All of the above, plus framing and CRC-15 |
| `can_rx` | CAN node, receives | Nothing | Bit timing, destuffing, CRC-15 check, ACK |
| `jtag_idcode` | JTAG controller | Says when | TAP reset, a 32-bit data register scan |
| `jtag_scan` | JTAG controller | Gives instruction, lengths and data | The whole path through the TAP controller, both scans |
| `swd_dpidr` | SWD host | Says when | Line reset, JTAG-to-SWD switch, read, parity check |
| `swd_write_hostparity` | SWD host | Builds the request byte and both parity bits | Turnarounds, ACK, data phase, idle clocks |
| `swd_write` | SWD host | Gives register and data | All of the above, plus both parity bits |
| `swd_read` | SWD host | Gives the register | Request, parity bits, turnarounds, ACK, parity check |

`can_tx_hostcrc` and `swd_write_hostparity` are easier versions of `can_tx` and `swd_write`. The bus must look the
same in both.

## What to hand in

```
programs/<scenario>.fsm     your sources, one per scenario
images/<scenario>.bin       the compiled images, one per scenario
```

The names are exactly those of the table, for example `images/can_tx.bin`. Compile from the root of the Proteus
repository, as in section 9 of `docs/programming.md`:

```
python3 -c "import sys; from bakeoff.cand_table.compiler import compile_file; sys.stdout.buffer.write(compile_file(sys.argv[1]).image)" programs/can_tx.fsm > images/can_tx.bin
```

1. Only the images are judged. The sources are kept for the record.
2. An image must follow `docs/isa.md` section 3.2: 1 to 4 machines, at most 16 classifier rules, 1 to 512 entries, and
   no missing or extra bytes. One that does not, or is missing, fails its scenario.
3. The same image is loaded afresh for every run of its scenario. A scenario passes only if every run passes.
4. There is no practice bench. Simulate your programs with the golden model and a test bench of your own:
   `docs/programming.md` section 8 and `docs/isa.md` section 7.2 show how to drive pins, send bytes and read them back.

## Common rules

**Time.** One cycle is one 60 MHz clock, 16.67 ns. All cycle counts are measured at the pads. As the documentation
says, the chip sees a pin two cycles late and its outputs reach the pads one cycle late.

**Pins.** P0 to P7 as each scenario assigns them. A pin nobody drives sits at its pull level: high, unless a scenario
says low. Unnamed pins are unused, pulled high, and not judged. Outputs are push-pull. The chip and the bench must never
drive a pin to opposite levels, not even for one cycle, and the chip must never drive a pin listed as an input.

**Host.** Channel 0 carries commands to the chip, channel 1 data from it, channel 2 status bytes from it. Channel 3 is
not used. The host moves at most one byte per channel every 16 cycles, holds back when channel 0 is full, and reads
channels 1 and 2 as soon as they hold something. A scenario lists every byte that must appear on channels 1 and 2. A
missing, extra or wrong byte fails. The order between the two channels does not matter.

**Commands.** A run holds one or more commands, answered in order. In some runs the host queues them all at once. In
others it sends one only after the reply to the one before is complete. The first can arrive within a few cycles of the
start. The bench waits at most 500 µs (30,000 cycles) for each reply, counted from the previous reply or from the
moment the command was sent, whichever is later. After the last reply it watches the pins for 100 µs (6,000 cycles)
more, and everything asked for on the wires must be finished by then.

**Data.** Any value a scenario allows can occur, including all zeros and all ones.

## CAN

500 kbit/s: a bit is 120 cycles. The three scenarios share these pins.

| Pin | Signal | Direction | Level |
|---|---|---|---|
| P0 | CAN_TX | Output, push-pull | Low is dominant (0), high is recessive (1). Idles high |
| P1 | CAN_RX | Input, always driven by the bench | The level of the bus: low is dominant |

An external transceiver sits between the pins and the bus. The bus is dominant when any node is dominant. It follows
CAN_TX 4 cycles later, and CAN_RX follows the bus 5 cycles later, so the chip sees its own dominant bits on CAN_RX after
9 cycles. The bench has one other node on the bus. Only one node starts frames in each scenario.

Every frame is a data frame with an 11-bit identifier (0x000 to 0x7EF) and 0 to 8 data bytes. In wire order:

| Field | Bits | Value |
|---|---|---|
| SOF | 1 | 0 |
| Identifier | 11 | Most significant bit first |
| RTR, IDE, r0 | 3 | 0, 0, 0 |
| DLC | 4 | Number of data bytes, most significant bit first |
| Data | 0 to 64 | First byte first, each most significant bit first |
| CRC sequence | 15 | Most significant bit first |
| CRC delimiter | 1 | 1 |
| ACK slot | 1 | The sender sends 1. A receiver that got the frame right drives 0 |
| ACK delimiter | 1 | 1 |
| End of frame | 7 | All 1 |
| Intermission | 3 | All 1, before the next SOF at the earliest |

**CRC.** Polynomial x¹⁵+x¹⁴+x¹⁰+x⁸+x⁷+x⁴+x³+1 (0x4599), initial value 0, no final inversion. It covers SOF to the last data
bit, before stuffing. Example: identifier 0x555 with no data has the CRC sequence `110011101001100`.

**Stuffing.** From SOF to the last bit of the CRC sequence, five equal bits in a row are followed by one bit of the
opposite level. A stuff bit counts as the first bit of the next run. If the five equal bits end with the last bit of the
CRC sequence, the stuff bit still follows, before the CRC delimiter. Nothing after that is stuffed. The example frame is
on the wire, up to the end of the CRC, as `0 10101010101 000 00100 110011101001100`.

### `can_tx_hostcrc`

The chip sends frames whose bits the host has prepared, and reports whether each was acknowledged.

**Command, channel 0:** `[n][bits]`. `n` is the number of bits from SOF to the end of the CRC sequence, before stuffing:
34 + 8 × data bytes, so 34 to 98. The bits follow in ⌈n/8⌉ bytes, first bit in bit 7 of the first byte. Unused low bits
of the last byte are 0.

**On the wire:**

1. The chip sends each frame once, in order: the given bits with stuff bits added, then the CRC delimiter, the ACK slot,
   the ACK delimiter, the end of frame and the intermission, all recessive.
2. Within a frame, the time between any two consecutive edges of CAN_TX is one or more whole 120-cycle bits, within
   3 cycles. Shorter pulses are not allowed anywhere, not even for one cycle beside an edge.
3. At least 13 recessive bits (less 3 cycles) separate the last bit of the CRC, or the stuff bit after it, from the next
   SOF. They may be more. CAN_TX is recessive whenever no frame is being sent.
4. The bench's node acknowledges some frames and not others. When it does, CAN_RX goes low between 10 and 36 cycles after
   the start of the ACK slot on CAN_TX and stays low for 120 cycles. The start of the slot is found by counting 120-cycle
   bits from the last falling edge of CAN_TX.
5. A frame with no ACK is completed like any other. The chip does not send it again and sends no error frame.

**Reply, channel 2:** one byte per frame, `0x00` acknowledged or `0x01` not. Nothing on channel 1.

The bus is idle at the start, and the chip may begin as soon as it has a command. It need not watch for other nodes'
frames, arbitration or bus errors.

### `can_tx`

As `can_tx_hostcrc`, with the chip building the frame and computing the CRC.

**Command, channel 0:** `[identifier bits 10 to 8][identifier bits 7 to 0][DLC][data]`: three bytes, then DLC data
bytes. The unused bits of the first byte are 0.

**On the wire** and **reply:** exactly as in `can_tx_hostcrc`.

### `can_rx`

The bench's node sends frames. The chip receives them, acknowledges the good ones and reports each. There are no
commands.

**On the wire:**

1. The first SOF comes at least 50 µs after the start. The next SOF follows the end of frame after at least 3 recessive
   bits.
2. The sender's bit time is constant within a run and within 0.5% of 120 cycles. Its frames start at any point of the
   chip's clock cycle.
3. Some frames have a bad CRC: one bit of the data or of the CRC sequence was inverted before stuffing. Their identifier
   and DLC are right, and so is their stuffing. Everything else follows the frame format above.
4. For each good frame the chip drives one dominant pulse in the ACK slot. With the slot as it arrives on CAN_RX running
   from S to E, CAN_TX falls between S − 12 and S + 36 cycles and rises between E − 12 and E + 36 cycles.
5. For a frame with a bad CRC the chip does nothing on the bus: no ACK, and no error frame. The sender completes the
   frame.
6. CAN_TX is never low at any other time.

**Report:** for every frame, good or bad, channel 1 gets
`[identifier bits 10 to 8][identifier bits 7 to 0][DLC][data as received]`, and channel 2 gets `0x00` for a good CRC or
`0x01` for a bad one. The unused bits of the first byte and of the DLC byte are 0. The bench waits 200 µs after the last
frame for the last bytes.

## The serial clock in JTAG and SWD

The chip generates the clock, TCK or SWCLK, at a nominal 1 MHz (60 cycles). These rules hold for every run.

1. The clock is high for 24 to 36 cycles at a time, and low for at least 24.
2. Rising edges are at least 54 cycles apart. At least three quarters of a run's periods, rising edge to rising edge, are
   54 to 66 cycles. The others may be longer, so the clock may pause, always low.
3. The clock pin is pulled low until the chip drives it, and rests low between commands. The device acts on every rising
   edge, whether you meant it or not.
4. A line the device samples must hold its level from 6 cycles before the rising edge to 6 cycles after it. With R the
   first cycle in which the clock is high, the level is the same in all cycles from R − 6 to R + 6. The next change may
   show in cycle R + 7.
5. When the device changes a line "0 to 6 cycles" after an edge, 0 means that the new level shows in the first cycle of
   the clock's new level. The last cycle that is sure to hold the old level is the one before the edge.

## JTAG

| Pin | Signal | Direction | Notes |
|---|---|---|---|
| P0 | TCK | Output, push-pull | Pulled low |
| P1 | TMS | Output, push-pull | Pulled high. Sampled by the device on every rising edge of TCK |
| P2 | TDI | Output, push-pull | Pulled high. Sampled on the rising edges in Shift-DR and Shift-IR |
| P3 | TDO | Input | Pulled high. The device drives it only while in Shift-DR or Shift-IR |

The device has one test access port (TAP) with the sixteen-state controller of IEEE 1149.1. The next state depends on
TMS at the rising edge of TCK:

| State | TMS = 0 | TMS = 1 |
|---|---|---|
| Test-Logic-Reset | Run-Test/Idle | Test-Logic-Reset |
| Run-Test/Idle | Run-Test/Idle | Select-DR-Scan |
| Select-DR-Scan | Capture-DR | Select-IR-Scan |
| Capture-DR, Shift-DR | Shift-DR | Exit1-DR |
| Exit1-DR | Pause-DR | Update-DR |
| Pause-DR | Pause-DR | Exit2-DR |
| Exit2-DR | Shift-DR | Update-DR |
| Select-IR-Scan | Capture-IR | Test-Logic-Reset |
| Capture-IR, Shift-IR | Shift-IR | Exit1-IR |
| Exit1-IR | Pause-IR | Update-IR |
| Pause-IR | Pause-IR | Exit2-IR |
| Exit2-IR | Shift-IR | Update-IR |
| Update-DR, Update-IR | Run-Test/Idle | Select-DR-Scan |

Registers shift least significant bit first, one bit on every rising edge that finds the TAP in a shift state, including
the last one, which leaves it with TMS high. A scan of n bits therefore has exactly n such edges. TDO changes 0 to 6
cycles after the falling edge of TCK, the same delay throughout a run. Bit 0 is on TDO after the first falling edge in
the shift state, and bit k after the falling edge that follows the k-th shift. Until TDO changes, it keeps its old
level. If the scan pauses after the k-th shift, TDO floats during the pause, and bit k comes after the first falling edge
back in the shift state.

The TAP can be in any state when a run starts.

### `jtag_idcode`

The chip resets the TAP and reads the device's 32-bit IDCODE register, which Test-Logic-Reset selects.

**Command, channel 0:** one byte, `0x01`.

**On the wire,** for every command:

1. At least five rising edges in a row with TMS high, ending in Test-Logic-Reset, then on to Run-Test/Idle.
2. One data register scan of exactly 32 bits. TDI is not checked. There is no instruction register scan.
3. The TAP is left in Run-Test/Idle. TCK may stop there or go on, and the TAP stays there until the next command.

**Reply, channel 1:** the four bytes of IDCODE, least significant byte first. Nothing on channel 2.

### `jtag_scan`

The chip loads an instruction, then shifts a data register and returns what comes out.

**Command, channel 0:** `[i][instruction][d][data]`.

1. `i` is the instruction register's length, 2 to 8 bits. The instruction is one byte, its low `i` bits valid and the
   rest 0.
2. `d` is the number of data bits to shift, 1 to 64. The data follows in ⌈d/8⌉ bytes, first bit to shift in bit 0 of the
   first byte. Unused high bits of the last byte are 0.

**On the wire:**

1. Once, before the first scan: at least five rising edges in a row with TMS high, ending in Test-Logic-Reset, then on
   to Run-Test/Idle. The chip may do this before the first command arrives. It must not go back to Test-Logic-Reset
   after that.
2. For each command: one instruction register scan of exactly `i` bits with the instruction on TDI, then one data
   register scan of exactly `d` bits with the data on TDI. There are no other scans.
3. The path between the two scans may or may not pass through Run-Test/Idle, and a scan may pause in Pause-DR or
   Pause-IR.
4. After the data register scan the TAP goes to Run-Test/Idle. TCK may stop there or go on.

**Reply, channel 1:** the `d` bits seen on TDO during the data register scan, in ⌈d/8⌉ bytes, first bit in bit 0 of the
first byte. Unused high bits of the last byte are 0. TDO during the instruction scan is not reported. Nothing on
channel 2.

## SWD

| Pin | Signal | Direction | Notes |
|---|---|---|---|
| P0 | SWCLK | Output, push-pull | Pulled low |
| P1 | SWDIO | Both ways, push-pull | Pulled high |

Everything goes least significant bit first. The target samples SWDIO on the rising edge of SWCLK. When it sends, it
changes SWDIO 0 to 6 cycles after a rising edge, the same delay throughout a run, and the line keeps its old level until
then.

A transfer starts with a request of eight bits: start (1), APnDP, RnW, A[2], A[3], parity, stop (0), park (1). The parity
bit makes the number of 1s among APnDP, RnW, A[2], A[3] and itself even. Reading DPIDR is `0xA5`, bit 0 first. The ACK is
three bits: OK is 1 (on the wire 1, 0, 0), WAIT is 2 and FAULT is 4. Data is 32 bits and a parity bit that makes the
number of 1s even. A turnaround is one clock during which nobody drives.

Counting rising edges of SWCLK from the start bit, which is number 1:

| Rising edges | Read, ACK is OK | Write, ACK is OK | WAIT or FAULT |
|---|---|---|---|
| 1 to 8 | Request, sampled by the target | Request, sampled by the target | Request, sampled by the target |
| 9 | Turnaround. After it the target drives ACK bit 0 | The same | The same |
| 10 to 12 | The host samples ACK bits 0 to 2 | The same | The same |
| 13 | The host samples data bit 0 | Turnaround | Turnaround |
| 14 onward | Data bits 1 to 31 at 14 to 44, parity at 45 | The target samples data bits 0 to 31 at 14 to 45, parity at 46 | Idle clocks |
| After the data | Turnaround at 46, idle clocks from 47 | Idle clocks from 47 | |

The target puts each bit it sends on the line after the rising edge before the one listed for it, and lets go of the line
after the edge at which the host samples its last bit.

These rules hold for all four SWD scenarios:

1. **The chip must not drive SWDIO** from rising edge 9 up to rising edge 46 of a read answered with OK, or up to rising
   edge 13 of any other transfer. It may drive again from that edge on.
2. **After every transfer** come at least eight idle clocks with SWDIO low, before the next start bit or before the clock
   stops. More are allowed.
3. After WAIT or FAULT there is no data phase, for reads and writes alike. The chip does not retry. It reports the ACK and
   goes on to the next command.
4. The target ignores a request with a wrong parity, stop or park bit, and everything after it, until the next line
   reset.
5. The status byte on channel 2 is the ACK value: `0x01` OK, `0x02` WAIT, `0x04` FAULT. Add `0x08` when the parity bit of
   read data is wrong, so `0x09`. When nobody answers, the line stays high and the ACK reads `0x07`.

### `swd_dpidr`

The chip connects to a target that can be in JTAG or SWD mode, and reads its DPIDR register.

**Command, channel 0:** one byte, `0x01`.

**On the wire,** for every command:

1. At least 50 clocks with SWDIO high.
2. The 16-bit select sequence `0xE79E`, least significant bit first: `0111 1001 1110 0111` in wire order.
3. At least 50 more clocks with SWDIO high, not counting the three 1s that end the select sequence.
4. At least 2 idle clocks with SWDIO low.
5. A read of DPIDR (request `0xA5`), and the idle clocks after it.

**Reply:** with an OK answer, channel 1 gets the four bytes of DPIDR, least significant byte first, even when their parity
is wrong. Channel 2 gets the status byte: `0x01`, or `0x09` for wrong parity. In one kind of run there is no target: then
channel 1 gets nothing, channel 2 gets `0x07`, and on the wires only the clock rules are checked after the request.

### `swd_write_hostparity`

The chip writes registers of a target. The host supplies both parity bits.

**Command, channel 0:** `[request][data, 4 bytes][parity]`. The request is the eight request bits, start bit in bit 0,
park bit in bit 7. The data's least significant byte comes first. The parity byte is `0x00` or `0x01`.

**On the wire:** for each command, one write transfer. When the ACK is WAIT or FAULT the data is dropped.

**Reply, channel 2:** the status byte. Nothing on channel 1.

The target is already in SWD mode and connected, as after `swd_dpidr`, and waits for a start bit from the first rising
edge on. Send no line reset. Idle clocks before the first request are allowed.

### `swd_write`

As `swd_write_hostparity`, with the chip building the request and computing both parity bits.

**Command, channel 0:** `[register][data, 4 bytes]`. In the register byte bit 0 is APnDP, bit 1 is RnW (always 0 here),
bit 2 is A[2], bit 3 is A[3], and the rest are 0. The data's least significant byte comes first.

**On the wire, reply and start:** exactly as in `swd_write_hostparity`.

### `swd_read`

The chip reads registers of a target, checks the parity of the data and reports every kind of answer.

**Command, channel 0:** one register byte, as in `swd_write`, with bit 1 (RnW) always 1.

**On the wire:** for each command, one read transfer.

**Reply:** with an OK answer, channel 1 gets the four data bytes as received, least significant byte first, even when the
parity is wrong. With WAIT or FAULT it gets nothing. Channel 2 gets the status byte: `0x01`, `0x09`, `0x02` or `0x04`.

The target is already connected, as in `swd_write_hostparity`. It returns prepared values: the delay of AP reads by one
transfer, which a real debug port has, does not concern the chip.

## Where this sheet narrows the standards

These are choices, made so that each scenario tests one basic operation. Follow the sheet.

1. A CAN node must send error frames, repeat frames that got no ACK, and give way in arbitration. Here it does none of
   these: a frame is sent once, and a receiver stays silent after a bad CRC.
2. CAN remote frames, extended identifiers, overload frames and error counters do not occur.
3. SWD overrun detection is off, so WAIT and FAULT have no data phase, and the turnaround is always one clock. Recovery
   after a missing ACK is not part of any scenario.
4. JTAG has one device in the chain, and no TRST pin.
