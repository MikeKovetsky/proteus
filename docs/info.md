## How it works

Proteus runs programmable protocol state machines out of a 512×64-bit lookup
table. Loading a new binary image redefines what the eight bidirectional
protocol pins do: the same physical pins can probe a peripheral, answer
as its replacement, or schedule two events one clock apart.

Proteus can also take over from an undocumented SPI or I²C device. Host
software [learns the device's behavior](../learn/) through the pins and
compiles a matching program. Proteus then runs that learned copy beside the
original, driving its answers onto a spare pin and comparing every bit.
Once the copy holds up, it [replaces the original](../examples/blind_swap/)
and answers on its own with no host software in the reply path.

### The machine

Two synchronous 512×32 IHP SRAMs deliver one row on every clock
cycle. In a single turn, that row can choose the next state, perform two pin
operations, move a byte, shift a bit, step an LFSR, and update
counters. Ordinary branches combine two condition flags to pick among up to
four successors; alternatively, a slice of the shift register or the first
matching entry in a shared 16-rule masked classifier selects among up to
sixteen successors.

At 60 MHz, a single active machine gets all 60 million turns per second,
while two, three, or four active machines divide the memory port evenly at
30, 20 or 15 million turns each. All machines share the SRAM table,
datapath, protocol pins, classifier, and four four-byte host FIFOs, while
each machine keeps its own registers, timer, counters, pin map, and CRC
settings.

See the [architecture guide](architecture.md), the [instruction set and
image format](isa.md), and the [worked UART tutorial](programming.md) for
how to write programs.

### Pins

| Pins | Function |
|---|---|
| `clk`, `rst_n` | Core clock and active-low chip reset |
| `uio[7:0]` | Protocol pins P0–P7, directions controlled by the program |
| `ui_in[3:0]` | Host write data, low nibble first |
| `ui_in[5:4]` | Host port number |
| `ui_in[6]` | Write strobe, either edge captures one nibble |
| `ui_in[7]` | Read strobe, either edge advances one nibble when HAS_BYTE is high |
| `uo_out[3:0]` | Oldest readable byte, low nibble then high nibble |
| `uo_out[4]` | ROOM, selected port accepts a byte |
| `uo_out[5]` | HAS_BYTE, selected port has a byte to read |
| `uo_out[6]` | RUNNING, the table is ready |
| `uo_out[7]` | OVERFLOW, a machine or host byte has been dropped since reset |

Each machine can observe up to four input pins and drive up to four logical
outputs. Enabling a fourth input (D) replaces the `rx3` condition, and input
B can optionally use an alternate sample taken half a clock earlier. On the
default synchronizer path, a gated response takes at least three clocks: two
synchronizer stages plus one output register.

### The host link

The host exchanges bytes with Proteus over four logical ports:

| Port | Host writes | Host reads |
|---:|---|---|
| 0 | Channel 0 commands or data | Channel 1 data |
| 1 | Channel 3 auxiliary input | Channel 2 status or data |
| 2 | Program image while loading | No read channel |
| 3 | Trace commands while RUNNING | Pin samples and elapsed clocks |

**Port numbers and FIFO channel numbers are not the same.** For instance,
you send a command on port 0 and read its channel 2 completion
status back on port 1. The reference [host driver](../test/host_link.py)
implements these exact timings in core clocks:

1. Hold both strobes low through reset, since a high level at
   release looks like an initial edge. Whenever you change the selected
   port, wait four clocks before trusting status flags or data outputs.
2. To write a byte, verify that ROOM is high. Drive the low nibble for one
   clock, toggle the write strobe, and hold the data stable for four clocks;
   then repeat for the high nibble. Each byte takes ten clocks on an already
   selected port and arrives within three clocks of the second edge.
3. To read a byte, wait until HAS_BYTE is high. Sample the low nibble,
   toggle the read strobe, wait four clocks, sample the high nibble, toggle
   again, and wait four clocks. The second edge pops the byte;
   edges sampled while HAS_BYTE is low are ignored.
4. Always finish both nibbles of a transfer on the same port. The read and
   write nibble phases are independent of each other, but each phase is
   shared across ports and resets only on chip reset.

### Port 3 trace

Port 3 provides a built-in [bus recorder](../src/proteus_trace.v)
that captures pin activity without adding any states to your program. On
driven pins it records the internal driven output level, and on released
pins it records the synchronized input level. A watch mask selects which pin
transitions trigger an entry, and every recorded event captures all eight
pin levels.

| Bytes in hex | Effect |
|---|---|
| `03 mask` | Set the watch mask. The reset mask is `FF`. |
| `01` | Clear and record immediately |
| `02` | Clear and arm on the first masked change |
| `00` | Stop and preserve the buffer. STOP wins over a simultaneous event. |

For example, to capture SPI traffic on P0–P3 after RUNNING goes high, write
`03 0F 02` to port 3, run the bus transaction, and write `00` to stop. Then
read **pins, elapsed clocks** byte pairs while HAS_BYTE remains high. An
armed trigger records its first event with delta zero, and each subsequent
delta adds to the running timestamp; a delta of 255 can be a heartbeat. For
every pair, hold the old pin levels until the new timestamp.

You can update the watch mask while the recorder is armed or actively
recording. The old mask remains in effect through the clock that accepts the
new mask byte, and that clock's pin levels become the baseline for the new
mask, so an earlier transition on a newly watched pin cannot retroactively
trigger a capture, while existing buffered events and elapsed time stay
intact.

The buffer holds 32 events, and popping the delta byte of an event frees its
slot immediately. If a new event arrives when all slots are full, recording
stops cleanly to preserve a continuous prefix. Once you have drained every
event, leave port 3 selected and read `uo_out[0]` while HAS_BYTE is low: a
value of one means the capture was truncated. That sticky truncation flag
clears on `01`, `02`, or reset, and is independent of OVERFLOW. Because
internal output and synchronized input paths have different delays, trace
timestamps cannot measure analog pad propagation delay.

### Loading a program

1. Hold `rst_n` low for a few clocks with both strobes low, then release
   reset, select port 2, and wait four clocks.
2. Wait for ROOM before writing each image byte. The header byte encodes the
   machine count in bits 6–0 and a classifier-block flag in bit 7. Send 16
   configuration bytes for each machine; if bit 7 is set, follow them with
   the rule count and one `[value, mask, class]` triple per rule in priority
   order.
3. Send the row count as two bytes (low byte first), followed by eight bytes
   per row. The [loader](../src/proteus_core.v) writes each byte to its
   SRAM lane and then zeroes out all remaining unused rows, which takes up
   to 512 clocks.
4. Wait for RUNNING to go high. The first clock primes the SRAM read, and
   machine m starts at table entry m. Changing programs requires a reset,
   and after deselection the host must reload the image.

Valid [compiler output](isa.md#32-the-image) uses 1–4 machines, up to 16
rules, and up to 512 rows. For malformed images outside that contract, the
hardware still drains extra machine configurations and rule triples while
storing only the first four machines and sixteen rules, schedules slot zero
for a zero machine count, and stops loading after row 511 (leaving ROOM low
on port 2) if the row count exceeds 512.

### OVERFLOW

The sticky OVERFLOW flag stays high until chip reset. It asserts whenever a
byte is dropped, whether from a machine pushing into a full channel 1 or 2, a
host writing into a full channel 0 or 3, or a host sending extra image bytes
after loading. Always drain status channels even when protocol
data looks clean.

## The programs

Each supplied program's [source header](../bakeoff/cand_table/programs/)
documents its command format, pin assignments, and responses. The table
below summarizes the included 60 MHz images; learned peripheral replacements
follow their own [timing and reset contract](../learn/#reset-and-timing).

| Program | Protocol | Channel 2 status |
|---|---|---|
| `uart_tx_9600`, `uart_tx`, `uart_tx_921600` | 8N1 transmit at 9600, 115200 and 921600 baud | None |
| `uart_rx_9600`, `uart_rx`, `uart_rx_921600` | 8N1 receive at the same three rates | `0x01` for a frame whose stop bit is 0 |
| `uart_3m` | 8N1 both ways at once at 3 Mbaud | `0x01` for a frame whose stop bit is 0 |
| `spi_ctrl_m0`, `_m1`, `_m2`, `_m3` | SPI controller in modes 0 to 3 at 5 MHz. The clock waits for a late host | None |
| `spi_target_m0` | SPI target in mode 0 | `0x01` for each byte clocked out with none queued in time (it is `0x00`). The first byte must be in channel 0 before CS falls. A later one is not sent in its place: the chip sends `0x00` with `0x01`, and the bytes after it stay one behind, with no further status |
| `i2c_ctrl`, `i2c_ctrl_100k` | I2C controller at 400 and at 100 kHz: write, write then read, or direct read using bit 7 | `0x00` done, `0x01` NACK, `0x02` bus stuck |
| `ws2812_tx` | WS2812B and its V5: 75 clocks a bit, 282 us of latch | `0x01` each time the host was late inside a frame |
| `onewire` | 1-Wire reset, presence and Read ROM | `0x00`, then `0x00` good CRC or `0x01` bad. Or only `0x01`: no device, or a short (channel 1 may hold bytes read before it) |
| `ps2_rx` | PS/2 from a device at 10 to 16.7 kHz | `0xFF` for a wrong start, parity or stop bit, or a clock that stops for 250 us inside a frame |
| `usb_ls_tx` | Low-speed USB data with CRC-16, or one-byte handshakes | `0x01` for a packet the host was late in. It goes out with a stuffing error |
| `usb_ls_rx` | Low-speed USB data with CRC-16 or one-byte handshakes, allowing a hub's extra bit before EOP | `0x00` good or `0x01` bad, then the byte count |
| `eth10_tx` | 10 Mbit Ethernet frames, with preamble and FCS. A length of 0 is ignored. Idle link pulses about every 16 ms | `0x01` for a frame the host was late in. It goes out cut short, with a wrong FCS |
| `eth10_rx` | 10 Mbit Ethernet receive using both clock edges | `0x00` good or `0x01` bad FCS, then the length, low byte first |

### Timing and error handling

1. **UART baud limits.** Baud rate is controlled by a single constant `BIT`
   (60 MHz / baud). With one machine, the 16-bit timer supports transmit down
   to 916 baud and receive down to 1,374 baud, and the compiler rejects
   slower settings. At 921,600 baud, each bit is 65 clocks (0.16% fast).
   Except for `uart_3m` and the four-machine demo, each UART image is
   single-direction.
2. **SPI target prefetching.** The SPI target pops the next byte from channel
   0 early, as the last bit of the previous byte is sampled, so it is ready
   for the upcoming falling edge; any byte queued later waits for the
   following byte. The first byte must already be in channel 0 before CS
   falls, so finish its write by then ("The host link", item 2). A late byte
   is not substituted in place: the chip transmits `0x00` with status `0x01`,
   and subsequent bytes remain shifted one slot behind with no additional
   status bytes. A queued byte is preserved if CS rises before its first
   clock, and discarded in both directions if CS rises mid-byte.
3. **I2C controller behavior.** The controller supports single-controller
   buses with 7-bit addresses. Sending `[addr7 | 0x80, 0, read_count]` with a
   positive count on channel 0 triggers a direct read; with bit 7 clear, a
   read always sends address+W followed by a repeated START, even when the
   write count is zero. It times out if SCL stays low for 25 ms, and also
   reports `0x02` (without attempting bus recovery clocks) if SDA is low at
   START, repeated START, or STOP. Inside a data byte it does not check for a
   stuck SDA, so a low line reads as 0s and ACKs. If the host lags during a
   write, the controller stretches SCL low until the next byte arrives.
4. **WS2812 margin.** One pulse limit has only 3 ns of headroom: a 1-bit
   stays low for 583 ns, where the V5 part requires at least 580 ns and the
   original WS2812B allows at most 600 ns, so slow output edges eat directly
   into that margin. The latch time sits 2 us above the V5's 280.
5. **Four-machine demo status.** `extra/four_at_once` silently drops UART
   bytes with a 0 stop bit and malformed PS/2 frames because channel 2 is
   used for PS/2 data instead of status.
6. **Low-speed USB edge cases.** Data packets include CRC-16. One-byte
   handshakes (ACK, NAK, STALL) carry no CRC, and token CRC-5 is not
   implemented. The receiver flags seven consecutive 1s as bad and permits
   six right before EOP, matching the harness decoder. A packet with seven 1s
   terminates at EOP or once the bus stays in J for 16 bit times; a brief
   glitch to K (one clock to one bit time) on an idle bus looks like an empty
   bad packet and can swallow a real packet arriving within 16 us. Because
   the receiver tracks edges from D+ alone, it loses some packets when 75 ns
   of adjacent-edge jitter combines with a long SE0 inside transitions (above
   140 ns at 1.5% clock offset, or above 190 ns at exact rate), though either
   impairment alone at its limit and 1.5% rate error is received.
7. **Aborted USB and Ethernet sends.** If a USB or Ethernet transmission is
   cut short by a late host, the transmitter still drains and discards the
   rest of that packet or frame from the host before starting the next one.
8. **Always drain channel 2** of every program that reports status there. It
   holds only 4 bytes. Once it fills, further status bytes are dropped and
   OVERFLOW stays latched until reset.

## How to test

The main test suite loads compiled images through the chip's host pins and
exercises the protocol pins with separate peer implementations. Run it from
the repository root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
activated:

```sh
source ~/oss-cad-suite/environment
make -C test parallel SIM=verilator
make -C test i2c-commands
make -C test trace
```

The [verification guide](../test/) explains how to run Icarus, third-party
protocol drivers, mapped gate netlists, and waveform inspection. The table
below highlights representative cases from the 130 pin tests:

| Scenario | What the test requires |
|---|---|
| `uart_tx`, `uart_rx`, `uart_3m` | 8N1 at 115200 and 3 Mbaud, both ways at once at 3M, edges and senders within 2% |
| `spi_ctrl_m0`, `spi_ctrl_m3` | 5 MHz: period, phase, CS lead and trail, setup and hold; a target up to 50 ns late |
| `spi_target_m0` | A 2 MHz controller; MISO stable round the sampling edge and released with CS high |
| `i2c_ctrl` | UM10204's controller timing, clock stretching, repeated START, a NACK at each place one can come |
| `ws2812_tx` | WS2812B pulse widths and the 50 us latch |
| `onewire` | Reset, presence at both ends of its range, slot timing, and Read ROM with a good and a bad CRC-8 |
| `ps2_rx` | A device at 10, 12.5 and 16.7 kHz, and one bad parity |
| `usb_ls_tx`, `usb_ls_rx` | NRZI, stuffing, CRC-16, EOP and packet spacing; receive at 1.5% off with a device's and a host's allowed jitter |
| `eth10_tx`, `eth10_rx` | Manchester, TP_IDL, gap and FCS up to a full frame, in real time; receive at 200 ppm off with 5.5 ns of jitter |

These tests verify output-enable signals as well as pin levels, and cover
slow bus edges, stalled hosts, framing errors, timeouts, and the SRAM
delay ties. Dedicated tests also exercise indexed dispatch, host strobes, Port 3
tracing, USB handshakes, Ethernet idle link pulses, and both I²C read modes
(where `50 00 01` on channel 0 sends address+W, repeated START, and read,
while `D0 00 01` issues a direct read at the same address).

For the extended Ethernet receive sweep, run `make -C test eth-phase` from
the repository root. It transmits 60 payload bytes (0 through 59) plus FCS
across starting offsets of 0–16 ns in 1 ns steps, clock offsets of −400,
−200, 0, +200 and +400 ppm, and seven timing patterns (nominal, both
alternating polarities, four-bit groups, a post-delimiter phase step, and
two seeded random patterns) with up to ±13.5 ns of edge displacement. An
extra test verifies recovery after an idle link pulse and a frame missing
its FCS. These simulated waveforms establish a regression envelope;
electrical compliance remains untested.

Run `make -C test mutants` for lockstep cycle-model comparisons and fault
injection. The [recorded verification results](../WRITEUP.md#4-verification)
separate RTL simulation, mapped pre-layout tests, and the routed builds for
`04e6f76` and `2cae77c`.

### SpanRail blind protocol test

On 13 December 2026, a separate AI referee ran [SpanRail](../examples/spanrail/)
against a sealed test suite. The RTL and compiler stayed fixed. Our
403-row program paired with a synchronous host passed [73/73 hidden traces
on the first run](../examples/spanrail/results/result.json) in 60 MHz RTL
simulation.

One test hinges on a single clock tick: a conveyor encoder step
arriving on the exact clock a new span is committed must see the old queue,
whereas a step one tick later can trigger the camera. Proteus timestamps the
commit and drives the outputs, while the host reads encoder and
reset events via port 3 and manages the queues. Physical host timing
remains untested.

Run `LEARN_JOBS=2 make -C examples/spanrail test` to execute the 99 public
pin traces and controller tests, and `python3 -m examples.spanrail.verify`
to validate the receipts, source hashes, and rebuilt image. The private
grader traces remain sealed.

## External hardware

No board is needed to run the simulations. On the intended Tiny Tapeout setup, the
RP2350 microcontroller generates the clock and drives the host link; connect
only the protocol pins used by the active image, and add external pull-ups
for open-drain I²C and 1-Wire buses. Our Ethernet and USB simulations use
plain digital logic levels without physical transceivers.

For FPGA bring-up, the [Tang Nano 9K and Pico 2 wiring guide](../fpga/tang_nano_9k/WIRING.md)
targets a separate 27 MHz build, and physical board testing is still
pending. Because active device learning can write or erase a connected chip,
always test against a disposable, resettable target.
