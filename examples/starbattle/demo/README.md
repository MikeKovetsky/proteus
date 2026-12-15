# Star Battle · Can one chip copy another?

Open [index.html](index.html) in a recent browser. If you are on GitHub,
download the file first. Everything runs offline, including the two
simulators. The page uses WebAssembly, a worker, gzip decompression and
Web Crypto. No installation or server is needed.

**Play demo** walks through six chapters in about 40 seconds plus
simulation time. You can pause or pick any chapter. **Try a board**
opens the live comparison. Tap a square to toggle a star, or use the
arrow keys and Space. A green match means both chips gave identical
answers on all nine pins for all 156 clocks. Both can reject a board
and still match.

## Listen for the typo

1. Choose **Winner**. Both chips accept the one board the solver found.
2. Choose **Touching**. Two stars have moved. Every row, column and
   region still contains two stars, but one pair touches. Both chips
   send `TWO"NOT TOUCH`. One input to the hint circuit has no driver.
   The demo holds that wire low, which produces the unexpected quote.
3. Choose **Flip one bit**. Proteus now prints a space. Open **Signals**
   to see the first difference at clock 129. Bank B row 353 changed
   from `0x60080822` to `0x60080820` in the simulation.
4. Choose **Restore bit** to run the board again. **Save this run** in
   the signal viewer exports the board, program digest, both full traces
   and any fault to a local JSON file.

On other boards the fault targets the first character of the current
reply. The simulator restores the original word after each trial. While
the control is active, it injects a fresh fault for each board.

## Where the rules come from

The build starts with [sraghup7’s reconstructed gates](https://github.com/sraghup7/jane-street-asic-puzzle-2026/tree/044d28569c84d0957060229a787ca0f71823eddc/build)
for [Jane Street’s puzzle](https://blog.janestreet.com/asic-puzzle-results/).
[The packer](pack.py) prepares a graph of logic gates for one complete
input frame. It also prepares a four-machine program template with
fixed control flow, fixed neighbour checks and space for the reply
bytes, count targets and region map. The template contains no winning
board. Its layout is specific to this puzzle.

[Browser software](discovery.js) tries the same 2,212 inputs as the
[pin experiment](../discovery/probe.py). It then examines the gate
graph behind the win signal. Binary decision diagrams identify count
targets and forbidden pairs. A separate search propagates these
constraints to find the unique solution. The software also finds a
near miss by moving two stars across a rectangle. It asks the circuit
for sample replies, fills the program template and verifies the result
against the SHA-256 digest of the [427-row image](../discovery/results.json).

[The simulator](sim.js) loads the program through the normal pins of
the [WebAssembly Proteus model](../../trading-floor/dist/engine.mjs)
and checks both memory banks. The host link stays idle while Proteus
judges the board. A simulated shift register presents its output. The
reference and Proteus each compute their own trace. The animation
slows down selected steps, including program loading. Changes to the
board start fresh simulations and hide the old result while waiting.

The unrolled reference assumes known framing and the low setting of
the floating input. The modeled 60 MHz core gets 600 clocks per puzzle
edge at 100 kHz, one thousandth of the published example rate. The
[separate symbolic verification](../discovery/) covers the recovered
model before compilation. The browser checks individual runs. These
experiments make no claims about physical hardware.

## Rebuild and test

Run from the repository root. The default check needs Python and
Node 22 or newer. The full check uses the OSS CAD Suite. The packer
reuses the trading floor’s chip model and embeds the Geist font with
its license.

```sh
python3 -B -m examples.starbattle.demo.verify
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.demo.pack --fetch
python3 -B -m examples.starbattle.demo.verify --fetch
```

Replace `--fetch` with `--reference-dir DIR` to use local copies of
[the pinned files](../sources.py). To reuse verified programs, pass
`--programs DIR` from a previous discovery run to the packer.

The full check compares the actual bundled worker with Icarus and
Verilator on 12 boards, including both published examples. All 1,872
edges matched in each comparison. Verilator also matched 780 edges
with five damaged programs. Each of the five browser repairs restored
the original trace. The [1,113-board comparison](../discovery/) is
a separate run of the recovered image.

With Playwright and Chromium available, the optional browser test
runs with networking disabled. It exercises the six chapters, seven
viewport widths, fast edits, keyboard controls, errors and repairs,
and exported traces. Set `CHROME_CHANNEL=chrome` to use installed
Chrome. The recorder also needs FFmpeg with libx264 and a new output
path. It captures a 50-second silent 1080p cut with on-screen text.
The [one-minute 3D edition](../film/) adds narration, synchronized
subtitles and an interactive view of the two circuits.

```sh
node examples/starbattle/demo/check_ui.cjs
node examples/starbattle/demo/record.cjs /tmp/Proteus-Star-Battle.mp4
```
