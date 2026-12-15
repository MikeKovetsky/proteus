# Recover a Star Battle program from gates

Can a computer generate the program without receiving the rules, answers
or region map as data? **Yes, if it can inspect the logic gates and the
circuit fits the supported model.** We designed this method knowing the
puzzle. The tool recognizes counting and pair constraints and uses a
specialized compiler. It starts with [sraghup7’s reconstruction](https://github.com/sraghup7/jane-street-asic-puzzle-2026/tree/044d28569c84d0957060229a787ca0f71823eddc/build)
of [Jane Street’s device](https://blog.janestreet.com/asic-puzzle-results/).
It assumes the external clock, reset, enable, frame length, data pins
and success pin are known. Recovering gates from a layout is separate work.

## Reproduce

Run from the repository root with Python 3.11 and the OSS CAD Suite.
The runner uses Yosys, Z3, Verilator and Icarus.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.discovery --fetch --probe
python3 -B -m unittest examples.starbattle.discovery.test_discovery
```

Add `--out NEW_DIRECTORY` to retain both compiled images, their assembly,
the inferred machine settings and a test receipt. Omit `--probe` to skip
the separate experiment using only pins. Use `--reference-dir DIR`
instead of `--fetch` for local copies of the [three pinned files](../sources.py).
The [recorded results](results.json) include image and model digests.

## What the pins tell us

[The probe](probe.py) tries the all-zero and all-one inputs, every single
change to either input, 1,024 seeded random requests and eight random
requests at each remaining interior weight. It sees only responses.
Of the 2,212 distinct boards, 2,210 receive `TRY AGAIN`. The others get
`EMPTY SKY` and `BIG BANG`. None wins or exposes the adjacency hint.

This finite experiment does not rule out a better probing strategy.
Without assumptions on the target, two devices can agree on every query
and differ on one untested input. Even a previously discovered winner
would tell us little about the other responses.

## What the gates reveal

1. [The runner](__main__.py) loads only the two hash-checked circuit
   files for discovery. Yosys flattens the circuit into registers, AND
   gates and inverters. A fresh isolated Python process runs the three
   analysis modules in a temporary directory with the graph. This
   separates the inputs for auditing. It is not a security sandbox.
2. [The circuit model](circuit.py) follows the gates through one complete
   frame. Each of the 121 data bits is a separate Boolean variable.
   Registers without reset receive independent symbolic initial values.
   The tool rejects any output with a remaining dependency on those
   initial values. It analyzes the undriven wire held low and high in
   separate runs.
3. [The solver](recover.py) asks for an input producing a waveform it
   has never seen. It blocks the whole reply after each discovery.
   Exhaustion gives five distinct replies. A separate query asks for a
   second successful input and finds none. The compiler receives neither
   the winning board nor the recorded test waveform.
4. [The analyzer](factors.py) splits the success condition into factors
   and groups them by the input positions they use. Binary decision
   diagrams determine whether one exact population explains a factor.
   For other factors, two-bit probes propose forbidden pairs. The
   reconstructed expression must equal the original decision diagram.
   An unsupported factor stops the run.
5. The computer finds 33 sets requiring two stars each, a total count
   of 22 and 420 excluded pairs. It checks every output bit in each
   of six classes for a counterexample. Two classes have identical
   replies. This symbolic result covers all 2¹²¹ inputs of the unrolled
   gate model for the fixed frame and each fixed wire value.
6. [The scheduler](schedule.py) finds a complete partition into blocks,
   another into interleaved lanes, and a third irregular partition.
   The first partition implies the total. The excluded pairs give
   delays 1, 10, 11 and 12, including the two row boundaries.
   The [streaming backend](../stream.py) requires that every count and
   pair be accounted for and that the replies fit its serializer.

## Where the proof ends

Both generated programs and schedules are hashed before loading the
earlier fixtures. The checks compare the unique winner by digest and
all 121 region memberships by sets of positions. The analyzer can
assign new names to regions without changing the partition.
The [bench](../bench.cpp) loads each over the normal pins. The host
stays idle during play. A modeled shift register presents parallel
output. Each image matches all nine output bits across 173,628 puzzle
edges on 1,113 boards, including 312 edges from the published examples.
Each fixed wire value is compared against its own circuit simulation.
An additional four-state comparison checks all defined bits.

These are finite tests of the compiled RTL. The symbolic result applies
to the recovered model upstream of compilation. It assumes the stated
frame, the reconstructed gates and the unroller’s digital semantics.
The puzzle runs at a simulated 100 kHz, one thousandth of the original
waveform rate. There is no physical measurement.

An independent synthetic unit test uses 25 inputs, one set bit per
group and a forbidden gap of six. Changing an extra output bit within
a class must stop discovery. A separate control rejects a three-bit
exception that no two-bit probe exposes.
