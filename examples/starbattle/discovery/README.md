# Recover a Star Battle program from gates

Can host software compile a working Proteus program for Jane Street's Star
Battle chip without being handed the puzzle rules, answers, or region map?
**Yes, if it can inspect the gate netlist and the circuit fits our
constraint model.** We built this analyzer knowing the structure of the
puzzle: it looks for population counts and forbidden-pair constraints and
feeds a specialized compiler. Starting from [sraghup7's gate
reconstruction](https://github.com/sraghup7/jane-street-asic-puzzle-2026/tree/044d28569c84d0957060229a787ca0f71823eddc/build)
of [Jane Street's chip](https://blog.janestreet.com/asic-puzzle-results/),
it assumes the clock, reset, enable, frame length, data pins, and success
pin are already known (extracting gates from silicon layout is separate
work).

## Reproduce

Run from the repository root with Python 3.11 and the OSS CAD Suite (using
Yosys, Z3, Verilator, and Icarus):

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 -B -m examples.starbattle.discovery --fetch --probe
python3 -B -m unittest examples.starbattle.discovery.test_discovery
```

Pass `--out NEW_DIRECTORY` to save both compiled binaries, their assembly,
inferred settings, and a test receipt; drop `--probe` to skip the black-box
pin experiment; or pass `--reference-dir DIR` instead of `--fetch` if you
have local copies of the [three pinned files](../sources.py). Published
image and model digests are recorded in [results.json](results.json).

## What the pins tell us

[probe.py](probe.py) queries the circuit strictly through its pins, testing
all-zero, all-one, every single-bit perturbation of both, 1,024 seeded
random boards, and eight random boards at each remaining Hamming weight.
Across all 2,212 boards, 2,210 return `TRY AGAIN`, the empty and full boards
return `EMPTY SKY` and `BIG BANG`, and none wins or triggers the adjacency
hint.

That finite test does not prove no smarter probing strategy could exist,
though without structural assumptions two black boxes can agree on every
query and still disagree on a single untested board (and even finding one
winner would reveal little about the other messages).

## What the gates reveal

1. [__main__.py](__main__.py) loads only the two hash-verified circuit files,
   flattens them with Yosys into flip-flops, AND gates, and inverters, and
   launches the three analysis modules inside a clean child Python process in
   a temporary directory (providing an auditable input boundary, not a
   security sandbox).
2. [circuit.py](circuit.py) symbolically unrolls the gates across one full
   frame, treating all 121 input bits as Boolean variables and assigning
   symbolic initial values to any unreset register (aborting if any output
   depends on them). Separate runs analyze the undriven wire tied low and
   tied high.
3. [recover.py](recover.py) uses Z3 to find inputs that yield unseen
   waveforms, blocking each full reply until none are left, which gives five
   distinct replies, and confirms there is no second winning board. Neither
   the winning board nor the test waveform is passed to the compiler.
4. [factors.py](factors.py) splits the win condition into factors grouped by
   their input supports, checks exact population counts with binary decision
   diagrams, proposes forbidden pairs via two-bit probes, and verifies exact
   BDD equivalence, halting if any factor falls outside the supported model.
5. This recovers 33 two-star subsets, a total star count of 22, and 420
   forbidden pairs, then formally checks every output bit across six input
   classes (two sharing identical replies). That symbolic equivalence holds
   across all 2¹²¹ inputs of the unrolled gate model for the fixed frame and
   each fixed floating-wire setting.
6. [schedule.py](schedule.py) partitions those sets into contiguous blocks,
   interleaved lanes, and an irregular region map (where the first partition
   implies the total count), maps the forbidden pairs onto delays 1, 10, 11,
   and 12 with both row boundaries, and hands off to
   [stream.py](../stream.py), which requires that every count and pair be
   accounted for and that the replies fit its serializer.

## Where the proof ends

Both compiled programs and schedules are hashed before loading the baseline
fixtures. Checks verify the unique winning board by digest and all 121
region memberships as position sets (region IDs may be permuted without
changing the partition). [bench.cpp](../bench.cpp) loads each image via
Proteus's normal host pins, keeps the host idle during play, and presents
parallel outputs through a modeled shift register. Each image matches all
nine output bits across 173,628 puzzle edges on 1,113 boards (including 312
edges from both published examples), with each fixed wire value compared
against its own circuit simulation, plus a four-state check on all defined
bits.

Keep the boundary clear: these RTL checks are finite tests, while the
symbolic proof covers the recovered model *before* compilation under the
stated frame, reconstructed gates, and unroller semantics. The puzzle runs
at a simulated 100 kHz (one thousandth of the original 100 MHz waveform),
with no physical hardware measurements.

Finally, a synthetic unit test with 25 inputs, one set bit per group, and a
forbidden gap of six confirms that flipping an extra output bit inside a
class halts discovery, and a separate control rejects a three-bit exception
invisible to two-bit probes.
