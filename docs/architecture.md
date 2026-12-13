# Proteus architecture

**One decision per clock, with the pin work in the same row.** The
[exchange](../examples/adversarial_exchange/venue.fsm) samples MATCH and
CANCEL together. The [Ethernet transmitter](../bakeoff/cand_table/programs/eth10_tx.fsm)
fetches a byte and updates two counters while keeping a Manchester half-bit
exactly three clocks long. Both use this datapath.

[Instruction set](isa.md) · [Write a program](programming.md) · [Host and pins](info.md) · [Verification](../WRITEUP.md#4-verification)

## Why a table

We ran [three cycle models](../bakeoff/) on the same 14 scenarios across eight
protocols. All three passed. The table gave us a direct way to budget cycles
at the tightest decision points. It also had the lowest initial logic estimate,
about 2,600 cells against 4,800 and 7,000. Only the table was synthesized.
Early estimates left out costs such as the final loader and trace logic.

The key trade is **space for time**. A program describes the actions in
each state and every possible successor. The compiler puts the successors
next to each other in SRAM. State copies consume rows, but choosing a branch
requires no extra instruction fetch.

## One decision per clock

```mermaid
flowchart LR
    P["Eight pins<br/>two sample phases"] --> C["Select two flags"]
    R["Active machine<br/>registers"] --> C
    Q["Four byte FIFOs"] --> C
    R --> I["Byte slice or<br/>16 masked rules"]
    M["Two 512 × 32 SRAMs<br/>one 64-bit row"] --> C
    M --> I
    C --> N["Next address<br/>branch, index or return"]
    I --> N
    R -->|link| N
    N --> A["Next machine and address"]
    A --> M
    M --> D["Pin operations, byte bus,<br/>shift, counters and CRC"]
    D --> R
    D --> Q
    D --> O["Output and enable registers"]
```

[Both SRAMs](../src/proteus_table.v) latch the same address on the rising
edge. Word A supplies control and pin operations. Word B supplies the
immediate and datapath controls. During that clock the [core](../src/proteus_core.v)
computes both the next state and the register updates. At the next edge the
memories latch the next address. With one machine, that address is the
state just chosen. There is no fetch bubble on a taken branch.

| Path | Address at the next turn | Cost in the program |
|---|---|---|
| Ordinary | `base OR cA OR (cB << 1)` from two of 16 flags | One, two or four successor rows |
| Indexed | Replace the low bits of `base` with a slice of S or its masked class | Aligned block of 4, 8 or 16 rows, no pin operations in the dispatch row |
| Return | Nine-bit link register | One level of calls per machine |

The ordinary branch uses two selectors and an OR. Indexed dispatch has its
own priority logic. The lowest-numbered matching nonzero rule wins across
16 shared `(value, mask, class)` triples. A miss yields zero. A two-bit slice
of S selects four rows directly. A nibble selects sixteen. This lets the
[SPI generator](../learn/host/clone_spi.py) recognize a group of opcodes with
one masked comparison while the [USB transmitter](../bakeoff/cand_table/programs/usb_ls_tx.fsm)
can branch on a pair of bits without using a rule.

A row reads the **old** registers. Branching on `kz` while decrementing K tests
the value before the decrement. A raw return combined with a link write
takes the newly written link. The compiler rejects that combination.
The [bit map](isa.md#2-the-table-entry) specifies the other write priorities.

## Four machines on one read port

The loader sets the machine count. The first clock after loading primes
the SRAM read. For multiple machines the first turn belongs to m1. Each
machine m starts at table entry m.

| Machines | Turns in order, repeated | Turns per machine at 60 MHz | Time per turn |
|---:|---|---:|---:|
| 1 | m0 | 60 MHz | 16.67 ns |
| 2 | m1, m0 | 30 MHz | 33.33 ns |
| 3 | m1, m2, m0 | 20 MHz | 50 ns |
| 4 | m1, m2, m3, m0 | 15 MHz | 66.67 ns |

Each machine saves its own next state, flags, registers and pin map. On
a change of slot the SRAMs fetch the incoming machine’s saved state.
Timers count **turns**. Recompute constants whenever the machine count
changes, even if an extra machine usually waits. The [four-machine image](../bakeoff/cand_table/programs/extra/four_at_once.fsm)
runs UART transmit and receive at 115,200 baud, a 1.25 MHz SPI controller
and a PS/2 receiver. The 10 Mbit/s Ethernet programs require every turn.

## Following a compiled branch

This is the UART transmitter ([uart_tx.fsm](../bakeoff/cand_table/programs/uart_tx.fsm)) as the compiler lays it
out. Its 8 states take 11 entries, because `idle`, `bit` and `bit.hold` each appear twice.

```
                          the block each entry belongs to
entry  state              (whose successors it holds)

  0    idle         -+    idle: wait for a byte on channel 0          base 0, cA = rx0
  1    line9        -+                                                 [no byte, byte]
  2    line10.hold  -+    line10.hold: the start bit's wait           base 2, cA = tz
  3    bit          -+                                                 [waiting, done]
  4    bit.hold     -+    bit.hold: one data bit's wait               base 4, cA = tz, cB = kz
  5    bit           |                                                 [waiting, next bit,
  6    bit.hold      |                                                  waiting, last bit sent]
  7    stop         -+
  8    stop.hold    -+    stop.hold: the stop bit's wait              base 8, cA = tz
  9    idle         -+                                                 [waiting, done]
 10    line10       --    line9 (S=pop0, K=8): one successor          base 10
```

The decision in entry 4, `bit.hold`, is one OR and needs no compare:

```
next = 4 | tz | kz << 1

  tz = 0, kz = 0  ->  4  bit.hold   the bit time is not over
  tz = 1, kz = 0  ->  5  bit        send the next bit
  tz = 0, kz = 1  ->  6  bit.hold   the bit time is not over (a copy of entry 4)
  tz = 1, kz = 1  ->  7  stop       eight bits are out
```

Machine m always starts in entry m, so the compiler places each machine's first state there before anything
else. The listing that prints this layout is described in [isa.md, "The listing"](isa.md#51-the-listing).

## The datapath

Up to two pin operations, a byte move, a shift, an LFSR operation and counter
updates can share a turn. The [compiler](../bakeoff/cand_table/compiler.py)
checks conflicts such as two values competing for the same immediate bits.

| Per-machine state | Purpose | Example |
|---|---|---|
| T, 16 bits | Counts down every turn and stops at zero | Keep a [WS2812B bit](../bakeoff/cand_table/programs/ws2812_tx.fsm) at 75 clocks while fetching data |
| N, 16 bits | Count up or down, transfer a byte at a time | Frame length or two saved fields |
| K and J, 4 bits each | Load or decrement | Count bits, groups and consecutive ones |
| S and R, 8 bits each | Shift S in either order, compare it with a constant, save a byte in R | Detect a delimiter or retain a reply |
| LFSR, 32 bits | Configured polynomial, initial value and comparison residue | Parity, 1-Wire CRC-8, USB CRC-16 and Ethernet CRC-32 |
| State and link, 9 bits each | Resume a turn or return from a call | Share a UART transmit routine between events |

The serial input is zero, one, A or B. The data bit comes from the selected
end of S or bit zero of the LFSR. The CRC match flag is registered and trails
the LFSR by one turn. T reaches 65,535 turns, about 1.09 ms at full rate.
Longer intervals need a loop. The datapath has no general register-to-register
arithmetic.

### Pin timing

Each machine maps up to four inputs and four outputs to any of P0–P7.
All machines share output levels and enables. A row may drive low, high,
data or inverted data, toggle, release or drive open drain. A pin can serve
both directions. Programs must coordinate writers.

* The default path uses two rising-edge synchronizer stages. A gated pin
  action can react in **three clocks** including the output register. A branch
  into a pin-writing state takes four. With n machines the respective ranges
  are 3 to n+2 and n+3 to 2n+2 clocks. These are sampled digital timings.
* Input B can use the alternate phase. Two falling-edge stages feed a
  rising-edge register. Binding A to `P2` and B to `P2.half` gives samples
  8.33 ns apart at 60 MHz. With `edge_b` either changing sample raises `edge`.
  The [Ethernet receiver](../bakeoff/cand_table/programs/eth10_rx.fsm) uses
  the pair to adjust phase while continuing to execute one row per clock.
* Enabling input D replaces the `rx3` condition. Under `guard_c` a low D
  forces C high until D and the physical C are high. A learned SPI target
  can escape a wait on stopped SCK during reset and ignore a stale selection.

## The host link and the loader

The [top level](../src/project.v) accepts low nibble first on the dedicated
pins. Ports 0 and 1 connect to four shared [four-byte FIFOs](../src/proteus_fifo.v).
A machine pops channels 0 and 3 and pushes channels 1 and 2. Pushing into
a full FIFO drops a byte and latches OVERFLOW. An empty read strobe leaves
the nibble phase unchanged.

After reset, port 2 accepts machine configurations, optional classifier rules
and the table. Each byte writes its own SRAM lane. The loader clears remaining
rows before asserting RUNNING. Reset to change programs and reload after
deselection. See the [image format](isa.md#32-the-image).

Port 3 exposes a [32-event trace](../src/proteus_trace.v). It records driven
levels and synchronized inputs with elapsed clocks. If a new event cannot fit,
recording stops and a sticky bit marks the prefix as truncated. See the
[readout sequence](info.md#port-3-trace) before interpreting a capture.

## Hardware budget

The allocation is 8×4 Tiny Tapeout tiles in IHP 130 nm CMOS5L. The current
generic netlist has 2,114 asynchronous reset connections and two 512×32
macros. Eight guard bits and one trace bit account for the change from
2,105. The [reset checker](../test/synth/check_resets.py) follows every flop
back to the reset synchronizer. The SRAMs rely on the loader.

The [previous routed revision](https://github.com/MikeKovetsky/proteus/actions/runs/45129121090)
had 28.8% effective utilization within those tiles, +3.5512 ns slow setup
slack, +0.0997 ns fast hold slack and 150 maximum-fanout warnings per corner.
The current 9.542 ns decision-path estimate excludes wiring. See the
[measurements by revision](../WRITEUP.md#4-verification) and the
[GDS workflow](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)
for the routed results on a particular commit.

<details>
<summary>Historical v1 synthesis breakdown</summary>

The original design used these registers in the 2026-11-17 Yosys run.

| Block | Flops |
|---|---|
| Four machines, 230 each: state 9, link 9, T 16, N 16, K 4, J 4, S 8, R 8, LFSR 32, polynomial 32, start value 32, match value 32, flags 6, pin map 21, order 1 | 920 |
| Four FIFOs, 39 each: 4 bytes, two 2-bit pointers, a 3-bit count | 156 |
| Pad output and output-enable registers | 16 |
| Protocol-pin synchronisers, 2 x 8 | 16 |
| Host-pin synchronisers 2 x 8, strobe history 2, reset synchroniser 2 | 20 |
| Host link: nibble phases, the low nibble, the host's dropped-byte flag | 7 |
| Loader: state (3 bits, which Yosys re-encodes one-hot in 6), position 13, count 10 | 29 |
| Run control: running, turn, machine count, read-valid, overflow | 8 |
| **Total** | **1,172** |

The [first layout](https://github.com/MikeKovetsky/proteus/actions/runs/44998474402)
had 3,310 multi-input cells besides buffers and inverters, 216 buffered live
SRAM pins, +4.0960 ns slow setup slack and 97 fanout warnings. The
[later v1 run](https://github.com/MikeKovetsky/proteus/actions/runs/45060257274)
passed 122 pin tests. These counts predate indexed dispatch and trace.

</details>

## Follow the implementation

[Entry encoding](../bakeoff/cand_table/entry.py) → [compiler](../bakeoff/cand_table/compiler.py)
→ [cycle model](../bakeoff/cand_table/chip.py) → [RTL](../src/)
→ [clock-by-clock comparisons](../test/README.md). For a program generated
from observations, follow the [learning pipeline](../learn/).
