# Blind SPI swap · A secret you can read only once

In this blind-swap challenge, a referee secretly chooses a short message, an
unlock sequence of two to four commands, and a read opcode for a resettable
mode 0 SPI peripheral. Proteus probes the device through its pins, and the
host freezes a compiled replacement image before the referee reveals the
secret. Then we pull out the original, keep the exact same controller, and
swap Proteus in to check: **do the same bits arrive on all the same sampling
edges?**

If you want to inspect the pin captures without running a simulator,
[download the public replay](../../docs/replays/blind-swap.html) and open it
locally in a browser. Note that our [one-minute film, The Stand-In](film/),
uses a separate card whose unlocked message reads `JANE ST.` (and `KANE ST.`
after flipping one SRAM bit).

## Reproduce the public swap

Run the public rehearsal from the repository root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build)
active, using a fresh temporary directory to store the frozen receipt and
post-reveal evidence together:

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
run=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/example.json --out "$run/fast"
python3 -m learn.challenge replay "$run/fast" --exhaustive
```

Open `replay.html` inside the printed output directory and click any byte to
see the eight rising SCK edges where the controller sampled it. Every button
displays recorded RTL pin transitions, including the independent single-bit
fault run:

| View | What the public controller sees |
|---|---|
| **Locked** | Reading the message returns all `FF` |
| **After unlock** | Send `0F`, `30` and `96` in separate transactions. Send `83` and eight dummy bytes under one CS. MISO returns `FF` followed by `PROTEUS!` |
| **Read again** | The message is gone. Every byte is `FF` |
| **Flip 1 SRAM bit** | On transaction 5 the first message byte changes from `50` to `51` hex. The controller detects it |

The [public card](example.json) accepts sixteen equivalent read opcodes
(including `03` and `83`). The learner recovers four persistent modes and 24
byte-level states, compiling a **109-row image with three masked rules (901
bytes)**. At 6 MHz the unmodified controller matched 3,606 transactions,
while an empty socket failed as expected; note that delays may differ as
long as the sampled bits agree.

### Compare two ways to learn

You can cross-check the fast read-window learner against the general
classification-tree learner on the same card:

```sh
python3 -m learn.challenge demo --card examples/blind_swap/example.json --general --out "$run/general"
cmp "$run/fast/clone.bin" "$run/general/clone.bin"
```

The fast profile needed 3,328 queries, whereas the [general
learner](../../learn/) needed 64,389 without the read-window assumption. On
this card `cmp` exits silently, confirming both inference paths compiled the
exact same binary image.

### Run a fresh rehearsal

Run `python3 -m learn.challenge` for a fresh
random secret (every explicit `--out` path must be a new directory). Key
options include:

| Option | What it checks |
|---|---|
| `demo --tang` | The 27 MHz profile probes at 135 kHz and replays at 2.7 MHz. Both simulated profiles use ten chip clocks per controller SCK cycle. Board delays are unmeasured. |
| `--exhaustive` on demo or replay | Walk the reachable product of the fixture and saved RTL states including resets. The public 6 MHz run reached 809 pairs and checked 206,674 transitions and resets at one clock relationship. Exceeding the exploration limit fails the run. |
| `replay FOLDER --receipt HEX` | Load the frozen model and image without learning again. Verify the digest retained by the referee. Internal hashes alone establish only consistency. |

Inside the output folder, `datasheet.txt` summarizes the recovered commands,
`states.dot` holds the state graph, `receipt.json` hashes the frozen
artifacts, and `reveal.json` and `verification.json` log the disclosed card
and subsequent checks. The fault control requires complete pin captures of
both locked and unlocked reads with bit zero inverted in the first unlocked
message byte, failing the run on any capture error or truncated reply.

For the public image, keep SCK high and low for at least five core clocks
each, wait at least two clocks between the final SCK fall and CS rising,
hold CS high for ten clocks or more, and wait at least ten clocks after CS
falls before the first rising SCK edge. Inside a single selection, bytes can
stream back to back at 6 MHz on the 60 MHz core or 2.7 MHz on the 27 MHz
core; always check each new image's [timing limits](../../learn/#reset-and-timing).

## What the learner knows

During discovery, the [isolated learner process](../../learn/lab/jail.py)
receives only settings and two link primitives (load and exchange). It
cannot ask for the card, controller, expected outputs, or internal
peripheral state. In simulation the parent process owns the fixture; an
independently chosen device needs a separate judge.

The fast [SPI read-window learner](../../learn/host/framed.py) targets
deterministic, resettable mode 0 MSB-first SPI devices that follow a clear
framing contract: the first command byte receives a fixed MISO byte and
determines both the response and the next persistent mode; the clocks after
it only read, up to eight bytes and then constant padding; empty selections
do nothing; there are at most eight modes; and from reset, one to four
opcodes reply differently from the most common reply and together
distinguish every reachable mode.

1. Sweep all 256 single-byte opcodes from reset to locate the exceptional
   read replies.
2. From each discovered mode, issue every opcode alone, with zero padding,
   and with `A5` padding, then probe each distinguishing read independently
   afterward. Every query begins from physical nRESET, eight queries share a
   host exchange, and any new reply signature adds a mode to the
   breadth-first search.
3. Expand the mode graph into a byte-level state machine, share response
   tails with matching destinations, and compile it with the standard SPI
   generator. Freeze the binary, model, datasheet, and state graph before
   the private card is revealed.
4. For the supplied fixture, the referee exercises every opcode in every
   mode with fresh operand patterns, verifies state effects, near misses,
   and resets, and compares full controller transcripts across four fresh
   simulated board instances: original, clean clone, single-bit broken
   clone, and empty socket.

Be aware of the limits: a silent intermediate state can merge with another
mode, and arbitrary operands, writes to persistent memory, long replies,
noise, or time-varying behavior can break a learned copy. A refusal is a
valid outcome: never change the card or tune the learner after a failure,
just record it. None of these runs discovers an unknown electrical bus or
proves universal device learning.

## A live challenge with separate equipment

**Physical hardware bring-up is still pending.** The planned four-board
bench uses a Tang Nano 9K FPGA, a Pico 2 host, a disposable RP2040 Pico as
the mystery peripheral, and a second MicroPython Pico as the unchanged
controller. Only ever probe a disposable target, since the learner sends
arbitrary commands and repeatedly asserts reset. Never attach a production
device.

Keep the private card strictly on the judge's machine. Before selecting a
device, record the Git revision and the output of
`python3 -m learn.challenge fingerprint` (which hashes the learner and probe
sources), keep the controller and FPGA bitstream fixed, and verify the hash
printed during probing. Hashes provide a record when each party saves them
separately; they cannot authenticate a board.

### Judge setup

On the judge's computer, create a private directory outside the repository.
The prompt asks for a 1–8 character printable ASCII message and 2–4 distinct
key bytes followed by read, status, and clear opcodes, all distinct (leave
the hex prompt blank to randomize opcodes; the generator picks the read mask
and status values). Hand the operator **only** the printed commitment
digest, which includes a fresh 128-bit nonce:

```sh
python3 -m learn.challenge prepare "$HOME/private-spi" --choose
export PICO_SDK_PATH="$HOME/pico-sdk"
cmake -S examples/blind_swap -B "$HOME/private-spi/build" -DCARD_DIR="$HOME/private-spi" -DCMAKE_BUILD_TYPE=Release
cmake --build "$HOME/private-spi/build" --parallel 2
```

Building the target firmware requires the [Pico
SDK](https://www.raspberrypi.com/documentation/microcontrollers/c_sdk.html),
CMake, and the Arm GNU Toolchain (built locally with SDK 1.5.1 for the
default RP2040 Pico board). Flash `build/mystery.uf2` to the target Pico via
BOOTSEL while keeping the entire private folder, including the binary, away
from the learner, copy `card.json` onto the separate controller Pico, and
leave the controller at its MicroPython prompt until it is time to run
[controller.py](controller.py).

### Wiring and sequence

Wire the host nibble link and build the 27 MHz bitstream using the [Tang
Nano wiring guide](../../fpga/tang_nano_9k/WIRING.md), connecting only
GP0–15, GP18, and ground on the host Pico (disconnect any order-gate wires
or kill switch). Install [pico2_host.py](../../fpga/tang_nano_9k/pico2_host.py)
by that name and [bridge.py](bridge.py) as `main.py` on the host
Pico, and make sure the desktop Python environment has pyserial. The
controller uses [MicroPython SoftSPI](https://docs.micropython.org/en/latest/library/machine.SPI.html)
at a requested 100 kHz so both original and replacement are tested at the
same bus speed.

Power everything down before rewiring. Share a common ground and 3.3 V GPIO
levels while powering each board from its own USB connector (never connect
3.3 V regulator outputs together; see the [Pico datasheet](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf)).
Connect **only the two protocol endpoints** listed in each step below while
leaving the USB host link attached, and do not press S2 during the run.

| Signal | Referee peripheral GPIO | Tang Nano FPGA pin | Referee controller GPIO |
|---|---|---|---|
| SCK | GP2 | P0 / 25 | GP2 |
| MOSI | GP3 | P1 / 26 | GP3 |
| MISO | GP4 | P2 / 27 | GP4 |
| CS | GP5 | P3 / 28 | GP5 |
| nRESET | GP6 | P4 / 29 | GP6 |

1. **Controller to original.** Run the unmodified controller with
   `mpremote connect "$CONTROLLER" run examples/blind_swap/controller.py`
   and record its transaction count and SHA-256 transcript digest (stop if
   it fails).
2. **Proteus to original.** Disconnect the controller, power up, and load
   the Tang bitstream. On the operator's computer, set `PORT` to the host
   Pico's USB port and `COMMITMENT` to the judge's digest, then start
   probing. The isolated learner runs on the desktop while the Pico relays
   host nibbles, and only Proteus drives the SPI queries. The bridge resets
   the FPGA after probing:

   ```sh
   python3 -m learn.challenge probe --port "$PORT" --commitment "$COMMITMENT" --out learn/build/live
   ```

3. **Freeze.** Have the judge record the 64-character receipt SHA-256
   independently and set `RECEIPT` to that value; the loader rejects a blank
   or mismatched digest before touching the bridge. Inspect `datasheet.txt`
   and the inferred path before any reveal; if the learner refused, save the
   terminal output and stop.
4. **Controller to Proteus.** Power down, remove the original peripheral,
   wire the same controller to the FPGA, power up, and reload the FPGA's
   volatile SRAM. Keep the controller idle while loading the frozen clone
   with the saved receipt digest; once the loader reports RUNNING, rerun the
   exact controller command from step 1. Passing requires an identical
   transaction count **and** transcript hash, with the host sending zero SPI
   replies; save both serial logs:

   ```sh
   python3 -m learn.challenge load learn/build/live --port "$PORT" --receipt "$RECEIPT"
   ```

5. **Reveal.** The judge can now reveal `card.json`. Verify the frozen
   receipt, commitment, full model, and image in RTL simulation; this
   offline replay is a separate simulation result whose controller digest
   can be compared directly against the two hardware logs:

   ```sh
   source ~/oss-cad-suite/environment
   LEARN_JOBS=2 python3 -m learn.challenge replay learn/build/live --receipt "$RECEIPT" \
     --card card.json --exhaustive --report learn/build/live/replay.html
   ```

An independent judge can also plug in any other target and controller that
obey the read-window contract by committing to that private fixture and
comparing its before-and-after logs; the supplied post-reveal model checker
and scripted controller are specific to our card format.
