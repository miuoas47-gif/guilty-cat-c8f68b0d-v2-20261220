#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

Draws one 1024x1024 cartoon scene with nothing but the standard library:
an orange tabby sitting bolt upright beside a freshly toppled coffee mug,
one paw still hovering over it and dripping, eyes sliding sideways toward
the evidence while a speech bubble insists it was like that already.

The picture is painted on a 2x supersampled canvas with span-fill
primitives (ellipses, polygons, thick strokes) and box-downsampled, which
gives clean anti-aliased edges without any imaging library.  Output is a
deterministic PNG written to /output/entry.png.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024               # final size
CW, CH = W * S, H * S      # canvas size
px = bytearray(CW * CH * 3)


def blend_span(y, x0, x1, color, alpha=1.0):
    if y < 0 or y >= CH:
        return
    x0 = max(0, int(x0)); x1 = min(CW - 1, int(x1))
    if x1 < x0:
        return
    r, g, b = color
    base = (y * CW + x0) * 3
    if alpha >= 0.999:
        row = bytes((r, g, b)) * (x1 - x0 + 1)
        px[base:base + len(row)] = row
    else:
        ia = 1.0 - alpha
        for i in range(base, base + (x1 - x0 + 1) * 3, 3):
            px[i] = int(px[i] * ia + r * alpha)
            px[i + 1] = int(px[i + 1] * ia + g * alpha)
            px[i + 2] = int(px[i + 2] * ia + b * alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    if rot == 0.0:
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            blend_span(y, cx - dx, cx + dx, color, alpha)
    else:
        cr, sr = math.cos(rot), math.sin(rot)
        ext = math.hypot(rx, ry)
        for y in range(int(cy - ext), int(cy + ext) + 1):
            # solve quadratic for the rotated ellipse on this scanline
            dy = y - cy
            a = (cr / rx) ** 2 + (sr / ry) ** 2
            bq = 2 * dy * sr * cr * (1 / rx ** 2 - 1 / ry ** 2)
            c = (sr * dy / rx) ** 2 + (cr * dy / ry) ** 2 - 1
            disc = bq * bq - 4 * a * c
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            blend_span(y, cx + (-bq - sq) / (2 * a), cx + (-bq + sq) / (2 * a),
                       color, alpha)


def ring(cx, cy, rx, ry, width, color, alpha=1.0, a0=0.0, a1=math.tau):
    steps = max(24, int(max(rx, ry) * S))
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        ellipse(cx + rx * math.cos(t), cy + ry * math.sin(t),
                width / 2, width / 2, color, alpha)


def polygon(points, color, alpha=1.0):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            blend_span(y, xs[i], xs[i + 1], color, alpha)


def stroke(points, width, color, alpha=1.0):
    pts = [(x * S, y * S) for x, y in points]
    r = width * S / 2
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / (r * 0.5)))
        for i in range(n + 1):
            t = i / n
            ellipse((x1 + (x2 - x1) * t) / S, (y1 + (y2 - y1) * t) / S,
                    width / 2, width / 2, color, alpha)


def bez(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def rounded_rect(x, y, w, h, r, color, alpha=1.0):
    polygon([(x + r, y), (x + w - r, y), (x + w, y + r), (x + w, y + h - r),
             (x + w - r, y + h), (x + r, y + h), (x, y + h - r), (x, y + r)],
            color, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        ellipse(cx, cy, r, r, color, alpha)


# ---------------------------------------------------------------- palette
CREAM = (250, 238, 214)
WALL_TOP = (252, 231, 199)
WALL_BOT = (243, 205, 158)
WOOD = (168, 108, 66)
WOOD_D = (138, 84, 48)
INK = (58, 38, 28)
FUR = (240, 148, 60)
FUR_D = (205, 105, 38)
FUR_L = (252, 196, 120)
BELLY = (255, 240, 218)
PINK = (244, 140, 150)
MUG = (205, 52, 52)
MUG_D = (158, 34, 38)
COFFEE = (74, 42, 24)
COFFEE_L = (112, 70, 38)
WHITE = (255, 253, 248)
TEAL = (64, 138, 140)

# ---------------------------------------------------------------- 5x7 font
FONT = {
    'A': [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    'B': ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    'C': [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    'D': ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    'E': ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    'F': ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    'G': [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    'H': ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    'I': [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    'K': ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    'L': ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    'M': ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    'N': ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    'O': [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    'P': ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    'R': ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    'S': [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    'T': ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    'U': ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    'V': ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    'W': ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    'X': ["#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"],
    'Y': ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    '!': ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    '.': [".....", ".....", ".....", ".....", ".....", ".....", "..#.."],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    '-': [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    ' ': ["....."] * 7,
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(s, cx, y, scale, color):
    x = cx - text_width(s, scale) / 2
    for ch in s:
        glyph = FONT[ch]
        for row, line in enumerate(glyph):
            for col, bit in enumerate(line):
                if bit == '#':
                    rounded_rect(x + col * scale, y + row * scale,
                                 scale * 1.15, scale * 1.15, scale * 0.4, color)
        x += 6 * scale


# ---------------------------------------------------------------- scene
def background():
    for y in range(H):
        t = y / H
        c = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                  for i in range(3))
        blend_span(y * S, 0, CW - 1, c)
        blend_span(y * S + 1, 0, CW - 1, c)
    # sunbeam from the right
    polygon([(700, 0), (1024, 0), (1024, 620), (560, 760)], WHITE, 0.16)
    # crooked picture frame, knocked askew by the same incident
    cx, cy, ang = 150, 205, math.radians(9)
    def rot(x, y):
        return (cx + x * math.cos(ang) - y * math.sin(ang),
                cy + x * math.sin(ang) + y * math.cos(ang))
    polygon([rot(-95, -80), rot(95, -80), rot(95, 80), rot(-95, 80)], WOOD_D)
    polygon([rot(-80, -65), rot(80, -65), rot(80, 65), rot(-80, 65)], TEAL)
    fx, fy = rot(0, 8)
    ellipse(fx, fy, 34, 40, WHITE)                       # a mug, upright, smug
    ellipse(fx, fy - 34, 34, 9, COFFEE)
    ring(fx + 40, fy, 16, 22, 9, WHITE, 1.0, -1.2, 1.2)
    # tabletop
    polygon([(0, 768), (1024, 768), (1024, 1024), (0, 1024)], WOOD)
    polygon([(0, 768), (1024, 768), (1024, 792), (0, 792)], WOOD_D)
    for i, yy in enumerate((838, 902, 966)):
        stroke([(0, yy), (1024, yy - 6)], 3, WOOD_D, 0.35)


def spill_and_mug():
    # coffee puddle creeping toward the cat
    ellipse(770, 872, 215, 46, COFFEE)
    ellipse(640, 886, 120, 30, COFFEE)
    ellipse(905, 852, 110, 30, COFFEE)
    ellipse(735, 860, 150, 26, COFFEE_L, 0.55)
    for x, y, r in ((548, 902, 13), (590, 856, 9), (958, 896, 15),
                    (700, 918, 10), (858, 918, 12), (512, 876, 8)):
        ellipse(x, y, r, r * 0.45, COFFEE)
    # glossy streaks
    stroke(bez((640, 856), (720, 842), (820, 842), (900, 854)), 7, WHITE, 0.35)
    stroke(bez((600, 884), (660, 874), (720, 874), (770, 884)), 5, WHITE, 0.25)
    # paw prints walking away from the scene, in coffee
    for x, y, a in ((540, 902, 0.4), (478, 926, 0.4), (416, 902, 0.4)):
        ellipse(x, y, 18, 13, COFFEE, 0.92, a)
        for dx, dy in ((-17, -15), (-6, -20), (6, -20), (17, -15)):
            ellipse(x + dx, y + dy, 6, 7, COFFEE, 0.92)
    # splash droplets still in the air by the mug's mouth
    for x, y, r in ((698, 716, 8), (668, 750, 6), (718, 682, 6), (650, 706, 5)):
        ellipse(x, y, r, r * 1.35, COFFEE, 0.9, 0.5)
    # the mug, on its side, mouth toward the cat
    ellipse(828, 848, 118, 20, INK, 0.18)                # contact shadow
    body = [(742, 762), (880, 742), (902, 838), (764, 862)]
    polygon(body, MUG)
    polygon([(742, 762), (880, 742), (888, 782), (750, 802)], MUG_D, 0.45)
    ellipse(752, 812, 30, 52, MUG_D, 1.0, math.radians(-8))   # rim
    ellipse(752, 812, 21, 42, COFFEE, 1.0, math.radians(-8))  # last coffee
    ellipse(890, 790, 17, 49, MUG_D, 1.0, math.radians(-8))   # base
    ring(902, 792, 30, 46, 16, MUG, 1.0, -1.25, 1.25)   # handle, still attached
    draw_text("OOPS", 828, 788, 4.6, WHITE)
    # steam curls rising off the spill, clear of the mug body
    for x0, ph in ((648, 0.0), (706, 1.4)):
        pts = [(x0 + 14 * math.sin(ph + t * 4.2), 830 - t * 105)
               for t in [i / 30 for i in range(31)]]
        stroke(pts, 6, WHITE, 0.38)


def cat():
    # tail, lashing, tip giving him away
    stroke(bez((300, 850), (150, 880), (105, 760), (170, 680)), 46, FUR)
    stroke(bez((170, 680), (185, 645), (215, 628), (245, 640)), 40, FUR_D)
    for t in (0.25, 0.5, 0.75):
        p = bez((300, 850), (150, 880), (105, 760), (170, 680))[int(t * 40)]
        ellipse(p[0], p[1], 24, 13, FUR_D, 0.8, 0.7)
    ellipse(430, 876, 225, 30, INK, 0.16)                # shadow
    # seated body, bolt upright, nothing to see here
    ellipse(425, 700, 185, 190, FUR)
    ellipse(425, 735, 118, 140, BELLY)
    for x, y, a in ((285, 640, 0.5), (272, 720, 0.2), (565, 640, -0.5),
                    (578, 720, -0.2)):
        ellipse(x, y, 34, 13, FUR_D, 0.85, a)
    # front legs planted primly, paws together
    for x in (372, 478):
        rounded_rect(x - 34, 742, 68, 128, 30, FUR)
        ellipse(x, 866, 42, 20, FUR_L)
        for dx in (-16, 0, 16):
            stroke([(x + dx, 852), (x + dx, 868)], 4, FUR_D)
    # the incriminating arm, still extended over the mug
    stroke(bez((545, 655), (640, 640), (700, 685), (728, 748)), 56, FUR)
    ellipse(734, 762, 40, 34, FUR_L)                     # hovering paw
    for dx in (-22, 0, 22):
        ellipse(734 + dx, 790, 11, 13, FUR_L)
        stroke([(734 + dx, 782), (734 + dx, 794)], 4, FUR_D)
    ellipse(734, 800, 9, 13, COFFEE)                     # drip about to fall
    stroke([(734, 812), (734, 838)], 5, COFFEE, 0.8)
    ellipse(734, 846, 12, 5, COFFEE)
    # other paw raised clear of the head: "whoa, whoa, whoa"
    stroke(bez((300, 655), (215, 625), (178, 560), (188, 500)), 54, FUR)
    ellipse(190, 482, 42, 46, FUR_L)
    for dx in (-27, -9, 9, 27):
        ellipse(190 + dx, 438 - abs(dx) // 3, 11, 16, FUR_L)
    ellipse(190, 490, 16, 13, PINK, 0.85)
    for dx in (-14, 14):
        ellipse(190 + dx, 466, 7, 8, PINK, 0.7)
    # ears, flattened sideways in alarm
    polygon([(300, 300), (196, 268), (262, 400)], FUR)
    polygon([(292, 312), (228, 292), (268, 376)], PINK)
    polygon([(552, 300), (656, 268), (590, 400)], FUR)
    polygon([(560, 312), (624, 292), (584, 376)], PINK)
    # head
    ellipse(426, 415, 205, 185, FUR)
    ellipse(426, 470, 150, 118, FUR_L, 0.55)
    for dx in (-70, -24, 24, 70):                        # forehead stripes
        stroke([(426 + dx, 248), (426 + dx * 1.15, 300)], 15, FUR_D, 0.9)
    for sx in (-1, 1):                                   # cheek stripes
        for i, dy in enumerate((-6, 34, 74)):
            stroke([(426 + sx * 196, 440 + dy), (426 + sx * 148, 452 + dy)],
                   13, FUR_D, 0.85)
    # muzzle
    ellipse(392, 512, 62, 44, BELLY)
    ellipse(462, 512, 62, 44, BELLY)
    polygon([(404, 478), (450, 478), (427, 502)], PINK)  # nose
    # guilty grimace: wavy mouth, one fang of evidence
    pts = [(368 + i * 4, 532 + 9 * math.sin(i * 1.15)) for i in range(31)]
    stroke(pts, 7, INK)
    polygon([(452, 528), (468, 528), (460, 556)], WHITE)
    stroke([(452, 528), (460, 556), (468, 528)], 3, INK, 0.6)
    # whiskers drooping
    for sx in (-1, 1):
        for dy, droop in ((-14, 6), (8, 20), (30, 36)):
            stroke(bez((426 + sx * 60, 500 + dy),
                       (426 + sx * 150, 492 + dy + droop),
                       (426 + sx * 215, 500 + dy + droop * 1.7),
                       (426 + sx * 258, 522 + dy + droop * 2)), 4, INK, 0.55)
    # huge eyes, pupils slid hard toward the mug
    for cx in (348, 506):
        ellipse(cx, 408, 57, 68, WHITE)
        ring(cx, 408, 57, 68, 6, INK, 0.85)
        ellipse(cx + 33, 432, 27, 34, (96, 160, 84))     # iris, slid to the mug
        ellipse(cx + 38, 434, 13, 24, INK)               # pupil
        ellipse(cx + 29, 418, 8, 10, WHITE)              # glint
        # heavy upper lid: caught, and doing the maths
        ring(cx, 408, 57, 68, 13, FUR, 1.0, math.pi * 1.12, math.pi * 1.88)
    # brows up in the middle: peak "who, me?"
    stroke(bez((292, 332), (330, 306), (372, 302), (402, 322)), 11, FUR_D)
    stroke(bez((452, 322), (484, 302), (526, 306), (562, 332)), 11, FUR_D)
    # sweat drops flying off
    for x, y, a in ((212, 330, -0.7), (644, 318, 0.7), (662, 428, 1.0)):
        ellipse(x, y, 13, 20, (120, 200, 235), 0.95, a)
        ellipse(x - 4, y - 6, 4, 7, WHITE, 0.9, a)


def speech_and_caption():
    # speech bubble, sized to the text it has to hold
    bx, by, bw, bh = 516, 44, 472, 142
    rounded_rect(bx, by, bw, bh, 34, WHITE)
    polygon([(596, by + bh - 6), (664, by + bh - 6), (560, 268)], WHITE)
    stroke(bez((596, by + bh - 2), (586, 224), (572, 248), (560, 268)), 5, INK, 0.7)
    stroke(bez((664, by + bh - 2), (636, 222), (596, 250), (560, 268)), 5, INK, 0.7)
    stroke([(bx + 34, by), (bx + bw - 34, by)], 5, INK, 0.7)
    stroke([(bx + 34, by + bh), (bx + 84, by + bh)], 5, INK, 0.7)
    stroke([(bx + 152, by + bh), (bx + bw - 34, by + bh)], 5, INK, 0.7)
    stroke([(bx, by + 34), (bx, by + bh - 34)], 5, INK, 0.7)
    stroke([(bx + bw, by + 34), (bx + bw, by + bh - 34)], 5, INK, 0.7)
    for cx, cy, a0 in ((bx + 34, by + 34, math.pi), (bx + bw - 34, by + 34, 1.5 * math.pi),
                       (bx + bw - 34, by + bh - 34, 0.0), (bx + 34, by + bh - 34, 0.5 * math.pi)):
        ring(cx, cy, 34, 34, 5, INK, 0.7, a0, a0 + 0.5 * math.pi)
    draw_text("IT WAS LIKE THAT", bx + bw / 2, by + 30, 4.7, INK)
    draw_text("WHEN I GOT HERE!", bx + bw / 2, by + 82, 4.7, INK)
    # caption bar: the prosecution rests
    polygon([(0, 952), (1024, 952), (1024, 1024), (0, 1024)], INK)
    draw_text("EXHIBIT A - ONE WET PAW", 512, 972, 5.6, CREAM)


def render():
    background()
    spill_and_mug()
    cat()
    speech_and_caption()
    # box downsample 2x -> 1x
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            i = (y * W + x) * 3
            for c in range(3):
                total = 0
                for dy in range(S):
                    row = ((y * S + dy) * CW + x * S) * 3 + c
                    for dx in range(S):
                        total += px[row + dx * 3]
                out[i + c] = total // (S * S)
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    rgb = render()
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png", rgb)
    except OSError:
        os.makedirs("output", exist_ok=True)
        write_png(os.path.join("output", "entry.png"), rgb)


if __name__ == "__main__":
    main()
