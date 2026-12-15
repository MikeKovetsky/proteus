# Can Proteus stand in for Jane Street’s puzzle chip?

**[Open the interactive demo](demo/index.html)** in a recent browser.
On GitHub, download the file first. **Play demo** follows the discovery
and the swap. **Try a board** lets you change individual stars and
inspect both circuits’ pins. The [demo guide](demo/) explains which
parts run in the browser and how to repeat the comparisons.

The [narrated 3D edition](film/) follows the two stars that make both
chips print the same unexpected quotation mark. Its offline player
lets you change the board and flip the bit that turns the quote into a space.

**Yes, at a slower puzzle clock in digital simulation.** A program on the
unchanged Proteus circuit checks an 11 × 11 board, raises `success` for a
winner and sends one character per puzzle clock. A simulated shift register
provides parallel outputs. After loading, no host computes or supplies results.

The [recorded run](results.json) matched all nine outputs on **173,628 edges
across 1,113 boards**, separately for each of two interpretations of a
floating wire. The trace uses the original sequence of edges at 100 kHz.
The [published example](https://github.com/janestreet/asic-puzzle-2026)
uses 100 MHz. This implementation cannot replace that device at its example
speed. No physical board was tested.

## Can the computer work out the rules?

**With the gates, yes.** The [automatic experiment](discovery/) starts
from a reconstruction of the circuit. The host extracts constraints and
responses before the earlier hand-specified solution enters the test.
Proteus runs the resulting image on its own. A separate experiment
using only external pins tried 2,212 inputs and never found a winner.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.discovery --fetch --probe
```

## Try it

Run from the repository root. The offline command tests the original
hand-specified program on 1,111 boards against a Python rule checker.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.verify
```

The full check adds the two original examples and an independent circuit.

```sh
python3 -B -m examples.starbattle.verify --fetch
```

[The runner](verify.py) checks SHA-256 digests before use. It downloads
Jane Street’s [example waveform](https://github.com/janestreet/asic-puzzle-2026/blob/ffd53e0ba24e2fc1c1b12dc824e8eac5888c19a9/example_inputs.vcd)
and the [extracted circuit and cell models](https://github.com/sraghup7/jane-street-asic-puzzle-2026/tree/044d28569c84d0957060229a787ca0f71823eddc/build)
from sraghup7’s independent reconstruction. To use existing copies, pass
`--reference-dir DIR` with `example_inputs.vcd`, `puzzle.v` and `cells.v`
in that directory. Builds and traces use temporary storage.

## What runs on the chip

We wrote the original [baseline](program.py) from [Jane Street’s public description](https://blog.janestreet.com/asic-puzzle-results/)
and the [reconstructed regions](https://github.com/sraghup7/jane-street-asic-puzzle-2026/blob/044d28569c84d0957060229a787ca0f71823eddc/recon/derived/c4_partition.json).
The program receives the shape of the regions at compile time. The winning
board lives in [the tests](cases.py) only. There is no automatic learning
step in this experiment.

Both paths use [the same generator](stream.py) and the normal compiler.

| Machine | Work on each enabled cell |
|---|---|
| Grid | Check two stars per row. Keep eleven two-bit column counts in the CRC register, configured as a rotating 22-bit register. |
| Regions | Look up how far to rotate a second 22-bit register to reach the cell’s region. Both count machines remember overflow. |
| Neighbours | Use a 12-bit delay line to check distances 1, 10, 11 and 12, with row boundaries. Count stars for the empty and full boards. |
| Report | Read the other machines’ flags, select the message and shift out the response. |

The [Verilator bench](bench.cpp) programs the Tiny Tapeout top through
the nibble loader once per image. The host link then stays idle. P0–P3
carry `I`, the puzzle clock, `enable` and the puzzle’s `rst_n`. The puzzle
reset leaves the Proteus image loaded. P6 and P7 feed the count and
neighbour results back through the input synchronizers.

P4 and P5 drive serial data and shift clock. An external eight-bit shift
register clears on puzzle reset and latches its contents on each rising
puzzle edge. Q7 carries success, Q6–Q0 carry the low seven output bits
and O7 stays low. The adapter does no checking or character selection.
The simulation assumes ideal digital wiring.

## What the comparison establishes

[Icarus](reference.v) executes the independent gate reconstruction.
Every frame has three reset clocks, one idle clock, 121 consecutive
enabled bits and 31 response clocks. The first reply is on edge 126.
We checked all 156 edges, including zeros, trailing bytes and the held
success level. Both public examples reject the board. They also match
the original waveform directly across all 312 edges.

| Result | Distinct boards | Response with the floating input held low |
|---|---:|---|
| Solved | 1 | `(* TWO STARS *)` |
| Empty | 1 | `EMPTY SKY` |
| Full | 1 | `BIG BANG` |
| Correct counts, adjacent stars | 23 | `TWO"NOT TOUCH` |
| Other rejection | 1,087 | `TRY AGAIN` |

The suite includes all single-bit flips of the winning, empty and full
boards, 189 rectangle swaps, 396 single-star moves along one axis and
160 seeded random boards. Each rectangle swap preserves row and column
counts. Only 23 also preserve region counts.

Jane Street documented an unconnected input in the hint circuit. The
unforced simulation gives 115 unknown output bits over those 23 boards.
We check every defined bit. In separate runs we fix `n806` low or high
and compare every bit with the corresponding program. Low produces the
quote above. High gives `TWO NOT TOUCJ` followed by bytes `02 10` in this
reconstruction. These are two digital models of a floating input. Real
silicon could behave differently.

| Control | Observation |
|---|---|
| Change the required row count from two to one | The winning board gets `TRY AGAIN`. |
| Mirror the regions left to right and recompile | The original winner fails. Its mirror, previously rejected, wins. |
| Halve the number of core clocks per puzzle edge from 600 to 300 | At 200 kHz the first reply misses its deadline. |

The 60 MHz core model gives each machine 150 turns per 100 kHz puzzle
cycle. The last shift clock preceded the output latch by at least 165
core ticks in these runs. This measures one tested operating point.
The tests cover the frame above, with data driven on the falling edge.
They do not establish an exhaustive result for all 2¹²¹ boards,
arbitrary pauses, mid-frame resets, electrical timing or operation at
the original clock rate.
