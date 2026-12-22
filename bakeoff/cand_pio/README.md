# PIO-style machine · Put the deadline on the instruction

When a serial transmitter occasionally inserts a stuffed bit or fetches the
next byte, different paths through its loop take different numbers of
instructions. In this PIO-inspired design, any instruction tagged `@tick`
pauses until the machine's fractional timer expires while all other
instructions run at the machine's full rate. Wire transitions stay on the
bit grid as long as every path reaches the next `@tick` in time.

This [bake-off candidate](../) is a Python cycle model runnable from the
repository root with Python 3.9 or later:

```sh
python3 -m bakeoff.run --candidate cand_pio --strict
python3 -m bakeoff.cand_pio.checks
```

The [assembler](asm.py) and [simulator](chip.py) pass all 14 benchmarks,
and [checks.py](checks.py) exercises phase sweeps, concurrency, timing
assumptions, and the budget. The 1,134-flop budget is an estimate; only the
[selected state-table design](../../docs/architecture.md) was carried
through synthesis and layout. For a concrete view of where this model runs
tight, look at the [Ethernet transmitter](programs/eth10_tx.pio), where six
instructions fit inside one bit cell and the longest path uses all six (see
[timing limits](#timing-limits) before changing that loop).

## The machine

1. **Four state machines**, each with 16-bit X and Y registers, a 16-bit
   input shift register (ISR), a 32-bit output shift register (OSR), a
   program counter, one `call`/`ret` link register, an 8-bit delay counter,
   and a 16.8 fractional timer.
2. **Two synchronous single-port 512×32 memories** (A for machines 0 and 1,
   B for machines 2 and 3). A machine alone on its memory executes at 60 MHz;
   two sharing a memory alternate at 30 MHz each.
3. **Sixteen addressable pins:** physical pads `p0`–`p7` plus internal flops
   `v0`–`v7` that work as 1-bit variables (`out v0, 1`, `jpin`) and
   inter-machine signals. Pads marked open-drain release on 1 and pull low
   on 0, never driving high.
4. **Four 4-byte host FIFOs** (`pull` reads channel 0 or 3; `push` writes
   channel 1 or 2).
5. **One shared 32-bit right-shifting CRC unit** with programmable polynomial
   and match residue, tapping one bit per clock from one machine's shifts.
6. **Per-machine fractional timer** raising a tick every `period` clocks
   (16 integer plus 8 fractional bits, handling 520.83 directly), with
   `timer restart` and `timer half` to align phase.

## Instruction set

Each 32-bit word encodes `op[31:28] T[27] side_en[26] side[25:24] delay[23:16] arg[15:0]`,
allowing an optional 1- or 2-pin side-set on the first clock, a 0–255 clock
post-delay, and `@tick`. Instructions name pins directly, eliminating
pin-mapping registers.

| Instruction | What it does |
|---|---|
| `jmp [cond,] label` | Conditions: `!x`, `x--`, `!y`, `y--`, `x!=y`, `!osre`, `!isre`, `crcok`, `!crcok`. |
| `call label`, `ret` | One level of subroutine. |
| `jpin level, pin, label` | Jump if the pin is at that level. |
| `wait level, pin` | Stall until the pin is at that level. |
| `waitt level, pin, n, label` | The same, but after `n` more clocks (or on the `tick`) jump to `label` instead. |
| `in src, n` | Shift `n` bits into ISR from a pin, `x`, `y`, `null`, `ones` or `osr`. |
| `out dst, n` | Shift `n` bits out of OSR to a pin, `x`, `y` or `null` (`outdir` for pad directions). |
| `push [ch2] [, x / y / #imm]` | A byte to channel 1 or 2: the ISR byte by default, or X, Y or a constant. |
| `pull [ch3] [noblock]` | A byte from channel 0 or 3 into OSR. |
| `mov dst, [~]src [, n]` | Between `x`, `y`, `isr`, `osr`; sources also `null`, `pins`, `crc`. |
| `set x / y, imm13` | Load a constant. |
| `set`, `dir`, `toggle pin[:n], v` | Write, set the direction of, or invert up to 6 pins (the value field is 6 bits). |
| `crcinit v`, `timer restart / half`, `nop`, `halt` | Start a CRC; set the timer's phase. |

Assembler directives: `.sm n`, `.tick period`, `.shift in=left|right out=left|right`,
`.autopush [ch2]`, `.autopull [ch3]`, `.side pin[:2] [dirs]`,
`.pads out= oe= od=`, `.crc poly= residue= tap=in|out`, `.define`. Run
`python3 -m bakeoff.cand_pio.asm programs/usb_ls_tx.pio` for a listing; an
image packs 5-byte config writes followed by memories A and B for post-reset
loading.

## How the model accounts for latency and resources

1. **Synchronous memory.** The simulator tracks each memory's latched read address and executes only
   the word read from it (`rd_addr` in [chip.py](chip.py)). A solo machine drives its *next* address
   on the same clock it executes, so a taken jump costs nothing. With two machines on a memory, the
   address comes from the other machine's PC register.
2. **Logic depth.** Nothing multiplies or divides, and none of the deepest paths holds an adder:
   1. Next address: SRAM output → decode → condition (16:1 pin mux or zero
      flag) → 4:1 address mux → SRAM address (this unsynthesised path
      includes SRAM access and setup and is the main 60 MHz timing risk).
   2. `in` from pins: 16:1 pin mux → 16-bit shifter.
   3. `out`: 32-bit shifter → pin write decode.
3. **CRC.** Steps one bit per clock from 1-bit shifts only; registered
   `crcok` settles two clocks after the final bit.
4. **No protocol names.** Every helper (timer, CRC, internal pins, `waitt`,
   `toggle`, `call`) serves at least two scenarios.

## Estimated hardware budget

| Per machine | Flops | Shared | Flops |
|---|---|---|---|
| PC and link register | 18 | Pad out and enable registers | 16 |
| X and Y | 32 | Open-drain mask | 8 |
| ISR and bit count | 21 | Internal pins | 8 |
| OSR and bit count | 38 | Pad input synchronisers | 16 |
| Delay / time-out counter | 8 | CRC register, polynomial, residue, tap, flag | 101 |
| Run state | 3 | Four 4-byte FIFOs with pointers | 156 |
| Timer period and counter | 48 | Memory slot phase | 1 |
| Tick pending, settings | 14 | Loader and host link (estimate) | 100 |
| **Total per machine** | **182** | **Total shared** | **406** |

1. **Flops: 1,134** (4 × 182 + 406), 38% of the 3,000 budget.
2. **SRAM: 32,768 bits** (two 512×32 macros). The largest program here is 85 words. A one-memory
   variant (16 kbit, two machines) runs every bake-off scenario.
3. **Gates: about 7,000** combinational cells (1,500 per machine + 900
   shared), estimated from shifters and muxes, not synthesized.

## Concurrency

1. Supports four simultaneous protocols at 30 MHz each, two at 60 MHz (one
   per memory), or one at 60 MHz alongside two at 30 MHz.
2. Only `eth10_tx`, `eth10_rx`, and `usb_ls_rx` require 60 MHz; the other
   eleven pass at 30 MHz.
3. Sharing two host channels per direction and one CRC unit prevents running
   two CRC protocols simultaneously.
4. `python3 -m bakeoff.cand_pio.checks` verifies both 30 MHz sharing across
   all programs and four concurrent machines (a 115200 baud loop on memory A,
   a 3 Mbaud loop on memory B).

## Proposed Tiny Tapeout pin map

1. `uio[7:0]` map to protocol pads P0–P7.
2. `ui[3:0]` carry write nibbles, `ui[4]` selects channel 0 or 3, `ui[5]` is
   the write toggle strobe, `ui[6]` selects channel 1 or 2 to read, and
   `ui[7]` is the read strobe.
3. `uo[3:0]` carry read nibbles; `uo[4]`/`uo[5]` report room in channels 0/3,
   and `uo[6]`/`uo[7]` report data in channels 1/2.
4. At 4 clocks per synchronized nibble, the link moves two bytes each way in
   16 clocks, matching the bake-off contract.
5. After `rst_n`, the first bytes written are the image. Its header gives
   the lengths, and the machines start when the last word is in. A
   deselected chip is reloaded the same way.
6. This link is only a proposal; the harness models FIFOs directly and the
   100-flop host estimate is unverified.

## Extensions to the PIO programming model

1. **`@tick` timing:** a PIO's divider slows every instruction, so timing resolution and reaction
   time trade off, and every path through a loop has to be padded to the same length. `@tick` lets
   `usb_ls_tx` take four different paths between bits without hand-counted delays.
2. **On-chip CRC:** one programmable unit covers Ethernet CRC-32, USB
   CRC-16, 1-Wire CRC-8, and PS/2 parity (polynomial 1) instead of relying
   on a CPU.
3. **Timed waits (`waitt`):** handles USB clock recovery (an edge before the tick is a 0, a tick
   with no edge is a 1), Ethernet end of frame, and the SPI target's check of CS.
4. **512-word memories and `call`/`ret`:** versus a PIO's 32 words, so
   `i2c_ctrl` with its NACK path fits (85 words).
5. **Internal pins:** branch directly on shifted OSR bits without burning X or Y.
6. **Hardware open-drain:** lets I2C and 1-Wire write line levels directly without ever driving high.

Compared to RP2040 PIO, it omits 32-bit X/Y/ISR, `wrap`, `out exec`, bit
reversal, and CPU interrupts.

## Programs

| Scenario | Words | Bytes | How |
|---|---|---|---|
| `uart_tx` | 6 | 44 | One tick per bit. |
| `uart_rx` | 8 | 47 | The start edge sets the timer half a bit out of phase. |
| `uart_3m` | 14 | 86 | Two machines on memory A, 30 MHz each. |
| `spi_ctrl_m0`, `_m3` | 13, 12 | 72, 68 | One tick per half period; the same loop for both modes. |
| `spi_target_m0` | 18 | 82 | Follows SCK; looks at CS every other clock. |
| `i2c_ctrl` | 85 | 360 | Waits out clock stretching, flushes the message after a NACK. |
| `ws2812_tx` | 19 | 96 | Three ticks per bit. |
| `ps2_rx` | 22 | 113 | Parity from the CRC unit. |
| `onewire` | 41 | 194 | 5 µs ticks, CRC-8 by residue. |
| `usb_ls_tx` | 38 | 182 | NRZI, stuffing and CRC-16 in the program and the CRC unit. |
| `usb_ls_rx` | 50 | 230 | Clock recovery, unstuffing, CRC-16 by residue. |
| `eth10_tx` | 44 | 206 | Six clocks per bit; the path past a byte's last bit runs an instruction in all six. |
| `eth10_rx` | 36 | 169 | Waits for each mid-bit edge; the bit is read one clock later. |

## Timing limits

The fourteen passes depend on these constraints.

1. **Zero slack on Ethernet.** Both loops consume all six clocks of a bit, so the machine must be
   alone on its memory, and the TX loop is written four times (1 or 0, data or FCS) to make every
   path fit. RX samples one and four clocks after each mid-bit edge. That passes 360 phase/±200 ppm
   runs in `checks.py`, but a real line with jitter has less than one clock of margin.
2. **Unsynthesised 60 MHz next-address path.** If that path missed timing,
   taken jumps would cost two clocks and break both Ethernet loops (the
   other twelve scenarios still pass in `checks.py`).
3. **Only two scratch registers.** USB and I2C keep state in internal pins and ISR. With no adder,
   lengths are counted down from 0xFFFF and inverted.
4. **`usb_ls_rx` requires 60 MHz.** A 0-bit executes 14 instructions between
   edges (7 after the mid-bit tick), leaving at least 3 clocks of margin at
   60 MHz (passing 800 phase/±1.5% runs) but overflowing at 30 MHz (where
   those 7 instructions add 7 extra clocks).
5. **Single-pin waits.** `spi_target_m0` polls CS between SCK checks, taking
   six clocks to release MISO after CS rises.
6. **Untested scope:** host link, loader, protocols outside these 14, and
   I2C target mode.
