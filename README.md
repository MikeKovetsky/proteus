# Proteus · A programmable protocol emulator

[![Simulation and regressions](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml?query=branch%3Amain)
[![GDS, precheck and routed simulation](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)

A machine depends on a chip that nobody makes any more. You have one working
sample and no manual. Can a programmable chip take its place, and **how would
you know the copy is right before you pull out the original?**

**[Watch the swap · 60 seconds](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)** ·
[Flip one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try) ·
[Look inside the chip in 3D](https://proteus-trading-floor.mkovetsky.chatgpt.site/chip) ·
[Read the write-up](WRITEUP.md)

[![The Stand-In. A gold original chip and a blue Proteus replacement.](examples/trading-floor/dist/stand-in.jpg)](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)

Proteus is our entry for [Jane Street’s protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
One chip does three jobs in turn.

1. **Ask.** Host software uses Proteus to question the device through its
   pins, then writes a program that should behave the same.
2. **Work beside it.** The original keeps its job. Proteus runs the copy next
   to it on a spare pin, compares the two and catches the first wrong answer.
   The host corrects the program from that conversation.
3. **Swap.** The original comes out. The controller keeps its code and its
   clock, and Proteus answers alone.

## Why the second step matters

Some behavior stays hidden through thousands of questions. We drew 160 devices from
the hash of a commit, so we could not pick easy ones. In 32 of them a page stays
locked until the controller sends the right sequence, and nothing shows
progress on the way.

| Devices | Exact copies after asking | After working beside |
|---|---:|---:|
| 128 with nothing fully hidden | 127 | 127 |
| 32 with a hidden sequence | 0 | **32** |

The software refused one device. Two correct copies left no room for the
comparison, so they were never checked beside the original.

Watch one SPI and one I²C copy get caught and corrected. It takes a few
minutes.

```sh
source ~/oss-cad-suite/environment
LEARN_JOBS=2 python3 -m learn shadow
```

The limit is just as important. Our simulated controller did open the locked
page. If a real one never does, the copy stays wrong and nothing is flagged.
[How it works, the full results and what they cannot show](WRITEUP.md#2-how-do-we-know-the-copy-is-right).

## The swap

In the film, three commands unlock a message you can read once. The software
learned that from the pins and loaded a 109-row program. With the original
gone and the learner stopped, **every bit the controller sampled matched
across 3,606 transactions** at 6 MHz. Change one bit in the replacement’s
memory and the controller catches it on transaction five.

```sh
export LEARN_JOBS=2
work=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/film/card.json --exhaustive --out "$work/run"
python3 examples/blind_swap/film/check_release.py --run "$work/run"
```

Open the printed `replay.html` to step through the pins. The checker compares
your run with the recording behind the [film](examples/blind_swap/film/). The
same program gave the same answers on the [gates of the routed layout](examples/blind_swap/film/#replay-the-film-on-ihp-gates).
For a fresh random secret, run `python3 -m learn.challenge`.
The [blind swap guide](examples/blind_swap/) explains the sealed receipt.

## Protocols it was not designed for

We locked three fresh AI agents in a sandbox with the documentation, the
compiler and a task sheet. One wrote CAN, one JTAG and one SWD. Hidden tests
judged each program once.

| | On the chip | With the host's help |
|---|---:|---:|
| Scenarios passed on the only scored run | **7 of 7** | 2 of 2 |

The [rules were published first](notes/sealed-test.md). The same runs match on
the RTL and on the gates of the routed layout. The agents knew these protocols
and had never seen the chip. [Programs, tests and limits](test/sealed/).

## What else it can be programmed to do

* **[SpanRail](examples/spanrail/).** An isolated AI session invented a
  conveyor protocol and sealed its tests. A hand-written program with a
  synchronous host passed 73 of 73 hidden traces on the first run.
* **[Mystery Exchange](examples/mystery_exchange/).** The same learner
  recovers the rules of a small trading venue. A cancel that arrives one
  60 MHz clock later changes the purchase from 40 to 80 shares, and the
  replacement matched all 12,890 event bytes.
* **[Program library](bakeoff/cand_table/programs/).** The protocols we chose
  the design on: UART, SPI, I²C, 1-Wire, PS/2, WS2812B, low-speed USB and
  10BASE-T.

## Why it fits

Two 512×32 SRAMs deliver **one 64-bit row per clock**. A row can drive pins,
shift data, step a CRC and choose the next row together. One four-way branch
distinguishes neither input, either input or both on the same clock. A shared
16-rule masked classifier dispatches a byte in one clock. The compiler spends
table space to keep these decisions predictable.

Four machines can share the chip and take turns. That is how the copy, the
comparison and the recorder run side by side with no extra hardware. The
Ethernet receiver uses both clock edges for 8.33 ns sampling at 60 MHz.

| Explore | Start here |
|---|---|
| Program the chip | [Worked UART](docs/programming.md) · [ISA and assembler](docs/isa.md) · [Pins, loader and trace](docs/info.md) |
| Follow a design decision | [Three candidate machines](bakeoff/) · [RTL](src/) · [Engineering log](notes/ai-usage.md) · [Submission roadmap](ROADMAP.md) |
| Learn and replace a device | [Learner, shadow mode and swap](learn/) · [Blind SPI swap](examples/blind_swap/) |
| Side projects | [Browser race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race) · [Browser learner](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn) · [One-row rule change](examples/adversarial_exchange/) · [Order gate](examples/qubx_risk_gate/) · [Star Battle](examples/starbattle/demo/) · [Minecraft](examples/minecraft/) |
| Check the evidence | [Test guide](test/) · [Recorded results](docs/verification.json) · [Tang Nano 9K and Pico 2](fpga/tang_nano_9k/WIRING.md) |

**Hardware status.** Proteus targets 8×4 Tiny Tapeout tiles in IHP 130 nm CMOS5L.
The current revision passed 130/130 pin tests on each of Icarus, Verilator
and a mapped pre-layout netlist. The cycle model and RTL agreed for 3,054,352
clocks. The tests caught all 23 planted RTL faults.

[Revision `8f57404`](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721)
passed 60 MHz layout checks, precheck and 130/130 routed tests, and the
chip's circuit has not changed since. The [write-up](WRITEUP.md#routed-checks-on-the-revised-core)
explains the warnings that remain. **No result here comes from a board or
from silicon.**

[Apache 2.0](LICENSE) · `tt_um_mikekovetsky_proteus`
