# Adversarial Exchange · Change one row, reverse a tie

Suppose a trading gateway cancels a resting 100-share buy order and expects
a cancel acknowledgment at sequence number 4. The exchange replies with
sequence number 4. **Did the buy fill or cancel?**

Only the event type tells you. In this experiment, two simulated Proteus
chips replay that exact race under two tie-breaking policies that differ by
just one SRAM row. With identical arrival timing, one policy can fill all
100 shares while the other cancels them. This single-order setup isolates
the timing mechanism that the [learned two-order
venue](../mystery_exchange/) builds on.

## Run the experiment

From the repository root with the OSS CAD Suite active, run the demo, replay
check, and test suite:

```sh
source ~/oss-cad-suite/environment
make -C examples/adversarial_exchange demo
make -C examples/adversarial_exchange replay
make -C examples/adversarial_exchange test
```

Open the printed `build/replay.html` directly in a browser; all capture data
is embedded, and every slider position corresponds to a measured simulation
of both chips. Walk through four steps in the viewer:

1. Start with **Fill first**, **Sequence only**, and **Tie**. The exchange
   fills 100 shares, while the faulty gateway sees sequence 4, assumes its
   cancel won, and books zero; check the event type in the wire log to spot
   the mistake.
2. Switch to **Cancel first** and watch the exact same simultaneous inputs
   cancel the order instead. Then click **+** once. MATCH wins by one clock,
   and the missed fill reappears.
3. Choose **No deduplication** and click **Show smallest failure**. When the
   venue retransmits the same execution message, the gateway double-counts
   it and records 200 shares for a single 100-share fill.
4. Switch to **Reference**, which inspects the event type and deduplicates
   replays by order ID and sequence number. Run the [optional Qubx check](#offline-qubx)
   to add a fourth gateway implementation to the viewer.

## What changed

The [venue state machine](venue.fsm) samples both requests on the exact same
clock:

```text
race:   wait => MATCH & CANCEL: fill | MATCH: fill | CANCEL: cancel
```

Flipping only that first target to `cancel` reverses simultaneous
ties. The [compiler wrapper](venue.py) verifies the packed binaries and
confirms that only **row 15** changes. Sweeping 33 arrival offsets across
two replay modes and two policies yields **132 sessions**:

| First arrival | Fill priority | Cancel priority | Comparison |
|---|---|---|---|
| Cancel | Cancel | Cancel | 32 identical strict cases |
| Both | Fill | Cancel | 2 changed ties |
| Match | Fill | Fill | 32 identical strict cases |

Both planted gateway bugs now have reproducible examples: trusting the
sequence number alone misses 66 fills, and failing to deduplicate repeated
executions invents 33 phantom fills, whereas the reference ledger matches
all 132 sessions. These counts reflect this finite test grid rather than
real-market frequencies.

## Where the clocks come from

The harness instantiates two full Verilated Tiny Tapeout top-level chips
(each with functional IHP SRAM models) and loads them through the standard
nibble host link, with no RTL changes for this experiment.

| Program | Entries out of 512 | Image bytes | Job |
|---|---:|---:|---|
| [Race generator](racer.py) | 125 | 1,019 | Turn a single schedule byte into two timed edges |
| [Venue](venue.fsm), either policy | 100 | 826 | Accept one buy, arbitrate on every clock and serialize events |

Before each race, the host writes one schedule byte (0 through 32) to the
generator's channel 0, then sends three bytes to the venue's channel 0:
opcode `4f` (plain order) or `52` (order with final replay), followed by
order ID and quantity (each 1 through 255; the demo uses ID 7 and quantity
100).

| Pad | Driven by | Meaning |
|---|---|---|
| P0 | Generator | MATCH rises at clock +32 |
| P1 | Generator | CANCEL rises at clock +16 plus the schedule byte |
| P2 | Venue | ARMED rises at clock zero, after ACCEPT and both requests idle |
| P3, P4 | Venue | FILLED or CANCELED rises four clocks after the earlier request |
| P7 | Venue | Event stream, UART 8N1, LSB first, 20 clocks per bit |

The generator waits for a fresh ARMED edge, raises MATCH and CANCEL on
schedule, and holds both through the response (schedule codes 33 through 255
emit no edges). During arbitration, [bench.py](bench.py) steps both chips in
lockstep, forwards settled outputs to peer inputs before each rising edge,
checks both pin logs, and fast-forwards the long hold in bulk. Resolving
levels directly models an ideal synchronous link at the 60 MHz target clock
(16.67 ns per clock, 3 Mbaud UART). The four-clock verdict latency measures
first pad edge to verdict output including input synchronization, excluding
host commands and UART serialization; all figures are simulation results.

## Reading the wire

Each serialized event consists of four bytes (`sequence`, `type`,
`order ID`, and `quantity`), starting at sequence 3 for each session. In
replay mode, the venue repeats event 4 verbatim at the end (after the
late-cancel rejection if the order filled).

| Example bytes | Interpretation |
|---|---|
| `03 41 07 64` | A. Accepted order 7 for 100 shares |
| `04 45 07 64` | E. Executed all 100 shares |
| `05 49 07 00` | I. The cancel arrived too late |
| `04 43 07 64` | C. Canceled all 100 shares, the alternative to execution |
| `03 4a 07 00` | J. Invalid opcode, ID or quantity. No race follows |

[search.py](search.py) takes a wire-byte callback and sweeps both replay
modes across offsets from −16 through +16 (negative means CANCEL arrives
first), verifying legal event ordering on strict arrivals and inferring the
tie policy from the two tied runs. To pick a minimal counterexample over
this finite grid for a fixed order, it minimizes distance from the tie
first, drops replay when possible, and breaks remaining ties by signed
offset; each gateway runs on a fresh sweep, and every minimized witness is
re-executed on the chips to confirm identical pin edges, bytes, and
positions.

Separately, the [independent Icarus SystemVerilog oracle](oracle/exchange_tb.sv)
drives the venue without the generator chip, Python decoder, or gateway,
checking every clock of every UART bit across 134 races (including cancels
1,400 clocks late, six malformed orders, stale inputs, and mid-frame reset)
and verifying that a deliberately wrong tie expectation fails. The
[scheduler unit tests](test_racer.py) check all 256 input codes.

## Saved evidence

The default demo outputs `build/report.json`, `build/replay.html`, the
generated `racer.fsm`, and all three loadable binary images with their
SHA-256 digests recorded in the report. Timestamps in `pins` and `starts`
are measured relative to ARMED, with each entry logging a clock and resolved
8-bit pad value (a single clock may log two entries when local outputs and
peer inputs update together, with the last entry settled). Running `replay`
compiles the current sources to verify they match the saved binaries and
re-runs every session from scratch against the report; the HTML viewer is
strictly a display layer over that evidence.

To write a standalone capture into a temporary folder without running the
exposure check:

```sh
run=$(mktemp -d)
python3 -m examples.adversarial_exchange demo "$run/exchange"
python3 -m examples.adversarial_exchange replay "$run/exchange"
```

## Can two approved buys exceed the cap?

The Makefile demo also sends two 60-share buys (plus oversize and kill
negative controls) through the [order risk gate](../qubx_risk_gate/). If a
host queues both approved orders before any fill arrives under a 100-share
cap, checking only filled shares allows 120 shares through, whereas
reserving pending order quantities blocks the second buy and holds exposure
at 60. The simulated venue settles one order at a time, and both the order
queue and portfolio cap live on the host.

## Offline Qubx

After generating the demo, you can replay its 132 captured sessions through
Qubx inside a separate temporary Python 3.12 virtual environment so the
extra dependencies stay outside the repository:

```sh
qubx_env=$(mktemp -d)
uv venv --python 3.12 "$qubx_env/venv"
uv pip install --python "$qubx_env/venv/bin/python" 'qubx[connectors]==5.9.0'
make -C examples/adversarial_exchange qubx QUBX_PYTHON="$qubx_env/venv/bin/python"
```

This target runs five integration tests, re-decodes every saved pin trace
(checking ARMED, request pulses, verdict and release timing, UART bytes, and
start clocks), recomputes all three gateway ledgers and minimal witnesses,
and feeds all 396 events through Qubx's unmodified `SimulatedAccountManager`.
It verifies final position, order status, and deal count across all 132
sessions, writes `build/qubx.json` bound to the report digest, and injects
Qubx into the HTML viewer (rerun this step whenever a fresh demo regenerates
the base HTML).

The [adapter](qubx_replay.py) creates a fresh account per buy with a
synthetic LAB stock at $1, zero fees, synthetic timestamps, and stable trade
IDs derived from order ID and sequence. It tracks pending cancel locally
before event 4 and forwards every repeated event. Qubx 5.9.0 matched all
sessions here with no live connectors or credentials; note that this test
covers only a single order, one full fill or cancel, and at most one replay,
leaving partial fills, order-book depth, network transport, and physical
hardware untested.
