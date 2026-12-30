#!/bin/sh
# Records the app of the film into target/ovel_ui: a video of the whole monitor
# and one of each close view, all at the same time, and the track of the pointer.
set -e
cd "$(dirname "$0")/.."
out=target/ovel_ui
pipes=$(mktemp -d)
mkdir -p "$out" .build
for wall in light dark; do
  ffmpeg -v error -y -i "film/pictures/wall-$wall.jpg" -f rawvideo -pix_fmt rgb24 "$out/wall-$wall.rgb"
done
blood build film/recorder --release -o .build/recorder
pids=
for take in app:3840x2160 field:3072x2048 panel:2288x3008 dawn:2288x3008 palette:3776x2048; do
  name=${take%:*}
  mkfifo "$pipes/$name"
  ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s "${take#*:}" -r 60 -i "$pipes/$name" \
    -vf scale=out_color_matrix=bt709:out_range=tv,format=yuv444p -c:v libx264 -preset veryfast -crf 9 -g 30 \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv "$out/$name.mp4" &
  pids="$pids $!"
  if [ "$name" = app ]; then set -- "$out/track.bin"; else set --; fi
  .build/recorder "$name" "$pipes/$name" "$@" &
  pids="$pids $!"
done
for pid in $pids; do wait "$pid"; done
rm "$out"/wall-*.rgb
python3 film/room/path.py "$out/eye.bin"
cp film/fonts/Inter-ExtraBold.ttf fonts/Inter-Regular.ttf "$out/"
