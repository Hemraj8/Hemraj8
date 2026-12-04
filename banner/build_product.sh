#!/bin/sh
# Builds product-banner.gif: the Pico_LRS V2.0 banner shown under the profile card.
#
# How: banner/product/index.html draws the board in real 3D in a browser.
# GitHub can't run that, so this script opens the page once per frame with the
# board frozen at that moment, photographs it, and joins the photos into a GIF.
#
# Usage (from the repo root):
#   sh banner/build_product.sh <model.glb> <three.js folder>
# e.g.
#   sh banner/build_product.sh path/to/picolrs-2.0.glb path/to/node_modules/three
# Neither the model nor three.js is stored in this repo; both are borrowed
# from where they already live. Needs: Google Chrome, ffmpeg, python3.
set -e

MODEL="$1"; THREE="$2"
OUT="product-banner.gif"
FRAMES=72        # 72 frames at 12 a second = one 6 second sway
FPS=12
PORT=8766
WORK="$(mktemp -d)"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# 1. Lay out a tiny website in a temp folder: the page, the model, three.js.
cp banner/product/index.html "$WORK/"
cp "$MODEL" "$WORK/model.glb"
ln -s "$THREE" "$WORK/three"

# 2. Serve it. A browser refuses to load a 3D model from a plain file path, so
#    the page has to come from a web server. 127.0.0.1 = this Mac only.
( cd "$WORK" && exec python3 -m http.server "$PORT" --bind 127.0.0.1 >/dev/null 2>&1 ) &
SERVER=$!
# always stop the server and clean up; "wait" keeps the shell from printing a
# "Terminated" notice for the server we stopped on purpose
trap 'kill $SERVER 2>/dev/null; wait $SERVER 2>/dev/null; rm -rf "$WORK"' EXIT
sleep 1

# 3. Photograph each frame. --force-device-scale-factor=1.5 makes each photo
#    1470x450: sharp enough at the README's width, far smaller than 2x.
#    --virtual-time-budget lets the page finish loading the model before the shot.
mkdir "$WORK/f"
i=0
while [ "$i" -lt "$FRAMES" ]; do
  "$CHROME" --headless=new --hide-scrollbars --enable-unsafe-swiftshader \
    --force-device-scale-factor=1.5 --window-size=980,300 --virtual-time-budget=12000 \
    --screenshot="$WORK/f/$(printf %03d "$i").png" \
    "http://127.0.0.1:$PORT/index.html?frame=$i&of=$FRAMES" 2>/dev/null
  i=$((i + 1))
done

# 4. Join the photos into a GIF. A GIF holds only 256 colours, so palettegen
#    picks the best 256 from these frames. Everything stays opaque
#    (reserve_transparent=0, -gifflags -transdiff): GitHub has shown
#    transparent GIF pixels as white specks before.
ffmpeg -v error -y -framerate "$FPS" -i "$WORK/f/%03d.png" \
  -filter_complex "split [a][b]; [a] palettegen=stats_mode=full:reserve_transparent=0 [pal];
                   [b][pal] paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" \
  -gifflags -transdiff -loop 0 "$OUT"

echo "wrote $OUT ($(du -h "$OUT" | cut -f1 | tr -d ' '))"
