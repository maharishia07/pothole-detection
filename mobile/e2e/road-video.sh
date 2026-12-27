#!/usr/bin/env bash
# road-video.sh <folder of photos> <out.mp4>: ten minutes of real road photos, four seconds each with a slow zoom.
# It stands in for a drive. It is not footage of one, so it says nothing about blur or accuracy while moving.
set -euo pipefail
ffmpeg -v error -y -framerate 1/4 -pattern_type glob -i "$1/*.jpg" -r 15 \
  -vf "scale=1280:960:force_original_aspect_ratio=increase,crop=1280:960,fps=15,zoompan=z='1+0.0015*mod(on,60)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1280x960:fps=15,format=yuv420p" \
  -c:v libx264 -preset veryfast "$2.once.mp4"
ffmpeg -v error -y -stream_loop -1 -i "$2.once.mp4" -t 600 -c copy "$2"
ls -lh "$2"
