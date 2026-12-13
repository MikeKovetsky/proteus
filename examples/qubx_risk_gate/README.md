# Qubx order gate · When is an order final?

A kill arrives halfway through the quantity byte. The receiver might decode
a valid but different quantity. **Can it still act on that order?** The
receiver in this simulation holds four tentative bytes and waits for a
fifth commit byte. A kill before the final authorization check prevents
commit. A later kill cannot recall an order already authorized.

## Reproduce the interrupted order

Run from the repository root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build).

```sh
source ~/oss-cad-suite/environment
make -C examples/qubx_risk_gate test
python3 examples/qubx_risk_gate/demo_tui.py --showcase
```

The [test suite](test_risk_gate.py) sweeps 1,024 kill offsets. The showcase
needs no interactive terminal. Run `make -C examples/qubx_risk_gate demo`
for the interactive version. Press **M** to interrupt byte four. Watch for
a single drop and no committed order, then rearm and try a cancel.

| Keys | Action |
|---|---|
| **N**, **X**, **F** | New order, cancel or excessive quantity |
| **R**, **W** | Repeated orders or wait for a refill |
| **K**, **M** | Toggle kill when supported or inject the simulated mid-byte kill |
| **Q** | Quit |

## What runs on the chip

The [program](risk_gate.fsm) uses 160 of 512 rows and a 1,325-byte image.
One machine classifies opcodes with three masked rules, checks quantity and
rate, and serializes the response. The other refills the three-order allowance
via P5 every 12,001 turns. Each gets a turn every two chip clocks.

Each fixed interval of 24,002 clocks permits **three NewOrder commits**.
If the allowance is exhausted when the opcode is checked, the gate rejects
the request immediately. An admitted order counts in the interval where
its trailer starts, even if a refill occurs during the four tentative bytes.
The two machines alternate. Sampling synchronized P5 two clocks after
the trailer starts includes a refill one clock before that start and
excludes one clock after. An aborted order costs no token.

A per-order limit alone cannot bound outstanding exposure. The
[Adversarial Exchange](../adversarial_exchange/#can-two-approved-buys-exceed-the-cap)
uses two pending buys to demonstrate why the host reserves quantity before
it receives a fill.

## Wire protocol v2

**Upgrade both endpoints together. A receiver that acts after four bytes is incompatible.**
Use 8N1, least-significant bit first, 20 chip clocks per bit. P0 receives
`[opcode, symbol, price_tick, quantity]`, each an unsigned byte. P1 idles high.

* Send one request at a time. There is no input queue while the gate transmits.
  Wait for the complete response or a timeout and idle line before sending again.
  The simulator allows 1,200 clocks after the request. The Pico bridge waits 200 µs.
* Buffer all four reply bytes. A **fifth byte of `00` with a valid stop bit** commits
  the reply. Accept exactly one complete reply in the request window. Discard the
  entire buffer on BREAK, framing error, timeout, unexpected length or wrong trailer.
  Wait for idle high through a stop bit before starting another request.
* P4 is active low. Hold it low until the gate acknowledges it on P3. A kill sampled
  before the final authorization check suppresses the trailer. During transmission
  the gate holds TX low for longer than a character to invalidate a partial byte.
  After authorization it finishes the trailer even if P4 falls. That order is final.
  A request that starts while disabled is drained and rejected even if P4 rises
  during its opcode. Finish that frame and wait for P3 to clear before retrying.
* The gate issues one terminal audit on host channel 1. A pass is issued when it
  starts the trailer. The [Python adapter](qubx_gate.py) also requires an exact
  request echo, the matching pass audit and no overflow. Keep draining the audit FIFO.
  This demo assumes a reliable request link. It has no sequence numbers, payload
  checksum or retransmission protocol.

| Request | Pass audit | Policy |
|---|---|---|
| `4f` NewOrder | `a0` | Reject quantity ≥128. At most three commits per fixed interval. |
| `58` Cancel | `a1` | Bypasses the rate and quantity checks. P4 still applies. |
| `48` Heartbeat | `a2` | Same bypass as Cancel. |

Drop codes are `e1` for rate, `e2` for kill, `e3` for an unknown opcode and `e4` for
quantity. P2 indicates rate limiting. P5 is reserved for communication between machines.

## What the timing measures

| Clock | 8N1 baud | Refill interval | One clock |
|---|---|---|---|
| 60 MHz simulation | 3,000,000 | ≈400 µs | 16.67 ns |
| 27 MHz Tang build | 1,350,000 | ≈889 µs | 37.04 ns |

At 60 MHz the simulated gap from the end of the last RX stop bit to the first TX
start bit is **7–8 clocks for NewOrder** and **3–4 for Cancel** across the two
arrival phases. Serialization adds 800 clocks for the request and at least 1,000
for a successful response, plus inter-byte gaps. The Pico bridge reports timing as
unavailable. Port 3 observes synchronized inputs and driven outputs. Its timestamps
refer to those observation points. A truncated trace contains only a continuous prefix.

The [kill sweep](test_risk_gate.py) submits `4f 01 82 0a` at one alignment. At offsets
0–815 from TX start it saw a drop and a 5–12 clock alert delay. At offsets 816–1023
it saw a committed original order and a 5–26 clock alert delay. At offset 700 the
old receiver could see quantity `fa`. The new decoder gets `4f 01 82`, a framing
error, one `e2` audit and no order. A cancel succeeds after rearming at every offset.

The [boundary tests](test_boundaries.py) also assert kill at every clock
of the first request byte on both machine phases, then rearm at acknowledgment.
They measure the trailer against the refill edge on P5 and verify that an
aborted transmission leaves all three tokens available.

For the experimental FPGA path see the [Pico wiring and bring-up guide](../../fpga/tang_nano_9k/WIRING.md).
The [Qubx integration proposal](https://github.com/xLydianSoftware/Qubx/pull/465)
is a separate project. An external adapter must implement this version of the reply
contract before use. All order tests here use a simulated receiver.
