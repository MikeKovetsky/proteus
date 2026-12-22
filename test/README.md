# Verify Proteus

High-level simulations and pin-level tests catch different mistakes: a real
controller can sample the wrong bit even when a software model predicts the
right byte, and a pin test can pass even while two internal implementations
drift apart. The verification suites below check both levels and deliberately
inject faults to test that the comparisons catch them.

[Recorded results by revision](../WRITEUP.md#4-verification) · [Pin and command reference](../docs/info.md) · [Public captures](../docs/replays/) · [CI workflow](../.github/workflows/test.yaml)

## Start here

Run everything from the repository root inside a full Git checkout (needed
for the archived-host regression) with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
sourced for Verilator, Icarus, cocotb, and Yosys. Adjust the environment
script path for your installation; the Python compiler, harness, and cycle
model rely only on the standard library.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 docs/examples/run_uart_8e1.py
python3 -m bakeoff.run --candidate cand_table --strict
make -C test lint
make -C test parallel SIM=verilator
```

A clean run prints `uart_8e1: ok`, 14 passing scenarios, and a merged pin
summary reading `TESTS=130 PASS=130 FAIL=0 ERROR=0 SKIP=0`. The [parallel
runner](run_parallel.py) compiles once, splits the tests across workers, and
merges their XML reports. To limit parallelism and save a separate report,
run `python3 test/run_parallel.py --sim icarus --jobs 2 --out /tmp/proteus-pins.xml`.

## Pick the check that can disprove your change

| Change | Run from the repository root | What an error means |
|---|---|---|
| Syntax, packing or branch placement | `python3 -m bakeoff.cand_table.test_compiler` | The program or diagnostic differs from the compiler contract |
| Machine scheduling and latency | `python3 -m bakeoff.cand_table.selfcheck` | Concurrent machines, reload or pad timing disagree |
| Benchmark or decoder | `python3 -m bakeoff.harness.selftest` | A known-good trace failed or an injected fault escaped |
| Core logic | `make -C test mutants` | RTL diverged from the model or a planted change survived |
| Top level and loader | `make -C test parallel SIM=icarus` | A pin-level test failed on the second simulator |
| Trace recorder | `make -C test trace` | A mask change, STOP, heartbeat, simultaneous pop or truncation broke |
| Masked dispatch | `python3 -m unittest discover -s test -p 'test_classifier.py'` | One of 768 byte and width combinations disagreed with priority or aliasing rules |
| I²C commands | `make -C test i2c-commands` | A direct or repeated-START read produced the wrong wire sequence |
| Clock recovery | `make -C test eth-phase` | A phase, drift, displacement or recovery case failed on Verilator |
| Clock recovery on Icarus | `make -C test eth-phase PHASE_SIM=icarus` | The same waveform matrix failed in the other simulator |
| Physical design scripts | `python3 -m unittest discover -s test/flow` | A synthetic database, report, workflow or fault control failed |
| Reset tree or mapped path | `make -C test/synth generic ihp timing` | A reset is disconnected or the pre-wire estimate needs investigation |
| Pico link firmware | `python3 fpga/tang_nano_9k/test_pico2_host.py` | The host mock observed a framing, clock or pin-mode error |

## The pin tests

To run cocotb serially with full waveform capture, enter `test/` in a
subshell and check both Make's exit status and the generated XML:

```sh
(
  cd test
  make -B
  python3 -m cocotb_tools.check_results results.xml
)
```

Waveforms are written to `test/tb.fst` for GTKWave or Surfer (the parallel
runner disables dumps). To run a single module, pass
`COCOTB_TEST_MODULES=test_v2` to the serial Make command.

| File | What it observes |
|---|---|
| [host_link.py](host_link.py) | Reset, host strobes, loader, status and clock |
| [bench.py](bench.py) | Pulls, open-drain rise times, contention and output enables |
| [protocols/](protocols/) | Independent wire decoders, peers and timing limits |
| [test.py](test.py) | Loader, reloading, host ports, overflow, pad latency and SRAM `A_DLY` ties |
| [test_scenarios.py](test_scenarios.py) | The [14 common scenarios](../bakeoff/), CRC references and additional I²C timing cases |
| [test_programs.py](test_programs.py) | Shipped programs, alternate rates and modes, aborted frames and late hosts |
| [test_v2.py](test_v2.py) | Indexed dispatch, trace, strobe handling and protocol extensions |

Every scenario test communicates solely through the top-level pins. A
separate structural check inspects the SRAM pin ties explicitly because an
unattended simulator can continue past `$stop`. None of the protocol peers
share code with the compiler, harness, or cycle model, and push-pull tests
check that Proteus actually drives a level even when the pull would produce
the same observed bit.

Icarus runs with a 16,666 ps clock period (about 60.0024 MHz), while the
testbench converts clock counts to time using the nominal 60 MHz rate. The
I²C scenarios adjust the two program timing constants to `80, 62` and
`310, 285`; the full program suite also runs both shipped images, covering
both the full 25 ms bus-stuck timeout and a 1.1 ms variant for sweeping
timeout positions.

### Independent protocol drivers

The [oracle suite](oracle/test_oracle.py) tests Proteus against unmodified
third-party UART, I²C, and SPI packages. You can install the pinned versions
into a temporary directory with `uv` without disturbing your OSS CAD Suite
Python and cocotb environment (CI installs from [the pinned test
requirements](requirements.txt)):

```sh
oracle_deps=$(mktemp -d)
uv pip install --target "$oracle_deps" --no-deps cocotbext-uart==0.1.4 cocotbext-i2c==0.1.2 cocotbext-spi==0.6.2
(
  cd test/oracle
  export PYTHONPATH="$oracle_deps${PYTHONPATH:+:$PYTHONPATH}"
  make -B
  python3 -m cocotb_tools.check_results results.xml
)
```

### The historical I2C conflict

One test out of five in the [frozen v1 gap suite](known_gaps.py) is an
expected failure: it expects `50 00 01` hex to perform a direct read,
whereas scenario 7 requires `50 00 01` to issue an address-write followed by
a repeated START. We kept both tests unchanged; the explicit direct-read
command is `D0 00 01`, and [the paired wire tests](test_i2c_commands.py)
verify both forms at 100 and 400 kHz. To inspect the conflict directly, run
`(cd test && make -B COCOTB_TEST_MODULES=known_gaps)`.

### Clock recovery

[The Ethernet phase sweep](test_eth_phase.py) crosses 17 starting offsets,
five clock-drift settings from −400 to +400 ppm, and seven timing patterns
with up to ±13.5 ns of edge displacement, plus recovery after an idle link
pulse and a frame missing its FCS (the original long-frame test checks
5.5 ns jitter). Run `python3 test/eth10_jitter_limit.py` to see two concrete
waveforms that a single-phase 60 MHz sampler cannot tell apart.

## Clock-by-clock comparison

[The lockstep suite](lockstep/) records cycle-by-cycle traces from the
Python model across all common benchmarks, 300 random programs, and targeted
edge cases, then replays them into the RTL core under Verilator. On every
clock it compares pad registers, model-order host outputs, and overflow
(while the top-level nibble link and registered host status are covered by
the pin tests). The recorded snapshot checks **324 traces and 3,054,352
clocks**, and the mutation runner caught all 23 planted RTL faults.

```sh
make -C test lockstep
make -C test lockstep RANDOM=1000 SEED=7
make -C test mutants
```

On any disagreement, the harness prints the trace, step, signal name, and
both values. For mutation testing, exit code 1 accompanied by a matching
witness count in the summary marks a detected fault, exit code 2 signals
unreadable or malformed input, and a crash or incomplete report stops the
scoring. The [replay error checks](lockstep/test_replay.py) test missing, empty,
truncated, and extended traces against the compiled binary. Always reproduce
the same seed before editing RTL; if Verilator complains about a missing
`verilated.h` from an earlier install path, move `test/lockstep/build/`
aside and rebuild with the active OSS CAD Suite because generated Make
dependencies embed absolute paths.

## Replacement and trading tests

```sh
LEARN_JOBS=2 make -C test/learn
make -C examples/mystery_exchange test
make -C examples/adversarial_exchange test
make -C examples/qubx_risk_gate test
```

The [learner suite](learn/) verifies lab isolation, compiled replacements,
reset-offset sweeps, the archived first host, native target firmware, and
two-chip swaps. Its [verification tests](learn/test_verification.py) also
cover SPI timing margins, the 27 MHz FPGA clock, digest verification, and
failed pin capture. The [blind swap](../examples/blind_swap/) adds
a frozen public rehearsal, the [learned venue](../examples/mystery_exchange/)
compares successors and hunts for short client failures, the [single-order
venue](../examples/adversarial_exchange/) checks against an independent
Icarus oracle, and the [order gate](../examples/qubx_risk_gate/) sweeps
1,024 transmit kill offsets, rearming during receive, and commits straddling
refill boundaries. Both optional Qubx checks run against simulated
accounts and can share a single Python virtual environment outside the CAD
tools.

## Independently chosen protocol

```sh
LEARN_JOBS=2 make -C examples/spanrail test
python3 -m examples.spanrail.verify
```

The [SpanRail suite](../examples/spanrail/) simulates the full chip and host
link in Verilator, verifies 99 public pin traces, sweeps controller timing,
and checks negative controls that invert the parity branch or disconnect the
host. The second command validates the frozen records, source hashes, and
rebuilt binary; the sealed grader traces remain offline.

## Gate-level simulation

For the Stand-In film's standalone gate check, see [Replay the film on IHP
gates](../examples/blind_swap/film/#replay-the-film-on-ihp-gates), which
verifies the loader, SPI pins, and one-bit fault independently of the 130
pin tests below.

The [synthesis Makefile](synth/Makefile) downloads two pinned Liberty files
on first use and reports a pre-wire timing estimate. To run functional tests
against the mapped IHP netlist, point `PDK_ROOT` to a directory containing
`ihp-sg13cmos5l/libs.ref` with the IHP I/O, standard-cell, and UDP Verilog
models, then run in a clean test tree:

```sh
make -C test/synth generic ihp timing
cp test/synth/build/ihp_netlist.v test/gate_level_netlist.v
make -C test parallel GATES=yes
```

Check which netlist you use: the copy above selects the **pre-layout** mapped
netlist, whereas the [GDS workflow](../.github/workflows/gds.yaml) supplies
the post-layout routed netlist at the same path. Both link against [IHP's
SRAM model](ihp_sram/). The [routed run for
`04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515/job/157971134024)
passed 130/130 tests on the revised RTL; for any newer commit, check the GDS,
precheck, and routed gate-level jobs at that exact SHA.

<details>
<summary>Historical gate-level runs and model differences</summary>

Every pin test is written to run at the gate level too. On 2026-11-22, an
earlier set of 28 tests passed on the mapped netlist under cocotb 2.1-dev
using stand-in cell models derived from Liberty logic functions, both with
zero delay and with 0.08 ns gates and 0.6 ns flops (17 and 18 minutes of CPU
on a busy laptop). Programs have changed since then. Note that with a
delayed tie cell, the SRAM model prints an `A_DLY` error at time 0 and
continues; that is an artifact of the stand-in tie cell.

Later that day the same 28 tests passed on the routed netlist of `a60b878`
using IHP's official cell models and CI's cocotb 2.0.1 ([run 45050985947](https://github.com/MikeKovetsky/proteus/actions/runs/45050985947)),
running 2.2 million clocks in 13 minutes. After the program fixes, all 122
tests passed on the routed netlist of `539d19e` ([run 45060257274](https://github.com/MikeKovetsky/proteus/actions/runs/45060257274)),
running 9.1 million clocks in 43 minutes.

</details>

## Maintaining the verification record

Whenever you rerun a suite, record its exact result and commit in
[docs/verification.json](../docs/verification.json), then run
`python3 test/evidence.py` to regenerate the write-up table and
`python3 test/evidence.py --check` to verify both the table and the RTL
fingerprint. Neither script executes simulations; any change to the RTL hash
requires fresh measurements, and routed layout numbers must stay tied to the
exact commit that produced them.

### Where the limits come from

The original AI review on 2026-11-21 worked from text copies of these
sources, some of them scanned. The constants in [protocols/](protocols/)
distinguish protocol references from scenario-specific choices:

1. **CRCs.** Parameters, check values, and codewords come from the [RevEng
   catalogue](https://reveng.sourceforge.io/crc-catalogue/all.htm), with
   `zlib` as a second CRC-32 cross-check.
2. **I2C.** NXP's UM10204 revision 7.0, table 11 and its notes ([text copy](https://github.com/zhengboon/EE2028Assign2/blob/main/datasheets/UM10204%20I2C-bus%20specification%20and%20user%20manual.txt)),
   matching [Linux's timing table](https://github.com/torvalds/linux/blob/master/drivers/i2c/busses/i2c-rk3x.c),
   plus the 300 ns hold time from [NXP's PCA9685 datasheet](https://github.com/thepinkmile/Enigma-NG/blob/main/design/Datasheets/PCA9685-datasheet.md), note 4.
3. **Low-speed USB.** The [USB 2.0 specification](https://archive.org/download/USB-2.0/Universal%20Serial%20Bus%20Specification%2C%20Revision%202.0_djvu.txt),
   tables 7-10 and 8-1 and sections 7.1.7 to 7.1.18.
4. **10BASE-T.** Two secondary datasheets, [Cirrus CS8900A](https://archive.org/details/bitsavers_crystalSemsCS8900Ads200401_1850904)
   and [Level One LXT901A](https://archive.org/details/bitsavers_levelOneetLXT901907200712_459592),
   were used. The review did not consult IEEE 802.3 itself, so treat these
   limits as test conditions.
5. **PS/2.** [IBM's PS/2 Hardware Interface Technical Reference](https://archive.org/details/ps-2-hardware-interface-technical-reference-ocr),
   "Keyboard and Auxiliary Device Controller (Type 1)", figures 7 and 8.
6. **1-Wire.** AC timing tables from Maxim's [DS18B20](https://archive.org/details/manuallib-id-2607118)
   and [DS2401](https://archive.org/details/manuallib-id-2600669) datasheets.
7. **WS2812B.** Worldsemi's [original datasheet](https://github.com/crimpdeq/crimpdeq-pcb/blob/main/datasheets/WS2812B.md)
   and [WS2812B-V5 datasheet](https://github.com/Averyy/pcbparts-mcp/blob/main/data/design-rules/rules_sources/misc/leds/worldsemi-ws2812b-v5.md).
8. **SPI.** Waveform shape and lead, trail, and idle bounds come from
   [Motorola's SPI Block Guide](https://archive.org/details/manualzilla-id-6909510),
   and the target's 50 ns response time comes from the [25LC256 datasheet](https://archive.org/details/manuallib-id-2628863);
   the rest are the scenario's or the test's own.
9. **UART.** Baud rates and the 2% tolerance come from the scenarios.

Finally, several numbers are testbench conventions that no source can
confirm: the 2 ns pad delay, SPI's MOSI margin and 100 ns MISO
release time, the I2C target's 10 ns margin and stricter reading of
tVD;DAT's note 3, the 1-Wire bus's 1 us rise time and the device's 30 us
sampling point, PS/2's 50 us inter-frame gap and 2 ms resync gap, and measuring the Ethernet
interframe gap from the end of TP_IDL.
