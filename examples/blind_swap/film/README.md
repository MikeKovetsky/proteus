# The Stand-In

[Watch the film](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap) ·
[Change one bit](https://proteus-trading-floor.mkovetsky.chatgpt.site/swap#try) ·
[Download the matching pin replay](../../trading-floor/dist/swap-pins.html) ·
[English subtitles](../../trading-floor/dist/stand-in.en.srt)

Can you replace a discontinued chip when all you have is one working sample?
The [one-minute narration](narration.txt) follows an SPI replacement from
probing through swap. While the framing story is fictional, the chip models,
unlocked message, measured pin replies, and single-bit fault comparison all
come directly from the [blind swap lab](../).

During learning, the software knows only the bus rules, reset behavior, and
read-window constraints; it never sees [this film's card](card.json), which
is committed here so anyone can reproduce the run. We chose the eight-byte
message and generated fresh commands, labels, and a mask. Host software
selects the probes and compiles the 109-row replacement; Proteus first
clocks the probes and later executes the standalone copy, with the learner
completely absent during controller testing.

In simulation, sending `A8`, `96`, and `91` in separate transactions unlocks
the message, so opcode `18` returns `JANE ST.` and any second read returns
only `FF` bytes. Flipping bit zero in bank B, row 73 changes `4A` to `4B`,
causing the controller to catch `KANE ST.` on transaction five. Try **After
unlock**, **Read again**, and **Flip 1 SRAM bit** in the exported pin replay
to step through each waveform.

## Check the experiment

Run the full verification and visual capture from the repository root with
Node 22 or later (the lab keeps the reference card isolated from the
learner):

```sh
source ~/oss-cad-suite/environment
export LEARN_JOBS=2
film=examples/blind_swap/film
work=$(mktemp -d)
python3 -B -m learn.challenge demo --card "$film/card.json" --out "$work/run" --exhaustive
python3 -B "$film/check_release.py" --run "$work/run"
node "$film/capture.mjs" "$work"
```

At 6 MHz, the film card matched 3,606 controller transactions, and the
exhaustive check explored 815 reachable model/RTL state pairs across 208,222
transitions and resets (note that these figures apply specifically to this
card and timing, while the [original public card](../example.json) has its
own counts).

[check_release.py](check_release.py) cross-checks the recorded traces,
controller transcript, program hash, injected fault, and exhaustive summary
against the fresh run, and also verifies the displayed message bytes and the
ordering of all 23 narration captions. The hosted pin viewer adds a `#fault`
fragment that jumps straight to the corrupted trace. Pass `--write` to
regenerate the reply arrays and transcript from the verified viewer, or
`--media` to validate the separately hosted 720p MP4 as well. Once that MP4
sits in the [site directory](../../trading-floor/README.md#the-stand-in)
with Playwright installed,
`CHROME_CHANNEL=chrome node examples/blind_swap/film/check_player.cjs`
checks playback, seeking, the transcript, fault and repair controls, and
both pin links offline across five viewport widths.

[capture.mjs](capture.mjs) validates the frozen binary and replays the SPI
replacement inside the gate simulator, matching 352 sampled bits against the
lab traces across four read windows (including the corrupted reply) and
driving the chip's internal lighting from 4,160 gate and memory snapshots.
The probe scene replays one read from recorded bytes, while package
geometry, PCB layout, probe counter animations, and socket motion are visual
illustrations. No physical board was used.

## Replay the film on IHP gates

To verify the same film program on standard-cell gates rather than RTL,
[replay.sv](replay.sv) resets the chip, shifts all 901 program bytes in
through the nibble port, holds the host input constant, and samples MISO on
every rising SCK edge at ten core clocks per bit, also checking
output-enable ownership, stability across the high clock phase, and MISO
release after CS rises. [check_gates.py](check_gates.py) invokes the
existing controller both to drive requests and to check sampled gate
replies, keeping expected bytes strictly inside the checker.

On December 14, both a freshly mapped IHP netlist and the [routed netlist
from `60922cf`](https://github.com/MikeKovetsky/proteus/actions/runs/49074110815)
returned the exact same 71,312 bits across 3,606 transactions and then
caught the one-bit fault on transaction five of a five-transaction run
(1,383,968 core clocks per netlist in total). On December 22, the [routed
netlist from `04e6f76`](https://github.com/MikeKovetsky/proteus/actions/runs/51143663515)
produced identical results. These functional IHP cell models omit wire
delays; extracted layout timing is reported in the [routed timing section](../../../WRITEUP.md#routed-checks-on-the-revised-core).

Using the 6 MHz film run above, download the two open IHP cell models at the
exact commit recorded in the layout artifact (the driver verifies their
hashes) and test the freshly mapped netlist:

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

To check the post-layout routed netlist, download the `GDS_logs` artifact
from the linked CI run while it is available and set `layout` to the
extracted directory (the driver identifies this specific netlist by SHA-256
and prints the hash for any other input; keep the commit and artifact ID
alongside the log for any newer layout):

```sh
python3 "$film/check_gates.py" --run "$work/run" --models "$work" \
    --netlist "$layout/runs/wokwi/final/nl/tt_um_mikekovetsky_proteus.nl.v" \
    --capture "$work/routed.txt"
cmp "$work/mapped.txt" "$work/routed.txt"
python3 "$film/check_gates.py" --run "$work/run" --check-log "$work/routed.txt"
```

Pass `--quick` to run only the opening six clean transactions and five fault
transactions (and pass `--quick` again when verifying a quick capture log);
checking a saved log validates its contents without re-running simulation.

## Rebuild the local film

Keep the voice recording take (`Source` directory containing the mono
44.1 kHz audio, character alignment, and local transcript) outside Git;
[mix.py](mix.py) aligns edits to the pauses of that specific Sael take.
Rendering requires Python with NumPy and SciPy, Node with Playwright and
Chromium (set `CHROME_CHANNEL=chrome` to use installed Chrome), and FFmpeg
with libx264, reusing the shared WebGL chip model and frame renderer from
[Star Battle](../../starbattle/film/).

After running the capture above, point `take` at the saved `Source` folder
and `out` at a fresh destination directory:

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

Both output MP4s burn in English subtitles (with an editable SRT kept in
`Source`), and rendering from the saved take needs no network access or API
keys.
