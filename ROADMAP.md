# Proteus submission roadmap

**Goal** · A reviewer opens one public commit, sees a copy checked beside
its original and then swapped in, reproduces both and checks the chip’s
layout results. Keep the RTL and compiler stable unless a defect affects
correctness or signoff.

**[Jane Street deadline](https://blog.janestreet.com/protocol-emulator-asic-competition/)** ·
January 18, 2027 at 11:59 pm AoE, or January 19 at 3:59 am Pacific.
Aim to submit at least 72 hours early. On December 14 the organizer’s
form was for updates only. The final entry form is still pending.

## Now · December 22

- [x] **Shadow mode.** The copy works beside the original, and a caught
  mistake corrects it. [Results and limits](WRITEUP.md#2-how-do-we-know-the-copy-is-right).
- [x] **Write-up.** It leads with shadow mode, says what is new, credits
  earlier work and explains the layout warnings. Side projects moved to
  one line in the README.
- [x] **Layout on LibreLane 3.1.0rc1**, Tiny Tapeout’s current default.
  [`04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
  passed layout, precheck and 130/130 routed tests.
- [x] **CAN, JTAG and SWD from the docs alone.** Three fresh agents passed
  all nine hidden scenarios on the only scored run. [Results and
  limits](test/sealed/).
- [ ] **Mike reads the [write-up](WRITEUP.md)** and approves its claims and
  [AI disclosure](WRITEUP.md#6-how-we-used-ai).
- [ ] **Boards.** Needed for the first physical result. See
  [the bench plan](#hardware-in-parallel--start-when-the-boards-arrive).
- [ ] **Submit** when the form opens.

The sections below record the plan and checks from December 14 to 20.

## Starting point · December 14

- [x] Public [`60922cf`](https://github.com/MikeKovetsky/proteus/commit/60922cfac2b93b3a226790dec4960d51acd71be7)
  passed [layout, precheck and routed simulation](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815),
  [regressions](https://github.com/MikeKovetsky/proteus/actions/runs/49074110821)
  and [documentation](https://github.com/MikeKovetsky/proteus/actions/runs/49074110830).
  The local demo and documentation changes still need their own run.
- [x] [The Stand-In](examples/blind_swap/film/) and its pin replay are ready locally.
  A second simulation with the 27 MHz FPGA profile matched 3,606 transactions,
  detected an empty socket and caught the flipped bit on transaction five.
  All five Pico host mock tests passed. Physical testing remains open.

## One week to a reviewable entry

The dates below are targets. Work completed early is checked off. Codex
prepared the repository and verification. Mike reviews the public claims
and submits the entry. A fresh reader checks the explanation.

- [x] **Dec 15 · Assemble the release.** Scanned the five demo directories
  and CI edits. Local deployment settings, the movie, build products and
  raw voice takes stay outside Git. The [film checker](examples/blind_swap/film/check_release.py)
  verifies `JANE ST.` changing to `KANE ST.` on the fault. The
  [bench card](examples/blind_swap/example.json) says `PROTEUS!`.
- [x] **Dec 16 · Give judges one starting point.** The [README](README.md)
  opens with the film and bit flip. The [write-up](WRITEUP.md) separates
  software discovery from the timed response and explains the controller
  comparison. Minecraft and Star Battle follow as optional examples.
- [x] **Dec 17 · Reproduce the claims.** In a clean copy with full history,
  both RTL simulators passed 130/130 pin tests. All 100 learning tests and
  596 Ethernet cases passed. The film card matched 3,606 transactions and
  208,222 transitions and resets. Playback, captions, fault and repair
  passed at five emulated viewport widths from 320 to 1,380 pixels.
- [x] **Check the film on IHP gates.** The [standalone gate test](examples/blind_swap/film/#replay-the-film-on-ihp-gates)
  matched all 71,312 clean reply bits on a fresh mapping and the routed
  circuit from `60922cf`. Both caught the corrupted program on transaction
  five. Repeat with the final layout when available.
- [ ] **Dec 18 · Review.** Have a fresh reader explain the swap and predict
  the fault before revealing it. Mike reviews the claims and
  [AI disclosure](WRITEUP.md#6-how-we-used-ai).
- [ ] **Dec 18 · Publish.** Release the approved film, replay and
  repository changes. Verify access while signed out.
- [ ] **Dec 19 · Verify the published commit.** Match the public commit SHA
  to the [test](.github/workflows/test.yaml), [docs](.github/workflows/docs.yaml) and
  [GDS](.github/workflows/gds.yaml) runs. Inspect setup and hold at all
  three corners, fanout warnings, precheck and routed pin results.
  Save the new routed film transcript alongside the run links.
  Fix failures, then repeat on the new SHA.
- [x] **Dec 20 · Draft the entry.** Prepared a local submission packet,
  offline film and replay, source bundle, verification record, first-reader
  exercise and bench kit. The packet separates results for the earlier
  public commit from the checks on this candidate.
- [ ] **Dec 20 · Complete the review.** Add the live links and successful
  run links to the packet. Have the builder and reviewer check
  [R1–R15](CLAUDE.md#local-recheck-on-2026-12-12). Leave R13 open until
  submission is confirmed.

## What each experiment proves

| Judge’s question | Evidence to put in reach |
|---|---|
| How do you know the copy is right? | [Shadow mode](learn/#let-the-copy-work-beside-the-original) · The copy runs beside the original, which keeps answering. The chip flags a difference in the transaction where it happens. The host corrects the copy from that conversation. |
| Can the chip stand in for a device? | [Blind SPI swap](examples/blind_swap/) · Host software learns a constrained device through pin traffic. Once loaded, Proteus answers on its own. The controller catches a one-bit fault. |
| Why does the hardware matter? | [Mystery Exchange](examples/mystery_exchange/) · Moving a cancel by one 60 MHz clock changes the purchase from 40 to 80 shares. The replacement matched 12,890 event bytes in simulation. |
| Can it handle an unfamiliar protocol? | [CAN, JTAG and SWD](test/sealed/) · Three fresh AI agents wrote them from the documentation alone. Nine of nine hidden scenarios passed on the only scored run, two of them with the host's help.<br>[SpanRail](examples/spanrail/#how-the-blind-run-was-kept-separate) · An isolated AI session designed the protocol. A hand-written program **with a synchronous host** passed 73/73 sealed traces on its first run. The public check verifies records and the rebuilt image. |

## Hardware in parallel · start when the boards arrive

**First action for Mike** · Check for a Tang Nano 9K, a Pico 2 host,
a disposable RP2040 Pico target and a separate Pico controller.
The controller stays unchanged throughout the test.

- [x] **Before connecting the boards.** Rebuilt the Tang bitstream for
  27 MHz. The estimate was 28.12 MHz, with one dedicated-routing warning on
  `ui_in[2]`. Refreshed the local bench kit and verified that the public
  target’s native C handler and simulated replacement produce the same
  controller hash over 3,606 transactions.
- [ ] **Bench day 1.** Follow the [wiring guide](fpga/tang_nano_9k/WIRING.md).
  Load the 27 MHz bitstream, then a protocol program. Confirm RUNNING
  after reset and reload. Record the board revisions and bitstream hash.
- [ ] **Bench day 2.** Run the [four-board procedure](examples/blind_swap/#a-live-challenge-with-separate-equipment).
  Save the original controller log, probe the target and freeze the learned
  image before reveal. Power down for the swap. Run the same controller
  against Proteus. Save both transaction counts and transcript SHA-256 values.
- [ ] **Bench day 3.** Compare both logs with the post-reveal RTL replay.
  If counts and hashes agree, publish a short, separately labeled FPGA clip
  with the logs and measured clock rate. The controller requests 100 kHz.
  The simulated 2.7 MHz and 6 MHz runs establish no physical speed.

**If parts are late or the logs disagree**, keep the simulation entry ready
and document the missing measurement or first failure. Never delay submission
for the clip. If a failure exposes a design defect, reopen the affected
checks before claiming a pass.

## Rehearsal from the repository root

December 14 rehearsal · **77/77 tests** across the
Pico host (5), Mystery Exchange (36) and public SpanRail (36) suites.
The SPI rehearsal and saved SpanRail records are separate checks.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 test/evidence.py --check
python3 fpga/tang_nano_9k/test_pico2_host.py
python3 -m learn.challenge demo --tang --card examples/blind_swap/film/card.json
make -C examples/mystery_exchange test
make -C examples/spanrail test
python3 -m examples.spanrail.verify
```

## When the final form opens

- [ ] Check the [official announcement](https://blog.janestreet.com/protocol-emulator-asic-competition/)
  at each review. After December 20, check weekly for the form and verify
  the links still work. If the form is still closed inside the 72-hour
  buffer, check daily and contact the organizers.
- [ ] Mike submits the reviewed links once the form is open and the entry is
  ready. Save the confirmation, timestamp and submitted SHA, then close R13.
