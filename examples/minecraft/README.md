# Proteus · One clock on the trading floor

This side project lets you walk directly inside a synthesized gate-level
simulation of the single-order trading race in Minecraft Java Edition. You
have a resting 100-share buy order, you send a cancel, and the exchange
replies with sequence number 4. **Both** a fill and a cancellation use that
number, so only the event type reveals whether you own 100 shares or zero.
Inside the world, one Proteus chip schedules the two competing edges while
the second chip arbitrates the race and streams the result over UART.

![Two illuminated Proteus chips with the trading floor between them](screenshots/trading-floor.png)

## Play

On the development Mac, double-click [Play.command](Play.command), or launch
it from the repository root in a terminal:

```sh
./examples/minecraft/demo.sh play
```

That starts an isolated Fabric development client with its own game
directory so your regular Minecraft profiles and worlds stay untouched. The
first launch builds a peaceful Creative superflat world under
`examples/minecraft/local/saves/Proteus`, constructs the two chips and the
trading floor, positions you overhead, and runs the opening race; choosing
**Save and Quit** keeps both the world and the three desk settings for
future launches.

Press **T** to open chat and click **[Desk]**, **[Chips]**, **[Row 15]**,
**[Ledger]**, or **[Run]** (type `/proteus` anytime to print those links
again). Right-click blocks to toggle controls; remember that left-clicking
breaks blocks in Creative mode.

### Try four races

1. **Watch the opening tie.** MATCH and CANCEL both rise at clock +32, and
   at +36 the venue signals FILLED so you own 100 shares, while the faulty
   client that assumes sequence 4 means cancel reports zero.
2. **Flip five SRAM bits.** Click **[Row 15]**, right-click the [gold block](screenshots/row-15.png),
   and click **[Run]**. The exact same inputs now trigger CANCELED and leave
   you with zero shares (the **TIE** switch at the desk toggles the same
   policy for the next load).
3. **Shift the cancel one clock later.** Click **[Desk]**, right-click **+1**,
   and click **RUN**. Even under cancel priority, MATCH now arrives first
   and wins.
4. **Enable execution replay.** Right-click **RPL**, click **RUN**, and open
   **[Ledger]** to inspect [the UART bytes on P7](screenshots/ledger.png).
   The naive client double-counts the retransmitted fill and reports 200
   shares, while the reference client recognizes the repeated order and
   sequence and stays at 100.

![The desk after the fourth race. The three clients report 100, 0 and 200 shares.](screenshots/desk.png)

The arrival offset is CANCEL minus MATCH across −16 to +16 chip clocks
(negative means CANCEL arrives first). Each simulated clock represents
16.67 ns at Proteus's 60 MHz design target, slowed down so you can watch
signals propagate across the blocks.

| Command | What it does |
|---|---|
| `/proteus desk`, `/proteus board` | Visit the controls or event ledger |
| `/proteus view`, `/proteus row` | Fly above the chips or stand at the venue's tie rule |
| `/proteus policy fill`, `/proteus policy cancel` | Select which image to load next |
| `/proteus offset 0`, `/proteus replay off` | Restore simultaneous arrivals and disable replay |
| `/proteus run` | Reset and program both chips, then send order 7 |
| `/proteus status`, `/proteus repair` | Check the installation or restore damaged components |

To install the mod into an existing Fabric 26.3 client with Fabric API, drop
`build/proteus.jar` into its mods folder, create a **new** Creative
superflat world with commands on and structures off, and run
`/proteus build` once (it needs a clear 237 × 105 × 36-block region around
the origin; build and repair both require operator permissions, and the
automatic fly-in runs only through the separate launcher).

## What runs inside Minecraft

Under the hood, the world runs the exact single-order [Adversarial Exchange](../adversarial_exchange/).
The [Proteus compiler](../../bakeoff/cand_table/compiler.py) builds the
1,019-byte race generator and both 826-byte venue images, and [export.py](export.py)
confirms the two venue images differ only in five bits of SRAM row 15 before
translating the flattened [Tiny Tapeout top](../../src/project.v) from
[generic Yosys synthesis](../../test/synth/generic.ys) into topologically
ordered gates, rising/falling flip-flops, and SRAM ports.

Both simulated chips hold full independent state. The host sends real
nibbles through the loader, then gives the generator one offset byte and the
venue a command, order ID 7, and quantity 100. The generator drives P0 and
P1. The venue drives P2 to arm the race, P3 and P4 for the verdict, and P7
for UART. Each chip sees the other's settled output before the next rising
edge.

Each chip renders as **6,311 gates and 2,114 registers** (one block per
cell) beside two 32 × 16 walls of 512 SRAM words each. Right-click any gate
or register to inspect its wire, value, and clock, or any SRAM block to read
its 32-bit word. Across both chips, pads, bus, lamps, and controls, the
server tracks 19,405 blocks and halts a run if you break a gate until you
repair it.

Note what this simulation does and does not model: the Fabric server
evaluates the synthesized netlist in Java and maps sampled values onto
blocks arranged by logic depth (not vanilla redstone wiring or physical ASIC
routing). Signals are ideal two-state logic with functional SRAM and an
ideal digital interconnect, so it cannot measure timing slack or
metastability, and all orders are synthetic with no trading account.

## Rebuild and verify

To verify the Java gate engine without launching Minecraft, run
`./examples/minecraft/demo.sh engine`, which requires only a JDK and the HDL
tools (no Fabric, Gradle, game download, or graphical client) and runs the
same Verilator comparison as the full mod.

The tested build stack uses JDK 25, Gradle 9.5.0, Minecraft 26.3, Fabric
Loader 0.19.5, Fabric API 0.169.4+26.3, and Loom 1.17.12. The helper script
automatically reuses a sibling Minecraft lab's JDK, Gradle, and offline
cache when present (override with `MINECRAFT_LAB` pointing to its `local`
folder, or provide `java`, `javac`, and `gradle` on PATH to resolve online).
Rebuilding from RTL requires Python 3.9+, Make, and the OSS CAD Suite
(override with `OSS_CAD_SUITE` if installed outside `~/oss-cad-suite`).

```sh
./examples/minecraft/demo.sh build
./examples/minecraft/demo.sh verify
./examples/minecraft/demo.sh smoke
./examples/minecraft/demo.sh startup
```

* **build** resynthesizes the RTL, recompiles all three programs, and
  packages `examples/minecraft/build/proteus.jar` (rerun after source edits,
  since **play** reuses an existing JAR).
* **verify** rebuilds, runs exporter tests, drives the packaged JAR via
  [Probe.java](Probe.java), and uses [verify.py](verify.py) to compare every
  settled pin mask from clock −814 through +3126 against two [Verilated
  chips](../adversarial_exchange/bench.py) across all 132 sessions (33
  offsets × replay off/on × both policies), totaling 520,212 pin samples
  where only the two ties change. It steps the chips in uneven batches,
  feeds pins into the mod's UART receiver, checks all 132 byte streams,
  request/verdict clocks, and 396 client positions against the original
  Python and RTL experiment, reads back all 450 programmed SRAM rows across
  two uninterrupted runs, verifies a negative control (wrong venue image on
  a temporary classpath failing at clock +36), and records hashes of the
  JAR, inputs, and pins in `build/proteus.verified.json`.
* **smoke** rebuilds and launches a real Fabric client in a fresh directory
  under `build/` via
  [PlayTest.java](playtest/src/client/java/demo/PlayTest.java) to build the
  world, toggle controls, inspect a gate, edit row 15, and capture
  screenshots. [check_world.py](check_world.py) cross-checks six completed
  in-game races against live RTL (pin checksums, UART bytes, timing, and
  positions) and verifies ground-clearance refusal, damage interruption,
  repair, and Survival-mode flight limits.
* **startup** invokes the [normal launcher](playtest/src/client/java/demo/Play.java)
  twice in a disposable directory using [LaunchTest.java](playtest/src/client/java/demo/LaunchTest.java)
  to check the opening race, flip all three controls, reload the save, and
  confirm settings and every managed block survived (both client tests
  require a GUI session).

The mod ships the synthesized netlist and the three binary programs; the
test client, Verilator, and golden traces stay outside the release JAR. The
[screenshots](screenshots/) come from the client smoke test, while world
saves and generated build outputs stay local.
