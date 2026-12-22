# Bring up Proteus on a Tang Nano 9K and Pico 2

This guide covers running Proteus on a Tang Nano 9K FPGA paired with a
Raspberry Pi Pico 2 host. The FPGA instantiates the Proteus core with a
[Gowin block-RAM wrapper](sram_gowin.v), and the Pico 2 loads protocol
programs over the [same nibble host link](../../docs/info.md#the-host-link)
used in simulation. One setup connects the order risk gate to a UART.
Another lets Proteus probe a disposable SPI or I2C peripheral and later
answer in its place.

**Physical bring-up has not been run yet.** The default [Makefile](Makefile)
clocks the FPGA from its 27 MHz crystal; its final `pnr_report.json` reports
a 28.12 MHz routed estimate using 5,403 LUT4s, 2,279 DFFs, and eight BSRAMs.
Because the ASIC examples target 60 MHz, their timing constants and bus rates
must be rescaled for 27 MHz, and the current Pico mock tests verify firmware
logic only.

## Build before connecting a target

From the repository root with the OSS CAD Suite active, build the bitstream
and run the Pico host unit tests:

```sh
source ~/oss-cad-suite/environment
make -C fpga/tang_nano_9k bitstream
python3 fpga/tang_nano_9k/test_pico2_host.py
```

The flow runs Yosys, nextpnr-himbaechel, and gowin_pack. Check the reported
`clk_sys` frequency in `build/pll0-27MHz/nextpnr.log`; the output bitstream
lands at `build/pll0-27MHz/proteus_tang9k.fs` inside this directory. Clock
experiments such as `USE_PLL=1 FREQ=60` build into their own directory
(`build/pll1-60MHz/`), where the PLL selects a 60 MHz clock and
changing `FREQ` alone adjusts only the timing constraint. Pass identical
options when building and programming so you load the matching bitstream.

## Prepare the board

Always power both boards down before changing wires. Share a common ground
and power each board from its own USB port. **Never tie their 3.3 V regulator
outputs together.** Power a compatible peripheral from one suitable supply
only, after checking its voltage and current requirements against the [Pico 2
datasheet](https://datasheets.raspberrypi.com/pico/pico-2-datasheet.pdf).
The pin tables below list Tang Nano 9K FPGA pin numbers alongside suggested
Pico 2 GPIO numbers; keep 3.3 V signals off [Bank 3 pins 79–86, which are
1.8 V](https://wiki.sipeed.com/hardware/zh/tang/Tang-Nano-9K/examples/lushaylabs/1_installation_getting_started/installation_getting_started.html),
and double-check [tang_nano_9k.cst](tang_nano_9k.cst) against your board
revision.

Once you have checked the connections below, power up and load the FPGA's
volatile SRAM over USB with `make -C fpga/tang_nano_9k sram` (via
openFPGALoader; repeat after any power cycle). Next, use the Pico 2 to load
the **protocol program** into the running FPGA and verify RUNNING goes high
before sending bus traffic.

## Host link for both modes

| Tiny Tapeout Pin | Function | Tang Nano 9K Pin | Suggested Pico 2 GPIO |
|---|---|---|---|
| `ui_in[0]` | Host data in bit 0 | **33** | GP0 |
| `ui_in[1]` | Host data in bit 1 | **34** | GP1 |
| `ui_in[2]` | Host data in bit 2 | **35** | GP2 |
| `ui_in[3]` | Host data in bit 3 | **40** | GP3 |
| `ui_in[4]` | Host port select bit 0 | **41** | GP4 |
| `ui_in[5]` | Host port select bit 1 | **42** | GP5 |
| `ui_in[6]` | Host write strobe (`wr_edge`) | **48** | GP6 |
| `ui_in[7]` | Host read strobe (`rd_edge`) | **49** | GP7 |
| `uo_out[0]` | Host data out bit 0 | **51** | GP8 |
| `uo_out[1]` | Host data out bit 1 | **53** | GP9 |
| `uo_out[2]` | Host data out bit 2 | **54** | GP10 |
| `uo_out[3]` | Host data out bit 3 | **55** | GP11 |
| `uo_out[4]` | Status: `ROOM` | **56** | GP12 |
| `uo_out[5]` | Status: `HAS_BYTE` | **57** | GP13 |
| `uo_out[6]` | Status: `RUNNING` | **76** | GP14 |
| `uo_out[7]` | Status: `OVERFLOW` | **77** | GP15 |
| `ext_rst_n` | Active-low reset for loading | **63** | GP18 |

## Select one protocol wiring

Wire the host link first, then pick **one** protocol column from the table
below. Pay close attention to P4 because its function and direction depend on
the image: a probe drives target reset, a replacement receives reset from its
controller, and the order gate reads a kill signal. Disconnect incompatible
drivers before switching roles.

| Proteus | FPGA | Order gate with Pico bridge | SPI probe | SPI beside the original | I2C probe |
|---|---|---|---|---|---|
| P0 | 25 | RX from GP16 UART0 TX | SCK | SCK, input | SCL with pull-up |
| P1 | 26 | TX to GP17 UART0 RX | MOSI | MOSI, input | SDA with pull-up |
| P2 | 27 | Rate alert to GP19 | MISO | MISO, input | — |
| P3 | 28 | Kill alert to GP20 | CS active low | CS active low, input | — |
| P4 | 29 | KILL_N to GP21, pulled up | Target nRESET | Target nRESET, input | Target nRESET |
| P5 | 30 | Reserved refill signal | — | The copy's answer. **Connect nothing** | — |
| P6, P7 | 31, 32 | — | — | — | — |

### Order gate

1. With the FPGA protocol pins disconnected, wire GP16 directly to GP17 to
   verify [UART0](https://github.com/micropython/micropython/blob/master/ports/rp2/machine_uart.c#L64-L72)
   at 1,350,000 baud (8N1), then remove that loopback before wiring P0 and P1.
2. Run [pico2_host.py](pico2_host.py) as the MicroPython entry point on the
   Pico 2. By default GP21 is an input with an internal pull-up. Assert
   kill with button S2 or a switch to ground, and never short a driven
   pin or a supply to ground. For software-driven kills, pass
   `Pico2Host(drive_kill=True)` with GP21 as the sole external driver and no
   grounding switch; button S2 still overrides the FPGA input internally.
3. With pyserial installed, launch
   `python3 examples/qubx_risk_gate/demo_tui.py --serial /dev/tty.usbmodem...`
   with your serial device path. Confirm PING reports protocol 2 and
   27,000,000 Hz, check RUNNING after LOAD, and verify the [five-byte
   committed reply](../../examples/qubx_risk_gate/README.md) with an
   independent receiver (a bare UART loopback cannot satisfy that check).
   Note that the bridge rejects scheduled kills and returns -1 for
   unavailable delays. The gate's refill window is roughly 889 µs, and USB
   and interpreter delays affect burst tests.

### Learning a device

If you are running the [judge-chosen SPI swap](../../examples/blind_swap/),
use its dedicated USB bridge and 135 kHz probe image. That guide keeps the
controller, disposable RP2040 target, and FPGA separate at each power cycle.
The steps below cover invoking the general learner directly.

Remove all order-gate wires (including GP16 and any kill switch) while
keeping GP0–15 and GP18 wired so the Pico acts purely as a nibble-link host.
During probing, the FPGA drives P4; for I2C, install pull-up resistors sized
for your bus capacitance and supply voltage. Copy `learn` and `learn/host`
(including the generated `probes.py`) onto the Pico.

**Only probe a disposable, deterministic target with a working active-low
reset.** The learner sends arbitrary writes and can change retained state.
Check the exact flash chip and package before wiring reset. The [LM75A
pinout](https://www.nxp.com/docs/en/data-sheet/LM75A.pdf#page=3)
has no reset pin, so leave P4 disconnected for a separate read-only sensor
test. A changing temperature reading cannot establish repeatable
replacement.

```python
from pico2_host import Pico2Host
from learn.host import session

link = Pico2Host(use_uart=False)
result = session.run({"bus": "spi"}, link)
print(result["ok"], result["reason"], result["stats"])
```

### Working beside the original

[Shadow mode](../../learn/#let-the-copy-work-beside-the-original) leaves the
original peripheral wired to the live bus. The controller drives SCK, MOSI,
CS, and nRESET, the original drives MISO, and Proteus listens passively on
those five lines. It drives its own answer onto P5, which must stay
unconnected. Request a shadow image via
`session.run({"bus": "spi", "shadow": 1}, link)`, and **wait until that shadow image is running before connecting the
controller**, because the probe image drives those same wires.

At 27 MHz, shadow mode tracks SPI up to 900 kHz (or slower if the learned
copy has a long decision path; check `shadow` in the run result for the
exact rate and timing). I2C shadow mode is not supported at 27 MHz.

**Make sure the Pico host can keep up with the recording stream.** Each bus
byte produces two recorded bytes, giving the host 8 / f seconds per pair:
4.4 µs per recorded byte at 900 kHz, or 40 µs at 100 kHz. Because
MicroPython's per-byte read speed has not been benchmarked on hardware yet,
start the controller at 100 kHz or slower. If OVERFLOW asserts, the live bus
stays untouched and only the trace is dropped, signaling you to lower the
bus clock. You can preview 27 MHz shadow mode in simulation with
`python3 -m learn shadow --draw 4 HASH --tang`; nothing has run on a board
yet.

### Clocks and rates

On the 27 MHz profile, the host defaults to 1,500 kHz for SPI probing
(750 kHz is also supported) or 100 kHz for I2C (`{"bus": "i2c"}`), and
refuses conflicting clock settings. Inspect the returned timing bounds,
warnings, and image before disconnecting the original target to test a
replacement. All probe and replacement checks so far come from simulation;
Pico RAM headroom, physical bus timing, and a full hardware swap still need
to be measured.

## First checks if a test fails

| Symptom | Inspect |
|---|---|
| Host strobe activity but RUNNING stays low | GP18 reset, nibble order, the port 2 ROOM signal and the complete image length |
| Program runs but reports no bytes | Host port selection, pull-ups for open drain, 27 MHz timing settings and UART loopback |
| Unexpected reset or kill | P4 direction, GP21 mode and S2. Recheck the selected protocol wiring before another run |
| OVERFLOW lit | Drain the data and status FIFOs. Check for a write while ROOM was low, then reset and reload |
| A short pin capture | Drain port 3 and check its separate [truncation bit](../../docs/info.md#port-3-trace) |

## Board indicators

| Hardware | FPGA Pin | Meaning |
|---|---|---|
| **LED 0** | 10 | Solid while RUNNING. Otherwise it follows bit 25 of the heartbeat counter, about one cycle every 2.49 seconds at 27 MHz |
| **LED 1** | 11 | Either host strobe changed |
| **LED 2** | 13 | P0 or P1 changed, including the gate’s RX and TX |
| **LED 3** | 14 | P2 or P3 changed, including gate alerts or SPI MISO and CS |
| **LED 4** | 15 | Sampled P4 is low, including the S2 override |
| **LED 5** | 16 | Host or FIFO OVERFLOW |
| **Button S1** | 4 | Active-low hardware reset. Reload the program after release |
| **Button S2** | 3 | Force the FPGA’s sampled P4 low while held |

The [FPGA top level](tang_nano_9k_top.v) pulse-stretches LEDs 1–3 for
roughly 155 ms at 27 MHz so brief bursts stay visible; use an oscilloscope or
logic analyzer to measure actual signal timing.
