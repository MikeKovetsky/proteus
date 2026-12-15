# Verify Proteus

A controller can sample the wrong bit even when a high-level model predicts
the right byte. A pin test can pass even when two implementations disagree
internally. The suites below check both and deliberately inject failures
to test the comparisons.

[Recorded results by revision](../WRITEUP.md#4-verification) · [Pin and command reference](../docs/info.md) · [Public captures](../docs/replays/) · [CI workflow](../.github/workflows/test.yaml)

## Start here

Run from the repository root. Use a full Git checkout for the archived host
and the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) for
Verilator, Icarus, cocotb and Yosys. Adjust the environment path for your
installation. The Python compiler, harness and model use the standard library.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
python3 docs/examples/run_uart_8e1.py
python3 -m bakeoff.run --candidate cand_table --strict
make -C test lint
make -C test parallel SIM=verilator
```

Look for `uart_8e1: ok`, 14 passing scenarios and a merged pin report with
`TESTS=130 PASS=130 FAIL=0 ERROR=0 SKIP=0`. The [runner](run_parallel.py)
builds once, partitions the tests and merges XML. To cap workers and keep
a separate report, use `python3 test/run_parallel.py --sim icarus --jobs 2 --out /tmp/proteus-pins.xml`.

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

For a single cocotb run with waveforms, change into `test/` in a subshell.
Check the XML as well as the Make exit code.

```sh
(
  cd test
  make -B
  python3 -m cocotb_tools.check_results results.xml
)
```

Open `test/tb.fst` in GTKWave or Surfer. The parallel runner disables dumps.
For one module, add `COCOTB_TEST_MODULES=test_v2` to the serial Make command.

| File | What it observes |
|---|---|
| [host_link.py](host_link.py) | Reset, host strobes, loader, status and clock |
| [bench.py](bench.py) | Pulls, open-drain rise times, contention and output enables |
| [protocols/](protocols/) | Independent wire decoders, peers and timing limits |
| [test.py](test.py) | Loader, reloading, host ports, overflow, pad latency and SRAM `A_DLY` ties |
| [test_scenarios.py](test_scenarios.py) | The [14 common scenarios](../bakeoff/), CRC references and additional I²C timing cases |
| [test_programs.py](test_programs.py) | Shipped programs, alternate rates and modes, aborted frames and late hosts |
| [test_v2.py](test_v2.py) | Indexed dispatch, trace, strobe handling and protocol extensions |

The scenario tests interact through top-level pins. A separate structural
test inspects the SRAM ties because an unattended simulator can continue
after `$stop`. The protocol peers share no code with the compiler, harness
or cycle model. Push-pull tests check that the chip actually drives a level
even when the pull would produce the same observed bit.

Icarus uses a 16,666 ps period, about 60.0024 MHz. The bench converts clock
counts to time at the nominal 60 MHz. The I²C scenarios retime the two
program constants to `80, 62` and `310, 285`. The program suite also runs
both shipped images, including the full 25 ms timeout and a 1.1 ms variant
for the sweep of timeout positions.

### Independent protocol drivers

The [oracle suite](oracle/test_oracle.py) uses unmodified third-party UART,
I²C and SPI packages. The following puts the pinned packages in a temporary
directory using `uv` while keeping the simulator’s Python and cocotb.
CI uses the [pinned test dependencies](requirements.txt).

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

The [frozen v1 gap suite](known_gaps.py) has one expected failure out of
five. It requests a direct read with `50 00 01` hex. Scenario 7 requires
an address+W and a repeated START for the same input. Both tests remain
intact. The direct-read command is `D0 00 01`. The [paired tests](test_i2c_commands.py)
exercise both forms at 100 and 400 kHz. To inspect the conflict separately,
run `(cd test && make -B COCOTB_TEST_MODULES=known_gaps)`.

### Clock recovery

[The Ethernet sweep](test_eth_phase.py) combines 17 starting offsets, five
drift values from −400 to +400 ppm and seven timing patterns. It tests
up to ±13.5 ns edge displacement and recovery after an idle pulse and a
missing FCS. The original long-frame test uses 5.5 ns jitter. Run
`python3 test/eth10_jitter_limit.py` to see two inputs that a single-phase
60 MHz sampler cannot distinguish.

## Clock-by-clock comparison

[Lockstep](lockstep/) records the cycle model on the common benchmarks,
300 random programs and targeted traces. Verilator replays these into the
core. Each clock checks pad registers, the model-order host answers and
overflow. The top-level nibble interface and registered host status have
their own pin tests. The recorded run covers **324 traces and 3,054,352
clocks**. The mutation pass detected all 23 deliberate changes.

```sh
make -C test lockstep
make -C test lockstep RANDOM=1000 SEED=7
make -C test mutants
```

A mismatch reports the trace, step, signal and two values. Exit 1 plus a
matching witness count in the final summary identifies a detected mutation.
Exit 2 covers unreadable or malformed input. A crash or incomplete report
stops scoring. The [replay error checks](lockstep/test_replay.py) exercise
missing, empty, truncated and extended traces against the real binary.
Reproduce the same seed before changing the implementation. If Verilator reports a
missing `verilated.h` under an old installation path, move the generated
`test/lockstep/build/` directory aside and rerun with the intended OSS
CAD Suite active. Generated Make dependencies contain absolute paths.

## Replacement and trading tests

```sh
LEARN_JOBS=2 make -C test/learn
make -C examples/mystery_exchange test
make -C examples/adversarial_exchange test
make -C examples/qubx_risk_gate test
```

The [learner suite](learn/) checks isolation, generated programs, reset
offsets, the archived host, native target firmware and two-chip substitution.
The [verification tests](learn/test_verification.py) also exercise the SPI
timing limits, the 27 MHz board clock, digest checks and failed pin capture.
The [blind swap](../examples/blind_swap/) adds a frozen public rehearsal.
The [learned venue](../examples/mystery_exchange/) compares successors
and searches for short failures. The [single-order venue](../examples/adversarial_exchange/)
has an independent Icarus oracle. The [order gate](../examples/qubx_risk_gate/)
sweeps 1,024 transmit offsets, rearming during receipt and commit times
on both sides of a refill. Both optional Qubx checks use simulated accounts and can share one
Python environment separate from the CAD tools.

## Independently chosen protocol

```sh
LEARN_JOBS=2 make -C examples/spanrail test
python3 -m examples.spanrail.verify
```

The [SpanRail suite](../examples/spanrail/) runs the actual top and its
host link in Verilator, checks 99 public pin traces and sweeps controller
timing. It also inverts the program's parity branch and disconnects the
host in separate failure controls. The second command checks the frozen
records, source files and rebuilt program. The private exam stays offline.

## Gate-level simulation

For the film’s controller test, see [Replay the film on IHP gates](../examples/blind_swap/film/#replay-the-film-on-ihp-gates).
It exercises the loader and SPI pins on an IHP netlist, including the
one-bit fault. It runs separately from the 130 pin tests below.

The [synthesis flow](synth/Makefile) fetches two pinned Liberty files on
first use. Its path estimate excludes routing. To rerun the functional
mapped tests, set `PDK_ROOT` to a directory containing
`ihp-sg13cmos5l/libs.ref` with the IHP IO, standard-cell and UDP Verilog
models. In a clean test directory, use the following sequence.

```sh
make -C test/synth generic ihp timing
cp test/synth/build/ihp_netlist.v test/gate_level_netlist.v
make -C test parallel GATES=yes
```

Check which netlist you use. The copy above selects a **pre-layout** netlist.
The [GDS workflow](../.github/workflows/gds.yaml) instead supplies a routed
netlist at the same path. Both use [IHP’s SRAM model](ihp_sram/). The
[routed run for `60922cf`](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815/job/150967681017)
passed 130/130 tests including the revised RTL. For a new revision, verify
the GDS, precheck and routed jobs at that exact SHA.

<details>
<summary>Historical gate-level runs and model differences</summary>

All the tests are written to run there. On 2026-11-22 an earlier 28 of them passed on that mapped netlist under
cocotb 2.1-dev, with stand-in cell models made from the liberty's logic functions: with zero delay, and with 0.08 ns
gates and 0.6 ns flops (17 and 18 minutes of CPU on a busy laptop). The programs have changed since. With a delayed
tie cell the SRAM model prints an `A_DLY` error at time 0 and runs on. That is the stand-in's doing.

Later that day the same 28 passed on the routed netlist of `a60b878`, with IHP's own cell models and the cocotb
2.0.1 that CI installs ([run 45050985947](https://github.com/MikeKovetsky/proteus/actions/runs/45050985947)):
2.2 million clocks in 13 minutes. With the fixed programs, all 122 tests then passed on the routed netlist of
`539d19e` ([run 45060257274](https://github.com/MikeKovetsky/proteus/actions/runs/45060257274)): 9.1 million
clocks in 43 minutes.

</details>

## Maintaining the verification record

After rerunning a suite, update the [snapshot](../docs/verification.json)
with its actual result and revision. Run `python3 test/evidence.py` to
render the write-up and `python3 test/evidence.py --check` to check the table
and RTL fingerprint. Neither command runs a simulation. A changed RTL hash
requires new measurements. Keep routed evidence attached to its own commit.

### Where the limits come from

The original AI review on 2026-11-21 used text copies, some scanned.
The constants in [protocols/](protocols/) distinguish protocol references
from scenario-specific choices.

1. **CRCs.** The [RevEng catalogue](https://reveng.sourceforge.io/crc-catalogue/all.htm) has the parameters, check
   values and codewords. `zlib` is a second CRC-32.
2. **I2C.** NXP's UM10204 revision 7.0, table 11 and its notes
   ([text copy](https://github.com/zhengboon/EE2028Assign2/blob/main/datasheets/UM10204%20I2C-bus%20specification%20and%20user%20manual.txt)).
   The same figures are in
   [Linux's timing table](https://github.com/torvalds/linux/blob/master/drivers/i2c/busses/i2c-rk3x.c), and the
   300 ns hold is in [NXP's PCA9685 data sheet](https://github.com/thepinkmile/Enigma-NG/blob/main/design/Datasheets/PCA9685-datasheet.md), note 4.
3. **Low-speed USB.** The [USB 2.0 specification](https://archive.org/download/USB-2.0/Universal%20Serial%20Bus%20Specification%2C%20Revision%202.0_djvu.txt),
   tables 7-10 and 8-1, and sections 7.1.7 to 7.1.18.
4. **10BASE-T.** The original review used two secondary sources,
   [Cirrus's CS8900A](https://archive.org/details/bitsavers_crystalSemsCS8900Ads200401_1850904) and
   [Level One's LXT901A](https://archive.org/details/bitsavers_levelOneetLXT901907200712_459592) data sheets.
   The review did not consult IEEE 802.3 itself. Treat these limits as test conditions.
5. **PS/2.** [IBM's PS/2 Hardware Interface Technical Reference](https://archive.org/details/ps-2-hardware-interface-technical-reference-ocr),
   "Keyboard and Auxiliary Device Controller (Type 1)", figures 7 and 8.
6. **1-Wire.** The AC tables of Maxim's [DS18B20](https://archive.org/details/manuallib-id-2607118) and
   [DS2401](https://archive.org/details/manuallib-id-2600669) data sheets.
7. **WS2812B.** Worldsemi's [first data sheet](https://github.com/crimpdeq/crimpdeq-pcb/blob/main/datasheets/WS2812B.md)
   and [WS2812B-V5's](https://github.com/Averyy/pcbparts-mcp/blob/main/data/design-rules/rules_sources/misc/leds/worldsemi-ws2812b-v5.md).
8. **SPI.** The shape and the lead, trail and idle times are
   [Motorola's SPI Block Guide's](https://archive.org/details/manualzilla-id-6909510). The target's 50 ns answer is
   a [25LC256's](https://archive.org/details/manuallib-id-2628863). The rest is the scenario's or the test's own.
9. **UART.** The baud rates and the 2% are the scenarios'.

These figures are the tests' own choices, so no source can confirm them: the 2 ns pad delay, SPI's MOSI margin and
100 ns MISO release, the I2C target's 10 ns margin and the stricter reading of tVD;DAT's note 3, the 1-Wire bus's
1 us rise and the device's 30 us sampling point, PS/2's 50 us between frames and its 2 ms resync gap, and counting
the Ethernet interframe gap from the end of TP_IDL.
