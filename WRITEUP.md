# Proteus · What would convince you the replacement works?

*Mike Kovetsky · [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) · Tiny Tapeout IHP 130 nm CMOS5L · 8×4 tiles*

A machine depends on a chip that nobody makes any more. You have one working
sample and no manual. A programmable chip could take its place. **How would
you know the copy is right before you pull out the original?**

Proteus works through that in three steps.

1. **Ask.** Host software uses Proteus to question the device through its
   pins. From the answers it writes a program that should behave the same.
2. **Work beside it.** The original keeps its job. Proteus runs the copy
   next to it, sends the copy's answers to a spare pin and compares them
   with the real ones bit by bit. When they differ, the host gets the
   conversation that led there, corrects the program and tries again.
3. **Swap.** The original comes out. The controller keeps its code and its
   clock, and Proteus answers alone.

Asking cannot find everything. We drew 160 simulated devices at random. In
32 of them a page stays locked until the controller sends the right sequence,
and nothing on the way shows progress. Here is how many copies matched their
device in every state it can reach.

| Devices | After asking | After working beside |
|---|---:|---:|
| 128 with nothing fully hidden | 127 | 127 |
| 32 with a hidden sequence | 0 | **32** |

The software refused to copy one device. Two correct copies left no room in
the chip for the comparison, so they were never checked beside the original.

**It also runs protocols we never planned for.** Three fresh AI agents, locked
in with only the documentation, wrote CAN, JTAG and SWD. All nine programs
passed hidden tests on the only scored run. [Section 5](#5-what-else-can-it-be-programmed-to-do)
has the rules and the limits.

[Section 2](#2-how-do-we-know-the-copy-is-right) explains the test beside the
original and what it cannot show. [Watch the one-minute swap](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)
to see step 3, then [change one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try)
of the program and see the controller notice.

Everything here is simulation of the chip's RTL or its gates. Nothing has
run on a board or on silicon.

## What is new, and what we built on

**New, as far as we could find.** One small chip, with learning software on
its host, questions a device, runs
the learned copy against the original on the same clock edges, and then
takes its place. It flags a wrong answer by itself, in the transaction where
it happens, and sends the host the conversation that led there. The copy and
its monitors are ordinary programs sharing the same 512 rows. The circuit
has no block for this and did not change. On December 21, 2026 we searched
for papers and read the front pages of the public competition entries we
could find, and saw no chip that does this. That search was limited.

**The ideas we built on.**

* Learning a state machine by asking questions comes from [Dana Angluin's L\*](https://doi.org/10.1016/0890-5401%2887%2990052-6)
  (1987). We use the classification tree of Kearns and Vazirani, the
  counterexample search of Rivest and Schapire, and the Wp-method of
  Fujiwara and others to choose the final tests.
* Matthias Görgens proposed this kind of learning for a chip in this
  competition [before we built it](https://github.com/matthiasgoergens/protocol-emulator-notes/blob/master/brainstorm-wild.md)
  (item 18).
* Feeding what a running system does back into its learned model is the
  [never-stop learning](https://ercim-news.ercim.eu/en88/special/never-stop-learning-continuous-validation-of-learned-models-for-evolving-systems-through-monitoring)
  of Bertolino, Calabrò, Merten and Steffen (2012), for networked software.
* Schuts, Hooman and Vaandrager [learned models of an old component and its
  replacement](https://www.mbsd.cs.ru.nl/publications/papers/fvaan/SHV16/SchutsHoomanVaandrager2016.pdf)
  at Philips (2016) and compared the two.
* Other entries also chose state machines over instructions, among them
  [TejasDasa's](https://github.com/TejasDasa/protocol-emulator-asic) and [Ken Pettit's PRISM](https://github.com/kdp1965/ihp-um-janestreet-prism).
  Our power-stripe script is Pettit's, unchanged. The antenna-diode script is
  his with small changes, and the SRAM placement follows
  [his recipe](https://kdp1965.github.io/ihp-um-janestreet-prism/ihp_sram_macro.html).

## 1. Why a state table

A 10 Mbit/s Manchester bit gives a 60 MHz machine six clocks. Half a bit gives
it three. Spending one clock testing the first pin and another testing the
second can also change the answer to a race. We wanted the programmer to
say what to observe together and exactly when to act.

We wrote [three assemblers and cycle models](bakeoff/) and gave them the
same fourteen pin-level problems, memory allowance, pad latency and host
budget. The [PIO design](bakeoff/cand_pio/) expresses serial loops compactly.
The [event design](bakeoff/cand_event/) attaches actions to triggers.
We chose the [state table](bakeoff/cand_table/) because simultaneous inputs,
parallel work and the time of the next decision are explicit in its source.
Only this candidate went through ASIC implementation.

Here is the decision in the [single-order venue](examples/adversarial_exchange/venue.fsm).

```text
race:   wait => MATCH & CANCEL: fill | MATCH: fill | CANCEL: cancel
```

Both inputs select a slot in a four-row block. With neither input asserted,
the machine waits. Changing the destination of just the simultaneous slot
can reverse the tie. We checked the compiled images. **Only SRAM row 15
changes.** Both tied runs changed outcome. The other 64 races had identical
pin traces across the two policies.

Two synchronous 512×32 SRAMs supply a 64-bit row every clock. While that row
drives pins, shifts a bit, updates counters or steps a CRC, the next address
goes back to the memories. The compiler aligns and sometimes duplicates rows
to make the branch cheap. A 16-rule masked byte classifier handles wider
dispatches in the same clock budget. One busy machine gets all 60 million
turns per second. Four share the port at 15 million each. A large decision
tree can run out of rows. A fast program can run out of turns. Section 2
uses this sharing to run a copy and its checker together.

The [architecture](docs/architecture.md) explains the feedback path. The
[programming guide](docs/programming.md) works through a complete UART and
shows how to count those turns.

## 2. How do we know the copy is right?

Step 1 is asking. A restricted [learner process](learn/lab/jail.py) sends
questions through the chip and sees only the replies. It groups histories
that behave alike into states, then tries to break its own model until a
budget runs out. The lab keeps the device and its answers out of reach.

The obvious next step is to swap the copy in and see. In a real machine that
is a late way to find a mistake. So first we run both.

The copy is the learned model with one change. It answers on pin P5, which is
wired to nothing. The programs on the chip take turns on its clock. The copy
uses some of the turns and the monitors use the rest.

| Program on the chip | SPI | I²C |
|---|---|---|
| The copy, answering on P5 | 1 of 3 turns | 1 of 2 turns |
| Compare P5 with the device's answer as the clock rises | 1 of 3 | 1 of 2, one machine does both |
| Record the conversation for the host | 1 of 3 | |
| Rows added by the monitors | up to 40 | 83 to 92 |
| Fastest bus it can follow | 2 MHz | 400 kHz, or 100 kHz for a long decision |

Try it on two devices whose secret the questions miss.

```sh
LEARN_JOBS=2 python3 -m learn shadow
```

The first SPI copy has six states. It agrees with the device for 97
transactions. In the next one the controller opens the locked page.

| Controller sends | Device answers | Copy would answer |
|---|---|---|
| `10` | `FF` | `FF` |
| `BA` | `00` | **`FF`** |
| `ED` | `09` | **`FF`** |

The controller got the right answer, because the original gave it. The host
gets the conversation since the device's last reset. It takes the device
aside, asks the same thing again, confirms the difference and learns from
there. The next copy has 38 states. It agrees for 1,000 transactions, and an
exhaustive comparison of every reachable state then finds no difference.

### 160 devices, chosen by a commit hash

We committed the code first. The hash of [that commit](https://github.com/MikeKovetsky/proteus/commit/1bbfed363802cf09d7fc68a01b92e0fe139d3bff)
then seeded 160 devices from ten families, so we could not pick easy ones.
A simulated controller that knows each device's manual used it. Each time it
chose its next action, it had a 2.5% chance of opening the locked page. Over
1,000 transactions it was almost certain to get there. So the run tests
whether a mistake is caught and repaired, not how often real devices hide one.

**Exact** is a strict word here. It means that the replacement program, on
RTL, matched the device in every state it can reach, for every byte and a
reset, at 2.5 MHz SPI or 400 kHz I²C. The checker reads the simulated
device's own state table. Nobody has that for a real chip.

| Family, 16 devices each | Exact after asking | Exact after working beside | Refused |
|---|---:|---:|---:|
| SPI, registers and banks | 16 | 16 | 0 |
| SPI, modes | 16 | 16 | 0 |
| SPI, a key whose progress shows | 16 | 16 | 0 |
| **SPI, a hidden sequence** | 0 | **16** | 0 |
| SPI, opcode ranges | 16 | 16 | 0 |
| I²C, registers | 16 | 16 | 0 |
| I²C, modes | 16 | 16 | 0 |
| I²C, a key whose progress shows | 16 | 16 | 0 |
| **I²C, a hidden sequence** | 0 | **16** | 0 |
| I²C, address and opcode ranges | 15 | 15 | 1 |
| All 160 | 127 | 159 | 1 |

Over those runs:

* 158,422 transactions ran beside a device. Every answer on the bus was the
  device's own, and the chip drove P5 and nothing else.
* 32 copies gave a wrong answer in use. All 32 were flagged in that same
  transaction, the earliest in transaction 4 and the latest in 289.
* No copy was flagged that had made no mistake.
* Two correct copies left no room for their monitors in the 512 rows, so they
  were never checked beside the device.
* One device was refused. It needs a decision that is too slow for 400 kHz,
  so the software wrote no program.

Two [other draws](learn/results/) came first. One, on code that a review then
corrected, also repaired all 32 hidden devices. Of the ordinary 128 it copied
124 and refused 4. The other tested only the questions and copied 123 of 128.
The draw above came after the fixes and happens to have the fewest refusals.
To repeat it:

```sh
LEARN_JOBS=2 python3 -m learn shadow --draw 16 1bbfed363802cf09d7fc68a01b92e0fe139d3bff
```

**On the routed gates.** We recorded every pin of the chip while the first and
the corrected copies of the same two devices worked beside them. Then we [fed
those inputs](test/learn/check_gates.py) to the [netlist from the layout](#routed-checks-on-the-revised-core).
Every output [matched on all 1,101,924 clocks](learn/results/shadow-gates.txt),
including the flag and the answers on P5. This checks what the gates compute, without wire delays.

### What this cannot show

**Quiet is not proof.** The copy is only checked on what the controller
does. If it never opens the locked page, the copy stays wrong and nothing is
flagged. How often it does decides everything.

| Chance of opening the page at each action | Never opened in 1,000 actions |
|---|---:|
| 2.5%, as in our run | under 0.1% |
| 0.5% | 0.7% |
| 0.2% | 14% |
| 0.1% | 37% |

* **We wrote the devices, the controller and the checker.** The learner was
  improved on earlier draws from the same ten families. A device outside them
  may be refused, or copied wrongly in a way only its own traffic would show.
* **Every edge here lands on a clock of the chip.** On a board the controller
  has its own clock. The first physical run has to show that the comparison
  still samples both answers at the right moment.
* **Exact leaves things out.** It does not cover cut-off bytes, or another
  device on the same wires.
* **The device needs a reset on P4** that always returns it to the same
  state. A conversation counts only from the last reset, up to 4,096 bus
  events. A mistake after a longer one is flagged but cannot be replayed.
* **Correcting a copy takes the device out of service,** for 3 to 14 seconds
  of chip time in this run. Questions can also write to it.
* **The host has to keep up while recording.** At 2 MHz the chip sends it two
  bytes every 4 µs. If it falls behind, the chip says so and the recording is
  dropped. The controller never notices.
* **On I²C the original must be the only target,** because nothing on the
  wires says who acknowledged.
* **The replacement is compiled again** from the same model, without the
  monitors, and runs faster. Beside the original, SPI goes up to 2 MHz.
  Alone, the public copy runs at 6 MHz.

## 3. Can the controller tell we swapped its peripheral?

This is the last step on its own. The learner never sees the secret. In the
public runs below we chose it, and anyone can act as referee with a new one.
The referee picks a device and records a salted commitment. We freeze the
recovered model, program and evidence before the secret is revealed.
A reviewer can keep the receipt digest and replay the hardware comparison.

```sh
source ~/oss-cad-suite/environment
LEARN_JOBS=2 python3 -m learn.challenge demo --card examples/blind_swap/example.json --exhaustive
```

The film and the command above use **different cards**. To repeat the
[film run](examples/blind_swap/film/), substitute `examples/blind_swap/film/card.json`.
The host made 3,328 queries and loaded 109 rows. Changing bit zero in bank B,
row 73, changed `J` (`4A` hex) to `K` (`4B`). The exhaustive comparison of
the clean replacement covered 815 reachable pairs and 208,222 transitions
and resets at the chosen timing.

We also [ran the film program on IHP gates](examples/blind_swap/film/#replay-the-film-on-ihp-gates).
The test loads all 901 bytes through the pins and holds the host input
fixed while the controller runs. The freshly mapped circuit and the
routed netlist from `04e6f76` each returned 71,312 correct bits across
3,606 transactions. A second load with the bad bit produced the same
failure on transaction five in both circuits. These are functional
simulations. [Static timing](#routed-checks-on-the-revised-core) uses
extracted wiring delays from that layout.

The [blind swap guide](examples/blind_swap/) has a second public card, whose
message is `PROTEUS!`. On it, two routes led to the same 901 bytes. The fast
profile spent 3,328 queries and assumes that reads visible at reset tell all
persistent modes apart. The general learner spent 64,389 and also handles a
difference that only a later transaction shows. In both runs, removing the
target or flipping one image bit made the controller fail.

A [separate flash experiment](learn/#replace-the-flash) uses another
controller. The 204-row copy matches at 5 MHz and fails at 10 MHz, where it
is too slow. The [timing contract](learn/#reset-and-timing) lists the limits.

## 4. Verification

We compared the core with its cycle model for **3,054,352 clocks**. Then
we deliberately changed the RTL in 23 ways. Every change broke the comparison.
For example, connecting input C to B’s pin changed the SPI target’s output
enable on step 3. A FIFO that mishandled simultaneous push and pop survived
until step 158,511 of a 1-Wire trace. The mutation runner requires both
a mismatch witness and a completed comparison summary. A corrupt input
file or a simulator crash fails the run.

A model and compiler can agree on a mistaken convention. We also check the
complete pins against separate decoders and six tests with third-party UART,
SPI and I²C drivers. The current 130 pin tests pass on both simulators and
the mapped pre-layout netlist. One older I²C test has a conflicting command
definition, explained below.

See the [test guide](test/) for prerequisites, including the IHP cell models
and the optional Qubx environment. The recorded commands assume the repository
root with the OSS CAD Suite active. The SpanRail entry extends the snapshot
by one day on the same RTL. Its commands rerun the public tests and verify
the frozen files. Only the referee ran the sealed batch.

<!-- verification:begin -->
Local snapshot from 2026-12-12 for RTL fingerprint `f384a8842133cbbd`. Tools were OSS CAD Suite 2026-11-16 on macOS arm64. Protocol simulations target 60 MHz unless stated.

| Check | Observed result | Reproduce from the repository root |
|---|---|---|
| RTL pin tests on Icarus and Verilator | 130/130 on each | `make -C test parallel SIM=icarus`<br>`make -C test parallel SIM=verilator` |
| Mapped IHP netlist before layout | 130/130 | `make -C test parallel GATES=yes` |
| Ethernet phase sweep and recovery on Icarus and Verilator | 596/596 on each | `make -C test eth-phase PHASE_SIM=icarus`<br>`make -C test eth-phase` |
| I2C direct and repeated-START reads | 4/4 | `make -C test i2c-commands` |
| Historical v1 gap suite | 4/5, conflicting I2C command | `cd test && make -B COCOTB_TEST_MODULES=known_gaps` |
| Independent UART, SPI and I2C oracles | 6/6 | `cd test/oracle && make -B` |
| Learner, shadow mode and replacement, 2026-12-22 | 116/116, including 16 shadow tests, 56 SPI timing cases and the 27 MHz clock check | `LEARN_JOBS=2 make -C test/learn` |
| [Shadow mode](learn/) on 160 devices seeded from 1bbfed3, 2026-12-21 | 127/160 exact after asking and 159/160 after working beside, 1 refused, 0 wrong. 32/32 mistakes flagged in their transaction over 158,422 transactions. Shadow mode also matched RTL on the routed netlist for 1,101,924 clocks | `LEARN_JOBS=2 python3 -m learn shadow --draw 16 1bbfed363802cf09d7fc68a01b92e0fe139d3bff` |
| Public blind SPI rehearsal | 3,606 transactions, 809 reachable RTL pairs, 206,674 transitions and resets at 6 MHz. Both negative controls detected | `LEARN_JOBS=2 python3 -m learn.challenge demo --card examples/blind_swap/example.json --general --exhaustive` |
| [CAN, JTAG and SWD from the docs alone](test/sealed/), 2026-12-22 | 9/9 sealed scenarios on the only scored run, 7 on the chip and 2 with the host's help. The 28 runs matched RTL for 987,779 clocks and the routed netlist for 1,106,428. 540/540 later rounds of random traffic | `PROTEUS_REPO=. python3 test/sealed/run.py test/sealed/images --json /dev/null`<br>`python3 test/sealed/whole_chip.py`<br>`python3 test/sealed/sweep.py --rounds 60` |
| [SpanRail](examples/spanrail/) with synchronous host, 2026-12-13 | 36/36 public tests covering 99 pin traces over 26,063,779 ticks. [73/73 sealed traces on the first run](examples/spanrail/results/result.json) using the RTL and compiler at `60922cf` | `LEARN_JOBS=2 make -C examples/spanrail test`<br>`python3 -m examples.spanrail.verify` |
| Lockstep and mutation | 324/324 traces, 3,054,352 clocks, 23/23 mutants detected, 1/1 malformed-input regression | `make -C test mutants` |
| Trace buffer | 8/8 including live mask changes | `make -C test trace` |
| Compiler | 73/73 including final input-map checks | `python3 -m bakeoff.cand_table.test_compiler` |
| Classifier through the host pins | 3/3 widths, 768/768 byte comparisons | `LEARN_JOBS=2 python3 -m unittest discover -s test -p 'test_classifier.py'` |
| Golden model | 14/14 benches | `python3 -m bakeoff.run --candidate cand_table --strict` |
| Harness and model self-check | 191/191 and model OK | `python3 -m bakeoff.harness.selftest`<br>`python3 -m bakeoff.cand_table.selfcheck` |
| Flow scripts | 60/60 including the trimmed SRAM outline, layout version, slack, build configuration and replay errors | `python3 -m unittest discover -s test/flow` |
| RTL lint | 0 warnings | `make -C test lint` |
| Reset and synthesis | 2,114 asynchronous reset connections, 2 SRAMs, 9.542 ns estimated decision path before wires | `make -C test/synth generic ihp timing` |
| Tang Nano 9K | 27 MHz target met, 28.12 MHz routed estimate | `make -C fpga/tang_nano_9k bitstream` |
| Pico 2 host mocks | 5/5 | `python3 fpga/tang_nano_9k/test_pico2_host.py` |
| Qubx order gate | 10/10 including 1,024 TX kill offsets, 400 RX kill timings and refill boundaries | `make -C examples/qubx_risk_gate test` |
| Adversarial Exchange | 34/34 including 132 distinct two-chip schedules, four reproduced witnesses and an Icarus oracle with 134 races and six rejects | `make -C examples/adversarial_exchange test demo replay` |
| Offline Qubx 5.9.0 account replay | 5/5 and 132/132 captured sessions matched across 396 events. Use the separate Python environment in the exchange guide after the demo | `make -C examples/adversarial_exchange qubx QUBX_PYTHON=$qubx_env/venv/bin/python` |
| Mystery Exchange | 36/36. Original and replacement matched 12,890 UART events in the public challenge. Four shortest failing histories reproduced | `make -C examples/mystery_exchange test demo replay` |
| Two-order Qubx 5.9.0 replay | 7/7. Correct positions in 1,596 combinations of 399 histories, two delivery orders and two timestamp orders. Status changed on replay in 40 vs 0 histories | `make -C examples/mystery_exchange qubx QUBX_PYTHON=$qubx_env/venv/bin/python` |

**Earlier ASIC layout** at [`2cae77c`](https://github.com/MikeKovetsky/proteus/actions/runs/45129121090). 28.8% effective utilization, +3.5512 ns slow setup and +0.0997 ns fast hold at 60 MHz. Precheck and 130/130 routed functional tests passed. DRC, LVS, antenna, setup, hold, slew and capacitance checks passed. OpenSTA reported 150 maximum-fanout warnings per corner.
<!-- verification:end -->

### Routed checks on the revised core

The [layout of `04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
has the current RTL and uses LibreLane 3.1.0rc1, Tiny Tapeout's current
default. [Tiny Tapeout's precheck](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515/job/157971133886)
and [130/130 routed functional tests](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515/job/157971134024)
passed. The [extracted timing report](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515/job/157945659358)
gave these worst slacks at the 60 MHz target.

| Corner | Setup (ns) | Hold (ns) | Maximum-fanout warnings |
|---|---:|---:|---:|
| Fast | +5.0556 | +0.1007 | 8 |
| Typical | +5.1934 | +0.2756 | 8 |
| Slow | +3.8918 | +0.5900 | 8 |

The report found zero setup, hold, slew, capacitance, routing, LVS or
antenna violations. It reports fanout separately. The same eight drivers
exceed the fanout limit of eight in each corner, with 14 or 16 loads. All
eight carry write-mask bits to the SRAMs, which matter only while a program
loads. The utilization figure above measures placement within the 8×4
allocation at `2cae77c`.

**The report also lists 212 power-grid violations.** They come from stage 21,
which draws the power grid and checks it at once. At that point the supply
pins of the two SRAMs have no stripes over them, because the next stage
[adds those](librelane_plugin_proteus/). The check after routing, stage 59,
finds every VPWR and VGND shape connected and a worst voltage drop of
0.38 mV. DRC, LVS and precheck passed.

**What the newer tool needed.** Its first run on this chip [failed](https://github.com/MikeKovetsky/proteus/actions/runs/49069050052).
The SRAM's outline file claims a band of metal that the SRAM's layout does not
have, so we [cut it out](librelane_plugin_proteus/trim_sram_lef.py), after Ken
Pettit's recipe. That alone still failed hold by 0.24 ns, because the cells sat
too tightly beside the SRAMs for the wires to get through. Lowering the
placement density from 60 to 45 fixed it. The [previous layout](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721)
of the same RTL, on 3.1.0.dev4, had 147 fanout warnings and 16,012 power-grid
violations.

The local [mapped netlist](test/README.md#gate-level-simulation)
uses functional IHP models with zero delay. The reset check follows each
flop’s asynchronous reset to the synchronizer and catches a disconnected
reset. The loader writes the SRAMs before RUNNING. Exhaustive reset
convergence remains open.

The [snapshot](docs/verification.json) drives the table. CI runs
`python3 test/evidence.py --check` to check the RTL fingerprint and rendered
text. Run the listed commands to reproduce the measurements.

### A demanding case for each part of the machine

* **Clock recovery.** The 136-row [10BASE-T receiver](bakeoff/cand_table/programs/eth10_rx.fsm)
  observes both phases of the clock. The [phase sweep](test/test_eth_phase.py)
  sends 60 bytes plus FCS at 17 offsets, five drift values through ±400 ppm
  and seven waveforms with up to ±13.5 ns edge displacement. A separate case
  checks recovery after an idle pulse and missing FCS. TX generates idle link
  pulses. These are digital tests. Ethernet compliance remains untested.
* **Line coding.** The low-speed USB examples implement NRZI, bit stuffing,
  data CRC-16 and ACK, NAK and STALL handshakes. Token CRC-5 is outside their scope.
* **Command compatibility.** At 100 and 400 kHz the I²C command `50 00 01`
  sends address+W and a repeated START. `D0 00 01` requests a direct read.
  One frozen v1 test expects a direct read for the first command, in conflict
  with scenario 7. We kept the failing case and added [paired wire tests](test/test_i2c_commands.py).
* **Reuse.** The [programs](docs/info.md#the-programs) also cover four UART
  rates through 3 Mbaud, SPI controller modes 0–3, mode 0 targets, 1-Wire,
  PS/2 receive and WS2812B transmit.

## 5. What else can it be programmed to do?

**Three protocols from the documentation alone.** The competition suggests
CAN, JTAG and SWD. We had written no program for them, and nothing the
test-takers got mentioned them. One AI agent wrote nine scenarios and hidden
tests. Another planted 154 faults, and fixed the tests until they caught them
all. We [published the rules and
fingerprints](notes/sealed-test.md), then started three fresh agents in a
sandbox. Each had the docs, the compiler, the cycle model and the task sheet.
The web, this repository and the tests were closed to them.

| Protocol | What the programs do | Rows used | Passed |
|---|---|---|---|
| CAN, 500 kbit/s | Send and receive frames with bit stuffing, CRC-15 and ACK | 59 and 52 | 2 of 2 |
| JTAG, 1 MHz | Read the identity register. Load any instruction and shift up to 64 bits | 26 and 55 | 2 of 2 |
| SWD, 1 MHz | Connect and identify, read and write registers, check parity | 55, 43 and 45 | 3 of 3 |
| The same with the host preparing the CRC or parity | One CAN sender, one SWD writer | 30 and 44 | 2 of 2 |

Each image was judged once. The same runs then matched the RTL on 987,779
clocks and the routed gates on 1,106,428. After the score, 1,800 more runs
with random traffic passed the same checks.

The agents took 7 to 10 minutes each. They are the same kind of model that
built the chip, and they knew these protocols beforehand. So the test shows
that the documentation is enough to program a new chip, and not that a person
would find it easy. The task sheet leaves out arbitration, error frames and
retries. [The programs, the tests and what went wrong](test/sealed/) are in
the repository.

**A conveyor we did not design.** An isolated GPT-6.3 Astra session chose a
peripheral and froze its grader before the implementation team saw the
specification. It chose [SpanRail](examples/spanrail/), which gates a camera
and light over two queues of conveyor spans. A belt step on the exact tick
of an append sees the old queue. A step one tick later can start the new span.

Our hand-written 403-row program and a synchronous host passed
[73 of 73 hidden traces on the first run](examples/spanrail/results/result.json).
The [frozen candidate](examples/spanrail/results/candidate.json) uses the
same RTL and compiler. The host does real work here. It orders the events
and manages the queues, while Proteus samples the bus, checks parity and
timeouts, and drives every output. The simulation gave the host one decision
every 60 MHz clock, which a physical host still has to show.

**An exchange, where one clock decides.** A buy can fill just as its cancel
arrives. In the [Mystery Exchange](examples/mystery_exchange/) the same
learner recovered two fill schedules and six tie rules from serial replies.
The 261-row replacement matched the original venue on 12,890 event bytes.
Moving a cancel by one 60 MHz clock changes the purchase from 40 to 80
shares, and the replacement reproduces that. The example's guide has the
method, the client faults it finds and the limits.

**The protocols we did design around.** We chose the architecture on UART,
SPI, I²C, 1-Wire, PS/2, WS2812B, low-speed USB and 10BASE-T. The
[library](docs/info.md#the-programs) has a program for each. The
[examples folder](examples/) also holds side projects, including a Star
Battle solver and a playable exchange in Minecraft.

### What would make the evidence stronger?

A board. Bring up the [Pico 2 and Tang Nano 9K](fpga/tang_nano_9k/WIRING.md),
measure the timing and repeat both the shadow run and the swap on real pins.
Human review and the competition submission are also open.

## 6. How we used AI

Mike Kovetsky chose the architecture, the learning direction, the scope of
RTL v2, the board and the Qubx integration. Claude Code, Opus, Fable, Gemini
via Antigravity and OpenAI Codex contributed code, tests, reviews and writing.
The [dated engineering log](notes/ai-usage.md) records the work and corrections.
Codex created the film from simulation captures, with a synthetic ElevenLabs
voice. The socket and package movements illustrate the swap. The replies
and recorded pin transitions come from the Verilator test. The separate
SpanRail design and referee sessions were AI sessions under the same local
account. The [public records](examples/spanrail/#how-the-blind-run-was-kept-separate)
document that procedure and its limits.

Claude Code proposed shadow mode when Mike asked what to build next, and
built it. A separate Claude agent then attacked the claim on RTL and
reproduced four faults in the host software, which are fixed and tested.
Claude agents also wrote, reviewed and took the CAN, JTAG and SWD test, each
in a separate session. The one that ran it opened the tests only after the
score.

Agents built the simulator candidates, RTL, compiler, learning lab, protocol
oracles, physical design changes, FPGA port and documentation. Separate
reviewers worked from requirements and diffs. They found permissive tests,
compiler defects and physical design issues. Later reproductions exposed
the UART abort, Ethernet phase, selected SPI reset, trace overflow and
archived benchmark problems. The [pre-submission review](notes/pre-submission-review.md)
led to new pin-timing, order-authorization and verification regressions.
We kept the failed controls, the conflicting
I²C expectation and the revision boundaries visible so a reader can check
the scope of each result.
