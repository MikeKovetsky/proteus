# The Stand-In

[Watch the film](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap) ·
[Change one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try) ·
[Download the matching pin replay](../../trading-floor/dist/swap-pins.html) ·
[English subtitles](../../trading-floor/dist/stand-in.en.srt)

A machine needs a discontinued chip. Can we replace it using one
working sample? The [one-minute narration](narration.txt) follows an
SPI test from discovery to replacement. The story is fictional. The
chip models, message, measured replies and failed comparison come
from the [blind swap lab](../).

The learner knows the bus, reset behavior and read-window constraints.
It never sees [this film’s card](card.json) during learning. The card is
public here so anyone can repeat the run. We picked the eight characters
and generated new commands, labels and a mask. The software chooses the
probes and builds the 109-row program. Proteus first clocks the probes,
then runs the replacement. The learner has no role during the comparison.

In simulation, send `A8`, `96` and `91` in separate transactions. The
controller reads `JANE ST.` with opcode `18`. A repeat read returns only
`FF` bytes. Alter bit zero in bank B, row 73 and `4A` becomes `4B`.
The controller detects `KANE ST.` on transaction five. Choose **After
unlock**, **Read again** and **Flip 1 SRAM bit** in the exported pin replay.

## Check the experiment

Run from the repository root with Node 22 or later. Keep the reference
card out of the learner. The lab sets up the isolated process.

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
film=examples/blind_swap/film
work=$(mktemp -d)
python3 -B -m learn.challenge demo --card "$film/card.json" --out "$work/run" --exhaustive
python3 -B "$film/check_release.py" --run "$work/run"
node "$film/capture.mjs" "$work"
```

The film run matched 3,606 controller transactions at 6 MHz. The
separate exhaustive check covered 815 reachable pairs of model and
RTL states and 208,222 transitions and resets. These counts belong
to this card and timing. The [original public card](../example.json)
has its own results.

The [release check](check_release.py) compares the recorded trace data,
controller transcript, program hash, fault and exhaustive result with the
fresh run. It also checks the displayed message bytes and that all 23
caption cues follow the narration in order. The hosted pin viewer adds
one navigation option to the offline replay. Opening it with `#fault`
selects the damaged capture immediately. To regenerate the reply arrays
and transcript from the verified viewer, run the same check with
`--write`. Use `--media` to also check the separately distributed 720p MP4.
With that file in the [site directory](../../trading-floor/README.md#the-stand-in)
and Playwright available, `CHROME_CHANNEL=chrome node examples/blind_swap/film/check_player.cjs`
checks playback, seeking, the transcript, fault and repair, and both pin
links offline at five screen widths.

[Capture](capture.mjs) checks the frozen image and replays the SPI
replacement in the gate simulator. It compares 352 sampled bits against
the lab traces across four read windows, including the damaged reply.
The lights use 4,160 gate and memory snapshots. The probe scene
re-enacts one read using recorded reply bytes. Package geometry, board
layout, probe counter animation and socket movement illustrate the
experiment. No physical board was used.

## Replay the film on IHP gates

The [testbench](replay.sv) resets the chip, loads the 901-byte program
through the nibble port and holds the host input constant. It samples
MISO as the controller raises SCK. It also checks pin ownership, the
reply during the high phase and release after deselection. There are
ten core clocks per bit. The [driver](check_gates.py) uses the existing
controller to generate requests and again to check the bytes sampled
from the gates. The expected reply goes only to the checker.

On December 14 both a fresh IHP mapping and the [routed netlist from
`60922cf`](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815)
returned the same 71,312 bits over 3,606 transactions. Each then ran
five more transactions with the changed program. The controller caught
the first error in the fifth. Together these runs take 1,383,968 core
clocks per netlist. On December 22 the [routed netlist from
`04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
gave the same result. The IHP models simulate logic without wire delays.
The [timing report](../../../WRITEUP.md#routed-checks-on-the-revised-core)
uses the extracted layout.

Use the 6 MHz film run above. Fetch the two open IHP cell models at the
version recorded in the layout artifact. The driver checks their hashes.

```sh
pdk=89d42ee6d2fd9b50b86a1aada6fee6673c3e6008
base="https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/$pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog"
for part in udp stdcell; do
    curl -fsSL "$base/sg13cmos5l_${part}.v" -o "$work/$part.v"
done
make -C test/synth ihp
python3 "$film/check_gates.py" --run "$work/run" --models "$work" \
    --netlist test/synth/build/ihp_netlist.v --capture "$work/mapped.txt"
```

For the routed check, download the `GDS_logs` artifact from the linked
run while it is available. Set `layout` to the extracted directory.
The driver identifies this specific netlist by SHA-256 and prints the
hash for any other input. For a new layout, keep its commit and artifact
ID with the log.

```sh
python3 "$film/check_gates.py" --run "$work/run" --models "$work" \
    --netlist "$layout/runs/wokwi/final/nl/tt_um_mikekovetsky_proteus.nl.v" \
    --capture "$work/routed.txt"
cmp "$work/mapped.txt" "$work/routed.txt"
python3 "$film/check_gates.py" --run "$work/run" --check-log "$work/routed.txt"
```

Use `--quick` for the opening six good transactions and the five fault
transactions. Use it again when checking a short capture. Checking a
saved log verifies its contents without running a new simulation.

## Rebuild the local film

Keep the measured Sael take outside Git. The exported `Source` directory
contains the mono 44.1 kHz recording, character alignment and local
transcript. The [edit](mix.py) uses the pauses of that specific take.
Use Python with NumPy and SciPy, Node with Playwright and Chromium,
and FFmpeg with libx264. Set `CHROME_CHANNEL=chrome` for installed Chrome.

After the capture above, set `take` to the saved `Source` directory and
`out` to a new directory. Rendering uses the shared WebGL chip model
and frame renderer from [Star Battle](../../starbattle/film/).

```sh
cp "$take/voice.wav" "$take/alignment.json" "$take/spoken.json" "$work/"
python3 -B "$film/mix.py" "$work"
ffmpeg -n -v error -i "$work/mix.wav" -c:a aac -b:a 192k -movflags +faststart "$work/mix.m4a"
python3 -B "$film/build.py" "$work"
renderer=examples/starbattle/film/render.cjs
node "$renderer" "$work/render.html" "$work" preview -1
node "$renderer" "$work/render.html" "$work" open
bash "$film/export.sh" "$work" "$out"
```

Both MP4s include the English subtitles in the picture. A separate SRT
is in `Source` for editing. No network or service keys are needed to
render from the saved take.
