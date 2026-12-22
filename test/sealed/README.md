# Three protocols nobody had planned for

Three fresh AI agents got the documentation, the compiler and one [task sheet](SCENARIOS.md). None had seen this chip.
Each wrote the programs for one protocol, and hidden tests judged them once. **All nine passed.**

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

That is **7 of 7 on the chip and 2 of 2 with the host's help**. The agents took 7, 8 and 10 minutes, tests of their
own included. The [programs](programs/) are as they handed them in.

The [rules and fingerprints](../../notes/sealed-test.md) were published before the agents started.

## Is the score real?

| Check | Result |
|---|---|
| Swapped images: each scenario gets another one's program | 0 of 9 pass |
| The 28 scored runs on the RTL core, clock for clock | 987,779 of 987,779 clocks match the model |
| The whole chip, loaded and read through its pins, same judge | 9 of 9 pass |
| Those pins replayed on the gates of the [routed layout](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515) | 1,106,428 of 1,106,428 clocks match. One inverted output is noticed |
| 540 rounds of random traffic under the same checks | 540 pass, 1,800 runs, 60,750,426 clocks |

The last row was written after the score, so it adds coverage and is not part of it.

## What it does not show

* **The agents already knew these protocols.** They are the same kind of model that built the chip. The test shows
  that the documentation is enough for such an agent. It does not show that a person would find it easy.
* **The sheet narrows the standards.** There is no arbitration, no error frame and no automatic retry.
* **It is simulation.** The gate models have no wire delays, and no real CAN, JTAG or SWD part was involved.

## What went wrong on the way

The sandbox let the agents run commands and refused to let them save files, which was a mistake in our setup. The CAN
and JTAG agents printed their programs in their replies, with the SHA-256 of each image they had tested. The five
images built from that text have those hashes. The SWD agent left its files in the temporary folder it was allowed to
use. Nobody got a second attempt.

After scoring, a control run overwrote the judge's `result.json`. We made it again from the same images. Its printed
output is identical to the scored one.

The agents also listed what the documentation left unclear. The [programming guide](../../docs/programming.md) and the
[ISA](../../docs/isa.md) now cover those points.

## Run it

From the repository root, with the OSS CAD Suite active:

```sh
PROTEUS_REPO=. python3 test/sealed/run.py test/sealed/images --json /dev/null     # the judge
python3 test/sealed/whole_chip.py                                                 # the same, through the pins
python3 test/sealed/sweep.py --rounds 60                                          # random traffic
PROTEUS_REPO=. python3 test/sealed/selftest.py                                    # the benches, against planted faults
```

`whole_chip.py --help` says how to replay the pins on a netlist. The benches, the sheet, the judge and the
[review](REVIEW.md) are unchanged since before the test. Check with `cd test/sealed && shasum -a 256 -c SHA256SUMS`.
