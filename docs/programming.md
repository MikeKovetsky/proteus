# Write a protocol for Proteus

This walkthrough builds a complete UART with **eight data bits, even parity
and one stop bit**. The stock UART programs use 8N1, so adding a
parity bit exercises the programmable LFSR, changes the frame timing, and
gives us an easy fault to inject during testing.

Everything runs from the repository root with Python 3.9 or later using only
the standard library and the Python cycle model:

```sh
python3 docs/examples/run_uart_8e1.py
```

Look for `uart_8e1: ok`. The script compiles a transmitter, a receiver, and
a full-duplex pair, verifies the pin waveforms in both directions, and
injects deliberately corrupted frames. The **duplex image occupies 36 of the
512 table rows**. The sections below walk through how every row and clock
cycle is accounted for.

[Transmit](#4-the-transmitter) · [Read a listing](#5-compile-it-and-read-the-listing) · [Receive](#6-the-receiver) · [Simulate](#8-run-it-on-the-model) · [Protocol patterns](#11-patterns-from-the-bench-programs) · [Dispatch and trace](#13-beyond-the-uart)

## 1. The workflow

Work through four decisions in order:

| Decide | Write down | Check |
|---|---|---|
| Wire contract | Idle levels, sample edges, bit order, clock error and error handling | A decoder that only sees pin levels |
| Schedule | P0–P7 mappings, channels, machines and turns per bit | Shortest legal input pulse and longest path to the next sample |
| State machine | One `.fsm` file with actions and successor rules | [Compiler listing](isa.md#51-the-listing) including copies |
| Image | Table, machine configuration and shared classifier rules | [Loader and trace](info.md) on simulated RTL |

At 60 MHz, one microsecond equals 60 clocks. The [architecture guide](architecture.md)
explains how multiple machines share those clocks, and the [ISA reference](isa.md)
lists every field limit and compiler error message.

## 2. Seven rules of timing

Keep these seven hardware rules in mind whenever you count clocks:

1. **Budget turns, not just raw clocks.** With n active machines, each
   machine gets one turn every n clocks. An ordinary state takes one turn,
   whereas loops, macros, and `hold` statements can span many turns.
2. **Read old values first, update together.** In `TX=d, shift`, the pin
   outputs the current end bit of S before S shifts, and every other action
   on the same line sees those same starting values.
3. **Test the value you actually mean.** `K-=1 => kz: done` evaluates K
   before the decrement. To branch on the post-decrement value, test on the
   next line or at the end of a multi-turn `hold`.
4. **Count a hold once.** `hold n` lasts n turns in total, including the
   first turn that performs the line's actions. Branch rules run on the
   final turn, so for n ≥ 2 they see the updates from the first turn.
5. **Account for pad latency.** The default input synchronizer adds two
   clocks and the output register adds one. With a single machine, a gated
   `when` pin action reacts in three clocks, while branching into a
   pin-writing state takes four. A program that reads back a pin it drives
   itself sees its own change three clocks later.
6. **Keep waits idempotent.** Because a waiting state executes on every turn
   until its guard holds, only pin operations may share a line with `wait`
   or `halt`. Put FIFO pops or register updates on a separate line so a wait
   cannot pop a byte twice.
7. **Give the CRC flag one turn to settle.** The `crc` match flag is
   registered and trails the LFSR by one turn. Insert an intervening state,
   or use a `hold` of at least three turns when stepping the LFSR and
   testing `crc` on the same line.

## 3. The UART 8E1 wire contract

Our example UART follows five rules:

1. The serial line idles high.
2. Each frame is 11 bits long: a start bit (0), 8 data bits least
   significant bit first, an even parity bit, and a stop bit (1).
3. Even parity makes the total count of 1s across the data bits and the
   parity bit even, so the parity bit is the XOR of the 8 data bits.
4. At 115,200 baud, one bit lasts 60,000,000 / 115,200 = 520.83 clocks. Our
   program uses 521, 0.03% slow, well inside standard UART tolerance.
5. The transmitter drives P0 using bytes sent by the host on channel 0. The
   receiver samples P1, sends valid bytes to the host on channel 1, and
   routes any byte with a bad parity bit or a 0 stop bit to channel 2.

We compute parity with the LFSR: setting `poly=1` makes every step XOR the
incoming bit into LFSR bit 0 while keeping all higher bits at 0. That leaves
the running parity in bit 0, ready to drive out with `c`.

## 4. The transmitter

Here is [docs/examples/uart_8e1_tx.fsm](examples/uart_8e1_tx.fsm):

```
machine tx
    out   TX=P0
    order lsb                        # the data bit d is S[0], so a byte goes out LSB first
    crc   poly=1                     # a 1-bit LFSR: each step XORs one bit into bit 0, the running parity
    const BIT = 60000000 / 115200    # clocks per bit; the compiler rounds it to 521

idle:   TX=1, wait rx0               # the line idles high until the host has given a byte
        S=pop0, K=8, crc=0           # the byte, 8 bits to go, parity 0
        TX=0, hold BIT               # start bit
bit:    TX=d, shift, crc+=d, K-=1, hold BIT => kz: parity | bit
parity: TX=c, hold BIT               # even parity: the XOR of the 8 data bits, read from the LFSR
        TX=1, hold BIT => idle       # stop bit
```

Walking through it line by line:

1. `machine tx` opens the single machine in this file. `out TX=P0` binds
   logical output 0 to P0, `order lsb` selects `S[0]` as the data bit `d`,
   `crc poly=1` configures the one-bit parity LFSR, and `const BIT` defines
   a compile-time integer constant (rounded by the compiler).
2. `idle` drives the line high and stays put until `rx0` reports that
   channel 0 has a byte. Because a `wait` line may only touch pins, the FIFO
   pop goes on the next line.
3. The pop line loads the byte into S, sets the bit counter K to 8, and
   clears the parity LFSR in one clock: one bus move, one counter load, and
   one LFSR operation, which is what one line allows.
4. The start-bit line drives 0 and holds for `BIT` clocks.
5. On its first clock, `bit` drives the current data bit, shifts S to bring
   the next bit into `S[0]`, folds the outgoing bit into the parity LFSR,
   and decrements K. Because reads happen before updates, both `TX=d` and
   `crc+=d` see the bit being sent. The line lasts `BIT` clocks and tests
   its branch rules on the final clock, after `K-=1` has taken effect: once
   the eighth bit finishes, K is 0 and execution moves to `parity`;
   otherwise it loops back to `bit`.
6. `parity` drives LFSR bit 0 (the XOR of all eight data bits) for one bit
   time.
7. The stop-bit line drives 1 for one bit time and returns to `idle`.

Each frame lasts 11 x 521 clocks. When bytes are queued back to back, passing
through `idle` and the pop line adds 2 extra clocks to the stop bit.

## 5. Compile it and read the listing

Run the compiler to inspect how those states map onto SRAM entries:

```
python3 -m bakeoff.cand_table.compiler docs/examples/uart_8e1_tx.fsm
```

```
docs/examples/uart_8e1_tx.fsm: 10 states in 13 entries (0 unused), image 123 bytes
  0  tx.idle                TX=1                                     -> 0 | rx0 [idle line12]
  1  tx.line12              S=pop0, crc=0, K=8                       -> 12 [line13]
  2  tx.line13.hold         -                                        -> 2 | tz [line13.hold bit]
  3  tx.bit                 TX=d, shift 0, crc+=d, K-=1, T=519       -> 4 [bit.hold]
  4  tx.bit.hold            -                                        -> 4 | tz,kz [bit.hold bit bit.hold parity]
  5  tx.bit                 TX=d, shift 0, crc+=d, K-=1, T=519       -> 4 [bit.hold]
  6  tx.bit.hold            -                                        -> 4 | tz,kz [bit.hold bit bit.hold parity]
  7  tx.parity              TX=c, T=519                              -> 8 [parity.hold]
  8  tx.parity.hold         -                                        -> 8 | tz [parity.hold line16]
  9  tx.line16              TX=1, T=519                              -> 10 [line16.hold]
 10  tx.line16.hold         -                                        -> 10 | tz [line16.hold idle]
 11  tx.idle                TX=1                                     -> 0 | rx0 [idle line12]
 12  tx.line13              TX=0, T=519                              -> 2 [line13.hold]
```

Four details stand out in the listing:

1. Each `hold BIT` line expands into two states: the action state, which
   loads `T=519` (521 - 2), and a `.hold` state that waits for the timer to
   reach zero. Unlabeled lines take their names from their source line
   numbers.
2. Entry 4 is the bit loop's four-way decision. Its aligned block (entries 4
   through 7) holds the four successors in order (neither, `tz`, `kz`, and
   both), which mean keep waiting, next bit, keep waiting, and parity. Copies
   of `bit` and `bit.hold` fill that block, and a copy of `idle` sits beside
   `line16.hold`, which is why 10 states occupy 13 entries.
3. The binary image totals 123 bytes: 1 byte for the machine count, 16 bytes
   for machine configuration, 2 bytes for the entry count, and 8 bytes per
   entry.
4. Entry 7 drives LFSR bit 0 (`TX=c`), whereas `bit` drives the shifter bit
   (`TX=d`).

Whenever the compiler rejects a program, it prints `file:line: message`
along with the offending line and exits with status 1. See [isa.md, "Limits
and error messages"](isa.md#6-limits-and-error-messages) for every
diagnostic.

## 6. The receiver

Here is [docs/examples/uart_8e1_rx.fsm](examples/uart_8e1_rx.fsm):

```
machine rx
    in    RX=P1
    order lsb                        # bits enter at S[7] and move down: the first one ends in S[0]
    crc   poly=1 match=0             # the running parity; data and parity bit XOR to 0 when they agree
    const BIT = 60000000 / 115200    # 521 clocks per bit

idle:   wait !RX                     # the start bit's falling edge
        K=8, crc=0
        hold BIT + BIT/2 - 2         # to the middle of data bit 0
bit:    shift RX, crc+=RX, K-=1      # take one bit into the shifter and into the parity
        => kz: parity                # a rule sees K as the clock began, so test it one line later
        hold BIT - 2 => bit          # a bit is BIT clocks: 1 + 1 + (BIT - 2)
parity: hold BIT - 2                 # to the middle of the parity bit
        crc+=RX                      # the parity bit joins the sum
        hold BIT - 1                 # to the middle of the stop bit; the crc flag has caught up by then
        => RX & crc: good            # the stop bit must be 1 and the parity right
        push2=S                      # an error: the byte goes to channel 2
        wait RX => idle              # and the line must be high before the next start bit
good:   push1=S => idle
```

To place every sample right in the middle of its bit cell, trace the clocks
starting from clock e, when the start bit's falling edge hits the pin:

1. Because of the two-clock input synchronizer, `wait !RX` detects the low
   level on clock e + 2 and exits.
2. `K=8, crc=0` executes on clock e + 3, and the initial hold begins on
   clock e + 4.
3. If the hold lasts H clocks, `bit` executes on clock e + 4 + H and sees
   the pin level from two clocks earlier, e + 2 + H.
4. The center of data bit 0 lies 1.5 bit times after the start edge
   (e + 781), so we need H = 1.5 x BIT - 2, written `hold BIT + BIT/2 - 2`.
5. Each subsequent data bit takes `bit` (1 clock), the `kz` branch (1 clock),
   and `hold BIT - 2`: exactly one bit time from sample to sample.
6. After the eighth bit, `parity` waits `BIT - 2` clocks so `crc+=RX`
   samples the center of the parity bit.
7. One bit time later, the final check samples the center
   of the stop bit and checks `crc` on the same turn. Although `crc` lags
   the LFSR by one clock, the bit-long hold gives it plenty of time to
   settle.
8. If the stop bit is 0 (a framing error), `wait RX` holds off returning to
   `idle` until the line rises again so a long break is reported once rather
   than retriggering immediately.

Because the receiver only listens, it declares no outputs.

## 7. Two protocols at once

Since the transmitter uses P0 and channel 0 while the receiver uses P1 and
channels 1 and 2, both can share a single image as two independent machines.
With two machines active, each gets a turn every second clock, so its timer
counts two-clock turns instead of single clocks. The only required edit is
halving `const BIT` in both programs:

```
    const BIT = 60000000 / 115200 / 2    # 260 turns, 520 clocks
```

The receiver's "- 2" synchronizer adjustment now counts turns rather than
single clocks, shifting its sample point by a clock or two out of 520, well
within margin. The test script below combines the two files, applies that
substitution, and exercises both directions simultaneously.

## 8. Run it on the model

Run the full self-check script:

```
python3 docs/examples/run_uart_8e1.py
```

A passing run exits with status 0 and prints:

```
tx: 10 states in 13 entries, a 123-byte image
rx: 17 states in 22 entries, a 195-byte image
duplex: 27 states in 36 entries, a 323-byte image
tx: sent 00 55 a7 ff 31 80, decoded 00 55 a7 ff 31 80 from P0
rx at +2%: channel 1 got 12 c3 7e 80 (wanted 12 c3 7e 80), channel 2 got 5a 2d (wanted 5a 2d)
duplex at +2%: sent 00 55 a7 ff 31 80, decoded 00 55 a7 ff 31 80 from P0
duplex at +2%: channel 1 got 12 c3 7e 80 (wanted 12 c3 7e 80), channel 2 got 5a 2d (wanted 5a 2d)
rx at -2%: channel 1 got 12 c3 7e 80 (wanted 12 c3 7e 80), channel 2 got 5a 2d (wanted 5a 2d)
duplex at -2%: sent 00 55 a7 ff 31 80, decoded 00 55 a7 ff 31 80 from P0
duplex at -2%: channel 1 got 12 c3 7e 80 (wanted 12 c3 7e 80), channel 2 got 5a 2d (wanted 5a 2d)
uart_8e1: ok
```

Here is what [run_uart_8e1.py](examples/run_uart_8e1.py) verifies:

1. It compiles the transmitter, the receiver, and the two-machine duplex
   image from section 7.
2. For the transmitter, it feeds six bytes into channel 0, runs the cycle
   model, and checks P0 with its own 8E1 decoder: start, parity, and
   stop bits must match, every transition must fall within 2% of the bit
   grid, the line must stay high until 11 bit times after the start edge
   (within the same 2%), and no extra frame may appear after the six bytes.
3. For the receiver, it drives six frames onto P1, including one parity error
   and one 0 stop bit, first 2% fast and then 2% slow, requiring the four good
   bytes on channel 1 and the two bad bytes on channel 2.
4. It fails if the chip and testbench ever drive a pin to
   opposite levels.

We also checked that the script catches broken programs. Every one of these
faults causes a failure: inverting parity with `TX=!c`, dropping `crc+=d`,
setting `K=7`, shortening the stop bit to half a bit, setting `match=1` in
the receiver, omitting `crc+=RX` on the parity bit, dropping `RX &` from the
final test, replacing `wait RX` with `nop`, or changing the initial hold to
`BIT - 2`.

### Writing your own script

The minimal script below compiles a program, queues one byte, and prints
every edge on P0:

```python
import sys
sys.path.insert(0, ".")                       # run from the repository's root
from bakeoff.cand_table.chip import TableChip
from bakeoff.cand_table.compiler import compile_file
from bakeoff.harness.sim import Sim, edges

result = compile_file("docs/examples/uart_8e1_tx.fsm")
sim = Sim(TableChip(), result.image)          # every pin pulled high
sim.send(0, b"\x41")                          # the host gives channel 0 one byte
sim.run(7000)                                 # 7,000 clocks at 60 MHz
print(edges(sim.wave, 0))                     # every change of P0 as (clock, level)
```

That prints `[(0, 1), (19, 0), (540, 1), (1061, 0), (3666, 1), (4187, 0), (5229, 1)]`:
the start bit falls on clock 19, and every subsequent edge lands an integer
multiple of 521 clocks later. Because 0x41 has two 1s, its even parity bit
is 0: the line drops for bit 7 at clock 4187 and remains low through the
parity bit until the stop bit rises at 19 + 10 x 521.

Undriven pins default to pulled high; for a signal that rests low (such as
an idle-low clock), specify pull levels via `Sim(chip, image, pull=0xFE)`
(which pulls P0 low). When writing a testbench:

1. Drive inputs with `sim.set(pin, level)` before each `sim.tick()`, just as
   `run()` in run_uart_8e1.py does.
2. Read bytes pushed to the host with `sim.received(1)` and `sim.received(2)`.
3. Judge pin waveforms with a decoder written from the protocol spec, never
   from the state machine itself.

To debug a misbehaving program, log state transitions directly from
`sim.chip.mach[m].state`, which holds the SRAM entry number machine m will
execute next:

```python
sim = Sim(TableChip(), result.image)
sim.send(0, b"\x41")
last = None
for _ in range(1200):
    sim.tick()
    state = sim.chip.mach[0].state
    if state != last:
        print(sim.cycle, state, result.listing[state].split()[1])
        last = state
```

That prints each clock and state entry: `1 0 tx.idle`, `17 1 tx.line12`,
`18 12 tx.line13`, `19 2 tx.line13.hold`, `539 3 tx.bit`, and so on. You can
also inspect `T`, `N`, `K`, `J`, `S`, `R`, and `crc` on `sim.chip.mach[0]`.

## 9. Load it into the chip

To save a compiled image to a binary file for a hardware host:

```
python3 -c "import sys; from bakeoff.cand_table.compiler import compile_file; sys.stdout.buffer.write(compile_file(sys.argv[1]).image)" docs/examples/uart_8e1_tx.fsm > uart_8e1_tx.bin
```

The resulting `uart_8e1_tx.bin` is 123 bytes long, beginning with
`01 00 00 00 00 01 00 00 00` (one machine, its pin map, and polynomial 1).
To run it, the host resets Proteus, writes the image bytes to port 2 one
nibble at a time, and waits for RUNNING. See [isa.md, "Load into the chip"](isa.md#73-load-into-the-chip)
for the sequence and [info.md](info.md#the-host-link) for the exact strobe
timing.

## 10. Variations

Each of these variations was run through the same checks:

1. **Odd parity:** change the transmitter's parity line to `TX=!c` and the
   receiver's config to `match=1`. Update the test script's `parity()` helper
   to invert its result (`... & 1 ^ 1`) as well, or it will reject both
   programs.
2. **Two stop bits:** change the transmitter's stop line to
   `TX=1, hold 2*BIT => idle`. The receiver works unchanged because it only
   validates the first stop bit.
3. **Different baud rates:** adjust `BIT`. At 60 MHz a bit must last at least a
   few clocks; the bench program [uart_3m.fsm](../bakeoff/cand_table/programs/uart_3m.fsm)
   runs at 3 Mbaud (20 clocks per bit).

## 11. Patterns from the bench programs

All 14 reference programs live in [bakeoff/cand_table/programs/](../bakeoff/cand_table/programs/)
and pass their benches in [bakeoff/harness/benches/](../bakeoff/harness/benches/).
The [CAN, JTAG and SWD programs](../test/sealed/programs/) were written
later by agents working from these docs alone. The three patterns
below cover most of what a new protocol needs.

### 11.1 Bit loops with the shifter and a counter

The standard bit loop drives or samples a bit, shifts S, decrements K, and
exits when K hits 0. In the simplest case, the transmitter above,
`hold` keeps each bit to a single line. When every bit, including the first
bit of the next byte, must keep an exact clock period, budget clocks along
every path around the loop and fold byte-boundary work into the bit's idle
clocks. Here is how [spi_ctrl_m0.fsm](../bakeoff/cand_table/programs/spi_ctrl_m0.fsm)
maintains a steady 12-clock SCK period across byte boundaries:

```
bit:    SCK=0, MOSI=d, hold 6        # clocks 0-5: falling edge, data out
        SCK=1, hold 3                # clocks 6-8: rising edge
        shift MISO, K-=1 => kz: byte # clock 9: MISO at that edge. The rule sees K as it was: 7 down to 0
        hold 2 => bit                # clocks 10-11
byte:   push1=S => nz: last | rx0: load # clock 10: the byte read, and is the next one here?
        wait rx0                     # it is not: the clock stops
load:   S=pop0, K=7, N-=1 => bit     # clock 11: the next byte to send
```

Both routes from clock 10 back to `bit` take exactly 2 clocks: either
`hold 2`, or `byte` followed by `load`. The clock pauses only if the host
falls behind. Keep counting clocks in comments like this, and follow two
habits from this snippet:

1. **Account for pad latency when sampling.** An output write reaches the
   pad one clock later and an input read sees the pin from 2 clocks earlier,
   so placing `shift MISO` on the same line as a clock edge would sample
   MISO 3 clocks too early. Placing it 3 clocks after the rising edge aligns
   the sample with the edge.
2. **Always check `rx0` before popping.** Popping an empty FIFO returns 0
   silently without raising a flag.

Two alternative timing styles show up in other bench programs:

1. **Run timer T in the background.** Since T counts down in every state,
   load it at the start of a bit, do bookkeeping while it runs, and finish
   with `wait tz`. [ws2812_tx.fsm](../bakeoff/cand_table/programs/ws2812_tx.fsm)
   uses this to fetch bytes and count pixels inside each 75-clock LED bit.
2. **Unroll one line per clock with matched path lengths.** At 6 clocks per
   bit, [eth10_tx.fsm](../bakeoff/cand_table/programs/eth10_tx.fsm) writes
   six explicit lines per bit and balances every branch path to six lines so
   no half-bit is ever stretched.

Because K maxes out at 15 and S holds 8 bits, multi-byte transfers count
bytes with J or N. For example, [onewire.fsm](../bakeoff/cand_table/programs/onewire.fsm)
reads 8-byte ROM codes using J.

### 11.2 Edges, time-outs and clock recovery

Writing `wait => edge: X | tz: Y` waits for input A to toggle while watching
timer T as a timeout. That single pattern implements timeouts, end-of-frame
detection, and (when every edge reloads T) clock recovery that resynchronizes
to the sender on every transition. This simplified single-edge Ethernet
fragment begins right after the start-of-frame delimiter (the [shipped
Ethernet receiver](../bakeoff/cand_table/programs/eth10_rx.fsm) adds
half-cycle sampling, covered in section 13):

```
frame:  K=8, N=0, crc=init
        T=9
idle:   wait => edge: bit | tz: end  # no edge for two bit times: the frame is over
bit:    shift RX, crc+=RX, K-=1, T=9 # edge + 1
        => kz: byte                  # edge + 2
        nop
        nop => idle                  # edge + 4
byte:   push1=S, N+=1, K=8           # edge + 3
        nop => idle
```

Because Manchester encoding places a transition in the middle of every bit,
the receiver samples one clock after that transition, ignores the next three
clocks to skip any boundary transition between bits, and waits for the next
mid-bit edge. Reloading T on every edge means the timer runs out only
once the line stops changing, marking end of frame.
[usb_ls_rx.fsm](../bakeoff/cand_table/programs/usb_ls_rx.fsm) applies the
same mechanism to NRZI: `wait => edge: data0 | tz: data1` treats an edge as
a 0 and a full bit cell without an edge as a 1, restarting T on each edge.
Note that `edge` is only observed while a line actively tests it, so per-bit
bookkeeping must finish before the earliest next transition can arrive (for
instance, the line checking CRC after a byte also tests `edge`).

Other forms of the same idea:

1. **Plain level timeouts:** [onewire.fsm](../bakeoff/cand_table/programs/onewire.fsm)
   releases the bus and checks 10 us later for a shorted line (`DQ=z, hold 10*US`,
   `=> !DQI: absent`), then waits another 60 us to see whether a device
   pulled the bus low (`hold 60*US`, `=> DQI: absent`).
2. **Bounded waits for slow peers:** [i2c_ctrl.fsm](../bakeoff/cand_table/programs/i2c_ctrl.fsm)
   releases SCL and executes `wait => SCLI: high | tz: tick` to allow clock
   stretching. Because T alone maxes out at 1.09 ms, the program extends the
   timeout to 25 ms by using the unused LFSR as a round counter:
   `tick: crc>>=1, T=65535 => crc: stuck | cwait` gives up once all 1s have
   shifted out of the LFSR.
3. **Settle before watching `edge`.** Because `edge` compares input A
   against its remembered level from the previous turn, and that remembered
   level counts as 1 after reset, eth10_rx opens with `hold 4` to avoid a false initial
   edge.

By default `edge` watches only input A; enabling `edge_b` makes it watch
both A and B. The shipped [Ethernet program](../bakeoff/cand_table/programs/eth10_rx.fsm)
pairs both clock phases on P2, nudges its predicted bit center by half a
clock whenever an edge lands early or late, uses T to detect sustained clock
drift, and closes the frame on a missing mid-bit transition.

### 11.3 CRC and parity

The LFSR handles both parity and CRCs: configure it with a
bit-reversed polynomial, feed in every bit, and either shift the result out
or compare it against a match residue.

| Program | `crc` line | What it computes |
|---|---|---|
| [ps2_rx.fsm](../bakeoff/cand_table/programs/ps2_rx.fsm) | `poly=1 match=1` | Odd parity over 8 data bits and the parity bit |
| [onewire.fsm](../bakeoff/cand_table/programs/onewire.fsm) | `poly=0x8C match=0` | CRC-8, x^8 + x^5 + x^4 + 1; a good ROM code leaves 0 |
| [usb_ls_tx.fsm](../bakeoff/cand_table/programs/usb_ls_tx.fsm) | `poly=0xA001 init=0xFFFF` | CRC-16, x^16 + x^15 + x^2 + 1, sent inverted |
| [usb_ls_rx.fsm](../bakeoff/cand_table/programs/usb_ls_rx.fsm) | `poly=0xA001 init=0xFFFF match=0xB001` | The same, checked by its residue over data and CRC |
| [eth10_tx.fsm](../bakeoff/cand_table/programs/eth10_tx.fsm) | `poly=0xEDB88320 init=0xFFFFFFFF` | CRC-32, sent inverted |
| [eth10_rx.fsm](../bakeoff/cand_table/programs/eth10_rx.fsm) | `poly=0xEDB88320 init=0xFFFFFFFF match=0xDEBB20E3` | CRC-32, checked by its residue |

To use it:

1. **Feed bits in place.** Transmitters step the LFSR on the same line that
   sends the bit (`TX=d, shift, crc+=d`), and receivers step it alongside
   the incoming shift (`shift RX, crc+=RX`). Initialize first with `crc=0`
   or `crc=init`.
2. **Transmit the CRC.** Drive the output from LFSR bit 0 and
   shift the LFSR right once per bit. For example, eth10_tx transmits an
   inverted LSB-first CRC with `TXP=c, TXN=!c` followed three clocks later
   by `TXP=!c, TXN=c, crc>>=1`.
3. **Verify a received CRC.** Feed the received CRC bits through the LFSR as
   well, leave one intervening turn for the registered flag, and test `crc`
   against `match`. When the sender inverts the transmitted CRC, `match` is
   the nonzero CRC residue rather than 0.
4. **Handle MSB-first CRCs by bit-reversing.** Any MSB-first CRC works on
   the same right-shifting LFSR if you bit-reverse its polynomial, initial
   value, and match residue across the CRC's width and feed bits in the
   order its definition takes them. For example, CAN's 15-bit 0x4599 reverses to `poly=0x4CD1`.

### 11.4 More, in one line each

1. **Length-prefixed transfers:** pop an 8-bit count with `N=pop0` and loop
   until `nz` ([spi_ctrl_m0.fsm](../bakeoff/cand_table/programs/spi_ctrl_m0.fsm)),
   or pop a 16-bit count with `N=pop0` followed by `Nhi=pop0`
   ([eth10_tx.fsm](../bakeoff/cand_table/programs/eth10_tx.fsm)).
2. **Open-drain buses:** drive `X=0` and `X=z`, or `X=od` for shift-register
   bits, while declaring an `in` on the same pin to read the wire
   ([i2c_ctrl.fsm](../bakeoff/cand_table/programs/i2c_ctrl.fsm),
   [onewire.fsm](../bakeoff/cand_table/programs/onewire.fsm)).
3. **Code reuse:** use a macro when each call site differs and `call` when
   the sequence is identical ([i2c_ctrl.fsm](../bakeoff/cand_table/programs/i2c_ctrl.fsm)
   uses both).
4. **NRZI and bit stuffing:** use `toggle` on zeros while counting
   consecutive ones in J and inserting a stuffed bit after six
   ([usb_ls_tx.fsm](../bakeoff/cand_table/programs/usb_ls_tx.fsm)).
5. **Stream framing:** shift every incoming bit into S and test `S==0xD5` on
   the next line to spot a start delimiter
   ([eth10_rx.fsm](../bakeoff/cand_table/programs/eth10_rx.fsm)).
6. **Minimum pad-to-pad latency:** `MISO=z when CS` releases the output on
   the turn that sees CS rise
   ([spi_target_m0.fsm](../bakeoff/cand_table/programs/spi_target_m0.fsm)).
7. **Host status channels:** send good data on channel 1 and status codes on
   channel 2, checking `tx1` before pushing whenever the host might fall 4
   bytes behind.

## 12. Before you call a program done

- [ ] Inspect the compiler listing for unreachable states, warnings, and
      total SRAM row count.
- [ ] Count every path around the tightest timed loop, including waits,
      counter checks, and subroutine returns.
- [ ] Double-check whether each branch sees old or updated register values,
      leaving an extra turn for `crc` and two input clocks for the default
      synchronizer.
- [ ] Test at both the slowest and fastest legal peer speeds, with the final
      machine count and a deliberately stalled host.
- [ ] Inject faults into parity, counters, or branches to confirm your
      decoder catches them, then verify the compiled image through the
      [RTL pins](../test/).

## 13. Beyond the UART

The five sections below cover tight races, opcode classification, SPI
resets, half-clock sampling, and tracing.

### Decide which request won

In the [Adversarial Exchange](../examples/adversarial_exchange/venue.fsm),
a single state observes both MATCH and CANCEL on the same turn:

```text
race:   wait => MATCH & CANCEL: fill | MATCH: fill | CANCEL: cancel
```

| MATCH | CANCEL | Next state |
|---|---|---|
| 0 | 0 | Stay in `race` |
| 1 | 0 | `fill` |
| 0 | 1 | `cancel` |
| 1 | 1 | `fill`, selected by the first rule |

Changing only the first target from `fill` to `cancel` reverses the tie
without touching any non-tied case. Run `make -C examples/adversarial_exchange demo`
with the [simulation tools](../test/) sourced to compare the two compiled
images; the [learned venue](../examples/mystery_exchange/) uses this exact
pattern for six separate tie rules.

### Classify a byte in one turn

When specific bits of S already encode the branch, slice S directly. For
example, the [USB transmitter](../bakeoff/cand_table/programs/usb_ls_tx.fsm)
writes `dispatch S[1:0] => check | 2: eop`. When several unrelated opcodes
share a handler, declare rules in the shared masked classifier instead. The
[complete classifier example](isa.md#413-indexed-dispatch) maps `83 87 03`
to `01 02 00` in 98 image bytes. Always check the listing for block-alignment
padding and verify overlapping rules in priority order.

### Escape a stopped SPI clock

To let an SPI target recover from a reset even when SCK is frozen, declare
four inputs (`in SCK=P0, MOSI=P1, CS=P3, NRST=P4`) and add `guard_c` on its
own line (note that using a fourth input replaces the `rx3` condition).
A low NRST makes `guard_c` force logical CS high until both physical pins
return high. Include a CS exit in every selected wait state, release MISO on
exit, and check NRST to branch to your reset handler. The [SPI generator](../learn/host/clone_spi.py)
expects NRST low for at least 1 µs followed by CS deselected before the next
transfer; test reset with SCK both running and stopped.

### Recover timing between clock edges

To sample twice per clock cycle, bind `in RX=P2, RXH=P2.half` and enable
`edge_b`. At 60 MHz, the two samples sit 8.33 ns apart. The Ethernet
receiver inspects levels on both sides of its predicted mid-bit transition
and nudges the next sample point in half-clock steps. After editing receiver
timing, run `make -C test eth-phase` to sweep phase, clock drift, edge
displacement, and frame recovery.

### Read a trace

To record bus traffic without adding extra states to your program, wait for
RUNNING, send `03`, your watch mask, and `02` to port 3, then run the
transaction. Send `00` to stop recording and read pins/delta byte pairs
until HAS_BYTE drops; at that point bit 0 indicates whether
the capture was truncated. Each delta counts clocks up to the new sample,
recording synchronized inputs and internally driven outputs. Follow the
[trace protocol](info.md#port-3-trace) to reconstruct timestamps, and use an
external instrument to measure physical propagation delay.
