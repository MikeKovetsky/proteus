# Proteus instruction set and image format

In Proteus, one source line describes work that a state machine can do
together, and a 64-bit SRAM table row encodes that work in hardware.
This reference follows a program from the bit fields the core
reads to the binary image the host loads. If you are writing your first
program, start with the [UART walkthrough](programming.md); for timing and
area trade-offs, see the [architecture guide](architecture.md).

The [entry encoder](../bakeoff/cand_table/entry.py) defines the binary bit
fields, the [compiler](../bakeoff/cand_table/compiler.py) enforces what is
legal in source text, and the [cycle model](../bakeoff/cand_table/chip.py)
and [RTL](../src/proteus_core.v) implement the hardware execution rules,
including raw encodings that the compiler itself rejects.

1. [How a machine steps](#1-how-a-machine-steps)
2. [The table entry](#2-the-table-entry)
3. [Machine configuration and the image](#3-machine-configuration-and-the-image)
4. [The state-machine language](#4-the-state-machine-language)
5. [What the compiler builds](#5-what-the-compiler-builds)
6. [Limits and error messages](#6-limits-and-error-messages)
7. [Compile, run on the model, load into the chip](#7-compile-run-on-the-model-load-into-the-chip)
8. [Image compatibility and host features](#8-image-compatibility-and-host-features)

If you are looking specifically for the v2 branching and pin features, jump
to [index encoding](#29-indexed-addresses), [the classifier example](#413-indexed-dispatch),
or [pin configuration](#31-configuration-16-bytes-per-machine).

## 1. How a machine steps

A **turn** is a single execution step of one state machine. When n machines
are loaded, each machine gets one turn every n core clocks, and its timer
and edge detector advance on its own turns. Across all active machines, the
chip executes one table row on every clock cycle.

1. Both SRAMs output the current row. Every condition, data bit, and
   source operand is read from the machine's state at the start of the turn.
2. The core computes the next row address. A subroutine return takes
   priority over indexed dispatch, which in turn takes priority over an
   ordinary branch.
3. All row actions (up to two pin operations, one byte transfer, one shift,
   one LFSR operation, and updates to N, K, J, and T) apply together at the
   end of the turn and repeat on every visit to that row. That means
   `K-=1 => kz: done` tests K **before** the decrement.
4. Any pin change appears at the output register one clock later. On the
   default input path, synchronization adds two clocks; input B can also use
   the alternate half-clock sample phase.

See [section 2.8](#28-inside-one-turn) for competing writes to the same
register and the raw return-plus-link-write exception.

## 2. The table entry

Each table row consists of two 32-bit words stored at the same address: word
A in the first 512x32 SRAM macro and word B in the second.

```
Word A (control)
  31 30 | 29   | 28 27 | 26 25 24 | 23 22 | 21 20 19 | 18 17 | 16 15 14 13 | 12 11 10  9 | 8 ......... 0
  din   | dsel | gate  | p1op     | p1    | p0op     | p0    | cB          | cA          | base

Word B (datapath)
  31    | 30 29 28 | 27 26 | 25 24 23 | 22    | 21 20 19 | 18 17 16 | 15 ................................ 0
  tload | kj       | nop   | crc      | shift | dst      | src      | imm
```

| Field | Bits | Meaning |
|---|---|---|
| `base` | A[8:0] | The successor block's address |
| `cA` | A[12:9] | Ordinary condition for bit 0 and pin gating, or index mode |
| `cB` | A[16:13] | Ordinary condition for bit 1, or index option |
| `p0`, `p0op` | A[18:17], A[21:19] | First pin operation: logical output 0 to 3, and the operation |
| `p1`, `p1op` | A[23:22], A[26:24] | Second pin operation |
| `gate` | A[28:27] | 0 always drives enabled operations, 1 gates on `cA`, 2 gates on its inverse, 3 suppresses pin operations and dispatches by index |
| `dsel` | A[29] | The data bit `d`: 0 from the shifter S, 1 from bit 0 of the LFSR |
| `din` | A[31:30] | The serial input: 0 a 0, 1 a 1, 2 input A, 3 input B |
| `imm` | B[15:0] | The immediate: T's load value, or J in [15:12], K in [11:8] and a byte in [7:0] |
| `src` | B[18:16] | Bus source |
| `dst` | B[21:19] | Bus destination |
| `shift` | B[22] | Shift S one place; the serial input enters |
| `crc` | B[25:23] | LFSR operation |
| `nop` | B[27:26] | N: 0 keep, 1 decrement, 2 increment, 3 return |
| `kj` | B[30:28] | K and J: keep, decrement or load each |
| `tload` | B[31] | Load T from `imm` |

An all-zero entry performs no actions and jumps to entry 0. During program
loading, the loader clears every unused row above the image's end to zero.

### 2.1 The next address

An ordinary branch selects its successor with `base | cA | (cB << 1)`. When
branching on two flags, `base` is aligned to a multiple of four and the four
slots correspond to neither flag, A only, B only, and both, in that order. A
single-flag branch uses an aligned pair, and with both condition selectors
set to zero execution continues unconditionally at `base`.

[Indexed dispatch](#29-indexed-addresses) replaces the low bits of `base`
instead of ORing into them. A subroutine return (`nop = 3`) overrides both
and jumps to the machine's link register, while normal pin gating
still applies. A call saves `imm[8:0]` into the link register using
`dst = 7`. In raw hardware, a row that both writes the link register and
returns jumps to the newly written address; the compiler rejects that
combination.

### 2.2 Conditions

Both `cA` and `cB` select one of 16 condition flags, all evaluated from the
machine's state at the start of the turn:

| Code | Language | True when |
|---|---|---|
| 0 | (none) | Never: constant 0. An unused condition select is 0. |
| 1 | the first `in` name | Input A is high |
| 2 | the second `in` name | Input B is high |
| 3 | the third `in` name | Input C is high, including a forced deselect under `guard_c` |
| 4 | `edge` | Input A changed since this machine's previous turn, or B changed with `edge_b` enabled. After reset that remembered level is 1, so a machine whose input A is low sees `edge` on its first turn. |
| 5 | `tz` | T is 0 |
| 6 | `kz` | K is 0 |
| 7 | `jz` | J is 0 |
| 8 | `nz` | N is 0 |
| 9 | `d` or `c` | The data bit is 1: `d` is the shifter's end bit (`dsel` = 0), `c` is LFSR bit 0 (`dsel` = 1) |
| 10 | `crc` | The LFSR equalled the configured match value at the start of the previous turn. The compare is registered, so this flag is one turn behind the LFSR. |
| 11 | `rx0` | Host channel 0 holds a byte |
| 12 | `rx3` or fourth input | Host channel 3 holds a byte, or D is high when configured |
| 13 | `tx1` | Host channel 1 has room (fewer than 4 bytes) |
| 14 | `tx2` | Host channel 2 has room |
| 15 | `S==n` | S equals `imm[7:0]` |

The source language also accepts negated conditions such as `!kz`. The
hardware has no dedicated inverter bit for conditions; instead, the compiler
reorders the successors inside the aligned block.

### 2.3 Pin operations

Each row can issue two pin operations, `p0` and `p1`. Each targets a logical
output (0 to 3) that the machine's configuration maps onto one of the eight
protocol pins P0 to P7. All machines share a single output-level register
and output-enable register across P0–P7, and after reset every pin starts
released (high-impedance input).

| Code | Language | Output | Output enable |
|---|---|---|---|
| 0 | (none) | kept | kept |
| 1 | `X=0` | 0 | 1 (driven) |
| 2 | `X=1` | 1 | 1 |
| 3 | `X=z` | kept | 0 (released) |
| 4 | `X=d`, `X=c` | the data bit | 1 |
| 5 | `X=!d`, `X=!c` | the inverted data bit | 1 |
| 6 | `X=toggle` | inverted | 1 |
| 7 | `X=od` | 0 | the inverted data bit: a 1 releases the pin, a 0 pulls it low (open drain) |

1. The outgoing data bit is sampled before any shift on the same turn:
   `S[0]` under `order lsb`, `S[7]` under `order msb`, or LFSR bit 0 when
   `dsel` is 1.
2. If both `p0` and `p1` target the same physical pin, `p1` takes effect
   after `p0`.
3. Gate modes 1 and 2 make both pin operations conditional on `cA` (or its
   inverse). Gate mode 3 disables both pin operations so the row can perform
   indexed dispatch; all other datapath operations still run normally.

### 2.4 The byte bus

Each turn can move one byte from `src` to `dst`:

| `src` | Source | | `dst` | Destination |
|---|---|---|---|---|
| 0 | `imm[7:0]` | | 0 | nothing |
| 1 | pop channel 0 | | 1 | S |
| 2 | pop channel 3 | | 2 | R |
| 3 | S | | 3 | N: `N = byte`, so the high byte becomes 0 |
| 4 | R | | 4 | the high byte of N; the low byte is kept |
| 5 | N[7:0] | | 5 | push to channel 1 |
| 6 | N[15:8] | | 6 | push to channel 2 |
| 7 | nothing (0) | | 7 | the link register: `link = imm[8:0]`, not the bus (a call) |

1. Setting `src` to 1 or 2 always pops the FIFO even when `dst` is 0.
   Popping an empty channel returns 0 and leaves the FIFO unchanged.
2. Pushing into a full channel (4 bytes) drops the byte and latches the
   chip's OVERFLOW flag, so test `tx1` or `tx2` first whenever backpressure
   matters.
3. Channels 0 and 3 carry bytes from the host to the chip; channels 1 and 2
   carry bytes from the chip to the host. All four FIFOs are shared across
   every active machine.

### 2.5 The shifter and the serial input

Setting `shift` shifts the 8-bit register S by one position and brings in
the serial input selected by `din`:

1. With `order lsb`, `S = {in, S[7:1]}` and the outgoing data bit is `S[0]`.
   Bits leave LSB first, and after eight shifts the first received bit lands
   in `S[0]`.
2. With `order msb`, `S = {S[6:0], in}` and the outgoing data bit is `S[7]`.

The same `din` selector feeds the LFSR's `step with the serial input`
operation. Only inputs A and B can be shifted in directly; input C cannot.

### 2.6 The LFSR

Each machine includes a 32-bit linear-feedback shift register configured
with a polynomial, a start value (`init`), and a match residue:

| Code | Language | Operation |
|---|---|---|
| 0 | (none) | Keep |
| 1 | `crc=0` | Clear to 0 |
| 2 | `crc=init` | Load the start value |
| 3 | `crc+=d` | Step with the data bit `d` |
| 4 | `crc+=0`, `crc+=1`, `crc+=X` | Step with the serial input (`din`) |
| 5 | `crc>>=1` | Shift right by one with no feedback |
| 6, 7 | (none) | Step with the serial input, like 4; the compiler does not emit them |

Each step computes `fb = LFSR[0] ^ bit; LFSR = LFSR >> 1; if fb: LFSR ^= poly`.
Because the register shifts right, polynomials are written bit-reversed
("reflected"): CRC-8 (x^8 + x^5 + x^4 + 1) is `0x8C`, CRC-16
(x^16 + x^15 + x^2 + 1) is `0xA001`, and CRC-32 is `0xEDB88320`. An
MSB-first CRC works the same way if you bit-reverse its polynomial, initial
value, and match residue across its width and feed the bits in the order
its definition takes them.
Setting `poly=1` gives a one-bit running parity generator.

To transmit a CRC, output LFSR bit 0 with `c` or `!c` and shift right with
`crc>>=1` after each bit. To check a received CRC, step the received CRC
bits through the LFSR as well and test the `crc` flag against `match`.

### 2.7 Counters and the timer

| Register | Width | Changed by | Flag |
|---|---|---|---|
| T | 16 | `tload`: `T = imm`. Otherwise T counts down by 1 every turn of its machine, in every state, and stops at 0. | `tz` |
| N | 16 | `nop`: decrement or increment, wrapping at 16 bits. The bus writes it a byte at a time. | `nz` |
| K | 4 | `kj`: load `imm[11:8]`, or decrement, wrapping from 0 to 15 | `kz` |
| J | 4 | `kj`: load `imm[15:12]`, or decrement, wrapping from 0 to 15 | `jz` |

The `kj` field encodes `3 * k + j`, where each of `k` and `j` is 0
(keep), 1 (decrement), or 2 (load). Because only codes 0 to 7 exist,
K and J cannot both be loaded in the same row.

| `kj` | K | J |
|---|---|---|
| 0 | keep | keep |
| 1 | keep | decrement |
| 2 | keep | load |
| 3 | decrement | keep |
| 4 | decrement | decrement |
| 5 | decrement | load |
| 6 | load | keep |
| 7 | load | decrement |

T, K, J, and the byte constant all share the 16-bit `imm` field. Since T
occupies all 16 bits, a row can load T alongside K, J, or a byte constant
only when their overlapping bits happen to match.

### 2.8 Inside one turn

All conditions and source operands read the register values from the start
of the turn, with the sole raw-hardware exception of a return combined with
a link write (section 2.1). If a row writes the same register through
two paths, hardware resolves the priority as follows:

1. S: a byte-bus write to S overrides a shift (the compiler rejects both in
   one state).
2. N: increment or decrement runs first; a full write to N then replaces all
   16 bits, whereas a write to the high byte replaces only the upper byte
   while keeping the updated low byte (the compiler rejects `N=` combined
   with counting, while permitting `Nhi=` alongside a count).
3. T: an explicit load overrides the automatic countdown.

The zero flags `tz`, `kz`, `jz`, and `nz` are registered alongside their
counters, so they always reflect the values at the start of the turn. The
`crc` match flag trails by one additional turn (section 2.2).

### 2.9 Indexed addresses

When `gate = 3`, the selected index **replaces** the low bits of `base`
while all upper `base` bits stay intact, unlike an ordinary branch, which
ORs the flags into `base`. The row reads the old value of S and still runs
its datapath operations normally, while both pin operations are suppressed.

| `cA[1:0]` | `cB` selector | Source | Block size |
|---|---|---|---:|
| 0 | `n = cB[2:0]` | `S[n+1:n]` for n from 0 through 6 | 4 |
| 1 | `cB[0]` clear or set | `S[3:0]` or `S[7:4]` | 16 |
| 2 | Ignored | Class bits 2 through 0 | 8 |
| 3 | `cB[0] = 0` | All four class bits | 16 |
| 3 | `cB[0] = 1` | Class bits 1 and 0 | 4 |

In raw binary images, a slice offset of 7 produces `{0, S[7]}`, though the
assembler requires two adjacent bits inside S. The shared ternary
content-addressable memory (TCAM) checks `(S & mask) == (value & mask)`: the
lowest-numbered matching rule with a nonzero class wins, and no match yields
class 0. **Narrow class dispatches truncate upper class bits**. For instance,
classes 1 and 5 both map to slot 1 under `tcam4`.

## 3. Machine configuration and the image

### 3.1 Configuration, 16 bytes per machine

| Byte | Bits | Meaning |
|---|---|---|
| 0 | [2:0], [5:3], [6], [7] | Output pins 0 and 1, half-cycle sampling for B, include B in edge detection |
| 1 | [2:0], [5:3] | The pins of logical outputs 2 and 3 |
| 2 | [2:0], [5:3], [6] | Input pins A and B, enable D in place of `rx3` |
| 3 | [2:0], [3], [6:4], [7] | Pin C, shift order (0 `lsb`, 1 `msb`), pin D, `guard_c` (requires D) |
| 4 to 7 | | The LFSR polynomial, low byte first |
| 8 to 11 | | The LFSR start value (`init`), low byte first |
| 12 to 15 | | The LFSR match value, low byte first |

The compiler sets all unused bits to zero. Whenever a byte packs two pin
selectors, the first sits in the low three-bit field and the second in the
high one. Enabling `.half` moves input B to the alternate clock phase,
`edge_b` includes B transitions in the `edge` flag alongside A, and enabling
input D replaces the `rx3` condition test for that machine (though the
machine can still execute `pop3`).

With `guard_c` enabled, a low level on D forces logical input C high until a
turn observes both physical pins high. Because the guard alters only the
condition input, the program must still release its outputs and transition
to its reset state; see [selected SPI reset](../learn/#reset-and-timing).

Any undeclared input or output defaults to P0. Multiple machines can bind to
the same pin, and one machine can declare the same pin as both an input and
an output (as the I2C and 1-Wire programs do).

### 3.2 The image

A compiled binary image has a header followed by the table rows:

```
[machine count in bits 6:0, TCAM block present in bit 7]
[16 configuration bytes] x machine count
[only if bit 7 is set: rule count (1 byte), then value, mask, class (3 bytes per rule)]
[entry count: 2 bytes, low byte first]
[8 bytes per entry: word A then word B, each low byte first] x entry count, from address 0
```

A valid image contains 1 to 4 machines, up to 16 TCAM rules, and 1 to 512
table entries, with machine m starting at entry m. The loader zeroes out all
remaining entries above the entry count so no leftover rows survive from
earlier state. Total image size is `3 + 16 * machines + 8 * entries` bytes,
plus `1 + 3 * rules` when the TCAM block flag is set. See [info.md](info.md#loading-a-program)
for how the loader handles out-of-range counts.

For example, the [public Mystery Exchange image](../examples/mystery_exchange/)
begins with header `81` hex and
totals `3 + 16 + (1 + 3 × 3) + 8 × 261 = 2,117` bytes. The same formula
gives 901 bytes for the 109-row [SPI swap image](../examples/blind_swap/).

## 4. The state-machine language

Programs are plain text files, by convention `.fsm`. The examples below
come from [bakeoff/cand_table/programs/](../bakeoff/cand_table/programs/)
and [docs/examples/](examples/). For orientation, here is the complete UART
transmitter ([uart_tx.fsm](../bakeoff/cand_table/programs/uart_tx.fsm)):

```
machine tx
    out   TX=P0
    order lsb
    const BIT = 521                  # 60 MHz / 115200 = 520.83 clocks

idle:   TX=1, wait rx0               # the line idles high until a byte is waiting
        S=pop0, K=8
        TX=0, hold BIT               # start bit
bit:    TX=d, shift, K-=1, hold BIT => kz: stop | bit
stop:   TX=1, hold BIT => idle
```

### 4.1 Lines, comments and labels

1. Each line holds one statement; `#` starts a comment to the end of the
   line, blank lines are ignored, and indentation is purely for readability.
2. An ordinary **state line** executes in one turn and has the syntax
   `[label:] actions [=> rules]` (a `hold` can expand into several turns). If
   no rule matches, execution falls through to the next state line.
3. A **label** is a name followed by a colon at the start of a line. It may
   sit on its own line to name the state line below it, multiple labels may
   name the same state, and label scopes are per-machine (so two machines
   can each define `idle`).
4. A label cannot use a reserved word (section 4.12), including inside a
   macro, nor match a pin name declared earlier in the machine.

### 4.2 Declarations

| Statement | Meaning |
|---|---|
| `const NAME = expr` | A named number. Constants are global, may appear anywhere, and must be defined above their first use. A constant is rounded to an integer when it is defined. It may be defined again, and a line uses the latest definition above it. |
| `machine NAME` | Starts a machine's section. Everything below belongs to it until the next `machine`. At most 4. The name is optional (`m0`, `m1`, ...). Machine m starts at its first state line, which may not be a `goto`. |
| `out X=P0, Y=P1` | The machine's outputs, at most 4 in all, in the order logical output 0, 1, 2, 3. Several `out` lines add up. |
| `in A=P1, B=P2` | Up to four inputs in A, B, C, D order. Only A and B can be shifted in. The fourth uses condition 12. |
| `in RX=P2, RXH=P2.half` | Sample the second input on the alternate phase. Only input B accepts `.half`. |
| `edge_b` | Include B in `edge` for this machine. Takes no arguments and requires a second input. |
| `guard_c` | Once after defining four inputs, force logical C high during an active-low reset on D. |
| `tcam VAL[/MASK] -> CLASS` | Declare a shared rule. The default mask is `0xFF`. At most sixteen rules in source order, classes 1 through 15. |
| `order lsb` or `order msb` | Which end of S is the data bit. The default is `lsb`. A machine sets it once at most. |
| `crc poly=v init=v match=v` | The LFSR's values. Any of the three, in any order; the default of each is 0. Each value is an expression (section 4.3) that runs to the next `poly=`, `init=` or `match=`, so `crc init = 0xFF00 + 0xFF` sets 0xFFFF. It must come to 0 to 0xFFFFFFFF. A machine sets each of the three once at most, on one line or on several. |

Pin and constant names can be any non-reserved identifier that does not
start with a digit. Within a machine, each pin name may appear at most once
in `in` and once in `out` above its first use. Using the same name for both
`in` and `out` on a bidirectional pin works naturally: in a condition it
reads the pin, and on the left of `=` it drives the pin.

### 4.3 Numbers and expressions

Anywhere a number is expected, you can write an arithmetic expression using
decimal, hex (`0x8C`), binary (`0b1010`), underscores (`1_000`), floats
(`60e6`), defined constants, `+ - * / // %`, unary minus, parentheses, and
the built-in functions `round`, `int`, `min`, and `max`. Nothing else is
evaluated (no `**` operator and no arbitrary Python names), so compiling
a program never runs code that the program carries. Results round to the
nearest integer with halves to even (`5/2` is 2, `7/2` is 4), and a result
over 1,024 bits is rejected.

### 4.4 Actions

Actions on a state line are separated by commas and execute together on the
same turn. Commas inside parentheses belong to the expression, so
`T=max(BIT, 4), K=8` parses as two actions.

| Action | What it does | Entry fields |
|---|---|---|
| `X=0`, `X=1` | Drive output X low or high | `pN`, `pNop` |
| `X=z` | Release X (stop driving it) | |
| `X=toggle` | Drive X to the inverse of its output register | |
| `X=d`, `X=!d` | Drive X with the shifter's data bit, or its inverse | `dsel` = 0 |
| `X=c`, `X=!c` | Drive X with LFSR bit 0, or its inverse | `dsel` = 1 |
| `X=od` | Open drain from the shifter's data bit: release for 1, pull low for 0 | `dsel` = 0 |
| `X=... when COND` | The pin operation happens only in a turn where COND holds (section 4.6) | `gate`, `cA` |
| `T=expr` | Load the timer, 0 to 65,535 turns | `tload`, `imm` |
| `K=expr`, `J=expr` | Load a 4-bit counter, 0 to 15 | `kj`, `imm` |
| `K-=1`, `J-=1` | Count down (K and J only count down) | `kj` |
| `N-=1`, `N+=1` | Count N down or up | `nop` |
| `DST=SRC` | Move a byte. DST is `S`, `R`, `N`, `Nhi`, `push1` or `push2`; SRC is `pop0`, `pop3`, `S`, `R`, `Nlo` or `Nhi`. For example `S=pop0`, `push1=S`, `Nhi=pop0`. | `src`, `dst` |
| `DST=expr` | Move a byte constant, 0 to 255, to DST: `S=0x55` | `src` = 0, `dst`, `imm` |
| `pop0`, `pop3` | Pop a byte from channel 0 or 3 and drop it | `src` |
| `shift` | Shift S, with a 0 entering | `shift`, `din` = 0 |
| `shift 0`, `shift 1` | Shift S, with that bit entering | `din` |
| `shift X` | Shift S, with input X entering; X is the machine's first or second `in` | `din` = 2 or 3 |
| `crc=0`, `crc=init` | Clear the LFSR, or load its start value | `crc` |
| `crc+=d` | Step the LFSR with the shifter's data bit | `crc` = 3 |
| `crc+=0`, `crc+=1`, `crc+=X` | Step the LFSR with a constant or with input X (first or second `in`) | `crc` = 4, `din` |
| `crc>>=1` | Shift the LFSR right with no feedback | `crc` = 5 |
| `nop` | Nothing. A line holding only `nop` is an empty turn. | |
| `wait`, `wait GUARD` | Stay in this state (section 4.8) | |
| `halt` | Stay in this state for good, unless a rule on the line fires | |
| `hold expr` | This line lasts that many turns in all (section 4.9) | |
| `call L`, `ret` | Subroutine call and return (section 4.10) | `dst` = 7, `nop` = 3 |

The compiler enforces seven per-state resource limits:

1. At most two pin operations; if both target the same pin, they apply in
   the order written.
2. At most one byte-bus transfer (`DST=SRC`, `DST=expr`, `pop0`, `pop3`, and
   `call` all use the bus).
3. At most one shift, one LFSR step, one change to N, one change to K, and
   one change to J, and K and J cannot both be loaded on the same line.
   Full writes (`N=`) count as a change to N, as `N-=1` does, whereas
   `Nhi=` touches only the upper byte and may share a line with a count.
4. At most one serial input: `shift X` and `crc+=Y` must agree on the input
   (plain `shift` counts as `shift 0`).
5. At most one data bit source: `d` (shifter) and `c` (LFSR) cannot both be
   used in actions or conditions on the same line.
6. S cannot be both shifted and written from the byte bus on the same line.
7. At most one immediate value: `T=`, `K=`, `J=`, byte constants, and
   `S==n` share `imm`. K, J, and the byte constant occupy separate slices,
   while T uses all 16 bits and can coexist with them only if their bit
   values agree.

### 4.5 Conditions in the language

A condition can be any of four forms:

1. A declared `in` pin name (true when that input is high).
2. A built-in flag: `edge`, `tz`, `kz`, `jz`, `nz`, `crc`, `rx0`, `rx3`,
   `tx1`, or `tx2` (section 2.2). Using `edge` requires at least one input
   and monitors A (plus B when `edge_b` is set). If a machine declares four
   inputs, the fourth replaces `rx3`, and the compiler rejects any explicit
   `rx3` reference in that machine, including inside a pin guard or macro
   written before the fourth input declaration. `pop3` still works, and other
   machines keep their own input maps.
3. The outgoing data bit `d` (shifter) or `c` (LFSR).
4. A byte comparison `S==expr` against a constant.

Prefixing `!` negates a condition, and double negation cancels (`!!kz`
simplifies to `kz`, which is handy when passing `!kz` into a macro expecting
`!P`). A single state may reference at most **two distinct conditions**
across its branch rules, `wait GUARD`, and `when` clause combined (for
example, `kz & !tz` and `tz` count as two conditions). Remember that a
`hold` line moves its rules to a separate state (section 4.9).

### 4.6 `when`: gating pin operations

Adding a `when` guard (such as `X=z when CS`) executes the pin operation only
on turns where CS holds. The guard is a single condition (optionally
negated), and either every pin operation on the line carries that same
`when` clause or none does. Hardware places the guard in `cA`, so it counts
toward the state's two-condition budget, and it takes effect on the same
turn the condition is seen, one turn earlier than branching to a separate
pin-writing state. Only pin operations can be gated; a `call` or `ret` line
may gate its pins too, while still taking the call or return unconditionally.

```
low:    MISO=z when CS, wait => CS: start | SCK: rise      # spi_target_m0.fsm
```

### 4.7 Rules

Branch rules follow the actions with `=> rule | rule | ...`. Each rule has
the form `guard: label`, where a guard joins one or more conditions with
`&`. Rules are evaluated in order and the first matching guard chooses the
next state; if none matches, execution falls through to the next line (or
stays put on `wait` or `halt`).

| Rule | Meaning |
|---|---|
| `kz: stop` | Go to `stop` if K is 0 |
| `kz & !nz: more` | Go to `more` if K is 0 and N is not |
| `else: idle` | Always go to `idle`; it is useful as the last rule |
| `idle` | The same as `else: idle` |

There is no "or" operator inside a guard; write two rules pointing to the
same label instead. A line with only rules (`=> kz: done`) takes one idle
turn and branches.

Because rules read register values from the start of the turn, they do not
see updates made on the same line. After `K-=1`, test `kz` on the following
line or at the end of a `hold` of 2 or more turns (section 4.9).

### 4.8 `wait` and `halt`

1. Plain `wait` stays in the current state until one of its rules matches
   (`wait => edge: bit | tz: end`).
2. `wait GUARD` stays until GUARD is true and then falls through to the next
   line (`wait !RX`). If rules are also present, GUARD is ANDed into every
   rule, and execution falls through when GUARD holds and no rule matches
   (`wait rx0 => kz: a`).
3. `halt` stays in the state forever unless one of its rules fires, behaving
   like `wait`.
4. Because a waiting state re-executes on every turn until it exits, it may
   only perform pin operations, and not with `toggle`: no byte moves, shifts,
   LFSR steps, or counter/timer updates. Split "act, then wait" across two
   lines.
5. Timer T continues counting down while waiting, so `T=n` followed by
   `wait tz` spends n + 1 turns in the wait (n + 2 turns total for the pair).
6. Use at most one `wait` or `halt` per line, combining multiple wait
   conditions with `&`.

### 4.9 `hold n`

`hold n` stretches a single source line to last n turns in total. Its
actions run only on the first turn (pins set on that turn keep their level
until something changes it), while its branch rules are evaluated on the final
turn, so for n of 2 or more, the rules see the line's own register updates.
Because `crc` lags the LFSR by one extra turn (section 2.2), rules see a
line's own LFSR step when n is 3 or more.

Under the hood, the compiler expands `hold` into helper states named after
the original line:

1. `hold 1` emits only the line itself.
2. `hold 2` appends one `.pad` state that carries the branch rules.
3. `hold n` for n of 3 or more loads `T = n - 2` on the action line and
   appends a `.hold` state waiting on `tz`. Because `tz` is added to every
   rule guard on that `.hold` state, the line's rules may test at most one
   other condition besides the timer.
4. If the action line already uses `imm` (`K=`, `J=`, or a byte constant)
   with bits that clash with n - 2, the compiler moves the timer load into a
   `.load` state (`T = n - 3`), and turns `hold 3` into the action line plus
   two `.pad` states without touching T at all.
5. Because `.pad` states do not test `tz`, their rules can use both
   condition slots.
6. A `when` guard on a `hold` line gates only the first turn's pin
   operations and does not consume a condition slot on the `.hold` state.

Each line allows at most one `hold`, and never alongside `wait` or `halt`.
A `hold` of 2 or more turns cannot test `S==`, and a `hold` of 3 or more
cannot also load T explicitly. The maximum single `hold` is 65,537 turns
(T = 65,535); longer delays use a loop with K, J, or N.

### 4.10 `call` and `ret`

`call L` jumps to label L and loads the machine's link register with the
entry of the line after the call; `ret` jumps back to that saved entry.
Normal actions on both lines still execute on their turns.

1. Each machine has a single link register, so subroutines cannot nest (a
   second call overwrites the first return address).
2. A `call` line cannot include rules, `wait`, `halt`, `hold`, `ret`, or
   anything else that needs the byte bus or `imm` (since the return address
   uses `imm`).
3. A `ret` line cannot include rules, `wait`, `halt`, `hold`, `call`, or
   `N-=1` / `N+=1` (in either order) because the `nop` field encodes the
   return. Update N on the preceding line instead; a bus write `N=` is still
   allowed on a `ret` line.
4. A `ret` line may gate its pin operations with `when` (`X=1 when A, ret`
   drives X only when A is high, and returns unconditionally).

For real examples, see how [i2c_ctrl.fsm](../bakeoff/cand_table/programs/i2c_ctrl.fsm)
shares the second half of every SCL pulse and how [usb_ls_tx.fsm](../bakeoff/cand_table/programs/usb_ls_tx.fsm)
sends SYNC and the PID via a shared subroutine.

### 4.11 `goto` and macros

`goto L` occupies a line by itself and consumes zero turns: it simply
redirects the preceding line's fall-through target to L. It cannot share a
line with actions (use `nop => L` to jump after actions), and a machine
cannot begin with `goto` because there is no preceding line (start with
`nop => L` instead).

Macros expand reusable parameterized blocks inline wherever `use` appears:

```
macro pulse(SET)                 # i2c_ctrl.fsm
        hold 25
        SET, call clock
end

wbit:   use pulse(SDA=od)
```

1. Start a definition with `macro NAME(P, Q)` and close it with `end` on its
   own line. Definitions can appear anywhere outside another macro, before or
   after their use and inside or outside a machine's section. Each macro
   name must be unique, and parameters must be distinct valid names.
2. `use NAME(a, b)` expands the macro body, substituting whole-word matches
   of each parameter (so parameter `F` never alters `0xF`). Substitution is
   purely textual: `T=V*2` with `1+2` becomes `T=1+2*2`, so wrap expressions
   in parentheses (`(1+2)`). Commas inside parentheses or braces stay inside
   one argument, and the braces are dropped (`use nrzi(d, {shift, crc+=d}, more)`).
3. Labels defined inside a macro receive a unique suffix at each expansion,
   so a macro can be invoked repeatedly without collisions. A label placed
   on the `use` line attaches to the first expanded line.
4. Macros can call other macros up to 8 levels deep.

### 4.12 Reserved words

These identifiers cannot be used as pin names, constants, or labels: `edge`,
`tz`, `kz`, `jz`, `nz`, `crc`, `rx0`, `rx3`, `tx1`, `tx2`, `S`, `R`, `N`,
`Nhi`, `Nlo`, `push1`, `push2`, `pop0`, `pop3`, `T`, `K`, `J`, `d`, `c`,
`wait`, `hold`, `goto`, `nop`, `halt`, `shift`, `else`, `when`, `use`,
`call`, `ret`, `dispatch`, `tcam`, `edge_b`, and `guard_c`.

### 4.13 Indexed dispatch

Indexed dispatch lets a state jump directly to one of 4, 8 or 16 targets in
a single turn based on S or on the shared TCAM classifier. This complete
example sends a class byte back on channel 1: rule 1 matches `83` exactly,
rule 2 matches the rest of `80` through `8F`, and all other bytes fall into
the default branch (reversing the two rules would shadow the exact match):

```text
tcam 0x83 -> 1
tcam 0x80/0xF0 -> 2
machine classify
idle:  wait rx0
       S=pop0
       dispatch tcam4 => miss | 1: exact | 2: group
exact: R=1 => send
group: R=2 => send
miss:  R=0
send:  wait tx1
       push1=R => idle
```

The resulting 98-byte image aligns the four dispatch targets at rows 4
through 7, and sending `83 87 03` hex returns `01 02 00`. Notice that
`S=pop0` and `dispatch` occupy separate lines so the dispatch sees the newly
popped byte.

Supported selectors are `tcam4`, `tcam8`, `tcam16`, `S[7:4]`, `S[3:0]`, or
any adjacent two-bit slice such as `S[5:4]`. Write `index: label` for each
explicit slot and either a bare label or `else: label` for the default; any
omitted slot falls through to the next line if no default is given. Keep
every index in range and list each index at most once.

Class dispatches take the low two, three, or four bits of the winning class
number, so class 13 selects slot 1 with `tcam4`, slot 5 with `tcam8`, and
slot 13 with `tcam16`. The [classifier regression](../test/test_classifier.py)
verifies all 256 byte values at every width through the simulated host pins.

A `dispatch` line may include datapath actions, but because it uses the
`gate` field it cannot include pin operations, `call`, `ret`, `wait`,
`halt`, or `hold`. See [USB receive](../bakeoff/cand_table/programs/usb_ls_rx.fsm)
for masked TCAM dispatch and [USB transmit](../bakeoff/cand_table/programs/usb_ls_tx.fsm)
for a direct bit slice.

## 5. What the compiler builds

The compiler lowers a `.fsm` file to a binary image. This is what it does:

1. Extract all macro definitions and expand every `use` site.
2. Parse each state line and expand `hold` into its helper states (section
   4.9).
3. Compute each state's successor table across all combinations of its
   tested conditions, dropping any condition that makes no difference unless
   it gates a `when`.
4. Place aligned successor blocks into SRAM (1, 2 or 4 rows for ordinary
   branches and 4, 8 or 16 rows for indexed dispatches), each starting at a
   multiple of its block size. Machine m's entry state is pinned at row m;
   larger blocks are placed first, reusing existing identical states where
   possible and copying states into multiple blocks when needed.
5. Leave out unreachable states, with a warning for each one.
6. Pack the entries and serialize the binary image.

### 5.1 The listing

Running `python3 -m bakeoff.cand_table.compiler FILE` prints one line per
table entry. Here is [uart_tx.fsm](../bakeoff/cand_table/programs/uart_tx.fsm):

```
bakeoff/cand_table/programs/uart_tx.fsm: 8 states in 11 entries (0 unused), image 107 bytes
  0  tx.idle                TX=1                                     -> 0 | rx0 [idle line9]
  1  tx.line9               S=pop0, K=8                              -> 10 [line10]
  2  tx.line10.hold         -                                        -> 2 | tz [line10.hold bit]
  3  tx.bit                 TX=d, shift 0, K-=1, T=519               -> 4 [bit.hold]
  4  tx.bit.hold            -                                        -> 4 | tz,kz [bit.hold bit bit.hold stop]
  5  tx.bit                 TX=d, shift 0, K-=1, T=519               -> 4 [bit.hold]
  6  tx.bit.hold            -                                        -> 4 | tz,kz [bit.hold bit bit.hold stop]
  7  tx.stop                TX=1, T=519                              -> 8 [stop.hold]
  8  tx.stop.hold           -                                        -> 8 | tz [stop.hold idle]
  9  tx.idle                TX=1                                     -> 0 | rx0 [idle line9]
 10  tx.line10              TX=0, T=519                              -> 2 [line10.hold]
```

Reading the columns:

1. From left to right: the SRAM address, `machine.state`, the row's
   operations, and `-> base | cA,cB` followed by the successor block in
   address order (neither, `cA` only, `cB` only, both).
2. States appear under their label, or as `lineN` after their source line
   number, with `.hold`, `.pad`, or `.load`
   appended for helper states created by `hold`. Subroutine returns print
   `-> link`.
3. The "unused" count reports padding holes left by block alignment. Calls
   print `call, back to N` to show the return entry, and labels inside
   macros get numeric suffixes per expansion (`bit_1`, `bit_2`).
4. Outputs and conditions preserve your source names: `d` (shifter) vs `c`
   (LFSR) in pins (`TX=c`) and guards, declared input names in guards (`RX`)
   and serial inputs (`shift RX`, `crc+=RX`). Byte comparisons print their
   constant in decimal (`S==213`).

## 6. Limits and error messages

Every compiler error except two uses the format `file:line: message`
followed by the indented source text (for a state line, the portion after
its label). The two whole-file errors (`no machine` and `the table is full`)
omit the line number and print `file: message`. For example, if line 3 of
`prog.fsm` reads `X=1, K+=1`:

```
prog.fsm:3: K and J only count down
    X=1, K+=1
```

Errors inside an expanded macro report the `use` line number and print the
expanded line text.

| Message | Cause |
|---|---|
| `` expected `machine NAME` first `` | A state or pin line comes before any `machine` |
| `at most 4 machines` | A fifth `machine` |
| `no machine` | The file has no `machine` line |
| `machine M has no states` | A machine's section has no state line: the message names its `machine` line |
| `` expected NAME=P0..P7, got `X` `` | An `in` or `out` item is not `NAME=Pn` with n from 0 to 7 |
| `X is a reserved word` | A pin or a constant named with a reserved word |
| `` `in` pin X is declared twice `` (or `out`) | One name twice among a machine's inputs, or among its outputs |
| `` a machine has at most 4 `in` pins `` (or 4 `out` pins) | Too many inputs or outputs |
| `at most 16 tcam rules` | The rule bank is shared across machines |
| `tcam class must be 1 to 15 (0 is miss)` | Class zero is reserved for misses |
| `` `.half` is supported only on the second `in` pin (input B) `` | The alternate sampling path belongs to B |
| `` `edge_b` requires a second `in` pin (input B) `` | Declare at least two inputs in the same machine |
| `` use `guard_c` once after the four inputs are defined `` | D must already have a physical mapping |
| `` `rx3` cannot be tested in a machine with four `in` pins: the 4th input shares cond 12 `` | Move the test to another machine or use fewer inputs |
| `` `dispatch` uses the gate field and cannot share a line with pin operations `` | Move the pin operation into a successor |
| `dispatch case n is listed twice` | Two cases resolve to the same index |
| `order is lsb or msb` | Anything else after `order` |
| `order is set twice: ...`, `crc init is set twice: ...` (or `poly`, `match`) | A setting given twice in one machine, even with the same value |
| `` `X` is a reserved word or a pin, not a label `` | A label with a reserved word (in a macro too) or a pin's name |
| `label L is defined twice` | Two labels with one name in one machine |
| `label L has no line after it` | A label at the end of a file or of a machine's section: the message names the label's line |
| `` expected `const NAME = expr` `` | A `const` line with no `=`, or no name before it (a name does not start with a digit) |
| `` cannot evaluate `E`: ... `` | An expression with an unknown name, `**`, a call other than `round`, `int`, `min` and `max`, a division by zero, a number too big (`1e400`, or anything over 1,024 bits), or words left over after a value (`crc poly=1 x`) |
| `crc NAME = V is outside 0 to 0xFFFFFFFF, the LFSR's 32 bits` | A negative or too large `poly`, `init` or `match`. Write -1 as `0xFFFFFFFF`. |
| `T=V does not fit its field, 0 to 65535`, `S==V does not fit its field, 0 to 255` | `T=` or `S==` out of range |
| `K holds 0 to 15`, `J holds 0 to 15` | `K=` or `J=` out of range |
| `the bus carries one byte` | A byte constant outside 0 to 255 |
| `` expected `macro NAME(P, Q)` `` | A `macro` line of any other form |
| `` macro M has no `end` `` | The file ends, or the next `macro` starts, before the `end` |
| `macro M is defined twice` | Two macros with one name |
| `macro M: each parameter is a name, and no two are the same` | A parameter that is a number or words, or is repeated |
| `no macro named M`, `M takes n arguments`, `macros nest too deep` | Mistakes in a `use`; nesting is limited to 8 levels |
| `` cannot read `X` `` | An action the language does not have, including `goto` on a line with other actions |
| `` unknown register or pin `X` `` | The left of `=` is not a pin, `T`, `K`, `J`, `crc` or a bus destination |
| `` `X` is an `in` pin; declare it with `out` as well to drive it `` | An input on the left of `=` |
| `a pin is set to one of: 0, 1, z, toggle, d, !d, od, c, !c` | Any other pin value |
| `a state changes two pins at most` | A third pin operation |
| `pin operations are gated by one condition` | `when A & B`, or two different `when` conditions |
| `pin operations in one state are all gated by the same condition, or none is` | Some pin operations have `when` and some do not |
| `` only pin operations can be gated with `when` `` | `when` after a register's assignment |
| `` unknown condition `X` `` | A guard names something that is not a condition |
| `` `edge` watches the machine's first `in` pin, and none is declared `` | `edge` with no `in` line above it |
| `a state tests two conditions at most; this one needs n` | More than two different conditions, counting `when` and `wait GUARD` |
| `` the rules of a `hold` line test one condition besides the timer's `tz`; these test n `` | Rules with two or more conditions on a `hold` line that waits for the timer |
| `one byte moves on the bus per state` | Two bus moves, or a bus move with `call`, `pop0` or `pop3` |
| `S is shifted or loaded in one state, not both` | `shift` with a write to S |
| `S shifts once per state` | `shift` twice |
| `one LFSR operation per state` | Two `crc` operations |
| `crc=0 clears the LFSR, crc=init loads its configured start value` | `crc=` with anything else |
| `` the serial input is 0, 1 or one of the first two `in` pins, not `X` `` | `shift C`, `crc+=C` or another name |
| `one state has one serial input` | Two different serial inputs, for example `shift` (a 0) with `crc+=RX` |
| `` `d` (shifter) and `c` (LFSR) cannot both be the data bit of one state `` | `d` and `c` together |
| `K and J only count down` | `K+=1` or `J+=1` |
| `K changes once per state`, `J changes once per state`, `T is loaded once per state` | Two changes of one register |
| `K and J cannot both be loaded in one state` | `K=` with `J=` |
| `N changes once per state` | Two counts of N |
| `N is loaded or counted in one state, not both` | `N=` with `N-=1` or `N+=1`: the load would replace the count |
| `` `ret` and a change of N cannot share a line: ... change N on the line before the `ret` `` | `N-=1` or `N+=1` with `ret`, in either order: the entry's N field holds the return code |
| `A and B set the same bits of the one immediate differently; put them on separate lines` | `T=` with `K=`, `J=` or a byte whose bits differ, or two different byte constants (`S==` counts as one) |
| `a waiting state repeats its actions every clock, so it may only set pins` | `wait` or `halt` with anything but pin operations, or with `toggle` |
| `` one `wait` or `halt` per line; join the conditions of a `wait` with `&` `` | Two of them on one line |
| `` `hold` and `wait` do not go together `` (or `halt`) | Both on one line |
| `` one `hold` per line `` | Two on one line |
| `hold needs at least one clock` | `hold 0` |
| `` `hold` lasts 65537 turns at most, all that the 16-bit timer counts `` | A longer `hold` |
| `` `hold` uses the timer; this state already loads T `` | `T=` on a `hold` line |
| `` test `S==` on a line of its own, not on a `hold` line `` | `S==` on a `hold` line, in a rule or a `when` |
| `` `call` and `ret` cannot share a line `` | Both on one line |
| `` `call` and `ret` stand alone: no rules, `wait`, `halt` or `hold` on their line `` | As it says |
| `` a machine cannot start with `goto`, which takes no turn; write `nop => L` `` | A `goto` above a machine's first state |
| `a call uses the immediate for its return address; move X to another line` | `call` with `T=`, `K=`, `J=`, a byte constant or `S==` |
| `nothing follows this call to return to` | A `call` on a machine's last line |
| `nothing follows this line` | A machine's last state line can fall through: give it a rule, `wait` or `halt` |
| `` no label `L` in machine M `` | A rule or a `call` names a label that is not in this machine |
| `machine M: goto L leads nowhere` | A `goto` to an unknown label, or a loop of `goto`s: the message names the `goto`'s line |
| `` `=>` needs rules ``, `` bad rule `R` `` | `=>` with nothing after it, or a rule whose target is not one name |
| `the table is full: more than 512 entries` | The program and its copies do not fit |

For any unreachable state, the compiler also prints
`warning: M.S (line n) is never reached` and omits it from the table.

## 7. Compile, run on the model, load into the chip

The compiler and Python cycle model require only Python 3.9 or later with
the standard library, run from the repository root.

### 7.1 Compile

To print a program's table listing:

```
python3 -m bakeoff.cand_table.compiler docs/examples/uart_8e1_tx.fsm
```

This prints the summary and row listing from section 5.1 and exits with
status 0. On any error it writes `file:line: message` and the source line
(section 6) to stderr and exits with status 1. Multiple files may be passed
at once, exiting with status 1 if any fails; an unreadable file prints
`file: reason`. Source files use UTF-8 (with or without a BOM), and non-UTF-8
bytes are ignored inside comments.

To save the raw binary image to a file for loading onto hardware:

```
python3 -c "import sys; from bakeoff.cand_table.compiler import compile_file; sys.stdout.buffer.write(compile_file(sys.argv[1]).image)" docs/examples/uart_8e1_tx.fsm > uart_8e1_tx.bin
```

From Python, call `compile_file(path)` or `compile_text(text, name)` in
[compiler.py](../bakeoff/cand_table/compiler.py). Both return a result
object with `.image` (bytes), `.listing` (list of formatted lines),
`.states`, `.entries`, `.unused`, and `.unreached`, and raise `CompileError`
on failure (`str()` gives the formatted diagnostic from section 6, while
`.filename`, `.line` (None for whole-file errors), `.message`, and `.source`
(the source line, or empty) expose the structured fields).

### 7.2 Run on the model

[bakeoff/harness/sim.py](../bakeoff/harness/sim.py) wraps the cycle model
with pad synchronization and host FIFO timing. A test script typically uses:

| Call | What it does |
|---|---|
| `Sim(TableChip(), image, pull=0xFF)` | Reset the model and load the image. Pins nobody drives sit at their `pull` level: all high by default. |
| `sim.set(pin, level)`, `sim.release(pin)` | The test drives a pin, or stops driving it. A pin is the wired-AND of everyone driving it. |
| `sim.send(ch, data)` | Queue bytes for channel 0 or 3. The host moves one byte per channel every 16 clocks. |
| `sim.received(ch)` | The bytes the host has read from channel 1 or 2 so far |
| `sim.tick()`, `sim.run(n)`, `sim.run_until(done, limit)` | Advance one clock, n clocks, or until `done(sim)` is true |
| `sim.wave`, `sim.oe_wave` | The level of every pin on every clock, and which pins the chip drove |
| `sim.peek()` | The pin levels the next tick will show. A model of the far end that must answer a pin in the same clock calls it, then `set` or `release`, then `tick`. |
| `sim.contention` | Pin-clocks where the chip and the test drove opposite levels |
| `sim.chip.mach[m]` | Machine m's registers: `state` (the entry address, as in the listing), `T`, `N`, `K`, `J`, `S`, `R`, `crc` |
| `edges(wave, pin)` | Every change of a pin as (clock, level) |

`TableChip` lives in [bakeoff/cand_table/chip.py](../bakeoff/cand_table/chip.py)
and `edges` in `sim.py`. Just like the RTL, the model sees input changes two
clocks after the pad moves and reflects output writes one clock after a
turn. Two shortcuts differ from the real chip: the model loads the entire
image instantaneously, and its synchronizer initializes to the configured
`pull` levels so the very first turn sees every input at its pull level.

See [docs/examples/run_uart_8e1.py](examples/run_uart_8e1.py) for a complete
working example that drives a receiver's pin, sends bytes to a transmitter,
decodes the pins with its own decoder, and checks the channels.

### 7.3 Load into the chip

On the Tiny Tapeout demo board, the RP2350 loads a binary image over the
host pins in four steps:

1. Hold `rst_n` low for a few clocks, then release it.
2. Select port 2 (`ui_in[5:4]` = 2) and wait four clocks.
3. Write the image byte by byte, low nibble first with one strobe edge per
   nibble, waiting for ROOM (`uo_out[4]`) before each byte.
4. Wait for RUNNING (`uo_out[6]`); the state machines begin executing on the
   next clock.

See [info.md](info.md#the-host-link) for the exact per-byte strobe timing
and [info.md](info.md#loading-a-program) for the loader's edge cases
(switching programs requires a reset, and the chip loses its program when it
is deselected). The
`Host` class in [test/host_link.py](../test/host_link.py) runs this exact
sequence against RTL and serves as the firmware reference.

## 8. Image compatibility and host features

A v1 image with the extension bits clear loads on v2.
Bit 7 of the header byte signals only the presence of a TCAM rule block; a
machine may use a fourth input, half-cycle sampling, or direct byte slices
without declaring any TCAM rules. Earlier chip revisions do not implement
the `guard_c` SPI reset guard, so verify the target hardware before relying
on it.

On the host interface, the [host link](info.md#the-host-link) ignores read
strobes on an empty port, and the [Port 3 trace recorder](info.md#port-3-trace)
observes running programs without consuming any SRAM rows or host FIFOs. All
trace commands and the sticky truncation flag live in top-level wrapper
logic outside the program image.
