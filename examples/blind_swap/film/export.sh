#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Assemble a local screening folder from completed captures.
set -euo pipefail
work=$1
out=$2
mkdir "$out"
name="$out/Proteus-The-Stand-In"
ffmpeg -v error -n -i "$work/open.mp4" -i "$work/mix.m4a" -f ffmetadata -i "$work/chapters.txt" \
  -map 0:v:0 -map 1:a:0 -map_metadata 2 -map_chapters 2 -c:v copy -c:a copy \
  -metadata:s:a:0 language=eng -metadata:s:a:0 handler_name='English narration' \
  -movie_timescale 1000 -movflags +faststart "$name.mp4"
mkdir "$out/Source"
cp "$work/captions.srt" "$out/Source/Proteus-The-Stand-In.en.srt"
cp "$work/voice.wav" "$work/spoken.json" "$work/alignment.json" "$out/Source/"
cp "$work/run/replay.html" "$out/Inspect-the-swap.html"
cp "$work/-1.jpg" "$out/Poster.jpg"
cp -R "$work/run" "$out/Source/run"
ffmpeg -v error -n -threads 2 -i "$name.mp4" -map 0:v:0 -map 0:a:0 -map_chapters 0 \
  -vf scale=1280:720:flags=lanczos -threads 2 -c:v libx264 -preset fast -crf 19 \
  -maxrate 2100k -bufsize 4000k -c:a copy -movflags +faststart "$name-720p.mp4"
for file in "$name.mp4" "$name-720p.mp4"; do
  ffmpeg -v error -xerror -threads 2 -i "$file" -f null -
  ffprobe -v error -show_entries stream=codec_type,codec_name,nb_frames,duration -of compact "$file"
done
