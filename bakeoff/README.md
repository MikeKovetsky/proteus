# Choosing the machine · Three designs, fourteen wire tests

Before writing Verilog for Proteus, we prototyped three competing
architectures as cycle-accurate Python simulators and tested all three
against the same fourteen wire-level protocol benchmarks. Because every
candidate passed all fourteen tests, the real decision came down to **where
timing lives**: should a program wait on a periodic tick, delegate work
to hardware helpers, or specify exactly what happens on every clock?

| Candidate | Timing mechanism | Original logic estimate | Main constraint |
|---|---|---:|---|
| [State table](cand_table/) | One row drives the datapath and chooses its successor | 2,600 cells | Aligned successor blocks can duplicate code |
| [Event machine](cand_event/) | Two lanes fire on events and run helpers between instructions | 4,780 cells | Helper configuration and the time to issue the next action |
| [PIO-style machine](cand_pio/) | A fractional timer can hold an instruction for the next tick | 7,000 cells | Tight loops must finish before the next deadline |

We chose the state table. It lets a single turn test two inputs at once and
pick among four outcomes, an advantage you can see directly in the
[Adversarial Exchange](../examples/adversarial_exchange/) when both inputs
change on the same clock. Only the state-table candidate
was built in RTL; `Chip.budget()` preserves the pre-RTL estimates from this
comparison, while actual synthesis and layout measurements live in the
[hardware budget](../docs/architecture.md#hardware-budget).

## Reproduce the comparison

Run the comparison from the repository root with Python 3.9 or later and
only the standard library. The harness self-test first confirms that every
benchmark rejects deliberately broken behavior:

```sh
python3 -m bakeoff.harness.selftest
python3 -m bakeoff.run --strict
```

You should see 191 passing harness checks and 14 passing scenarios for each
candidate (add `--candidate cand_table` to run only the chosen model). Byte
sizes reported by the runner reflect each candidate's own image format, and
the state-table programs have kept evolving since selection (for example,
the current Ethernet receiver adds half-clock phase tracking). Treat these
results as functional coverage under a shared harness. They cannot establish
comparative physical area, timing closure, or electrical compliance.

## The contract

1. Each candidate lives in `bakeoff/cand_<name>/` and exposes `candidate.py`
   with three exports:
   1. `NAME`, a short identifier string.
   2. `make_chip()`, returning a fresh `Chip` ([harness/chip.py](harness/chip.py)).
   3. `program(bench_name)`, returning the compiled image as `bytes` for that
      scenario, or `None` if unsupported.
2. One `Chip.step` advances one 60 MHz clock across eight bidirectional
   protocol pins (P0 to P7).
3. `Sim` ([harness/sim.py](harness/sim.py)) models the pads uniformly so
   every candidate pays the same round-trip latency: a `step` sees the pads
   from two cycles earlier and its outputs reach the pads one cycle later,
   so an immediate reaction appears three cycles (50 ns) later.
4. Each pin resolves as the wired-AND of every active driver: the chip (when
   `oe` is set), the testbench, or the pull level if undriven. Driving
   opposite levels counts as contention and fails the bench.
5. The host link consists of four byte FIFOs: channel 0 (host to chip, data
   or commands), channel 1 (chip to host, received data), channel 2 (chip to
   host, status), and channel 3 (host to chip, spare). The host transfers at
   most one byte per channel every 16 cycles; FIFO depth is chosen by each
   candidate and counted in its hardware budget.
6. The chip itself must do the protocol work (framing, CRC, and timing). The
   host supplies only what each scenario lists.

## Common resource and timing constraints

1. **One step equals one 16.7 ns clock.** Combinational depth in a single
   cycle is capped at one 16-bit add or compare followed by a 4:1 mux. One
   step of a CRC up to 32 bits wide also counts as one cycle. No
   multipliers or dividers are allowed.
2. **SRAM is synchronous.** Each single-port memory latches its address on
   one clock and delivers data on the next, with at most 32 kbit total (two
   512×32 macros).
3. **Flip-flop budget is roughly 3,000 bits**, including FIFOs and
   configuration. The whole chip has roughly 32,000 logic cells, and the
   host link, loader, clock-tree buffers, and routing need their share.
4. **No protocol-specific hardware blocks.** A generic programmable-polynomial
   CRC unit is allowed; a hard-wired "USB engine" is not. Each helper should
   serve at least two scenarios, or the candidate's README says why it is
   there.
5. **Every budget is itemized** in the candidate's README and returned by
   `Chip.budget()` with `flops`, `sram_bits`, `gates_estimate`, `engines`
   (concurrent protocols), and `notes`.
6. **Programs live as readable source files** under `programs/`, assembled
   or compiled by the candidate's own tools. How easy a new protocol is to
   write is part of what this bake-off compares.

## Scenarios

Cycle counts below assume a 60 MHz clock. Payloads come from
`harness.sim.payload` so all three candidates see identical data, and
unnamed pins stay unused and pulled high.

### UART

1. **`uart_tx`** P0 = TX (8N1, 115200 baud, 520.83 cycles per bit, idle
   high, LSB first). Channel 0 receives 16 bytes; all 16 must decode in
   order with every intra-frame edge within 2% of an integer multiple of bit
   times from the frame's start edge.
2. **`uart_rx`** P1 = RX. The bench sends 16 back-to-back bytes at 115200
   baud, once 2% fast and once 2% slow, and the chip must push all 16 matching
   bytes to channel 1 in both runs.
3. **`uart_3m`** P0 = TX, P1 = RX at 3 Mbaud (20 cycles per bit, 8N1,
   simultaneous full duplex). Channel 0 supplies 16 bytes to transmit while
   the bench drives 16 different bytes 2% fast; both directions must match.

### SPI

All three SPI benches use P0 = SCK, P1 = MOSI, P2 = MISO, P3 = active-low
CS, transferring bytes MSB first.

4. **`spi_ctrl_m0`** Mode 0 controller (clock idles low, both sides sample
   on the rising edge) at 5 MHz (12-cycle period ±1). Channel 0 receives
   `[n][n bytes]` with n at most 16. The chip asserts CS low at least 6
   cycles before the first rising edge, transfers n bytes, raises CS, and
   pushes the n received bytes to channel 1. Because the bench target
   updates MISO immediately on the falling edge, the program must compensate
   for pad latency when sampling.
5. **`spi_ctrl_m3`** Same transfer in mode 3 (clock idles high, shift on
   falling edge, sample on rising edge).
6. **`spi_target_m0`** Mode 0 target (P0, P1, P3 inputs). Channel 0 is
   preloaded with 8 bytes before CS falls. The bench clocks 8 bytes at
   2 MHz (30-cycle period) with CS low 60 cycles before the first rising
   edge. The chip drives those 8 bytes onto MISO, each bit stable from 3
   cycles before the rising edge through 1 cycle after, and pushes the 8
   received bytes to channel 1. It must not drive MISO while CS is high.

### I2C

7. **`i2c_ctrl`** P0 = SCL, P1 = SDA, both strictly open-drain (never driven
   high). Fast-mode timing: SCL low at least 78 cycles, high at least 36,
   total period 150 to 200 cycles when unstretched, and SDA changing only
   while SCL is low (aside from START and STOP) with at least 6 cycles of
   setup. Channel 0 receives `[addr7][nw][nw bytes][nr]`. The chip issues
   START, address+write, the nw write bytes, a repeated START, address+read,
   reads nr bytes (ACKing all but the last), and sends STOP, pushing the nr
   bytes to channel 1, then one status byte to channel 2 (`0x00` done,
   `0x01` NACK).
   1. Run A: the target ACKs and stretches SCL low for 20 µs after one ACK;
      the chip must wait.
   2. Run B: no target ACKs the address; the chip sends STOP, pushes nothing
      to channel 1, and reports `0x01`.

### WS2812

8. **`ws2812_tx`** P0 = data out (idle low). Channel 0 receives
   `[n][3n bytes]` (n at most 8), sent MSB first. A 0-bit is 24 cycles high
   then 51 low, and a 1-bit is 48 cycles high then 27 low (±9 cycles
   tolerance each). After the last bit the line stays low for at least 3,000
   cycles.

### 1-Wire

9. **`onewire`** P0 = DQ (open-drain), standard-speed controller:
   1. Reset: hold low for 480 to 960 µs and release; a present device pulls
      low 30 µs later for 120 µs.
   2. Write `0x33` LSB first: a 1 pulls low for 1 to 15 µs and a 0 for 60 to
      120 µs, with slots at least 61 µs apart and at least 1 µs high between
      them.
   3. Read 64 bits LSB first: pull low 1 to 15 µs and release; the device
      holds low until 30 µs into the slot to signal a 0.
   4. Push the 8 bytes to channel 1, then push `[0x00]` (present) followed
      by `[0x00]` (good CRC-8 over the 8 bytes, x⁸+x⁵+x⁴+1, reflected `0x8C`,
      checked on chip) or `[0x01]` (bad CRC) to channel 2.
   5. Run A: good CRC. Run B: bad CRC. Run C: no device (push only `[0x01]`
      to channel 2 and stop).

### PS/2

10. **`ps2_rx`** P0 = CLK, P1 = DATA, both driven by the bench at 12.5 kHz
    (4,800 cycles per period). The chip only listens. Each frame has a
    start bit (0), 8 data bits LSB first, odd parity, and a stop bit (1),
    sampled on the falling clock edge. Across 8 frames (one with bad
    parity), push each valid byte to channel 1 and `0xFF` to channel 2 for
    the bad frame.

### Low-speed USB

Both USB scenarios use P0 = D+ and P1 = D−, pulled so idle is J (P1 high,
P0 low), K is the inverse, SE0 is both low, and one bit lasts 40 cycles
(1.5 Mbit/s).

11. **`usb_ls_tx`** Channel 0 receives `[n][PID][n−1 data bytes]` (n at most
    9). The chip sends SYNC (`KJKJKJKK`), PID, data, and the on-chip CRC-16
    over the data bytes (polynomial `0x8005`, reflected, initialized to all
    ones, inverted, low byte first), LSB first, stuffing a 0 after six 1s,
    NRZI-encoding (0 toggles), ending with two bit times of SE0 and one of J
    before releasing the pins. Every edge must sit within 2 cycles of a
    40-cycle grid from the start of SYNC. Tests three packets: empty
    payload, eight `0xFF` bytes, and five payload bytes.
12. **`usb_ls_rx`** Receive-only (chip never drives). The bench sends four
    packets at random starting phases: 1.5% fast, 1.5% slow, nominal, and
    nominal (with the fourth carrying a corrupted CRC). The chip recovers
    the bit clock from edges, undoes NRZI and bit stuffing, checks CRC-16,
    pushes every post-SYNC byte (PID, data, CRC) to channel 1, then pushes
    `[0x00 good or 0x01 bad CRC][byte count]` to channel 2.

### 10 Mbit Ethernet

Each Manchester bit lasts 6 cycles (3 cycles per half-bit): 1 is low-then-high,
0 is high-then-low, sent LSB first.

13. **`eth10_tx`** P0 = TX+, P1 = TX− (both pulled low, idle low). Channel 0
    receives `[len low][len high][len bytes]` for 60- to 300-byte frames
    (destination through payload, without preamble or FCS). The chip sends
    seven `0x55` bytes, `0xD5`, the frame, and the on-chip CRC-32 FCS
    (polynomial `0x04C11DB7`, reflected, initialized to all ones, inverted,
    low byte first), driving TX− as the complement of TX+ with every
    half-bit exactly 3 cycles long, finishing with TX+ high and TX− low for
    12 to 24 cycles before going idle. Sends two frames (60 and 300 bytes)
    at least 576 cycles apart.
14. **`eth10_rx`** P2 = RX (driven by bench, idle low). The bench sends
    three frames (64, 65, and 300 bytes including FCS, with one bit flipped
    in the third) preceded by the preamble and `0xD5`, at 6 cycles per bit
    (off by up to 200 ppm) and a random starting phase (so individual
    half-bits can arrive 2 or 4 cycles long). The chip locks onto the
    preamble, detects `0xD5`, decodes every byte after it (FCS included) to
    channel 1, and at the end of each frame pushes
    `[0x00 good or 0x01 bad FCS][len low][len high]` to channel 2.

## Candidate files

1. `candidate.py`, the cycle-accurate simulator, the assembler or compiler,
   and all program sources under `programs/`.
2. A `README.md` of at most 200 lines covering the machine and ISA, itemized
   budget, concurrency, how the pads and host link map onto Tiny Tapeout's 24
   pins, and what the candidate can do that a PIO cannot.
3. A plain list of any failing scenarios, stating whether each failure stems
   from an architectural limit or lack of time.
