# Proteus landing page and trading floor

[Open Proteus](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap) and select the chip or
**Die layout** to see the design inside the package. The package, board
and bond wires are illustrations. The zoomable die is a scaled image from
the [routed layout for `8f57404`](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721).
Use the expand button to inspect both SRAM banks. Proteus has yet to be fabricated.

Select **3D** to turn the same layout around, hide its layers and zoom in
to single wires. The viewer also has [its own page](https://proteus-trading-floor.mkovetsky.chatgpt.site/chip).
It draws about 127,000 boxes, so it runs where the full
[layout viewer](https://mikekovetsky.github.io/proteus/) needs more memory
than a phone gives a page. It leaves out vias, fillers, antenna diodes, tie
cells and the insides of the standard cells. To rebuild [its data](dist/chip-data.js),
download the [published layout](https://mikekovetsky.github.io/proteus/tinytapeout.oas),
install `klayout` with pip and run [`chip_boxes.py`](chip_boxes.py) on the file.

The side-by-side table replays one recorded RTL run of [shadow mode](../../learn/).
[`beside_data.py`](beside_data.py) reads both answers from the pins and writes
`dist/beside-data.js`. Run it with `--check` to compare a fresh run with the file.

[Race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race) and
[Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn)
run digital circuits in your browser. Both use simulated orders. The site
root opens the chip overview. The old `/#explore` link still opens the
manual race controls. Select the Proteus logo in either lab to return.

## The Stand-In

[Watch the film and compare the replies](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap).
This separate SPI experiment uses [recorded pin samples](dist/swap-pins.html).
The button switches between a clean capture and a second capture with a
single memory bit changed. See the [reproduction steps](../blind_swap/film/)
for the hardware checks and the 60-second edit.

The hosted site includes the [720p film](https://proteus-trading-floor.mkovetsky.chatgpt.site/stand-in.mp4).
For local playback, save it as `dist/stand-in.mp4`, then open
[`dist/swap.html`](dist/swap.html). Run
`python3 examples/blind_swap/film/check_release.py --media` from the
repository root to verify the file. The transcript, fault comparison and
pin viewer also work offline without the video.

## Race

[Can you cancel in time?](https://proteus-trading-floor.mkovetsky.chatgpt.site/race)
You place a buy order for 100 shares and change your mind as a seller
appears. The orange **Sender** (the racer in the code) sends both signals.
The blue **Exchange** (the venue) acts on whichever arrives first. Both
chips run the same Proteus design with different programs.

Select **Watch the first race**. Each step runs the chips again.

1. Both signals arrive at tick 32. The exchange buys on a tie and reports
   the purchase at tick 36. One tick is one step of the chip clock.
2. Select **Change the tie rule**. Only the rule in memory row 15 changes.
   The same two signals now leave you with zero shares.
3. Select **Cancel 1 tick later**. The seller arrives first, so the
   purchase goes through even with the new rule.
4. Select **Repeat the receipt**. You bought 100 shares once. Three
   programs report 100, 0 and 200 shares. One mistakes receipt #4 for a
   cancellation. Another counts the same purchase twice.

[Try the controls](https://proteus-trading-floor.mkovetsky.chatgpt.site/race#explore)
to choose the rule, move the cancellation up to 16 ticks in either
direction or repeat the exchange’s reply. Changes run immediately.
Select **Watch in slow motion** to replay the race. Hover over, focus or
tap an underlined label for an explanation. If you leave during the tour,
**Resume demo** restores the step and its original settings. After the
last step, **Guided demo** restarts the tour.

**See signals** in the guide and **View trace** in the controls open the
same capture. Each reply has a plain-language explanation. Expand
**How to read the original bytes** to see the four fields. The slider
selects ticks 0 through 64. Tick 0 is when the
exchange becomes ready. Select **Inspect in 3D**, then a column to read
its output at that tick. **Export CSV** saves all 3,941 clocks.

Drag to orbit, scroll or pinch to zoom, and use Shift-drag to pan. The
**Walk** view supports WASD and on-screen controls. The 3D view needs
WebGL 2. A modern browser with WebAssembly and module workers can run
the simulation and inspect traces even without the 3D view.

The [walkthrough notes](first-visit.md) separate first visits to Race
from [project-informed reviews of Learn & Replace](first-visit.md#project-informed-reviews-of-learn--replace).
They include a neutral script for human testing.

## [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn)

What would it take to copy an exchange without seeing its rules? Two
customers each want 100 shares. The exchange chooses how to split each
order into three purchases. It also chooses who wins a tie at each stage.

1. **Probe the exchange.** The covered orange device is a separate exchange
   circuit. The blue Proteus listens to its replies. On the example exchange
   the browser learns 40, 40, 20 for the first order and 30, 50, 20 for
   the second. **New rules** draws fresh partitions and tie choices locally.
2. **Program Proteus.** Host software in the browser builds a table from
   the replies and programs the same blue chip. Open **How it learned**.
   Choose order 1 and **Seller first**. Follow eight bits from the wire
   through the receiver to byte `0x24` in memory row 201.
3. **Disconnect & test.** The browser records the original’s signals
   and discards the original circuit. The blue chip stays in place as
   the new exchange. A second Proteus in the orange socket sends the
   seller and cancel signals. Each of the 96 tests compares four signals
   for 240 ticks, one test per learned rule. **Recording** is the
   original’s saved reply. **Blue chip** is the replacement’s reply.
4. **Flip one bit.** On the opening example the reply changes from
   40 shares to 50. Select **Inspect signals** to see the first difference
   at tick 59, or **Inspect row 201** to find the changed bit. Restore the
   bit and both traces match again. **1 tick early**, **Tie** and
   **1 tick late** set the cancellation relative to the seller. Use
   − and + to move the current setting by one tick. Each change starts
   a fresh trial. Check **Example rules** or **Random rules** above the
   result before comparing runs. With the fault enabled, the bit flips in the reply
   row for that trial only.
   For example, send the cancellation one tick early. The recording
   shows all 100 shares canceled. Flipping the bit makes the copy report
   110 canceled, an impossible quantity for that order.

**Save evidence** exports a local JSON file. After the swap it includes
the probe transcript, six opening captures, state transitions, program
image, row mapping, 96 comparisons and current trial. Pin masks use P0 for
the seller, P1 for cancel, P2 for ready (ARMED) and P7 for the serial reply.

### What is actually learned?

The [original exchange](../mystery_exchange/rtl/venue.sv) is synthesized
separately and configured before learning. Its serial output drives P1
of the blue Proteus running the [UART receiver](../../bakeoff/cand_table/programs/uart_3m.fsm).
The host reads the two nibbles through the external interface.
The [browser learner](dist/discover.mjs) can reset the exchange, send a
sequence of inputs and read its last reply byte. It receives no settings,
source code or internal state.

For each history the learner tries six next inputs. These are the two
orders crossed with cancellations one tick early, tied or one tick late.
For this family, equality of all six replies identifies a state. Exploring
the reachable histories takes 582 reset sequences and 2,310 received bytes.
The four stages of each order give 16 joint states and 96 transitions.
The graph shows seller-first transitions between distinct states. The
table includes all inputs and self-loops. This specialized learner assumes
the family and the input alphabet. The [general learner](../../learn/) handles
cases where longer sequences are needed. The separation is a software
interface within a local simulation. Anyone can inspect the page source.

[The build](synth_learn.py) uses the Mystery Exchange compiler to prepare
a 261-row template. It clears all 96 reply fields and successor addresses.
[The browser](dist/learning.mjs) fills them from the learned table, sends
the resulting image through the simulated four-bit programming port and
checks both SRAM words of every row. The chip now answers autonomously.

After learning, the browser captures the original’s responses from every
reachable state. Of the 96 tests, 64 use timing offsets outside the
learning set and 32 repeat ties. The replacement reaches its starting
states by executing requests, with checkpoints at quiet boundaries.
Another 66 original captures cover both orders at offsets −16 through
+16 after reset. The manual test runs both simulated chips for each
selection. The fault toggles bit 0 in bank B of the selected row during
that run. The corresponding reply bit represents ten shares.

## From the top level to the screen

The [compiler](synth_web.py) reads the same [Yosys export](../minecraft/export.py)
and [three programs](../adversarial_exchange/) as the Fabric demo.
It emits a WebAssembly module with one byte per wire, ordered combinational
logic and separate sample and commit operations on each clock edge.

A [worker](dist/worker.mjs) instantiates two chips with independent state
for each run. The [engine](dist/engine.mjs) clocks both reset sequences,
loads the complete programs through the nibble interface, joins the pins
and sends the schedule and order bytes. P3/P4 determine the outcome.
An 8N1 receiver decodes P7 at 20 clocks per bit and feeds three accounting
rules. The site ships without precomputed answers. Learn & Replace
records its own comparison signals during each run.

The [procedural board](dist/board.mjs) maps each die's 6,311 gates and
2,114 registers to selectable columns. Each of its two 512-word SRAMs
sits at an edge. The layout groups cells for inspection. Physical
placement, propagation delays and analog effects are outside this
two-state model. The chips operate on synthetic orders only.

## Check the landing page

With Node.js, Playwright and a Chromium browser installed, run
`node examples/trading-floor/check_landing.cjs` from the repository root.
Use `CHROME_CHANNEL=chrome` for an installed Google Chrome. The test
intercepts requests locally and checks the cutaway, zoom controls,
missing-film fallback, bit display and routes into both demos at five
screen sizes. For playback and signal checks with the MP4 present, run
`node examples/blind_swap/film/check_player.cjs`.

## Rebuild and verify

The static directory is ready to serve over HTTP or HTTPS. Its local
dependencies include Three.js 0.180.0 and the Geist and Geist Mono
fonts, with their licenses in [dist/lib](dist/lib/). Rebuilding from
RTL also needs the OSS CAD Suite, Make, Python and Node.js (tested on 24).
From the Proteus repository root, run

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
make -C test/synth generic
python3 examples/trading-floor/synth_web.py
python3 examples/trading-floor/synth_learn.py
python3 examples/trading-floor/verify.py
python3 examples/trading-floor/verify_learning.py
```

The [Race test](verify.py) recompiles the circuit, checks every packaged input
and runs the deployed engine code locally in Node. It compares 132 runs
against two independently Verilated chips, covering 520,212 settled pin
masks, all UART streams, the arrival and verdict clocks, 396 positions
and 450 programmed SRAM rows. It checks all four guided lessons and the
timing explanations for every schedule. It also injects a swapped image, a
corrupted stop bit and an invalid schedule. The swapped image must
first diverge at clock +36 on a tie.

The [Learn & Replace test](verify_learning.py) regenerates its inputs and
checks the [deployed modules](check_learn.mjs) on the example exchange,
extreme trade sizes and identical rules for both orders. Across these
three exchanges the browser code matched Icarus on 1,746 queries and
6,930 received bytes. The Verilated Proteus pair independently checked
288 state transitions, 198 manual trials and 198 faulty trials. All
198 repairs restored the clean pin traces in the browser engine.
The same inputs check the displayed timing, quantity, fault location
and repair message. These are digital simulation results for this
exchange family.
