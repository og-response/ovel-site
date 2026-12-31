#!/bin/sh
# Draws the film about speed in parts, some at the same time, joins them and
# writes film/web/ovel-fast.mp4 and its poster. The sound is the one already in
# that film, or the file named as the first argument.
set -e
cd "$(dirname "$0")/.."
out=target/ovel_fast
film=film/web/ovel-fast.mp4
mkdir -p "$out" .build
sound=${1:-$out/sound.m4a}
if [ $# = 0 ]; then ffmpeg -v error -y -i "$film" -map 0:a -c copy "$sound"; fi
blood build film/ovel_fast --release -o .build/ovel_fast
# First frame, last frame, moments in a frame: more where things move fast.
# The wall lives on from frame to frame, so its shot is one part.
cat > "$out/parts.txt" <<PARTS
0000 24 20
0024 48 12
0048 84 8
0084 102 24
0102 106 40
0106 110 40
0110 114 40
0114 120 40
0120 360 8
0360 480 10
0480 600 10
0600 780 10
0780 860 12
0860 940 12
0940 1020 12
1020 1200 10
1200 1320 8
1320 1440 8
1440 1455 20
1455 1470 20
1470 1520 8
1520 1600 8
1600 1680 8
PARTS
# The longest first, so that they do not end last.
{ grep '^0600' "$out/parts.txt"; grep -v '^0600' "$out/parts.txt"; } | xargs -P "${JOBS:-8}" -L 1 sh -ec '
  : > "$0/$1.rgb"
  .build/ovel_fast "$1" "$2" 1 "$3" "$0/$1.rgb"
  ffmpeg -nostdin -v error -y -f rawvideo -pix_fmt rgb24 -s 1920x1080 -r 60 -i "$0/$1.rgb" -c:v libx264rgb -preset ultrafast -qp 0 "$0/$1.mkv"
  rm "$0/$1.rgb"' "$out"
while read -r from _; do echo "file '$from.mkv'"; done < "$out/parts.txt" > "$out/join.txt"
ffmpeg -v error -y -f concat -safe 0 -i "$out/join.txt" -i "$sound" -map 0:v -map 1:a \
  -vf scale=out_color_matrix=bt709:out_range=tv,format=yuv420p -c:v libx264 -preset slow -crf 20 \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv -c:a copy -movflags +faststart "$out/film.mp4"
test "$(ffprobe -v error -select_streams v -count_packets -show_entries stream=nb_read_packets -of csv=p=0 "$out/film.mp4")" = 1680
mv "$out/film.mp4" "$film"
ffmpeg -v error -y -ss 1.2 -i "$film" -frames:v 1 -vf scale=1600:-1:flags=lanczos -q:v 4 film/web/fast.jpg
