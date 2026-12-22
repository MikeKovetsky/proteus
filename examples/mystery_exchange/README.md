# Mystery Exchange · Two fills or one fill twice?

**Suppose a client receives three 40-share fill messages. What position
should it report?** On the public venue here, the right answer is 80: two
distinct executions happen to be 40 shares each, and the third message is a
retransmission of the second execution.

In this simulation, Proteus first listens to the original venue, then takes
its place, while a second Proteus shifts cancel arrivals one clock at a
time. The client sees only the wire events. Under the hood, this uses the
same learning infrastructure as the [blind SPI swap](../blind_swap/) with a
different device and bus.

![The second race on order 1 with the same MATCH edge and two CANCEL times.](../../docs/img/one-clock.svg)

To explore the captures without running a simulator, [download the public
replay](../../docs/replays/mystery-exchange.html) (which includes the
optional Qubx panel) and open it locally in a browser.

## Try it

Run the public card from the repository root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
active:

```sh
source ~/oss-cad-suite/environment
make -C examples/mystery_exchange demo
```

Open the printed `replay.html` offline; every slider position displays an
actual simulated capture (the diagram above plots the second event from
`report.json` at `fork[16]` and `fork[17]`):

1. **Learn** displays the recovered schedules: order 1 has clip sizes
   `40, 40, 20` with tie priorities `FCF`, and order 2 has `30, 50, 20` with
   `CFC`. Flip one SRAM bit to watch a well-framed UART reply change from
   `24` to `25` hex.
2. **Swap** starts with the second cancel one clock late; click **Tie** to
   compare the second event and final share count in the table below.
3. **Test** displays a minimal failing history for each planted client bug,
   run against both the original venue and the Proteus replacement.
4. **Qubx** appears once you run the [optional account
   check](#offline-qubx), letting you reverse notification delivery order to
   see which order status changes survive.

| Second cancel | First fill | Second race | Resend | Final cancel request | Shares bought |
|---|---|---|---|---|---:|
| Tied | `24` buys 40 | `56` cancels 60 | `56` | `00` already closed | 40 |
| One clock late | `24` buys 40 | `44` buys 40 | `44` | `72` cancels 20 | 80 |

Additional targets replay from the frozen binary, run the test suite
(including referee checks and negative controls), or pick a fresh random
venue secret:

```sh
make -C examples/mystery_exchange replay
make -C examples/mystery_exchange test
make -C examples/mystery_exchange random
```

Plain `python3 -m examples.mystery_exchange` also draws a random secret.
Each run writes to its own folder under `build/`, and replay and the Qubx
check default to the latest successful run there, so pass the public folder
explicitly or run the public demo last if you want the public Qubx numbers.

## Choose a private venue

A referee can generate a private venue card, save its SHA-256 commitment,
and run the entire challenge locally, keeping the card hidden until reveal
and sharing the evidence folder only after the run:

```sh
run=$(mktemp -d)
python3 -m examples.mystery_exchange prepare "$run/private.json"
python3 -m examples.mystery_exchange demo --card "$run/private.json" --out "$run/evidence"
python3 -m examples.mystery_exchange replay "$run/evidence"
```

The demo prints the venue commitment before sending any queries and prints
the frozen receipt digest before revealing the card. Pass `--receipt HEX` to
replay to verify against an externally saved digest (internal hashes alone
cannot catch a wholesale folder replacement), and always use a new output
directory.

Each [card](example.json) defines two ordered partitions of 100 into three
positive multiples of 10 (36 choices per order) plus three tie priorities
per order (F = fill wins, C = cancel wins; 64 combinations in all), giving
82,944 possible rule sets. A 128-bit nonce salts the commitment. The public
card is fixed for reproducibility.

## What actually runs

| Stage | Device or code | Observable interface |
|---|---|---|
| Original | Independent [SystemVerilog venue](rtl/venue.sv) running in Icarus | Order command, match and cancel pins, ARMED and UART TX |
| Probe | Stock [3 Mbaud program](../../bakeoff/cand_table/programs/uart_3m.fsm) on a Verilated Proteus | Sampled 8N1 cells on P1, decoded bytes on channel 1 |
| Discovery | [SPI project's learner](../../learn/host/learner.py) inside the [restricted child](../../learn/lab/jail.py) | Only reset-and-query sequences over six input symbols and opaque replies |
| Replacement | [Compiled program](silicon.py) on a fresh Proteus | CH0 commands, P0 MATCH, P1 CANCEL, P2 ARMED and P7 UART TX |
| Timing | A second Proteus running the [race generator](../adversarial_exchange/racer.py) | A schedule byte goes in. Two precisely spaced pad edges come out |
| Verification | [Same requested schedules](verify.py) on the original and replacement | UART events, measured race timing, replay and successor behavior |
| Clients | [Offline ledgers](gateway.py) and optional [Qubx adapter](accounts.py) | Captured event bytes |

[rtl/probe.sv](rtl/probe.sv) checks all 20 clocks of every UART bit cell and
passes each frame's ten sampled cells across [probe.py](probe.py), which
drives P1 at 20 clocks per bit into the Verilated Proteus running the stock
UART receiver. Note that this is a digital simulation bridge with no shared
analog clock, pad-delay model, or physical cable: the probe image decodes
the original venue's replies, and the learned image then implements the
venue autonomously.

[inference.py](inference.py) exposes six abstract query symbols (three per
order: cancel one clock early, tied, or one clock late) with no order
decoder or access to the card. The unchanged SPI classification-tree learner
runs inside the isolated child process, which receives no card, compiler,
testbench, or access to internal registers. It uses repeated actions,
distinguishing suffixes, and all two-action continuations from each state,
while the parent resets the venue before each query (these isolation guards
are designed for auditable project code).

The venue compiler consumes only the measured transition table: each row
maps every input to its successor and a reply byte, the program counter
holds progress, a four-way branch samples both request pins on every clock,
and a register holds the most recent event byte for retransmission (since
replay is part of the transport contract). The learner infers all six race
transitions, including the winner of each tie, and never sends the winning
choice to the replacement.

## Wire contract

Channel 0 takes four single-byte commands: 0 resets both buys, 1 or 2
selects an order for a race, and 3 resends the latest event byte without
advancing state (returning zero before any event occurs). On seeing ARMED,
the race generator raises MATCH at +32 clocks and CANCEL at +32 plus the
offset (negative means cancel first). Four clocks after the first pad edge,
ARMED drops, followed three clocks later by the UART start bit. This
excludes host submission and serial transmission time.

Each cancel targets the current revision of its order: if MATCH wins, one
clip fills, the pending cancel goes stale, and the remainder stays open; if
CANCEL wins, the entire remaining balance retires. Order 2 advances
independently, though only one race executes at a time.

| Bits | Event field |
|---|---|
| 7 | Order index, 0 for buy 1 and 1 for buy 2 |
| 6–5 | Per-order revision 1 through 3. Zero with zero low bits means already closed |
| 4 | Set for cancellation, clear for execution |
| 3–0 | Quantity in ten-share lots |

Only the immediately preceding event can be retransmitted, and each new
execution bumps its revision number even when its clip size repeats.

## Find a short client failure

[gateway.py](gateway.py) enumerates all `7 + 49 + 343 = 399` nonempty
sequences of up to three requests (the six race inputs plus resend) to find
minimal replayable counterexamples. On the public card, all four planted
client accounting bugs fail in just two replies:

| Fault | Bytes in hex | Correct | Faulty | Why it failed |
|---|---|---:|---:|---|
| Count every execution message | `24 24` | 40 | 80 | The same execution arrived twice |
| Count the first fill only | `24 44` | 80 | 40 | The order still had a live remainder |
| Deduplicate by quantity | `24 44` | 80 | 40 | Two revisions bought the same amount |
| Use one revision counter for both orders | `24 A3` | 70 | 40 | Revision 1 is valid independently for each buy |

On a custom card with no repeated clip sizes, the quantity-deduplication bug
naturally has no witness; preserve that outcome if it occurs.

## What was verified

* Discovery on the public card took 1,390 queries and 5,589 UART bytes,
  compiling into 261 of 512 SRAM rows, three TCAM rules, and a 2,117-byte
  image.
* After reveal, an [independent arithmetic specification](equivalence.py)
  matches the abstract learned model across all 16 reachable state pairs and
  all 96 transitions; canceling both balances yields 16 unique two-byte
  signatures, proving minimality for the six-symbol model (the resend
  register is checked separately).
* In RTL, every combination of 16 states, two orders, and 33 arrival offsets
  is checked twice (with and without resend), ending with two probes that
  identify the resulting state. Of those 1,056 combinations, 960 use arrival
  offsets never seen during learning. Note that coverage stays finite and
  assumes discrete clock arrivals, leaving arbitrary histories and
  asynchronous timing outside its scope.
* Both circuits execute all 399 short histories, and each minimal client
  counterexample is then reproduced separately. The replay register has its
  own checks.
* Across the timing sweep, short histories, four witnesses, and 33
  variations of the second match, the public run compared 12,890 events over
  2,548 sessions. As a negative control, flipping bit 32 of SRAM row 165
  made the replacement emit 25 hex instead of 24 hex (timeouts or framing
  errors do not pass the control).
* [test_referee.py](test_referee.py) exercises all 64 priority masks and all
  36 partitions per order by rotating both sets, without running the full
  82,944-card cross product.

Keep the boundaries clear: this setup covers a deterministic family with
known framing, two preloaded orders, discrete timings, and one-byte events,
with both reference venue and learner built in this repo. New secrets test
unseen parameters, while testing an external designer's venue and running on
physical hardware remain open.

## Offline Qubx

After running the demo, replay the captured histories through Qubx in a
separate temporary Python 3.12 virtual environment:

```sh
qubx_env=$(mktemp -d)
uv venv --python 3.12 "$qubx_env/venv"
uv pip install --python "$qubx_env/venv/bin/python" 'qubx[connectors]==5.9.0'
make -C examples/mystery_exchange qubx QUBX_PYTHON="$qubx_env/venv/bin/python"
```

For a custom directory, run
`"$qubx_env/venv/bin/python" -m examples.mystery_exchange qubx "$run/evidence"`.
For each history, the adapter opens a fresh simulated Qubx 5.9.0 account
with two accepted buys of a synthetic $1 LAB stock, zero fees, synthetic
timestamps, and stable trade IDs from order and revision, with no live
connectors, credentials, or real trades.

Because a match on this wire implies a rejected cancel, the adapter emits
both notifications and repeats them on resend with their original IDs and
timestamps. Two runs reverse the delivery order while holding timestamps
fixed, and positions, filled quantities, and deal counts matched in all 399
histories under each ordering; [accounts_check.py](accounts_check.py) also
flips timestamps independently, showing all four combinations preserve
positions while status changes track delivery order.

In the public `24 24` sequence, a partial fill arrives while a cancel is
pending: the cancel rejection sets status back to ACCEPTED, and the resend
moves it to PARTIALLY_FILLED (while position stays 40 and deal count stays
one). Reversing notification order keeps status at PARTIALLY_FILLED
throughout. Across all 399 histories, replays altered order status in 40
histories under the first ordering and zero under the second. This reflects
the combined behavior of our adapter and Qubx's reducer; the counts do not
measure real-market frequency or establish an upstream bug.

## Evidence files

The frozen receipt hashes `queries.json`, `model.json`, `clone.fsm`,
`clone.bin`, `receiver.bin`, and `racer.bin`. After reveal, `reveal.json`
records the card, `report.json` stores all slider captures, 399 short
histories, witnesses, the bit-flip control, and aggregate hashes (checked by
`report.sha256`), replay reruns both circuits from the frozen binaries to
verify the entire report without re-learning, `qubx.json` binds optional
Qubx results to the report digest, and `replay.html` runs completely offline.
