#!/bin/zsh
# Turn rendered frames into a seamless, analog-looking loop.
# usage: post.sh <frames_dir> <fps> <loop_frames NL> <overlap OV> <out.mp4> [width]
set -e
DIR=$1; FPS=$2; NL=$3; OV=$4; OUT=$5; WIDTH=${6:-1920}
# MULT: base periods per loop for the weave/breathing (longer loops keep the same pace); CRF: file size
MULT=${MULT:-1}; CRF=${CRF:-20}
END=$((NL+OV))
# weave and exposure breathing repeat a whole number of times per loop, so the seam is invisible
W=$(echo "8*a(1)*$MULT/($NL/$FPS)" | bc -l)

# 1. seamless loop: the first OV frames crossfade from the sea's continuation (frames NL..NL+OV)
#    back into the start; the letters are identical in both, only the water differs.
# 2. analog film: halation, negative-film colour curve, vignette, a little gate weave and
#    exposure breathing. The grain is added live by the page, so it never loops and the file stays small.
ffmpeg -y -loglevel error -framerate ${FPS} -start_number 0 -i "$DIR/f_%04d.png" -filter_complex "
[0]format=gbrp,split=3[s0][s1][s2];
[s0]trim=start_frame=0:end_frame=${OV},setpts=PTS-STARTPTS[a];
[s1]trim=start_frame=${NL}:end_frame=${END},setpts=PTS-STARTPTS[b];
[s2]trim=start_frame=${OV}:end_frame=${NL},setpts=PTS-STARTPTS[rest];
[b][a]blend=all_expr='A*(1-N/${OV})+B*(N/${OV})'[x];
[x][rest]concat=n=2:v=1,format=gbrp[loop];
[loop]split[base][hl];
[hl]curves=all='0/0 0.7/0 1/1',gblur=sigma=26,colorchannelmixer=rr=1.6:gg=0.55:bb=0.15:rg=0:rb=0:gr=0:gb=0:br=0:bg=0[halo];
[base][halo]blend=all_mode=screen:all_opacity=0.6,
curves=r='0/0.045 0.25/0.26 0.5/0.53 0.8/0.82 1/0.99':g='0/0.04 0.25/0.24 0.5/0.5 0.8/0.8 1/0.97':b='0/0.07 0.25/0.25 0.5/0.47 0.8/0.77 1/0.92',
eq=saturation=1.06:brightness='0.006*sin(t*${W}*27)+0.004*sin(t*${W}*73)':eval=frame,
crop=iw-16:ih-9:'8+2.5*sin(t*${W}*4)+1.2*sin(t*${W}*13)':'4.5+2*sin(t*${W}*3+1)+1*sin(t*${W}*10)',
scale=${WIDTH}:-2:flags=lanczos,setsar=1,
vignette=angle=PI/6,
format=yuv420p[out]" -map "[out]" -c:v libx264 -preset slow -crf ${CRF} -tune film -x264-params aq-mode=3 -movflags +faststart -an "$OUT"
echo "wrote $OUT"
