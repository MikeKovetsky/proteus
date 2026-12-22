# Bring up Proteus on a Tang Nano 9K and Pico 2

The FPGA runs the Proteus core with a [Gowin memory wrapper](sram_gowin.v).
The Pico 2 loads programs through the [same nibble link](../../docs/info.md#the-host-link)
used in simulation. One setup connects the order gate to a UART. Another
lets Proteus probe a disposable peripheral and later answer in its place.

**Physical bring-up is pending.** The default [build](Makefile) uses the
27 MHz crystal. The final `pnr_report.json` reports a 28.12 MHz routed
estimate with 5,403 LUT4s, 2,279 DFFs and eight BSRAMs. The 60 MHz ASIC timing examples require
different counts and rates. The host mocks check firmware logic only.

## Build before connecting a target

From the repository root with the OSS CAD Suite installed, run

```sh
source ~/oss-cad-suite/environment
make -C fpga/tang_nano_9k bitstream
python3 fpga/tang_nano_9k/test_pico2_host.py
```

The build uses Yosys, nextpnr-himbaechel and gowin_pack. Check the
`clk_sys` result in `build/pll0-27MHz/nextpnr.log`. The programming file
is `build/pll0-27MHz/proteus_tang9k.fs` under this directory. Clock
experiments such as `USE_PLL=1 FREQ=60` use their own directory,
`build/pll1-60MHz/`. The PLL selects a 60 MHz clock. Changing `FREQ`
alone changes the timing constraint. Supply the same options to the
build and programming targets to select the same bitstream.

## Prepare the board

Power down before changing wiring. Use common ground and power each board from
its own USB connector. **Leave their 3.3 V regulator outputs separate.** Supply a
compatible peripheral from one suitable supply only. Check its voltage and current
requirements against the [Pico 2 datasheet](https://datasheets.raspberrypi.com/pico/pico-2-datasheet.pdf).
The table uses FPGA pin numbers and Pico GPIO numbers. Keep 3.3 V signals off
[Bank 3 pins 79–86, which use 1.8 V](https://wiki.sipeed.com/hardware/zh/tang/Tang-Nano-9K/examples/lushaylabs/1_installation_getting_started/installation_getting_started.html).
Check the [constraints](tang_nano_9k.cst) against your board revision.

After checking the connections below, power up and load volatile SRAM
over USB with `make -C fpga/tang_nano_9k sram`. This uses openFPGALoader.
Repeat after power loss. A second, separate load through the Pico puts
the **protocol program** into the running FPGA. Check RUNNING before
driving a transaction.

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

Connect the host link first. Then choose **one** protocol column. The
function and direction of P4 depend on the image. A probe drives target
reset. A replacement receives reset from its controller. The order gate
receives a kill input. Disconnect incompatible drivers before changing roles.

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

1. With the FPGA protocol pins disconnected, loop GP16 to GP17 to check
   [UART0](https://github.com/micropython/micropython/blob/master/ports/rp2/machine_uart.c#L64-L72)
   at 1,350,000 baud, 8N1. Remove that loopback before connecting P0 and P1.
2. Use [pico2_host.py](pico2_host.py) as the Pico's MicroPython entry point. By
   default GP21 is an input with a pull-up. Use S2 or a switch to ground for kill.
   Never short a driven pin or a supply to ground. For software kill use
   `Pico2Host(drive_kill=True)` with GP21 as the only external driver and no
   grounding switch. S2 overrides the FPGA's input internally.
3. With pyserial installed, run
   `python3 examples/qubx_risk_gate/demo_tui.py --serial /dev/tty.usbmodem...`
   using the actual port. PING must report protocol 2 and 27,000,000 Hz.
   Check RUNNING after LOAD, then verify the [five-byte committed reply](../../examples/qubx_risk_gate/README.md)
   with an independent receiver. A UART loopback alone cannot pass this check.
   The bridge rejects scheduled kills and reports unavailable delays as -1.
   The refill window is about 889 µs. USB and interpreter delays affect burst tests.

### Learning a device

For the [judge-chosen SPI swap](../../examples/blind_swap/), use the dedicated
USB bridge and the 135 kHz probe image. The guide separates the controller,
the disposable RP2040 target and the FPGA at each power cycle. The following
instructions cover direct use of the general learner.

Disconnect the order-gate wiring, including GP16 and the kill switch. Leave GP0–15
and GP18 connected. Use the Pico as a nibble-link host only. The FPGA drives P4
during probing. For I2C, fit pull-ups appropriate for the bus capacitance and supply.
Copy the `learn` and `learn/host` package files including generated `probes.py` to the Pico.

**Only probe a disposable, deterministic target with a working active-low reset.**
The learner issues arbitrary writes and can change retained state. Check the exact
flash part and package before assigning a reset pin. The [LM75A pinout](https://www.nxp.com/docs/en/data-sheet/LM75A.pdf#page=3)
has no reset input. Leave P4 disconnected for a separate read-only sensor test.
A changing temperature reading cannot establish repeatable replacement.

```python
from pico2_host import Pico2Host
from learn.host import session

link = Pico2Host(use_uart=False)
result = session.run({"bus": "spi"}, link)
print(result["ok"], result["reason"], result["stats"])
```

### Working beside the original

[Shadow mode](../../learn/#let-the-copy-work-beside-the-original) keeps the
original on the bus. The controller drives SCK, MOSI, CS and nRESET, the
original drives MISO, and Proteus only listens on those five wires. Its own
answer goes to P5. Ask for the shadow image with
`session.run({"bus": "spi", "shadow": 1}, link)`. **Connect the controller
only after that image runs**, because the probe image drives the same wires.

At 27 MHz the shadow follows SPI at 900 kHz at most, or slower if the copy's
decisions are long. The result's `shadow` entry gives the rate and the
timing. I2C has no shadow at this clock.

**The Pico must keep up too.** Every byte on the bus is recorded as two, so
the host has 8 / f to read each pair. At 900 kHz that is 4.4 µs a recorded
byte, and at 100 kHz it is 40 µs. MicroPython's time for a byte is not
measured yet. Start the controller at 100 kHz or below. If OVERFLOW lights,
the bus is unharmed and that recording is dropped, so slow the controller.
`python3 -m learn shadow --draw 4 HASH --tang` runs shadow mode at this
clock in simulation. No board has run it.

### Clocks and rates

The 27 MHz link selects SPI probes at 1,500 kHz by default (750 kHz also
available), or I2C at 100 kHz with `{"bus": "i2c"}`. A conflicting clock is refused.
Check the returned bounds, warnings and image before disconnecting the target and
loading a replacement. The probe and clone checks use simulation. Pico memory use,
real bus timing and the full swap still need measurement.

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

The [top-level logic](tang_nano_9k_top.v) stretches LEDs 1–3 for about
155 ms at 27 MHz. They indicate activity. Measure timing with a separate
instrument.
