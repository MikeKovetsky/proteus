# Proteus · A programmable protocol emulator

[![Simulation and regressions](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml?query=branch%3Amain)
[![GDS, precheck and routed simulation](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)

Suppose a machine depends on a digital chip that nobody manufactures anymore,
and you have one working sample with no manual. A programmable chip could
take its place, but **how would you know the copy behaves the same before you
pull out the original?**

**[Watch the swap · 60 seconds](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)** ·
[Flip one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try) ·
[Look inside the chip in 3D](https://proteus-trading-floor.mkovetsky.chatgpt.site/chip) ·
[Read the write-up](WRITEUP.md)

[![The Stand-In. A gold original chip and a blue Proteus replacement.](examples/trading-floor/dist/stand-in.jpg)](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)

Proteus is our entry in [Jane Street’s protocol emulator ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
One programmable chip handles all three stages of replacing an unknown
device:

1. **Ask.** Software on a host computer uses Proteus to probe the device
   through its pins, observes how it replies, and compiles a program that
   should behave the same way.
2. **Work beside it.** The original chip stays in service while Proteus runs
   the learned copy alongside it on an unconnected spare pin, comparing
   their outputs bit by bit. The moment they disagree, Proteus captures the
   conversation and sends it to the host so the program can be corrected.
3. **Swap.** Once the copy matches, the original comes out and Proteus
   answers alone, while the controller keeps running its existing code at
   its existing clock speed.

## Why the second step matters

Offline questioning can miss hidden behavior, even after thousands of
queries. To test that, we generated 160 simulated devices from the hash of a
commit so we could not cherry-pick easy cases. In 32 of those devices, a
page stays locked until the controller sends the right hidden sequence, with
no hint of progress along the way.

| Devices | Exact copies after asking | After working beside |
|---|---:|---:|
| 128 with nothing fully hidden | 127 | 127 |
| 32 with a hidden sequence | 0 | **32** |

The software refused to copy one device because it could not meet the bus
timing, and two exact copies left no room in the chip's table for the
comparison monitors, so they were never checked beside the original.

You can run a short simulation to watch one SPI copy and one I²C copy get
caught and corrected in a few minutes:

```sh
source ~/oss-cad-suite/environment
LEARN_JOBS=2 python3 -m learn shadow
```

The main limitation is just as important as the result: our simulated
controller actually unlocked the hidden page during the run. If a real
controller never triggers a hidden mode, the copy stays wrong and nothing is
flagged. Read [how it works, the full results, and what they cannot show](WRITEUP.md#2-how-do-we-know-the-copy-is-right).

## The swap

In the short film, three SPI commands unlock a message that can only be read
once. Our host software learned that behavior from the pins and compiled a
109-row program. With the original removed and the learner stopped, **every
bit the controller sampled matched across 3,606 transactions** at 6 MHz;
flipping a single bit in the replacement's memory caused the controller to
catch the error on transaction five.

```sh
export LEARN_JOBS=2
work=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/film/card.json --exhaustive --out "$work/run"
python3 examples/blind_swap/film/check_release.py --run "$work/run"
```

Open the printed `replay.html` to step through the pin waveforms. The
checker compares your run against the recording behind the [film](examples/blind_swap/film/),
and the same compiled program produced identical answers on the [gates of
the routed layout](examples/blind_swap/film/#replay-the-film-on-ihp-gates).
To test a fresh random secret instead, run `python3 -m learn.challenge`; the
[blind swap guide](examples/blind_swap/) explains the sealed receipt format.

## Protocols it was not designed for

To test whether Proteus can handle protocols we never planned for, we locked
three fresh AI agents in a sandbox with the documentation, the compiler, a
model of the chip, and a task sheet. One implemented CAN, one implemented
JTAG, and one implemented SWD, and hidden tests scored each program once.

| | On the chip | With the host's help |
|---|---:|---:|
| Scenarios passed on the only scored run | **7 of 7** | 2 of 2 |

The [rules were published before the run](notes/sealed-test.md), and the same
test runs match on both RTL and the routed gate netlist. The agents already
knew these protocols, but had never seen Proteus. See the [programs, tests,
and limits](test/sealed/).

## What else it can be programmed to do

* **[SpanRail](examples/spanrail/).** An isolated AI session invented a
  conveyor-control protocol and sealed its tests before we saw the spec. A
  hand-written Proteus program with a synchronous host passed 73 of 73
  hidden traces on the first run.
* **[Mystery Exchange](examples/mystery_exchange/).** The same learner
  recovers the matching rules of a small simulated trading venue. Shifting a
  cancel by a single 60 MHz clock changes the filled order from 40 to 80
  shares, and the learned replacement matched all 12,890 event bytes.
* **[Program library](bakeoff/cand_table/programs/).** Working programs for
  the eight protocols used to choose the architecture: UART, SPI, I²C,
  1-Wire, PS/2, WS2812B, low-speed USB, and 10BASE-T.

## Why it fits

Two 512×32 static RAM blocks (SRAMs) act as a lookup table that delivers
**one 64-bit row per clock**. In a single cycle, one row can drive output
pins, shift data, step a CRC, and select the next row. A four-way branch
distinguishes neither input, either input, or both inputs on the same clock
cycle, while a shared 16-rule masked classifier dispatches on a full byte in
one clock. The compiler trades table space for predictable, single-cycle
decisions.

Up to four state machines can share the chip by taking turns on the clock,
which is how the learned copy, its comparator, and the conversation recorder
run side by side without any extra hardware. For fast serial links like
Ethernet, the receiver samples on both clock edges to get 8.33 ns
resolution at 60 MHz.

| Explore | Start here |
|---|---|
| Program the chip | [Worked UART](docs/programming.md) · [ISA and assembler](docs/isa.md) · [Pins, loader and trace](docs/info.md) |
| Follow a design decision | [Three candidate machines](bakeoff/) · [RTL](src/) · [Engineering log](notes/ai-usage.md) · [Submission roadmap](ROADMAP.md) |
| Learn and replace a device | [Learner, shadow mode and swap](learn/) · [Blind SPI swap](examples/blind_swap/) |
| Side projects | [Browser race](https://proteus-trading-floor.mkovetsky.chatgpt.site/race) · [Browser learner](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn) · [One-row rule change](examples/adversarial_exchange/) · [Order gate](examples/qubx_risk_gate/) · [Star Battle](examples/starbattle/demo/) · [Minecraft](examples/minecraft/) |
| Check the evidence | [Test guide](test/) · [Recorded results](docs/verification.json) · [Tang Nano 9K and Pico 2](fpga/tang_nano_9k/WIRING.md) |

**Hardware status.** Proteus targets 8×4 Tiny Tapeout tiles in IHP 130 nm
CMOS5L. The current revision passed 130/130 pin tests on Icarus, on
Verilator, and on a mapped pre-layout netlist. The cycle model and RTL
agreed for 3,054,352 clocks, and the test suite caught all 23 planted RTL
faults.

[Revision `04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
passed 60 MHz place-and-route timing checks, Tiny Tapeout precheck, and
130/130 routed gate-level tests using Tiny Tapeout's current build tool. The
[write-up](WRITEUP.md#routed-checks-on-the-revised-core) explains the
fanout and power-grid warnings that remain. **No result here comes from a
circuit board or from fabricated silicon.**

[Apache 2.0](LICENSE) · `tt_um_mikekovetsky_proteus`
