# Proteus · A programmable protocol emulator

[![Simulation and regressions](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml?query=branch%3Amain)
[![GDS, precheck and routed simulation](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)

A machine needs a replacement chip. You have one working sample and no manual.
Can you swap in a programmable chip without changing the machine?

**[Watch The Stand-In · 60 seconds](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)** ·
[Flip one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try) ·
[Inspect the pin replay offline](examples/trading-floor/dist/swap-pins.html)

[![The Stand-In. A gold original chip and a blue Proteus replacement.](examples/trading-floor/dist/stand-in.jpg)](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)

In this simulation, three commands unlock a message you can read once.
Software uses Proteus to question the original through its pins. It learns
which commands work, compiles a 109-row program and loads it into the same
Proteus. Then we remove the original and stop the learner.

The controller keeps its code and its 6 MHz clock. **Every bit it sampled
matched across 3,606 transactions.** Change one bit in the replacement’s
memory and the controller catches it on transaction five.

We repeated the test on the [gates from the routed layout](examples/blind_swap/film/#replay-the-film-on-ihp-gates)
at `60922cf`. All 71,312 reply bits matched again. This simulation checks
what the gates compute. The [timing report](WRITEUP.md#routed-checks-on-the-revised-core)
checks the internal paths at 60 MHz with estimated wiring delays.

Proteus is our entry for [Jane Street’s protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
The learner knows the bus and the family of devices. Once loaded, the chip
must answer on its own before the controller samples the next bit.

[Competition write-up](WRITEUP.md) · [Architecture](docs/architecture.md) · [Write a protocol](docs/programming.md) · [Verification](WRITEUP.md#4-verification)

## Reproduce the film

With the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
installed, run from the repository root.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
work=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/film/card.json --exhaustive --out "$work/run"
python3 examples/blind_swap/film/check_release.py --run "$work/run"
```

Open the printed `replay.html`. Try **After unlock**, **Read again** and
**Flip 1 SRAM bit**. The checker compares a fresh RTL run with the recorded
pin traces, program digest and controller transcript used by the
[film](examples/blind_swap/film/). For the linked offline replay, download
the HTML from GitHub before opening it.

## Why hardware matters

A protocol can require two inputs to be sampled together. In our exchange,
a seller can appear on the very clock a cancellation arrives. Read the
pins one after the other and a tie can look like a win for the seller.
One Proteus memory row selects among all four input combinations in the
same clock. Changing a single row reverses the [tie decision](examples/adversarial_exchange/)
while preserving every tested strict arrival order.

### What one clock is worth

![Measured second race on order 1. A tie cancels 60 shares, leaving 40 bought. A cancel one clock later lets another 40 execute, leaving 80 bought.](docs/img/one-clock.svg)

Start with a 100-share buy. The first 40 shares fill. At the next match,
the venue gives a simultaneous cancel priority. Delay that cancel by **16.67 ns**
and a second 40 shares fill. Now the venue retransmits the last execution.
Can your client tell the two identical quantities apart?

[Try the two-order experiment in your browser](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn) or [download the recorded exchange](docs/replays/mystery-exchange.html). To run the full local experiment, use

```sh
source ~/oss-cad-suite/environment
make -C examples/mystery_exchange demo
```

Open the printed `replay.html` offline. Choose **Swap** and press **Tie**.
Then choose **Test** to see the shortest history that breaks each of four
deliberately faulty clients. On the late-cancel path, `24 44 44 72` means
two fills, a replay and a cancellation. The correct position is **80**.
Counting every fill message gives 120. Deduplicating by size gives 40.

The [Mystery Exchange](examples/mystery_exchange/) hides two fill schedules
and six tie rules. The learner sees only replies decoded by a Proteus UART.
It freezes a 16-state model and a 261-row image before the reveal. A second
Proteus drives both race edges. The original venue and its replacement agreed
on **12,890 event bytes**, including 960 state, order and timing combinations
at offsets held out of training. [Replay the captures through Qubx](examples/mystery_exchange/#offline-qubx)
to see why position and order status deserve separate checks.

## Could we support a protocol designed later?

An isolated AI designer chose [SpanRail](examples/spanrail/), a conveyor
controller with five inputs. A belt step on the clock that commits a
new span sees the old queue. Move the step one clock later and the camera
can turn on. The chip has to return the original status as the belt moves.

A hand-written **403-row program plus a synchronous host** passed
[73/73 hidden traces on the first run](examples/spanrail/results/result.json).
The RTL and compiler stayed fixed. The chip handles wire timing, parity,
deadlines and all output pins. The host orders events and maintains the
queues. [Run the pin tests](examples/spanrail/#the-one-tick-test) or
[see why the host is needed](examples/spanrail/#why-the-companion-matters).

## Try a different SPI device

This second card has a different message, key and read command.

```sh
LEARN_JOBS=2 python3 -m learn.challenge demo --card examples/blind_swap/example.json
```

Open the new `replay.html`. Try **Locked**, **After unlock**, **Read again**
and **Flip 1 SRAM bit**. The public SPI device reveals `PROTEUS!` exactly once
after three separate commands. The replacement uses **109 of 512 rows**.
At 6 MHz the unchanged controller saw the same sampled bits across **3,606
transactions** and caught a one-bit error in the replacement.

For a fresh secret, run `LEARN_JOBS=2 python3 -m learn.challenge` or
`make -C examples/mystery_exchange random`. Both challenges let a referee
keep a digest before revealing the answer. Each explores a defined family of
devices. The [blind swap guide](examples/blind_swap/) and [learner guide](learn/)
explain the assumptions, negative controls and limits.

## More experiments

**[Race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race)** puts two
simulated Proteus chips on a trading floor. Try to cancel a single order
as a seller appears. In [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn),
the browser learns a two-order exchange and reloads the blue chip as its
replacement. [Both run locally in WebAssembly](examples/trading-floor/).

**[Star Battle](examples/starbattle/demo/)** uses a reconstruction of
Jane Street’s puzzle circuit. The browser infers the constraints from its
gates and loads a four-machine program. The [offline demo](examples/starbattle/demo/index.html)
runs the puzzle clock at 100 kHz with a modeled adapter.

**Try the [Minecraft trading floor](examples/minecraft/).** In this
single-order experiment one Proteus schedules a match and a cancel.
The other settles the race. Right-click [SRAM row 15](examples/minecraft/screenshots/row-15.png)
to change five bits and reverse a tie. Turn on replay to see three clients
report [100, 0 and 200 shares](examples/minecraft/screenshots/ledger.png)
for the same buy order.
Run `./examples/minecraft/demo.sh engine` to check the Java gate simulator
against two Verilated chips for all 132 races without installing Minecraft.

## Why it fits

Two 512×32 SRAMs deliver **one 64-bit row per clock**. A row can drive pins,
shift data, step a CRC and choose the next row together. One four-way branch
distinguishes neither input, either input or both on the same clock. A shared
16-rule masked classifier dispatches a byte in one clock. The compiler spends
table space to keep these decisions predictable.

The same [program library](bakeoff/cand_table/programs/) includes UART, SPI,
I²C, 1-Wire, PS/2, WS2812B, low-speed USB and 10BASE-T. The Ethernet receiver
uses both clock edges for 8.33 ns sampling resolution at 60 MHz.

| Explore | Start here |
|---|---|
| Program the chip | [Worked UART](docs/programming.md) · [ISA and assembler](docs/isa.md) · [Pins, loader and trace](docs/info.md) |
| Follow a design decision | [Three candidate machines](bakeoff/) · [RTL](src/) · [Engineering log](notes/ai-usage.md) · [Submission roadmap](ROADMAP.md) |
| Reproduce an experiment | [Flash and I²C replacements](learn/) · [One-row exchange rule change](examples/adversarial_exchange/) · [Qubx order gate](examples/qubx_risk_gate/) |
| Check the evidence | [Test guide](test/) · [Recorded results](docs/verification.json) · [Tang Nano 9K and Pico 2](fpga/tang_nano_9k/WIRING.md) |

**Hardware status.** Proteus targets 8×4 Tiny Tapeout tiles in IHP 130 nm CMOS5L.
The current revision passed 130/130 pin tests on each of Icarus, Verilator
and a mapped pre-layout netlist. The cycle model and RTL agreed for 3,054,352
clocks. The tests caught all 23 planted RTL faults.

[Revision `60922cf`](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815)
passed 60 MHz layout checks, precheck and 130/130 routed tests.
The [write-up](WRITEUP.md#4-verification) includes timing and fanout warnings.
Check the [GDS workflow](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)
for the specific revision you are reviewing. FPGA testing on a board and
fabricated silicon remain open.

[Apache 2.0](LICENSE) · `tt_um_mikekovetsky_proteus`
