# Star Battle · Can one chip copy another?

This self-contained browser demo lets you run both the reconstructed Star
Battle puzzle chip and the WebAssembly Proteus replacement side by side
offline. Download and open [index.html](index.html) in a recent browser
(supporting WebAssembly, web workers, gzip decompression, and Web Crypto).
No server or installation is required.

Click **Play demo** for a six-chapter walkthrough (about 40 seconds plus
simulation time, with pause and chapter jump controls), or open **Try a
board** to edit stars directly by tapping squares or using the arrow keys
and Space. A green match confirms both chips agreed on all nine output pins
across all 156 clocks, even when both chips reject the board.

## Listen for the typo

1. Pick **Winner** to watch both chips accept the unique valid solution
   found by the solver.
2. Pick **Touching**, where two stars have shifted so every row, column, and
   region still holds two stars but one pair touches. Both chips output
   `TWO"NOT TOUCH` because the demo holds the hint circuit's undriven wire
   low, producing that quotation mark.
3. Click **Flip one bit** so Proteus outputs a space instead. Open
   **Signals** to locate the first divergence at clock 129, caused by bank
   B, row 353 changing from `0x60080822` to `0x60080820` in the simulation.
4. Click **Restore bit** to rerun cleanly, or use **Save this run** inside
   the signal viewer to export the board, image digest, both full traces,
   and any injected fault as local JSON.

On other boards, the fault targets the first character of the active reply,
restoring the original memory word after each run and re-injecting a fresh
fault on each board while the toggle stays on.

## Where the rules come from

[pack.py](pack.py) starts from [sraghup7's reconstructed gates](https://github.com/sraghup7/jane-street-asic-puzzle-2026/tree/044d28569c84d0957060229a787ca0f71823eddc/build)
for [Jane Street's puzzle](https://blog.janestreet.com/asic-puzzle-results/),
unrolling the logic gates for one complete input frame and assembling a
puzzle-specific four-machine program template with fixed control flow, fixed
neighbor checks, and blank slots for reply bytes, count targets, and region
assignments (and no winning board embedded).

In the browser, [discovery.js](discovery.js) runs the same 2,212 black-box
pin probes as [probe.py](../discovery/probe.py), then inspects the gate
graph feeding the win output, using binary decision diagrams to extract
count targets and forbidden pairs, propagating constraints to locate the
unique winner and a rectangle-swap near miss, querying sample replies,
populating the template, and verifying its SHA-256 against the [427-row
image](../discovery/results.json).

[sim.js](sim.js) then shifts that binary through the normal host pins of the
[WebAssembly Proteus core](../../trading-floor/dist/engine.mjs), verifies
both SRAM banks, leaves the host link idle while judging the board, and
presents outputs via a modeled shift register. Both chips compute their own
traces independently (with animations slowed down for loading and selected
steps, hiding stale results whenever you edit the board).

Note the scope: the unrolled reference assumes known framing and the low
setting of the floating wire, and the 60 MHz Proteus core executes 600
cycles per 100 kHz puzzle edge (one thousandth of the published 100 MHz
rate). The separate symbolic verification in [discovery/](../discovery/)
covers the recovered model before compilation, the browser checks individual
trials, and none of this makes physical hardware claims.

## Rebuild and test

Run from the repository root (Python plus Node 22+ for the default check,
and the OSS CAD Suite for full verification; the packer reuses the trading
floor's WebAssembly core and bundles the Geist font with its license):

```sh
python3 -B -m examples.starbattle.demo.verify
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.demo.pack --fetch
python3 -B -m examples.starbattle.demo.verify --fetch
```

Pass `--reference-dir DIR` instead of `--fetch` to use local copies of the
[pinned source files](../sources.py), or pass `--programs DIR` to the packer
to reuse verified images from an earlier discovery run.

The full verification compares the bundled web worker against both Icarus
and Verilator on 12 boards (including both published examples), matching all
1,872 edges in each simulator; Verilator also matches 780 edges across five
injected faults, and all five browser repairs restore clean traces (the
broader [1,113-board check](../discovery/) runs separately).

With Playwright and Chromium installed (set `CHROME_CHANNEL=chrome` to use
system Chrome), you can run the offline browser UI test across all six
chapters, seven viewport widths, fast edits, keyboard controls, errors,
repairs, and JSON exports, or record a 50-second silent 1080p MP4 with
on-screen text (requiring FFmpeg with libx264 and a fresh output path). For
the narrated version with synchronized captions and interactive 3D circuits,
see the [one-minute 3D edition](../film/):

```sh
node examples/starbattle/demo/check_ui.cjs
node examples/starbattle/demo/record.cjs /tmp/Proteus-Star-Battle.mp4
```
