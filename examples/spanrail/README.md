# SpanRail 1 on Proteus

**[73/73 sealed traces passed on the first run](results/result.json).**
A separate designer chose a conveyor inspection peripheral after the
Proteus architecture was fixed. We wrote a 403-row program for the
existing chip and paired it with a synchronous controller on its host
port. The test measured digital pin behavior in Verilator at a modeled
60 MHz. It required the controller throughout the run.

## The one-tick test

An encoder counts belt travel. Two gates switch a camera and light on
and off over queued spans. The host can append to both lanes at once.
Serial clock 16 commits the append. If an encoder step arrives on that
same tick, it sees the **old** queues. One tick later it sees the new
ones. The reply must keep reporting the snapshot taken at commit even
as the belt moves.

In the [worked example](public/SPEC.md#worked-trace), a simultaneous
step and append at tick 2880 leave both spans waiting. Their gap is one
step and their width is two. Try it from the repository root with Python
3.11, a C++17 compiler and Verilator from the OSS CAD Suite.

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

The [sample answer](public/sample.resp) uses a constant 48-tick delay.
The [specification](public/SPEC.md#output-timing-and-conformance) allows
16–96 ticks for each transition independently. The checker compares
every change of value and drive enable, including glitches between reads.

To try your own input, run
`python3 -m examples.spanrail INPUT.stim NEW.resp`. For a batch, supply
a stimulus directory and a new or empty output directory. To reproduce
the first 19 development cases separately, use a fresh directory.

```sh
work=$(mktemp -d)
python3 -m examples.spanrail.public_tests generate "$work/in"
python3 -m examples.spanrail "$work/in" "$work/out"
python3 -m examples.spanrail.public_tests check "$work/out"
```

## What runs where

The [testbench](rtl/bridge.cpp) resets the Tiny Tapeout top, loads the
3,243-byte image through port 2 and waits 1,024 clocks under protocol
reset before tick 0. Pins 0–7 carry R, S, C, D, P, Q, A, B in order.
Only the chip drives Q, A and B. The bench records output enables and
values on every clock. It gives the controller only the preceding eight
`uo_out` bits. The controller returns the next eight `ui_in` bits.

| Component | Decisions and state |
|---|---|
| [On-chip program](spanrail.fsm) | One machine samples S, C and D. It shifts the request, checks parity with the LFSR, timestamps commit, applies the 4,096-tick deadline, detects length errors, serializes Q, and drives both gates. |
| [On-chip recorder](../../src/proteus_trace.v) | Mask `0x11` selects changes of R and P. The host discards all other snapshot bits. Idle records preserve elapsed time every 255 ticks. |
| [Host scheduler](host.hpp) | Reads the two streams over the [nibble link](../../docs/info.md), orders events by tick and gives travel priority on ties. Sends the frozen reply on port 0 and changed gate levels on port 1. |
| [Host application](lanes.hpp) | Holds the two queues of three waiting spans, active spans, counters, feed mask and sticky flags. Executes commands including atomic append, flush and read-and-clear. |

The chip sends a tag and data byte after request edges 8 and 15.
Tag 8 carries the top eight bits. Tag 15 carries the next seven in
the low bits of its payload. Tags 16 and 17 commit with even and odd
parity respectively. Their payload is the low byte of the running
counter, seven ticks ahead of the input event. Tags 32, 33 and 34
report SHORT, TIME and LONG without payloads.

A recorder heartbeat can arrive just before the step that needs a gate
change. The first scheduler could spend too long sending the reply
while that step waited. The final scheduler waits for the recorder to
account for the first 12 ticks after commit before sending the high
byte. It can then service an urgent gate update first. The logical
snapshot still belongs to clock 16. A later step cannot alter it.

**Hardware boundary.** This is a hand-written program with a C++ model
of a controller that can respond every core clock. We have no board
measurement showing that a microcontroller or external logic meets
this schedule. The result covers the unchanged RTL with behavioral IHP
SRAM. No learning algorithm, routed timing simulation or physical swap
was used in this experiment.

## Public checks

The suite checks 99 pin traces over 26,063,779 ticks. It includes the
published example, 18 other [development cases](public_tests.py),
64 [timing sweeps](stress.py) and 16 [input and deadline cases](limits.py).
The first run of the final public suite measured these ranges.

| Pin | Physical transitions | Delay in ticks |
|---|---:|---:|
| Q | 16,549 | 17–91 |
| A | 2,641 | 35–81 |
| B | 2,638 | 36–82 |

The [application tests](rtl/test_lanes.cpp) cover all 65,536 payload
and parity combinations from reset and all 1,024 gap and width pairs.
The [scheduler test](rtl/test_schedule.cpp) synthesizes host-link traffic
for 874,763 schedules. Its extended sweep covers 2,894,347 schedules
including the default set. The latest observed gate and first reply
writes each started two clocks before the controller's internal limit.
These are sampled schedules. They give no guarantee for every legal input.

```sh
work=$(mktemp -d)
c++ -std=c++17 -O3 examples/spanrail/rtl/test_schedule.cpp -o "$work/schedule"
"$work/schedule" --extended
```

Two [negative controls](test_system.py) guard the partition. Reversing
the on-chip parity decision changes the public reply and fails the
checker. Leaving the host idle overflows the RTL transmit FIFO. The
cycle model can continue past overflow and reports a missing A rise
by tick 6657 for either fixed pull on Q.

### Why the companion matters

A fixed image with one machine sees at most four of the five relevant
inputs. Changing any single input can suppress a required gate edge.
Adding machines reduces each one's share of clock ticks. The deadline
cases move a single input edge by one tick to force different Q enables.
For two machines both must allocate two input slots to C and one to S,
leaving only two slots for R, D and P. With three or four machines the
critical clocks span three sampling phases and one machine sees at most
two. With an idle host, successful FIFO transfers can only consume a
finite initial supply of bytes and space.

The [argument and counterexamples](limits.py) and [enumeration](test_limits.py)
assume one wire per pad, fixed pin assignments, a fixed Q pull, and no
host activity after loading. External preprocessing or a different
timing contract would change the question.

## How the blind run was kept separate

1. An isolated GPT-6.3 Astra design session received a neutral engineering
   brief with a 60 MHz timebase and up to eight digital pins. It chose
   one protocol. The [challenge receipt](results/challenge.json) fixes the
   public files and the private grader before implementation.
2. The implementation team received the [spec](public/SPEC.md) and
   [sample](public/sample.stim). The [candidate record](results/candidate.json)
   binds the unchanged architecture and compiler at
   [60922cf](https://github.com/MikeKovetsky/proteus/commit/60922cfac2b93b3a226790dec4960d51acd71be7)
   to the program, host, loader, bridge, compiled image and executable.
3. A separate AI referee checked the hashes, ran the frozen binary once
   over the hidden batch and checked the hashes again. It returned the
   [aggregate result](results/result.json). The 74 valid inputs and 278
   invalid controls in the earlier receipt tested the grader itself.
   The candidate faced 73 private traces.

The sessions used the same local account. This separation relies on the
recorded procedure. It has no independent human audit. The public
`verify` command checks the three records, 24 files and the rebuilt
program image. The platform-specific executable and private exam stay
outside the repository. The public command cannot independently establish
the hidden score.
