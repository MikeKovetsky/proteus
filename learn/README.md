# Learn a device, work beside it, then replace it

This directory contains Proteus's automated device-learning lab. Host
software probes an unknown SPI or I²C peripheral through Proteus's pins and
compiles a standalone state-table program intended to match it. Two tests
follow. First the copy runs **beside** the original, which keeps answering
the controller, and Proteus compares their outputs bit by bit. Then the
original comes out and the **same controller** talks to the copy alone.

Run every command below from the repository root in a full Git checkout with
the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) active:

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
```

## Let the copy work beside the original

To watch shadow mode catch and repair hidden behavior on one SPI device and
one I²C device, run:

```sh
python3 -m learn shadow
```

Both simulated devices lock a page behind a secret command sequence that
gives no hint of progress along the way. Questioning misses that
sequence, so the initial copy is wrong. From there, shadow mode runs in
five steps:

1. The original device returns to normal service, while Proteus runs the
   learned copy alongside it and drives the copy's replies onto P5 (an
   unconnected spare pin).
2. Proteus compares P5 with each bit the original sends, up to the first
   mismatch in a transaction, and streams the conversation to the host as it
   happens.
3. When the controller unlocks the hidden page, Proteus flags the mismatch
   in that same transaction. The controller already has the right answer,
   from the original device.
4. The host feeds the recorded conversation since the device's last reset
   into the learner's `seen` list. The learner replays it against the device,
   trims it to a short suffix that still disagrees, and refines the model.
5. The updated copy goes back beside the original.

[`host/shadow.py`](host/shadow.py) generates the comparison and recording
monitors and decodes their output stream. On SPI, the copy, the comparator,
and the recorder run as three machines sharing the table, so the copy runs
at 20 million turns per second instead of 60 and tracks buses up to 2 MHz.
On I²C, a single monitor machine handles both comparison and recording,
supporting 400 kHz (or 100 kHz when the copy has a long decision path). The
monitors add up to 40 table rows on SPI and 83 to 92 rows on I²C.

**Across 160 randomly generated devices** seeded from [the commit that ran](https://github.com/MikeKovetsky/proteus/commit/1bbfed363802cf09d7fc68a01b92e0fe139d3bff):

| Devices | Exact after asking | Exact after working beside | Refused | Wrong at the end |
|---|---:|---:|---:|---:|
| 128 with nothing fully hidden | 127 | 127 | 1 | 0 |
| 32 with a hidden sequence | 0 | 32 | 0 | 0 |

Every device's individual outcome is logged in [results/shadow.jsonl](results/shadow.jsonl),
and passing `--draw 16 HASH` reproduces the batch. An [earlier draw](results/shadow-first.jsonl)
from `1772161` predated a review fix to host recording, and [the learner's
standalone score](results/fresh.jsonl) on 160 more devices seeded from
`8f57404` copied 123 of the ordinary 128 exactly while refusing 5. See the
[write-up](../WRITEUP.md#2-how-do-we-know-the-copy-is-right) for the ten
device families, counters, and limits.

**Silence only covers what the controller actually did.** The demo
concludes with two safe-failure checks: if the controller never opens the
hidden page, the inaccurate copy goes unflagged; if the host reads too
slowly, Proteus drops bytes and raises OVERFLOW, and the host discards that
recording. Neither case changes an answer on the bus.

Running shadow mode requires six conditions:

* An active-low device reset on P4 that reliably returns the original to the
  same starting state.
* On I²C, no other target sharing the bus. On SPI, other targets may share
  the wires because comparison pauses whenever CS is high.
* A host able to drain each recorded byte in roughly 2 µs or less at 2 MHz.
* Bus timing within `shadow.spi_timing` from the run result. It is three times the
  standalone replacement's limits, because three machines share the clock.
* On the 27 MHz [FPGA board](../fpga/tang_nano_9k/WIRING.md#working-beside-the-original),
  SPI at 900 kHz or slower (I²C shadow mode requires the chip's 60 MHz
  clock). In simulation at 27 MHz, the first four devices from each SPI
  family finished exact, [20 of 20](results/shadow-board-clock.jsonl), after
  catching and repairing four wrong copies.
* Exclusive access to the bus while repairing a copy, which took 3 to 14
  seconds of simulated chip time in the public run.

## Replace the flash

To run the standalone SPI flash swap experiment:

```sh
python3 -m learn swap
```

Here the controller triggers an undocumented status bit across three
separate SPI transactions (with chip select released between rows):

| MOSI in hex | What to look for |
|---|---|
| `06` | Enable writes |
| `5E` | Enter a hidden mode |
| `05 00` | The status read now returns `FF 80` |

In the public run, the learner inferred 51 states and compiled a 204-row
image using eight masked classifier rules. The 5 MHz controller matched all
29 transactions against a second Proteus running that image, while an empty
socket, a modified byte, and a modified comparison all failed as expected.
At 10 MHz the original fixture still passed while the replacement missed
timing. Two devices with different output delays can agree
at a slower controller's sampling edges yet diverge at higher speeds.

## Pick an experiment

| Question | Command after setup | Inspect |
|---|---|---|
| Is a copy right before it replaces anything? | `python3 -m learn shadow` | What the copy got wrong, and the corrected copy |
| Can a referee choose the secret? | `python3 -m learn.challenge` | [Blind SPI swap](../examples/blind_swap/), frozen image and offline pin replay |
| Can the same learner recover trading rules? | `make -C examples/mystery_exchange demo` | [Two-order venue](../examples/mystery_exchange/), event histories and short client failures |
| What happens on SPI and I²C devices outside the quick example? | `python3 -m learn` | Device accounts, discovery limits, substitutions and negative controls |
| How do the original generated cases behave? | `python3 -m learn evaluate` | [160 archived cases](results/families.jsonl), now development data |
| How expensive are other strategies? | `python3 -m learn baselines` | Baseline methods on the lab devices |
| Where does capacity run out? | `python3 -m learn measure` | Table size and learner memory |

To export the learned flash state graph in Graphviz format, create a folder
with `graphs=$(mktemp -d)` and run `python3 -m learn swap --dot "$graphs"`.
The [account writer](account.py) reads that exported model; keep in mind
that a state diagram explains a mode, whereas the pin transcript shows
whether the compiled program actually reproduces it.

## Who knows what?

The learning pipeline keeps strict boundaries between the simulated target
and the host software:

1. **The lab owns the fixture.** [The jail wrapper](lab/jail.py) isolates
   the simulated board, ground-truth answers, and test controller from the
   learner. [The host session](host/session.py) receives the bus type,
   timing parameters, and query limits, plus a transport offering
   `load(image)` and `exchange(bytes, count)`.
2. **Proteus asks the questions.** [Probe programs](programs/) translate
   host requests into transactions on simulated SPI or I²C pins, returning
   channel 1 data and channel 2 status. The host never gets direct access to
   the fixture's internal registers.
3. **The host separates states.** [The classification tree](host/learner.py)
   groups histories that currently behave alike and can split a state when
   a continuation produces a different answer, while [the equivalence search](host/search.py)
   tries to break the current hypothesis within a query budget. Under a
   stronger framing and observability contract, [the read-window learner](host/framed.py)
   converges with fewer queries.
4. **The code generator checks hardware budgets.** [The SPI generator](host/clone_spi.py)
   and [the I²C generator](host/clone_i2c.py) use the learned behavior and
   the bus timing to compile a standalone table image. A model that fits easily in host
   RAM can still be refused if it exceeds 512 rows or misses a bus deadline.
5. **The controller grades the swap.** [The replacement harness](lab/replace.py)
   runs the same unmodified controller against both the original and the
   copy. [The blind challenge runner](challenge.py) adds a commitment step,
   freezing the model and image before revealing the referee's card.

The trading-venue demo reuses the exact same classification tree through a
[different adapter](../examples/mystery_exchange/inference.py): six abstract
requests stand in for SPI bytes, a stock UART image decodes replies, and a
[separate generator](../examples/mystery_exchange/silicon.py) compiles the
learned transitions into pin arbitration and serial responses.

## Reset and timing

Learned mode 0 SPI replacements map P0 to SCK, P1 to MOSI, P2 to MISO, P3 to
active-low CS, and P4 to active-low device reset. Note the distinction
between resets: P4 resets the emulated peripheral's state machine, whereas
`rst_n` resets Proteus itself and requires reloading the entire image.

To reset a learned SPI copy cleanly, hold P4 low for at least **1 µs**,
release it, and deselect CS before starting the next transfer. Every
generated SPI image reports its conservative timing bounds in core clocks in
`datasheet.txt` and `stats.spi_timing`, and all five bounds must be met
together:

| Limit | Measure between | Public 6 MHz image at 60 MHz |
|---|---|---:|
| `sck_period` | Successive rising SCK edges during a transfer | 10 clocks |
| `sck_half` | Adjacent SCK edges, both high and low phases | 5 clocks |
| `cs_trail` | Final SCK fall and CS rise | 2 clocks |
| `cs_high` | CS rise and next CS fall | 10 clocks |
| `cs_lead` | CS fall and first SCK rise | 10 clocks |

Because the final byte may still be moving through the decision pipeline
when CS rises, leave one minimum SCK period after CS rises to return to the
wait state and another after CS falls to drive the first output bit;
consecutive bytes inside a single selection can run back to back. The
[boundary verification suite](../test/learn/test_verification.py) checks
MISO data and output enable across eight clock phases using the IHP SRAM
models. That same ten-clock period yields 2.7 MHz on the 27 MHz FPGA
profile, and the lab tests both SPI and I²C at whichever core clock is
selected.

On current RTL, the [C input guard](../docs/isa.md#31-configuration-16-bytes-per-machine)
lets a selected SPI target wake from a wait even when SCK stops completely
(earlier revisions required deselecting CS to reset). The [reset tests](../test/learn/test_selected_reset.py)
sweep reset timing offsets at 5 and 6 MHz, while I²C replacement tests run
at 400 kHz for a 60 MHz core clock and 100 kHz for the 27 MHz profile.

## How far does a match go?

Active learning depends on a repeatable reset, deterministic behavior, and
observable differences between states. Any counterexample outside the
explored byte alphabet, sequence depth, or timing envelope can still break a
learned model. Although we can check a simulated fixture exhaustively
against its finite model, pin observations alone can never rule out a longer
hidden unlock sequence, so always report refusals and failures alongside
successes.

For reference, our first host implementation produced 106 exact copies, 15
refusals, and 39 wrong copies (accompanied by the same generic warning as
the exact ones): thirty-two hid unlock progress completely, and the other
seven had a bank switch whose effect only showed up on a later read. Those
39 failures are what motivated shadow mode. The [archived benchmark](lab/families.py)
preserves the original seed and checks the old host's digest; with full Git
history you can rerun it via `python3 -m learn evaluate --host first`, and
all historical caveats are recorded in [the original study](../notes/learn-it-become-it.md).

All results here are simulations. The host code stays within a MicroPython
subset, while the proposed [hardware board challenge](../examples/blind_swap/#a-live-challenge-with-separate-equipment)
runs the learner on a desktop and uses the Pico as transport. Because
probing sends arbitrary byte values and can erase or lock a device, only
ever point it at a disposable, resettable target.
