# Learn a device, work beside it, then replace it

Host software questions a device through Proteus and writes a program that
should behave the same. Two tests follow. First the copy works **beside** the
original, which keeps answering, and the chip compares the two. Then the
original comes out and the **same controller** talks to the copy alone.

Work from the repository root, with a full checkout and the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build).

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
```

## Let the copy work beside the original

```sh
python3 -m learn shadow
```

Both devices in this run hide a page behind a sequence of commands, and give
no sign of progress. Questions miss it, so the first copy is wrong. Then:

1. The device goes back to work. The copy runs in the chip, but its answers
   go to P5, which is wired to nothing.
2. The chip compares P5 with each bit the device sends, up to the first
   difference in a transaction. It sends the host the conversation as it
   happens.
3. The controller opens the hidden page. The chip reports a mismatch in that
   transaction. The controller already has the right answer, from the device.
4. The host adds the conversation since the device's last reset to the
   learner's `seen` list. The learner asks it again, cuts it to a short tail
   that still goes wrong, and builds on that.
5. The next copy goes back beside the device.

[`host/shadow.py`](host/shadow.py) writes the monitors and decodes what they
send. On SPI the copy, the comparison and the recorder are three machines, so
the copy decides 20 million times a second instead of 60 and the bus can run
at up to 2 MHz. On I²C one machine compares and records. That leaves room for
400 kHz, or 100 kHz where the copy has a long decision. The monitors add
up to 40 rows on SPI and 83 to 92 on I²C.

**On 160 devices** seeded from [the commit that ran](https://github.com/MikeKovetsky/proteus/commit/1bbfed363802cf09d7fc68a01b92e0fe139d3bff):

| Devices | Exact after asking | Exact after working beside | Refused | Wrong at the end |
|---|---:|---:|---:|---:|
| 128 with nothing fully hidden | 127 | 127 | 1 | 0 |
| 32 with a hidden sequence | 0 | 32 | 0 | 0 |

The [rows](results/shadow.jsonl) name every device, and `--draw 16 HASH`
repeats the run. An [earlier draw](results/shadow-first.jsonl) from `1772161`
came before a review fixed the host's recording. The [learner's own score](results/fresh.jsonl)
on 160 more devices, seeded from `8f57404`, was 123 exact and 5 refused of the
ordinary 128. The [write-up](../WRITEUP.md#2-how-do-we-know-the-copy-is-right)
has the families, the counters and the limits.

**When it stays quiet, that only covers what the controller did.** The run
ends with two cases that must fail safely. A controller that never opens the
hidden page leaves a wrong copy unflagged. A host that reads too slowly loses
bytes, the chip says so with OVERFLOW, and that recording is dropped. Neither
changes an answer on the bus.

What it needs:

* The device's reset on P4, returning it to the same state every time.
* On I²C, no other target on the bus. On SPI, other devices may share the
  wires, because the comparison stops while CS is high.
* A host that spends no more than about 2 µs on a byte at 2 MHz.
* The timing in the result's `shadow.spi_timing`. It is three times the
  replacement's own, because three machines share the clock.
* On the 27 MHz [FPGA board](../fpga/tang_nano_9k/WIRING.md#working-beside-the-original),
  SPI at 900 kHz or below. I²C needs the chip's 60 MHz. In simulation at
  that clock, the first four devices of each SPI family above ended exact,
  [20 of 20](results/shadow-board-clock.jsonl), after four wrong copies were
  flagged and corrected.
* The bus to itself to correct a copy. In the public run that took 3 to 14
  seconds of chip time.

## Replace the flash

```sh
python3 -m learn swap
```

The controller discovers an unexpected status bit. Each row is a separate
SPI transaction, with chip select released between rows.

| MOSI in hex | What to look for |
|---|---|
| `06` | Enable writes |
| `5E` | Enter a hidden mode |
| `05 00` | The status read now returns `FF 80` |

In the public run the host inferred 51 states and compiled 204 rows with
eight masked rules. The shipped 5 MHz controller matched 29 transactions
against a second Proteus running that program. An empty socket, a changed
byte and a changed comparison failed. At 10 MHz the fixture still passed
and the replacement missed the timing. The two devices can have different
output delays and still agree at a slower controller’s sampling edges.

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

For a flash state graph, create a directory with `graphs=$(mktemp -d)`
and run `python3 -m learn swap --dot "$graphs"`. The [account writer](account.py)
uses the exported model. A graph can explain a mode while the transcript
shows whether the compiled program actually reproduces it.

## Who knows what?

1. **The lab owns the fixture.** [Isolation](lab/jail.py) separates the
   simulated board, expected answers and controller from the project’s
   learner. The [session](host/session.py) gets the bus, timing and search
   limits. Its link can `load(image)` and `exchange(bytes, count)`.
2. **Proteus asks questions.** [Probe programs](programs/) turn host
   requests into transactions on simulated SPI or I²C pins. The host gets
   channel 1 replies and channel 2 status. It has no register access to
   the fixture.
3. **The host distinguishes histories.** The [classification tree](host/learner.py)
   groups histories that currently behave alike. When a continuation
   produces a different answer, it can split a state. The [search](host/search.py)
   tries to falsify the current model within a budget. The optional
   [read-window method](host/framed.py) spends fewer queries under a
   stronger framing and observability contract.
4. **The generator budgets the reply.** [SPI](host/clone_spi.py) and
   [I²C](host/clone_i2c.py) use the observed behavior and bus timing to
   produce a standalone image. A model can fit in host memory and still
   exceed 512 rows or miss a response deadline.
5. **The controller tests the swap.** The [replacement harness](lab/replace.py)
   runs the original controller against both devices. The [blind challenge](challenge.py)
   also freezes a model and image before revealing the referee’s card.

The exchange reuses the classification tree through a [different adapter](../examples/mystery_exchange/inference.py).
Six abstract requests replace SPI symbols. A stock UART program decodes
replies. A [different generator](../examples/mystery_exchange/silicon.py)
turns the learned transitions into pin arbitration and serial responses.

## Reset and timing

The learned mode 0 SPI targets use P0 SCK, P1 MOSI, P2 MISO, P3 active-low
CS and P4 active-low device reset. P4 resets the emulated device.
`rst_n` resets Proteus itself and requires reloading the image.

Hold P4 low for at least **1 µs**, release it and deselect before the next
transaction. Each SPI image reports conservative timing limits in core
clocks in `datasheet.txt` and `stats.spi_timing`. Observe all five together.

| Limit | Measure between | Public 6 MHz image at 60 MHz |
|---|---|---:|
| `sck_period` | Successive rising SCK edges during a transfer | 10 clocks |
| `sck_half` | Adjacent SCK edges, both high and low phases | 5 clocks |
| `cs_trail` | Final SCK fall and CS rise | 2 clocks |
| `cs_high` | CS rise and next CS fall | 10 clocks |
| `cs_lead` | CS fall and first SCK rise | 10 clocks |

The final byte may still be in the decision path when CS rises. Leave
one minimum SCK period to return to the selection wait and another after
selection to drive the new first bit. Bytes under one selection can run
back to back. The [boundary tests](../test/learn/test_verification.py)
check MISO data and output enable across eight phases with the IHP SRAM
models. The same ten-clock period gives 2.7 MHz on the 27 MHz profile.
The lab uses the selected core clock for both SPI and I²C verification.

On current RTL the [C input guard](../docs/isa.md#31-configuration-16-bytes-per-machine)
wakes selected waits even when SCK stops. Older revisions require deselection
for reset. The [reset tests](../test/learn/test_selected_reset.py) vary the
offset at 5 and 6 MHz. I²C replacement tests cover 400 kHz at a 60 MHz
core clock and 100 kHz on the 27 MHz profile.

## How far does a match go?

A reproducible reset, deterministic replies and observable differences are
essential. A counterexample outside the explored alphabet, depth or timing
can invalidate a model. A fixture can be compared exactly within its finite
model. Pin observations alone cannot exclude a longer hidden sequence.
Preserve refusals and failures when reporting a result.

The first host produced 106 exact copies, 15 refusals and 39 incorrect
copies with the same general warning that accompanied correct results.
Thirty-two hid progress entirely. The other seven had a bank switch whose
effect only appeared on a later read. Those failures are why the copy now
works beside the device first. The [archive](lab/families.py)
preserves the first seed and checks the old host digest. To rerun it, use `python3 -m learn evaluate --host first`
with full Git history. Historical numbers and qualifications remain in
the [original study](../notes/learn-it-become-it.md).

All examples above run in simulation. The host library uses a MicroPython
subset. The proposed [board challenge](../examples/blind_swap/#a-live-challenge-with-separate-equipment)
runs the learner on a desktop and uses the Pico as transport. Probing sends
arbitrary byte values and can erase or lock a device. Use only a disposable,
resettable target.
