# Blind SPI swap · A secret you can read only once

A referee chooses a message, a sequence of two to four commands and a
read opcode. Proteus probes a resettable mode 0 peripheral. The host
freezes a replacement before the referee reveals the answer. Now keep
the controller and swap the peripheral. **Do the same bits arrive on
all the same sampling edges?**

[Download the public replay](../../docs/replays/blind-swap.html) and open
the file locally to inspect the captures without a simulator.

The [one-minute film, The Stand-In](film/), uses a separate card.
The first read spells `JANE ST.` and the one-bit fault spells `KANE ST.`

## Reproduce the public swap

Run from the repository root with the [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build).
A fresh directory keeps the receipt and the reveal together.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
run=$(mktemp -d)
python3 -m learn.challenge demo --card examples/blind_swap/example.json --out "$run/fast"
python3 -m learn.challenge replay "$run/fast" --exhaustive
```

Open `replay.html` in the printed run folder. Select any byte to inspect
the eight rising edges on which the controller sampled it. Each button
shows captured RTL transitions, including an independent run with a fault.

| View | What the public controller sees |
|---|---|
| **Locked** | Reading the message returns all `FF` |
| **After unlock** | Send `0F`, `30` and `96` in separate transactions. Send `83` and eight dummy bytes under one CS. MISO returns `FF` followed by `PROTEUS!` |
| **Read again** | The message is gone. Every byte is `FF` |
| **Flip 1 SRAM bit** | On transaction 5 the first message byte changes from `50` to `51` hex. The controller detects it |

The [public card](example.json) accepts sixteen equivalent read opcodes,
including `03` and `83`. The learned graph has four persistent modes and
24 byte-level states. The image takes **109 rows, three masked rules and
901 bytes**. At 6 MHz the controller matched 3,606 transactions. The
empty socket also failed as expected. Delays may differ as long as the
sampled bits agree.

### Compare two ways to learn

```sh
python3 -m learn.challenge demo --card examples/blind_swap/example.json --general --out "$run/general"
cmp "$run/fast/clone.bin" "$run/general/clone.bin"
```

The fast profile asked 3,328 questions. The [general learner](../../learn/)
asked 64,389 without the read-window assumption. On this card `cmp`
succeeds silently. This is a useful way to check the optimization against
a second inference path.

### Run a fresh rehearsal

Use `python3 -m learn.challenge` for a new secret. Each explicit `--out`
must name a new directory. Useful options are listed below.

| Option | What it checks |
|---|---|
| `demo --tang` | The 27 MHz profile probes at 135 kHz and replays at 2.7 MHz. Both simulated profiles use ten chip clocks per controller SCK cycle. Board delays are unmeasured. |
| `--exhaustive` on demo or replay | Walk the reachable product of the fixture and saved RTL states including resets. The public 6 MHz run reached 809 pairs and checked 206,674 transitions and resets at one clock relationship. Exceeding the exploration limit fails the run. |
| `replay FOLDER --receipt HEX` | Load the frozen model and image without learning again. Verify the digest retained by the referee. Internal hashes alone establish only consistency. |

Read `datasheet.txt` for the inferred commands and `states.dot` for the
graph. `receipt.json` binds the frozen files. `reveal.json` and
`verification.json` record the disclosed fixture and subsequent checks.
The corruption control requires complete pin captures of the locked and
unlocked reads, with bit zero flipped in the first unlocked message byte.
A capture failure or a short reply fails the rehearsal.

For the public image, hold SCK high and low for at least five core clocks
each. After the final SCK fall, wait at least two clocks before raising
CS. Keep CS high for ten clocks or longer, then allow at least ten clocks
after selecting before the first SCK rise. Within a selection, send
consecutive bytes at 6 MHz on the 60 MHz core or 2.7 MHz on the 27 MHz
core. Check each new image’s [timing limits](../../learn/#reset-and-timing).

## What the learner knows

The [isolated process](../../learn/lab/jail.py) receives settings and two link
operations, load and exchange. It cannot ask for the card, controller, expected
answers or the peripheral's internal state. The simulator's parent process
owns the fixture. An independently chosen device requires a separate judge.

The fast [SPI read window](../../learn/host/framed.py) is for deterministic,
resettable SPI mode 0, MSB-first targets. The first command byte gets a
constant MISO byte. It chooses the response and the next persistent mode.
The following clocks only read up to eight bytes, then constant padding.
Empty selections do nothing. There may be up to eight modes. At reset, one
to four opcodes must reply differently from the most common reply. Taken
together those reads must distinguish every reachable mode.

1. Sweep all 256 commands from reset and discover the exceptional replies.
2. From every mode, try each command alone, with zero padding and with
   `A5` padding. Probe each distinguishing read independently after each
   command. Every question starts from physical nRESET. Eight questions share
   a host exchange. A new reply vector adds a mode to the breadth-first search.
3. Expand the graph into a byte machine, share response tails with matching
   destinations and compile with the normal SPI generator. Freeze the binary,
   model, datasheet and state graph before the private card is revealed.
4. For the supplied fixture, the referee exercises every opcode in every mode
   with fresh operand patterns, checks its effect, tests near misses and reset,
   and compares complete controller transcripts. The simulated original, clone,
   broken clone and empty socket each get a fresh board instance.

A silent intermediate state can merge with another mode. Arbitrary operands,
writes to retained storage, long responses, noise and time-dependent behavior
can invalidate a copy. A refusal is a result. Do not change the chosen card or
tune the learner after a failed challenge. Record the failure. No exercise here
discovers an unknown electrical bus or proves universal learning.

## A live challenge with separate equipment

**Hardware bring-up is pending.** The reference design uses a Tang Nano 9K,
a Pico 2 host, an RP2040 Pico peripheral and a separate MicroPython Pico
controller. Only probe a disposable target. The learner sends arbitrary commands
and repeatedly resets it. Never connect a production device.

Keep the private card on the judge's machine. Before choosing a device, record
the project revision and `python3 -m learn.challenge fingerprint`. The latter
hashes the learner and probe sources. Keep the judge's controller and bitstream
unchanged. Compare the printed hash during learning. Hashes provide a record
when each party saves them separately. They cannot authenticate a board.

### Judge setup

In a checkout on the judge's computer, create the private folder outside the
repository. The prompt accepts a message of 1–8 printable ASCII characters,
then 2–4 distinct key bytes followed by read, status and clear bytes, all
distinct. Leave the hex prompt empty to randomize the opcodes. The generator
chooses the read mask and status values. Give the operator **only** the
printed commitment. It includes a fresh 128-bit nonce.

```sh
python3 -m learn.challenge prepare "$HOME/private-spi" --choose
export PICO_SDK_PATH="$HOME/pico-sdk"
cmake -S examples/blind_swap -B "$HOME/private-spi/build" -DCARD_DIR="$HOME/private-spi" -DCMAKE_BUILD_TYPE=Release
cmake --build "$HOME/private-spi/build" --parallel 2
```

Build prerequisites are [Pico SDK](https://www.raspberrypi.com/documentation/microcontrollers/c_sdk.html),
CMake and Arm GNU Toolchain. The local build used SDK 1.5.1 and the default
RP2040 Pico board. Flash `build/mystery.uf2` to the peripheral using BOOTSEL.
Keep the entire private folder, including the binary, away from the learner.
Copy `card.json` to the separate controller Pico. Leave that board at its
MicroPython prompt until instructed to run [controller.py](controller.py).

### Wiring and sequence

Use the [Tang Nano wiring guide](../../fpga/tang_nano_9k/WIRING.md) for the
host nibble link and 27 MHz bitstream. Connect only GP0–15 and GP18 plus ground
on the host Pico. Disconnect the order gate and kill switch. Install
[pico2_host.py](../../fpga/tang_nano_9k/pico2_host.py) by that name and
[bridge.py](bridge.py) as `main.py` on this host. The desk computer needs
Python with pyserial. The controller uses [MicroPython SoftSPI](https://docs.micropython.org/en/latest/library/machine.SPI.html)
at a requested 100 kHz so it can check both endpoints at the same speed.

Power down before rewiring. Use common ground and compatible 3.3 V GPIO,
with separate USB supplies and no connection between regulator outputs.
See the [Pico datasheet](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf).
Connect **only the two protocol endpoints** in each row of the sequence
below. The USB host link can remain wired. Do not press S2 during the test.

| Signal | Referee peripheral GPIO | Tang Nano FPGA pin | Referee controller GPIO |
|---|---|---|---|
| SCK | GP2 | P0 / 25 | GP2 |
| MOSI | GP3 | P1 / 26 | GP3 |
| MISO | GP4 | P2 / 27 | GP4 |
| CS | GP5 | P3 / 28 | GP5 |
| nRESET | GP6 | P4 / 29 | GP6 |

1. **Controller to original.** Run the unmodified controller with
   `mpremote connect "$CONTROLLER" run examples/blind_swap/controller.py`.
   Keep its transaction count and SHA-256. Stop if it fails.
2. **Proteus to original.** Disconnect the controller. Load the Tang bitstream
   after power-up. On the operator machine, set `PORT` to the host Pico USB port
   and `COMMITMENT` to the judge's digest. Run the command below. The isolated
   learner runs on the desktop. The Pico transports host nibbles. Only Proteus
   drives the SPI questions. The bridge resets the FPGA after probing.

   ```sh
   python3 -m learn.challenge probe --port "$PORT" --commitment "$COMMITMENT" --out learn/build/live
   ```

3. **Freeze.** The judge records the receipt SHA-256 independently. Set
   `RECEIPT` to that 64-character digest. Loading requires the digest and
   rejects an empty or mismatched value before contacting the bridge.
   Inspect `datasheet.txt` and the recovered path before revealing anything.
   On a refusal, save the terminal output and stop.
4. **Controller to Proteus.** Power down, remove the original and attach the
   same controller. Reprogram volatile FPGA SRAM after power-up. Keep the
   controller idle while loading the clone with the saved receipt hash.
   After RUNNING, rerun the exact controller command from step 1. A pass
   requires identical count **and** transcript hash. The host sends no SPI
   answers. Keep both serial logs.

   ```sh
   python3 -m learn.challenge load learn/build/live --port "$PORT" --receipt "$RECEIPT"
   ```

5. **Reveal.** The judge may now disclose `card.json`. Check the locked
   receipt, commitment, complete model and image in simulation. The offline
   replay is a separate RTL result. Compare its controller digest to the
   two physical logs.

   ```sh
   source ~/oss-cad-suite/environment
   LEARN_JOBS=2 python3 -m learn.challenge replay learn/build/live --receipt "$RECEIPT" \
     --card card.json --exhaustive --report learn/build/live/replay.html
   ```

An independent judge can substitute a different target and controller under
the read-window contract. Use a commitment to that private fixture, then
compare its own before/after logs. The supplied post-reveal model checker and
scripted controller are specific to the supplied card format.
