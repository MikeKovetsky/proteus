# SpanRail 1 on Proteus

**[73/73 sealed traces passed on the first run](results/result.json).**
After Proteus's hardware architecture was frozen, a separate designer chose
a conveyor inspection peripheral and sealed its grader. We wrote a 403-row
Proteus program paired with a synchronous host controller on the nibble
port. The test measured digital pin behavior in Verilator at a modeled 60
MHz and required the companion host throughout the run.

## The one-tick test

In SpanRail, a belt encoder tracks conveyor movement while two output gates
switch a camera and light over queued inspection spans, and a serial command
can append to both lanes atomically. Serial clock 16 commits the append with
a strict single-clock boundary: an encoder step arriving on that exact tick
must see the **old** queues, whereas a step one tick later sees the new
ones, and the serial reply must keep reporting the commit-time snapshot even
as the belt keeps moving.

In the [worked trace](public/SPEC.md#worked-trace), a simultaneous step and
append at tick 2880 leave both spans queued with a one-step gap and a
two-step width. Reproduce the public checks from the repository root with
Python 3.11, a C++17 compiler, and Verilator from the OSS CAD Suite:

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -m examples.spanrail
make -C examples/spanrail test
python3 -m examples.spanrail.verify
```

| Tick | Event | Measured drive in the example |
|---|---|---|
| 2880 | Commit and simultaneous step | Q starts the reply at 2971 |
| 3200 | Both lanes load their first span | Both gates stay low |
| 3520 | The gap ends | A rises at 3564 and B at 3565 |
| 4160 | Both spans complete | A falls at 4204 and B at 4205 |
| 5440 | The last reply bit is sampled | Q returns to high impedance at 5459 |

While the [sample response](public/sample.resp) assumes a uniform 48-tick
delay, the [conformance spec](public/SPEC.md#output-timing-and-conformance)
allows 16–96 ticks independently per transition. The checker compares every
change of output level and drive enable, including any glitch between reads.

Run `python3 -m examples.spanrail INPUT.stim NEW.resp` on a single stimulus
file (or pass a stimulus directory and a new or empty output directory for a
batch). To regenerate and verify the first 19 development cases in a clean
folder:

```sh
work=$(mktemp -d)
python3 -m examples.spanrail.public_tests generate "$work/in"
python3 -m examples.spanrail "$work/in" "$work/out"
python3 -m examples.spanrail.public_tests check "$work/out"
```

## What runs where

[rtl/bridge.cpp](rtl/bridge.cpp) resets the Tiny Tapeout top level, loads
the 3,243-byte binary through port 2, and holds protocol reset for 1,024
clocks before tick 0. Protocol pins 0–7 carry R, S, C, D, P, Q, A, and B in
order, with only Proteus driving Q, A, and B. On every clock the harness logs
output enables and levels, gives the host controller only the previous eight
`uo_out` bits, and applies the controller's next eight `ui_in` bits.

| Component | Decisions and state |
|---|---|
| [On-chip program](spanrail.fsm) | One machine samples S, C and D. It shifts the request, checks parity with the LFSR, timestamps commit, applies the 4,096-tick deadline, detects length errors, serializes Q, and drives both gates. |
| [On-chip recorder](../../src/proteus_trace.v) | Mask `0x11` selects changes of R and P. The host discards all other snapshot bits. Idle records preserve elapsed time every 255 ticks. |
| [Host scheduler](host.hpp) | Reads the two streams over the [nibble link](../../docs/info.md), orders events by tick and gives travel priority on ties. Sends the frozen reply on port 0 and changed gate levels on port 1. |
| [Host application](lanes.hpp) | Holds the two queues of three waiting spans, active spans, counters, feed mask and sticky flags. Executes commands including atomic append, flush and read-and-clear. |

Proteus streams tagged event bytes to the host: tag 8 sends the top eight
request bits after edge 8, tag 15 sends the next seven in its low bits after
edge 15, tags 16 and 17 mark even- and odd-parity commits carrying the low
byte of the running counter (seven ticks ahead of the input event), and tags
32, 33, and 34 signal SHORT, TIME, and LONG errors with no payload.

One subtle scheduling race surfaced during development: if a trace heartbeat
arrives right before an encoder step that must flip a gate, sending the
reply too early could delay the gate update. The final scheduler waits until
the recorder accounts for the first 12 ticks after commit before sending the
high reply byte so an urgent gate update can go out first. The logical
snapshot still belongs strictly to clock 16, and no later step can alter it.

**Hardware boundary.** Keep in mind that this solution combines a
hand-written state-table program with a C++ host model allowed to react on
every 60 MHz core clock. No physical board measurement proves a real
microcontroller or external logic can keep up with that schedule, and all
runs use unchanged RTL with behavioral IHP SRAM. No learning algorithm,
routed timing simulation, or physical swap was part of this experiment.

## Public checks

The public test suite exercises 99 pin traces spanning 26,063,779 ticks: the
worked example, 18 additional [development cases](public_tests.py), 64
[timing sweeps](stress.py), and 16 [input and deadline boundary
cases](limits.py). The first run of the final public suite recorded these
transition delays:

| Pin | Physical transitions | Delay in ticks |
|---|---:|---:|
| Q | 16,549 | 17–91 |
| A | 2,641 | 35–81 |
| B | 2,638 | 36–82 |

Separately, [rtl/test_lanes.cpp](rtl/test_lanes.cpp) tests all 65,536
payload/parity combinations from reset and all 1,024 gap/width pairs, while
[rtl/test_schedule.cpp](rtl/test_schedule.cpp) generates synthetic host-link
traffic across 874,763 schedules by default (and 2,894,347 in its extended
sweep, including the default set), where the latest observed gate and first
reply writes each started two clocks ahead of the internal deadline. Because
these are sampled schedules, they do not constitute an exhaustive proof over
all legal inputs:

```sh
work=$(mktemp -d)
c++ -std=c++17 -O3 examples/spanrail/rtl/test_schedule.cpp -o "$work/schedule"
"$work/schedule" --extended
```

Two [negative controls](test_system.py) verify that both halves of the split
matter: inverting the on-chip parity check breaks the public reply and fails
the checker, while leaving the host idle overflows the RTL transmit FIFO
(and in the cycle model, which can continue past overflow, misses a required
A rise by tick 6657 under either fixed pull on Q).

### Why the companion matters

A standalone fixed Proteus image with one machine can observe at most four
of the five relevant inputs, yet changing any single input can suppress a
required gate edge, and adding more machines reduces each machine's clock
share. Because the deadline tests shift a single input edge by one tick to
force different Q enables, two machines must both spend two input slots on C
and one on S (leaving only two slots for R, D, and P), while with three or
four machines the critical clocks span three sampling phases and one machine
sees at most two. Meanwhile, with an idle host, FIFO transfers can draw only
on a finite initial supply of buffered bytes and space.

Both [the counterexample argument](limits.py) and [its
enumeration](test_limits.py) assume one wire per pad, fixed pin mappings, a
fixed Q pull, and no host traffic after loading; external preprocessing or a
different timing contract would change the question.

## How the blind run was kept separate

1. An isolated GPT-6.3 Astra design session received a neutral brief (60 MHz
   clock, up to eight digital pins), chose one protocol, and locked both the
   public files and private grader inside
   [results/challenge.json](results/challenge.json) before implementation
   began.
2. The implementation team received [public/SPEC.md](public/SPEC.md) and
   [public/sample.stim](public/sample.stim), and recorded the frozen
   unchanged RTL and compiler at
   [60922cf](https://github.com/MikeKovetsky/proteus/commit/60922cfac2b93b3a226790dec4960d51acd71be7)
   along with the program, host, loader, bridge, image, and executable in
   [results/candidate.json](results/candidate.json).
3. A separate AI referee checked every hash, ran the frozen binary once
   against the hidden batch, re-verified the hashes, and wrote [results/result.json](results/result.json)
   (the 74 valid inputs and 278 invalid controls in the challenge receipt
   tested the grader itself; the candidate ran against 73 private traces).

Because all sessions ran under the same local account, separation rests on
this documented workflow rather than an independent human audit. Running
`verify` publicly checks the three JSON records, 24 tracked files, and the
rebuilt program image, while the platform-specific executable and sealed
traces remain outside Git, so the public command cannot independently
establish the hidden score.
