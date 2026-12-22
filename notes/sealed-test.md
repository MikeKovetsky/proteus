# The sealed CAN, JTAG and SWD test

Can someone who has never seen this chip make it speak a new protocol from the documentation alone? This page fixes
the rules before the answer is known. It was committed before any test-taker started.

**The task.** Nine scenarios on three protocols the chip was not designed on and no file in this repository programs.
Mike accepted them on 2026-12-22. In seven the chip does the whole job. In two, `can_tx_hostcrc` and
`swd_write_hostparity`, the host prepares the checksum or the parity bits.

**The test-takers.** Three fresh Claude Opus 5.6 agents, one per protocol. Each gets `docs/`, the compiler, the golden
model and the task sheet, from the commit before this one, and nothing else. A sandbox closes the network, this
repository, the benches and every agent's transcript. A probe agent tried 16 forbidden paths and sites under the same
settings and reached none. The example programs under `bakeoff/` are left out too, although the docs link to them.

**The judge.** Benches written by another agent from the same sheet, reviewed by a second one that planted 154 faults and
caught all of them. No Proteus program has run on them, so nobody knows yet whether the scenarios can be passed.

**What will be reported.**

1. Each image is judged once. Nobody gets a second attempt.
2. All nine results are published, pass or fail, as *N of 7 on the chip, M of 2 with the host's help*.
3. If a bench turns out to contradict the sheet, the correction is described and both scores are given.
4. The chip's Verilog stays as it was at `8afab04`.

**The limit.** The test-takers are the same kind of model that built the chip. A pass shows that the documentation is
enough for such an agent. It does not show that a person would find it easy. The sheet also narrows the standards: it
leaves out arbitration, error frames and retries.

**Fingerprints (SHA-256).**

| What | Hash |
|---|---|
| Task sheet | `2a714c0f03f9e8b1b8db5b1e17a2f36ba6779d4f7a57325465eb0697421d5136` |
| List of the benches' own hashes | `d29c41f23d1212a0870f62bc4e809e374ec31775f7943afec14d875896cc22f9` |
| List of the kit's file hashes | `93132feba7c1a24103eeb1167c23a799a0acb7ee048a7a3162b7999374a9ac64` |
| Instructions for CAN | `d634de7800b4d4507bee22b5e9d31231fcb2453a379fcd2e42040b0ac5313e93` |
| Instructions for JTAG | `bf14f68d7fd3aa77aca2a87c7a6a3f5ceb47cf0d3797a67153106a757184cb1e` |
| Instructions for SWD | `4398f5bb4440d455a830d4aa80ad7a2d070672644575a7dfdf706b5667bb398c` |

## Result, added after the run

**All nine passed on the only scored run, on 2026-12-22 at 09:26 Pacific.** That is 7 of 7 on the chip and 2 of 2 with
the host's help. [The results, the checks behind them and what went wrong](../test/sealed/) are beside the test, with
the benches and the programs. No bench was changed.

The list of the nine images' hashes, made before the judge ran, has the SHA-256
`2d5dff07d26751676c8e2f43e157de3a5452135f98ae7dc0401c47e78ab7cec5`.
