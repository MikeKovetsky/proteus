# Adversarial Exchange · Change one row, reverse a tie

A gateway cancels a resting 100-share buy. It expects a cancel acknowledgement
at sequence 4. The venue sends sequence 4. **Did the buy fill?**

The event type decides. Two simulated Proteus chips let us repeat this race
under two policies that differ in one SRAM row. With the same input timing,
one policy can fill 100 shares while the other cancels them all. This
single-order experiment isolates the timing mechanism used by the
[learned two-order venue](../mystery_exchange/).

## Run the experiment

From the repository root with the OSS CAD Suite installed, run

```sh
source ~/oss-cad-suite/environment
make -C examples/adversarial_exchange demo
make -C examples/adversarial_exchange replay
make -C examples/adversarial_exchange test
```

Open the printed `build/replay.html` locally. All data is embedded. Every
slider position selects a measured run of two simulated chips.

1. Start with **Fill first**, **Sequence only**, and **Tie**. The exchange
   reports 100 shares. The gateway sees sequence 4, assumes a successful cancel
   and records zero. Read the event type in the wire log to find the mistake.
2. Switch to **Cancel first**. The same two arrivals now cancel the order.
   Press **+** once. The match wins by one clock and the missing fill returns.
3. Select **No deduplication** and **Show smallest failure**. The venue sends
   the same execution twice. The gateway records 200 shares for one 100-share fill.
4. Select **Reference**. It checks the type and recognizes a replay by order
   and sequence. Use the [optional Qubx check](#offline-qubx) to add a fourth gateway.

## What changed

The [venue program](venue.fsm) tests both requests on the same clock.

```text
race:   wait => MATCH & CANCEL: fill | MATCH: fill | CANCEL: cancel
```

Change only the first target to `cancel`. The [compiler wrapper](venue.py)
checks the packed programs. Only **row 15** differs. The grid has 33
offsets, two replay settings and two policies, for **132 sessions**.

| First arrival | Fill priority | Cancel priority | Comparison |
|---|---|---|---|
| Cancel | Cancel | Cancel | 32 identical strict cases |
| Both | Fill | Cancel | 2 changed ties |
| Match | Fill | Fill | 32 identical strict cases |

Both planted faults now have reproducible examples. Trusting sequence alone
misses 66 fills. Booking a repeated execution twice creates 33 extra fills.
The reference ledger handles all 132 sessions. The counts describe this
grid of tests, with no estimate of real-market frequency.

## Where the clocks come from

The host programs two Verilated instances of the complete Tiny Tapeout top,
each with its own functional IHP SRAMs, through the ordinary nibble interface.
There are no changes to the RTL for this experiment.

| Program | Entries out of 512 | Image bytes | Job |
|---|---:|---:|---|
| [Race generator](racer.py) | 125 | 1,019 | Turn a single schedule byte into two timed edges |
| [Venue](venue.fsm), either policy | 100 | 826 | Accept one buy, arbitrate on every clock and serialize events |

On channel 0, preload the generator with one byte from 0 through 32, then
send the venue three bytes. The first is `4f` for an order or `52` for an
order with a final replay. The second is the order ID and the third is the
quantity, both from 1 through 255. The demo uses ID 7 and quantity 100.

| Pad | Driven by | Meaning |
|---|---|---|
| P0 | Generator | MATCH rises at clock +32 |
| P1 | Generator | CANCEL rises at clock +16 plus the schedule byte |
| P2 | Venue | ARMED rises at clock zero, after ACCEPT and both requests idle |
| P3, P4 | Venue | FILLED or CANCELED rises four clocks after the earlier request |
| P7 | Venue | Event stream, UART 8N1, LSB first, 20 clocks per bit |

The generator waits for a fresh arm, raises each request and holds both through
the response. Codes 33 through 255 produce no edges. The [bridge](bench.py)
advances the two tops together during arbitration, passes output levels to peer
inputs before the next rising edge and checks both pin logs. It advances the
long hold in a block. The resolved input levels model an ideal synchronous link.
The target clock is 60 MHz, so one clock is 16.67 ns and UART runs at 3 Mbaud.
Four clocks measures the first pad edge to verdict, including synchronization.
It excludes host commands and serial transmission. These are simulation results.

## Reading the wire

Each event has four bytes, in order `sequence`, `type`, `order ID`, `quantity`.
Sequences start at 3 for each independent session. The replay variant repeats
event 4 verbatim at the end, after a late cancel rejection if there was a fill.

| Example bytes | Interpretation |
|---|---|
| `03 41 07 64` | A. Accepted order 7 for 100 shares |
| `04 45 07 64` | E. Executed all 100 shares |
| `05 49 07 00` | I. The cancel arrived too late |
| `04 43 07 64` | C. Canceled all 100 shares, the alternative to execution |
| `03 4a 07 00` | J. Invalid opcode, ID or quantity. No race follows |

The [search](search.py) receives a callable returning wire bytes. It checks both
replay settings at each offset from −16 through +16. Negative means the cancel
arrives first. It checks the legal event sequence for every strict ordering and
infers the venue's tie policy from the two tied traces. It minimizes distance
from the tie first, removes replay if possible, then breaks any remaining tie
by signed offset. The minimum is over this finite grid for a fixed order.
Every gateway runs on a fresh sweep. A minimized witness runs once more on
the chips and must reproduce the same pin transitions, bytes and position.

The [independent Icarus oracle](oracle/exchange_tb.sv) drives the venue without
the generator, Python decoder or gateway. It checks every clock of every
UART bit across 134 races, including cancels 1,400 clocks late, six malformed
orders, stale inputs and a mid-frame reset. An intentionally incorrect tie
expectation must fail. The [scheduler tests](test_racer.py) cover all 256 codes.

## Saved evidence

The default run writes `build/report.json`, `build/replay.html`, the generated
`racer.fsm` and three loadable binaries with SHA-256 digests in the report.
Times in `pins` and `starts` are relative to ARMED. Each pin record holds the
clock and the resolved eight-bit pad value. A clock can have two records when
the local outputs and peer inputs change together. The last value is settled.
`replay` checks the saved programs against the current compiler and compares
a complete fresh run against the report. The HTML is a view of the evidence.

For a separate run directory without the exposure experiment, use

```sh
run=$(mktemp -d)
python3 -m examples.adversarial_exchange demo "$run/exchange"
python3 -m examples.adversarial_exchange replay "$run/exchange"
```

## Can two approved buys exceed the cap?

The Makefile demo also sends two 60-share buys through the existing
[order gate](../qubx_risk_gate/), plus oversize and kill controls. A host
queues both approved orders before any execution reports. With a cap of 100,
checking filled shares alone admits 120. Reserving pending quantities blocks
the second buy and leaves 60. The simulated venue settles one order at a time.
The queue and the portfolio rule live on the host.

## Offline Qubx

After generating the demo, use a separate Python 3.12 environment for the
optional dependencies. Run from the repository root. The temporary directory
keeps the extra packages outside the project.

```sh
qubx_env=$(mktemp -d)
uv venv --python 3.12 "$qubx_env/venv"
uv pip install --python "$qubx_env/venv/bin/python" 'qubx[connectors]==5.9.0'
make -C examples/adversarial_exchange qubx QUBX_PYTHON="$qubx_env/venv/bin/python"
```

The command runs five integration tests and re-decodes each saved pin
capture. It checks ARMED, both request pulses, verdict and release timing,
UART bytes and start clocks against the reported race. It recomputes the
three gateway ledgers and shortest witnesses before passing all 396 events
through Qubx's unmodified `SimulatedAccountManager`. It checks the position, final order
status and deal count for all 132 sessions. It writes `build/qubx.json` with
the report digest and each reducer result, then adds Qubx to the HTML selector.
Recording a new demo regenerates the base HTML. Run the optional check again
to attach Qubx results to that capture.

The [adapter](qubx_replay.py) uses a fresh account per buy, a synthetic LAB
stock priced at $1, zero fees and synthetic times. It uses order ID and
sequence to assign a stable trade ID. The pending cancel is local before
event 4. The adapter forwards every repeated event. Qubx 5.9.0 matched all
sessions here. No live connectors or credentials are used. This experiment
covers one order, one full fill or cancel, and at most one replay. Partial
fills, book depth, network transport and physical hardware remain untested.
