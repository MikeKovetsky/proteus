# State table · The compiler and cycle model behind Proteus

Proteus turns the choice of the next instruction into a table lookup.
A single 64-bit row can operate on pins, move a byte, update counters and
choose a successor. The compiler pays for this by placing branch targets
next to one another, sometimes in several copies.

This directory started as one of [three competing architectures](../).
It now contains the compiler, the reference simulator and the protocol
library used by the [RTL tests](../../test/). The [ISA](../../docs/isa.md)
defines the binary contract and the [programming guide](../../docs/programming.md)
builds a UART with parity from scratch.

## Read one branch

From the repository root, use Python 3.9 or later and the standard library.

```sh
python3 -m bakeoff.cand_table.compiler bakeoff/cand_table/programs/uart_tx.fsm
python3 -m bakeoff.cand_table.test_compiler
python3 -m bakeoff.cand_table.selfcheck
python3 -m bakeoff.run --candidate cand_table --strict
```

Find `tx.bit.hold` at entry 4. The timer and bit count choose among
`[bit.hold bit bit.hold stop]`. A timer still running means wait, even if
the last bit has already been shifted. Two rows therefore point to the
same logical state. Eight states occupy eleven rows in the 107-byte image.
The [address walkthrough](../../docs/architecture.md#following-a-compiled-branch)
shows the full layout.

## Current benchmark images

All fourteen pass. Source lines count nonblank code after removing comments.
States count the compiler’s expanded states. Rows and bytes include layout
costs. A rule block adds one count byte and three bytes per masked rule.

| Program | Source lines | Machines | States | Rows | Rules | Image bytes |
|---|---:|---:|---:|---:|---:|---:|
| [uart_tx](programs/uart_tx.fsm) | 9 | 1 | 8 | 11 | 0 | 107 |
| [uart_rx](programs/uart_rx.fsm) | 14 | 1 | 13 | 17 | 0 | 155 |
| [uart_3m](programs/uart_3m.fsm) | 22 | 2 | 21 | 29 | 0 | 267 |
| [spi_ctrl_m0](programs/spi_ctrl_m0.fsm) | 20 | 1 | 22 | 28 | 0 | 243 |
| [spi_ctrl_m3](programs/spi_ctrl_m3.fsm) | 19 | 1 | 21 | 27 | 0 | 235 |
| [spi_target_m0](programs/spi_target_m0.fsm) | 23 | 1 | 19 | 34 | 0 | 291 |
| [i2c_ctrl](programs/i2c_ctrl.fsm) | 78 | 1 | 97 | 109 | 0 | 891 |
| [ws2812_tx](programs/ws2812_tx.fsm) | 25 | 1 | 23 | 31 | 0 | 267 |
| [ps2_rx](programs/ps2_rx.fsm) | 25 | 1 | 20 | 30 | 0 | 259 |
| [onewire](programs/onewire.fsm) | 33 | 1 | 37 | 41 | 0 | 347 |
| [usb_ls_tx](programs/usb_ls_tx.fsm) | 50 | 1 | 68 | 90 | 0 | 739 |
| [usb_ls_rx](programs/usb_ls_rx.fsm) | 56 | 1 | 44 | 87 | 4 | 728 |
| [eth10_tx](programs/eth10_tx.fsm) | 63 | 1 | 64 | 74 | 0 | 611 |
| [eth10_rx](programs/eth10_rx.fsm) | 87 | 1 | 97 | 136 | 0 | 1,107 |

## How a program reaches the pins

1. [compiler.py](compiler.py) expands macros, lowers timed holds, resolves
   ordinary and indexed branches and packs aligned successor blocks.
   Machine m begins at address m. A single link register permits one level
   of subroutines. Shared code reduced the I²C controller’s footprint from
   an early 1,195-byte version.
2. [entry.py](entry.py) encodes machine settings, optional shared classifier
   rules and the two 32-bit words of every row. Index a two-bit slice or
   nibble of S directly, or dispatch on a 4-, 8- or 16-way masked class.
3. [chip.py](chip.py) runs the image one clock at a time. The [harness](../harness/sim.py)
   supplies pad latency, external levels and host traffic. The model loads
   an image directly. The [real loader](../../docs/info.md#loading-a-program)
   writes byte lanes through the nibble interface.
4. [selfcheck.py](selfcheck.py) exercises simultaneous protocols, pad
   latency, reload and expression handling. [Lockstep](../../test/lockstep/)
   compares recorded model behavior with the Verilated core every clock.

## What the examples teach

* [Four machines](programs/extra/four_at_once.fsm) share 60 million turns per
  second. Each runs at 15 MHz. Timers count their own turns.
* [SPI target](programs/spi_target_m0.fsm) gates MISO release on CS to reach
  the three-clock reaction floor. The [learned targets](../../learn/) also
  use a fourth input and guarded selection for reset.
* [USB TX](programs/usb_ls_tx.fsm) toggles the output for NRZI and counts
  consecutive ones. [USB RX](programs/usb_ls_rx.fsm) recognizes handshake
  bytes with shared masked rules.
* [Ethernet RX](programs/eth10_rx.fsm) uses an alternate sampling phase,
  one turn per clock and a programmable CRC. The [phase sweep](../../test/test_eth_phase.py)
  exercises the receiver beyond the original benchmark.
* The [race generator](../../examples/adversarial_exchange/racer.py) and
  [learned venue](../../examples/mystery_exchange/silicon.py) generate
  source programmatically. They use the same compiler and SRAM format.

The table holds 512 rows across all machines. One row can operate on two
pins, move one byte and use one immediate. K and J are four-bit counters.
Wait for `tx1` or `tx2` before pushing if the host might fill a four-byte
FIFO. Consult the [host protocol](../../docs/info.md) for backpressure and
the [architecture](../../docs/architecture.md) for pad timing.

## Original budget and measured implementation

`Chip.budget()` preserves the initial comparison. It estimated 1,202 flops,
2,600 combinational cells and two 512×32 macros. The first RTL used 1,172
flops. Indexed dispatch, extra sampling, trace and later changes brought
the current generic netlist to 2,114 asynchronous reset connections. See
[hardware measurements by revision](../../WRITEUP.md#4-verification).

<details>
<summary>Original budget before RTL</summary>

| Per machine | Flops | Shared | Flops |
|---|---|---|---|
| State and link | 18 | Host FIFOs, 4 x 4 bytes, with pointers | 156 |
| T and N | 32 | Pad output and enable registers | 16 |
| K, J, S, R | 24 | Input synchronisers (modelled by the harness) | 16 |
| LFSR, polynomial, start and match values | 128 | Turn counter, machine count, valid, run | 6 |
| Flags and the previous level of input A | 6 | Loader | 48 |
| Pin map (4 out, 3 in) and shift order | 22 | Host link | 40 |
| **One machine** | **230** | **Shared** | **282** |

The cell estimate allowed 680 for register selection and enables, 600 for the
shared datapath, 130 for FIFOs and 320 for loader and host, then added
roughly half as much again for margin.

</details>
