# Star Battle in 3D

Why does fixing a typo make a replacement chip fail its comparison? In this
one-minute narrated 3D visualization, two stars shift on the orange board
until they touch, causing both chips to emit `TWO"NOT TOUCH`. Flipping one
bit in the blue Proteus chip's SRAM makes the text read cleanly, yet causes
the pin-for-pin check to diverge at clock 129.

The film includes English narration, 24 subtitles, and 11 chapters, and its
local export ships an interactive offline HTML player. Toggle captions with
**CC** or switch to live simulation with **Try a board** (try **Touching →
Flip one bit → Restore bit → Winner**, or click squares / use arrow keys and
Space; narrow screens stack both chip replies beneath the board).

## What drives the pictures

[capture.cjs](capture.cjs) drives the [offline demo](../demo/) and samples
all 8,425 logic cells and both 512-word SRAMs during loading and across 780
puzzle latches over five boards or edits, producing 837 snapshots in total.
The 3D chip packages, cell layout, and glow are visual illustrations over a
digital simulation running at a 100 kHz puzzle clock (600 internal cycles
per puzzle clock on the 60 MHz Proteus core).

Upstream, the [discovery experiment](../discovery/) uses a gate
reconstruction, known framing, and a program template (after 2,212 pin-only
probes failed to find any winning board) to recover the rules from the gate
graph and program Proteus. Holding the undriven wire low produces the quote
in the simulated reconstruction; the blue chip view highlights the altered
memory word in bank B, which for the touching board is row 353 changing from
`0x60080822` to `0x60080820`.

In interactive mode, [live.js](live.js) runs the same simulation worker on
fresh board edits. A match covers all nine output pins across all 156 clocks
of that trial, and a rejected board can still produce a match. On other
messages the fault flips the first character, and each subsequent trial
begins from restored memory.

## Rebuild the local edition

Both the audio take and rendered outputs live outside Git. [narration.txt](narration.txt)
was voiced with the synthetic Sael voice from ElevenLabs v4, stored locally
as `voice.wav` (51.76 seconds of mono 44.1 kHz PCM) alongside `spoken.json`
(local transcript with a `text` field). Because [timing.py](timing.py) and
[sound.py](sound.py) key off pauses in that recording, a new audio take
needs updated cut points, caption timings, and sound cues.

Rebuilding requires Node 22+ with Playwright and Chromium (set
`CHROME_CHANNEL=chrome` to use installed Chrome), Python with NumPy and
SciPy, and FFmpeg with libx264. Run from the repository root with an
existing take directory and a fresh output directory:

```sh
examples/starbattle/film/export.sh "$take" "$output"
```

[export.sh](export.sh) produces a self-contained HTML player (using WebGL 2,
WebAssembly, HTML audio, and bundled Three.js and Geist assets), two MP4s
with burned-in captions (1080p and 720p at 24 fps), and a separate SRT in
`Source/`, needing no network access or API keys.

You can check the simulation capture without an audio take, and verify an
exported HTML player offline with networking disabled:

```sh
node examples/starbattle/film/capture.cjs "$(mktemp -d)"
node examples/starbattle/film/verify.cjs "$output/Proteus-Star-Battle-3D.html"
```
