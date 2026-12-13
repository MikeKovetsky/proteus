# Mystery Exchange · Two fills or one fill twice?

**A client receives three 40-share fill messages. What position should it report?**
On the public venue the answer is 80. Two different executions have the same
quantity. A retransmission then carries the second execution’s identity again.

In this simulation Proteus first listens to the original venue, then takes
its place. A second Proteus moves the cancel by one clock at a time.
The client gets only the wire events. The [SPI swap](../blind_swap/) uses the
same learning infrastructure with a different device and bus.

![The second race on order 1 with the same MATCH edge and two CANCEL times.](../../docs/img/one-clock.svg)

[Download the public replay](../../docs/replays/mystery-exchange.html) and open
the file locally to inspect the captures without a simulator. The saved exchange includes the optional Qubx comparison.

## Try it

From the repository root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build),
run the public card.

```sh
source ~/oss-cad-suite/environment
make -C examples/mystery_exchange demo
```

Open the printed `replay.html` offline. Every slider position selects an
actual simulated capture. The figure above uses the second event in
`report.json` at `fork[16]` and `fork[17]`.

1. **Learn** reveals the two schedules. Order 1 has clips `40, 40, 20` and
   priorities `FCF`. Order 2 has `30, 50, 20` and `CFC`. Flip one SRAM bit
   to see a well-framed UART reply change from `24` to `25` hex.
2. **Swap** starts with the second cancel one clock late. Press **Tie**.
   Compare the second event and the final position below.
3. **Test** shows a shortest failing history for a planted fault. Each
   witness ran against both the original and its replacement.
4. **Qubx** appears after the [optional account check](#offline-qubx).
   Reverse the notifications to see which order status changes survive.

| Second cancel | First fill | Second race | Resend | Final cancel request | Shares bought |
|---|---|---|---|---|---:|
| Tied | `24` buys 40 | `56` cancels 60 | `56` | `00` already closed | 40 |
| One clock late | `24` buys 40 | `44` buys 40 | `44` | `72` cancels 20 | 80 |

```sh
make -C examples/mystery_exchange replay
make -C examples/mystery_exchange test
make -C examples/mystery_exchange random
```

Replay regenerates the comparison from the frozen image. The tests include
referee checks and failure controls. The last command picks a fresh secret,
as does `python3 -m examples.mystery_exchange`. Runs have separate directories
under `build/`. Replay and the account check default to the last successful
run there. To reproduce the public Qubx results, use the public run directory
explicitly or run the public demo last.

## Choose a private venue

A referee can create a card, retain the printed SHA-256 commitment, and run
the harness locally. The card is private until the reveal stage. Share the
evidence folder only after the run.

```sh
run=$(mktemp -d)
python3 -m examples.mystery_exchange prepare "$run/private.json"
python3 -m examples.mystery_exchange demo --card "$run/private.json" --out "$run/evidence"
python3 -m examples.mystery_exchange replay "$run/evidence"
```

The demo prints the venue commitment before querying and the frozen receipt
digest before reveal. To check an externally retained receipt, add
`--receipt HEX` to replay. Internal hashes alone cannot authenticate a
folder replaced in its entirety. The output directory must be new.

A [card](example.json) specifies two ordered partitions of 100 into three
positive multiples of 10. Each order has three priority choices. F means
fill wins a tie, C means cancel wins. A 128-bit nonce salts the commitment.
There are 36 choices of sizes per order and 64 combinations of priority,
or 82,944 possible rule sets. The public card is deliberately reproducible.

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

The [probe testbench](rtl/probe.sv) verifies all 20 clocks of each UART cell.
During discovery it transfers the ten sampled cells per frame to the
[receiver bridge](probe.py), which drives those levels on P1 at 20 clocks per
bit. This is a digital simulation bridge. There is no shared analog clock,
pad delay model or physical cable. The probe image receives the original's
replies. The learned image implements the exchange autonomously.

The [session adapter](inference.py) supplies six abstract inputs, three per
order. They mean cancel one clock earlier, both on the same clock, or cancel
one clock later. It contains no order decoder or card. The classification
tree uses repeated actions, distinguishing suffixes and every two-action
continuation from each discovered state. The parent supplies a reset for
each query. The isolated process receives no card, compiler, testbench or
access to internal registers. The original SPI learner source is unchanged.
The isolation checks are intended for auditable project code.

The compiler sees only the measured transition table. Each row selects a
successor and a byte for each input. The program counter holds progress.
A four-way branch observes both request pins each clock. A register holds the
last event for retransmission. The replay function is a specified transport
operation. The learner discovers the six race transitions, including the
winner of each tie. It never sends the winning choice to the replacement.

## Wire contract

CH0 accepts 0 to reset both buys, 1 or 2 to choose an order, and 3 to resend
the most recent event without advancing the venue. Before any event the
resend register is zero. The race generator observes ARMED and raises MATCH
at +32 clocks and CANCEL at +32 plus the requested offset. Negative offsets
mean cancel first. Measured from the first request at the pads, ARMED falls
four clocks later and the UART start bit follows three clocks after that.
This excludes host submission and serial transmission.

A cancel targets the current order revision. When a match wins it executes
one clip and makes the pending cancel stale. The rest stays live. When a
cancel wins it retires the entire unfilled remainder. Order 2 can progress
independently at any step. Only one race runs at a time.

| Bits | Event field |
|---|---|
| 7 | Order index, 0 for buy 1 and 1 for buy 2 |
| 6–5 | Per-order revision 1 through 3. Zero with zero low bits means already closed |
| 4 | Set for cancellation, clear for execution |
| 3–0 | Quantity in ten-share lots |

Only the immediately preceding event can be replayed. A fresh execution
has a new revision even if its quantity is unchanged.

## Find a short client failure

The [search](gateway.py) tries the six race inputs plus a resend.
There are `7 + 49 + 343 = 399` nonempty histories of up to three requests.
A counterexample is a sequence a client can replay. The public card exposes
these four deliberate mistakes, all with two replies.

| Fault | Bytes in hex | Correct | Faulty | Why it failed |
|---|---|---:|---:|---|
| Count every execution message | `24 24` | 40 | 80 | The same execution arrived twice |
| Count the first fill only | `24 44` | 80 | 40 | The order still had a live remainder |
| Deduplicate by quantity | `24 44` | 80 | 40 | Two revisions bought the same amount |
| Use one revision counter for both orders | `24 A3` | 70 | 40 | Revision 1 is valid independently for each buy |

A different card may have no equal-sized clips. Preserve that result if
the quantity-only fault has no witness.

## What was verified

* The public card needed 1,390 queries and 5,589 received UART bytes.
  The generated machine uses 261 of 512 rows, three TCAM rules and a
  2,117-byte load image.
* After reveal, an [independent arithmetic specification](equivalence.py)
  matches the abstract learned model over all 16 reachable pairs and all 96
  transitions. Canceling both balances yields 16 distinct two-byte signatures.
  This establishes minimality for the six-symbol model. The last-byte register
  is checked separately.
* In RTL, each of 16 states, two orders and 33 offsets is checked twice,
  with and without a retransmission. Both runs end with the two probes
  that identify the successor. Of 1,056 combinations, 960 use offsets never
  presented during learning. The coverage is finite and assumes discrete arrival times. Arbitrary RTL histories and asynchronous timing remain outside it.
* Both circuits run all 399 short histories. Each shortest failure is
  then reproduced separately. The replay register has its own checks.
* The public run compared 12,890 events over 2,548 sessions including the
  timing sweep, short histories, four witnesses and 33 variations of the
  second match. A negative control changed bit 32 of SRAM row 165. The
  replacement transmitted 25 hex instead of 24 hex. A timeout or malformed
  frame cannot satisfy the control.
* The [referee tests](test_referee.py) cover all 64 priority masks and all
  36 partitions per order by rotating both sets of inputs. The suite does
  not run the full 82,944-card cross product.

The experiment covers a deterministic family with known command framing,
two preloaded orders, discrete timings and fixed-size event bytes. The
reference and learner are developed in this repository. New secrets test
unseen configurations. Testing another designer's venue and running on
physical boards remain open.

## Offline Qubx

After the demo, use a separate Python 3.12 environment for optional packages.

```sh
qubx_env=$(mktemp -d)
uv venv --python 3.12 "$qubx_env/venv"
uv pip install --python "$qubx_env/venv/bin/python" 'qubx[connectors]==5.9.0'
make -C examples/mystery_exchange qubx QUBX_PYTHON="$qubx_env/venv/bin/python"
```

For a custom run, use `"$qubx_env/venv/bin/python" -m examples.mystery_exchange qubx "$run/evidence"`.
The adapter creates two accepted buys in a fresh simulated Qubx 5.9.0
account per history. It uses a synthetic LAB stock priced at $1, synthetic
times and no fees. It derives stable trade IDs from order and revision.
No live connectors, credentials or trades are involved.

A match on this wire implies a rejected cancel. The adapter emits both
notifications. A replay repeats them with their original IDs and times.
The two runs change delivery order while keeping the synthetic event times
fixed. Positions, executed quantities and deal counts matched in all 399
histories under each ordering. The [account tests](accounts_check.py)
also reverse the event timestamps independently. All four combinations
preserved positions, and the status-change counts followed delivery order.

For the public `24 24` case, a partial fill arrives during a pending cancel.
The rejection restores ACCEPTED. After the resend the status becomes
PARTIALLY_FILLED while position stays 40 and deal count stays one. Reversing
the two notifications leaves PARTIALLY_FILLED throughout. Replays changed
status in 40 of 399 histories in the first ordering and zero in the second.
This is an observation about the adapter and reducer together. These counts
do not measure real-market frequency or establish an upstream defect.

## Evidence files

The frozen receipt covers `queries.json`, `model.json`, `clone.fsm`, `clone.bin`,
`receiver.bin` and `racer.bin`. The card is revealed in `reveal.json`.
`report.json` includes the measured captures for every slider setting, all
399 short histories, witness traces, the mutation and aggregate hashes.
`report.sha256` checks its integrity. Replay reruns both circuits from the
frozen result without repeating discovery and compares the entire report.
`qubx.json` links the optional observation to its input report by digest.
The self-contained `replay.html` needs neither a server nor network access.
