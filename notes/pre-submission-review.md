# Proteus pre-submission review

12 December 2026 · Working tree based on [2cae77c](https://github.com/MikeKovetsky/proteus/commit/2cae77cc79a802de7c6b1df14700d5887aa0c1c3)

The review found twelve issues in the candidate. The fixes and regression
tests are recorded here. The original failure cases follow for comparison.
Use the [verification record](../WRITEUP.md#4-verification) for local results
and the [main-branch GDS runs](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain)
for layout, precheck and routed simulation at a specific commit.

## How the fixes are checked

| Finding | Change and regression |
|---|---|
| Acknowledged kill | The [gate](../examples/qubx_risk_gate/risk_gate.fsm) drains a request that started disabled. [RX tests](../examples/qubx_risk_gate/test_boundaries.py) rearm immediately on acknowledgment in both phases. |
| SPI timing | [Each image](../learn/README.md#reset-and-timing) specifies five intervals. [Pin tests](../test/learn/spi_boundaries.sv) exercise their combination. The old six-clock gap falls outside the contract. |
| FIFO condition | [Compiler tests](../bakeoff/cand_table/test_compiler.py) require both declaration orders to reject `rx3` with a fourth input, and `edge_b` to require B. |
| Board clock | [Lab controllers](../learn/lab/judge.py) use the board's clock. [Tests](../test/learn/test_verification.py) require the slow image to fail at ten clocks per bit. |
| Damaged capture | [Verification](../learn/lab/swap.py) requires complete captures and the expected changed bit. An injected pin logger error propagates. |
| Receipt | [Restore](../learn/challenge.py) checks every supplied digest, including empty input, before opening the bridge. |
| Rate limit | [Boundary tests](../examples/qubx_risk_gate/test_boundaries.py) count trailer starts on both sides of a refill. Aborted transmissions preserve the allowance. |
| Live mask | The [recorder](../src/proteus_trace.v) compares consecutive pin samples. [Tests](../test/trace/trace_tb.v) change masks during both armed and running captures. |
| FPGA rebuild | [Separate output directories](../fpga/tang_nano_9k/Makefile) key builds by clock source and constraint. [Tests](../test/flow/test_fpga_build.py) switch both ways. |
| Saved race evidence | [Account replay](../examples/adversarial_exchange/lab.py) verifies the pin schedule and decision time before rendering. |
| Layout slack | The [reporter](../.github/scripts/layout_report.py) rejects negative and nonfinite setup or hold slack even with clean counts. [Tests](../test/flow/test_layout_report.py) inject each case in each corner. |
| Mutation scoring | [Bad input](../test/lockstep/test_replay.py) exits with status 2. Only a completed replay with a mismatch witness and a consistent summary earns credit. |

## Release checks at the start of the review

1. **The public revision lacks the demonstrations.** At review start,
   `git status --short -uall` showed 60 modified files and 73 untracked
   files. The latter included all three new example directories, the SPI
   challenge, the replays and tests used by the [new workflow](../.github/workflows/test.yaml).
   A tracked-files-only commit would omit them. Check the candidate from a
   fresh clone with full history, including both README demos and CI commands.
2. **The physical evidence covers older logic.** The [successful GDS run](https://github.com/MikeKovetsky/proteus/actions/runs/45129121090)
   predates the selected-reset guard and trace truncation. The
   [competition](https://blog.janestreet.com/protocol-emulator-asic-competition/)
   requires passing GDS and precheck. Run the [GDS workflow](../.github/workflows/gds.yaml)
   on the final public commit. Check all three timing corners, SRAM power
   connectivity, LVS, the fanout list and routed pin simulation. Record the
   commit and run alongside the results. The earlier +0.0997 ns fast hold
   margin belongs to `2cae77c`.

## Original failures

### 1. The kill acknowledgment can precede a valid commit

The original [gate program](../examples/qubx_risk_gate/risk_gate.fsm)
violated its [receiver contract](../examples/qubx_risk_gate/README.md).
On the full Verilated top, send `4f 01 82 0a` at 20 clocks per bit. Pull P4 low at
the first RX start bit. P3 rises after five or six clocks depending on
the machine phase. Release P4 at clock 7 or 100. Both phases return
audit `a0` and transmit `4f 01 82 0a 00`, including the commit byte.
Holding until clock 200 gives `e2` and silence.

`kill_idle` accepts a start into the ordinary receive path. By the next
kill check, P4 can be high again. Remember rejection through the end of the
frame, drain it, and emit one `e2`. Sweep both phases from before RX through
the opcode, rearm immediately after acknowledgment and verify the next
clean request succeeds. The existing 1,024-offset sweep starts at TX.

### 2. The SPI timing contract misses a transaction boundary

The [timing guide](../learn/README.md#reset-and-timing) refers readers to
the [generator’s deselect threshold](../learn/host/clone_spi.py).
The public image `fba48a75e908…` previously reported six clocks. In top-level Icarus
with the IHP SRAM models, send `00` at 6 MHz and raise CS 2 ns after the
last falling SCK. After the gap, select and send `2b 00`. The expected
response is `ff 27`. Each mask bit below indicates whether MISO was driven
at the corresponding rising edge, most significant bit first.

| CS high, core clocks | Select to first SCK rise, core clocks | MISO drive mask | Received |
|---:|---:|---|---|
| 6 | 5 | `7fff` | `ff ff` |
| 7 | 5 | `ffff` | `ff 27` |
| 6 | 6 | `ffff` | `ff 27` |

Specify the gap, lead and trailing timing together. Sweep phase, byte
decision depth and output enable before publishing minima. The two passing
points are controls. The [standard controller](../learn/lab/judge.py)
waits longer and still matches all 3,606 transactions.

### 3. A late input declaration silently changes an earlier condition

The [compiler](../bakeoff/cand_table/compiler.py) previously checked
`rx3` against the inputs known when parsing that line. The
[core](../src/proteus_core.v) assigns condition 12 for the entire machine.

```text
machine test
in A=P1,B=P2,C=P3
wait rx3
in D=P4
push1=7
halt
```

With host channel 3 empty, both the model and Verilated chip emit `07`
when P4 is held high and wait when held low. Moving D before the wait
produces the expected compiler error. Validate conditions against the final
input map, including guards and macro expansions. Also reject `edge_b`
without an input B. With only A mapped to P1, B silently watches P0.

<details>
<summary>Run the three regression checks on the Verilated top</summary>

Run from the repository root. This probe checks the gate audit after
acknowledgment, SPI drive and reply at the revised timing limits, and
rejection of the ambiguous FIFO wait.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
run=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/example.json --out "$run/spi"
python3 - "$run/spi/clone.bin" <<'PY'
import sys
from pathlib import Path
from bakeoff.cand_table.compiler import CompileError, compile_file, compile_text
from learn.lab.board import Board

gate = compile_file(Path("examples/qubx_risk_gate/risk_gate.fsm")).image
for phase in (0, 1):
    for release in (7, 100, 200):
        with Board("spi") as b:
            b.far(0x11, 0x11)  # RX idle, P4 high
            b.run(5)
            assert b.load(gate)
            b.run(25 + phase)
            frame = bytes.fromhex("4f 01 82 0a")
            bits = [bit for x in frame for bit in [0, *((x >> i) & 1 for i in range(8)), 1]]
            ack = None
            for t in range(800):
                b.far(0x11, bits[t // 20] | (16 if t >= release else 0))
                b.run(1)
                if ack is None and b.pins().line & 8:
                    ack = t + 1
            b.far(0x11, 0x11)
            b.run(1260)
            audit, errors = b.exchange(b"", 1, limit=1000)
            assert ack is not None and ack <= release and audit == bytes([0xE2]) and not errors
            print("phase, ack, release, audit", phase, ack, release, audit.hex())

def transfer(b, data, gap, lead):
    b.run(gap)
    oe = rx = 0
    for i, bit in enumerate((x >> j) & 1 for x in data for j in range(7, -1, -1)):
        b.far(0x0B, bit << 1)  # select, SCK low, set MOSI
        b.run(5 if i else lead)
        pins = b.pins()
        oe = 2 * oe + ((pins.chip_oe >> 2) & 1)
        rx = 2 * rx + ((pins.line >> 2) & 1)
        b.far(0x0B, (bit << 1) | 1)
        b.run(5)
    b.far(0x0B, 0)
    b.run(2)
    b.far(0x0B, 8)
    return f"{oe:04x}", f"{rx:04x}"

with Board("spi") as b:
    b.far(0x1B, 0x18)
    b.run(5)
    assert b.load(Path(sys.argv[1]).read_bytes())
    transfer(b, [0], 100, 10)
    result = transfer(b, [43, 0], 10, 10)
    assert result == ("ffff", "ff27"), result
    print("drive mask, RX", *result)

try:
    compile_text("""machine test
in A=P1,B=P2,C=P3
wait rx3
in D=P4
push1=7
halt""")
except CompileError as error:
    assert "rx3" in str(error)
    print(error)
else:
    raise AssertionError("ambiguous rx3 accepted")
PY
```

</details>

## Original evidence for the other nine findings

| Area | Reproduced behavior | Suggested acceptance check |
|---|---|---|
| [27 MHz learner verification](../learn/lab/judge.py), lines 183–187 and 451–454 | The general lab uses 60,000 / 2,700 = 22 whole clocks per bit. The board needs 10. A six-decision image passed 178 steps at 22 and left MISO undriven on step 63 at 10. | Pass the configured clock into the controllers. Verify the failing word `SELECT 00 00 80` at 10 clocks. The [blind demo](../learn/challenge.py) already scales this case. |
| [Blind-swap corruption control](../learn/lab/swap.py), lines 105–115 | Injecting `ValueError("incomplete pin capture")` at the first damaged trace earned a successful detection with zero damaged traces. | Only a complete, incorrect response may count. Catch a dedicated controller mismatch and require the corresponding samples. A monitor fault must fail verification. |
| [Receipt verification](../learn/challenge.py), lines 117–127 | An unset shell variable passed as `--receipt ""` bypasses the external digest comparison. A mocked 27 MHz bridge received the load. File hashes inside the receipt are still checked. | Reject empty or malformed supplied hashes before opening the bridge. Allow only an omitted optional replay argument to skip that comparison. |
| [Order rate limit](../examples/qubx_risk_gate/risk_gate.fsm), lines 70–71 and 100–118 | After `advance_us(23000 / 60)` on a fresh simulated gate, five consecutive `OrderFrame(0x4f, 1, 128, 10)` submissions gave four passes and one rate drop. All four trailer starts fell in one refill interval. The first opcode used the previous interval. | Define whether the three-order limit applies to opcode admission or commit. Test requests spanning the refill and measure the promised event. |
| [Live trace mask](../src/proteus_trace.v), lines 56–58 and 84–86 | With pins initially zero, send `03 01 02`, raise unmasked P1, wait 100 clocks and send `03 02`. The armed recorder emits `0002` at delta zero without a new edge. | Refresh the comparison baseline when the mask changes, or explicitly require stop, mask, rearm. Test both armed and running captures. |
| [FPGA build](../fpga/tang_nano_9k/Makefile), lines 33–61 | Changing `USE_PLL` or `FREQ` leaves the same target paths and dependencies. An up-to-date default build can satisfy `make USE_PLL=1 FREQ=60 bitstream` without running tools. | Key build products by configuration. Change settings in both directions without cleaning and check the actual clock source and constraint. |
| [Adversarial Exchange account replay](../examples/adversarial_exchange/lab.py), lines 122–154 | In a report copy, preserving only P7 in every pin sample and setting every decision time to 9999 still passed all 132 Qubx sessions. UART bytes were intact, but the rendered race edges were gone. | Validate the other pins and times before rendering or require a verified report. Full RTL replay already detects the change. |
| [Layout report](../.github/scripts/layout_report.py), lines 25–33 and 84–92 | With zero violation counts, synthetic slow setup slack of −0.012 ns, NaN and infinity each returned PASS. These are fault injections into the reporter. | Require finite, nonnegative setup and hold slack at every corner in addition to clean counts. |
| [Mutation score](../test/lockstep/mutants.py), lines 110–116 | A one-byte invalid trace and an unchanged simulator substituted for one mutant produced `1 of 1 killed`. A read error and a mismatch share an exit code. The normal Make target first checks the baseline. | Give [harness errors](../test/lockstep/lockstep.cpp) a distinct status. Count only confirmed mismatches. Abort on missing input, crash or incomplete replay. |

## What held up

* A clean source copy including the untracked candidate files reproduced
  the public SPI binary and transcript. Both original negative controls
  triggered for the expected reasons. RTL lint passed and all 130 pin
  tests passed on each of Icarus and Verilator. Mystery Exchange passed 36/36 tests,
  Adversarial Exchange 33/33 and the order gate 7/7.
* A clean Tang Nano 9K build targeted 27 MHz and reported a routed estimate
  of 27.88 MHz. A subsequent dry run requesting the PLL at 60 MHz skipped
  synthesis, routing and packing, reproducing the cache problem above.
* Compiler tests passed 68/68, flow tests 50/50 and table-model benches
  14/14. A separate Verilated probe checked all 256 byte values at each
  of the 4-, 8- and 16-way classifier widths, including priority and aliases.
  All 768 comparisons matched. The [classifier suite](../test/test_classifier.py) now repeats them in CI.
* The offline Qubx 5.9.0 cross-check varied delivery order independently
  of event time for 399 histories. Positions matched in all 1,596 cases.
  Fill-first delivery still produced 40 status changes and rejection-first
  produced zero. The [adapter tests](../examples/mystery_exchange/accounts_check.py) preserve that control.
* The [historical I²C conflict](../test/README.md#the-historical-i2c-conflict)
  remains documented separately. The frozen tests are intact. CI runs
  `python3 test/evidence.py --check` to flag stale RTL or a stale
  results table. It cannot establish that the recorded suites ran.

This review used simulation, source inspection and controlled fault
injection. Physical hardware and an independently chosen unseen protocol
remain open. Track the human review and release decision in the
[requirements checklist](../CLAUDE.md#local-recheck-on-2026-12-12).
