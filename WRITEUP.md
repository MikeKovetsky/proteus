# Proteus · What would convince you the replacement works?

*Mike Kovetsky · [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/) · Tiny Tapeout IHP 130 nm CMOS5L · 8×4 tiles*

A controller clocks out three commands, then asks for a message. It gets
eight characters. On the very next read it gets nothing but ones.
**The first read changes what the chip must do next.** A recording of
the first reply would fail on the second read.

[Watch the one-minute swap](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)
and [change one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try).
The film follows a simulation. We held the controller and its timing fixed,
removed the original device and compared every bit the controller sampled.

Two programs run on the same Proteus design in succession. First, a probe
program drives the pins while host software chooses questions and infers
the device’s states from the replies. The software compiles those states
into a second program. Now the learner exits. The replacement has ten
60 MHz clocks per SPI bit at 6 MHz. On each clock one memory row controls
the pins, updates the working state and selects the next row.

We tested two kinds of state. The SPI peripheral remembers whether its
secret has been read. A trading venue remembers how much of each order
is left and which event wins a tie. Both replacements fit the same
512-row memory.

| Public experiment | What we kept secret | What we loaded | What the observer compared |
|---|---|---|---|
| [Blind SPI swap](examples/blind_swap/) | Unlock sequence, read aliases, message | 109 rows, 3 rules | 3,606 transactions at 6 MHz |
| [Mystery Exchange](examples/mystery_exchange/) | Two fill schedules and six tie priorities | 261 rows, 3 rules | 12,890 UART events across 2,548 sessions |

[Open the offline replays](docs/replays/) to step through these simulated
experiments. For a protocol designed after the hardware was fixed, see
[SpanRail](examples/spanrail/). That test uses a hand-written program and
a synchronous host. The [verification record](#4-verification) identifies
the exact revision that passed physical design.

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
tree can run out of rows. A fast program can run out of turns.

The [architecture](docs/architecture.md) explains the feedback path. The
[programming guide](docs/programming.md) works through a complete UART and
shows how to count those turns.

## 2. Can the controller tell we swapped its peripheral?

A referee chooses a device and records a salted commitment. A restricted
[learner process](learn/lab/jail.py) can issue probes and read responses.
The lab keeps the fixture and its answers outside that interface. We freeze
the recovered model, program and evidence before revealing the secret.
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
routed netlist from `60922cf` each returned 71,312 correct bits across
3,606 transactions. A second load with the bad bit produced the same
failure on transaction five in both circuits. These are functional
simulations. [Static timing](#routed-checks-on-the-revised-core) uses
extracted wiring delays from that layout.

On the [original public card](examples/blind_swap/example.json), send `0F`, `30`
and `96` under three separate chip selects. Send `83` followed by eight dummy
bytes under the next select. The reply is `FF` followed by `PROTEUS!`.
Try the same read again and every byte is `FF`. Sixteen read opcodes work.
The host found the aliases, the path to the unlocked mode and the destructive
read. The compiled image runs without the learner.

Two routes led to the same **901 bytes**. The fast profile spent 3,328 queries
and assumed that reads visible at reset distinguish all persistent modes,
with at most eight response bytes and constant padding. The general byte
learner spent 64,389 queries. It also works when a later transaction is
needed to distinguish two histories. Both rely on reset and a finite search
budget. A device can hide behavior beyond the explored sequences.

We tested every opcode in every persistent mode. We also walked the reachable
product of the fixture and RTL replacement at the chosen 6 MHz phase.
That reached 809 pairs and checked 206,674 transitions and resets. Removing
the target failed the replay. Flipping one image bit changed the first
message byte from `50` to `51` hex. The controller caught it on transaction 5.

### A second controller and a real timing limit

Run `LEARN_JOBS=2 python3 -m learn swap` for a [separate flash experiment](learn/).
The shipped SPI controller sends `06`, then `5E`, then reads `05 00`. The
hidden mode answers `FF 80`. The learned 51-state model took 204 rows and
eight classifier rules at 5 MHz. All 29 scripted transactions matched after
the swap. Three negative controls failed as intended. Another build passed
at 6 MHz. The 10 MHz comparison fails. Our I²C replacements run at 400 kHz.

The latest SPI clone handles a reset while selected, even if SCK stops.
`guard_c` forces logical CS inactive until reset and CS are both released.
We swept reset offsets through a byte with the clock stopped and running.
Testing shorter gaps exposed a second constraint. Six deselected clocks
and five clocks from selection to the first rising edge could leave MISO
floating on the first bit. The [image's timing contract](learn/#reset-and-timing)
now covers the entire frame. At 60 MHz the public clone needs two clocks
after the last SCK fall, ten deselected and ten from selection to the
first rising edge. Bytes under one selection still run at 6 MHz.

## 3. What if the peripheral is an exchange?

A buy can fill just as a cancel arrives. A retry can deliver the same event
twice. Equal quantities can also mean two genuine fills. We wanted a client
test that could control the first problem to the clock and distinguish the
other two from the wire history.

```sh
make -C examples/mystery_exchange demo
make -C examples/mystery_exchange replay
```

The [venue](examples/mystery_exchange/rtl/venue.sv) starts with two 100-share
buys. Each fills in three pieces. There are 82,944 possible combinations of
sizes and tie rules. A stock Proteus UART program decodes the fixture’s
sampled replies through a digital simulation bridge. The [same classification
tree](learn/host/learner.py) used for SPI gets six inputs, covering either
order and a cancel one clock early, tied or one clock late. It sees one
opaque reply byte per race.

From 1,390 queries and 5,589 replies the learner inferred 16 states. The
[compiler](examples/mystery_exchange/silicon.py) consumes those transitions.
The replacement stores progress in its program counter and uses a separate
register for the specified resend operation. A second Proteus supplies the
race edges. The host never chooses the winner.

![The second race ends at 40 shares on a tie and 80 shares if the cancel arrives one clock later.](docs/img/one-clock.svg)

On the public card, order 1 fills in clips of 40, 40 and 20. The cancel wins
the second tie. On the late path the wire tells this story.

| Byte in hex | What changed | Position |
|---|---|---:|
| `24` | First execution buys 40 | 40 |
| `44` | A new revision buys another 40 | 80 |
| `44` | The venue resends the same execution | 80 |
| `72` | The last 20 are canceled | 80 |

**How do we check the next state?** After a race, cancel both outstanding
balances. The two answers uniquely identify each of the 16 states. The
revealed arithmetic model agrees on 96 transitions, and the distinguishing
answers establish minimality for the six-input model. In RTL we tried every
state, both orders and all 33 offsets from −16 to +16 clocks, with and
without a resend. Of 1,056 combinations, 960 use offsets withheld from the
learner. Flipping bit 32 in row 165 produced a well-framed but incorrect `25`.

**Can we break a client?** We captured every nonempty history through three
actions, including resends, and replayed the shortest failure for each of
four planted faults on both circuits. Deduplicating by size loses 40 shares
in the example. Booking every event adds 40. The other two faults count only
the first execution or share one revision number between orders.

We also replayed all 399 histories through [Qubx 5.9.0](examples/mystery_exchange/#offline-qubx)
offline. Positions and deals were correct in both notification orders. With
the fill delivered before the stale-cancel rejection, a resend changed order
status in 40 histories. Reversing the notifications produced zero such
changes. Varying event timestamps independently of delivery order preserved
that result. All 1,596 combinations had the expected position. This
observation depends on the adapter and the account reducer.
It establishes neither an upstream defect nor a market frequency.

### Where a decision becomes irrevocable

The [single-order exchange](examples/adversarial_exchange/) isolates the race.
The verdict appears four clocks after the first pad edge, including input
synchronization. Serial reporting comes later. In a separate exposure check,
two buys of 60 each pass a per-order check before either fills. Reserving
pending buys keeps exposure at 60 under a 100-share cap.

The [two-machine order gate](examples/qubx_risk_gate/) brings the same
question to a serial link. Interrupting a UART byte can leave a receiver
with a valid but altered order. We made the four data bytes tentative. A
fifth byte commits the order after the final kill check. At kill offset 700
the receiver sees `4F 01 82` and a framing error. The next cancel succeeds
after rearming. The test covers 1,024 offsets during transmission. A separate
receive test found that releasing a kill after acknowledgment could revive
the same request. The gate now drains that frame and rejects it even if
the input has already rearmed. It charges a successful order to the refill
interval containing the commit byte's start. A later kill cannot recall it.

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
| Learner and replacement | 100/100, including 56 SPI timing cases and the 27 MHz clock check | `LEARN_JOBS=2 make -C test/learn` |
| Public blind SPI rehearsal | 3,606 transactions, 809 reachable RTL pairs, 206,674 transitions and resets at 6 MHz. Both negative controls detected | `LEARN_JOBS=2 python3 -m learn.challenge demo --card examples/blind_swap/example.json --general --exhaustive` |
| [SpanRail](examples/spanrail/) with synchronous host, 2026-12-13 | 36/36 public tests covering 99 pin traces over 26,063,779 ticks. [73/73 sealed traces on the first run](examples/spanrail/results/result.json) using the RTL and compiler at `60922cf` | `LEARN_JOBS=2 make -C examples/spanrail test`<br>`python3 -m examples.spanrail.verify` |
| Lockstep and mutation | 324/324 traces, 3,054,352 clocks, 23/23 mutants detected, 1/1 malformed-input regression | `make -C test mutants` |
| Trace buffer | 8/8 including live mask changes | `make -C test trace` |
| Compiler | 73/73 including final input-map checks | `python3 -m bakeoff.cand_table.test_compiler` |
| Classifier through the host pins | 3/3 widths, 768/768 byte comparisons | `LEARN_JOBS=2 python3 -m unittest discover -s test -p 'test_classifier.py'` |
| Golden model | 14/14 benches | `python3 -m bakeoff.run --candidate cand_table --strict` |
| Harness and model self-check | 191/191 and model OK | `python3 -m bakeoff.harness.selftest`<br>`python3 -m bakeoff.cand_table.selfcheck` |
| Flow scripts | 54/54 including the layout version, slack, build configuration and replay errors | `python3 -m unittest discover -s test/flow` |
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

[Commit `60922cf`](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815)
includes selected SPI reset and the trace-truncation flag. Tiny Tapeout
precheck and [130/130 routed functional tests](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815/job/150967681017)
passed. The [extracted timing report](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815/job/150954088699)
gave these worst slacks at the 60 MHz target.

| Corner | Setup (ns) | Hold (ns) | Maximum-fanout warnings |
|---|---:|---:|---:|
| Fast | +5.1101 | +0.1061 | 147 |
| Typical | +5.2788 | +0.2836 | 147 |
| Slow | +3.7451 | +0.5998 | 147 |

The report found zero setup, hold, slew, capacitance, routing, LVS or
antenna violations. It reports fanout separately. The same 147 drivers
exceeded the fanout limit of eight in each corner. We traced 139 to
clock tree leaves and eight to SRAM write-mask paths using the final
netlist and each corner’s `checks.rpt` in the `GDS_logs` artifact.
Loads ranged from 10 to 17. The earlier utilization
figure measures placement within the 8×4 allocation at `2cae77c`.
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

## 5. What happened on a protocol we didn't choose?

The SPI and exchange fixtures belong to families we designed. For a separate
test of programmability, an isolated GPT-6.3 Astra session chose a peripheral
and froze its grader before the implementation team saw the specification.
It chose [SpanRail](examples/spanrail/), which gates a camera and light over
two queues of conveyor spans. A belt step on the exact tick of an append
sees the old queue. A step one tick later can start the new span.

Our hand-written 403-row program and a synchronous host passed
[73 of 73 hidden traces on the first run](examples/spanrail/results/result.json).
The [frozen candidate](examples/spanrail/results/candidate.json) uses the
same RTL and compiler. Proteus samples the serial bus, checks parity and
timeouts, timestamps commits and drives every output. The host uses the
trace recorder for reset and travel, orders the events and manages the
queues. Reversing the on-chip parity branch broke the public example.

This experiment also exposed a limit. Five inputs can each decide a gate
edge. A machine sees four at most, and sharing turns can hide a one-tick
deadline difference. The [input cases and argument](examples/spanrail/limits.py)
spell out the assumptions. The simulation gave the host one decision every
60 MHz clock. A physical host still has to demonstrate that timing.

### What would make the evidence stronger?

Learning a new device from observations remains a separate challenge.
The [first frozen host](learn/results/families.jsonl)
made 106 exact copies, refused 15 devices and missed behavior in 39.
Seven misses involved an ordinary bank switch that became visible only
on a later read. A general warning accompanied correct and incorrect copies.
The controller swap gives us a separate way to catch wrong answers. These 160 cases are now development data. The [archive](learn/lab/families.py)
pins their seed and checks the historical host.

Check the [GDS run for the candidate commit](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)
and review its timing and fanout reports. Bring up the
[Pico 2 and Tang Nano 9K](fpga/tang_nano_9k/WIRING.md), measure timing and
repeat the swap on real pins. Human review and competition submission remain
open. No results here come from a physical board or fabricated silicon.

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
