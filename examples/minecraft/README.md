# Proteus · One clock on the trading floor

You have a resting buy for 100 shares. You send a cancel. The exchange
reports sequence number 4. Did the trade go through?

Walk between two Proteus chips in Minecraft Java Edition. One chip
schedules the competing requests. The other accepts the order, settles
the race and serializes its answer. A fill and a cancellation **both**
use sequence 4. Look at the event type to find out what you own.

![Two illuminated Proteus chips with the trading floor between them](screenshots/trading-floor.png)

## Play

On the development Mac, double-click [Play.command](Play.command).
From a terminal at the repository root, the equivalent command is

```sh
./examples/minecraft/demo.sh play
```

The example starts a Fabric development client with a separate game
directory. The first launch creates a peaceful Creative superflat world
in `examples/minecraft/local/saves/Proteus`, builds the floor, flies you
above the two chips and runs the first race. **Save and Quit** preserves
the world and the three desk settings. Later launches open that save.
Your ordinary launcher profiles and colony worlds stay separate.

Press **T** to open chat. Click **[Desk]**, **[Chips]**, **[Row 15]**,
**[Ledger]** or **[Run]**. Type `/proteus` to bring the links back.
Right-click the controls to use them. Left-click breaks blocks in Creative.

### Try four races

1. **Watch the opening tie.** MATCH and CANCEL both rise at clock +32.
   At +36 the venue signals FILLED. You own 100 shares. The client that
   treats sequence 4 as a cancel acknowledgement reports zero.
2. **Change five bits.** Click **[Row 15]** and right-click the
   [gold block](screenshots/row-15.png). Click **[Run]**. The same
   requests now produce CANCELED. You own zero shares. The **TIE**
   control at the desk makes the same change for the next load.
3. **Delay the cancel by one clock.** Click **[Desk]**. Right-click
   **+1**, then **RUN**. MATCH wins even with cancel priority.
4. **Replay the execution.** Right-click **RPL**, then **RUN**.
   Open **[Ledger]** to see [the bytes on P7](screenshots/ledger.png).
   A client counting every execution books 200 shares. The reference
   client recognizes the repeated order and sequence. It still owns 100.

![The desk after the fourth race. The three clients report 100, 0 and 200 shares.](screenshots/desk.png)

The offset is CANCEL minus MATCH, from −16 to +16 chip clocks. A negative
offset means the cancel arrived first. One clock represents 16.67 ns at
the chip's 60 MHz design target. Game time is deliberately slower.

| Command | What it does |
|---|---|
| `/proteus desk`, `/proteus board` | Visit the controls or event ledger |
| `/proteus view`, `/proteus row` | Fly above the chips or stand at the venue's tie rule |
| `/proteus policy fill`, `/proteus policy cancel` | Select which image to load next |
| `/proteus offset 0`, `/proteus replay off` | Restore simultaneous arrivals and disable replay |
| `/proteus run` | Reset and program both chips, then send order 7 |
| `/proteus status`, `/proteus repair` | Check the installation or restore damaged components |

To use the packaged mod in an existing Fabric 26.3 installation with
Fabric API, put `build/proteus.jar` in its mods directory. Create a
**new** superflat Creative world with commands enabled and structures off.
Run `/proteus build` once. The builder checks for a clear 237 × 105
site around the origin, 36 blocks high. Build and repair require operator
permission. The automatic introduction belongs to the separate launcher.

## What runs inside Minecraft

This is the single-order [Adversarial Exchange](../adversarial_exchange/).
The [program compiler](../../bakeoff/cand_table/compiler.py) produces a
1,019-byte scheduler and two 826-byte venue images. The [exporter](export.py)
checks that the venue images differ only in five bits of SRAM row 15.
It translates the flattened [Tiny Tapeout top](../../src/project.v)
from [generic Yosys synthesis](../../test/synth/generic.ys) into gates
in dependency order, rising and falling registers, and memory ports.

Each simulated chip has its own state. The host sends real nibbles through
the loader. It gives the scheduler one offset byte and the venue a command,
order ID 7 and quantity 100. The scheduler drives P0 and P1. The exchange
drives P2 to arm the race, P3 and P4 for the verdict, and P7 for UART.
Each chip sees the other chip's settled output before the next rising edge.

Each chip has **6,311 gates and 2,114 registers**, one Minecraft block
per cell, plus two 32 × 16 walls of 512 SRAM words each. Right-click a
gate or register for its wire, value and clock, or an SRAM block for its
32-bit word. The game checks 19,405 simulation blocks across the two
chips, pads, bus, lamps and controls. Removing a gate interrupts the
run. Repair it before trying again.

The Fabric server evaluates the synthesized gates and their connections
in Java. The blocks display sampled values and expose controls. Their
placement follows logic depth, without vanilla redstone wiring or the
ASIC's physical routing. The simulator uses two-state signals, functional
SRAM and an ideal digital link. It cannot measure timing slack or
metastability. The orders are synthetic and require no trading account.

## Rebuild and verify

For a hardware review without Minecraft, run `./examples/minecraft/demo.sh engine`.
It needs the JDK and HDL tools. It compiles just the Java engine and runs
the same Verilator comparison as the full mod. There is no graphical client,
Fabric, Gradle or game download in this path.

The tested development environment uses a JDK 25, Gradle 9.5.0, Minecraft
26.3, Fabric Loader 0.19.5, Fabric API 0.169.4+26.3 and Loom 1.17.12.
The shell script uses the sibling Minecraft lab's existing JDK, Gradle
and dependency cache in offline mode when available. Set `MINECRAFT_LAB`
to its `local` directory for a different location. Otherwise provide
`java`, `javac` and `gradle` on PATH and let Gradle resolve dependencies.
Building from RTL needs Python 3.9+, Make and the OSS CAD Suite.
Set `OSS_CAD_SUITE` if it lives outside `~/oss-cad-suite`.

```sh
./examples/minecraft/demo.sh build
./examples/minecraft/demo.sh verify
./examples/minecraft/demo.sh smoke
./examples/minecraft/demo.sh startup
```

* **build** resynthesizes the chip, recompiles all three programs and
  packages the mod at `examples/minecraft/build/proteus.jar`.
  **play** reuses the packaged mod when present. Rerun **build** after
  changing source files.
* **verify** rebuilds and runs the exporter tests. A [Java probe](Probe.java)
  runs the simulator from the packaged JAR. A separate [Python check](verify.py)
  runs two full [Verilated chips](../adversarial_exchange/bench.py) and
  compares every settled pin mask from clock −814 through +3126. The grid
  covers 33 offsets, replay off and on, and both policies. That gives
  132 sessions and 520,212 samples. Only the two ties should change.
  For every race the probe advances the chips in uneven batches and
  passes the resulting pins to the game's UART receiver. The checker
  compares all 132 byte streams, the request and verdict clocks, and
  all 396 client positions with the original Python and RTL experiment.
  Two additional uninterrupted runs read back all 450 programmed SRAM
  rows across the four simulated chips.
  A negative control substitutes the wrong venue image on a temporary
  classpath and must fail at clock +36. A successful check writes
  `build/proteus.verified.json` with hashes of the JAR, inputs and pins.
* **smoke** rebuilds and launches a real Fabric client in a fresh test
  directory under `build/`. The [playtest](playtest/src/client/java/demo/PlayTest.java)
  creates a world, clicks controls, inspects a gate, changes row 15 and
  saves screenshots. The [log check](check_world.py) compares six completed
  races with live RTL by pin checksum, UART bytes, timing and positions.
  It also checks refusal on occupied ground, interruption on damage,
  repair and the flight restriction in Survival.
* **startup** uses the [normal launcher](playtest/src/client/java/demo/Play.java)
  twice in a disposable game directory. The [test](playtest/src/client/java/demo/LaunchTest.java)
  checks the opening race, changes all three controls, then reopens the
  save and verifies the settings and every managed block. Both client
  tests need a graphical session.

The mod ships the netlist and the three programs. The test client,
Verilator and expected traces stay outside the release JAR. The
[screenshots](screenshots/) are captures from the client test. World
saves and generated build outputs stay local.
