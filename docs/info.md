## How it works

Proteus runs protocol state machines from a 512×64-bit table. Load a new
image to change what the eight bidirectional pins do. The same pins can
probe a peripheral, answer as its replacement or schedule two events a
clock apart.

It can also take over from an SPI or I²C device that you have no manual for.
Host software [learns the device](../learn/) through these pins and writes a
program. Proteus runs that copy beside the original, answering on a spare
pin, and compares every bit. When the copy holds up, it
[replaces the device](../examples/blind_swap/) and answers on its own, with
no host computation in the reply path.

### The machine

Two synchronous 512×32 IHP SRAMs supply one row per clock. A row can
choose a successor, operate on two pins, move one byte, shift a bit, step
an LFSR and update counters. Two conditions select up to four successors.
Alternatively, a slice of the shift register or the first matching rule
in a 16-rule masked classifier selects up to sixteen.

One machine has 60 million turns per second at 60 MHz. Two, three or four
machines get 30, 20 or 15 million turns each. They share the table, datapath,
pins, classifier and four four-byte FIFOs. Each has its own registers,
timer, counters, pin map and CRC parameters.

See the [architecture](architecture.md), [instruction and image formats](isa.md)
and [worked UART](programming.md) to build a program.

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

Each machine can observe up to four pins and map up to four logical outputs.
Input D replaces the `rx3` condition. B can select a sample half a clock
earlier. A gated response takes at least three clocks on the default path,
including two synchronization stages and one output register.

### The host link

| Port | Host writes | Host reads |
|---:|---|---|
| 0 | Channel 0 commands or data | Channel 1 data |
| 1 | Channel 3 auxiliary input | Channel 2 status or data |
| 2 | Program image while loading | No read channel |
| 3 | Trace commands while RUNNING | Pin samples and elapsed clocks |

**Port numbers and FIFO numbers differ.** For example, send a command on
port 0 and read its channel 2 completion status on port 1. The reference
[host driver](../test/host_link.py) implements these timings in core clocks.

1. Hold both strobes low through reset. A high level at release looks like
   an edge. After changing port, wait four clocks before trusting status or data.
2. To write, check ROOM. Present the low nibble for one clock, toggle the
   write strobe, then hold the data for four clocks. Repeat for the high
   nibble. This takes ten clocks per byte on a selected port. The byte
   arrives within three clocks of the second edge.
3. To read, wait for HAS_BYTE. Sample the low nibble, toggle the read strobe,
   wait four clocks, sample the high nibble, toggle again and wait four clocks.
   The second edge pops the byte. The link ignores edges sampled while empty.
4. Complete both nibbles on one port. The read and write phases are separate
   but shared across ports. Only reset clears both phases.

### Port 3 trace

Record a transaction without adding states to its program. The
[recorder](../src/proteus_trace.v) observes output levels on driven pins
and synchronized inputs on released pins. A mask selects changes to record.
Each event retains all eight levels.

| Bytes in hex | Effect |
|---|---|
| `03 mask` | Set the watch mask. The reset mask is `FF`. |
| `01` | Clear and record immediately |
| `02` | Clear and arm on the first masked change |
| `00` | Stop and preserve the buffer. STOP wins over a simultaneous event. |

For SPI on P0–P3, write `03 0F 02` after RUNNING, exercise the bus, then
write `00`. Read pairs of **pins, elapsed clocks** while HAS_BYTE is high.
An armed trigger starts at delta zero. Add each subsequent delta to the
previous timestamp. A delta of 255 can represent a heartbeat. Hold the
old levels until the new timestamp.

You can change the mask while armed or recording. The old mask applies
through the clock that accepts the mask byte. That clock's pin levels
become the baseline for the new mask. An earlier edge on a newly watched
pin cannot trigger the recorder. The elapsed time and buffered events
survive the change.

There are 32 event slots. Popping the delta byte frees its slot immediately.
If an event cannot fit, recording stops with a continuous prefix. After
draining, leave port 3 selected and read `uo_out[0]` while HAS_BYTE is low.
One means truncated. This flag clears on `01`, `02` or reset and is separate
from OVERFLOW. Internal input and output observation delays differ, so these
timestamps cannot measure analog pad delay.

### Loading a program

1. Hold `rst_n` low for a few clocks with both strobes low. Release reset,
   select port 2 and wait four clocks.
2. Wait for ROOM before each image byte. The first byte contains the machine
   count in bits 6–0 and a rule-block flag in bit 7. Send 16 configuration
   bytes per machine. When the flag is set, send the rule count and one
   `[value, mask, class]` triple per rule in priority order.
3. Send the row count as two bytes, low first, then eight bytes per row.
   The [loader](../src/proteus_core.v) writes individual SRAM byte lanes
   and clears the remaining rows, which can take up to 512 clocks.
4. Wait for RUNNING. The first clock primes the table read. Machine m starts
   at entry m. Reset to change programs. After deselection, reload the image.

Use [compiler output](isa.md#32-the-image) with 1–4 machines, up to 16
rules and up to 512 rows. The hardware consumes extra machine configurations
and rule triples but stores only the first four configurations and sixteen
rules. A zero machine count schedules slot zero. A count above 512 rows
ends loading after row 511. ROOM then stays low on port 2. These are
loader behaviors for malformed images, outside the program contract.

### OVERFLOW

The flag stays set until reset. A push into a full channel 1 or 2, a host
write to a full channel 0 or 3, or an image byte after loading drops the
byte. Drain status even when the protocol data looks correct.

## The programs

The [source headers](../bakeoff/cand_table/programs/) specify command bytes,
pin maps and responses. The table covers the supplied 60 MHz images.
Learned devices have their own [timing and reset requirements](../learn/#reset-and-timing).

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

1. **UART rates** are one constant, `BIT` (60 MHz / baud). With one machine the 16-bit timer takes transmit down
   to 916 baud and receive down to 1,374 baud. The compiler refuses a lower rate. 921,600 baud is 65 clocks a bit,
   0.16% fast. Apart from `uart_3m` and the four-machine program, each UART image is one direction.
2. **The SPI target takes a byte from channel 0 early**, as the last bit of the byte before it is sampled, to
   have it ready for the next falling edge. A byte the host queues later waits for the byte after. The first byte
   must be in channel 0 before CS falls, so finish its write by then ("The host link", item 1). A later one is not
   sent in its place: the chip sends `0x00` with `0x01`, and the bytes after it stay one behind, with no further
   status. A byte is kept when CS rises before its first clock, and dropped, in both directions, when CS rises
   inside it.
3. **I2C is a single controller** with 7-bit addresses. For a direct read send
   `[addr7 | 0x80, 0, read_count]` with a positive count on channel 0. With bit 7 clear,
   a read still issues address+W and a repeated START, even if the write count is zero.
   It gives up on an SCL held low for 25 ms. It also gives `0x02`, and does not clock the bus free, when SDA is
   low at START, repeated START or STOP. It does not look at SDA inside a byte, where a line held low reads as 0s
   and as ACKs. While it waits for the host's next byte in a write, it holds SCL low for as long as that takes.
4. **WS2812's timing has 3 ns to spare** on one limit: a 1 is low for 583 ns, the V5 wants 580 at least and the
   first WS2812B 600 at most. A slow output edge counts against that. The latch is 2 us over the V5's 280.
5. **`extra/four_at_once`** drops a UART byte whose stop bit is 0, and a bad PS/2 frame, without a report:
   channel 2 is PS/2's data there.
6. **USB data packets use CRC-16.** One-byte handshakes such as ACK, NAK and STALL
   omit the CRC. These programs do not implement token CRC-5. Receive reports seven 1s as bad and
   accepts six just before EOP, as the harness's decoder does. A packet with seven 1s ends at its EOP, or once the
   bus has been J for 16 bit times. A glitch to K of one clock to one bit time on an idle bus reads as such a
   packet, with no bytes, and a packet that starts within 16 us after the glitch can be lost with it. Receive takes
   its edges from D+ alone, and loses some packets when 75 ns of jitter between neighbouring edges comes with a
   long SE0 inside transitions: above 140 ns at 1.5% off in rate, and above 190 ns at the exact rate. Either one,
   at its limit and 1.5% off in rate, is received.
7. **A USB or Ethernet transmitter that was cut short waits for the rest** of that packet or frame from the host,
   and drops it, before it starts the next.
8. **Read channel 2** of every program that has a status there. It holds 4 bytes. While it is full the chip
   drops the next status and sets OVERFLOW, which stays set until a reset.

## How to test

The default suite loads images through the host pins and drives the
protocol pins with separate peer implementations. Run from the repository
root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build).

```sh
source ~/oss-cad-suite/environment
make -C test parallel SIM=verilator
make -C test i2c-commands
make -C test trace
```

The [verification guide](../test/) covers Icarus, independent drivers,
mapped netlists and waveform debugging. The following are representative
checks from the 130 pin tests.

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

The tests check output enables as well as sampled levels. They exercise
slow bus edges, stalled hosts, framing faults, timeouts and the SRAM delay
ties. Separate checks cover indexed dispatch, host strobes, trace, USB
handshakes, Ethernet idle link pulses and I²C read forms. On channel 0,
`50 00 01` requests a write address followed by repeated START and read.
`D0 00 01` requests a direct read from the same address.

Run `make -C test eth-phase` from the repository root for the additional receive tests.
The sweep uses 60 payload bytes (0 through 59), FCS, offsets 0–16 ns in 1 ns steps,
−400, −200, 0, +200 and +400 ppm, and seven timing patterns. These are nominal,
both alternating polarities, groups of four bits, a step after the delimiter and
two seeded random patterns, with up to ±13.5 ns edge displacement. A separate case
tests recovery after an idle pulse and a frame missing its FCS. These simulated
waveforms establish a regression envelope. Electrical compliance remains untested.

For cycle-level comparisons run `make -C test mutants`. The
[recorded results](../WRITEUP.md#4-verification) distinguish RTL simulation,
mapped tests and the routed runs for `60922cf` and `2cae77c`.

### SpanRail blind protocol test

On 13 December 2026, a separate AI referee ran [SpanRail](../examples/spanrail/)
against a sealed test suite. The 403-row program and a synchronous host passed
[73/73 hidden traces on the first run](../examples/spanrail/results/result.json)
in 60 MHz RTL simulation. The RTL and compiler stayed fixed.

One test turns on a single clock tick. An encoder step at the instant a new
span is committed sees the old queue. A step one tick later can start the
camera. Proteus timestamps the commit and drives the outputs. The host reads
encoder and reset events through port 3 and maintains the queues. Physical
host timing remains untested.

Run `LEARN_JOBS=2 make -C examples/spanrail test` for the 99 public pin
traces and controller tests. Run `python3 -m examples.spanrail.verify` to
check the receipts, source hashes and rebuilt program. The private traces
stay sealed.

## External hardware

Simulation requires no board. On the intended Tiny Tapeout setup the
RP2350 supplies the clock and host transfers. Connect only the pins used
by the loaded image. Open-drain I²C and 1-Wire buses need pull-ups. The
Ethernet and USB tests use digital levels and omit physical transceivers.

The [Tang Nano 9K and Pico 2 bring-up guide](../fpga/tang_nano_9k/WIRING.md)
uses a separate 27 MHz build. Physical testing is pending. Active discovery
can write or erase a device, so use a disposable resettable target.
