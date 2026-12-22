# Proteus · Project guide for agents

Read [CLAUDE.md](CLAUDE.md) first. Its [current checklist](CLAUDE.md#local-recheck-on-2026-12-12)
separates today’s evidence from the dated development record. The
[operating rules](#agent-operating-rules) below apply throughout this repository.

## What makes the project distinctive

Proteus (`tt_um_mikekovetsky_proteus`) is an 8×4-tile IHP 130 nm entry for
[Jane Street’s Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
The host infers behavior from digital transactions and writes a state
table. The chip first runs that copy beside the original and compares every
bit. A mismatch goes back to the learner. Then the copy replaces the
original, and the same controller tests it.

| Demonstration | What to verify | Guide |
|---|---|---|
| Shadow mode | A copy works beside its SPI or I²C original on P5. The chip flags a wrong answer in the transaction where it happens, and the recorded conversation corrects the copy. | [Learner guide](learn/) |
| Blind SPI replacement | A hidden sequence unlocks a one-shot read. The unchanged controller matches 3,606 transactions at 6 MHz and catches a corrupted image. | [Blind swap](examples/blind_swap/) |
| Learned trading venue | A 16-state model compiles to 261 rows. The original and clone agree on 12,890 UART events. Short histories expose four planted accounting faults. | [Mystery Exchange](examples/mystery_exchange/) |
| One-clock race | One SRAM row changes tie priority while strict arrival orders keep identical traces. | [Adversarial Exchange](examples/adversarial_exchange/) |
| Order authorization | The receiver holds an order until a fifth commit byte. Tests sweep 1,024 TX kill offsets, rearm during RX and check commits across refill boundaries. | [Qubx gate](examples/qubx_risk_gate/) |

The [offline captures](docs/replays/) are public simulations. New secrets
exercise new values in a defined family. Both fixtures were built in this
project. A separate designer chose [SpanRail](examples/spanrail/).
Its hand-written program and synchronous host passed 73/73 sealed traces
in RTL simulation. A physical swap remains open.

## Implementation map

* [Architecture](docs/architecture.md) and [core](src/proteus_core.v).
  Two synchronous 512×32 IHP memories deliver one row per clock. Up to four
  machines share 60 million turns per second. The shared datapath operates
  on pins, shifts bits, updates counters and steps a programmable LFSR.
* [ISA](docs/isa.md) and [compiler](bakeoff/cand_table/compiler.py).
  Ordinary decisions use up to two flags. Indexed states use a byte slice or
  a shared 16-rule masked classifier. A fourth input replaces `rx3`.
  `guard_c` lets a selected SPI clone detect reset when SCK stops.
* [Host link](docs/info.md) and [top level](src/project.v).
  The nibble interface loads images and exchanges data. Port 3 exposes a
  32-event recorder with a truncation flag. The alternate input phase gives
  samples 8.33 ns apart at 60 MHz.
* [Learning lab](learn/). Keep the host’s probe interface isolated from
  fixtures and expected answers. The general classification tree and
  faster SPI read-window profile have different assumptions. The 160
  previously generated cases are development data.
* [Program library](bakeoff/cand_table/programs/) and [tutorial](docs/programming.md).
  UART, SPI, I²C, 1-Wire, PS/2, WS2812B, low-speed USB and 10BASE-T use
  the same instruction format. USB covers data CRC-16 and handshakes.
  The Ethernet timing sweep covers specified digital waveforms.

## Which numbers belong to which revision?

The [verification table](WRITEUP.md#4-verification) is generated from
[the snapshot](docs/verification.json). `python3 test/evidence.py --check`
checks the RTL fingerprint and rendering. The [test guide](test/) explains
how to rerun the suites, including the historical I²C conflict.

* The revised core adds selected SPI reset, trace truncation and live mask changes.
  It has 2,114 asynchronous reset connections. Both RTL simulators and the
  mapped pre-layout IHP netlist passed 130 pin tests each.
* [Routed revision 04e6f76](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
  passed precheck and 130 routed functional tests. It reported
  +3.8918 ns slow setup slack, +0.1007 ns fast hold slack and eight
  maximum-fanout warnings per corner at 60 MHz. The 28.8% effective
  utilization figure in the earlier record belongs to `2cae77c`.
* Use the [main-branch GDS run](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)
  for layout, precheck and routed simulation of the commit under review.
  The [FPGA build](fpga/tang_nano_9k/WIRING.md) targets
  27 MHz. No physical FPGA, fabricated chip or live trading account has
  been used for these results.

## Agent Operating Rules

1. **Read `CLAUDE.md` first** for the full requirements checklist, history, and tool setup.
2. **Never read or write `../protoemu-holdout/`**, never edit `judge/`, and never weaken frozen tests.
3. **Environment:** Source `~/oss-cad-suite/environment` before running `verilator`, `iverilog`, `yosys`,
   `sby`, `mcy`, or cocotb tests locally. Keep parallel heavy jobs bounded (`LEARN_JOBS=2`).
4. **Tests are gates:** Never commit with a lower passing test count, always report exact test counts in
   commit messages, and record AI contributions honestly in `notes/ai-usage.md`.
5. **Quick verification commands:**
   ```bash
   source ~/oss-cad-suite/environment
   make -C test lint
   make -C test/synth generic ihp timing
   python3 -m bakeoff.cand_table.test_compiler
   python3 -m bakeoff.run --candidate cand_table --strict
   python3 -m unittest discover -s test/flow
   make -C test mutants
   make -C test parallel SIM=verilator   # all 130 RTL pin tests in ~17s
   make -C test parallel                 # all 130 RTL pin tests on Icarus across 4 cores
   make -C test/oracle -B
   LEARN_JOBS=2 make -C test/learn
   ```
