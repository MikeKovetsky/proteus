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
