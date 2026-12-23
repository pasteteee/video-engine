#!/bin/bash
# finish.sh <name> [parts_dir]: join silent parts (if any), mix sound, mux -> out/<name>.mp4
set -e
cd "$(dirname "$0")"
N=$1; P=${2:-/mnt/project-files/explainer3d/parts}
if ls $P/${N}_p*.silent.mp4 >/dev/null 2>&1 && [ ! -f out/$N.silent.mp4 ]; then
  ls $P/${N}_p*.silent.mp4 | sort -V | sed "s#^#file '#; s#\$#'#" > out/$N.parts.txt
  ffmpeg -y -loglevel error -f concat -safe 0 -i out/$N.parts.txt -c copy out/$N.silent.mp4
  cp $P/${N}_p0.cues.json out/$N.cues.json
fi
[ -f out/$N.cues.json ] || node render.mjs scenes/$N.js --stills 0 >/dev/null
python3 audio.py out/$N.cues.json
ffmpeg -y -loglevel error -i out/$N.silent.mp4 -i out/$N.wav -map 0:v -map 1:a -c:v copy -af loudnorm=I=-15:TP=-1.5:LRA=11 -c:a aac -b:a 192k -ar 48000 -shortest -movflags +faststart out/$N.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 out/$N.mp4
