#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Rebuild from the measured take. All inputs and dependencies are local.
set -euo pipefail
if [[ $# != 2 || ! -r "$1/voice.wav" || ! -r "$1/spoken.json" ]]; then
  echo "Usage: $0 directory-with-voice-and-transcript new-output-directory" >&2
  exit 2
fi
here=$(cd "$(dirname "$0")" && pwd -P)
out=$2
mkdir "$out"
work=$(mktemp -d "${TMPDIR:-/tmp}/proteus-film.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
cp "$1/voice.wav" "$1/spoken.json" "$work/"
python=${PYTHON:-python3}
node "$here/capture.cjs" "$work"
"$python" -B "$here/timing.py" "$work"
"$python" -B "$here/sound.py" "$work"
ffmpeg -v error -n -i "$work/mix.wav" -c:a aac -b:a 192k -movflags +faststart "$work/mix.m4a"
name="$out/Proteus-Star-Battle-3D"
"$python" -B "$here/build.py" "$work" "$name.html"
node "$here/verify.cjs" "$name.html"
node "$here/render.cjs" "$name.html" "$work" open
ffmpeg -v error -n -i "$work/open.mp4" -i "$work/mix.m4a" -f ffmetadata -i "$work/chapters.txt" \
  -map 0:v:0 -map 1:a:0 -map_metadata 2 -map_chapters 2 -c:v copy -c:a copy \
  -metadata:s:a:0 language=eng -metadata:s:a:0 handler_name='English narration' \
  -movie_timescale 1000 -movflags +faststart "$name.mp4"
ffmpeg -v error -n -threads 2 -i "$name.mp4" -map 0:v:0 -map 0:a:0 -map_chapters 0 \
  -vf scale=1280:720:flags=lanczos -threads 2 -c:v libx264 -preset slow -crf 19 \
  -maxrate 2200k -bufsize 4000k -c:a copy -movflags +faststart "$name-720p.mp4"
mkdir "$out/Source"
cp "$work/subtitles.srt" "$out/Source/Proteus-Star-Battle-3D.en.srt"
for file in "$name.mp4" "$name-720p.mp4"; do
  ffmpeg -v error -xerror -threads 2 -i "$file" -f null -
  ffprobe -v error -show_entries stream=codec_type,codec_name,nb_frames,duration -of compact "$file"
done
