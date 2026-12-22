# Can Proteus stand in for Jane Street’s puzzle chip?

This side project tests whether the unchanged Proteus hardware can emulate
Jane Street's Star Battle puzzle ASIC. To explore it directly in a browser
(download the file first if viewing on GitHub), [open the interactive demo](demo/index.html):
**Play demo** walks through rule recovery and the swap, **Try a board**
lets you toggle individual stars and inspect both chips' pins, and the
[demo guide](demo/) explains what runs locally and how to reproduce it. A
[narrated 3D edition](film/) also follows the two stars that cause both
chips to output the same unexpected quotation mark, letting you edit the
board or flip the single bit that turns that quote into a space.

**The short answer: yes, in digital simulation at a slower puzzle clock.** A
compiled program on the unmodified Proteus core validates an 11 × 11 board,
asserts `success` on a valid solution, and shifts out one character per
puzzle clock through a simulated external shift register. After loading, no
host computes or supplies results.

Our [recorded run](results.json) matched all nine output bits across
**173,628 clock edges on 1,113 boards**, checked separately for each of two
interpretations of a floating wire. It replays the exact edge sequence at
100 kHz, compared to 100 MHz in the [published
example](https://github.com/janestreet/asic-puzzle-2026), so this program
cannot replace the puzzle chip at full published speed, and no physical
board has been tested.

## Can the computer work out the rules?

**Given the reconstructed gates, yes.** Our [automatic discovery pipeline](discovery/)
starts from an independent gate-level reconstruction, extracts the counting
constraints and output strings before the hand-written baseline enters the
test, and compiles a standalone Proteus image. By contrast, a separate
black-box experiment probing only external pins tried 2,212 inputs without
ever stumbling onto a winning board:

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.discovery --fetch --probe
```

## Try it

Run the offline verification from the repository root to test the original
hand-specified program across 1,111 boards against a Python rule checker:

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.verify
```

The full check adds both published examples and the independent gate
reconstruction:

```sh
python3 -B -m examples.starbattle.verify --fetch
```

[verify.py](verify.py) checks SHA-256 digests before using downloaded files,
fetching Jane Street's [example waveform](https://github.com/janestreet/asic-puzzle-2026/blob/ffd53e0ba24e2fc1c1b12dc824e8eac5888c19a9/example_inputs.vcd)
and sraghup7's [reconstructed circuit and cell models](https://github.com/sraghup7/jane-street-asic-puzzle-2026/tree/044d28569c84d0957060229a787ca0f71823eddc/build).
If you already have `example_inputs.vcd`, `puzzle.v`, and `cells.v` locally,
pass `--reference-dir DIR`; builds and traces stay in temporary directories.

## What runs on the chip

The hand-specified [baseline](program.py) was written from [Jane Street's
public puzzle description](https://blog.janestreet.com/asic-puzzle-results/)
and the [reconstructed region map](https://github.com/sraghup7/jane-street-asic-puzzle-2026/blob/044d28569c84d0957060229a787ca0f71823eddc/recon/derived/c4_partition.json),
supplying the region shapes at compile time while keeping the winning board
strictly inside [cases.py](cases.py) (with no automatic learning in this
baseline). Both the baseline and the gate-discovery pipeline emit code
through [stream.py](stream.py) and the standard compiler:

| Machine | Work on each enabled cell |
|---|---|
| Grid | Check two stars per row. Keep eleven two-bit column counts in the CRC register, configured as a rotating 22-bit register. |
| Regions | Look up how far to rotate a second 22-bit register to reach the cell’s region. Both count machines remember overflow. |
| Neighbours | Use a 12-bit delay line to check distances 1, 10, 11 and 12, with row boundaries. Count stars for the empty and full boards. |
| Report | Read the other machines’ flags, select the message and shift out the response. |

[bench.cpp](bench.cpp) loads the image once through Proteus's nibble port
and leaves the host link idle thereafter. P0–P3 carry `I`, the puzzle
clock, `enable`, and the puzzle's `rst_n` (which resets only the puzzle
state while leaving the Proteus table loaded), while P6 and P7 loop count
and neighbor results back through input synchronizers.

P4 and P5 shift serial data and clock into a modeled external eight-bit
shift register that clears on puzzle reset and latches on each rising puzzle
clock. Q7 carries success, Q6–Q0 carry the low seven output bits, and O7
stays low. That shift register does no checking or character selection, and
the simulation assumes ideal digital wiring.

## What the comparison establishes

[reference.v](reference.v) runs the independent gate reconstruction in
Icarus. Each frame spans 156 clock edges (three reset clocks, one idle
clock, 121 enabled board bits, and 31 response clocks starting at edge 126),
and we verify every bit on every edge, including zeros, trailing bytes, and
the held success pin. Both published examples reject their boards and match
the original VCD directly across all 312 edges:

| Result | Distinct boards | Response with the floating input held low |
|---|---:|---|
| Solved | 1 | `(* TWO STARS *)` |
| Empty | 1 | `EMPTY SKY` |
| Full | 1 | `BIG BANG` |
| Correct counts, adjacent stars | 23 | `TWO"NOT TOUCH` |
| Other rejection | 1,087 | `TRY AGAIN` |

The 1,113-board suite covers every single-bit flip of the winning, empty,
and full boards, 189 rectangle swaps (preserving row and column counts, 23
of which also preserve region counts), 396 single-star axis moves, and 160
seeded random boards.

Because Jane Street noted an undriven input inside the hint logic, unforced
simulation produces 115 unknown output bits across those 23 adjacent-star
boards. We check all defined bits, and also force `n806` low and high in
separate runs against matching compiled programs: low yields the quote
above, while high yields `TWO NOT TOUCJ` followed by bytes `02 10` in this
reconstruction. Both are digital approximations of a floating net; real
silicon could behave differently.

| Control | Observation |
|---|---|
| Change the required row count from two to one | The winning board gets `TRY AGAIN`. |
| Mirror the regions left to right and recompile | The original winner fails. Its mirror, previously rejected, wins. |
| Halve the number of core clocks per puzzle edge from 600 to 300 | At 200 kHz the first reply misses its deadline. |

At 60 MHz, each of the four machines receives 150 turns per 100 kHz puzzle
cycle, finishing its final shift clock at least 165 core ticks ahead of the
output latch in these runs. That characterizes one tested operating point
with data driven on the falling edge; it does not exhaustively verify all
2¹²¹ boards, arbitrary pauses, mid-frame resets, electrical timing, or
operation at 100 MHz.
