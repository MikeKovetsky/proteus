# Proteus architecture

Proteus is a protocol engine that **makes one decision per clock, with the
pin work in the same row.** That matters when timing is tight or two inputs
arrive at once.
For example, the [exchange](../examples/adversarial_exchange/venue.fsm)
checks MATCH and CANCEL on the same clock, while the [Ethernet transmitter](../bakeoff/cand_table/programs/eth10_tx.fsm)
fetches a byte and updates two counters while holding every Manchester
half-bit to exactly three clocks. Both run on the same hardware datapath.

[Instruction set](isa.md) · [Write a program](programming.md) · [Host and pins](info.md) · [Verification](../WRITEUP.md#4-verification)

## Why a table

Before writing any RTL, we built [three cycle-accurate software models](../bakeoff/)
and tested them on the same 14 scenarios across eight protocols. All three
passed. The state table gave us a direct way to budget cycles at the tightest
decision points, and it had the smallest initial logic estimate: about 2,600
cells compared to 4,800 and 7,000 for the other two candidates. Only the state-table design
went through synthesis and layout, and those early estimates excluded later
additions such as the final loader and trace buffer.

The core trade-off is **space for time**. A program specifies each state's
actions alongside all of its possible successors. The compiler places those successors in
adjacent SRAM rows. Copying shared states uses extra memory rows, but
taking any branch costs zero extra fetch cycles.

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

[Both SRAMs](../src/proteus_table.v) latch the same row address on
every rising clock edge: word A supplies branch control and pin operations,
while word B supplies the immediate value and datapath controls. Within that
single clock cycle, the [core](../src/proteus_core.v) evaluates the next
state address and computes all register updates at the same time. On the
next rising edge, the memories latch the next address. With one active
machine, that is the state just chosen, so a taken branch has no fetch
bubble.

| Path | Address at the next turn | Cost in the program |
|---|---|---|
| Ordinary | `base OR cA OR (cB << 1)` from two of 16 flags | One, two or four successor rows |
| Indexed | Replace the low bits of `base` with a slice of S or its masked class | Aligned block of 4, 8 or 16 rows, no pin operations in the dispatch row |
| Return | Nine-bit link register | One level of calls per machine |

An ordinary branch needs only two flag selectors and a bitwise OR. Indexed
dispatch adds a separate lookup path: across 16 shared `(value, mask, class)`
rules, the lowest-numbered matching rule with a nonzero class wins, and a
miss produces class zero. Alternatively, a program can index directly by a
two-bit slice of the shift register S (picking among four rows) or a four-bit
nibble (picking among sixteen). That lets the [SPI generator](../learn/host/clone_spi.py)
classify opcode families with a single masked rule, while the [USB transmitter](../bakeoff/cand_table/programs/usb_ls_tx.fsm)
branches on two bits of S without consuming any classifier rule.

Every row evaluates its conditions and source operands using the **old**
register values from the start of the turn. For instance, decrementing K
while branching on `kz` tests whether K was already zero before the
decrement. In the raw hardware, a row that both writes the link register and
returns uses the newly written link; the compiler rejects that combination. The [entry bit map](isa.md#2-the-table-entry) documents
the remaining write-priority rules.

## Four machines on one read port

Up to four independent state machines can share the two SRAMs by taking
turns in round-robin order. The host loader configures how many machines are
active, and the first clock after loading primes the SRAM read. When more
than one machine is active, machine m1 gets the first execution turn, and
every machine m begins at table entry m.

| Machines | Turns in order, repeated | Turns per machine at 60 MHz | Time per turn |
|---:|---|---:|---:|
| 1 | m0 | 60 MHz | 16.67 ns |
| 2 | m1, m0 | 30 MHz | 33.33 ns |
| 3 | m1, m2, m0 | 20 MHz | 50 ns |
| 4 | m1, m2, m3, m0 | 15 MHz | 66.67 ns |

Each machine maintains its own next-state pointer, flags, registers, and pin
mapping. Whenever execution moves to the next slot, the SRAMs fetch that
incoming machine's saved next state. Because every timer counts **turns**
rather than raw clocks, you must recompute timing constants whenever the
active machine count changes, even if an added machine spends most of its
time waiting. As an example of full sharing, the [four-machine image](../bakeoff/cand_table/programs/extra/four_at_once.fsm)
runs UART transmit and receive at 115,200 baud, a 1.25 MHz SPI controller,
and a PS/2 receiver simultaneously. By contrast, the 10 Mbit/s Ethernet
programs need every turn to themselves.

## Following a compiled branch

To see how the compiler trades rows for speed, look at the layout
it produces for the UART transmitter ([uart_tx.fsm](../bakeoff/cand_table/programs/uart_tx.fsm)).
Its 8 logical states occupy 11 SRAM entries because `idle`, `bit`, and
`bit.hold` each appear twice:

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

In entry 4 (`bit.hold`), computing the next address requires only a bitwise
OR, with no compare:

```
next = 4 | tz | kz << 1

  tz = 0, kz = 0  ->  4  bit.hold   the bit time is not over
  tz = 1, kz = 0  ->  5  bit        send the next bit
  tz = 0, kz = 1  ->  6  bit.hold   the bit time is not over (a copy of entry 4)
  tz = 1, kz = 1  ->  7  stop       eight bits are out
```

Because machine m always starts execution at entry m, the compiler reserves
those low addresses for each machine's initial state before placing any
other blocks. See [isa.md, "The listing"](isa.md#51-the-listing) for the
listing that prints this layout.

## The datapath

Within a single turn, a row can perform up to two pin operations, one byte
transfer, one shift, one LFSR operation, and counter updates all in parallel. The
[compiler](../bakeoff/cand_table/compiler.py) checks for resource conflicts,
such as two values competing for the same immediate bits.

| Per-machine state | Purpose | Example |
|---|---|---|
| T, 16 bits | Counts down every turn and stops at zero | Keep a [WS2812B bit](../bakeoff/cand_table/programs/ws2812_tx.fsm) at 75 clocks while fetching data |
| N, 16 bits | Count up or down, transfer a byte at a time | Frame length or two saved fields |
| K and J, 4 bits each | Load or decrement | Count bits, groups and consecutive ones |
| S and R, 8 bits each | Shift S in either order, compare it with a constant, save a byte in R | Detect a delimiter or retain a reply |
| LFSR, 32 bits | Configured polynomial, initial value and comparison residue | Parity, 1-Wire CRC-8, USB CRC-16 and Ethernet CRC-32 |
| State and link, 9 bits each | Resume a turn or return from a call | Share a UART transmit routine between events |

The serial shift input can be constant zero, constant one, input A, or input
B, while the outgoing data bit comes from either the selected end of S or
bit zero of the LFSR. Because the CRC match flag is registered, it reflects
the LFSR value from one turn earlier. At full speed, the timer T covers up
to 65,535 turns, about 1.09 ms, so longer delays need a loop. The datapath has
no general register-to-register arithmetic.

### Pin timing

Each machine maps up to four logical inputs and four logical outputs onto
the chip's eight protocol pins (P0–P7), while all machines share a single
set of output-level and output-enable registers. A row can drive a pin low
or high, output the data bit or its inverse, toggle the pin, release it to
high impedance, or drive it open-drain. Because a pin can serve as both
input and output, and multiple machines can use the same pin, programs are
responsible for coordinating who drives what.

* **Default synchronizer latency.** Normal inputs pass through a two-stage
  rising-edge synchronizer, and outputs pass through a single output
  register. With one active machine, a gated pin action responds in **three
  clocks**, while branching into a new state that writes a pin takes four.
  With n active machines, those ranges become 3 to n+2 clocks for a gated
  action and n+3 to 2n+2 clocks for a state transition. These figures are
  sampled digital timings.
* **Half-cycle sampling.** Input B can optionally sample on the opposite
  clock phase using two falling-edge synchronizer stages feeding a
  rising-edge register. Binding input A to `P2` and input B to `P2.half`
  produces two samples 8.33 ns apart at 60 MHz, and enabling `edge_b` lets
  either sample trigger the `edge` flag. The [Ethernet receiver](../bakeoff/cand_table/programs/eth10_rx.fsm)
  uses this pair to track bit phase while still executing one row per clock.
* **Reset guard for stopped SPI clocks.** Enabling a fourth input (D)
  replaces the `rx3` condition for that machine. When `guard_c` is also
  enabled, pulling D low forces logical input C high until both D and the
  physical C pin return high. That lets a learned SPI target exit a wait
  loop cleanly during a reset even when SCK is stopped, and prevents it from
  reacting to a stale chip-select level.

## The host link and the loader

The host communicates through the chip's dedicated I/O pins in [the top-level
module](../src/project.v), transferring each byte low nibble first. Ports 0
and 1 connect to four shared [four-byte FIFOs](../src/proteus_fifo.v):
machines read from channels 0 and 3 and write to channels 1 and 2. Writing
to a full FIFO drops the byte and latches the sticky OVERFLOW flag, while
strobing an empty read port leaves the nibble phase untouched.

After reset, port 2 receives the program image: machine configurations,
optional classifier rules, and the state table. The loader writes each
incoming byte to its individual SRAM byte lane and clears every unused row
before asserting RUNNING. Switching programs requires a reset, and because
Tiny Tapeout clears state when a project is deselected, the host must reload
the image after reselection. See the [image format](isa.md#32-the-image) for
the byte layout.

Port 3 controls a hardware [trace buffer](../src/proteus_trace.v) with
32 event slots that records driven output levels and synchronized input
levels together with elapsed clock counts. If a new event cannot
fit, recording stops and a sticky flag marks the captured prefix as
truncated. Check the [readout sequence](info.md#port-3-trace) before
decoding a trace.

## Hardware budget

Proteus targets an 8×4 Tiny Tapeout tile area in IHP 130 nm CMOS5L. The
current generic netlist contains 2,114 asynchronous reset connections and
two 512×32 SRAM macros. The nine flip-flops added since the earlier 2,105 are
the eight reset-guard bits and one trace-truncation bit. Our [reset checker](../test/synth/check_resets.py)
traces every flip-flop back to the reset synchronizer, while the SRAMs
rely on the loader for known contents.

The [routed layout at `04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
had +3.8918 ns slow-corner setup slack, +0.1007 ns
fast-corner hold slack, and eight maximum-fanout warnings per corner. Our
local pre-layout timing estimate puts the single-cycle decision path at
9.542 ns before wiring delays. See the [revision-by-revision verification
table](../WRITEUP.md#4-verification) and the [main-branch GDS workflow](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)
for layout numbers tied to specific commits.

<details>
<summary>Historical v1 synthesis breakdown</summary>

The original v1 design used these registers in the 2026-11-17 Yosys run,
before indexed dispatch and the Port 3 trace buffer were added.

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

That [first layout](https://github.com/MikeKovetsky/proteus/actions/runs/44998474402)
contained 3,310 multi-input standard cells (excluding buffers and
inverters), 216 buffered live SRAM pins, +4.0960 ns slow setup slack, and
97 fanout warnings. A [later v1 run](https://github.com/MikeKovetsky/proteus/actions/runs/45060257274)
passed 122 pin tests.

</details>

## Follow the implementation

To follow the implementation, read these in order: [entry encoding](../bakeoff/cand_table/entry.py) →
[compiler](../bakeoff/cand_table/compiler.py) → [cycle model](../bakeoff/cand_table/chip.py)
→ [RTL](../src/) → [clock-by-clock comparisons](../test/README.md). To see
how host software generates a program from observations, start at the [learning pipeline](../learn/).
