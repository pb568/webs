#!/bin/bash
# finish.sh <job_dir> <frames_dir | video.mp4> <out.mp4> [fps]
#   frames dir (cloud CPU render, any size) -> scaled to 1080x1920 H.264 + mix.wav
#   video.mp4 (encoded on the RunPod pod, already 1080x1920) -> the picture is copied untouched, mix.wav added
# writes a temporary name until ffmpeg succeeds
set -e; J=$1; F=$2; OUT=$3; FPS=${4:-30}
N=$(python3 -c "import json;print(json.load(open('$J/scene_cfg.json'))['nframes'])"); DUR=$(python3 -c "print($N/30)")
if [ -f "$F" ]; then
  VC="-c:v copy"; [ $(stat -c %s "$F") -gt 29000000 ] && VC="-c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p"   # the store takes <= 32 MiB
  ffmpeg -v error -y -i "$F" -i $J/mix.wav -map 0:v -map 1:a $VC -c:a aac -b:a 192k -t $DUR -movflags +faststart ${OUT%.mp4}.tmp.mp4
else
  FIRST=$(ls $F/f*.jpg | head -1 | sed 's/.*f0*\([0-9]*\)\.jpg/\1/'); [ -z "$FIRST" ] && FIRST=0
  ffmpeg -v error -y -framerate $FPS -start_number $FIRST -i $F/f%04d.jpg -vf "scale=1080:1920:flags=lanczos,unsharp=5:5:0.4,format=yuv420p" \
    -c:v libx264 -preset medium -crf 20 -r $FPS $J/_video.tmp.mp4
  ffmpeg -v error -y -i $J/_video.tmp.mp4 -i $J/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -t $DUR -movflags +faststart ${OUT%.mp4}.tmp.mp4
  rm -f $J/_video.tmp.mp4
fi
mv ${OUT%.mp4}.tmp.mp4 $OUT; echo "wrote $OUT"
