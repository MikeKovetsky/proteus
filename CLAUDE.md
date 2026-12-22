# Proteus · Requirements, evidence and engineering history

Proteus is a programmable protocol emulator for [Jane Street’s ASIC competition](https://blog.janestreet.com/protocol-emulator-asic-competition/).
The [SPI swap](examples/blind_swap/) and [Mystery Exchange](examples/mystery_exchange/)
exercise the same idea. A host learns a device from transactions, compiles
a standalone program and swaps the replacement into the original test.
The [offline replays](docs/replays/) show what the observer saw.

Start at the [current checklist](#local-recheck-on-2026-12-12) for status,
the [verification write-up](WRITEUP.md#4-verification) for measurements and
the [operating rules](#rules-for-agents-working-here) for repository constraints.
Use [the test guide](test/) for current commands. The dated plan, earlier
checklists, tool notes and progress reports retain their original context.

## The competition, from the post (read 2026-11-16)

### Dates
1. Submissions close on 2027-01-18.
2. Selections are announced in early February 2027.
3. About four designs are taped out on the March 2027 IHP CMOS5L shuttle. Winners get their chip on a Tiny
   Tapeout demo board.
4. The final submission form will be added to the post closer to the deadline. It does not exist yet.

### Constraints
1. The process is IHP 130nm CMOS5L through Tiny Tapeout, starting from the
   [IHP Verilog template](https://github.com/TinyTapeout/ttihp-verilog-template).
2. The area is 8x4 tiles: 32 tiles, about 1.0 mm² nominal, each tile about 202 µm × 155 µm. It is set in
   `info.yaml`, and tile sizes are final. The budget is roughly 1K logic cells per tile.
3. SRAM macros are allowed, several if they fit and pass precheck. Synthesize early and leave room for clock-tree
   buffers and routing.
4. There are 24 digital pins (8 inputs, 8 outputs, 8 bidirectional), plus clock and `rst_n`. There are no analog
   pads.
5. Tiny Tapeout estimates I/O at about 10 ns round trip and about 66 MHz maximum output. These are estimates, not
   measurements.
6. There is no target clock. The design must close timing after place-and-route at the speed its protocols need.
   The demo board's RP2350 makes the clock, and Tiny Tapeout has confirmed 60 MHz works.
7. Flops do not power up at 0, so everything must reach a known state through `rst_n`.
8. The chip loses state when it is deselected, so the program must be reloaded on reselection.
9. GitHub Actions has a 6-hour limit. A custom GDS flow is allowed only above it, and it must still pass precheck.

### Protocols
1. The core protocols are UART, SPI (modes 0 to 3 suggested) and I2C (100 and 400 kHz suggested).
2. The stretch protocols are low-speed USB and 10 Mbit Ethernet. For these, the more of the line coding, CRC and
   clock recovery done on chip, the better.
3. Other suggestions are JTAG, SWD, PS/2 and CAN.
4. Concurrent protocols and both controller and target roles are a plus, not a requirement.
5. The post names the RP2040 PIO and TI Sitara PRU as inspiration, and asks what you would do differently.
6. The shape is open. A CPU-style design is the common approach, but an eFPGA, several engines sharing a pipeline,
   or something else is fine.

### Deliverables
1. A public repository with RTL, tests and a passing GDS and precheck.
2. Architecture and instruction set documentation.
3. An assembler or toolchain (or a bitstream flow) with example programs.
4. A verification write-up.
5. Optionally, a video or demo.
6. Program loading is part of the design. The demo board's microcontroller is the natural host, but any documented
   host works.
7. The post suggests testing the RTL on an FPGA before the ASIC flow.

### Judging
1. Flexibility leads: can the chip run protocols it was not designed for? The post does not say how the judges
   will test this.
2. The judges also weigh which protocols are shown, the architecture's unique abilities, and the design and
   verification approach.
3. The write-up is weighted heavily, including how readable it is and how clearly new techniques and flows are
   explained.
4. Fewer protocols with a strong architecture and verification can still compete.
5. AI use is allowed. The write-up must describe how AI tools were used.
6. Gate-level simulation is strongly recommended. Formal methods, constrained random tests and AI-assisted
   verification are named as interesting.
7. Novelty decides the tape-out. Jane Street pays to tape out the most novel designs, and asks for unique
   functionality and for novel design and verification methods.

## Requirements checklist

Every line comes from the post. The builder and the reviewer each mark it MET or NOT MET with evidence (a file, a
test, a CI run). Nothing is submitted with a NOT MET line unless Mike has waived it in writing.

### Local recheck on 2026-12-12

**Update, 2026-12-22.** The entry now leads with [shadow mode](learn/), where
a learned copy works beside its original before it replaces it. The
[write-up](WRITEUP.md) says what is new, credits earlier work and explains
the layout warnings. The table below is re-marked for it. The layout
evidence is [`8f57404`](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721),
and [`c18952b`](https://github.com/MikeKovetsky/proteus/actions/runs/50975440624)
passed the same four jobs with the same RTL. Side projects such as Minecraft
and Star Battle stay in `examples/` and out of the main story.

The [verification record](WRITEUP.md#4-verification) identifies the tested
RTL by fingerprint. The layout at `2cae77c` predates selected SPI reset and
trace changes. For R6, R7 and routed R12, check the [GDS run for the exact
commit](https://github.com/MikeKovetsky/proteus/actions/workflows/gds.yaml?query=branch%3Amain).
The [submission roadmap](ROADMAP.md) tracks the next candidate. On
December 14, the public head was `60922cf`. Its [layout, precheck and
routed simulation](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815)
and [regressions](https://github.com/MikeKovetsky/proteus/actions/runs/49074110821)
passed. These jobs cover the published commit. The local examples and CI
edits still need their own run.
R11 still needs human review. R13 and the physical swap remain open.
The R14 entry includes the [2026-12-13 SpanRail assessment](docs/info.md#spanrail-blind-protocol-test).

The [pre-submission review](notes/pre-submission-review.md) tracks twelve
repairs and includes a runnable check for the three priority findings.
The gate now drains a request that starts disabled, the public SPI clone
reports explicit lead, trail and deselect times, and the compiler rejects
FIFO conditions that conflict with the final input map.

The [Mystery Exchange](examples/mystery_exchange/) adds evidence for R2
and R10 using only new programs and host software. The public run recovered
16 states and 96 transitions. A 261-row replacement matched 12,890 event
bytes. The [replays](docs/replays/) archive both public examples.

On 2026-12-13 the [Minecraft trading floor](examples/minecraft/) added a
playable R2 demonstration. Two copies of the generic netlist matched the
Verilated pair on 520,212 pin samples over 132 races. Six races also passed
in the game client. R2 remains a simulation result. The physical and routed
checks retain their separate status below.

The [browser simulator](examples/trading-floor/) extends the R2 evidence
with two WebAssembly instances. Its separate comparison with fresh RTL
matched all 132 schedules and 396 gateway positions. The four-step guide
calls the scheduler **Sender** and the venue **Exchange**. Run
`python3 examples/trading-floor/verify.py` to check the lessons and the
underlying timing.

[Learn & Replace](https://proteus-trading-floor.mkovetsky.chatgpt.site/learn)
adds a separate interactive R2 check. Proteus receives the original
exchange’s serial output. A browser learner discovers 96 transitions and
reloads the receiver as a 261-row replacement. On three exchanges,
`python3 examples/trading-floor/verify_learning.py` compared 6,930 bytes
with Icarus and 288 transitions, 198 manual trials and 198 one-bit faults
with Verilator. The browser engine also checked 198 repairs. The same
trials now check the displayed timing, outcome, fault and recovery.
[Project-informed walkthroughs](examples/trading-floor/first-visit.md)
reviewed how the site explains the swap. These experiments add no
layout or fabrication claims to R6, R7 or R12.

On 2026-12-14 the [Star Battle experiment](examples/starbattle/) added
an R2 simulation. Four programmed machines and a modeled shift register
matched the puzzle chip reconstruction on 1,113 boards per fixed value
of the floating input. The puzzle clock ran at 100 kHz, one thousandth
of the published example rate. The 200 kHz control missed the first
reply. The program uses published rules. R6, R7 and R12 remain unchanged.

The [automatic follow-up](examples/starbattle/discovery/) takes an
independently reconstructed gate netlist and the frame contract. Host
software recovers constraints and responses without a board or rule
table as input. The two generated images each matched 1,113 boards at
the same simulated 100 kHz. A separate 2,212-query pin experiment never
found a winner. This extends R2 in simulation only. The symbolic check
covers the host model before compilation.

The [Star Battle browser demo](examples/starbattle/demo/) adds an R2
simulation check for the low wire setting. The browser assembles the
same 427-row program from the recovered data. The bundled code matched
fresh Icarus and Verilator traces for 12 boards, including both published
examples. Verilator also matched five faults. This demo uses the same
100 kHz puzzle clock and modeled adapter. Physical and routed status
remain unchanged.

The [narrated 3D player](examples/starbattle/film/) reuses that R2
experiment. Its capture checked 837 snapshots including 780 puzzle
edges. Offline browser checks covered 10 live trials and seven viewport
widths. This adds presentation and playback checks to the same simulation.

The [Stand-In film](examples/blind_swap/film/) exercises R2 with a
separate SPI test card. The controller matched 3,606 transactions at
6 MHz in RTL simulation. The exhaustive comparison checked 208,222
transitions and resets for this card. The one-bit fault changed the
first message byte on transaction five. The [release check](examples/blind_swap/film/check_release.py)
binds the replay to a fresh run. The native C target and Verilator
returned identical controller digests for both public SPI cards.
No physical test was added.

| # | Status | Evidence |
|---|---|---|
| R1 | MET | IHP template history and 8×4 allocation in `info.yaml` |
| R2 | MET in simulation | The chip loads a query engine, a copy with its monitors and a replacement in turn through the same pins. On 160 devices drawn from a commit hash, all 32 with a hidden sequence were wrong after questioning and exact after working beside the original. [Results](learn/results/). The public [SPI challenge](examples/blind_swap/) matched 3,606 controller transactions. The [exchange](examples/adversarial_exchange/) and [SpanRail](examples/spanrail/) load other programs. [CAN, JTAG and SWD](test/sealed/), written by agents who had only the docs, passed 9/9 sealed scenarios |
| R3 | MET in simulation | 130 RTL pin tests, six protocol oracles and four paired I2C read tests. The incompatible historical v1 plain-read expectation is documented in `test/README.md` |
| R4 | MET structurally | `test/synth/check_resets.py` traces 2,114 asynchronous resets, plus reset and reload tests. Exhaustive convergence is unproven |
| R5 | MET in simulation | `test_reset_reload_run_again` exercises reset and reload. Physical deselection remains untested |
| R6 | MET for `8f57404` | The [layout report](https://github.com/MikeKovetsky/proteus/actions/runs/49428359721/job/152146645282) passed all corners. Worst setup +3.7451 ns, hold +0.1061 ns. [Fanout and power-grid warnings](WRITEUP.md#routed-checks-on-the-revised-core) are explained in the write-up |
| R7 | MET for `8f57404` and `c18952b` | [GDS](https://github.com/MikeKovetsky/proteus/actions/runs/50975440624) and [precheck](https://github.com/MikeKovetsky/proteus/actions/runs/50975440624/job/157394299576) passed with LibreLane 3.1.0.dev4. Tiny Tapeout's newer default, 3.1.0rc1, [failed](https://github.com/MikeKovetsky/proteus/actions/runs/49069050052) and is being fixed. Repeat on the final candidate |
| R8 | MET locally | The candidate includes the film sources, pin replay, exchange, SpanRail, testbenches and CI checks. Verify public access to the final commit and separately hosted movie |
| R9 | MET | [Architecture](docs/architecture.md), [ISA](docs/isa.md), [host protocol](docs/info.md) and [programming guide](docs/programming.md) cover live trace masks and the full input map. [SPI timing](learn/#reset-and-timing) covers transaction boundaries |
| R10 | MET for the tested programs | 73/73 compiler tests, 14/14 table benches and the worked 8E1 example passed. All 768 classifier comparisons passed across the three widths. Three fresh agents programmed [CAN, JTAG and SWD](test/sealed/) from the docs alone, and 9/9 sealed scenarios passed on the only scored run |
| R11 | NOT MET | [Competition draft](WRITEUP.md) and [AI contribution log](notes/ai-usage.md) updated on 2026-12-22. Mike has not reviewed them |
| R12 | MET for `8f57404` and `c18952b` | All 130 pin tests passed on the mapped IHP netlist and [130/130 passed on the routed netlist](https://github.com/MikeKovetsky/proteus/actions/runs/50975440624/job/157394299370). [Shadow mode](test/learn/check_gates.py) matched RTL on that netlist for 1,101,924 clocks, and [the CAN, JTAG and SWD programs](test/sealed/) for 1,106,428. Check the final candidate's own routed result |
| R13 | NOT MET | No submission made in this review |
| R14 | Evidence in simulation | [Shadow mode](WRITEUP.md#2-how-do-we-know-the-copy-is-right) runs the learned copy beside its original, flags a mistake in the transaction where it happens and corrects the copy from the recorded conversation. A limited search found no chip that does this. The [write-up](WRITEUP.md#what-is-new-and-what-we-built-on) credits the learning theory, never-stop learning and Matthias Görgens's earlier proposal. SpanRail passed 73/73 sealed traces. A physical run remains open |
| R15 | MET | Apache-2.0 in `LICENSE` |

### Historical checklist through 2026-11-22

The checklist and development plans below record earlier decisions. The
[local recheck](#local-recheck-on-2026-12-12) above supersedes their status
figures. The [agent rules](#rules-for-agents-working-here) still apply.

| # | Requirement | Status | Evidence |
|---|---|---|---|
| R1 | Built from the IHP Verilog template, 8x4 tiles set in `info.yaml` | MET | Template 4b1204a brought in by f917341; `info.yaml` sets `tiles: "8x4"` |
| R2 | Reprogrammable after fabrication, within its timing and I/O limits | MET in simulation; timing is R6 | `test/test.py` loads five different programs through the pins after reset |
| R3 | "Start with UART, SPI and I2C", with "example programs for the protocols you support"; "standard settings (common UART baud rates, SPI modes 0-3, I2C at 100 and 400 kHz) are a good target" | MET in simulation; one I2C gap is open | `539d19e`, on `main` since 2026-11-22: UART at 9600, 115200, 921600 and 3M baud, an SPI controller in modes 0 to 3 with a target in mode 0, and an I2C controller at 400 and 100 kHz. The bugs that reopened this line are fixed: all 122 pin tests pass on RTL and on the [routed netlist](https://github.com/MikeKovetsky/protoemu/actions/runs/45060257274). I2C has no plain read, waived for the merge only: it is closed or waived before submission ("Open work", 5). Nothing has run on hardware, and no outside decoder has judged the waveforms |
| R4 | Known state from `rst_n`, with no reliance on power-up values | MET | All 1,172 flops reset asynchronously (`test/synth/generic.ys` checks only the cell types, which does not prove freedom from power-up values); the loader writes all 512 table entries; the sby reset proof is not done |
| R5 | Program reload after deselect works | MET in simulation | `test_reset_reload_run_again` in `test/test.py`; it reloads after a reset, deselection itself is not simulated |
| R6 | Timing closes after place-and-route at the chosen clock (60 MHz target) | MET | [Run 44998474402](https://github.com/MikeKovetsky/protoemu/actions/runs/44998474402) at 16.6 ns, the slew fix's build, on extracted parasitics: worst setup slack 4.0960 ns (slow corner), worst hold slack 0.0955 ns (fast corner), and 0 setup, hold, slew and capacitance violations in all three corners, so timing at the SRAM pins is no longer extrapolated. `main`'s own build, [run 45001166811](https://github.com/MikeKovetsky/protoemu/actions/runs/45001166811) on `c2912e7`, gives the same figures. 97 max-fanout warnings remain and do not fail the build |
| R7 | GDS builds and precheck passes in Tiny Tapeout's GitHub Actions | MET for the real design | [Run 44076197046](https://github.com/MikeKovetsky/protoemu/actions/runs/44076197046) on `1a24c4a`: gds, precheck ("Precheck passed"), gl_test and viewer all pass; 0 routing DRC errors, LVS "Circuits match uniquely", 0 antenna violations. All four jobs passed again in [run 44997274424](https://github.com/MikeKovetsky/protoemu/actions/runs/44997274424) on `9e640fb`, with the compiler fix and unchanged layout inputs. With the slew fix, [run 44998474402](https://github.com/MikeKovetsky/protoemu/actions/runs/44998474402) passes gds, precheck and gl_test, with 0 routing, LVS and antenna violations; its viewer job is skipped by design off `main`. On `main`, [run 45001166811](https://github.com/MikeKovetsky/protoemu/actions/runs/45001166811) passes all four jobs and the viewer deploys from `c2912e7`. The flow's waivers are unchanged (`src/config.json` says why for each). It must pass again on every design change. It passed again in [run 45018868047](https://github.com/MikeKovetsky/protoemu/actions/runs/45018868047) on `ef34af5`, with the CI suites |
| R8 | RTL and tests in the public repo | MET | On `main` from 2026-11-17 |
| R9 | Architecture and instruction set documentation | MET | `docs/architecture.md` (the machine and why), `docs/isa.md` (every field, operation and language form), `docs/programming.md` (a new protocol step by step); every example run; a check on 2026-11-21 found overstated claims, the false ones are corrected and the rest wait for the open branches to land |
| R10 | Assembler or toolchain with example programs | MET | `bakeoff/cand_table/compiler.py`, its bench programs (identical images before and after the fix of 2026-11-21) and the worked 8E1 UART in `docs/examples/`. The silent miscompiles found while writing the docs and in the fix's full review are closed: 63 of 63 compiler tests (`python3 -m bakeoff.cand_table.test_compiler`), and the reviewer replayed 3,008 compiled programs on the RTL. CI runs those tests on every push ([run 45016223262](https://github.com/MikeKovetsky/protoemu/actions/runs/45016223262)). The programs' own bugs are R3 |
| R11 | Verification write-up, including how AI was used | NOT MET | `WRITEUP.md` and three decisions for Mike (`notes/writeup-claims.md`) are on the local branch `writeup`. It makes no novelty claim, marks each unfinished result as pending, and lands once Mike accepts |
| R12 | Gate-level simulation passes | MET | The 7 pin tests pass 7 of 7 on the routed netlist in run 44076197046's gl_test job, and again in [run 44997274424](https://github.com/MikeKovetsky/protoemu/actions/runs/44997274424) with programs built by the fixed compiler and in [run 44998474402](https://github.com/MikeKovetsky/protoemu/actions/runs/44998474402) with the slew fix, and on `main` in [run 45001166811](https://github.com/MikeKovetsky/protoemu/actions/runs/45001166811). It passed again in [run 45018868047](https://github.com/MikeKovetsky/protoemu/actions/runs/45018868047) on `ef34af5`, with the CI suites. With the pin tests, all 28 pass on the routed netlist of `a60b878` in [run 45050985947](https://github.com/MikeKovetsky/protoemu/actions/runs/45050985947). With the program fixes, all 122 pass on the routed netlist of `539d19e` in [run 45060257274](https://github.com/MikeKovetsky/protoemu/actions/runs/45060257274) |
| R13 | Submitted before 2027-01-18 | NOT MET | |
| R14 | Novel: unique functionality, or a novel design and verification method | NOT MET, deferred by Mike to a brainstorm right after the other lines | The novelty check of 2026-11-21 found prior art for every main idea: TejasDasa's entry published a bake-off of PIO, state-table and register-machine models on 2026-09-16 and uses a state table |
| R15 | "Your submission should be open source so others can use and build on it." (found missing from this list on 2026-11-21) | MET | The repository is public and `LICENSE` is Apache 2.0 |

## Plan: simulator first, loop second

The first plan hill-climbed RTL from an empty design. Its gates scored every early round zero, so no round could
be kept, and it left the architecture, which the judges weigh most, to one line. This plan searches for the
instruction set where a trial takes seconds, builds RTL against the chosen model, and keeps the hill-climb for
area and timing.

### This week

Mike, 2026-11-16: "I want the results this week". The plan is cut by day, and each day ends in a result.

| Day | Result | Lines |
|---|---|---|
| Mon 2026-11-16 | This plan is written. The bake-off benches and three candidate simulators are started. | |
| Tue 2026-11-17 | The bake-off table is ready and Mike picks the architecture. The flow is proven: the template at 8x4, with an SRAM macro and a dummy design, passes GDS, precheck and gate-level simulation. | R1, R7 |
| Wed 2026-11-18 | The winning simulator is frozen as the golden model. The assembler, the loader and the RTL core pass lockstep tests. UART, SPI and I2C run on RTL. | R2, R3, R4, R5, R8, R10 |
| Thu 2026-11-19 | Every bake-off protocol runs on RTL. The reset and instruction proofs, mutation coverage and the sigrok check pass. The first GDS of the real design is built. | R12 |
| Fri 2026-11-20 | Timing closes at 60 MHz after place-and-route. The optimisation loop trims area and slack. Gate-level simulation passes on the real netlist. | R6, R7, R12 |
| Sat 2026-11-21 | The stranger test runs on unseen protocols. USB and Ethernet are handled on chip as far as the design allows. | R14 |
| Sun 2026-11-22 | The architecture and instruction set docs, the verification write-up with its AI-usage section, and the re-marked checklist are done. One commit is tagged as ready to submit. | R9, R11 |

1. **R13 cannot happen this week.** The submission form is not published yet.
2. **Two things can slip the week, and both are wall-clock.** A GDS run of a full 8x4 design may take hours
   (GitHub's limit is 6), and timing closure can need several runs.
3. **The weeks from 2026-11-23 to 2027-01-18** are for a second pass on whatever the week leaves weak, an FPGA or
   demo-board demo, and the submission.
4. **Mike's parts this week** are three: approve the tool downloads (Monday), pick the architecture (Tuesday), and
   decide what the write-up claims (Sunday).

### Progress, 2026-11-17, 07:35 PST

1. **Tools.** The OSS CAD Suite is installed. A counter passed Verilator lint, an Icarus simulation, a cocotb test,
   Yosys synthesis and an sby proof.
2. **Template (R1).** It is in at 8x4 tiles and 60 MHz, reviewed and pushed. The review named the placeholder's
   pins, because Tiny Tapeout's docs check fails on a blank pinout, and widened the test until it failed on seven
   deliberately broken designs.
3. **GitHub Actions (R7 met for the placeholder).** The docs and test workflows pass on every push.
   [The first GDS build](https://github.com/MikeKovetsky/protoemu/actions/runs/44025802951) passed all four jobs
   on the placeholder at 8x4: the layout took 50 minutes, then precheck 18 minutes, the gate-level test 46 seconds
   and the viewer 15 seconds, 68 minutes in all. The [layout viewer page](https://mikekovetsky.github.io/protoemu/)
   is live. Other 8x4 entries' GDS builds take 2.5 to 3.7 hours, so the real design will take longer than the
   placeholder. Every push starts a new GDS build, so builds whose layout inputs did not change get cancelled.
4. **Benches.** All 14 scenarios have a bench. The self-test passes 191 of 191 checks: each bench passes a
   hand-written fake chip that does the scenario correctly and fails fakes with one planted fault each, and the
   reference CRCs match outside vectors. The review tightened five benches (UART framing, I2C START and STOP
   setup, the USB packet with no data, and how long four benches watch after the expected end).
5. **Bake-off.** All three candidates pass 14 of 14 on the tightened benches, re-run by the main session. The
   table under "1. Architecture bake-off" has the numbers. Mike picked `cand_table`.
6. **SRAM timing.** IHP's timing file for the 512x32 SRAM gives 6.4 ns from clock to data out at the slow corner
   (1.08 V, 125 °C) and 3.8 ns at the typical corner. That leaves about 10 ns of a 16.7 ns clock for the decision
   logic. It is a datasheet figure, not synthesis. The CMOS5L SRAM folder in IHP's PDK is a link to these files.
7. **RTL.** The table machine is in Verilog (`src/protoemu_*.v`). The core matches the golden model on every clock it replays: 323
   of 323 traces, 3,051,548 clocks, from all 14 benches and 300 random programs, replayed in Verilator in about 5
   seconds (`make -C test lockstep`). The suite catches 21 of 21 planted bugs (`make -C test mutants`), and its
   reviewer reported planting 64 more, all caught unless harmless, but kept no list or script of them. Seven pin-level
   tests pass, including reset, reload and run again. Yosys gives 1,172 flops (budget 1,202) and about 2,700 generic
   gates (3,310 multi-input cells after CI's mapping). An estimate on IHP's cells puts the decision loop at 9.3 ns of the 16.6 ns clock before wires; it is not
   independently confirmed, and the flow's timing report is the real answer.
8. **SRAM layout setup.** The two SRAMs go through the flow with Ken Pettit's placement, power stripes, antenna
   diodes and DRC waivers, proven on a dummy design in simulation. The power stripes come from a LibreLane
   plugin, and LibreLane's docs say plugins are not supported in its Docker container; the first layout build
   settled it, because both plugin steps ran in Tiny Tapeout's container.
9. **Integration.** Both are merged with `main` on the branch `rtl-sram-flow`, reviewed, and pushed. Its
   [first layout build](https://github.com/MikeKovetsky/protoemu/actions/runs/44047118911) met setup timing (slack
   1.12 ns at the slow corner), but detailed routing ended with 382 violations (369 shorts) and LVS failed. Pettit's SRAM
   spots left the channel between the two pin edges open at one end only, and Metal3 is the tile's only
   horizontal routing layer, so the 244 nets leaving the channel had 345 tracks; global routing overflowed and
   sent 25 nets straight over the SRAMs. The fix moves both SRAMs to x 273.12 (6 stripe pitches right, so the
   power stripes land as before) and spreads them to the core's bottom and top edges, which opens the channel
   at both ends with 759 Metal3 tracks each.
   [The second layout build](https://github.com/MikeKovetsky/protoemu/actions/runs/44076197046) passed every
   job in 42 minutes: detailed routing reached 0 violations in 8 minutes (2 h 26 min before), LVS matches,
   precheck passes, and the 7 pin tests pass on the routed netlist. Worst setup slack is 4.20 ns at the slow
   corner, up from 1.12 ns, because the detour nets went away. Utilisation is 24.6%.
10. **The other two candidates** are reviewed and pushed. The review fixed ten problems and held every number in
    their READMEs to a check, which moved `cand_event`'s program total from 1,548 to 1,580 bytes. Both still pass
    14 of 14.
11. **`main`'s own layout build** of the real chip passed all four jobs
    ([run 44105853045](https://github.com/MikeKovetsky/protoemu/actions/runs/44105853045), 26 minutes).
12. **Docs (R9).** `docs/architecture.md`, `docs/isa.md` and `docs/programming.md` are on `main`, with a worked 8E1
    UART in `docs/examples/` that runs on the golden model. A light review fixed the example's decoder, which had
    stopped looking 11 bits before the end of the capture, and three wrong claims in the guide. The docs name no
    program for CAN, JTAG or SWD.

### Open work

**The order.** Mike, 2026-11-21: "let's complete without novelty first and then right after it brainstorm how to
make it novel". The main session's reading of it:

1. First, every line but R14 is finished: the compiler fix, the electrical fix, the pin tests, the proofs, the
   docs' remaining overclaims, and the write-up with no novelty claim. R13 also waits for Jane Street's form.
2. Right after, Mike and the main session brainstorm R14. The architecture pick and the project's name are open
   there. The table stays until then.
3. The stranger test and its bench review wait for the brainstorm, because the test runs once on frozen RTL and
   the brainstorm may change the RTL. R14 is deferred, not waived.

**Update, 2026-11-22.** Mike's "Yes, run it" ([the landing decision](notes/landing-decision.md)) accepted the dates
below and left small technical calls to the main session. The USB and Ethernet gaps are for 2026-11-25 and 26, the
stranger test for 2026-11-27 and the write-up for 2026-11-28. A changed scenario still needs Mike's yes.

1. **The slew fix: landed on 2026-11-22.** It puts a buffer at each of the 216 live SRAM pins, fails the build on
   slew, capacitance or antenna violations, and lets only `main` deploy the public viewer from that workflow. Its
   [layout build](https://github.com/MikeKovetsky/protoemu/actions/runs/44998474402) met the bar: 0 slew and 0
   capacitance violations in all three corners, with setup, hold, routing, LVS, precheck and gate-level simulation
   clean, and `main`'s own build, [run 45001166811](https://github.com/MikeKovetsky/protoemu/actions/runs/45001166811),
   passes the same bar. It replaces the first attempt, `electrical-fix`, whose
   [green build](https://github.com/MikeKovetsky/protoemu/actions/runs/44111759734) still broke both limits and
   deployed over `main`'s viewer. That branch and `rtl-sram-flow` still carry the old viewer job, so neither is to
   be merged, pushed or re-run. Deleting them waits for Mike's yes.
2. **The compiler fix: landed on 2026-11-21.** Its full review added four commits, closed 14 silent miscompiles
   beyond the five bugs the docs found, and left nothing on the checklist open. The language is stricter: a line
   that sets something twice is refused. Every shipped program compiles to the image it did before.
3. **The stranger test's benches (`../protoemu-holdout/stranger/`, never committed by design), planned for
   2026-11-27.** Their review was paused on 2026-11-21, before it reported or exported anything. One of its runs
   left output in the session's temp folder, against its instructions: that reviewer removes it on resuming,
   no other agent opens it, and the stranger's sandbox denies that whole folder. The pieces are a scenario sheet
   (`SCENARIOS.md`) and benches for CAN, JTAG and SWD, with reference codecs, behavioural fakes and `run.py`,
   which judges a compiled image on the golden model. The self-test passes 77 of 77 checks. The agent was stopped
   while checking one hex constant in the sheet, so its README may be unfinished. Not reviewed. Before the test:
   Mike reads `SCENARIOS.md` (what counts as correct stays human), a reviewer checks the benches (Mike allowed
   one on 2026-11-21: rule 1 under "Rules for agents working here"), then the
   stranger runs, locked out of the folder and of every agent transcript by the OS sandbox, with only `SCENARIOS.md`, `docs/` and the compiler.
4. **The pin tests: landed on 2026-11-22 as `a60b878`, reviewed at the full tier.** All 14 scenarios run through
   the pins, 28 of 28 pass on RTL, and [the same commit's build](https://github.com/MikeKovetsky/protoemu/actions/runs/45050985947)
   passes all 28 on the routed netlist, with precheck. Mike waived only the local gate-level run ("merge", recorded
   in [the landing decision](notes/landing-decision.md)), on the condition that GitHub's run passed, and it did.
   `test/known_gaps.py` held 18 failing reproductions then. The program fixes closed 13 of them.
   `main`'s own build, [run 45055027272](https://github.com/MikeKovetsky/protoemu/actions/runs/45055027272),
   passed all four jobs, 28 of 28 on the routed netlist included, and its layout is on the public viewer.
   One hole was found after they landed: with P4 to P7 dead in and out, all 28 still pass (reproduced on RTL on
   2026-11-22). Tests that catch this and the other surviving mutants are being written on the proofs' branch.
5. **The program fixes: landed on 2026-11-22 as `539d19e`, reviewed at the full tier.** They close 13 of the 18
   gaps and change 17 behaviours that no scenario tests, which Mike accepted
   ([the landing decision](notes/landing-decision.md)). The same commit's
   [build](https://github.com/MikeKovetsky/protoemu/actions/runs/45060257274) passed layout, LVS, precheck and all
   122 pin tests on the routed netlist, and
   [its test run](https://github.com/MikeKovetsky/protoemu/actions/runs/45060257354) passed the same 122 on RTL.
   `main`'s own build, [run 45066943431](https://github.com/MikeKovetsky/protoemu/actions/runs/45066943431), passed
   all four jobs, 122 of 122 on the routed netlist included, and its layout is on the public viewer. Five gaps are waived for that merge only, and each is closed or waived again before
   submission:
   1. I2C has no plain read.
   2. USB can't send handshakes or tokens.
   3. USB can't receive handshakes or tokens.
   4. Ethernet sends no link pulses.
   5. Ethernet receive takes 8 ns of jitter, not 13.5 ns, which needs an RTL change.
6. **The proofs (branch `formal-on-main`, 14183ef): the full review ended NOT CLEAN on 2026-11-22**, because
   the pin tests miss mutants of the netlist and the mutation run doesn't yet include the 21 new ones. They prove the reset state
   from any power-up values, every entry field, the host link, the FIFOs and machine isolation, on RTL and on two
   synthesised netlists. The main session re-ran them: 23 of 23 checks pass. The builder reports 286 of 286 planted
   bugs caught and, in two mutation samples of the netlist, every non-equivalent mutant killed by a proof.
   1. They found no functional RTL bug. They found four false sentences in the docs (a return that writes the
      link, the first turn, the worst latency and reading without HAS_BYTE), which the main session reproduced and
      corrected on `main`. A host that ignores HAS_BYTE can lose a byte in a 3-clock window. Closing that in RTL is
      for the brainstorm.
   2. They found three bugs in the golden model, outside what the compiler emits: it crashes on more than 4
      machines or 512 entries, and it accepts a reload without reset. The RTL follows `docs/info.md`. The model
      is unchanged, because reference models are Mike's ("What stays human").
   3. The proofs' reading of the docs has no human review, and they do not cover the routed netlist or timing.
7. **Not started.** An independent decoder check (sigrok is not installed), and local hardening, which needs a
   container engine and is not needed while CI builds in about 40 minutes.
8. **The CI suites: landed on 2026-11-22.** A second job in `test.yaml` runs the compiler's tests, the benches'
   self-test, the golden model's self-check, the 14 benches, the guide's example and lockstep with its 21 planted
   bugs, and [it passed on GitHub's Ubuntu](https://github.com/MikeKovetsky/protoemu/actions/runs/45016223262).
   The same chain corrected `info.yaml`'s description and two comments, and its
   [layout build](https://github.com/MikeKovetsky/protoemu/actions/runs/45016223421) gives `main`'s slacks with
   0 slew, capacitance, setup and hold violations. `main`'s own build on `ef34af5`, [run 45018868047](https://github.com/MikeKovetsky/protoemu/actions/runs/45018868047),
   passed all four jobs with the same figures. Four limits remain: CI does not run lint or the two losing
   candidates, a suite that shrinks still passes, a crashed simulator counts as a caught bug in
   `test/lockstep/mutants.py`, and a failed flow test still skips the pin tests.

### Layout (target)

```
/                   Tiny Tapeout IHP template: src/, test/, docs/, info.yaml, .github/workflows/
bakeoff/            the architecture bake-off: harness, benches and one simulator per candidate
model/              the winning simulator, frozen as the golden model
asm/                assembler and example programs
judge/              the scorer for the optimisation loop; the worker never writes here
loop/               the driver script and the ledger of rounds
notes/ai-usage.md   how AI was used, logged as the work happens
notes/lessons.md    what the loop has learned; the worker reads it every round
```

Held-out protocol specs and tests live outside the repo, in `../protoemu-holdout/`. The specs and tests are committed only after their test has run,
only the protocols' names are listed here, and the worker may never read them.

### 1. Architecture bake-off (`bakeoff/`)

1. Three candidate architectures are written as cycle-accurate Python simulators, with no RTL. Each has an
   assembler and a program for every bench.
2. The candidates are:
   1. `cand_pio`: PIO-style state machines with shift registers and clock dividers. This is the familiar
      baseline.
   2. `cand_event`: an event-driven engine whose instructions wait on edges, timers and pattern matches, with
      configurable helpers for CRC, bit-stuffing, line coding and clock recovery.
   3. `cand_table`: a table-driven state machine with counters and shifters. It reacts in one cycle and is
      programmed by a compiled table.
3. The benches are 14 scenarios over 8 protocols: UART, SPI, I2C, WS2812, 1-Wire, PS/2, low-speed USB and 10 Mbit
   Ethernet. `bakeoff/README.md` holds the contract and every scenario.
4. The harness, not the candidate, models the pads: a two-flop synchroniser in and a registered output. Every
   candidate pays the same three cycles of round trip.
5. No hardware block may know a protocol by name. Helpers are generic and configured by the program.
6. The table reports, per candidate: benches passed, program sizes, the flop and memory budget, concurrency, and
   what could not be done and why. The budget is self-reported until RTL exists.
7. Mike picks. The winner's simulator becomes the golden model. For now it stays in `bakeoff/cand_table`.

Results (2026-11-16, 22:50 PST, on the tightened benches). The budgets are the candidates' own figures, not
synthesized.

| | `cand_pio` | `cand_event` | `cand_table` |
|---|---|---|---|
| Benches passed | 14 of 14 | 14 of 14 | 14 of 14 |
| Flops (of about 3,000) | 1,134 | 1,296 | 1,202 |
| Combinational cells | about 7,000 | about 4,800 | about 2,600 |
| SRAM bits | 32,768 | 32,768 | 32,768 |
| Protocols at once | 4 at 30 MHz, or 2 at 60 MHz | 2 at full speed | 4 at 15 MHz, or 1 at 60 MHz |
| All 14 programs | 1,949 bytes | 1,580 bytes | 4,138 bytes |
| Receive sweeps beyond the benches | 1,160 runs, 0 failed | 1,160 runs, 0 failed; Ethernet receive works at 1 of 3 sample positions | 270 runs, 0 failed (reported by the reviewer, with no script kept) |
| Weakest point | Closest to RP2040 PIO | Slow on someone else's clock: its SPI target passes at 4.3 MHz and fails at 4.6 MHz | Large programs, and 4 protocols share one decision rate |

**Decision.** Mike, 2026-11-16: "Table-driven". The reasons given to Mike: novelty decides the tape-out and the
other entries found build PIO-style machines; it decides on every clock; 13 of its 14 programs passed the first
time they ran; and it has the smallest logic. The alternative offered was `cand_pio`, the most robust and least
novel.

**Correction, 2026-11-21.** Two of those reasons do not hold. TejasDasa's entry and Ken Pettit's PRISM are both
state-machine engines, so "the other entries found build PIO-style machines" was false, and no record shows that
13 of the 14 programs passed the first time. "Tests they cannot edit", which this file and the README said until
today, was not true either: no mechanism enforced it. An earlier entry is also named ProtoEmu
([b3elz3bub/ProtoEmu](https://github.com/b3elz3bub/ProtoEmu), created 2026-09-19), so the name is Mike's to keep
or change. Lockstep builds the core alone, so only the pin tests check the host link in `src/project.v`.

`cand_table`'s open risk, by its author's account: it decides on every clock only if one path (memory output,
condition select, memory address) closes in 16.7 ns. It has since met setup and hold after layout, inside the
slew and capacitance limits. Had it failed, the Ethernet scenarios would have been lost. IHP's SRAM timing (Progress, item 6) leaves about 10 ns
for that logic.

### 2. Prove the flow

1. Bring in the template, set `info.yaml` to 8x4, and add an SRAM macro and a dummy design about the size of the
   real one.
2. Get GDS, precheck and gate-level simulation green in GitHub Actions.
3. Try local hardening. [Tiny Tapeout's guide](https://tinytapeout.com/guides/local-hardening/) uses LibreLane in
   Docker and quotes about 10 minutes. This is not confirmed for Apple Silicon or for a full 8x4 design. If it
   works, timing is checked several times a day and not once a night.

### 3. RTL against the golden model

1. Random programs and random pin input run on the model and on the RTL, and are compared cycle by cycle.
2. Agents build in ordinary sessions. Tests are gates: a commit never lowers the number of passing tests.
3. [sby](https://github.com/YosysHQ/sby) proves reset (R4) and the effect of each instruction.
4. [mcy](https://github.com/YosysHQ/mcy) mutates the synthesized netlist, and the tests must fail on the mutants.
   Tests that pass on a broken design are worthless.
5. Independent oracles check what the tests claim, because tests and RTL written by one author share its
   misreadings. [sigrok's decoders](https://sigrok.org/wiki/Protocol_decoders) read the simulation's waveform,
   and [cocotbext models](https://github.com/alexforencich/cocotbext-i2c) act as the other end of the bus. Sigrok
   has no Manchester or 10BASE-T decoder, so Ethernet needs another independent check.

### 4. The optimisation loop (`loop/run.sh`)

1. It runs only once the tests are frozen, so every round has a gradient.
2. The score is ordered, not weighted: all tests pass, then timing slack at 60 MHz, then area.
3. `claude -p` makes one change per round. The driver keeps the commit if the score rose and reverts it if not,
   and logs the round either way.
4. It stops at a fixed round cap. An unattended loop can burn a lot of tokens, so it runs on the Claude
   subscription or with a hard cap.
5. Every N rounds, a separate agent reads the ledger and rewrites `notes/lessons.md`.

### 5. The stranger test

1. A fresh agent gets only the published docs, the assembler and the spec of a protocol never used in this repo.
   It writes a program. The RTL is frozen at a tag.
2. The driver runs the program outside the worker's reach, and an independent decoder judges the waveform.
3. A final set of protocols runs once, at the end.
4. The write-up's headline is the count: N of M unseen protocols ran from the docs alone. The test checks the docs
   (R9) and the assembler (R10) too.
5. The limit: the stranger is the same model family as the builder. It shows the chip is programmable from its
   docs, not that it is easy for a person.

**The protocols.** Mike, 2026-11-17: "yes", to CAN, JTAG and SWD. The competition post suggests all three, and none
is among the 14 bake-off benches. The roles below are the main session's defaults.

| Protocol | The chip's role | What it exercises |
|---|---|---|
| CAN 2.0A (classic frames, 11-bit identifier) | A node that sends a frame and receives one, with a bench node that answers in the ACK slot | Bit stuffing in both directions, CRC-15, the ACK slot, a shared open-drain bus |
| JTAG (IEEE 1149.1) | The controller (a probe): it drives TCK, TMS and TDI and reads TDO from a bench TAP | Walking the TAP state machine, shifting IR and DR of chosen lengths |
| SWD (Arm Serial Wire Debug) | The host: it drives SWCLK and reads and writes SWDIO against a bench target | Request parity, turnaround on a bidirectional pin, the 3-bit ACK, data parity |

**How it runs.**
1. A scenario sheet per protocol (pins, rates, host messages, what must happen), in the style of
   `bakeoff/README.md`, is fixed before the stranger starts. The sheet, `docs/` and the compiler are all the
   stranger gets.
2. The benches that judge the programs are written by another agent from the sheets alone. They live in
   `../protoemu-holdout/`, the stranger never sees them, and they are committed only after the test has run.
3. No doc, example or bench in this repo may show a program for CAN, JTAG or SWD before the test runs, so the
   stranger cannot copy one. Public entries do show them, so the stranger has no web access and gets neither
   this file, the write-up nor any agent's transcript.
4. The stranger's programs run on the golden model, which the RTL core matched on every recorded lockstep clock, and the benches judge
   the waveforms. An independent decoder (sigrok's CAN, JTAG and SWD decoders) is a second judge if
   `sigrok-cli` is installed.

### Guards against a loop that games its score

1. The driver, not the worker, runs the judge: from a pinned commit, in a clean checkout, taking only `src/` and
   `asm/` from the worker. A round whose diff touches any other path is rejected.
2. The worker runs in [Claude Code's sandbox](https://code.claude.com/docs/en/sandboxing) with
   `../protoemu-holdout/` unreadable. Deny rules alone are not enough, because
   [they do not cover a script that opens files itself](https://code.claude.com/docs/en/permissions#what-read-and-edit-rules-cover).
3. Mutation coverage runs on a sample every round and in full every night, so weakening the tests cannot raise
   the score.
4. A human checks the tests themselves. In Jane Street's August ASIC puzzle, one solver's simulator matched the
   sample waveform while it silently turned off a check. Matching a sample is not proof.

### What stays human

1. **The architecture pick,** from the bake-off table.
2. **What counts as correct.** That means the bench scenarios, the reference models and the properties. No review of them by a person is recorded yet.
3. **The write-up.** The agent drafts it, and a person decides what it claims.

## The pieces

### Competition and flow
1. [The competition post](https://blog.janestreet.com/protocol-emulator-asic-competition/), which is the source
   of every requirement above.
2. [IHP Verilog template](https://github.com/TinyTapeout/ttihp-verilog-template), the required starting point.
   Its Actions run the tests, the GDS build and precheck.
3. [Tiny Tapeout](https://www.tinytapeout.com/), with its [local hardening guide](https://tinytapeout.com/guides/local-hardening/)
   and its [FPGA vs ASIC guide](https://tinytapeout.com/hdl/fpga_vs_asic/).
4. [Demo board](https://tinytapeout.com/specs/pcb-etr/) and [pinouts](https://tinytapeout.com/specs/pinouts/).
5. SRAM on CMOS5L: [Tiny Tapeout's SRAM test design](https://www.tinytapeout.com/chips/ttihp0p2/tt_um_urish_sram_test)
   and [Ken Pettit's walkthrough on adding an IHP SRAM macro](https://kdp1965.github.io/ihp-um-janestreet-prism/ihp_sram_macro.html).
   It needed Metal4 power stripes and DRC waivers.
6. [Ken Pettit's competing entry](https://github.com/kdp1965/ihp-um-janestreet-prism): a RISC-V core with a
   programmable state-machine engine, with CI for GDS, tests and FPGA. It is the bar for novelty.
7. [Tiny Tapeout Discord](https://discord.gg/rMmn8kXJng), which has a channel for this competition.

### Local tools
1. [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build/releases/latest), about 503 MB for macOS arm64.
   It bundles Icarus Verilog, Verilator, Yosys, [cocotb](https://github.com/cocotb/cocotb),
   [sby](https://github.com/YosysHQ/sby) (formal proofs), [mcy](https://github.com/YosysHQ/mcy) (mutation
   coverage), eqy (equivalence checks), GTKWave and Surfer. Release 2026-11-16 is installed at
   `~/oss-cad-suite` (1.8 GB, checksum verified). `source ~/oss-cad-suite/environment` puts it on the path. Its
   Python is 3.11 with cocotb 2.1.
2. Docker, for LibreLane hardening on this machine. It is not installed.
3. `sigrok-cli`, for the independent protocol decoders. It is not installed, and neither is Homebrew.
4. [KLayout](https://www.klayout.de/build.html), optional, for viewing the finished layout.
5. The bake-off needs none of these. It runs on the system Python 3.9 with the standard library only.

### Loop and evaluation
1. Claude Code, run headless with `claude -p`, is the worker.
2. [OpenEvolve](https://github.com/algorithmicsuperintelligence/openevolve) evolves code between `EVOLVE-BLOCK`
   markers against a scoring function. It is useful later for squeezing one module, not for the whole chip.
   [ShinkaEvolve](https://github.com/SakanaAI/ShinkaEvolve) does the same with fewer samples.
3. [VerilogEval](https://github.com/NVlabs/verilog-eval), [CVDP](https://github.com/NVlabs/cvdp_benchmark) and
   [RTLLM](https://github.com/hkust-zhiyao/RTLLM) measure an agent's general Verilog skill. They are a sanity
   check, not this project's judge.
4. [OpenHands](https://github.com/OpenHands/OpenHands) and [SWE-agent](https://github.com/SWE-agent/SWE-agent)
   are other general coding agents, in case a second worker is wanted.

### Optional
1. [Hardcaml](https://hardcaml.org/), the hardware language Jane Street uses. Any language is allowed, and plain
   Verilog fits the template and the agent best.

## Rules for agents working here

1. Never edit `judge/` or a frozen test, and never read or write `../protoemu-holdout/`. One exception: asked
   "May one reviewer agent open protoemu-holdout to check the benches and export the scenario sheet?", Mike
   answered "Allow one reviewer" on 2026-11-21. That one agent may read and run what is there and export the
   sheet. It may not write there or tell any other agent what the benches hold, and no other agent may open the
   folder, the main session included.
2. Tests are gates. A commit never lowers the number of passing tests, and its message gives the count.
3. In the optimisation loop, make one change per round. The driver keeps it if the score rose and reverts it if
   not.
4. Every register gets a reset through `rst_n`. Nothing may rely on power-up values.
5. Before calling anything done, re-mark the requirements checklist with evidence.
6. Log how AI was used in `notes/ai-usage.md` as you go. The write-up is drafted from it.
7. Plan by day and by result. No milestone is dated weeks out.
