# Proteus submission roadmap

This checklist tracks what is done and what remains before submitting
Proteus to Jane Street's competition. **Our goal** is a single public commit
where a reviewer can watch a learned copy run beside its original, see the
swap, reproduce both, and check the chip's layout results. We keep the RTL
and compiler stable unless a defect affects correctness or signoff.

**[Jane Street deadline](https://blog.janestreet.com/protocol-emulator-asic-competition/)** ·
January 18, 2027 at 11:59 pm AoE (January 19 at 3:59 am Pacific). We aim to
submit at least 72 hours early. As of December 14, the organizers' form was
for updates only, and the final entry form has not opened yet.

## Now · December 22

- [x] **Shadow mode.** A learned copy runs beside its original, the chip
  flags a wrong answer in the transaction where it occurs, and the host uses
  the recording to correct the copy ([results and limits](WRITEUP.md#2-how-do-we-know-the-copy-is-right)).
- [x] **Write-up.** Reorganized to lead with shadow mode, state clearly what
  is new, credit prior work, and explain the layout warnings, with
  side projects moved to a single line in the README.
- [x] **Layout on LibreLane 3.1.0rc1** (Tiny Tapeout's current default).
  [`04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
  passed layout, precheck, and 130/130 routed gate-level tests.
- [x] **CAN, JTAG and SWD from the docs alone.** Three fresh sandboxed
  agents passed all nine hidden scenarios on the only scored run ([results
  and limits](test/sealed/)).
- [ ] **Human review.** Mike reads the [write-up](WRITEUP.md) and signs off
  on its claims and [AI disclosure](WRITEUP.md#6-how-we-used-ai).
- [ ] **Physical boards.** Needed for our first physical result (see
  [the bench plan](#hardware-in-parallel--start-when-the-boards-arrive)).
- [ ] **Final submission** once the competition form opens.

The sections below record the plan and checks from December 14 to 20.

## Starting point · December 14

- [x] Public commit [`60922cf`](https://github.com/MikeKovetsky/proteus/commit/60922cfac2b93b3a226790dec4960d51acd71be7)
  passed [layout, precheck and routed simulation](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815),
  [regressions](https://github.com/MikeKovetsky/proteus/actions/runs/49074110821),
  and [documentation checks](https://github.com/MikeKovetsky/proteus/actions/runs/49074110830).
  The local demo and documentation changes still need their own run.
- [x] [The Stand-In](examples/blind_swap/film/) film and pin replay were
  completed locally. A second simulation at the 27 MHz FPGA profile matched
  3,606 transactions, flagged an empty socket, and caught the one-bit fault
  on transaction five. All five Pico host mock tests also passed. Physical
  testing remains open.

## One week to a reviewable entry

The dates below are targets for getting the entry review-ready (items
finished early are checked off). Codex prepared the repository and
verification artifacts, Mike reviews the public claims and submits, and a
fresh reader checks the explanation.

- [x] **Dec 15 · Assemble the release.** Scanned the five demo directories
  and CI edits while keeping local deployment configs, the rendered movie,
  build artifacts, and raw voice takes out of Git. The [film checker](examples/blind_swap/film/check_release.py)
  confirms `JANE ST.` flips to `KANE ST.` on the injected bit fault, while
  the [bench card](examples/blind_swap/example.json) carries `PROTEUS!`.
- [x] **Dec 16 · Give judges one starting point.** Updated [README](README.md)
  to lead with the film and bit-flip demo and [WRITEUP](WRITEUP.md) to
  separate software learning from timed hardware replies and explain the
  controller check, keeping Minecraft and Star Battle as optional examples.
- [x] **Dec 17 · Reproduce the claims.** In a fresh full-history checkout,
  both RTL simulators passed 130/130 pin tests. All 100 learning tests and
  596 Ethernet cases also passed. The film card matched 3,606 transactions
  and 208,222 transitions and resets, and playback, captions, fault, and repair passed
  across five emulated viewport widths from 320 to 1,380 pixels.
- [x] **Check the film on IHP gates.** The [standalone gate test](examples/blind_swap/film/#replay-the-film-on-ihp-gates)
  matched all 71,312 clean reply bits on both a fresh mapping and the routed
  `60922cf` netlist, and both caught the corrupted image on transaction five
  (to be repeated on the final layout).
- [ ] **Dec 18 · Review.** Ask a fresh reader to explain the swap and
  predict the fault before revealing it; Mike reviews all claims and the
  [AI disclosure](WRITEUP.md#6-how-we-used-ai).
- [ ] **Dec 18 · Publish.** Publish the approved film, replay, and repo
  updates, then verify public access while signed out.
- [ ] **Dec 19 · Verify the published commit.** Confirm that the public SHA
  matches passing [test](.github/workflows/test.yaml), [docs](.github/workflows/docs.yaml),
  and [GDS](.github/workflows/gds.yaml) runs, inspecting setup/hold at all
  three corners, fanout warnings, precheck, and routed pin tests, and saving
  the new routed film transcript alongside the run links (fixing and
  rerunning on a new SHA if anything fails).
- [x] **Dec 20 · Draft the entry.** Assembled a local submission packet
  containing the offline film and replay, source bundle, verification
  record, first-reader exercise, and bench kit, keeping earlier public
  commit results clearly separated from checks on this candidate.
- [ ] **Dec 20 · Complete the review.** Add the live links and passing
  run links to the packet, have both builder and reviewer verify [R1–R15](CLAUDE.md#local-recheck-on-2026-12-12),
  and leave R13 open until submission is confirmed.

## What each experiment proves

| Judge’s question | Evidence to put in reach |
|---|---|
| How do you know the copy is right? | [Shadow mode](learn/#let-the-copy-work-beside-the-original) · The copy runs beside the original, which keeps answering. The chip flags a difference in the transaction where it happens. The host corrects the copy from that conversation. |
| Can the chip stand in for a device? | [Blind SPI swap](examples/blind_swap/) · Host software learns a constrained device through pin traffic. Once loaded, Proteus answers on its own. The controller catches a one-bit fault. |
| Why does the hardware matter? | [Mystery Exchange](examples/mystery_exchange/) · Moving a cancel by one 60 MHz clock changes the purchase from 40 to 80 shares. The replacement matched 12,890 event bytes in simulation. |
| Can it handle an unfamiliar protocol? | [CAN, JTAG and SWD](test/sealed/) · Three fresh AI agents wrote them from the documentation alone. Nine of nine hidden scenarios passed on the only scored run, two of them with the host's help.<br>[SpanRail](examples/spanrail/#how-the-blind-run-was-kept-separate) · An isolated AI session designed the protocol. A hand-written program **with a synchronous host** passed 73/73 sealed traces on its first run. The public check verifies records and the rebuilt image. |

## Hardware in parallel · start when the boards arrive

**First step for Mike:** confirm we have a Tang Nano 9K, a Pico 2 host, a
disposable RP2040 Pico target, and a separate Pico controller (the
controller stays unchanged throughout the test).

- [x] **Before connecting the boards.** Rebuilt the 27 MHz Tang Nano 9K
  bitstream (28.12 MHz routed estimate, with one dedicated-routing warning
  on `ui_in[2]`), refreshed the bench kit, and confirmed that the public
  target's native C handler and simulated replacement produce identical
  controller hashes across 3,606 transactions.
- [ ] **Bench day 1.** Follow the [wiring guide](fpga/tang_nano_9k/WIRING.md)
  to load the 27 MHz bitstream and a protocol program, verify RUNNING after
  reset and reload, and log the board revisions and bitstream hash.
- [ ] **Bench day 2.** Execute the [four-board swap procedure](examples/blind_swap/#a-live-challenge-with-separate-equipment):
  capture the original controller log, probe the target, freeze the learned
  image before reveal, power down for the physical swap, run the same
  controller against Proteus, and save both transaction counts and SHA-256
  transcript hashes.
- [ ] **Bench day 3.** Compare both hardware logs against the post-reveal
  RTL replay. If counts and digests match, publish a short, separately
  labeled FPGA clip alongside the logs and measured clock rate (note that the
  controller asks for 100 kHz, and the simulated 2.7 MHz and 6 MHz runs do
  not establish physical speed).

**Fallback rule:** if parts arrive late or the logs disagree, keep the
simulation entry ready and document the missing measurement or first
failure. Never hold up submission for a hardware clip. If a board failure
uncovers a real design bug, reopen the affected checks before claiming a
pass.

## Rehearsal from the repository root

The December 14 rehearsal passed **77/77 tests** across the Pico host (5),
Mystery Exchange (36), and public SpanRail (36) suites (the SPI rehearsal
and saved SpanRail records are separate checks):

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

- [ ] Check the [official competition post](https://blog.janestreet.com/protocol-emulator-asic-competition/)
  at every review. After December 20, check weekly for the form and verify
  that the links still work. If the form is still closed inside the 72-hour
  buffer, check daily and contact the organizers.
- [ ] Once the form opens and the reviewed entry is ready, Mike submits the
  links, archives the confirmation, timestamp, and submitted SHA, and closes
  R13.
