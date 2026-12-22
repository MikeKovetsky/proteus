# Engineering log · How AI contributed to Proteus

This is the dated record behind [the competition disclosure](../WRITEUP.md#6-how-we-used-ai).
It includes rejected approaches, corrections, reviewer findings and decisions
reserved for Mike. Entries report what was known when each run happened.
Use the [verification record](../WRITEUP.md#4-verification) for current results.

| Entries | Follow the work |
|---|---|
| 1–40 | Planning, three architecture candidates, RTL, physical implementation and verification |
| 41–49 | [Pin-test decision](landing-decision.md), program fixes and the [first learning study](learn-it-become-it.md) |
| 50–55 | RTL v2, independent protocol oracles, FPGA and the order gate |
| 56–61 | Regression repairs, [blind swap](../examples/blind_swap/), [adversarial exchange](../examples/adversarial_exchange/), [learned venue](../examples/mystery_exchange/) and documentation checks |
| 62–65 | Pre-submission review, repairs, public build and [SpanRail assessment](../examples/spanrail/) |
| 66–75 | [Minecraft](../examples/minecraft/), [browser simulator](../examples/trading-floor/), walkthroughs, Learn & Replace and the [narrated demos](../examples/trading-floor/film/) |
| 76–85 | [Star Battle](../examples/starbattle/), [The Stand-In](../examples/blind_swap/film/), the public site and the 3D chip view |
| 86–90 | [Shadow mode](../learn/) and its review, the sealed CAN, JTAG and SWD scenarios, the rebuilt write-up and a LibreLane upgrade |

## 2026-11-16

1. **Critique of the first plan.** Claude Code (Claude Fable 5.2) re-read the competition post and six references,
   and found that the first plan's loop could not start: a failed gate scored zero, a round was kept only if the
   score rose, and an empty design fails the core-protocol gate. It also found that deny rules do not stop a
   Python script from reading the held-out tests, and that the post names novelty as the bar for tape-out.
2. **New plan.** Claude proposed designing in a simulator first and keeping the hill-climb for area and timing.
   Mike set the pace: "I want the results this week". Claude rewrote the plan by day.
3. **Bake-off set-up.** Claude wrote the contract between benches and candidates (`bakeoff/harness/`) and the 14
   bench scenarios (`bakeoff/README.md`). Four subagents were started in parallel: one writes the benches, and
   three each design one candidate architecture, its assembler and its programs. The candidate agents were told
   not to read each other's directories.
4. **Template and its review.** Claude brought in Tiny Tapeout's IHP Verilog template at 8x4 tiles and 60 MHz,
   with the template's placeholder adder as the only RTL until the architecture is picked. A fresh Claude reviewer
   (Opus 5.5) got the diff and the requirements but not the builder's reasoning. It read Tiny Tapeout's check code
   and CI logs, and found that the docs workflow fails when every pin in `info.yaml` is blank. It also broke the
   design on purpose and found that the template's one-sum test passed on four of seven broken versions. It named
   the placeholder's pins and widened the test until all seven failed.
5. **Benches.** One subagent wrote 13 of the 14 benches from the scenario spec, without reading any candidate. For
   every bench it also wrote fake chips: one that does the scenario correctly and must pass, and several with one
   planted fault that must fail. The self-test ran 180 checks. The main session re-ran it before trusting the
   report. The subagent flagged its own weak spot: in the Ethernet receive scenario only the 300-byte frame drifts
   enough to test clock recovery.
6. **First candidate.** A second subagent designed the table-driven candidate, its compiler and 14 programs in
   about 43 minutes, and reported 14 of 14 benches passing. The main session re-ran the benches and got the same.
   The candidate's hardware budget is its author's estimate. Its author named the top risk itself: one timing
   path that is not checked in synthesis.
7. **Tools and CI.** Claude installed the OSS CAD Suite after Mike approved the download, and proved it on a
   counter. Claude turned on GitHub Pages after Mike approved it. GitHub's docs and test workflows passed on the
   reviewed template, which confirms the reviewer's pinout fix on an independent run.
8. **Review of the bake-off.** A fresh Claude reviewer (Opus 5.5, max effort) got the diff, the scenario spec and
   the requirements, not the builders' reasoning. It found eight problems. Five benches were too lenient: a short
   UART stop bit, a 2-cycle start pulse, and an I2C START 1 cycle after SCL rose all passed, and so did a USB
   packet with no CRC. It proved each by planting the fault in the candidate's own programs. It also found that
   the compiler evaluated program constants with `eval`, which matters once another agent writes programs for the
   stranger test, and a stale decode cache after a reload. It fixed all eight and added a planted-fault case for
   each new check (191 checks, up from 180).
9. **The other two candidates.** The event-driven candidate's agent reported 14 of 14. The PIO-style agent stopped
   on the Fable 5.2 usage limit, which resets 2026-11-20 at 2pm Pacific, while updating its README. Its work was
   complete. The main session re-ran all three on the tightened benches: 14 of 14 each.
10. **SRAM timing.** The main session read IHP's published timing file for the SRAM all three candidates rely on,
    to replace a guess about the decision loop with a datasheet number.
11. **Models.** Until the Fable limit, the builders ran on Fable 5.2 and the reviewers on Opus 5.5. From
    2026-11-16, 22:30 PST, Mike switched the session to Opus 5.5, so builders and reviewers now run on the same
    model.
12. **Review of the other two candidates.** A fresh Opus 5.5 reviewer at max effort was told these candidates had
    lost the pick, so what mattered was that their reported results were true. It found ten problems: the
    event-driven model let helpers act one cycle earlier than its own spec and budget allow, its assembler ran
    `eval()`, and three of its programs hung on a count of zero. The PIO-style candidate's checks always exited 0,
    and its assembler silently truncated fields that were too wide. Several README numbers were unbacked or wrong.
    It fixed all ten, held every README number to a check that fails when the number is edited, and proved each
    new check fails on a broken version. Both candidates still pass 14 of 14. The main session re-ran every check.
13. **RTL of the table machine.** A builder subagent (Opus 5.5) wrote `cand_table` in Verilog (`src/`), with IHP's
    SRAM simulation model, and a lockstep suite: the golden model records its 14 benches and 300 random programs,
    and the RTL core replays them in Verilator and must match on every clock (3 million clocks). It also wrote 21
    planted bugs the suite must catch, cocotb tests through the pins, and a decision-loop delay estimate on IHP
    cells (9.3 ns of the 16.6 ns clock, before wires). A fresh reviewer (Opus 5.5, max effort) got the diff and the
    requirements, not the builder's reasoning. It planted 64 more bugs in the core, and the suite caught every one
    that changes behaviour. In `project.v`, which the lockstep suite does not reach, 7 of 14 planted bugs passed
    every test, among them a synchroniser stage too few or too many. It added two pin-level tests that catch five
    of them; the other two are a metastability hazard and a race only a host breaking the protocol can reach. It
    also ran the pin tests on a netlist of generic gates: 7 of 7 pass. The builder then ran them on the netlist
    Yosys maps to IHP CMOS5L cells, with IHP's cell models: 7 of 7 pass. That is before layout, so it is not R12.
14. **SRAM layout setup.** A second builder subagent (Opus 5.5) built a dummy two-SRAM design and the layout flow
    config from Ken Pettit's public entry, which passes the same flow with the same SRAM, and tested it on RTL and
    on a local post-synthesis netlist with planted faults. A fresh Opus 5.5 reviewer restored Pettit's
    antenna-diode step, which the builder had dropped on a false reason, and added a check that both SRAMs' A_DLY
    pins are tied high, because the PDK model only calls `$stop`, which the simulator runs past under cocotb. The
    builder found that LibreLane's docs say plugins are not supported in its Docker container, and Tiny
    Tapeout's GDS action runs LibreLane in one; the first CI run settles it.
15. **Integration.** The main session re-ran both builders' checks, then merged the two branches and main on
    the branch `rtl-sram-flow`, following the layout builder's hand-over note, and renamed the SRAM instances in
    the layout config to where the RTL puts them.
16. **Review of the merge.** Both branches had their own full reviews, so a fresh Opus 5.5 reviewer at max effort
    read only what the merge changed and whether the two halves fit. It found that deleting the dummy design had
    also deleted the only test that both SRAMs' A_DLY pins are tied high: with one tied low, the pin tests still
    passed 7 of 7. It moved the check into the real pin tests and proved it fails on three bad ties, on RTL and on
    two gate-level netlists. It also restored a lost note in info.yaml, and checked the renamed SRAM instances
    against how Yosys, OpenSTA and LibreLane name flattened instances, replaying the power-connection patterns in
    tclsh. The main session re-ran the pin tests on the reviewed tip before pushing the branch.
17. **First layout build.** It failed in detailed routing, and a subagent (Opus 5.5) diagnosed it from the
    build's logs, reports and DEFs with its own scripts, since the flow cannot run locally: all 382 shorts came
    from 11 nets that global routing had laid over the SRAMs, because the one open end of the channel between
    their pin edges had fewer Metal3 tracks than nets leaving it. It weighed the candidate fixes against that
    evidence (a pin-edge keepout and tying the byte mask high did not address the channel's exit), moved the
    SRAMs to open both ends, and checked the new floorplan's geometry against the SRAM LEF. Two fresh Opus 5.5
    reviewers checked the numbers; the first suggested x 273.12, which keeps the macros on Pettit's site and
    track grid as well as his stripe grid. Only the next layout build can show that routing converges.
18. **Second layout build.** The main session pushed the reviewed floorplan fix, and the build passed every job.
    It checked the result against the build's own logs and metrics, not only GitHub's green mark: 0 routing
    violations, LVS "Circuits match uniquely", "Precheck passed", 7 of 7 gate-level tests, and 4.20 ns of
    setup slack. It also recorded the slew, capacitance and fanout warnings the flow does not gate on.
19. **Electrical warnings.** A subagent (Opus 5.5) traced all 78 slew, 1 capacitance and 97 fanout warnings from
    the layout build's reports: every slew violation is on an SRAM input pin, and 82 of the fanout warnings are
    clock-leaf buffers with fast edges. It found the cause in the flow's step order (the only design repair ran
    before hold buffers and antenna diodes doubled the SRAM nets' fanout) and in OpenROAD's and OpenSTA's source,
    and proposed four LibreLane settings. A light review passed it. The main session checked that each setting
    exists in LibreLane 3.1.0.dev4 before spending a layout build on it.
20. **Architecture docs.** A subagent wrote docs/architecture.md, isa.md and programming.md, checked every claim
    against the code and ran every example. It found eight places where the old bake-off README was wrong (for
    example 1,202 flops where synthesis gives 1,172) and five compiler bugs, three of which compile a different
    program from the one written. It was told not to use CAN, JTAG or SWD as examples. A light review found a
    real bug in the example's own decoder, which ignored the last 11 bits of the capture.
21. **Compiler fix.** A subagent fixed the five bugs by what one table entry can encode, kept all 19 images
    byte-identical, and fuzzed 60,000 mutated programs, which found two more crashes. Its full review was stopped
    when Mike paused the work.
22. **Held-out benches.** A subagent wrote the stranger test's scenario sheet and benches for CAN, JTAG and SWD
    outside the repo, from the sheet alone, each proven against faulty fake chips (77 checks). It was stopped at
    the pause.
23. **What a person decided.** Mike asked for the critique, set the one-week pace, approved the 503 MB download and
    GitHub Pages, picked the table-driven architecture from the bake-off table, and chose CAN, JTAG and SWD for
    the stranger test. On 2026-11-17 at 07:30 PST he paused the work: "pause, document the progress and push
    everything".
24. **The resume.** On 2026-11-21 Mike wrote "resume until all requirements are met". The main session first
    re-checked the pause note against GitHub and the post. The electrical fix's green build had missed its bar
    (slew and capacitance violations remain, which only warn), R10 went back to NOT MET until the compiler fix
    lands, and the checklist gained R15, the post's open-source rule, which the first reading had left out.
25. **The held-out folder.** Mike allowed one reviewer agent to open it ("Allow one reviewer", 2026-11-21) to
    check the stranger test's benches and export the scenario sheet. It reads and runs but does not write there,
    and reports only a verdict and counts, so what the benches hold reaches neither the builders nor the stranger.
26. **The novelty check.** The write-up's drafting agent searched public entries and prior art, and contradicted
    the project's own record: a reason the main session had given Mike for the architecture pick was false, the
    README said tests could not be edited when they could, and another entry had already published a similar
    bake-off. The main session checked each of those at its source, corrected them, and left the pick, the name
    and the write-up's claims to Mike.
27. **The order of work.** On 2026-11-21 Mike wrote "let's complete without novelty first and then right after it
    brainstorm how to make it novel". The main session paused the bench reviewer and had the write-up reworked
    to stand without a novelty claim or the stranger test.
28. **What the benches had missed.** An agent wrote pin-level tests from each protocol's definition, sharing no
    code with the benches, and found program bugs that all 14 benches had passed. The main session reproduced
    three of them with its own script on the golden model and moved R3 from MET back to NOT MET.
29. **The compiler's review.** A fresh Opus 5.5 reviewer at max effort found 14 more silent miscompiles in a fix
    for five, wrote a differential oracle from docs/isa.md, killed 77 of 77 mutants of the fixes and replayed
    3,008 compiled programs on the RTL. The main session replayed the reviewed chain onto main, re-ran the
    checks and probed the bugs with its own small programs before pushing.
30. **Corrections to this log and to the docs.** The write-up's agent checked every public claim against the code
    and proposed 52 corrections, and the main session applied those that touch only docs. The main session was
    wrong that the I2C write "never ends": run to completion on the golden model, it reads 65,536 bytes in
    1.644 seconds and reports success. Three earlier entries here overstate: the first layout's 382 "shorts"
    were 369 shorts and 13 spacing errors, the 64 extra planted bugs were reported with no list or script kept,
    and "checked every claim" against the code was the docs agent's report, which later checks contradicted.
31. **A correction to entry 30.** Entry 30 says the write-up's agent checked every public claim. The agent
    reported that it did not: it checked the claims it collected for the write-up and the passages around them,
    and did not read every public document in full. Other overstatements may remain in the public docs.
32. **The slew fix's review.** A fresh Opus 5.5 reviewer at max effort found that the new layout check could pass
    on a pre-layout estimate, that antenna violations failed nothing, and that the main-only rule for the public
    viewer never applied. It fixed all three before any layout was built. The main session confirmed the viewer
    rule in GitHub's settings, replayed the reviewed patch onto main, re-ran the checks and started the build.
33. **The slew fix's build.** The main session judged the reviewed fix by GitHub's logs: the report and LibreLane's
    own checkers show no slew, capacitance, setup or hold violation in any corner. It also traced two warnings the
    gate does not read. The power-grid failure precedes the SRAM stripes and the final check finds the grid
    connected, and the parasitic names the IR-drop step missed are diodes on the SRAMs' unused test pins.
34. **The slew fix on main.** The main session checked main's own build by the same bar: the same slacks, 0 slew,
    capacitance, setup and hold violations, precheck and 7 of 7 gate-level tests. GitHub's deployment record and
    the live site's header show that the viewer was deployed from that commit.
35. **The pin tests' review, and a wrong brief.** A fresh Opus 5.5 reviewer at max effort found gap tests that
    passed on a dead chip, a test that failed a correct WS2812 program and one more I2C gap. It did not mark the
    branch, because nothing had shown the suite working on the routed netlist. It also found that the program-fix
    agent had changed an existing test's expectation. The main session's brief had asked for that behaviour
    without Mike's decision, so the main session ordered it reverted and left the decision to Mike.
36. **The program fixes and CI.** An AI firmware agent closed 13 of the 18 known gaps in programs alone. Its audit
    found more changed expectations than the one the main session caught, and it took all of them back by
    replaying the work on the reviewed tests. For Ethernet jitter it built two frames that no receiver sampling at
    60 MHz can tell apart, instead of tuning the program to the test. The main session re-ran the suites,
    compared every gap test's body by syntax tree and left the five open gaps to Mike. It also put the compiler,
    model and lockstep suites into CI on a branch. Both changes went to fresh Opus 5.5 reviewers at max effort.
37. **The CI suites' review.** A fresh Opus 5.5 reviewer at max effort found that the main session's new CI job
    would have failed on every push: it never installed cocotb, which the test Makefile needs, and the main session
    had only run the commands on a Mac that has it. The main session reproduced the failure. The reviewer fixed it,
    replaced a guard test that 17 planted faults got past and made each suite prove that it can fail. The main
    session landed the chain after GitHub's own test and layout runs passed on the branch.
38. **The program fixes' review.** A fresh Opus 5.5 reviewer at max effort found three program bugs that 103 pin
    tests had passed, and 15 of its 65 planted bugs that those tests missed. It fixed the bugs and tightened the
    tests. It did not mark the branch, because only Mike can waive the five open gaps. The main session reproduced
    each bug on the old programs, re-ran the suites merged with main and wrote the decision on one page for Mike.
39. **The proofs.** An AI agent wrote an executable reading of the docs, proved the RTL and two netlists against it
    and tested the proofs with planted bugs and netlist mutants. The proofs found four false doc sentences and
    three golden-model bugs that the tests and earlier reviews had missed. The main session re-ran the proofs,
    replayed the model bugs, showed the lost byte with a pin test of its own, measured the turn order and latency
    on the model and corrected the docs. The proofs went to a fresh Opus 5.5 reviewer at max effort.
40. **Mike's landing decision.** Mike said they didn't know how to answer the two open questions. The main session
    reduced them to one, whether to merge the fixes with 12 added behaviours and five gaps open for now, and Mike
    answered "merge". The main session recorded the question, the answer and its limits in
    `notes/landing-decision.md`, for the two original reviewers to check their open findings against.
41. **The pin tests landed.** An agent built them, and a fresh Opus 5.5 reviewer at max effort fixed and marked
    them. The main session pushed the merge to its own branch, checked that 28 of 28 passed on the routed netlist
    in GitHub's log, checked Mike's recorded "merge" against the transcript, and only then pushed it to `main`.
42. **A hole in the pin tests.** The proofs' reviewer found from netlist mutations that the pin tests miss broken
    chips. The main session reproduced the largest case on RTL: with P4 to P7 dead, all 28 tests pass. A fresh
    agent was given the requirement in the project's words, "the tests must fail on the mutants", to fix it.
43. **Five changes the decision page left out.** The fixes' reviewer found that the page built by the main session
    omitted five behaviour changes. Mike then accepted them and left small technical calls to the main session,
    keeping spending, what counts as correct, public claims and submission. The record is in
    `notes/landing-decision.md`.
44. **A regression the review caught.** The fixes' reviewer found that the SPI target lost a reply queued between
    CS and the first clock. The main session reproduced it, compared both timings, kept the safer one as a small
    technical call and had the deadline documented and tested from both sides. The review also showed that two of
    the five changes had understated the old programs' faults, which the main session replayed and corrected.
45. **The program fixes landed.** An agent wrote them and fresh Opus 5.5 reviewers checked them, the last at max
    effort. The main session pushed the reviewed merge to its own branch, read GitHub's logs for 122 of 122 tests
    on RTL and on the routed netlist, and only then fast-forwarded `main` to it. No person reviewed the code.
46. **A plan for what is left.** Mike asked what was left for a winning submission. The main session tested a
    candidate feature on the golden model, found that a rival had published the idea, and asked one question about
    the plan. Mike answered "Yes, run it". While writing the requirements, the main session found that it had
    overstated the feature: the host, not the chip, writes the learned program.
47. **The host writes the learned program.** The main session told Mike about that overclaim and asked whether a
    host computer may write the program. Mike answered "Yes, that's fine", and the requirement now says so.
48. **Learn it, become it.** An Opus 5.5 agent built the feature from `notes/learn-and-become.md`: the learner, its
    test suites, the two table generators, a judge that alone sees the truth, the baselines and the demonstration.
    It improved the host on three of its negative controls, then froze it (a0acf17), committed ten seeded device
    families (4eb2196) and ran them once. The result was 106 exact, 15 refused and 39 copied wrong with a warning.
    It kept that result and left the host frozen. A scratch fix tried afterwards repaired 4 of the 7 unintended
    misses in a simulation without RTL, and it was not committed, since it was made looking at those devices. The
    same agent wrote the host, the devices, the families and the judge, so none of this is independent. The main
    session rebuilt the work on `main` without its private notes, with the code unchanged.
49. **A review of learn it, become it.** A fresh Opus 5.5 agent that had not built the feature reviewed it at max
    effort, from the diff, the repo and a pack of facts. It broke the code on purpose and found three breaks that
    every test passed: the sweep taken out, the judge's I2C reset left out, and an unfinished walk counted as
    finished. It added tests that fail on each, and an end-to-end test for the probe's two largest machines, which
    only the generator had been tested on. It checked the page's numbers against its own runs and corrected five
    claims, among them that an SPI register write "can be missed": all seven with a bank switch were. It left
    `learn/host` and `learn/programs` as frozen. L3 and L4 stay NOT MET, and the warning singles out no wrong copy.
    Those wait for Mike.
50. **RTL v2 (branch `rtl-v2`).** Following an architecture and strategy review, Mike approved the RTL v2 spec
    (Option A: silicon-accelerated reverse engineering and wire-speed emulation). An Antigravity (Gemini) session
    implemented the backward-compatible v2 extensions across the golden model, compiler and RTL: 1-clock indexed
    dispatch and a shared 16-rule masked Byte-Class TCAM (`gate == 3`), dual-edge 8.33 ns input sampling (`P2.half`)
    and a 4th per-machine input (`in_d`), a 32-entry Port-3 hardware pin-trace buffer (`src/protoemu_trace.v`), and
    a host-read strobe guard (`project.v`), plus an 8.33 ns 3-point deadband DPLL in `eth10_rx.fsm` that closes
    `gap_eth10_rx_jitter` (±13.5 ns IEEE 802.3 jitter), USB handshake support (TX `S[1:0]` dispatch, RX TCAM),
    16 ms 10BASE-T Normal Link Pulses in `eth10_tx.fsm`, and I2C plain read (`addr | 0x80`). Verified locally:
    Verilator lint clean, Yosys generic R4 async-reset check and IHP slow-corner timing estimate pass (2,105 flops,
    9.53 ns decision loop), 68 of 68 compiler tests, 14 of 14 bake-off benches, 50 of 50 flow tests, 323 of 323
    lockstep traces (3,050,238 clocks), 21 of 21 lockstep mutants killed, and 130 of 130 pin-level cocotb tests
    on RTL (122 existing + 8 v2 tests), plus `gap_eth10_link_pulses` and `gap_eth10_rx_jitter` passing.
51. **RTL v2 `learn` upgrade, independent third-party protocol oracle, and GDS slew fix (branch `rtl-v2`).**
    Merged `learn-on-main` into `rtl-v2` and upgraded `learn/host/table.py` and `learn/host/clone_spi.py` to use
    RTL v2's 16-rule masked TCAM (1-clock dispatch, `depth = 1`) and 4th input `P4` (`nRESET`) on SPI clones,
    enabling Flash to serve at 5 MHz and 6 MHz while honoring hardware `nRESET` from every state (`judge.clone`
    now tests `reset()` on both SPI and I2C). Added `test/oracle/` verifying UART (115.2k, 921.6k), I2C (400k,
    100k, plain read, NACK), SPI controllers (modes 0–3), and the 5 MHz v2 TCAM SPI target against unmodified
    external open-source VIPs (`cocotbext-uart` 0.1.4, `cocotbext-i2c` 0.1.2, `cocotbext-spi` 0.6.2; 6 of 6 pass)
    and wired it into `.github/workflows/test.yaml`. First `rtl-v2` GDS build (run 45093165556 on `85369b2`)
    achieved 28.8% effective utilization, 0 routing DRC errors, 0 LVS errors, 0 antenna violations, 0 max-cap
    violations, and 0 setup/hold violations in all three corners (+0.559 ns slow setup slack, +0.101 ns fast hold
    slack), failing only on 2 long-wire `sg13cmos5l_nor3_1` loader nets exceeding 2.507 ns max slew (4.61 ns and
    2.515 ns) because IHP CMOS5L leaves `LAYERS_RC` unset; fixed in `src/config.json` with
    `DESIGN_REPAIR_MAX_WIRE_LENGTH: 250` and `EXTRA_EXCLUDED_CELLS: ["sg13cmos5l_nor3_1", "sg13cmos5l_nor4_1"]`.
52. **RTL v2 sign-off, `AGENTS.md`, and merge to `main`.** On commit `78be664`, GitHub Actions run
    45097155765 passed `gds` (28.8% effective utilization, 0 DRC/LVS/antenna/slew/cap/setup/hold violations
    across all three corners, +3.5512 ns slow setup slack, +0.0997 ns fast hold slack), `precheck` ("Precheck
    passed"), and `gl_test` (130 of 130 gate-level tests pass on the routed IHP 130 nm netlist); run
    45097155470 passed `test` (130 RTL pin tests + 6 of 6 `cocotbext` oracle tests) and `suites`. Local
    `make -C test/learn` passed 82 of 82 tests. Added `AGENTS.md` with the project pitch, feature summary,
    verified figures, and agent rules, and fast-forwarded `main` to `rtl-v2` on Mike's instruction.
53. **Project renamed to `proteus` (`tt_um_mikekovetsky_proteus`).** Mike chose `proteus` as the final chip
    and repository name. Renamed `src/protoemu_{core,fifo,table,trace}.v` to `src/proteus_*.v`,
    `librelane_plugin_protoemu/` to `librelane_plugin_proteus/` (`Proteus.*` steps), `info.yaml`
    (`top_module: tt_um_mikekovetsky_proteus`), all active tests (`test/`, `test/oracle/`, `test/lockstep/`,
    `test/synth/`, `test/flow/`, `learn/lab/`), docs, and the GitHub repository (`MikeKovetsky/proteus`).
    Preserved historical log entries and frozen test random seeds (`test/test_scenarios.py`).
54. **Test suite speedups (waveform gating, Verilator cocotb, parallel sharding).** Gated full-hierarchy
    `$dumpvars(0, tb)` in `test/tb.v` so `GL_TEST` dumps only top-level pins (`$dumpvars(1, tb)`) unless
    `-DDUMP_ALL` is passed, and `-DNODUMP` / Verilator skips FST dumping. Added `SIM=verilator` support
    and `build_sim` / `parallel` targets to `test/Makefile`, plus `test/run_parallel.py` which runs 5
    balanced shards across CPU cores with duplicate/missing-test checks and merges JUnit XML into
    `test/results.xml`. Updated `.github/workflows/test.yaml` to run `make parallel`. Verified all 130/130
    RTL pin tests pass in 17.4 s under parallel Verilator and cleanly under parallel Icarus.
55. **Tang Nano 9K FPGA bitstream, Pico 2 firmware, and Proteus × Qubx Hardware Risk Gate.** On Mike's direction
    after ordering a budget Sipeed Tang Nano 9K + Pico 2 + W25Q32 + LM75A breadboard kit, Antigravity (Gemini)
    built `fpga/tang_nano_9k/` wrapping unmodified `src/` RTL v2 with a Gowin BSRAM drop-in (`sram_gowin.v`),
    verified 3.3V Bank 1/2 pin constraints (`tang_nano_9k.cst`), 6 pulse-stretched telemetry LEDs + S2 physical
    kill override, a clean open-source Gowin bitstream (`yosys` + `nextpnr-himbaechel` + `gowin_pack`: PASS at
    27.00 MHz crystal, `Fmax = 28.75 MHz`, 43% LUT4, 35% DFF, 8/26 BSRAM), `WIRING.md`, and MicroPython Pico 2
    host firmware (`pico2_host.py`, 2/2 unit tests). In parallel, built `examples/qubx_risk_gate/` — a 2-machine
    RTL v2 inline pre-trade risk gate (`risk_gate.fsm`, 127/512 SRAM entries, 1-clock TCAM + fat-finger guard +
    hardware token-bucket rate limiter with Cancel bypass + physical `P4` kill-switch + Port-3 waveform zoom),
    Verilator C++ driver, Qubx-compatible `OrderGate` bridge (Verilator + `--serial` Pico 2), automated suite
    (4/4 PASS in 0.08s: 150.0 ns NewOrder / 83.3 ns Cancel, 0.0 ns jitter, 100.0 ns mid-TX kill cutoff), and
    interactive Judge Mode TUI (`make -C examples/qubx_risk_gate demo`). Updated `README.md` with Mike's live
    TUI screenshot and annotated die image, updated `docs/{architecture,isa,programming}.md` for RTL v2, and
    drafted `WRITEUP.md`. Zero lines of `src/` RTL modified; all 130/130 RTL pin tests remain green.
56. **Independent project review and supplemental simulation (2026-12-12).** At Mike’s request, Codex reviewed
    `2cae77c`, checked the CI evidence and ran local compiler (68/68), flow (50/50), bake-off (14/14), Pico
    mock (2/2), Qubx (4/4) and learner tests (80 passed, 2 archive errors across 82 tests in two groups).
    Temporary probes reproduced a complete altered UART frame during a kill, SPI reset behavior with CS low,
    lost trace time after saturation and Ethernet receive failures at different start phases. In scratch copies,
    separating the historical archive reference from its seed restored 6/6 family tests. Alternating preamble
    acquisition timing improved the two-polarity Verilator sweep from 132/170 to 166/170 while retaining 130/130
    existing RTL pin tests. Four cases remain open. Compared TCAM and tree dispatch on two known SPI models.
    The report, reproductions and experimental changes were kept outside the checkout. Hardware was not tested.

57. **Review fixes and regression evidence (2026-12-12).** At Mike's request, Codex implemented the
    two-phase Ethernet receiver, the opt-in SPI select guard, continuous-prefix trace capture with a
    truncation flag, the five-byte order reply and its receiver, the Pico 2 wiring and host changes,
    27 MHz probe images, and the digest-checked historical replay with unchanged device seeds. Added
    regression CI, a one-device swap demo, a reset connectivity checker and the verification snapshot.
    The simulation demo learned 51 flash states, used 204 entries and matched 29 controller transactions.
    The full learner suite passed 85/85 after an earlier run crossed probe regeneration and failed its
    consistency check. The expanded stopped/running-clock reset test and both board-clock tests also
    passed separately. Qubx passed 7/7 with 1,024 kill offsets and Pico mocks passed 5/5.
    Pin checks passed 130/130 each in Icarus, Verilator and pre-layout IHP functional simulation.
    The Ethernet suite passed 596/596 each in Icarus and Verilator. The four paired I2C cases passed. The optional
    historical gap suite passed 4/5 because its unflagged direct read contradicts Scenario 7. Both
    original tests remain unchanged. Lockstep matched 324/324 traces over 3,054,352 clocks and detected
    23/23 mutants. All 6 oracles, 68 compiler tests, 14 benches, 191 harness checks, 50 flow tests,
    four trace boundary cases, lint, model self-check and the 8E1 example passed. Verified structural
    reset connectivity for 2,114 flops and observed rejection of a disconnected reset. The Tang Nano
    build met 27 MHz. No new ASIC layout, routed tests, physical measurements or submission were made.

58. **Blind SPI swap (2026-12-12).** Mike asked to turn the learning feature into a judge-chosen
    hardware challenge. Codex added an optional bounded SPI discovery pass, a slower 27 MHz probe
    image, the isolated bridge, private card generator, RP2040 target and independent controller,
    transcript checks, one-bit image mutation, a saved pin replay and regression tests. The host learns
    through the existing load/exchange interface. The challenge design and fixture are from the same
    project. Choosing fresh values does not make this an independent protocol evaluation.
    Built a target UF2 with Pico SDK 1.5.1, tested its C edge handler natively, and simulated both the
    60 MHz and 27 MHz configurations. No boards were connected and no firmware was flashed.
    The public PROTEUS! example used 3,328 queries under the read-window contract versus 64,389
    with the general learner. Both and the 27 MHz rehearsal emitted identical 901-byte images.
    At 6 MHz the controller matched 3,606 transactions. The exhaustive product covered 809 pairs
    and 206,674 steps including resets. A missing device and a one-bit mutation were both caught.
    The 27 MHz simulation matched at 2.7 MHz. Twelve additional randomized cards passed the
    controller, model and negative checks. These were development runs on our own fixture.
    Full learner discovery passed 92/92. A later 21/21 focused run covered the nine challenge
    tests, including two added cases for a two-read machine and a silent mode, giving 94 distinct
    passes. The 18/18 follow-up included board clocks and selected reset. Pico host mocks passed
    5/5. MicroPython cross-compilation passed for 16 files. The fresh Tang bitstream matched
    the prior binary, met 27 MHz with a 27.88 MHz estimate and had one dedicated-route warning
    on ui_in[2]. Routing completed with zero errors. A local public rehearsal kit packages the
    sample firmware, controller, host bridge, bitstream, wiring notes, checksums and pin replay.
59. **Adversarial Exchange (2026-12-12).** Mike asked for a trading feature and a team to
    implement and test it. Codex split the venue program, gateway and Qubx replay, and
    independent Icarus checker across three agents. Codex wrote the second Proteus program
    for arrival timing, joined the simulators at their pads, and integrated the search,
    evidence and replay. The lab uses a synthetic one-order protocol. We deliberately
    planted the two ledger faults and the pending-exposure mistake in our own clients.
    The first scheduler could fire on a stale high ARMED input. A fresh-edge wait fixed it.
    The regression caught the old image and all 256 schedule codes passed. The bridge
    compares settled levels on ticks when both chips change outputs. The two venue
    images use 100 entries apiece and differ in row 15. The scheduler uses 125 entries.
    The 33/33 exchange tests included an independent Icarus pin oracle with 134 races,
    six rejects, reset and reload, and a wrong-policy control. The Verilator sweep
    covered 132 distinct sessions. The reference matched all of them. Our two fault
    injections missed 66 fills and double-booked 33. Four minimal witnesses reproduced.
    Both the saved programs and a complete fresh run were checked. Shifting an edge
    and changing an image bit were detected. Separate offline Qubx 5.9.0 tests passed
    5/5. Its account manager matched all 132 sessions over 396 events with synthetic
    prices, trade identities and times. NumPy issued two deprecation warnings in Qubx.
    Codex exercised the replay's 528 gateway and schedule combinations, including
    the optional Qubx results, and checked keyboard navigation and narrow layouts.
    The existing gate passed 7/7. The simulated exposure example ended at 120 and
    60 shares under the two host policies. The 100-share cap applied on the host.
    After refreshing cached builds from an old CAD path and installing the oracle
    packages in a temporary directory, both simulators passed 130/130 pin tests
    and the third-party oracles passed 6/6. Lint, 68 compiler tests, 14 benches
    and 50 flow tests passed. No physical chip, live order or external account was used.
60. **Mystery Exchange (2026-12-12).** Mike asked to combine the two flagships and
    swarm implementation and verification. Codex assigned independent SystemVerilog
    reference hardware, the learned-table compiler and two-chip testbench, and the
    gateway search and optional Qubx adapter to three agents. Codex integrated them
    through the existing SPI classification tree, locked child and the stock 3 Mbaud
    receiver, built the commitment, evidence, arithmetic comparison, replay and UI,
    and wrote integration tests and documentation. The reference circuit and the
    learner are both from this project. The ASIC RTL did not change for the example.
    The probe bench records ten UART cells. A Verilated Proteus receives these cells
    before any answer goes to the learner. The host infers the six-symbol state table
    and freezes the replacement before reveal. Replay of the last byte is specified
    separately. For the public card, 1,390 queries and 5,589 replies yielded 16 states
    and a 261-row program with three TCAM rules. The abstract check covered 96 edges.
    A reviewer identified missing checks for truncated logs and successors before
    resend. Codex added both and a checksum check before the optional account replay.
    The timing check covers 1,056 combinations twice. The full public comparison
    matched 12,890 bytes in 2,548 sessions, detected one corrupted SRAM bit and
    reproduced four shortest failures out of 399 short histories. The four client
    errors are planted. Three fresh private-card comparisons passed. The referee tests
    rotate all 36 clip partitions per order across all 64 priority masks. Only a subset
    of the 82,944 combinations went through full discovery and replacement.
    A second-card test initially compared a fresh clone with the original still at
    the last probe state. Resetting both fixed the fixture. The final suite passed
    36/36. Optional Qubx 5.9.0 tests passed 6/6, with two upstream NumPy warnings.
    Positions and deals agreed in all 399 histories under both synthetic notification
    orders. Replays changed lifecycle status in 40 histories with fill first, zero
    with rejection first. This does not establish a Qubx defect. The prior exchange
    suite passed 33/33, targeted learner, isolation and SPI challenge tests 35/35,
    compiler tests 68/68, flow tests 50/50, and RTL lint was clean. No physical
    hardware was used and no live orders or external messages were sent.

61. **Documentation and replay verification (2026-12-12).** Mike asked for the
    project’s strengths to be easier to see. Codex rewrote the public overview,
    competition draft, reference and demonstration guides, test instructions
    and board notes. It added orientation to the historical records while
    retaining prior decisions, findings and agent rules. The new timing diagram
    uses the measured second race in the public venue report at offsets 0 and
    +1. Codex included self-contained HTML captures for the two public cards
    and a guide to regenerating them. The SPI run used 3,328 queries in the
    fast profile and 64,389 in the general learner. Both produced identical
    901-byte images, matched 3,606 transactions and checked 809 reachable
    RTL pairs and 206,674 transitions and resets. The flash swap separately
    matched 29 transactions. The venue replay matched 12,890 event bytes
    over 2,548 sessions. Both exchange demos, both account replays and the
    order-gate showcase ran offline.

    Local checks passed 94/94 learner tests in one discovery run, 130/130
    pin tests on each of Icarus and Verilator, 6/6 protocol oracles, 4/4
    paired I²C cases, four trace checks, 68/68 compiler tests, 191/191
    harness checks, 14/14 scenarios for each of three candidates, each
    candidate’s additional checks, 50/50 flow tests and 5/5 Pico mocks.
    The trading suites passed 36/36, 33/33 and 7/7. After correcting the
    optional test module name, 11/11 Qubx checks passed. The replay matched
    all 132 single-order accounts. Both two-order notification sequences
    preserved positions and deals in all 399 histories. The status observation
    repeated in 40 versus zero histories.

    A stale generated Make dependency pointed to an old Verilator directory.
    Codex set aside the ignored lockstep cache and rebuilt. The model matched
    324/324 traces over 3,054,352 clocks and all 23/23 mutants were detected.
    RTL lint passed. Synthesis reproduced 2,114 asynchronous reset connections,
    two SRAM macros and the 10.012 ns pre-wire decision estimate. Codex ran
    the worked UART and classifier, checked local Markdown links and tables,
    parsed the SVG, checked the replay scripts and verified the generated
    evidence table. This documentation pass changed no RTL or tests. The
    mapped pin, Ethernet phase and board build results come from earlier
    runs. No new ASIC layout, routed simulation or physical board test ran.

62. **Pre-submission review (2026-12-12).** Mike requested a team review.
    Three Codex reviewers examined the RTL and compiler, the learning lab
    and the trading examples. The lead checked the public revision, build
    evidence and CI, reproduced the priority failures and wrote the
    [review and runnable probe](pre-submission-review.md). Tests exposed
    an order commit after kill acknowledgment, a missed SPI reply bit and
    a FIFO wait compiled as a pin test. The review also used controlled
    report corruption, monitor faults and timing variations to check
    whether the verification tools detect bad evidence.

    A clean copy including the local candidate files passed RTL lint,
    130/130 pin tests on each simulator, 36/36 Mystery Exchange tests,
    33/33 Adversarial Exchange tests and 7/7 gate tests. The public SPI
    rehearsal matched 3,606 transactions. Separate checks passed 68/68
    compiler tests, 50/50 flow tests, 14/14 table-model benches and 768/768
    classifier comparisons. The Tang build met 27 MHz. An offline Qubx
    cross-check varied event timestamps and delivery order independently.
    The review changed only notes and the requirements checklist. No new
    ASIC layout, physical test, publication or submission took place.

63. **Repair and release checks (2026-12-12).** Mike requested a team
    implementation of the [review findings](pre-submission-review.md) and
    authorized publication on main with GitHub Actions. Three Codex workers
    handled trading programs and replays, the learning lab, and the compiler
    and trace recorder. The lead integrated the changes, separated FPGA
    clock configurations, hardened layout and mutation checks, and added
    CI checks for classifier behavior and the verification snapshot.

    The three priority probes now reject the disabled order, return
    `FF 27` with MISO driven at the revised SPI timing limits, and reject
    the ambiguous FIFO condition at compile time. Tightening the timing
    contract retained the public 6 MHz program. The gate charges its rate
    allowance at the commit trailer. A second Qubx control varied delivery
    and event time independently over 1,596 cases.

    All 100 learner tests passed, including the 56 SPI boundary cases,
    27 MHz timing check, receipt validation and capture fault injection.
    The same 130 pin tests passed on Icarus, Verilator and the mapped IHP
    netlist. Both simulators passed 596/596 Ethernet cases. All six
    independent protocol tests and the four paired I²C command tests
    passed. The frozen historical I²C conflict remained 4/5. Compiler tests
    passed 73/73, trace tests 8/8 and classifier comparisons 768/768.
    A clean export passed 53/53 flow tests and 324/324 traces over
    3,054,352 clocks. Every one of the 23 mutations produced confirmed
    mismatches. The FPGA build reached a routed estimate of 28.12 MHz
    for a 27 MHz constraint. The three trading suites passed 10/10,
    34/34 and 36/36, plus 12/12 offline Qubx tests. ASIC signoff is
    reported separately in the [GDS workflow](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain).
    No live account, physical board or competition submission was involved.

64. **Public build and layout tool version, 12 December 2026.** Codex
    published `8afab04` at Mike's request, cloned it and reproduced both
    replay files byte for byte. [Tests](https://github.com/MikeKovetsky/proteus/actions/runs/49069050021)
    and [docs](https://github.com/MikeKovetsky/proteus/actions/runs/49069049998)
    passed. The [first layout](https://github.com/MikeKovetsky/proteus/actions/runs/49069050052)
    reported 488 routing errors, shorts to VPWR inside the lower SRAM
    and one fast hold violation. The action had switched from LibreLane
    `3.1.0.dev4` to `3.1.0rc1`, also changing the IHP PDK. Codex selected
    the [previous build's version](https://github.com/MikeKovetsky/proteus/actions/runs/45129121090)
    through the action's version input. The new workflow test failed
    without that input and all 54 flow tests passed with it. The RTL,
    physical constraints, layout checks and independent precheck stayed
    unchanged. Each layout result belongs to its own run.

65. **SpanRail blind protocol assessment, 13 December 2026.** Mike asked
    for a protocol chosen outside the project and a team implementation.
    A GPT-6.3 Astra design session in a separate empty workspace received
    a neutral brief, picked the conveyor application and wrote the spec,
    worked example, reference and grader. The [challenge receipt](../examples/spanrail/results/challenge.json)
    records one draw and the pre-implementation freeze. The grader accepted
    74 valid cases including the example and rejected 278 negative controls.

    Using the public specification, Codex wrote the table program and
    synchronous host. Three workers built the pin harness and controller
    tests, developed independent public waveforms, and examined whether
    a fixed autonomous program could see the necessary inputs. A recorder
    heartbeat followed by travel exposed a late gate write in development.
    The team changed the scheduling of reply writes and added the failing
    sequence to the timing sweep. No RTL, instruction or compiler changes
    were made.

    A [frozen candidate](../examples/spanrail/results/candidate.json) ran
    once on the sealed batch. A separate AI referee verified both manifests
    and all 24 candidate input files before and after the run. It reported
    [73/73 passing](../examples/spanrail/results/result.json). The sessions
    shared a local account. No human auditor or physical host was involved.
    The companion performed queue and application work throughout the test.

    A fresh export passed 36/36 public tests, including 99 pin traces over
    26,063,779 clocks. The extended synthetic host sweep passed 2,894,347
    schedules. The on-chip parity mutation and absent host both failed as
    expected. Verilator and Icarus each passed all 130 existing pin tests.
    Compiler tests passed 73/73, flow tests 54/54 and table benches 14/14.
    These local results add no new ASIC layout or competition submission.
    Codex added the dated result to the [test instructions](../docs/info.md#spanrail-blind-protocol-test)
    and verification table, then verified the receipts and reran the 36
    public tests. The sealed score comes from the original run.

66. **Minecraft trading floor, 13 December 2026.** Mike proposed a
    playable Minecraft version of Proteus and selected Claude Opus 5.5
    for implementation. Codex first prototyped two Java simulators for
    the generic Yosys netlist, connected the pins and compared them
    with the existing Verilator experiment. Opus received the prototype
    and the task of building the Fabric mod. Codex wrote the netlist
    exporter, launcher and independent checks. The project uses Minecraft
    Java Edition with Fabric, a two-state digital simulation and functional
    SRAM models. The RTL stays unchanged.

    Codex compiled the standalone Java engine and compared it with fresh
    Verilator runs. All 132 sessions matched over 520,212 paired samples.
    Substituting the wrong venue image produced a mismatch on the first
    tie at clock +36. Varying the clock budgets across the 132 races
    also reproduced all 132 UART streams and 396 positions from the
    three gateway models. Two additional uninterrupted runs matched
    the programmed contents of all 450 used table rows. The
    exporter and comparison suite passed 10 tests, the existing exchange
    suite passed 34 and the compiler passed 73.

    Opus implemented the Fabric mod, gate simulator, trading floor,
    block assets and 13 passing Java tests. Codex added the first-run
    tour, lettering, desk and ledger views, clickable SRAM policy,
    individual wire inspection and world protections. Codex verified
    the packaged mod against the same 132 fresh RTL sessions and
    operated the [Minecraft client](../examples/minecraft/) through
    Fabric's game tests. Six completed races agreed on pin checksums,
    event bytes, timing and share balances. Breaking a gate interrupted
    another race, and the test repaired it before the final replay.
    A separate two-launch test confirmed that all 19,405 managed blocks
    and the three settings survived a save and reopen. The screenshots
    come from the game client. These checks used a local Fabric
    development setup and synthetic orders.

67. **Public browser simulator, 13 December 2026.** Mike selected a
    standalone [3D trading floor](https://proteus-trading-floor.mkovetsky.chatgpt.site)
    with original graphics. Codex compiled the synthesized gates and
    both register edges to WebAssembly, implemented the paired driver,
    SRAM, UART and three client models, and built a procedural Three.js
    scene with inspection, trace scrubbing and CSV export. The site
    distributes no Minecraft client, mod, captures or game artwork.

    The [reproduction test](../examples/trading-floor/verify.py)
    compared 132 sessions with fresh Verilated runs. All 520,212 pin
    masks, 132 event streams, request and verdict times, 396 positions
    and 450 programmed rows matched. The swapped image, malformed stop
    bit and invalid offset were detected. In a private browsing session,
    Codex also ran all 132 cases through the published worker. SHA-256
    digests of the concatenated pin windows and the decoded reports
    matched the independent RTL comparison. A subsequent CSS-only
    publication corrected overlapping labels at 320 pixels. The site
    runs synthetic orders. The ASIC sources and layout are unchanged.

68. **Guided trading floor, 13 December 2026.** Mike found the chip
    names and the first screen confusing. Codex renamed the racer and
    venue in the interface to Sender and Exchange, added a four-step
    race with measured arrival times, explained the three share counts
    and added contextual help for mouse, touch and keyboard. Visitors
    can skip the guide and operate the simulator directly. The guide
    sets inputs and reads the same simulated pins and receipts as the
    full controls.

    Codex published version 3 at the existing public address and tested
    all four steps, the signal trace, chip explanations and free play
    there. Local browser checks included phone-sized viewports, replay
    and back navigation. The expanded comparison passed 132 schedules,
    520,212 pin samples, 396 positions, 450 SRAM rows, four guided lessons
    and all three fault checks. These were functional checks. No
    independent visitor comprehension test was conducted.

69. **First-visit tests and revised guide, 13 December 2026.** Mike
    requested fresh Luna walkthroughs and iterative copy changes. A
    local agent reported receiving the repository guide and stopped
    before browsing. We excluded that run. Four separate GPT-6 Luna
    sessions at low reasoning effort viewed only the public interface
    from fresh scratch folders. Two saw the original guide, including
    one visit that still displayed the earlier buttons after a release.
    The next two saw the revised desktop and phone layouts.
    [First-visit notes](../examples/trading-floor/first-visit.md)
    separate the observations by version. The runs used one model.
    No human comprehension rate was measured.

    Codex revised the chip roles, walkthrough, timing labels, receipt
    explanations and trace, and added a way to resume the guide after
    experimenting. Public version 7 passed a browser check of the four
    steps, custom timing, resume and repeated receipt. Codex checked
    the step heading at 17 widths and tested resuming steps 1 through 3
    locally. The last navigation change was tested by Codex only.
    The comparison passed 132 schedules, 520,212 pin samples, 396
    positions, 450 programmed rows, all four lessons, reply descriptions
    and three fault checks. The simulator engine and chip are unchanged.

70. **Learn & Replace, 13 December 2026.** Mike asked to show how the
    chip learns from another device. Codex implemented and published
    [Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn)
    alongside Race. A simulated Proteus receives the serial output of
    a separately synthesized exchange. Browser software infers the rules
    from those bytes and reprograms the same chip. The learner assumes
    the two-order exchange family and its six inputs. The host records
    comparison traces after learning, disconnects the original, and
    runs a second Proteus as the test sender.

    Codex added the [build and checks](../examples/trading-floor/README.md),
    the 3D swap, bit and SRAM inspection, fault injection, repair and
    evidence export. A first comparison exposed two pulled-up unused
    pins in the RTL test fixture. The check now asserts those levels
    and compares every tick on the four connected pins. Three venues
    passed 1,746 queries and 6,930 bytes against Icarus, 288 transitions,
    198 manual trials and 198 one-bit faults against Verilator, and
    198 repairs in the browser engine. All 132 Race schedules still
    matched. On public version 8, Codex verified the four Race steps,
    navigation, 96 matches each on the example and a random exchange,
    and the example’s first mismatch at tick 59 and subsequent repair.
    The chip RTL is unchanged. These checks used digital simulation.

71. **Project-informed review, 13 December 2026.** Mike requested a
    second comprehension exercise with reviewers who knew Proteus.
    GPT-6 Luna reviewers received the project guide and different
    perspectives. On version 8 two used the live site. One session
    could not open a browser. A separate reviewer used screenshots of
    a random run. That reviewer attributed the copy’s job to the
    second chip. Codex revised the role labels, the handoff and the
    recording comparison, marked the simulated trades and separated
    the 96 tests from a single manual trial on public version 9.

    Codex extended the browser checks for the timing, quantity and
    error descriptions. Three venues passed 1,746 queries, 6,930 bytes,
    288 transitions, 198 manual trials, 198 memory faults and 198
    repairs. Race still passed 132 schedules and four lessons. On the
    live site a one-tick-early cancellation produced a false 110-share
    reply at tick 58 after a bit flip. A random exchange changed from
    50 to 40 at tick 59. Both repairs restored agreement. The chip
    and inference algorithm did not change.

    Fresh reviews of version 9 identified the two jobs after the swap.
    A phone report called a three-ticks-late trial one tick early.
    Codex checked the recorded screen text, reproduced both settings,
    and added direct early, tie and late choices in version 10. An
    incomplete report associated exporting evidence with a repair.
    Codex verified the mismatch persisted after export. All six opening
    choices on the public example matched the recordings. The
    [walkthrough log](../examples/trading-floor/first-visit.md)
    separates model observations from checks performed by Codex.

    A subsequent phone review reached the requested early timing but
    summarized a fault from the late trial alongside it. The recorded
    actions showed a timing change before fault injection and a new
    exchange afterward. Codex also reproduced a transient stale reply
    immediately after changing the input. Version 11 hides the previous
    result while the worker runs and identifies the active rules and
    order. Checks included 66 rapid control inputs and the full
    three-exchange comparison above.

72. **Narrated demo, 13 December 2026.** Mike requested an educational
    video. Codex wrote the [script](../examples/trading-floor/film/narration.txt),
    rendered the simulator’s 3D board with explanatory graphics and
    composed the score. ElevenLabs v3 supplied synthetic English speech
    through fal. The [capture script](../examples/trading-floor/film/capture.mjs)
    reran both tie policies, the 96 replacement tests on the default
    exchange and an order before, during and after a one-bit fault.
    The film uses simulation traces. Camera motion, controls and timing
    were staged for the explanation. The video files were delivered locally.

73. **The Third Confirmation, 13–14 December 2026.** Mike wanted the
    learning and trading demonstrations to explain each other. Neon
    suggested simplifying the story. Codex wrote the revised
    [narration](../examples/trading-floor/film/third-confirmation.txt),
    reran Mystery Exchange, animated the board and receipts, and mixed
    the score. ElevenLabs v4 generated the English narration through
    fal using the Sael voice.

    The [capture script](../examples/trading-floor/film/confirmations.mjs)
    checked 5,589 probe replies and 960 clock samples for the two timings.
    The simulated exchange and replacement matched on 12,890 events in
    2,548 sessions. The three confirmations refer to two trades. Each
    of the four planted accounting faults was also reproduced in a
    separate two-message test. Codex checked both local video exports,
    captions, chapters and the link encoded in the closing QR code.

74. **The Missing Chip, 14 December 2026.** Mike asked why the trading
    demonstration needed hardware. Three GPT-6 Luna reviews of the
    previous film understood the exchange swap but found the hardware
    role unclear. The reviewers used frames and subtitles. Codex excluded
    an attempt with prior project notes and an incomplete viewing.

    Codex wrote the [new script](../examples/trading-floor/film/the-missing-chip.txt),
    rendered the socket, controller, timing diagrams and simulated Proteus
    dies, and composed the audio. ElevenLabs v4 supplied the Sael voice.
    The [capture checks](../examples/trading-floor/film/socket.mjs) used
    fresh runs of the SPI challenge and Mystery Exchange. The SPI comparison
    matched 3,606 transactions at 6 MHz and detected the empty socket.
    The extra delay on the red curve illustrates a missed sampling edge.
    The trading example shows the planted first-fill fault at a one-clock
    offset. Both examples are digital simulations. The narrated exports
    and offline replays were delivered locally.

75. **A Copy of a Copy, 14 December 2026.** Mike wanted a single
    one-minute experiment that showed both the replacement and the
    trading race. INK drafted alternatives. Mike chose the opening and
    approved the [script](../examples/trading-floor/film/a-copy-of-a-copy.txt).
    Codex developed the [two-generation test](../examples/trading-floor/film/lineage.py)
    and [capture checks](../examples/trading-floor/film/lineage.mjs),
    animated the three modules and composed the score. ElevenLabs v4
    supplied the synthetic Sael narration.

    Each generation used a fresh host learner and a simulated Proteus
    receiver. The baseline second copy matched the original on 12,888
    replies. After changing order 1's first tie rule in the first copy,
    the new second copy matched a separately configured reference on
    12,888 replies. Codex checked the exact compiled images, 5,589
    probe replies and 2,880 simulated clock samples. The chip runs the
    loaded program. Learning takes place on the computer.

76. **Star Battle feasibility, 14 December 2026.** Mike asked whether
    Proteus could impersonate Jane Street’s earlier puzzle chip. Codex
    used the published rules and an independent reconstruction by
    sraghup7 to write the [program and test benches](../examples/starbattle/).
    The program checks the board on the unchanged RTL. A model of an
    external shift register supplies the parallel interface.

    A local script compared the published waveform and the independent
    gate simulation with Proteus. Both treatments of the floating input
    matched their respective references on 1,113 boards at a modeled
    100 kHz puzzle clock. Mirroring the region map changed the winner.
    At 200 kHz the first reply arrived too late. This was a programmed
    simulation with known rules. No automatic discovery or physical
    swap was attempted.

77. **Automatic Star Battle recovery, 14 December 2026.** Mike asked
    whether we could infer the behavior without supplying the rules.
    Codex knew the published puzzle and built a specialized
    [host tool](../examples/starbattle/discovery/) for counting and
    pair constraints. It uses Yosys, decision diagrams and Z3 on
    sraghup7’s reconstructed circuit. The discovery process takes the
    gates and interface contract. It runs separately from the earlier
    program and its test inputs. Codex also generalized the shared
    code generator and verified that the original images stayed identical.

    The solver found one winning input and five distinct replies. Each
    fixed interpretation of the floating input passed the symbolic check
    of the recovered model. Codex compared the compiled programs against
    the independent circuit on 1,113 boards per image. The chip executes
    the generated program autonomously. A separate 2,212-query experiment
    using only pins produced three replies and no winner.

78. **Star Battle demo, 14 December 2026.** Mike asked for a demonstration
    of automatic recovery. Codex built an [offline browser experiment](../examples/starbattle/demo/)
    and a silent video from the running app. The browser analyzes a
    prepared gate graph, finds the winning input and fills a linked
    program template. The chip simulator comes from the trading floor.
    A digital model holds the undriven hint wire low.

    Codex compared 12 browser test boards with fresh Icarus and
    Verilator runs, injected a fault in each of the five response
    paths and checked each repair. The browser tests exercised the
    walkthrough, board edits, keyboard control, signal viewer and
    export. No new RTL or physical measurement was involved.

79. **Star Battle in 3D, 14 December 2026.** Mike requested the earlier
    film’s chip style, narration and subtitles. Codex wrote the
    [script and player](../examples/starbattle/film/), adapted the prior
    chip geometry, modeled the puzzle board, composed the score and
    rendered the local one-minute film. ElevenLabs v4 generated one
    synthetic Sael take. A local transcription of the spoken section
    matched the script after normalization.

    The film samples simulated logic and memory. The offline player
    reruns the existing experiment when a viewer edits a board. Codex
    checked 24 caption cues, playback, seeking and ten live trials,
    including faults and repairs, and checked layout at seven widths.
    The quote depends on holding the reconstruction’s undriven wire low.

80. **The Stand-In, 14 December 2026.** Mike requested a film about
    replacing an undocumented part. Codex wrote the [script and animation](../examples/blind_swap/film/),
    adapted the earlier 3D package model, composed the music, and used
    a single synthetic Sael take from ElevenLabs v4. The premise is
    fictional. We chose the message and generated a new card for the
    existing SPI lab. The isolated host learner received the protocol
    assumptions and learned the behavior through the probe program.

    The controller matched 3,606 transactions with the learned replacement
    in RTL simulation. Changing one bit in row 73 changed J to K.
    Codex checked 352 sampled bits in the gate replay, compared the
    exported speech to the script by local transcription and exercised
    the offline pin replay at two widths. Media stayed local.

81. **Submission roadmap, 14 December 2026.** Codex checked the organizer’s
    announcement and GitHub Actions jobs for `60922cf`, updated R6, R7 and
    R12 for that commit, and drafted the [submission roadmap](../ROADMAP.md).
    A fresh Verilator rehearsal of the film card at the simulated 27 MHz
    core clock matched all 3,606 transactions at 2.7 MHz SPI. Both the
    empty socket and the one-bit fault were detected. The working tree
    passed 5/5 Pico host mocks, 36/36 Mystery Exchange tests and 36/36
    public SpanRail tests. The SpanRail check verified the records and
    program without rerunning the private cases. No physical test or
    submission took place.

82. **Release rehearsal, 14 December 2026.** Codex paired The Stand-In
    with the [interactive replay](../examples/trading-floor/dist/swap.html),
    wrote the release and playback checks, added CI coverage for the SPI
    film and public SpanRail suite, and revised the competition write-up.
    Codex traced the 147 fanout warnings per corner at `60922cf` to 139
    clock drivers and eight SRAM write-mask drivers. The six RTL files
    in the layout artifact matched the local design byte for byte.

    In a clean copy, Icarus and Verilator each passed 130/130 pin tests.
    All 100 learning tests, 596 Ethernet cases and 36 public SpanRail
    tests passed. The SPI film matched 3,606 controller transactions and
    208,222 transitions and resets. Codex checked playback and the bit
    flip at five viewport widths, rebuilt the Tang Nano 9K bitstream and
    prepared offline film, bench and review materials. These checks used
    simulation and desktop tools. Public CI for this candidate, human
    review and a physical board test remain separate steps.

83. **Gate replay of The Stand-In, 14 December 2026.** Codex wrote a
    [pin-level testbench](../examples/blind_swap/film/replay.sv) and
    [controller check](../examples/blind_swap/film/check_gates.py).
    With the original controller generating requests and checking the
    sampled responses, Icarus matched 3,606 transactions and 71,312 bits
    on each of two functional netlists. One was a fresh IHP mapping.
    The other came from the `60922cf` layout artifact. Each caught
    the one-bit change on the fifth transaction of a separate run.
    The complete logs matched byte for byte. The checker accepted a
    complete and a short capture and rejected eight altered captures.
    No wire delays or physical boards were used in these simulations.

84. **Public chip overview, 14 December 2026.** Codex redesigned and
    published the [Proteus landing page](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap)
    as Site version 13. ImageGen created the package and board illustration.
    Codex projected the logo and a cutaway onto it. The bond wires are
    illustrative. The die image comes from the GDS render in the
    [`8f57404` layout run](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721).
    The gate replay still refers to `60922cf`. Codex added the first-byte
    display to the two recorded captures and moved the trading race to
    [its own page](https://proteus-trading-floor.mkovetsky.chatgpt.site/race).
    The [new landing tests](../examples/trading-floor/check_landing.cjs)
    and the existing player tests each passed at five sizes. A separate
    sweep checked the layout at 37 widths. Signed-out desktop and mobile
    browser checks covered the die viewer, film, damaged pin replay,
    entry into both trading demos and the old manual-controls link.
    No circuit, chip program, measured trace or narration changed.

85. **3D chip view, 21 December 2026.** Tiny Tapeout's layout viewer
    crashed on Mike's iPhone. In desktop Chrome its page peaked at about
    1.35 GB. Claude Code reduced the published `8f57404` layout to
    126,658 boxes with [chip_boxes.py](../examples/trading-floor/chip_boxes.py)
    and wrote a [WebGL viewer](../examples/trading-floor/dist/chip.html)
    whose page used about 140 MB in the same browser. The landing page
    embeds it on request. The [landing tests](../examples/trading-floor/check_landing.cjs)
    now also check the embedded and full-page viewers and passed at five
    sizes. Codex published the result as Site version 14, and Claude Code
    opened both live viewers signed out at phone and desktop sizes. All
    of this ran in desktop Chrome. No circuit or chip program changed.

86. **Shadow mode, 21 December 2026.** Mike asked what to build next and
    then said to build everything on the list. Claude Code proposed running
    the learned copy beside its original and wrote it. The [monitors](../learn/host/shadow.py)
    share the table with the copy, the learner takes recorded conversations
    as counterexamples, and the [bench](../learn/lab/shadow.py) reads the chip
    while the bus is live. No RTL changed. The generators still write the
    same images for 40 devices. The full suite first failed one test, because
    a constant had hidden a planted fault. That was fixed before the commit.
    On 160 devices seeded from that commit, `1772161`, all 32 with a hidden
    sequence were corrected.

87. **A review of shadow mode, 21 December 2026.** A fresh Claude agent that
    had not built it tried to break the claim on RTL. It confirmed that no
    truth reaches the learner. It also reproduced real faults. After a device
    reset or a late look, the host could hand the learner a conversation in
    which the copy was right. The SPI comparison ran while CS was high. The
    published timing limits were the replacement's. A run with an unflagged
    mistake still passed. It asked for plainer claims, above all that the
    result depends on how often the controller opens the hidden page.
    Claude Code fixed the four faults, added seven tests and rewrote the
    claims. The suite passed 115/115. On 160 new devices seeded
    from the fixed commit, `1bbfed3`, all 32 hidden sequences were corrected.
    On the routed netlist, shadow mode matched RTL for 1,101,924 clocks.

88. **Sealed CAN, JTAG and SWD scenarios, 21 December 2026.** One Claude
    agent wrote nine scenarios with benches in a folder outside this
    repository. A second one reviewed them, fixed ten defects and planted 154
    faults, all caught afterwards. Neither wrote a Proteus program. The agent
    that edits these docs knows the scenario names and rules, and has not
    opened the benches. The scored run waits for Mike to accept the sheet.

89. **The write-up rebuilt, 22 December 2026.** Claude Code reordered the
    README and [write-up](../WRITEUP.md) around the three steps, added what is
    new and what earlier work it builds on, explained the power-grid warnings
    in the layout report and moved the side projects to one table row. It
    also corrected the repository's GitHub description, which credited a
    scored loop that was never built. A fresh Claude agent then read it as a
    judge and checked each number. The run's figures recomputed exactly. It
    found a secret described as unknown that we had chosen, credit to Ken
    Pettit that was too small, two earlier draws not mentioned and protocols
    listed as new that the design was chosen on. All are corrected. Mike has
    not reviewed the text yet.

90. **A newer LibreLane, 21 December 2026.** Tiny Tapeout's default moved to
    3.1.0rc1, which failed this layout with 488 routing violations. Claude Code
    traced them to two nets that global routing sent over an SRAM. It also
    found that the separate power shorts come from a Metal4 band in the SRAM's
    LEF that its layout does not have. Four branches with a trimmed LEF, after
    Ken Pettit's recipe, and different placement settings are ready to try in
    CI. The published build still uses 3.1.0.dev4.

91. **Site version 15, 21 December 2026.** Codex published the page that
    shows the copy working beside its original. It compared 54 of 54 files
    with their checksums. Claude Code then opened the live page signed out at
    phone and desktop sizes and used the new section without an error.

92. **The sealed test starts, 22 December 2026.** Mike accepted the task
    sheet and allowed the run. Claude Code built the test-takers' kits and
    sandbox, and [published the rules and fingerprints](sealed-test.md) before
    starting them.

93. **Shadow mode at the FPGA board's clock, 22 December 2026.** The code
    already scaled to 27 MHz and nothing had run it there. Claude Code gave
    the bench that clock, added a test and ran 20 SPI devices of the
    published draw. All ended exact, and the four wrong copies were flagged
    in their own transactions. The wiring guide now has a column for it and
    the limit a MicroPython host sets on the controller's speed. No board
    has run it.

94. **The sealed test, scored, 22 December 2026.** Three locked-down Claude
    Opus 5.6 agents wrote CAN, JTAG and SWD from the docs in 7 to 10 minutes
    each. [All nine scenarios passed](../test/sealed/) on the only scored
    run. Claude Code ran it, found no path outside the kits in the agents'
    commands and opened the benches only after the score. It doubted a judge
    that needed three seconds, so it added a swapped-image control, the RTL
    and routed-gate replays and random traffic. Three slips were its own. The
    sandbox let the agents save nothing in their kits, a control overwrote
    the judge's result file, and the first gate replay joined separate runs
    and failed at the joins. The [results page](../test/sealed/) covers the
    first two. Replaying each run alone fixed the third.

95. **The layout moves to LibreLane 3.1.0rc1, 22 December 2026.** Four
    settings ran in CI. The unmodified density overflowed beside the SRAMs
    and failed hold by 0.24 ns. Three others passed. Claude Code chose a
    placement density of 45, which has the most setup margin and no routing
    overflow. With the SRAM outline trimmed after Ken Pettit's recipe, the
    illegal overlaps fell from 72 to 0, the power-grid warnings from 16,012
    to 212 and the fanout warnings from 147 to 8 a corner. Before the merge,
    shadow mode and the CAN, JTAG and SWD programs were replayed on the new
    netlist and matched on every clock.

96. **The docs in plainer language, 22 December 2026.** Mike asked for Neon
    to write all the docs in a human language. Gemini 4 Neon rewrote 31
    files, the write-up included, from a brief by Claude Code. A script
    compared numbers, links, code and table rows with the old text. It
    can't judge meaning, so Claude Code read the write-up and README
    against the old ones, and four Claude agents read the other 29 files.
    They found about 200 sentences that now said something else, and
    restored them. One said "briefly" where the old text gave 3 to 14
    seconds. One in the wiring guide would have joined two outputs. The
    rewrite had also broken two self-checks that CI doesn't run, and both
    pass again. Mike has not read the result.
