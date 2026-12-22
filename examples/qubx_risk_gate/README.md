# Qubx order gate · When is an order final?

Suppose a kill arrives halfway through an order's quantity byte on a serial
link: a naive receiver might still decode a valid but different quantity.
**Can it act on that partial order?** In this simulated order gate, the
receiver buffers the first four bytes tentatively and waits for a fifth
commit byte before acting: any kill sampled before the final authorization
check aborts the commit, while a kill arriving afterward cannot recall an
already-authorized order.

## Reproduce the interrupted order

Run the kill-timing sweep and non-interactive showcase from the repository
root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
active:

```sh
source ~/oss-cad-suite/environment
make -C examples/qubx_risk_gate test
python3 examples/qubx_risk_gate/demo_tui.py --showcase
```

[test_risk_gate.py](test_risk_gate.py) sweeps 1,024 kill offsets. For the
interactive terminal view, run `make -C examples/qubx_risk_gate demo`, press
**M** to assert a mid-byte kill on byte four, verify a single drop with zero
committed orders, and then rearm and test a cancel:

| Keys | Action |
|---|---|
| **N**, **X**, **F** | New order, cancel or excessive quantity |
| **R**, **W** | Repeated orders or wait for a refill |
| **K**, **M** | Toggle kill when supported or inject the simulated mid-byte kill |
| **Q** | Quit |

## What runs on the chip

[risk_gate.fsm](risk_gate.fsm) uses 160 of Proteus's 512 rows in a
1,325-byte image split across two alternating machines (each getting one
turn every two clocks). The first machine classifies opcodes with three
masked rules, enforces quantity and rate limits, and serializes replies; the
second pulses a three-order token refill over P5 every 12,001 turns.

Each fixed 24,002-clock interval allows at most **three NewOrder commits**.
If no tokens remain when an opcode is checked, the gate rejects the order
immediately. Every admitted order consumes a token from the interval in
which its commit trailer begins, even if a refill arrives during the four
tentative bytes. The two machines alternate, and synchronized P5 is sampled
two clocks after the trailer starts, so a refill one clock before trailer
start counts while one clock after does not; aborted orders never spend a
token.

Remember that a per-order quantity cap cannot by itself bound outstanding
exposure; see the [Adversarial
Exchange](../adversarial_exchange/#can-two-approved-buys-exceed-the-cap) for
how two pending buys exceed a cap unless the host reserves pending quantity
before fills return.

## Wire protocol v2

**Upgrade both sides together, because a receiver that acts after four bytes
is incompatible.** The link runs 8N1, LSB first, at 20 chip clocks per bit,
with P0 receiving four unsigned bytes (`[opcode, symbol, price_tick, quantity]`)
and P1 idling high:

* **One request in flight at a time.** There is no receive queue while the
  gate is transmitting, so wait for a full reply or a timeout plus an idle
  line before sending again (the simulator waits 1,200 clocks; the Pico
  bridge waits 200 µs).
* **Commit only on the fifth byte.** Buffer all four reply bytes and commit
  only upon receiving a **fifth byte of `00` with a valid stop bit**,
  accepting exactly one complete reply per request window. Discard the whole
  buffer on BREAK, framing error, timeout, bad length, or wrong trailer, and
  wait for idle high through a stop bit before starting another request.
* **Active-low kill on P4.** Hold P4 low until P3 acknowledges it. A kill
  sampled before the final authorization check suppresses the trailer, and
  during transmission the gate holds TX low for longer than one character to
  invalidate a partial byte; once authorized, the trailer finishes even if
  P4 drops, making that order final. Any request starting while disabled is
  drained and rejected even if P4 rises mid-opcode; finish that frame and
  wait for P3 to clear before retrying.
* **Mandatory audit draining.** The gate pushes one terminal audit byte to
  host channel 1 (issuing a pass audit when starting the trailer). The
  [Python adapter](qubx_gate.py) additionally requires an exact echo of the
  request, the matching pass audit, and zero overflow, so keep draining the
  audit FIFO. This demo assumes a reliable request wire and includes no
  sequence numbers, payload checksums, or retransmission.

| Request | Pass audit | Policy |
|---|---|---|
| `4f` NewOrder | `a0` | Reject quantity ≥128. At most three commits per fixed interval. |
| `58` Cancel | `a1` | Bypasses the rate and quantity checks. P4 still applies. |
| `48` Heartbeat | `a2` | Same bypass as Cancel. |

Drop audit codes are `e1` (rate limit), `e2` (kill), `e3` (unknown opcode),
and `e4` (quantity), with P2 flagging rate limiting and P5 reserved for
inter-machine refill signaling.

## What the timing measures

| Clock | 8N1 baud | Refill interval | One clock |
|---|---|---|---|
| 60 MHz simulation | 3,000,000 | ≈400 µs | 16.67 ns |
| 27 MHz Tang build | 1,350,000 | ≈889 µs | 37.04 ns |

At 60 MHz, the simulated turnaround from the end of the final RX stop bit to
the first TX start bit is **7–8 clocks for NewOrder** and **3–4 for Cancel**
depending on arrival phase, while serialization adds 800 clocks for the
request plus at least 1,000 clocks for a committed reply (and inter-byte
gaps). The Pico bridge reports timing as unavailable, and Port 3 traces
record synchronized inputs and driven outputs, with timestamps that refer to
those observation points (a truncated trace keeps only a continuous prefix).

Across the [kill sweep](test_risk_gate.py) on `4f 01 82 0a` at one phase,
offsets 0–815 from TX start produced a drop with a 5–12 clock alert delay,
while offsets 816–1023 produced a committed original order with a 5–26 clock
alert delay. At offset 700, where the old receiver could see quantity `fa`,
the v2 decoder sees `4f 01 82`, a framing error, one `e2` audit, and no
order, and a follow-up cancel succeeds after rearming at every single
offset.

[test_boundaries.py](test_boundaries.py) also sweeps kill assertions across
every clock of the first request byte on both machine phases, rearms upon
acknowledgment, checks the trailer boundary against P5 refills, and confirms
aborted orders leave all three tokens intact.

For experimental FPGA wiring, see the [Pico wiring and bring-up
guide](../../fpga/tang_nano_9k/WIRING.md). The [Qubx integration pull
request](https://github.com/xLydianSoftware/Qubx/pull/465) is a separate
effort whose external adapter must adopt this version of the reply contract
before use; every order test here uses a simulated receiver.
