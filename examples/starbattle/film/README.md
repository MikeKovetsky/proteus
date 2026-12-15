# Star Battle in 3D

Why does fixing a typo make a chip fail? Watch two stars move on the
orange board. The stars touch, so both circuits print `TWO"NOT TOUCH`.
Change one bit in the blue chip’s memory and the message becomes easier
to read. The new answer fails the comparison at clock 129.

The one-minute film has English narration, 24 subtitles and 11 chapters.
The local export also includes an offline HTML player. Choose **CC** to
toggle captions or **Try a board** to switch from the recording to live
simulation. Try **Touching → Flip one bit → Restore bit → Winner**.
Click a square to change it. The arrow keys and Space work too.
On a narrow screen the board fills the view and the two replies appear
underneath it.

## What drives the pictures

[Capture](capture.cjs) runs the [offline demo](../demo/) and samples
the 8,425 logic cells and both 512-word memories during loading and at
each puzzle latch. Its five boards or edits cover 780 latches. Together
with the loading sequence, the film uses 837 snapshots. The 3D packages,
cell arrangement and glow are illustrations. This is a digital simulation
at a 100 kHz puzzle clock. The 60 MHz Proteus model gets 600 internal
cycles per puzzle clock.

The [host experiment](../discovery/) uses the wiring of a reconstruction,
known framing and a program template. The 2,212 attempts through the pins
alone found no winner. Software recovered the rules from the gate graph,
then programmed Proteus. In the simulated reconstruction, holding the
undriven wire low produces the quote. The picture of the blue chip
highlights the altered memory word in bank B. For the touching board,
row 353 changes from `0x60080822` to `0x60080820`.

[Live mode](live.js) runs the same worker with fresh board inputs. A
match covers all nine output pins for all 156 clocks of that trial. A
rejected board can still produce a match. For other messages, the fault
changes the first character. The next trial starts from restored memory.

## Rebuild the local edition

The source take and renders live outside Git. The [script](narration.txt)
was read by the synthetic Sael voice from ElevenLabs v4. The local take
directory contains `voice.wav` (51.76 seconds of mono 44.1 kHz PCM) and
`spoken.json` (local transcription with a `text` field). [Timing](timing.py)
and the [score](sound.py) use pauses in that recording. A different take
will need new cut points, caption times and sound cues.

Use Node 22 or later with Playwright and Chromium, a Python environment
with NumPy and SciPy, and FFmpeg with libx264. Set `CHROME_CHANNEL=chrome`
to use installed Chrome. Run from the repository root with an existing
take directory and a new output directory.

```sh
examples/starbattle/film/export.sh "$take" "$output"
```

[Export](export.sh) makes a self-contained HTML file, two MP4s with
visible subtitles (1080p and 720p at 24 fps), and a separate SRT in
`Source/`. The player uses WebGL 2, WebAssembly, an HTML audio element
and the bundled Three.js and Geist assets.
No service keys or network access are needed to rebuild or play it.

The simulation capture can be checked without a voice take. The player
test uses an already exported HTML file and disables networking.

```sh
node examples/starbattle/film/capture.cjs "$(mktemp -d)"
node examples/starbattle/film/verify.cjs "$output/Proteus-Star-Battle-3D.html"
```
