#!/bin/sh
# Builds product-banner.webp: the Pico_LRS V2.0 banner shown under the profile card.
#
# How: banner/product/index.html draws the board in real 3D in a browser.
# GitHub can't run that, so this script opens the page once per frame with the
# board frozen at that moment, photographs it, and joins the photos into an
# animated WebP. WebP rather than GIF because a GIF holds only 256 colours
# (which made the dot grid coarse and the board soft) and cannot do smooth
# see-through rounded corners. WebP keeps full colour and real transparency.
#
# Usage (from the repo root):
#   sh banner/build_product.sh <model.glb> <three.js folder>
# e.g.
#   sh banner/build_product.sh path/to/picolrs-2.0.glb path/to/node_modules/three
# Neither the model nor three.js is stored in this repo; both are borrowed
# from where they already live. Needs: Google Chrome, python3, and img2webp
# (part of Google's free "webp" tools: brew install webp).
set -e

MODEL="$1"; THREE="$2"
OUT="product-banner.webp"
FRAMES=115       # 115 frames at 12 a second = one 9.6 second sway, the same
                 # length as the logo animation on the card above
FRAME_MS=83      # how long each frame shows: 1000 ms / 12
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

# 3. Photograph each frame at 2x (1960x600) so it stays sharp on retina screens.
#    --default-background-color=00000000 makes the page see-through, so the
#    area outside the banner's rounded corners comes out transparent.
#    --virtual-time-budget lets the page finish loading the model before the shot.
mkdir "$WORK/f"
i=0
while [ "$i" -lt "$FRAMES" ]; do
  "$CHROME" --headless=new --hide-scrollbars --enable-unsafe-swiftshader \
    --default-background-color=00000000 \
    --force-device-scale-factor=2 --window-size=980,300 --virtual-time-budget=12000 \
    --screenshot="$WORK/f/$(printf %03d "$i").png" \
    "http://127.0.0.1:$PORT/index.html?frame=$i&of=$FRAMES" 2>/dev/null
  i=$((i + 1))
done

# 4. Join the photos into one animated WebP that loops forever (-loop 0).
#    -lossy -q 88: allow a little invisible quality loss, which makes the file
#    several times smaller than keeping every pixel exact.
img2webp -loop 0 -lossy -q 88 -m 4 -d "$FRAME_MS" "$WORK"/f/*.png -o "$OUT" >/dev/null

echo "wrote $OUT ($(du -h "$OUT" | cut -f1 | tr -d ' '))"
