# Event machine · Let the edge trigger the work

This [bake-off candidate](../) takes a helper-first approach: each of two
execution lanes owns six configurable hardware helpers, and each instruction
blocks until both its triggering event and its operands are ready. While the
helpers handle bit-level timing on the wire (for example, producing each
half of a 10 Mbit/s Manchester bit in three clocks), the program manages
framing, lengths, errors, and packet boundaries.

Run this **cycle model** from the repository root with Python 3.9 or later:

```sh
python3 -m bakeoff.run --candidate cand_event --strict
python3 -m bakeoff.cand_event.selfcheck
```

All 14 benchmark scenarios pass, and the self-check verifies dual-lane
concurrency, receive phase sweeps, timing bounds, and the estimated budget.
To see the trade-off in practice, read [Ethernet receive](programs/eth10_rx.s):
its single valid sample phase and the SPI target’s clock ceiling show what
it costs to sit behind hardware helpers rather than deciding on every clock
as in the [selected state-table design](../../docs/architecture.md). No RTL
was synthesized for this candidate.

## The machine

1. **Two identical lanes**, each combining one execution engine, six helpers,
   and a dedicated 512×32 program SRAM.
2. Both lanes share the eight protocol pins, four 4-byte host FIFOs, and two
   cross-lane flags (`sig0`, `sig1`).
3. Every instruction has the form `when EVENT: action`: it stalls until its
   event is true **and** its operands are ready (FIFO data or room, idle CRC
   unit, or ready shifter), then executes in one cycle.
4. Key timing rules relative to firing cycle T:
   1. A `pin` write reaches the pad at T+1, while pin reads see values from
      2 cycles earlier.
   2. The following instruction can fire at T+2 (allowing one cycle for SRAM
      read), or T+3 after `djnz`.
   3. `#N -> t1` at T causes `when t1` to fire at exactly T+N (N ≥ 2).
      Because `act` strobes are registered, the helper acts at T+1 and any
      pin it drives updates at T+2.
   4. Timers and helpers run independently of instruction stalls, so program
      latency never accumulates into bit timing.

## Instruction encoding

Each 32-bit instruction packs a 4-bit opcode, a 6-bit event selector, and a
22-bit payload.

| Form | Effect |
|---|---|
| `[when EV:] SRC -> DST[, DST2]` | Move 16 bits. `SRC.hi` takes the high byte; `rN.hi` as DST writes only the high byte. |
| `[when EV:] #N -> DST` | Load a constant. |
| `[when EV:] add\|sub\|and\|or\|xor\|cmp\|tst rD, rS\|#N`, `shl rD`, `shr rD` | 16-bit ALU on r0..r3; sets `z` and `c`. |
| `[when EV:] act STROBE, ...` | Pulse helper commands. A bare `when EV` just waits. |
| `[when EV:] pin p0=0, p3=1, p5=z` | Drive low, drive high or release any of the eight pins at once. |
| `br EV, L` | Branch if the event is true now (never waits). |
| `[when EV:] goto L` / `call L` / `ret` | Jump; one-level subroutine. |
| `[when EV:] djnz rN, L` | Decrement and loop. |
| `trap EV -> L` / `trap off` / `resume` | Arm a one-shot escape: when EV comes, whatever the program is waiting on, jump to L. `resume` returns. |
| `halt` | Stop this lane's engine. |
| `cfg GROUP field=value ...` | Assembler shorthand for a constant moved into a configuration register. |

1. **Events:** `p0..p7` (pin high), `t0`, `t1`, `rx.full`, `tx.ready`, `tx.done`, `match`, `crc.busy`, `in0`, `in3`, `out1`, `out2`, `z`, `c`, `smp.edge`, `smp.run`, `rl.err`, `sig0`, `sig1` (prefix `!` to invert).
2. **Sources:** `r0..r3`, `fifo0`, `fifo3`, `rx`, `crc.lo`, `crc.hi`, `pins`, `t0`, `t1` (timer count).
3. **Destinations:** `r0..r3`, `fifo1`, `fifo2`, `tx`, `crc` (feed a byte), `crc.lo`, `crc.hi`, `t0`, `t1` (load and start), plus 15 configuration registers (making baud rates runtime-configurable by the host).
4. **Strobes:** `tx.tick`, `tx.flush`, `rx.shift`, `rx.clear`, `smp.arm`, `smp.stop`, `rl.clear`, `t0.stop`, `t1.stop`, `sig0.set`, `sig0.clr`, `sig1.set`, `sig1.clr`.

## Six programmable helpers per lane

| Helper | What it does | Scenarios that use it |
|---|---|---|
| Timers `t0`, `t1` | 16-bit, one-shot or repeating. A timer can restart on any event (a watchdog). `t0` is also the transmitter's bit clock. | 11 (not uart_rx, spi_target, ps2) |
| Sampler | Says *when* to sample: tracks edges on a clock pin and ticks `phase` cycles later; samples a data pin. | uart_rx, uart_3m, spi_target, ps2, usb_rx, eth_rx |
| Receive shifter | 1 to 16 bits, either order, with a capture register. Decodes NRZ, inverted or NRZI. Clocked by the sampler, by the transmitter (mid-bit or end of bit) or by `act rx.shift`. | 10 (all that receive) |
| Transmit shifter and coder | 1 to 16 bits with a holding register. Codes NRZ, NRZI or Manchester; `split` gives two ticks per bit, and a pin can carry the bit clock. | uart, spi, i2c, usb_tx, eth_tx |
| Run-length unit | Counts equal 1s; after N it inserts a 0 (send) or deletes a bit (receive). | usb_tx, usb_rx |
| CRC unit | Any polynomial up to 32 bits, either bit order, optional inverted output; one bit per cycle, a byte per feed. With `x+1` it is a parity unit. | onewire, ps2, usb_tx, usb_rx, eth_tx, eth_rx |
| Pattern matcher | Masked 16-bit compare on the live receive bits or on the pins. | eth_rx (delimiter), usb_rx (SE0) |

1. **Sampler modes:** `once` triggers on an edge and ticks every `period` until re-armed (UART); `free` re-centers a free-running bit clock on every edge (USB at ±1.5%); `gate` emits one tick per edge and ignores further edges until that tick fires (Manchester, and any externally clocked bus: SPI target, PS/2).
2. **Pin routing:** while the transmitter is active, a pin follows `tx`, `~tx`, or `clk` and otherwise reverts to its own register value, so a program presets what the line falls back to (SE0, TP_IDL, or hi-Z); `cfg od` enables hardware open-drain.
3. **Fixed pipeline:** sampler → decode → destuff → receive shifter → matcher on receive, and holding → transmit shifter → stuff → coder → pins on transmit. The program decides which bytes enter CRC, where frames end, and what status to report.

## Follow the 10 Mbit Ethernet receive loop

```
frame:  when !p2                    ; the line is idle
        act smp.arm, rx.clear
        #0xFFFF -> crc.lo           ; (and crc.hi, and #0 -> r1)
        when match: act rx.clear    ; the start delimiter: bytes are counted from here
        #12 -> t1                   ; t1 restarts on every edge, so it expires when the carrier stops
        trap t1 -> eof
byte:   rx -> fifo1, crc            ; one byte to the host and to the CRC unit
        add r1, #1
        goto byte
eof:    crc.lo -> r0                ; then compare with the residue, push status and r1, goto frame
```

## How the model accounts for latency and resources

1. **Logic depth.** The longest paths are a 32:1 event mux into the fire signal and then a write enable or pad register, a 12:1 source mux plus byte-lane mux into a register, and a 16-bit timer compare into a flag. Because the ALU (4:1 operand mux, 16-bit add, result mux) exceeds the single-cycle mux cap by one level, it takes two cycles, overlapping its second cycle with the next SRAM read, while `djnz` takes 3 cycles because its branch needs the ALU result. `tx.done` comes from a flop pre-asserted one cycle early (counted below).
2. **SRAM.** One read port per lane, explicitly modeling one read cycle per instruction.
3. **CRC.** Runs one bit per cycle (8 cycles per byte), stalling moves to or from the unit while busy.
4. **No protocol names.** UART framing is built with `shl` and `or` into a 10-bit word, and USB SYNC is the constant `0x80`.
5. **`load()`** simply fills the two SRAMs; all helper configuration happens through program instructions.

## Estimated hardware budget

| Per lane | Flops |
|---|---|
| Engine: pc 9, link 9, trap link 9, trap 16, flags 2, state 3 | 48 |
| Registers r0..r3 | 64 |
| Timers t0, t1: count 16, period 16, state 4, retrigger 6, each | 84 |
| Sampler: count 16, period 16, phase 16, config 12, state 5 | 65 |
| Receive shifter: live 16, capture 16, count 5, flags 2, config 8 | 47 |
| Transmit shifter and coder: shift 16, holding 16, count 5, state 6, config 13 | 56 |
| Run-length unit: limit 4, count 4, error 1 | 9 |
| CRC unit: register 32, polynomial 32, byte 8, count 4, config 2 | 78 |
| Pattern matcher: value 16, mask 16, source 1, flag 1 | 34 |
| Strobe register 13; pin routing (source 16, open drain 8) 24 | 37 |
| **One lane** | **522** |

| Shared | Flops |
|---|---|
| Pad registers: out 8, oe 8, input synchronisers 16 | 32 |
| Host FIFOs: 4 × (4 bytes + 5 pointer bits) | 148 |
| Host link and program loader | 70 |
| Cross-lane flags | 2 |
| **Whole chip: 2 × 522 + 252** | **1,296** of about 3,000 |

1. **SRAM:** 32,768 bits across two 512×32 macros, one per lane. The largest program is 78 words (i2c_ctrl).
2. **Gates:** roughly 4,800 combinational cells (2 × 2,015 per lane + 750 shared), itemized in `machine.py`, or about 6,100 cells with flops out of 32,000. This is an estimate from mux and adder widths, not synthesis.

## How many protocols run at once

Two, one per lane, and any two: each lane has every helper, so both can be fast ones (for example, USB receive alongside Ethernet transmit). A single lane handles full duplex (`uart_3m` transmits in its main loop and receives via `trap`). `selfcheck.py` pairs a 3 Mbaud full-duplex UART on lane 0 with a 5 MHz SPI controller on lane 1. The limits are one receive and one transmit pipeline per lane, and two host channels each way.

## Proposed Tiny Tapeout pin map

1. **`uio[7:0]`** carry P0..P7.
2. **`ui_in`:** `[3:0]` nibble in, `[5:4]` channel select, `[6]` toggle strobe, `[7]` load mode.
3. **`uo_out`:** `[3:0]` nibble out, `[7:4]` status flags (channels 1 and 2 have data, channels 0 and 3 have room).
4. Synchronizing the strobe through two flops moves a byte in roughly 8 cycles. That meets the harness's 16 cycles per channel with two active channels; with all four active, each gets a byte per 32 cycles (no scenario needs more than one byte every 48 cycles per direction).
5. In load mode, nibbles stream 8 per word into the lane named by the channel bits while engines stay in reset. The chip keeps nothing when deselected, so the host reloads up to 2 × 512 words.

## What it does that a PIO cannot

1. Hardware clock recovery from line transitions (10 Mbit Manchester receive and USB at ±1.5%).
2. On-chip programmable CRC up to 32 bits (USB CRC-16, Ethernet FCS, 1-Wire CRC-8, parity).
3. Hardware bit stuffing, destuffing, and sync pattern matching with zero instruction overhead.
4. Escapable waits: `trap` adds timeouts or aborts to any wait, whereas a PIO `wait` can block indefinitely.
5. 16-bit hardware timers: a 500 µs delay is one instruction, and timer counts can measure pulse widths directly.
6. A 16-bit ALU and four general registers to compute lengths, counts, status bytes, and addresses on chip.

## Limits found while building it

1. **Slow response to external clocks.** Because `spi_target_m0` shifts MISO in software, it passes at 2 MHz and up to 4.3 MHz (14 cycles per SCK period) in `selfcheck.py`, then fails at 4.6 MHz (13 cycles); clocking the TX shifter from the sampler's opposite edge would fix this with one config bit, but was not implemented.
2. **Zero sample-phase margin on Ethernet receive.** Only `phase` = 4 passes (3 and 5 both fail); at 60 MHz a 50 ns half-bit is only 3 samples, so real jitter would require a faster or dual-phase sampler.
3. **Large configuration surface.** There are 15 bit-packed configuration registers that fail silently if misconfigured. `eth10_rx` takes 9 setup lines before its first wait.
4. **One helper instance per lane.** The run-length unit handles either TX or RX, not both, and full-duplex CRC needs both lanes.
5. **One-shot, non-nesting `trap` and single-level `call`.** A handler that interrupts a multi-instruction sequence must leave its registers alone.
6. **No framing checks in the short programs.** `uart_rx` ignores the stop bit and `usb_ls_rx` skips validating SYNC.

## Receiver sweeps

All 14 scenarios pass, and `selfcheck.py` extends receiver testing with the same signal generators: `eth10_rx` passes 360 runs across 24 phases, ±200 ppm, and three frame sizes, while `usb_ls_rx` passes 800 runs across 16 phases, ±1.5%, and five payloads. A flipped bit and a bad CRC are both reported.

## Read the implementation

Follow [the assembler](asm.py) → [instruction encoding](isa.py) → [cycle model and budget](machine.py) → [scenario programs](programs/), plus [the two-lane concurrency test](programs/demo_two_lanes.s).
