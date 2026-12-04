#!/bin/sh
# Rebuilds profile-video-banner.gif: the top part of the profile card, with the
# TEDH intro video in the left panel and the text on the right arriving in step
# with it.
#
# Why a GIF: GitHub READMEs won't autoplay or loop an .mp4, and don't reliably
# run animations inside SVG images. A GIF is the one thing that always moves.
#
# Usage (from the repo root):
#   python3 ascii_profile.py          # writes banner/layers/*.svg
#   sh banner/build_banner.sh path/to/video.mp4
# Needs: Google Chrome (draws the SVGs) and ffmpeg (everything else).
#
# NOTE: H below must equal CUT in ascii_profile.py (where the GIF ends and the
# button strips begin).
set -e

VIDEO="$1"
OUT="profile-video-banner.gif"
FPS=12   # the intro moves fast; at 6 fps the spinning ball stutters
H=364
WORK="$(mktemp -d)"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# 1. Turn each layer SVG into a 1960x728 PNG (2x, so text stays sharp on
#    retina screens). Each is loaded through an <img> tag, the same way GitHub
#    shows images, so fonts fall back the same way.
#    --default-background-color=00000000 makes the page see-through, so the
#    text layers come out as text on nothing. "base" is the only solid one.
for L in base role name glint line1 line2 line3; do
  cp "banner/layers/$L.svg" "$WORK/"
  printf '<html><body style="margin:0"><img src="%s.svg" width="980" height="%s"></body></html>' "$L" "$H" > "$WORK/$L.html"
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 \
    --default-background-color=00000000 \
    --window-size=980,$H --screenshot="$WORK/$L.png" "file://$WORK/$L.html" 2>/dev/null
done

# 2. Build the frames and write the GIF in one ffmpeg pass. All numbers are 2x
#    pixels. Order of the stack, bottom to top: base, video, role, name, glint, sentences.
#
#    VIDEO
#    - geq: the video's background isn't pure black (about 8/255, with a faint
#      dark-red dot grid). Any pixel whose brightest channel is <=72 becomes
#      black, 72..112 fades in, brighter (the logo) is untouched. All three
#      channels scale by the same factor so TEDH red stays TEDH red.
#    - scale+crop+pad: shrink to 1152x648, trim 104px of empty background off
#      each side and 100px off the bottom (measured: across all frames the logo
#      never goes below row 545, so those rows are always black), then place
#      it on a black sheet the size of the card at x=16, y=180. That centres
#      the logo on the name vertically, and over the contribution dots.
#    - blend lighten: for every pixel, keep whichever is brighter, the card or
#      the video. The video's black lets the card's dot grid show through, so
#      there is no dark rectangle around the logo.
KEEP="clip((max(max(r(X,Y),g(X,Y)),b(X,Y))-72)/40,0,1)"

#    TEXT
#    NAME: one fixed layer, fully visible on every frame. It does not fade or
#    move (the only thing that happens to it is the glint passing over it).
#    ROLE LINE: drawn twice, a dim copy (25% opacity) that is always there and
#    a full copy that fades in on top at 0.5s over 0.6s, then out in the last
#    0.4s so the final frame matches the first. Dim-to-bright, never from
#    nothing, so a browser that shows only the first frame still shows it.
#
#    GLINT
#    A pale gold copy of the name, of which only a narrow slanted band is
#    visible, and the band travels left to right from 2.0s to 3.3s.
#    - crop: work only on the 760x300 box around the name (x=990, y=276) (faster).
#    - geq a=...: sets how see-through each pixel is. exp(-(distance/55)^2) is
#      a bell curve: 1 at the band's centre, fading to 0 about 100px either
#      side. "X-0.45*Y" slants the band. T is the time in seconds.
#      between(T,1.95,3.35) switches it off outside its run; without that a
#      sliver of the parked band showed on the first letter.
#
#    SENTENCES
#    Three sentences take turns in one slot. Each fades in and out, with a
#    short empty beat between them so two are never visible at once:
#      1: 1.5s to 4.0s    2: 4.3s to 6.8s    3: 7.1s to 9.5s
END=9.1   # the video is 9.6s; text dims again over the final 0.4s
BAND="-140+1000*clip((T-2.0)/1.3\,0\,1)"   # x position of the band's centre
turn() { echo "fade=t=in:st=$1:d=0.5:alpha=1,fade=t=out:st=$2:d=0.3:alpha=1"; }
fades() { echo "fade=t=in:st=$1:d=$2:alpha=1,fade=t=out:st=$END:d=0.4:alpha=1"; }

ffmpeg -v error -y \
  -framerate "$FPS" -loop 1 -i "$WORK/base.png" \
  -i "$VIDEO" \
  -framerate "$FPS" -loop 1 -i "$WORK/role.png" \
  -framerate "$FPS" -loop 1 -i "$WORK/name.png" \
  -framerate "$FPS" -loop 1 -i "$WORK/glint.png" \
  -framerate "$FPS" -loop 1 -i "$WORK/line1.png" \
  -framerate "$FPS" -loop 1 -i "$WORK/line2.png" \
  -framerate "$FPS" -loop 1 -i "$WORK/line3.png" \
  -filter_complex "
    [1:v] fps=$FPS, format=gbrp,
          geq=r='r(X,Y)*$KEEP':g='g(X,Y)*$KEEP':b='b(X,Y)*$KEEP',
          scale=1152:648, crop=944:548:104:0,
          pad=1960:$((H * 2)):16:180:black [vid];
    [0:v] format=gbrp [base];
    [base][vid] blend=all_mode=lighten:shortest=1 [bg];

    [2:v] format=rgba, split [r1][r2];
    [r1] colorchannelmixer=aa=0.25 [rdim];  [r2] $(fades 0.5 0.6) [rfull];
    [3:v] format=rgba [nm];
    [4:v] format=rgba, crop=760:300:990:276,
          geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*exp(-pow((X-0.45*Y-($BAND))/55\,2))*between(T\,1.95\,3.35)' [glint];
    [5:v] format=rgba, $(turn 1.5 3.7) [t1];
    [6:v] format=rgba, $(turn 4.3 6.5) [t2];
    [7:v] format=rgba, $(turn 7.1 9.2) [t3];

    [bg][rdim]  overlay=0:0:shortest=1 [s1];
    [s1][rfull] overlay=0:0:shortest=1 [s2];
    [s2][nm]    overlay=0:0:shortest=1 [s4];
    [s4][glint] overlay=990:276:shortest=1 [s5];
    [s5][t1]    overlay=0:0:shortest=1 [s6];
    [s6][t2]    overlay=0:0:shortest=1 [s7];
    [s7][t3]    overlay=0:0:shortest=1, split [a][b];

    [a] palettegen=stats_mode=full:reserve_transparent=0 [pal];
    [b][pal] paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle
  " \
  -gifflags -transdiff -loop 0 "$OUT"
#    palettegen/paletteuse: a GIF holds only 256 colours; this picks the best
#    256 from all frames. reserve_transparent=0 and -gifflags -transdiff keep
#    every pixel opaque, because GitHub showed transparent pixels as white specks.

rm -rf "$WORK"
echo "wrote $OUT ($(du -h "$OUT" | cut -f1 | tr -d ' '))"
