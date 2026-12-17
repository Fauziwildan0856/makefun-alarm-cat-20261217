#!/usr/bin/env python3
"""The Great Unmoved -- a flat-vector editorial cartoon, drawn from scratch.

A frantic twin-bell alarm clock hauls on the cheek of a huge, blissfully
asleep orange cat. No text, letters or numerals anywhere: the clock face
carries only tick marks and hands.

Stdlib only. Renders at 2x and box-downsamples for clean anti-aliased
edges, then writes a deterministic 1024x1024 PNG.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2                      # supersample factor
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
INK = (74, 44, 26)          # warm dark-brown outline
WALL = (246, 231, 206)      # warm cream wall
WALL_BAND = (238, 217, 184)
FLOOR = (222, 184, 135)     # pale wood floor
FLOOR_LINE = (205, 164, 112)
RUG = (204, 132, 96)        # terracotta rug
RUG_EDGE = (188, 116, 82)
TEAL = (38, 140, 138)       # blanket
TEAL_DARK = (28, 112, 112)
TEAL_LIGHT = (74, 168, 164)
SHADOW = (196, 158, 112)
CAT = (243, 156, 55)        # orange cat
CAT_DARK = (214, 110, 28)   # stripes
CAT_CREAM = (255, 226, 182) # muzzle / paws
PINK = (244, 143, 177)
BLUSH = (250, 178, 146)
RED = (214, 48, 49)         # alarm clock body
RED_DARK = (178, 36, 38)
FACE = (255, 248, 230)      # clock face
BRASS = (232, 176, 64)      # bells
BRASS_DARK = (198, 140, 40)
WHITE = (255, 255, 255)
SWEAT = (110, 190, 235)
STEEL = (150, 152, 160)
MOUTH = (120, 40, 40)
TONGUE = (240, 120, 140)

buf = bytearray(W * H * 3)


# ---------------------------------------------------------------- raster
def _set_span(y, x0, x1, color):
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W - 1, x1)
    if x1 < x0:
        return
    row = y * W * 3
    r, g, b = color
    seg = bytes((r, g, b)) * (x1 - x0 + 1)
    buf[row + x0 * 3: row + (x1 + 1) * 3] = seg


def fill_poly(points, color):
    """Scanline even-odd polygon fill; points in 1024-space."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y_lo = max(0, int(math.floor(min(ys))))
    y_hi = min(H - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y_lo, y_hi + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _set_span(y, int(math.ceil(xs[i] - 0.5)),
                      int(math.floor(xs[i + 1] - 0.5)), color)


def ellipse_pts(cx, cy, rx, ry, rot=0.0, seg=72):
    cr, sr = math.cos(rot), math.sin(rot)
    out = []
    for i in range(seg):
        a = 2.0 * math.pi * i / seg
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    return out


def ellipse(cx, cy, rx, ry, color, rot=0.0):
    fill_poly(ellipse_pts(cx, cy, rx, ry, rot), color)


def outlined_ellipse(cx, cy, rx, ry, color, rot=0.0, ow=6.0):
    ellipse(cx, cy, rx + ow, ry + ow, INK, rot)
    ellipse(cx, cy, rx, ry, color, rot)


def grow_poly(points, amount):
    """Push every vertex away from the centroid (cheap outline)."""
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    out = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy) or 1.0
        out.append((x + dx / d * amount, y + dy / d * amount))
    return out


def poly(points, color, ow=0.0):
    if ow:
        fill_poly(grow_poly(points, ow), INK)
    fill_poly(points, color)


def capsule(p1, p2, width, color):
    """Thick line with round caps, as a polygon."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    d = math.hypot(dx, dy) or 1.0
    ux, uy = dx / d, dy / d
    px, py = -uy, ux
    r = width / 2.0
    pts = []
    for i in range(9):                      # cap around p2
        a = math.pi * i / 8.0
        pts.append((p2[0] + r * (px * math.cos(a) + ux * math.sin(a)),
                    p2[1] + r * (py * math.cos(a) + uy * math.sin(a))))
    for i in range(9):                      # cap around p1
        a = math.pi * i / 8.0
        pts.append((p1[0] + r * (-px * math.cos(a) - ux * math.sin(a)),
                    p1[1] + r * (-py * math.cos(a) - uy * math.sin(a))))
    fill_poly(pts, color)


def polyline(points, width, color):
    for a, b in zip(points, points[1:]):
        capsule(a, b, width, color)


def arc(cx, cy, r, a0, a1, width, color, ry=None):
    ry = r if ry is None else ry
    steps = max(8, int(abs(a1 - a0) * r / 6))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    polyline(pts, width, color)


def rounded_rect(x0, y0, x1, y1, r, color, ow=0.0):
    def shape(pad):
        pts = []
        for cx, cy, a0 in ((x1 - r, y0 + r, -math.pi / 2),
                           (x1 - r, y1 - r, 0.0),
                           (x0 + r, y1 - r, math.pi / 2),
                           (x0 + r, y0 + r, math.pi)):
            for i in range(13):
                a = a0 + (math.pi / 2) * i / 12
                pts.append((cx + (r + pad) * math.cos(a),
                            cy + (r + pad) * math.sin(a)))
        return pts
    if ow:
        fill_poly(shape(ow), INK)
    fill_poly(shape(0), color)


def rotate(points, cx, cy, ang):
    cr, sr = math.cos(ang), math.sin(ang)
    return [(cx + (x - cx) * cr - (y - cy) * sr,
             cy + (x - cx) * sr + (y - cy) * cr) for x, y in points]


def drop(cx, cy, s, ang, color):
    """A sweat teardrop, tip pointing along ang."""
    pts = []
    for i in range(25):
        a = 2.0 * math.pi * i / 24
        # teardrop: radius shrinks toward the tip (a = -pi/2)
        rr = s * (0.55 + 0.45 * math.sin(a))
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a) - s * 0.2))
    fill_poly(rotate(pts, cx, cy, ang), color)


# ---------------------------------------------------------------- scene
def draw_room():
    fill_poly([(0, 0), (SIZE, 0), (SIZE, 716), (0, 716)], WALL)
    # round window: crescent moon and stars -- it is still night out there
    ellipse(158, 196, 112, 112, INK)
    ellipse(158, 196, 104, 104, (43, 58, 102))
    ellipse(186, 172, 44, 44, (250, 224, 150))
    ellipse(208, 158, 40, 40, (43, 58, 102))
    for sx, sy, s in ((96, 140, 11), (118, 252, 9), (226, 262, 10),
                      (84, 206, 7)):
        poly([(sx, sy - s), (sx + s * 0.32, sy - s * 0.32), (sx + s, sy),
              (sx + s * 0.32, sy + s * 0.32), (sx, sy + s),
              (sx - s * 0.32, sy + s * 0.32), (sx - s, sy),
              (sx - s * 0.32, sy - s * 0.32)], (250, 224, 150))
    capsule((158, 100), (158, 292), 9, INK)
    capsule((62, 196), (254, 196), 9, INK)
    fill_poly([(0, 716), (SIZE, 716), (SIZE, SIZE), (0, SIZE)], FLOOR)
    fill_poly([(0, 700), (SIZE, 700), (SIZE, 716), (0, 716)], WALL_BAND)
    for y in (790, 872, 954):               # floor boards
        capsule((0, y), (SIZE, y), 4, FLOOR_LINE)
    ellipse(512, 888, 478, 108, RUG_EDGE)   # rug
    ellipse(512, 884, 462, 100, RUG)
    # soft shadows
    ellipse(672, 884, 330, 52, SHADOW)
    ellipse(212, 856, 150, 34, SHADOW)
    # teal blanket the cat loafs on
    rounded_rect(348, 706, 996, 908, 46, TEAL, ow=6)
    rounded_rect(348, 706, 996, 748, 46, TEAL_LIGHT)
    fill_poly([(348, 748), (996, 748), (996, 760), (348, 760)], TEAL)
    for x in (470, 610, 750, 880):          # blanket fold seams
        capsule((x, 768), (x - 14, 892), 5, TEAL_DARK)


def draw_cat():
    # ---- outlines first, then fills, so head/body merge into one silhouette
    ellipse(695, 655, 311, 206, INK)                          # body outline
    ellipse(480, 560, 154, 154, INK)                          # head outline
    ear_up = [(372, 478), (408, 338), (478, 442)]
    ear_flop = [(548, 438), (662, 468), (572, 552)]
    poly(ear_up, INK, ow=7)

    ellipse(695, 655, 305, 200, CAT)                          # body
    ellipse(480, 560, 148, 148, CAT)                          # head
    poly(ear_up, CAT)
    poly([(396, 452), (414, 382), (452, 436)], PINK)         # inner ear
    # flopped ear drawn over the body so its silhouette reads
    poly(ear_flop, CAT, ow=6)
    poly([(566, 464), (626, 480), (574, 524)], PINK)

    # tail curled around the front of the body, on the blanket
    tail = [(872 + 88 * math.cos(a), 786 + 62 * math.sin(a))
            for a in [math.radians(d) for d in range(-168, 46, 8)]]
    polyline(tail, 56, INK)
    polyline(tail, 44, CAT)
    for deg in (-128, -92, -56):
        a = math.radians(deg)
        capsule((872 + 66 * math.cos(a), 786 + 44 * math.sin(a)),
                (872 + 110 * math.cos(a), 786 + 80 * math.sin(a)),
                14, CAT_DARK)

    # back stripes following the body's curve
    for x, top in ((628, 474), (712, 460), (796, 466), (872, 496)):
        arc(x, top + 118, 118, -math.pi / 2 - 0.24, -math.pi / 2 + 0.24,
            15, CAT_DARK)
    # forehead stripes
    for dx in (-34, 0, 34):
        capsule((480 + dx, 428), (480 + dx, 462), 11, CAT_DARK)

    # muzzle, nose, blissful closed eyes, tiny smile
    ellipse(452, 632, 98, 64, CAT_CREAM)
    ellipse(356, 598, 30, 18, BLUSH)                          # blush
    ellipse(566, 598, 30, 18, BLUSH)
    poly([(434, 598), (470, 598), (452, 622)], PINK, ow=3)   # nose
    arc(452, 622, 26, math.radians(15), math.radians(85), 7, INK)
    arc(452, 622, 26, math.radians(95), math.radians(165), 7, INK)
    arc(392, 548, 30, math.radians(200), math.radians(340), 10, INK)  # eyes
    arc(512, 548, 30, math.radians(200), math.radians(340), 10, INK)
    for sx in (366, 538):                                     # lashes
        capsule((sx, 540), (sx - 12 if sx < 480 else sx + 12, 528), 7, INK)
    for side in (-1, 1):                                      # whiskers
        for i, dy in enumerate((-14, 2, 18)):
            capsule((452 + side * 78, 622 + dy),
                     (452 + side * 168, 610 + dy * 2), 5, INK)

    # front paw stretched out on the blanket
    outlined_ellipse(468, 812, 104, 40, CAT_CREAM, rot=math.radians(-4))
    for dx in (-52, -18, 16):
        capsule((468 + dx, 792), (468 + dx, 822), 6, INK)
    # snooze paw pressed over the near ear, squashing the nearest bell
    outlined_ellipse(370, 446, 58, 35, CAT_CREAM, rot=math.radians(-30))
    for t in (-0.45, 0.0, 0.45):
        bx = 370 + 40 * math.cos(math.radians(-30)) - 24 * t
        by = 446 + 40 * math.sin(math.radians(-30)) - 14 * t
        capsule((bx, by), (bx - 13, by - 16), 6, INK)

    # sleep bubbles drifting up (no letters, just bubbles)
    for cx, cy, r in ((612, 408, 17), (660, 348, 25), (722, 272, 36)):
        ellipse(cx, cy, r, r, INK)
        ellipse(cx, cy, r - 5, r - 5, WALL)
        ellipse(cx - r * 0.35, cy - r * 0.35, r * 0.22, r * 0.22, WHITE)


def draw_clock():
    # The whole clock leans back against the pull; draw it in local
    # coordinates, then rotate every shape about its foot contact point.
    ang = math.radians(-11)
    px, py = 232, 840

    def R(points):
        return rotate(points, px, py, ang)

    def rell(cx, cy, rx, ry, color, rot=0.0):
        fill_poly(R(ellipse_pts(cx, cy, rx, ry, rot)), color)

    def rline(p1, p2, w, color):
        capsule(R([p1])[0], R([p2])[0], w, color)

    cx, cy, r = 232, 602, 112          # body centre / radius (local)

    # skid marks on the floor (world space, behind the feet)
    for i, y in enumerate((850, 868, 886)):
        capsule((34 + i * 16, y), (124 + i * 10, y), 6, FLOOR_LINE)

    # legs, braced and skidding
    rline((182, 690), (152, 806), 17, INK)
    rline((182, 690), (152, 806), 10, RED_DARK)
    rline((282, 690), (314, 806), 17, INK)
    rline((282, 690), (314, 806), 10, RED_DARK)
    rell(146, 812, 30, 13, INK)
    rell(146, 810, 26, 10, RED_DARK)
    rell(320, 812, 30, 13, INK)
    rell(320, 810, 26, 10, RED_DARK)

    # bell stalks + hammer
    rline((184, 528), (150, 488), 13, INK)
    rline((280, 528), (314, 488), 13, INK)
    rline((232, 492), (232, 450), 11, INK)
    rell(232, 442, 18, 18, INK)
    rell(232, 442, 13, 13, STEEL)

    # bells (brass, tilted outward) with motion arcs
    for bx, tilt in ((140, -0.58), (324, 0.58)):
        rell(bx, 468, 80, 58, INK, rot=tilt)
        rell(bx, 468, 73, 51, BRASS, rot=tilt)
        rell(bx, 468, 73, 20, BRASS_DARK, rot=tilt)
    for bx, a0 in ((140, math.radians(150)), (324, math.radians(-30))):
        for rr in (96, 118):
            pts = [(bx + rr * math.cos(a0 + t), 468 + rr * 0.78 * math.sin(a0 + t))
                   for t in (i * 0.09 for i in range(9))]
            polyline(R(pts), 8, INK)

    # body + face
    rell(cx, cy, r + 7, r + 7, INK)
    rell(cx, cy, r, r, RED)
    rell(cx, cy, 87, 87, INK)
    rell(cx, cy, 82, 82, FACE)

    # tick marks only -- no numerals
    for i in range(12):
        a = math.radians(i * 30)
        rline((cx + 66 * math.cos(a), cy + 66 * math.sin(a)),
              (cx + 77 * math.cos(a), cy + 77 * math.sin(a)), 7, INK)

    # hands: hour toward 4, minute straight up -- wake-up o'clock
    for deg, length, w in ((30, 46, 13), (-90, 64, 10)):
        a = math.radians(deg)
        rline((cx, cy), (cx + length * math.cos(a), cy + length * math.sin(a)),
              w, INK)
    rell(cx, cy, 11, 11, INK)

    # straining face: squeezed-shut eyes, wide yelling mouth
    for ex, sgn in ((198, 1), (266, -1)):
        rline((ex - 15 * sgn, cy - 50), (ex + 13 * sgn, cy - 37), 9, INK)
        rline((ex - 15 * sgn, cy - 24), (ex + 13 * sgn, cy - 37), 9, INK)
    rell(cx, cy + 46, 25, 34, INK)
    rell(cx, cy + 46, 20, 29, MOUTH)
    rell(cx, cy + 63, 14, 11, TONGUE)

    # sweat flying off (world space, clear of the bells)
    for sx, sy, s, a in ((56, 548, 20, -0.9), (36, 656, 16, -1.4),
                         (92, 428, 17, -0.5), (336, 364, 14, 0.6),
                         (50, 752, 14, -1.8)):
        drop(sx, sy, s, a, SWEAT)

    # escaped spring + screw on the floor
    pts = [(128 + 30 * math.cos(t), 906 + 14 * math.sin(t) + t * 2.4)
           for t in (i * 0.55 for i in range(22))]
    polyline(pts, 6, STEEL)
    ellipse(202, 922, 13, 13, INK)
    ellipse(202, 922, 9, 9, STEEL)
    capsule((196, 916), (208, 928), 5, INK)


def draw_arms_and_cheek():
    # The cat's cheek, stretched toward the clock by the pull.
    cheek = [(358, 558), (286, 608), (362, 660), (400, 612)]
    poly(cheek, CAT, ow=6)
    ellipse(346, 610, 32, 28, BLUSH)
    for dy in (-24, 0, 24):                      # strain lines
        capsule((306, 610 + dy), (344, 610 + dy), 5, CAT_DARK)

    # two skinny arms hauling with everything they have, elbows out
    arms = [((282, 508), (336, 528), (310, 588)),
            ((292, 684), (348, 692), (318, 644))]
    for shoulder, elbow, hand in arms:
        polyline([shoulder, elbow, hand], 27, INK)
        polyline([shoulder, elbow, hand], 18, RED)
    # white glove hands gripping the stretched cheek
    for hx, hy in ((306, 592), (314, 648)):
        outlined_ellipse(hx, hy, 24, 21, WHITE)
        for t in (-0.5, 0.0, 0.5):
            capsule((hx + 14, hy + t * 22), (hx + 27, hy + t * 26), 6, INK)


def render():
    draw_room()
    draw_cat()
    draw_clock()
    draw_arms_and_cheek()
    # box-downsample SS x SS -> SIZE x SIZE
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            acc_r = acc_g = acc_b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * W + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    acc_r += buf[i]
                    acc_g += buf[i + 1]
                    acc_b += buf[i + 2]
            o = (y * SIZE + x) * 3
            n = SS * SS
            out[o] = acc_r // n
            out[o + 1] = acc_g // n
            out[o + 2] = acc_b // n
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    rgb = render()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, "entry.png")
        size = write_png(path, rgb)
    except OSError:
        path = os.path.join(os.getcwd(), "entry.png")
        size = write_png(path, rgb)
    print(f"wrote {path} ({SIZE}x{SIZE}, {size} bytes)")


if __name__ == "__main__":
    main()
