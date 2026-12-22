# Proteus landing page and trading floor

This directory contains the static site that hosts Proteus's interactive
demos, 3D die viewer, and swap film. [Open the landing page](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)
and click the chip or **Die layout** to look inside the package: while the
package, board, and bond wires are illustrations (Proteus has not been
fabricated yet), the zoomable die image comes directly from the [routed
layout for `8f57404`](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721),
and expanding it reveals both SRAM banks.

Switch to **3D** (or open the [standalone 3D
viewer](https://proteus-trading-floor.mkovetsky.chatgpt.site/chip)) to orbit
the same routed layout, hide its layers, and zoom down to individual wires.
By rendering roughly 127,000 simplified boxes (omitting vias, fillers,
antenna diodes, tie cells, and standard-cell internals), it runs on phones
where the full [Tiny Tapeout layout
viewer](https://mikekovetsky.github.io/proteus/) runs out of memory. To
rebuild [dist/chip-data.js](dist/chip-data.js), download
[tinytapeout.oas](https://mikekovetsky.github.io/proteus/tinytapeout.oas),
install `klayout` via pip, and run [`chip_boxes.py`](chip_boxes.py) on it.

The side-by-side comparison table replays a recorded RTL run of [shadow mode](../../learn/).
[`beside_data.py`](beside_data.py) extracts both pin outputs to generate
`dist/beside-data.js`, and running it with `--check` verifies the file
against a fresh run.

Both [Race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race) and
[Learn &
Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn)
simulate digital circuits directly in your browser using synthetic orders.
The site root displays the chip overview (while the older `/#explore` URL
still jumps straight to the manual race controls), and clicking the Proteus
logo in either lab returns home.

## The Stand-In

[Watch the film and compare the replies](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)
for our standalone SPI swap demo backed by [recorded pin samples](dist/swap-pins.html),
where one button toggles between the clean capture and the single-bit SRAM
fault (see [the film reproduction guide](../blind_swap/film/) for hardware
checks and how the 60-second edit is built).

The live site serves the [720p film](https://proteus-trading-floor.mkovetsky.chatgpt.site/stand-in.mp4).
To play it offline, download it to `dist/stand-in.mp4`, open [`dist/swap.html`](dist/swap.html),
and verify it from the repository root with
`python3 examples/blind_swap/film/check_release.py --media`; even without
the video file, the transcript, fault toggle, and pin viewer work offline.

## Race

In [Race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race), you
place a 100-share buy order and try to cancel right as a seller arrives. The
orange **Sender** (the racer in code) drives both signals while the blue
**Exchange** (the venue) acts on whichever arrives first. Both run the same
Proteus chip design with different programs.

Click **Watch the first race** to step through four live re-simulations:

1. Both signals arrive on tick 32 (one tick is one chip clock); under fill
   priority, the exchange buys 100 shares and signals the fill at tick 36.
2. Click **Change the tie rule** to edit only memory row 15 so the exact
   same simultaneous inputs now leave you with zero shares.
3. Click **Cancel 1 tick later** so the seller arrives first and the buy
   fills even under cancel priority.
4. Click **Repeat the receipt** to retransmit confirmation #4 for that
   single 100-share buy, watching three clients report 100, 0 (mistaking
   receipt #4 for a cancel), and 200 (double-counting the resend).

[Open the free controls](https://proteus-trading-floor.mkovetsky.chatgpt.site/race#explore)
to pick either tie rule, shift the cancel by up to 16 ticks either way, or
toggle replay with instant re-simulation. Use **Watch in slow motion** to
replay the trace, hover/focus/tap underlined terms for definitions, and use
**Resume demo** (if you jump out mid-tour) or **Guided demo** (after the
last step) to return to the walkthrough.

Both **See signals** (in the tour) and **View trace** (in the controls) open
the same waveform viewer, translating each reply into plain English with an
expandable **How to read the original bytes** breakdown. Scrub the slider
across ticks 0 through 64 (tick 0 is when the exchange becomes ready), click
**Inspect in 3D** to pick any cell column and read its value at that tick,
or click **Export CSV** to save all 3,941 clocks.

Orbit by dragging, zoom by scrolling or pinching, pan with Shift-drag, or
switch to **Walk** mode (WASD and on-screen controls). While the 3D view
requires WebGL 2, any modern browser with WebAssembly and module workers can
run the simulation and inspect traces without 3D.

See [first-visit.md](first-visit.md) for separate records of first visits to
Race, [project-informed reviews of Learn &
Replace](first-visit.md#project-informed-reviews-of-learn--replace), and a
neutral human-testing script.

## [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn)

This browser lab asks what it takes to clone an unknown two-order exchange
(two 100-share orders, each split into three clips with hidden tie rules)
strictly from its serial replies:

1. **Probe the exchange.** The blue Proteus listens to the covered orange
   exchange circuit. On the default rules the browser learns 40, 40, 20 for
   order 1 and 30, 50, 20 for order 2 (click **New rules** to draw fresh
   random splits and tie priorities locally).
2. **Program Proteus.** Browser host code compiles a state table from those
   replies and loads the same blue chip. Open **How it learned**, pick
   order 1 and **Seller first**, and trace eight serial bits all the way to
   byte `0x24` in memory row 201.
3. **Disconnect & test.** The browser saves the original's reference replies
   and removes the original circuit, leaving the blue chip to answer alone
   while a second Proteus in the orange socket sends seller and cancel
   signals. All 96 tests compare four signals over 240 ticks, one test per
   learned rule, showing **Recording** (original) beside **Blue chip**
   (replacement).
4. **Flip one bit.** On the opening case, flipping one bit changes the
   reported fill from 40 shares to 50; click **Inspect signals** to see the
   first divergence at tick 59 or **Inspect row 201** to pinpoint the bit,
   then restore it to regain a match. **1 tick early**, **Tie**, and **1
   tick late** set the cancellation relative to the seller, and − / + move
   the current setting by one tick; each change starts a fresh trial (check
   whether **Example rules** or **Random rules** is active above the
   result). When the fault toggle is active, it flips a bit only in the
   active trial's reply row. For example, sending cancel one tick early on a
   100-share order makes the damaged copy report 110 shares canceled, an
   impossible quantity.

Clicking **Save evidence** downloads a local JSON bundle. After the swap it
contains the probe transcript, six opening captures, learned transitions,
binary image, row mapping, all 96 comparisons, and the active trial (with
pin masks P0 seller, P1 cancel, P2 ARMED, and P7 serial reply).

### What is actually learned?

Before learning starts, the [original SystemVerilog
exchange](../mystery_exchange/rtl/venue.sv) is synthesized separately and
configured; its serial output feeds P1 of the blue Proteus running the stock
[UART receiver](../../bakeoff/cand_table/programs/uart_3m.fsm), and host
code reads bytes back through the nibble port.
[dist/discover.mjs](dist/discover.mjs) can only reset the exchange, send a
sequence of inputs, and read the last reply byte; it receives no
configuration, source code, or internal state.

From each history, the learner tries all six inputs (two orders × cancel one
tick early, tied, or one tick late). Because those six replies uniquely
identify every state in this venue family, exploring all 16 joint states and
96 transitions takes 582 reset sequences and 2,310 received bytes (the state
graph draws seller-first transitions between distinct states while the table
tracks every input and self-loop). This browser learner is specialized to
the venue family and six-symbol alphabet (use the [general learner](../../learn/)
when longer distinguishing sequences are needed), and its isolation is a
software interface inside a local browser page whose source is inspectable.

[synth_learn.py](synth_learn.py) builds a 261-row template via the Mystery
Exchange compiler with all 96 reply fields and successor addresses zeroed
out. [dist/learning.mjs](dist/learning.mjs) fills them from the discovered
table, loads the image through the simulated four-bit host port, and reads
back both SRAM banks on every row so Proteus can run autonomously.

After learning, the browser records the original across all reachable states
(64 of the 96 tests use offsets outside the learning set, and 32 retest
ties), plus 66 more captures of the original after reset across offsets −16
through +16 for both orders. The replacement reaches its starting states by
executing requests, with checkpoints at quiet boundaries. Each manual trial
runs both simulated chips live; enabling the fault toggles bit 0 in bank B
of the selected reply row (worth ten shares) for that run only.

## From the top level to the screen

[synth_web.py](synth_web.py) reads the same [Yosys netlist export](../minecraft/export.py)
and [three programs](../adversarial_exchange/) used by the Minecraft mod,
emitting a WebAssembly module with one byte per wire, topologically ordered
combinational logic, and separate sample/commit steps per clock edge.

[dist/worker.mjs](dist/worker.mjs) spins up two independent chip instances
per run while [dist/engine.mjs](dist/engine.mjs) drives reset, nibble
loading, pin wiring, and host commands, decoding P3/P4 verdicts and 8N1
serial bytes on P7 (20 clocks per bit) into three accounting rules. No
answers are precomputed; Learn & Replace records its own comparison traces
live on each run.

[dist/board.mjs](dist/board.mjs) renders each die's 6,311 gates and 2,114
registers as selectable columns flanked by two 512-word SRAM banks. That
layout organizes cells for inspection; physical placement, wire delays, and
analog behavior sit outside this two-state model, and all orders are
synthetic.

## Check the landing page

With Node.js, Playwright, and Chromium installed (set `CHROME_CHANNEL=chrome`
for installed Chrome), run `node examples/trading-floor/check_landing.cjs`
from the repository root to check the cutaway, zoom controls, missing-film
fallback, bit display, and routes into both labs across five viewport widths
with local request interception. When the MP4 is present, run
`node examples/blind_swap/film/check_player.cjs` for video playback and
signal checks.

## Rebuild and verify

The static directory can be served over any HTTP/HTTPS server, bundling Three.js
0.180.0 and the Geist and Geist Mono fonts (licenses in [dist/lib](dist/lib/)).
Rebuilding from RTL requires the OSS CAD Suite, Make, Python, and Node.js
(tested on 24) from the repository root:

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
make -C test/synth generic
python3 examples/trading-floor/synth_web.py
python3 examples/trading-floor/synth_learn.py
python3 examples/trading-floor/verify.py
python3 examples/trading-floor/verify_learning.py
```

[verify.py](verify.py) recompiles the circuit, checks all packaged inputs,
and runs the deployed Race engine in Node against two independently
Verilated chips across 132 runs, verifying 520,212 settled pin masks, every
UART byte, arrival and verdict clocks, 396 positions, 450 programmed SRAM
rows, all four guided lessons, the timing explanations for every schedule,
and negative controls for a swapped image (diverging first at clock +36 on a
tie), a corrupted stop bit, and an invalid schedule.

[verify_learning.py](verify_learning.py) regenerates inputs and runs
[check_learn.mjs](check_learn.mjs) across the default exchange, extreme clip
sizes, and identical rules for both orders, matching Icarus on 1,746 queries
and 6,930 received bytes, matching the Verilated Proteus pair on 288 state
transitions, 198 manual trials, and 198 fault trials, verifying all 198
browser repairs restore clean pin traces, and checking the UI's displayed
timing, quantities, fault locations, and repair text. All results are
digital simulations for this exchange family.
