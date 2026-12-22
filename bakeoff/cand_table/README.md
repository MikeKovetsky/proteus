# State table · The compiler and cycle model behind Proteus

Proteus turns the choice of the next instruction into a table lookup: a
single 64-bit SRAM row can operate on pins, move a byte, update counters,
and choose its successor. The compiler pays for this by placing branch
targets next to one another, sometimes in several copies.

Originally built as one of [three competing architectures](../), this
directory now holds the compiler, the reference cycle model, and the
protocol library used by the [RTL tests](../../test/).
Read the [ISA reference](../../docs/isa.md) for the exact binary encoding,
or follow the [programming guide](../../docs/programming.md) to build an
8E1 UART from scratch.

## Read one branch

Run the compiler, unit tests, and benchmark suite from the repository root
using Python 3.9 or later and only the standard library:

```sh
python3 -m bakeoff.cand_table.compiler bakeoff/cand_table/programs/uart_tx.fsm
python3 -m bakeoff.cand_table.test_compiler
python3 -m bakeoff.cand_table.selfcheck
python3 -m bakeoff.run --candidate cand_table --strict
```

In the printed UART listing, look at `tx.bit.hold` at entry 4: the timer
and bit counter index straight into `[bit.hold bit bit.hold stop]`. Because
an active timer always keeps waiting even after the last bit has been
shifted, two slots point to the same state. Eight logical states occupy
eleven SRAM rows in the 107-byte image. See the [compiled-branch walkthrough](../../docs/architecture.md#following-a-compiled-branch)
for the complete memory layout.

## Current benchmark images

All fourteen benchmark programs pass. In the table below, source lines count
nonblank lines after stripping comments, states count compiler-expanded
states, and rows and bytes include alignment and duplication (adding a TCAM
rule block costs one count byte plus three bytes per rule).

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

1. [compiler.py](compiler.py) expands macros, lowers timed holds, builds
   ordinary and indexed branch tables, and packs aligned blocks with machine
   m starting at entry m. One link register per machine supports single-level
   subroutines. Shared code shrank the I²C controller from an early
   1,195-byte version.
2. [entry.py](entry.py) packs machine configurations, optional shared TCAM
   rules, and the two 32-bit words of every row, supporting direct two-bit
   or nibble slices of S as well as 4-, 8-, or 16-way masked class dispatch.
3. [chip.py](chip.py) executes the image cycle by cycle inside [the harness](../harness/sim.py),
   which adds pad latency, external bus levels, and host traffic. Unlike the
   [real hardware loader](../../docs/info.md#loading-a-program) (which streams
   byte lanes over the nibble link), the model loads images directly.
4. [selfcheck.py](selfcheck.py) verifies multi-machine scheduling, pad
   latency, reload, and expression parsing, while [the lockstep suite](../../test/lockstep/)
   compares recorded model traces against the Verilated core on every clock.

## What the examples teach

* [Four concurrent machines](programs/extra/four_at_once.fsm) split 60
  million turns per second evenly to 15 MHz each, with every timer counting
  its own turns.
* [SPI target](programs/spi_target_m0.fsm) gates MISO release on CS to hit
  the three-clock reaction floor, while [learned targets](../../learn/) also
  use a fourth input and guarded selection for reset.
* [USB TX](programs/usb_ls_tx.fsm) uses output toggle for NRZI and counts
  consecutive ones, while [USB RX](programs/usb_ls_rx.fsm) recognizes
  handshake bytes with shared masked rules.
* [Ethernet RX](programs/eth10_rx.fsm) pairs half-clock sampling with one
  turn per clock and a programmable CRC; [the phase sweep](../../test/test_eth_phase.py)
  exercises it beyond the original bake-off bench.
* Both the [race generator](../../examples/adversarial_exchange/racer.py)
  and the [learned venue](../../examples/mystery_exchange/silicon.py) emit
  source programmatically and target the exact same compiler and SRAM
  format.

Across all active machines, the table holds 512 rows; each row performs at
most two pin operations, one byte move, and one immediate, with 4-bit
counters K and J. Wait for `tx1` or `tx2` before pushing whenever the host
could fill a four-byte FIFO; see [docs/info.md](../../docs/info.md) for host
backpressure and [docs/architecture.md](../../docs/architecture.md) for pad
timing.

## Original budget and measured implementation

`Chip.budget()` keeps the original bake-off estimate: 1,202 flops, 2,600
combinational cells, and two 512×32 SRAM macros. The first RTL used 1,172
flops. Indexed dispatch, extra sampling, trace, and later changes brought
the current generic netlist to 2,114 asynchronous reset connections. See [hardware measurements
by revision](../../WRITEUP.md#4-verification).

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

The cell estimate budgeted 680 for register selection and enables, 600 for
the shared datapath, 130 for FIFOs, and 320 for the loader and host link,
then added roughly half as much again for margin.

</details>
