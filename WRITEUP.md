# Proteus · What would convince you the replacement works?

*Mike Kovetsky · [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) · Tiny Tapeout IHP 130 nm CMOS5L · 8×4 tiles*

Imagine a piece of equipment that depends on a digital chip nobody
manufactures anymore. You have one working sample, no manual, and a
programmable chip that could take its place. **Before you pull out the
original, how would you know the copy is right?**

Proteus approaches that problem in three steps.

1. **Ask.** Software on a host computer uses Proteus to probe the original
   device through its pins, observes the replies, and compiles a program
   intended to behave the same way.
2. **Work beside it.** The original chip stays in service while Proteus runs
   the copy alongside it on the same bus. Proteus drives the copy's answers
   onto an unconnected spare pin and compares them bit by bit against the
   original's real answers. Whenever they disagree, Proteus sends the host
   the bus conversation that led to the mismatch, so the host can update the
   program and try again.
3. **Swap.** Once the copy matches, the original comes out and Proteus
   answers alone, while the controller keeps running its existing code at
   its existing clock speed.

Questioning a chip offline cannot uncover everything. To measure the gap, we
generated 160 simulated devices at random. In 32 of them, a memory page
stays locked until the controller sends a specific hidden sequence, and
nothing along the way hints that you are getting closer. The table below
shows how many learned copies matched their target device in every reachable
state.

| Devices | After asking | After working beside |
|---|---:|---:|
| 128 with nothing fully hidden | 127 | 127 |
| 32 with a hidden sequence | 0 | **32** |

The software refused to copy one device because it could not meet the bus
timing. Two other copies were exact after asking, but they used so much of
the chip's table that no room remained for the comparison monitors, so they
were never checked beside the original.

**Proteus also runs protocols we never designed it around.** We locked three
fresh AI agents in a sandbox with the documentation, the compiler, a model of
the chip, and a task sheet, and asked them to implement CAN, JTAG, and SWD.
All nine programs passed hidden tests on the only scored run; [Section
5](#5-what-else-can-it-be-programmed-to-do) covers the rules and limits of
that test.

[Section 2](#2-how-do-we-know-the-copy-is-right) explains how the side-by-side
check works and what it cannot prove. You can also [watch the one-minute swap](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)
to see step 3 in action, then [change one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try)
of the replacement program to watch the controller catch the fault.

Everything reported here comes from simulations of the chip's
register-transfer-level design (RTL) or its post-layout logic gates. Nothing
has run on a circuit board or on fabricated silicon.

## What is new, and what we built on

**What is new, as far as we could find.** One small programmable chip,
paired with learning software on a host computer, probes an unknown device,
runs the learned copy alongside the original on the same clock edges, and
then replaces it. While running beside the original, the chip detects a
wrong answer on its own during the transaction where it happens and returns
the conversation that led there to the host. Both the copy and its
comparison monitors are ordinary programs sharing the same 512 table rows;
we added no dedicated learning hardware and did not change the circuit for
this workflow. On December 21, 2026 we searched the literature and read the
front pages of the public competition entries we could find, and saw no chip
that does this. That search was limited.

**The ideas we built on.**

* Inferring a state machine by asking structured queries goes back to [Dana Angluin's L\*](https://doi.org/10.1016/0890-5401%2887%2990052-6)
  (1987). Our learner uses the classification tree of Kearns and Vazirani,
  the counterexample search of Rivest and Schapire, and the Wp-method of
  Fujiwara and others to pick conformance tests.
* Matthias Görgens proposed active state-machine learning for a chip in this
  competition [before we built it](https://github.com/matthiasgoergens/protocol-emulator-notes/blob/master/brainstorm-wild.md)
  (item 18).
* Feeding observations from a running system back into a learned model comes
  from the [never-stop learning](https://ercim-news.ercim.eu/en88/special/never-stop-learning-continuous-validation-of-learned-models-for-evolving-systems-through-monitoring)
  approach of Bertolino, Calabrò, Merten, and Steffen (2012), developed for
  networked software.
* Schuts, Hooman, and Vaandrager [learned models of a legacy component and
  its replacement](https://www.mbsd.cs.ru.nl/publications/papers/fvaan/SHV16/SchutsHoomanVaandrager2016.pdf)
  at Philips (2016) and checked whether the two models agreed.
* Other competition entries also chose state machines over conventional
  instruction streams, including [TejasDasa's](https://github.com/TejasDasa/protocol-emulator-asic)
  and [Ken Pettit's PRISM](https://github.com/kdp1965/ihp-um-janestreet-prism).
  We use Pettit's power-stripe script unchanged, his antenna-diode script
  with small edits, and [his recipe](https://kdp1965.github.io/ihp-um-janestreet-prism/ihp_sram_macro.html)
  for placing the SRAM macros.

## 1. Why a state table

Fast serial protocols leave very few clock cycles per bit. At 10 Mbit/s, each
Manchester-encoded Ethernet bit (which has a transition in the middle of the
bit) gives a 60 MHz chip six clocks, and half a bit gives it only three.
Testing inputs one at a time can also distort timing: spending one clock to
check a first pin and the next clock to check a second pin can flip the
outcome of a tie. We wanted a programming model where the author states
explicitly which signals to observe together and on which clock to act.

To pick an architecture, we wrote [three assemblers and cycle-accurate
software models](bakeoff/) and tested all three against the same fourteen
pin-level protocol problems under the same memory budget, pad latency, and
host interface. The [PIO design](bakeoff/cand_pio/) expresses serial bit
loops compactly, while the [event design](bakeoff/cand_event/) binds actions
to signal triggers. We chose the [state table](bakeoff/cand_table/) because
simultaneous inputs, parallel operations, and the exact timing of the next
decision are all explicit in the program text. Only the state-table
candidate was carried through to ASIC layout.

As an example, here is the race decision from our [single-order trading
venue](examples/adversarial_exchange/venue.fsm):

```text
race:   wait => MATCH & CANCEL: fill | MATCH: fill | CANCEL: cancel
```

Those two inputs index directly into a four-row block in memory: if neither
signal is asserted the machine stays in place, while either or both select
their own next state on the same clock. Reversing the tie-breaking rule
requires changing only the destination of the simultaneous slot. When we
compared the compiled images for the two policies, **only SRAM row 15
changed.** Both tied runs flipped their outcome, while the other 64 races
produced identical pin traces under both policies.

In hardware, two synchronous 512×32 static RAM blocks (SRAMs) act as a
single lookup table that delivers one 64-bit row on every clock cycle. While
that row drives output pins, shifts a bit, updates counters, or steps a
cyclic redundancy check (CRC), the next row's address feeds straight back
into the memories. The compiler aligns and sometimes duplicates rows so that
multi-way branches need almost no address math. When a state needs to branch
on a full byte instead of two flags, a shared 16-rule masked byte classifier
matches bit patterns within the same clock budget.

Up to four independent state machines can share this memory port by taking
turns on the clock. One active machine gets all 60 million turns per second,
while four active machines share the port at 15 million turns per second
each. The limits of the architecture are clear: a wide decision tree can run
out of rows, and a fast protocol can run out of turns. Section 2 uses this
time-sharing to run a learned copy alongside the monitors that watch it.

The [architecture guide](docs/architecture.md) details the single-cycle
feedback path, and the [programming guide](docs/programming.md) walks
through a complete UART while showing how to budget turns.

## 2. How do we know the copy is right?

Step 1 uses a sandboxed [learner process](learn/lab/jail.py) that queries the
target device through Proteus and sees only the replies coming back over the
pins. It groups input histories that behave identically into states, builds
a state machine, and then runs tests to try to break its own model until a
query budget runs out. The lab harness isolates the learner from the
simulated device and its internal answers.

Once asking stops, the obvious next step is to swap the copy in and see if
the system works. On a real machine, though, waiting for something to fail
in production is a late way to discover a mistake. Running both chips
together first avoids that risk.

For this side-by-side run (which we call shadow mode), we compile the
learned model with one change: the copy drives its answers onto pin P5,
which is not wired to the bus. Because machines on Proteus take turns on the
clock, the copy uses part of the chip's turn budget and small monitor
programs use the rest to watch the bus, compare that pin against the original's
output, and log the conversation for the host.

| Program on the chip | SPI | I²C |
|---|---|---|
| The copy, answering on P5 | 1 of 3 turns | 1 of 2 turns |
| Compare P5 with the device's answer as the clock rises | 1 of 3 | 1 of 2, one machine does both |
| Record the conversation for the host | 1 of 3 | |
| Rows added by the monitors | up to 40 | 83 to 92 |
| Fastest bus it can follow | 2 MHz | 400 kHz, or 100 kHz for a long decision |

You can watch this catch and repair mistakes on two devices whose hidden
behavior slips past offline questioning:

```sh
LEARN_JOBS=2 python3 -m learn shadow
```

In that run, the initial SPI copy has six states and matches the original for
97 transactions. By then the controller has unlocked the hidden page, and on
the next transaction it reads from it:

| Controller sends | Device answers | Copy would answer |
|---|---|---|
| `10` | `FF` | `FF` |
| `BA` | `00` | **`FF`** |
| `ED` | `09` | **`FF`** |

Because the original chip is still driving the bus, the controller receives
the right bytes and sees no disruption. Meanwhile, Proteus flags the
mismatch and gives the host the conversation recorded since the device's
last reset. The host takes the original aside, replays the same sequence to
confirm the difference, and resumes learning from that counterexample. The
revised copy grows to 38 states, matches across 1,000 live transactions, and
then shows no differences in an exhaustive check of every reachable state.

### 160 devices, chosen by a commit hash

To keep ourselves from picking easy examples, we committed the code first
and used the hash of [that commit](https://github.com/MikeKovetsky/proteus/commit/1bbfed363802cf09d7fc68a01b92e0fe139d3bff)
to seed 160 simulated devices across ten families. A simulated controller
that knows each device's manual then operated it. On every action the
controller had a 2.5% chance of opening the locked page, which made it
almost certain to trigger the hidden behavior within 1,000 transactions.
This experiment therefore tests whether shadow mode catches and repairs a
mistake once the controller exercises it, not how often real devices hide
rare modes.

We use the word **exact** strictly here: the compiled replacement running on
RTL matched the target device in every reachable state, for every possible
input byte and after a reset, at 2.5 MHz SPI or 400 kHz I²C. That check reads
the simulated device's own internal state table, which nobody has for a real
chip.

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

Across those runs:

* 158,422 transactions ran side by side with a target device. Every answer on
  the bus came from the original device, while Proteus drove P5 and nothing
  else.
* 32 copies gave a wrong answer during live traffic, and all 32 were flagged
  in the exact transaction where the mistake occurred (the earliest on
  transaction 4 and the latest on transaction 289).
* No copy was flagged that had made no mistake.
* Two copies were already exact after asking, but they left too few free rows
  out of 512 to fit the comparison monitors, so they were never checked
  beside the device.
* One device was refused outright because it required a decision too slow for
  400 kHz I²C, so the software generated no program.

Two [other draws](learn/results/) came before this one. One ran on code that
a review later corrected; it also repaired all 32 hidden devices, while on
the ordinary 128 it copied 124 and refused 4. The other tested the questions
alone and copied 123 of 128. The draw in the table ran after those fixes and
happens to have the fewest refusals. You can reproduce it with:

```sh
LEARN_JOBS=2 python3 -m learn shadow --draw 16 1bbfed363802cf09d7fc68a01b92e0fe139d3bff
```

**Checking shadow mode on the routed gates.** We recorded every input and
output pin of Proteus while both the initial and repaired copies of the two
demo devices ran beside their originals, then [replayed those pin
inputs](test/learn/check_gates.py) through the [post-layout
netlist](#routed-checks-on-the-revised-core). Every output, including the
mismatch flag and the copy's answers on P5, [matched RTL on all 1,101,924
clocks](learn/results/shadow-gates.txt). This checks what the gates compute,
without modeling wire delays.

### What this cannot show

**Silence is not proof.** Shadow mode only checks behaviors that the
controller actually triggers. If the controller never opens a locked page,
the copy remains wrong and no mismatch is ever raised, so the trigger rate
governs everything:

| Chance of opening the page at each action | Never opened in 1,000 actions |
|---|---:|
| 2.5%, as in our run | under 0.1% |
| 0.5% | 0.7% |
| 0.2% | 14% |
| 0.1% | 37% |

Several other limits apply:

* **We wrote the devices, the controller, and the checker.** We also tuned
  the learner on earlier draws from the same ten device families. A real
  device outside those families might be refused, or copied inaccurately in a
  way that only its own traffic would reveal.
* **All edges in simulation align to the chip's clock.** On a physical board,
  the controller runs on its own clock. The first hardware test will need to
  confirm that the monitor still samples both answers at the right moment
  across asynchronous clock domains.
* **Our "exact" check leaves edge cases out.** It does not test truncated
  bytes or shared buses with another device on the same wires.
* **The device needs a repeatable reset on P4** that always returns it to the
  same starting state. Recorded conversations only go back to the last reset,
  up to 4,096 bus events; a mistake after a longer run is still flagged, but
  the conversation cannot be replayed to the learner.
* **Repairing a copy takes the device out of service** for 3 to 14 seconds of
  simulated chip time in these runs, and the follow-up queries can write to
  the device.
* **The host must keep up with the trace stream.** At 2 MHz SPI, Proteus
  sends two bytes every 4 µs. If the host falls behind, Proteus flags an
  overflow and drops the recording, while the controller sees no disruption.
* **On I²C, the original must be the only target on the bus,** because the
  wires themselves do not identify which device drove an acknowledgment bit.
* **The final replacement is recompiled without the monitors** from the same
  learned model, which lets it run faster. Beside the original, SPI tops out
  at 2 MHz; running alone, the public copy runs at 6 MHz.

## 3. Can the controller tell we swapped its peripheral?

This section tests the final swap on its own, in a setup where the learner never
sees the target's secret. In the public runs below we chose the secret
ourselves, though anyone can act as a referee and supply a new one. The
referee picks a device and records a salted cryptographic commitment to it
ahead of time; we then freeze the learned model, compiled program, and
verification logs before the secret is revealed, so a reviewer can check the
receipt digest and replay the hardware comparison independently.

```sh
source ~/oss-cad-suite/environment
LEARN_JOBS=2 python3 -m learn.challenge demo --card examples/blind_swap/example.json --exhaustive
```

Note that the film and the command above use **different cards**. To repeat
the [film run](examples/blind_swap/film/), pass `examples/blind_swap/film/card.json`
instead. In that run, the host issued 3,328 queries and compiled a 109-row
program. Flipping bit zero in bank B, row 73, changed the
first unlocked byte from `J` (`4A` hex) to `K` (`4B`). An exhaustive check
of the clean replacement verified 815 reachable state pairs and 208,222
transitions and resets at the target bus timing.

We also [replayed the film program on IHP gate-level models](examples/blind_swap/film/#replay-the-film-on-ihp-gates).
The testbench shifts all 901 image bytes in through the chip's pins and then
holds the host pins idle while the controller talks to Proteus. Both the
freshly mapped pre-layout circuit and the routed netlist from `04e6f76`
returned 71,312 matching bits across 3,606 transactions. Loading the
single-bit-corrupted image produced the exact same failure on transaction
five in both netlists. These runs check logical function without timing
delays; [static timing analysis](#routed-checks-on-the-revised-core) checks
the extracted wiring delays from that same layout.

The [blind swap guide](examples/blind_swap/) documents a second public card
whose unlocked message is `PROTEUS!`. Two different learning paths arrived
at the exact same 901-byte image: the fast profile needed 3,328 queries by
assuming that reads visible immediately after reset distinguish all
persistent modes, while the general learner needed 64,389 queries and also
handles differences that only show up in later transactions. In both cases,
either removing the target or flipping a single bit in the image caused the
controller to fail.

A [separate SPI flash experiment](learn/#replace-the-flash) tests another
controller against a 204-row learned copy. That replacement matches the
original at 5 MHz and fails at 10 MHz, where the state table can no longer
keep up. The [timing contract](learn/#reset-and-timing) summarizes those
speed limits.

## 4. Verification

To check that the Verilog RTL matches our software cycle model, we ran both
in lockstep for **3,054,352 clocks** and saw zero disagreements. We then
checked whether the test suite would actually catch mistakes by injecting 23
deliberate faults into the RTL, and every single fault broke the lockstep
comparison. For instance, wiring input C to input B's pin altered the SPI
target's output enable by step 3, whereas a FIFO bug that mishandled
simultaneous push and pop survived until step 158,511 of a 1-Wire trace. The
mutation runner requires both a concrete mismatch witness and a completed
summary, so a corrupted input file or a simulator crash fails the check
rather than counting as a catch.

Because a cycle model and compiler written together can share the same
misunderstanding of a protocol, we also verify the full pin-level chip
against independent decoders and six tests built with third-party UART, SPI,
and I²C drivers. All 130 current pin tests pass on Icarus, Verilator, and the
mapped pre-layout IHP netlist. One older I²C test reads one of the commands
differently, which we explain below.

The [test guide](test/) lists the prerequisites, including the IHP standard
cell models and the optional Qubx Python environment. Every command in the
table assumes the repository root with the OSS CAD Suite activated. The
SpanRail entry extends the snapshot by one day on the same unchanged RTL;
its commands rerun the public tests and check the frozen files, while only
the referee executed the sealed batch.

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
builds the current RTL with LibreLane 3.1.0rc1, Tiny Tapeout's current
default flow. Both [Tiny Tapeout's precheck](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515/job/157971133886)
and [130/130 routed functional tests](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515/job/157971134024)
passed. The [extracted timing report](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515/job/157945659358)
shows the worst setup and hold margins at the 60 MHz clock target:

| Corner | Setup (ns) | Hold (ns) | Maximum-fanout warnings |
|---|---:|---:|---:|
| Fast | +5.0556 | +0.1007 | 8 |
| Typical | +5.1934 | +0.2756 | 8 |
| Slow | +3.8918 | +0.5900 | 8 |

That run reported zero setup, hold, slew, capacitance, routing, LVS, or
antenna violations. Fanout is reported separately: in every corner, the same
eight drivers exceed the fanout limit of eight, driving 14 or 16 loads each.
All eight carry SRAM write-mask bits that are active only while a program is
being loaded. The utilization percentage noted above comes from the earlier
`2cae77c` build inside the same 8×4 tile footprint.

**Why the report shows 212 power-grid violations.** Those warnings come from
stage 21, which draws the main power grid and checks connectivity right away.
At that point the two SRAMs do not yet have power stripes over their supply
pins, because our custom plugin [adds those stripes](librelane_plugin_proteus/)
in the next stage. The post-routing power check, stage 59, confirms that
every VPWR and VGND shape is connected, with a worst-case voltage drop of
0.38 mV, and DRC, LVS, and precheck all pass.

**What changed for the newer layout tool.** The newer tool [failed on
its first run](https://github.com/MikeKovetsky/proteus/actions/runs/49069050052).
The SRAM's LEF outline declared a strip of metal that does not exist in the
actual SRAM layout, so we [trimmed it](librelane_plugin_proteus/trim_sram_lef.py)
following Ken Pettit's recipe. After trimming, hold timing still failed by
0.24 ns because standard cells packed too tightly beside the SRAM macros for
clean routing; lowering the placement density from 60 to 45 resolved it. For
comparison, the [previous layout](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721)
of the same RTL, on 3.1.0.dev4, had 147 fanout warnings and 16,012 power-grid
violations.

The local [mapped netlist](test/README.md#gate-level-simulation) runs against
zero-delay functional IHP cell models. Our structural reset check traces
every flip-flop's asynchronous reset pin back to the reset synchronizer so a
disconnected reset is caught, and the host loader writes the SRAMs before
entering RUNNING. An exhaustive formal proof of reset convergence from
arbitrary power-up states remains open.

The verification table above is generated from [the snapshot file](docs/verification.json),
and CI runs `python3 test/evidence.py --check` to confirm that the RTL
fingerprint and rendered Markdown still match. You can reproduce any row by
running its listed command.

### A demanding case for each part of the machine

* **Clock recovery.** The 136-row [10BASE-T Ethernet
  receiver](bakeoff/cand_table/programs/eth10_rx.fsm) samples on both clock
  edges to double its time resolution. The [phase
  sweep](test/test_eth_phase.py) sends 60-byte frames plus FCS across 17
  starting phase offsets, five clock drift rates up to ±400 ppm, and seven
  distorted waveforms with edges moved by up to ±13.5 ns. A separate test
  checks recovery after an idle link pulse and a missing FCS, and the
  transmitter generates idle link pulses. These are digital simulations, and
  Ethernet compliance remains untested.
* **Line coding.** The low-speed USB programs implement NRZI encoding, bit
  stuffing, data CRC-16 and ACK, NAK, and STALL handshakes. Token CRC-5 is
  out of scope.
* **Command compatibility.** At both 100 and 400 kHz, the I²C command `50 00
  01` sends an address-write followed by a repeated START, whereas `D0 00 01`
  performs a direct read. One frozen v1 test expects a direct read for the
  first command, conflicting with scenario 7; we left that failing test
  visible and added [paired wire tests](test/test_i2c_commands.py) covering
  both behaviors.
* **Protocol breadth.** Beyond those stress tests, the [program
  library](docs/info.md#the-programs) covers four UART baud rates up to 3
  Mbaud, SPI controllers in modes 0–3, mode 0 SPI targets, 1-Wire, PS/2
  receive, and WS2812B transmit.

## 5. What else can it be programmed to do?

**Three protocols written from the documentation alone.** The competition
announcement suggests CAN, JTAG, and SWD. We had written no programs for
them, and the documentation the test-takers got did not mention them. One AI
agent wrote nine task scenarios and hidden verification tests; a second agent
planted 154 faults and tightened the tests until every fault was caught. We
[published the test rules and file fingerprints](notes/sealed-test.md), then
launched three fresh sandboxed agents with only the docs, the compiler, the
cycle model, and the task sheet. They could not reach the web, this
repository, or the tests.

| Protocol | What the programs do | Rows used | Passed |
|---|---|---|---|
| CAN, 500 kbit/s | Send and receive frames with bit stuffing, CRC-15 and ACK | 59 and 52 | 2 of 2 |
| JTAG, 1 MHz | Read the identity register. Load any instruction and shift up to 64 bits | 26 and 55 | 2 of 2 |
| SWD, 1 MHz | Connect and identify, read and write registers, check parity | 55, 43 and 45 | 3 of 3 |
| The same with the host preparing the CRC or parity | One CAN sender, one SWD writer | 30 and 44 | 2 of 2 |

Each compiled image was scored once. Those same runs then matched RTL over
987,779 clocks and matched the routed gate netlist over 1,106,428 clocks.
After scoring, 1,800 additional random-traffic runs passed the same checks.

Each agent finished in 7 to 10 minutes. These agents are the same kind of
model that built Proteus, and they already knew CAN, JTAG, and SWD. So the
experiment shows that the documentation is enough for such an agent to
program an unfamiliar chip, not that a person would find it easy. The
scenarios also leave out CAN arbitration, error frames, and retries. [The
submitted programs, the hidden tests, and what went wrong](test/sealed/) are
all published in the repository.

**A conveyor protocol we did not design.** An isolated GPT-6.3 Astra session
invented a peripheral and sealed its grader before our team ever saw the
specification. It chose [SpanRail](examples/spanrail/), a controller that
gates a camera and light over two queues of conveyor spans where timing is
strict: a belt step arriving on the exact clock tick of a queue append must
see the old queue, while a step one tick later can start the new span.

Our hand-written 403-row program paired with a synchronous host passed
[73 of 73 hidden traces on the first run](examples/spanrail/results/result.json),
using the [frozen RTL and compiler candidate](examples/spanrail/results/candidate.json).
The host does real work in this split: it orders events and maintains the
queues, while Proteus samples the bus, checks parity and timeouts, and
drives every output pin. Because the simulation gives the host one decision
on every 60 MHz clock, a physical host implementation still has to prove it
can keep up.

**A trading venue where a single clock decides.** When a buy order and its
cancel arrive back to back, one clock cycle can change the fill. In the
[Mystery Exchange](examples/mystery_exchange/), the same learner recovers
two fill schedules and six tie-breaking rules from serial responses alone.
Its 261-row replacement matched the original venue across 12,890 event bytes:
shifting a cancel by one 60 MHz clock changes the filled quantity from 40 to
80 shares, and the learned copy reproduces that exact boundary. The example
guide explains the method, the client accounting faults it catches, and its
limits.

**The protocols we designed around.** Our architecture bake-off used UART,
SPI, I²C, 1-Wire, PS/2, WS2812B, low-speed USB, and 10BASE-T, and the
[program library](docs/info.md#the-programs) includes a working program for
each. The [examples folder](examples/) also holds side projects, including
a Star Battle puzzle solver and a playable trading exchange inside Minecraft.

### What would make the evidence stronger?

Running on real hardware is the main missing piece: bringing up the [Pico 2
and Tang Nano 9K](fpga/tang_nano_9k/WIRING.md), measuring physical pin
timing, and repeating both the side-by-side shadow run and the blind swap on
real wires. Human review of the documentation and submitting the entry to
the competition also remain open.

## 6. How we used AI

Mike Kovetsky chose the state-table architecture, the learning direction, the
scope of RTL v2, the FPGA board, and the Qubx integration. Claude Code, Opus,
Fable, Gemini via Antigravity, and OpenAI Codex contributed code, tests,
reviews, and prose; the [dated engineering log](notes/ai-usage.md) records
what each session did and what had to be corrected. Codex assembled the
demonstration film from simulation captures using a synthetic ElevenLabs
voice. The socket and chip animations illustrate the swap, while the protocol
replies and pin transitions come directly from the Verilator test. The
isolated SpanRail designer and referee were also AI sessions run under the
same local account, and the [public
records](examples/spanrail/#how-the-blind-run-was-kept-separate) document
both that separation procedure and its limits.

When Mike asked what to build next, Claude Code proposed shadow mode and
implemented it. A separate Claude agent then tried to break the shadow-mode
claim on RTL and reproduced four host-software bugs, all of which are now
fixed and covered by tests. Separate Claude sessions also wrote, reviewed,
and took the sealed CAN, JTAG, and SWD test; the runner opened the hidden
tests only after scoring the submissions.

Across the project, AI agents wrote the three bake-off simulators, the RTL,
the compiler, the learning lab, the protocol oracles, the physical-design
changes, the FPGA port, and the documentation. Separate reviewer agents
checked work against the requirements and diffs, catching permissive tests,
compiler bugs, and physical-design defects. Follow-up reproductions caught
bugs in UART abort handling, Ethernet phase tracking, selected SPI reset,
trace overflow, and archived benchmarks, and the [pre-submission
review](notes/pre-submission-review.md) added new pin-timing,
order-authorization, and verification regressions. We have kept the failed
negative controls, the conflicting I²C test, and the exact revision
boundaries visible so any reader can judge the scope of each claim directly.