# Proteus · Learn it, become it

[![Simulation and regressions](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/test.yaml?query=branch%3Amain)
[![GDS, precheck and routed simulation](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml/badge.svg?branch=main)](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)

**Would the controller notice if you swapped its peripheral?**

Proteus is a programmable protocol emulator for [Jane Street’s ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
A host learns from pin traffic and compiles the behavior into a state table.
Load that table and the chip answers on its own. In simulation the same
60 MHz design can replace a locked SPI peripheral or a trading venue with
secret rules.

[Competition write-up](WRITEUP.md) · [Architecture](docs/architecture.md) · [Write a protocol](docs/programming.md) · [Verification](WRITEUP.md#4-verification)

**Try it without a toolchain.** Open the [Mystery Exchange replay](docs/replays/mystery-exchange.html)
or the [blind SPI replay](docs/replays/blind-swap.html) in a browser. On GitHub,
download the HTML first. Both files include the recorded public runs and work
offline. [Reproduce the captures](docs/replays/) to check the underlying RTL.

## Learn an exchange. Move a cancel by one clock.

![Measured second race on order 1. A tie cancels 60 shares, leaving 40 bought. A cancel one clock later lets another 40 execute, leaving 80 bought.](docs/img/one-clock.svg)

Start with a 100-share buy. The first 40 shares fill. At the next match,
the venue gives a simultaneous cancel priority. Delay that cancel by **16.67 ns**
and a second 40 shares fill. Now the venue retransmits the last execution.
Can your client tell the two identical quantities apart?

From the repository root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) installed, run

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

## Let someone else choose the peripheral

With the same simulator environment, try the public card first.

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
| Follow a design decision | [Three candidate machines](bakeoff/) · [RTL](src/) · [Engineering log](notes/ai-usage.md) |
| Reproduce an experiment | [Flash and I²C replacements](learn/) · [One-row exchange rule change](examples/adversarial_exchange/) · [Qubx order gate](examples/qubx_risk_gate/) |
| Check the evidence | [Test guide](test/) · [Recorded results](docs/verification.json) · [Tang Nano 9K and Pico 2](fpga/tang_nano_9k/WIRING.md) |

**Hardware status.** Proteus targets 8×4 Tiny Tapeout tiles in IHP 130 nm CMOS5L.
The current revision passed 130/130 pin tests on each of Icarus, Verilator
and a mapped pre-layout netlist. The cycle model and RTL agreed for 3,054,352
clocks. The tests caught all 23 planted RTL faults.

An [earlier revision](WRITEUP.md#4-verification) passed layout, precheck
and routed simulation at 60 MHz with 28.8% effective utilization within
the allocation. The [GDS workflow on main](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)
reports timing, precheck and routed pin tests for each revision. Physical
FPGA and silicon tests are pending.

[Apache 2.0](LICENSE) · `tt_um_mikekovetsky_proteus`
