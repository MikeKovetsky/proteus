# Three protocols nobody had planned for

To test whether Proteus can be programmed for protocols it was not designed
on, we gave three fresh AI agents the documentation, the compiler, a model of
the chip, and one [task sheet](SCENARIOS.md). None of them had seen this chip
before; each implemented one protocol, and hidden benches graded their
submissions once. **All nine scenarios passed.**

| Scenario | What the chip does | Rows of 512 | Score |
|---|---|---:|---|
| `can_tx` | Sends CAN frames: framing, CRC-15, bit stuffing, ACK | 59 | pass |
| `can_rx` | Receives them: bit timing, destuffing, CRC check, ACK | 52 | pass |
| `jtag_idcode` | Resets a JTAG port and reads its identity | 26 | pass |
| `jtag_scan` | Loads any instruction and shifts up to 64 data bits | 55 | pass |
| `swd_dpidr` | Connects to an SWD port and reads its identity | 55 | pass |
| `swd_write` | Writes a register, with both parity bits | 45 | pass |
| `swd_read` | Reads a register and checks its parity | 43 | pass |
| `can_tx_hostcrc` | As `can_tx`, but the **host** prepares the bits and the CRC | 30 | pass |
| `swd_write_hostparity` | As `swd_write`, but the **host** prepares the parity bits | 44 | pass |

That comes to **7 of 7 on the chip and 2 of 2 with host help**.
The agents finished in 7, 8 and 10 minutes, including their own
tests, and the [programs](programs/) are committed exactly as
submitted.

We published the [rules and file fingerprints](../../notes/sealed-test.md)
before any agent began.

## Is the score real?

Five checks, all in simulation, test the benches and compare the cycle model
with the RTL and the routed gates:

| Check | Result |
|---|---|
| Swapped images: each scenario gets another one's program | 0 of 9 pass |
| The 28 scored runs on the RTL core, clock for clock | 987,779 of 987,779 clocks match the model |
| The whole chip, loaded and read through its pins, same judge | 9 of 9 pass |
| Those pins replayed on the gates of the [routed layout](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515) | 1,106,428 of 1,106,428 clocks match. One inverted output is noticed |
| 540 rounds of random traffic under the same checks | 540 pass, 1,800 runs, 60,750,426 clocks |

The random-traffic sweep was added after scoring, so it expands coverage
rather than forming part of the original score.

## What it does not show

* **The agents already knew these protocols** and are the same kind of
  model that built the chip. This test shows that the documentation is enough
  for such an agent, not that a person would find it easy.
* **The task sheet narrows the standards.** It leaves out CAN arbitration,
  error frames, and automatic retries.
* **Everything ran in simulation.** The gate netlist omits wire delays, and
  no physical CAN, JTAG, or SWD hardware was connected.

## What went wrong on the way

Because of a mistake in our sandbox configuration, the agents could run
commands but could not save files to the workspace. The CAN and JTAG agents
printed their programs in their replies along with the SHA-256 of each
compiled image they had tested, and rebuilding from that text reproduced all
five hashes exactly. The SWD agent wrote its files into the allowed
temporary folder. No agent received a second try.

During post-scoring checks, a control run overwrote the judge's
`result.json`. We regenerated it from the exact same submitted images, and
its printed output matches the original scored run verbatim.

The agents also listed what the documentation had left unclear, and we updated both the [programming guide](../../docs/programming.md)
and the [ISA reference](../../docs/isa.md) accordingly.

## Run it

From the repository root, with the OSS CAD Suite active:

```sh
PROTEUS_REPO=. python3 test/sealed/run.py test/sealed/images --json /dev/null     # the judge
python3 test/sealed/whole_chip.py                                                 # the same, through the pins
python3 test/sealed/sweep.py --rounds 60                                          # random traffic
PROTEUS_REPO=. python3 test/sealed/selftest.py                                    # the benches, against planted faults
```

Run `whole_chip.py --help` to see how to replay the pin traces against a
gate netlist. The benches, task sheet, judge, and [review](REVIEW.md) have
not been modified since before the test; verify them with
`cd test/sealed && shasum -a 256 -c SHA256SUMS`.
