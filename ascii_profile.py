#!/usr/bin/env python3
"""Terminal-style profile card for the GitHub profile README.

Writes the card as SVG files. The README shows the top half as a GIF (built by
banner/build_banner.sh, which lays the TEDH intro video over the left panel)
and the bottom half as three SVG strips so each button can have its own link.

The ASCII portrait code below is still here but no longer visible: the video
covers that panel. profile.svg keeps it in case the video is ever removed.

Regenerate:  sips -z 120 260 avatar.png -s format bmp --out small.bmp
             python3 ascii_profile.py
"""
import json
import os
import re
import struct
import urllib.request
from datetime import datetime
from html import escape

# ---------- 0. live GitHub stats (static fallback offline) ----------
USER = "Hemraj8"

def _gh(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER})
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        req.add_header("Authorization", f"Bearer {tok}")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)

try:
    u = _gh(f"https://api.github.com/users/{USER}")
    reps = _gh(f"https://api.github.com/users/{USER}/repos?per_page=100")
    joined = datetime.fromisoformat(u["created_at"].replace("Z", "+00:00"))
    STATS = {"repos": u["public_repos"], "stars": sum(r["stargazers_count"] for r in reps),
             "followers": u["followers"], "joined": joined.strftime("%B %Y")}
    print("stats:", STATS)
except Exception as e:
    print("stats fallback:", e)
    STATS = {"repos": 15, "stars": 3, "followers": 2, "joined": "June 2023"}

# ---------- contribution calendar (the green squares on my profile) ----------
# Read from the same public page GitHub uses to draw that calendar, so the card
# always agrees with the profile and needs no login token. Each day comes with
# a "level" 0-4 that GitHub has already worked out (0 = nothing, 4 = my busiest).
# If the page can't be fetched or its format changes, DAYS stays empty and the
# card is drawn without the calendar rather than failing the daily job.
from datetime import date
DAYS, YEAR_TOTAL = [], None
try:
    req = urllib.request.Request(f"https://github.com/users/{USER}/contributions",
                                 headers={"User-Agent": "profile-card"})
    page = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    for cell in re.findall(r"<td[^>]*data-date=[^>]*>", page):
        d = re.search(r'data-date="(\d{4})-(\d\d)-(\d\d)"', cell)
        lv = re.search(r'data-level="(\d)"', cell)
        if d and lv:
            DAYS.append((date(*map(int, d.groups())), int(lv.group(1))))
    DAYS.sort()
    m = re.search(r"([\d,]+)\s+contributions?\s+in the last year", page)
    YEAR_TOTAL = m.group(1) if m else None
    if len(DAYS) < 300:      # a year has ~365 cells; far fewer means the page changed
        DAYS = []
except Exception as e:
    print("calendar fallback:", e)
    DAYS = []
print(f"calendar: {len(DAYS)} days, total {YEAR_TOTAL}")

# One accent colour for the whole card: a muted gold, used sparingly (the role
# line and the main button) so it reads as an accent and not a theme.
ACCENT = "#B08D57"

# ---------- 1. read the BMP produced by sips (2x the char grid) ----------
data = open("small.bmp", "rb").read()
off = struct.unpack("<I", data[10:14])[0]
w, h = struct.unpack("<ii", data[18:26])
bpp = struct.unpack("<H", data[28:30])[0] // 8      # bytes per pixel: 3 or 4 (BGRA)
top_down = h < 0
h = abs(h)
stride = (w * bpp + 3) & ~3
rows = []
for r in range(h):
    y = r if top_down else h - 1 - r
    base = off + y * stride
    row = []
    for x in range(w):
        b, g, rr = data[base + x * bpp: base + x * bpp + 3]
        row.append((rr, g, b))
    rows.append(row)

# 2x2 box-average down to the final character grid (kills pixel speckle)
DS = 2
grid = []
for gy in range(h // DS):
    grow = []
    for gx in range(w // DS):
        ps = [rows[gy * DS + dy][gx * DS + dx] for dy in range(DS) for dx in range(DS)]
        grow.append(tuple(sum(p[i] for p in ps) // len(ps) for i in range(3)))
    grid.append(grow)
rows, h, w = grid, h // DS, w // DS

# ---------- 2. pixels -> maximal-clarity donut-ramp ASCII ----------
# The photo already carries real 3D lighting (it was shot in sunlight), so
# the pipeline focuses on tonal clarity instead of synthetic shading:
#   1. histogram-equalize the subject's tones -> every ramp character gets
#      used, so no detail is crushed into one brightness level
#   2. unsharp mask -> local contrast pop on features (jaw, collar, hairline)
import bisect

RAMP = ".,-~:;=!*#$@"          # the donut's luminance ramp, dim -> bright

def lum(px):
    return (0.2126 * px[0] + 0.7152 * px[1] + 0.0722 * px[2]) / 255

raw = [[lum(px) for px in row] for row in rows]
MASK = [[raw[y][x] > 0.03 for x in range(w)] for y in range(h)]    # background = space

subj = sorted(raw[y][x] for y in range(h) for x in range(w) if MASK[y][x])
S_LO = subj[int(len(subj) * 0.02)]
S_HI = subj[int(len(subj) * 0.98)]

def tone(v):
    """blend of histogram equalization (detail everywhere) and a plain
    contrast stretch (keeps large areas smooth)"""
    eq = bisect.bisect_right(subj, v) / len(subj)
    st = min(max((v - S_LO) / max(S_HI - S_LO, 1e-6), 0.0), 1.0)
    return 0.6 * eq + 0.4 * st

vmap = [[tone(raw[y][x]) if MASK[y][x] else 0.0 for x in range(w)] for y in range(h)]

def blur(m):
    out = []
    for y in range(h):
        row = []
        for x in range(w):
            acc = tot = 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    wt = (2 if dy == 0 else 1) * (2 if dx == 0 else 1)
                    ny, nx = min(max(y + dy, 0), h - 1), min(max(x + dx, 0), w - 1)
                    acc += m[ny][nx] * wt
                    tot += wt
            row.append(acc / tot)
        out.append(row)
    return out

base = blur(vmap)

def shaded(y, x):
    """unsharp mask: v + k*(v - blurred v) — the classic clarity operator"""
    v = vmap[y][x]
    return min(max(v + 0.55 * (v - base[y][x]), 0.0), 1.0)

def classify(y, x):
    if not MASK[y][x]:
        return " ", None, None
    s = shaded(y, x)
    ch = RAMP[min(int(s * len(RAMP)), len(RAMP) - 1)]
    # monochrome, like the terminal donut: density does the shading
    return ch, "g", "2" if s > 0.6 else "1"

# classify every cell, then smooth color families with a neighbor vote —
# a cell surrounded by mostly one family joins it (kills rainbow confetti)
cells = [[classify(y, x) for x in range(w)] for y in range(h)]

def voted(cy, cx):
    ch, fam, band = cells[cy][cx]
    if fam is None:
        return None
    votes = {}
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == dx == 0:
                continue
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and cells[ny][nx][1]:
                nf = cells[ny][nx][1]
                votes[nf] = votes.get(nf, 0) + 1
    if votes:
        top, n = max(votes.items(), key=lambda kv: kv[1])
        if top != fam and n >= 4 and votes.get(fam, 0) <= 2:
            return top
    return fam

smoothed = [[voted(cy, cx) for cx in range(w)] for cy in range(h)]

art_lines = []                 # each line: list of (class, run_of_chars)
for cy in range(h):
    runs, cur_cls, cur = [], None, ""
    for cx in range(w):
        ch, _, band = cells[cy][cx]
        fam = smoothed[cy][cx]
        key = fam + band if (ch != " " and fam) else None
        if key != cur_cls and cur:
            runs.append((cur_cls, cur)); cur = ""
        cur_cls = key
        cur += ch
    if cur:
        runs.append((cur_cls, cur))
    art_lines.append(runs)

# ---------- 3. layout: a terminal window ----------
# mac chrome; left = portrait + caption + "right now" bars;
# right = name, what I build, stack, plan line. one red accent (ACCENT).
# Card is shorter than before: with the bars, stack and stats gone there is
# less to fit, and empty height would only push the buttons away from the name.
W, H = 980, 532
TB = 46                                             # titlebar height
ART_X, ART_Y0 = 18, TB + 18
ART_W = 468                                         # bigger portrait
ART_LH = 436 / max(h, 1)                            # taller: fixes the squeeze (true aspect ~430)
ART_FS = ART_LH * 0.92
RX = 512                                            # right column x (portrait grew)
NOTE_END = W - 26

REVEAL_T0 = 0.3    # sketch-draw of the portrait starts
REVEAL_DUR = 2.2   # ...and takes this long to sweep left-to-right
T_NAME = REVEAL_T0 + REVEAL_DUR
BAR_CW = 7.2       # char width at font-size 12

def fade(t):
    return f'<animate attributeName="opacity" begin="{t:.2f}s" dur="0.4s" from="0" to="1" fill="freeze"/>'

def blink(color):
    return (f'<tspan fill="{color}">▊<animate attributeName="fill-opacity" '
            f'values="1;1;0;0" keyTimes="0;0.5;0.5;1" dur="1.1s" repeatCount="indefinite"/></tspan>')

# ---- window chrome ----
TITLEBAR = (
    f'<path d="M0 15 A15 15 0 0 1 15 0 H{W - 15} A15 15 0 0 1 {W} 15 V{TB} H0 Z" fill="#0a0a0a"/>'
    f'<line x1="0" y1="{TB}" x2="{W}" y2="{TB}" stroke="#2a2a2a" stroke-width="1"/>'
    f'<circle cx="26" cy="23" r="6" fill="#ff5f56"/>'
    f'<circle cx="46" cy="23" r="6" fill="#febc2e"/>'
    f'<circle cx="66" cy="23" r="6" fill="#28c840"/>'
    f'<text x="{W/2:.0f}" y="28" text-anchor="middle" font-size="13" fill="#6e7681">hemraj — zsh</text>'
)

# ---- right column: role, name, one line, two buttons. Nothing else. ----
# Hierarchy comes from size and weight alone (Apple's typography rule):
#   small gold role line  ->  very large name  ->  one quiet grey sentence.
# Large text gets NEGATIVE letter spacing (big letters look too far apart),
# small caps text gets POSITIVE spacing (small letters need air to stay legible).
NAME_GRADIENT = (
    # white -> grey fade across the name. userSpaceOnUse = x1/x2 are card pixels.
    f'<defs><linearGradient id="namefade" gradientUnits="userSpaceOnUse" '
    f'x1="{RX}" y1="0" x2="{RX + 330}" y2="0">'
    f'<stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#9B9B9B"/>'
    f'</linearGradient></defs>'
)
# Three separate pieces so banner/build_banner.sh can animate each on its own.
ROLE = f'<text x="{RX + 2}" y="142" font-size="13" font-weight="600" letter-spacing="3" fill="{ACCENT}">AI ENGINEER  ·  COFOUNDER, TEDH</text>'
NAME = (
    f'{NAME_GRADIENT}'
    f'<text font-size="64" font-weight="600" letter-spacing="-1.8" fill="url(#namefade)">'
    f'<tspan x="{RX - 2}" y="212">Hemraj</tspan><tspan x="{RX - 2}" y="278">Sodisetti</tspan></text>'
)
# The same name again in pale gold. The banner script shows only a narrow
# moving band of this copy on top of the white name: that band is the "glint".
GLINT = (
    f'<text font-size="64" font-weight="600" letter-spacing="-1.8" fill="#F1D9A8">'
    f'<tspan x="{RX - 2}" y="212">Hemraj</tspan><tspan x="{RX - 2}" y="278">Sodisetti</tspan></text>'
)
# Three sentences share one slot; the banner script shows them one at a time.
# Static images (profile_top.svg) show only the first.
SENTENCES = [
    "Tools change. Shipping doesn't.",
    "Models on the edge. Agents in the cloud.",
    "Hardware to software, end to end.",
]
LINES = [f'<text x="{RX + 2}" y="326" font-size="18" fill="#8b949e">{escape(t)}</text>' for t in SENTENCES]
name = ROLE + NAME + LINES[0]

# ---- contribution dots: right column, above the buttons ----
# One dot per day, one column per week (Sunday at the top), newest week on the
# right: the same arrangement as GitHub's calendar. Quiet days are a faint grey
# dot; active days are gold, larger and more solid the busier the day was.
# Sits in the right column, between the sentence and the buttons: the activity
# is mine, so it belongs with my name and not under the company logo.
# Step 7.5px makes 53 weeks span 390px, the same width as the three buttons.
CAL_X, CAL_Y, CAL_STEP = RX + 4, 380, 7.5
CAL_STYLE = {1: (1.4, 0.62), 2: (1.8, 0.78), 3: (2.2, 0.90), 4: (2.6, 1.0)}   # level: (radius, opacity)
calendar = ""
if DAYS:
    first = DAYS[0][0]
    weeks = (DAYS[-1][0] - first).days // 7 + 1
    # black sheet first, hiding the background dots here so the two don't overlap
    dots = [f'<rect x="{CAL_X - 8}" y="{CAL_Y - 8}" width="{weeks * CAL_STEP + 8}" height="{7 * CAL_STEP + 8}" fill="#000000"/>']
    for day, level in DAYS:
        n = (day - first).days               # days since the first Sunday shown
        cx, cy = round(CAL_X + (n // 7) * CAL_STEP, 1), round(CAL_Y + (n % 7) * CAL_STEP, 1)
        if level == 0:
            dots.append(f'<circle cx="{cx}" cy="{cy}" r="0.9" fill="#ffffff" fill-opacity="0.13"/>')
        else:
            r, op = CAL_STYLE[level]
            dots.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{ACCENT}" fill-opacity="{op}"/>')
    calendar = "".join(dots)

# ---- contact buttons: pill shaped, in the strip below the video ----
BTN_ICONS = json.load(open("btn_icons.json"))
BTN_H = 44
BTN_Y = 448

def envelope(color):
    return (f'<rect x="1.5" y="4" width="21" height="16" rx="2" fill="none" stroke="{color}" stroke-width="2"/>'
            f'<path d="M2 6 L12 13 L22 6" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round"/>')

def btn(x, label, icon_svg, bg, text_color):
    # width = icon area + roughly 8.6px per letter + right padding
    bw = 46 + int(len(label) * 8.6) + 22
    g = (f'<g transform="translate({x:.0f},{BTN_Y})">'
         # rx = half the height makes the ends full half circles: a "pill"
         f'<rect x="0" y="0" width="{bw}" height="{BTN_H}" rx="{BTN_H / 2:.0f}" fill="{bg}"/>'
         f'<g transform="translate(18,{BTN_H / 2 - 9}) scale(0.72)">{icon_svg}</g>'
         f'<text x="45" y="{BTN_H / 2 + 5:.0f}" font-size="15" font-weight="600" fill="{text_color}">{label}</text>'
         f'</g>')
    return g, bw

# Filled gold = the one primary action. Dark grey = the secondary one. Two
# buttons that look equally loud would make the reader choose; this doesn't.
email_btn, ew = btn(RX, "Email", envelope("#000000"), ACCENT, "#000000")
li_btn, lw = btn(RX + ew + 12, "LinkedIn",
                f'<path d="{BTN_ICONS["linkedin"]}" fill="#e6edf3"/>', "#1F1F1F", "#e6edf3")
# "arrow leaving the box" = the usual sign for a link that goes to another site
ARROW = '<path d="M7 17 L17 7 M9 7 H17 V15" fill="none" stroke="#e6edf3" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
site_btn, _ = btn(RX + ew + 12 + lw + 12, "tedh.in", ARROW, "#1F1F1F", "#e6edf3")
buttons = email_btn + li_btn + site_btn

# right-column sections are individually spaced to fill top-to-bottom (rather than
# block-shifted), so the name sits high and the buttons reach the bottom edge.
BARS_SVG = TITLEBAR + name + calendar + buttons

# ---------- 4. assemble ----------
# textLength pins each line to an exact pixel width so the layout is
# identical in every renderer regardless of which monospace font loads.
# The portrait is fully drawn; an animated clip window reveals it.
art_svg = []
for i, runs in enumerate(art_lines):
    spans = "".join(
        f'<tspan class="{cls}">{escape(txt)}</tspan>' if cls else f"<tspan>{escape(txt)}</tspan>"
        for cls, txt in runs
    )
    art_svg.append(
        f'<text x="{ART_X}" y="{ART_Y0 + i * ART_LH}" font-size="{ART_FS}" '
        f'textLength="{ART_W}" lengthAdjust="spacingAndGlyphs">{spans}</text>'
    )

STYLE = ('<style> text, tspan { white-space: pre; } .art { font-family: Menlo, Consolas, monospace; } '
         '.g2 { fill: #f0f3f6; } .g1 { fill: #97a1ad; } </style>')
# Faint dot grid over the black, so empty areas read as a surface and not a
# void. A <pattern> is a small tile (16x16 with one dot) that SVG repeats to
# fill a shape. patternUnits="userSpaceOnUse" anchors the tiles to card pixels,
# which is what keeps the dots lined up across the GIF and the three strips.
BG = (f'<rect width="{W}" height="{H}" fill="#000000" rx="15"/>'
      f'<defs><pattern id="dots" width="16" height="16" patternUnits="userSpaceOnUse">'
      f'<circle cx="8" cy="8" r="0.8" fill="#ffffff" fill-opacity="0.10"/></pattern></defs>'
      f'<rect width="{W}" height="{H}" fill="url(#dots)" rx="15"/>')
ART_GROUP = (
    f'<defs><clipPath id="reveal">'
    f'<rect x="{ART_X - 4}" y="{ART_Y0 - 16}" width="0" height="{h * ART_LH + 24:.0f}">'
    f'<animate attributeName="width" from="0" to="{ART_W + 12}" '
    f'begin="{REVEAL_T0}s" dur="{REVEAL_DUR}s" fill="freeze"/></rect>'
    f'</clipPath></defs>'
    f'<g class="art" clip-path="url(#reveal)">{"".join(art_svg)}</g>'
)
CONTENT_FULL = STYLE + BG + ART_GROUP + BARS_SVG
CONTENT_STRIP = STYLE + BG + BARS_SVG          # slices below the art don't need it

def write_svg(fname, vx, vy, vw, vh, content):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{vw}" height="{vh}" '
           f'viewBox="{vx} {vy} {vw} {vh}" '
           # System font stack: each device uses its own UI font (San Francisco on
           # Apple, Segoe UI on Windows). GitHub blocks downloaded fonts in README
           # images, so naming installed ones is the only option anyway.
           f"font-family=\"-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Segoe UI', 'Helvetica Neue', Arial, sans-serif\">{content}</svg>")
    # GitHub's image proxy does not consistently advance SVG fade animations.
    # Keep the profile UI visible immediately; the video panel animates separately.
    svg = re.sub(r'<animate\b[^>]*/>', '', svg).replace(' opacity="0"', ' opacity="1"')
    with open(fname, "w") as f:
        f.write(svg)
    print(f"{fname} written, {len(svg)/1024:.0f} KB")

# The card is served as 1 full-width image plus a bottom strip of 3 flush
# slices so each button can carry its own link (SVGs inside <img> can't).
# CUT falls on an all-black band; slice edges fall on black columns.
CUT = 364
# Second cut, between the dots and the buttons. The dots get a full-width strip
# of their own: if they shared the button slices, clicking a dot would follow
# whichever button's link happened to sit below it.
CUT2 = 436
# Slice edges sit in the middle of the 12px gaps between buttons (on black).
EB0, EB1 = RX - 10, RX + ew + 6                # email slice x-range
EB2 = RX + ew + 12 + lw + 6                    # linkedin slice ends, site slice starts
write_svg("profile.svg", 0, 0, W, H, CONTENT_FULL)
write_svg("profile_top.svg", 0, 0, W, CUT, CONTENT_FULL)
write_svg("strip_activity.svg", 0, CUT, W, CUT2 - CUT, CONTENT_STRIP)
write_svg("strip_bars.svg", 0, CUT2, EB0, H - CUT2, CONTENT_STRIP)
write_svg("strip_email.svg", EB0, CUT2, EB1 - EB0, H - CUT2, CONTENT_STRIP)
write_svg("strip_linkedin.svg", EB1, CUT2, EB2 - EB1, H - CUT2, CONTENT_STRIP)
write_svg("strip_site.svg", EB2, CUT2, W - EB2, H - CUT2, CONTENT_STRIP)
print(f"art {len(art_lines)} lines x {w} cols; strip widths "
      + ", ".join(f"{sw}/{W} = {sw / W * 100:.2f}%" for sw in (EB0, EB1 - EB0, EB2 - EB1, W - EB2)))

# Layers for the animated banner. Each is the top part of the card with only
# one thing drawn on it and nothing behind (transparent), so ffmpeg can fade
# and move the text pieces independently and stack them over the background.
# They are build inputs, not shown by the README, so banner/layers/ is gitignored.
os.makedirs("banner/layers", exist_ok=True)
for layer, content in (("base", STYLE + BG + TITLEBAR), ("role", ROLE), ("name", NAME), ("glint", GLINT),
                       ("line1", LINES[0]), ("line2", LINES[1]), ("line3", LINES[2])):
    write_svg(f"banner/layers/{layer}.svg", 0, 0, W, CUT, content)
