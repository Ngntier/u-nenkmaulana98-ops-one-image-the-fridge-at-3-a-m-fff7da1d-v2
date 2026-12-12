#!/usr/bin/env python3
"""The Fridge at 3 A.M. -- the leftovers' secret poker night.

Pure-stdlib cartoon renderer: draws the scene on a supersampled RGB
canvas with scanline primitives, box-downsamples, and writes a PNG.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersample factor for anti-aliased edges
W = H = 1024
CW, CH = W * SS, H * SS
px = bytearray(CW * CH * 3)


def S(v):
    return v * SS


def put(x, y, c):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        px[i], px[i + 1], px[i + 2] = c


def blend(x, y, c, a):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        px[i] = int(px[i] * (1 - a) + c[0] * a)
        px[i + 1] = int(px[i + 1] * (1 - a) + c[1] * a)
        px[i + 2] = int(px[i + 2] * (1 - a) + c[2] * a)


def rect(x, y, w, h, c, a=1.0):
    x, y, w, h = S(x), S(y), S(w), S(h)
    row = bytes(c) * max(0, w)
    for yy in range(max(0, y), min(CH, y + h)):
        i = (yy * CW + max(0, x)) * 3
        if a >= 1.0:
            px[i:i + len(row)] = row
        else:
            for xx in range(max(0, x), min(CW, x + w)):
                blend(xx, yy, c, a)


def ellipse(cx, cy, rx, ry, c, a=1.0):
    cx, cy, rx, ry = S(cx), S(cy), S(rx), S(ry)
    for yy in range(max(0, cy - ry), min(CH, cy + ry + 1)):
        t = (yy - cy) / max(1, ry)
        dx = int(rx * math.sqrt(max(0.0, 1 - t * t)))
        if a >= 1.0:
            i = (yy * CW + max(0, cx - dx)) * 3
            seg = bytes(c) * (2 * dx + 1)
            px[i:i + len(seg)] = seg
        else:
            for xx in range(cx - dx, cx + dx + 1):
                blend(xx, yy, c, a)


def circle(cx, cy, r, c, a=1.0):
    ellipse(cx, cy, r, r, c, a)


def ring(cx, cy, r, thick, c):
    for yy in range(S(cy - r - thick), S(cy + r + thick)):
        for xx in range(S(cx - r - thick), S(cx + r + thick)):
            d = math.hypot(xx / SS - cx, yy / SS - cy)
            if abs(d - r) <= thick / 2:
                put(xx, yy, c)


def poly(points, c, a=1.0):
    pts = [(S(x), S(y)) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(max(0, min(ys)), min(CH, max(ys) + 1)):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if y1 == y2:
                continue
            if min(y1, y2) <= yy < max(y1, y2):
                nodes.append(int(x1 + (yy - y1) * (x2 - x1) / (y2 - y1)))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            if a >= 1.0:
                xx = max(0, nodes[i])
                seg = bytes(c) * max(0, nodes[i + 1] - xx)
                j = (yy * CW + xx) * 3
                px[j:j + len(seg)] = seg
            else:
                for xx in range(nodes[i], nodes[i + 1]):
                    blend(xx, yy, c, a)


def line(x1, y1, x2, y2, thick, c, a=1.0):
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS))
    for i in range(steps + 1):
        t = i / steps
        ellipse(int(x1 + (x2 - x1) * t), int(y1 + (y2 - y1) * t),
                max(1, thick // 2), max(1, thick // 2), c, a)


def arc(cx, cy, r, a0, a1, thick, c):
    steps = max(8, int(abs(a1 - a0) * r))
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        ellipse(int(cx + r * math.cos(t)), int(cy + r * math.sin(t)),
                max(1, thick // 2), max(1, thick // 2), c)


def rrect(x, y, w, h, r, c, a=1.0):
    rect(x + r, y, w - 2 * r, h, c, a)
    rect(x, y + r, w, h - 2 * r, c, a)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, c, a)


# --- tiny 5x7 bitmap font (only glyphs the scene needs) -------------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text(x, y, s, scale, c, align="left"):
    w = len(s) * 6 * scale - scale
    if align == "center":
        x -= w // 2
    elif align == "right":
        x -= w
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    rect(x + gx * scale, y + gy * scale, scale, scale, c)
        x += 6 * scale
    return w


# --- palette ---------------------------------------------------------------
INK = (26, 24, 38)
NIGHT = (13, 16, 34)
WALL = (24, 52, 66)
WALL2 = (18, 40, 54)
STEEL = (150, 172, 188)
STEEL_D = (96, 116, 134)
GLOW = (255, 244, 190)
FELT = (22, 110, 74)
FELT_D = (15, 82, 54)
WOOD = (122, 76, 42)
WOOD_D = (88, 52, 28)
CREAM = (255, 248, 230)
RED = (214, 48, 58)
PICKLE = (86, 160, 62)
PICKLE_D = (52, 116, 40)
CHEESE = (250, 190, 60)
CHEESE_D = (224, 148, 32)
YOLK = (252, 170, 32)
PINK = (244, 150, 170)
SKY = (120, 200, 240)


def eyes(x, y, gap, r=7, look=0, lid=0):
    for sgn in (-1, 1):
        circle(x + sgn * gap, y, r + 3, CREAM)
        circle(x + sgn * gap + look, y + 1, r - 2, INK)
        circle(x + sgn * gap + look - 2, y - 2, 2, CREAM)
        if lid:
            rect(x + sgn * gap - r - 3, y - r - 3, 2 * r + 6, lid, INK)


def card(x, y, w, h, suit, tilt=0):
    """A playing card, optionally fanned by a small x-offset stack."""
    rrect(x + 3, y + 4, w, h, 7, (0, 0, 0), 0.25)
    rrect(x, y, w, h, 7, CREAM)
    rrect(x, y, w, h, 7, CREAM)
    # thin ink border via four lines
    line(x + 6, y + 2, x + w - 6, y + 2, 3, INK)
    line(x + 6, y + h - 2, x + w - 6, y + h - 2, 3, INK)
    line(x + 2, y + 6, x + 2, y + h - 6, 3, INK)
    line(x + w - 2, y + 6, x + w - 2, y + h - 6, 3, INK)
    cx, cy = x + w // 2, y + h // 2
    if suit == "heart":
        circle(cx - 7, cy - 5, 8, RED)
        circle(cx + 7, cy - 5, 8, RED)
        poly([(cx - 14, cy - 2), (cx + 14, cy - 2), (cx, cy + 18)], RED)
    elif suit == "spade":
        circle(cx - 7, cy + 4, 8, INK)
        circle(cx + 7, cy + 4, 8, INK)
        poly([(cx - 14, cy + 6), (cx + 14, cy + 6), (cx, cy - 18)], INK)
        poly([(cx - 4, cy + 10), (cx + 4, cy + 10), (cx + 7, cy + 19),
              (cx - 7, cy + 19)], INK)
    elif suit == "diamond":
        poly([(cx, cy - 17), (cx + 12, cy), (cx, cy + 17),
              (cx - 12, cy)], RED)
    else:  # club
        circle(cx, cy - 9, 8, INK)
        circle(cx - 9, cy + 3, 8, INK)
        circle(cx + 9, cy + 3, 8, INK)
        poly([(cx - 4, cy + 6), (cx + 4, cy + 6), (cx + 7, cy + 18),
              (cx - 7, cy + 18)], INK)


def chip_stack(x, y, n, c):
    for i in range(n):
        yy = y - i * 9
        ellipse(x, yy + 4, 26, 9, INK, 0.18)
        ellipse(x, yy, 26, 9, c)
        ellipse(x, yy, 15, 5, CREAM)
        for dx in (-20, -7, 7, 20):
            rect(x + dx - 2, yy - 3, 4, 6, CREAM)


def sweat(x, y, s=1.0):
    poly([(x, y - int(16 * s)), (x - int(9 * s), y + int(6 * s)),
          (x + int(9 * s), y + int(6 * s))], SKY)
    circle(x, y + int(7 * s), int(9 * s), SKY)
    circle(x - int(3 * s), y + int(4 * s), int(3 * s), CREAM)



def fridge_shell():
    rect(0, 0, W, H, NIGHT)
    # faint kitchen tiles in the dark around the fridge
    for gy in range(0, H, 128):
        line(0, gy, W, gy, 3, (20, 24, 48))
    for gx in range(0, W, 128):
        line(gx, 0, gx, H, 3, (20, 24, 48))
    # open door slab on the right, seen edge-on with bottle shelves
    poly([(892, 66), (1006, 128), (1006, 932), (892, 990)], STEEL_D)
    poly([(906, 96), (990, 146), (990, 896), (906, 942)], (196, 216, 228))
    for i, yy in enumerate((300, 520, 740)):
        poly([(906, yy), (990, yy - 34), (990, yy - 8), (906, yy + 26)],
             STEEL)
        for j, bx in enumerate((922, 950)):
            by = yy - 108 + (bx - 922)
            rrect(bx, by, 22, 82, 7, (214, 90, 70) if (i + j) % 2
                  else (240, 190, 70))
            rect(bx + 6, by - 14, 10, 16, RED if j else INK)
            rect(bx + 3, by + 26, 16, 26, CREAM)
    # fridge cabinet + interior
    rrect(38, 34, 868, 956, 34, STEEL)
    rrect(38, 34, 868, 956, 34, STEEL)
    rrect(66, 62, 812, 900, 24, WALL)
    # interior back-wall shading: cool at edges, warm pool of light centre
    ellipse(472, 470, 430, 470, (34, 74, 88))
    ellipse(472, 430, 330, 380, (46, 92, 102))
    # fridge light fixture + beam
    rrect(408, 62, 128, 34, 12, STEEL_D)
    rrect(424, 74, 96, 16, 8, GLOW)
    poly([(430, 96), (514, 96), (760, 760), (184, 760)], GLOW, 0.13)
    poly([(448, 96), (496, 96), (660, 740), (284, 740)], GLOW, 0.10)
    # wall clock: three in the morning, unmistakably
    circle(150, 168, 62, INK)
    circle(150, 168, 54, CREAM)
    for k in range(12):
        a = k * math.pi / 6
        line(150 + int(44 * math.sin(a)), 168 - int(44 * math.cos(a)),
             150 + int(50 * math.sin(a)), 168 - int(50 * math.cos(a)),
             4, INK)
    line(150, 168, 150, 128, 8, INK)          # minute hand on 12
    line(150, 168, 184, 168, 10, RED)         # hour hand on 3
    circle(150, 168, 8, INK)
    text(150, 244, "3:00 AM", 4, GLOW, "center")
    # house rules, taped to the wall
    poly([(716, 118), (852, 104), (860, 196), (724, 210)], CREAM)
    poly([(716, 118), (852, 104), (860, 196), (724, 210)], CREAM)
    rect(762, 100, 44, 16, (240, 220, 150), 0.85)
    text(788, 128, "NO", 4, RED, "center")
    text(788, 162, "HUMANS", 3, INK, "center")
    # top shelf with the sensible foods, fast asleep
    rect(86, 330, 772, 14, STEEL)
    rect(86, 344, 772, 6, STEEL_D)
    for gx in range(110, 850, 46):
        line(gx, 330, gx, 344, 3, STEEL_D)
    # sleepy jam jar
    rrect(250, 246, 74, 86, 14, (196, 52, 76))
    rrect(258, 254, 22, 70, 9, (226, 110, 130))
    rrect(244, 226, 86, 26, 8, (240, 190, 70))
    arc(272, 292, 10, 0.15 * math.pi, 0.85 * math.pi, 5, CREAM)
    arc(304, 292, 10, 0.15 * math.pi, 0.85 * math.pi, 5, CREAM)
    arc(288, 306, 8, 0.1 * math.pi, 0.9 * math.pi, 4, CREAM)
    text(338, 222, "Z", 4, SKY)
    text(362, 192, "Z", 5, SKY)
    # sleepy ketchup bottle
    poly([(392, 332), (392, 272), (408, 244), (432, 244), (448, 272),
          (448, 332)], RED)
    rect(408, 222, 24, 24, CREAM)
    rrect(400, 282, 40, 36, 6, CREAM)
    circle(420, 300, 9, RED)
    arc(408, 266, 7, 0.15 * math.pi, 0.85 * math.pi, 4, INK)
    arc(434, 266, 7, 0.15 * math.pi, 0.85 * math.pi, 4, INK)
    text(458, 218, "Z", 4, SKY)
    # a row of yoghurt pots pretending not to watch
    for i, c in enumerate((PINK, SKY, (170, 220, 150))):
        x = 560 + i * 86
        poly([(x, 332), (x + 8, 272), (x + 64, 272), (x + 72, 332)], c)
        rect(x + 2, 258, 68, 16, CREAM)
        eyes(x + 36, 300, 13, 5, look=-3)
        arc(x + 36, 312, 7, 1.1 * math.pi, 1.9 * math.pi, 4, INK)
    # crisper drawer at the bottom, carrots asleep inside the dark
    rrect(96, 884, 752, 66, 14, (30, 62, 76))
    rrect(96, 884, 752, 66, 14, (30, 62, 76))
    line(110, 898, 834, 898, 4, STEEL_D)
    text(472, 908, "CRISPER", 3, (140, 180, 196), "center")


def table():
    # shadow, wooden rim, green felt
    ellipse(472, 838, 392, 136, (0, 0, 0), 0.35)
    ellipse(472, 790, 388, 148, WOOD_D)
    ellipse(472, 776, 388, 148, WOOD)
    ellipse(472, 770, 348, 124, FELT_D)
    ellipse(472, 764, 348, 124, FELT)
    ellipse(472, 760, 250, 84, (28, 124, 84))
    # table legs disappearing into the drawer gloom
    rect(220, 874, 34, 50, WOOD_D)
    rect(690, 874, 34, 50, WOOD_D)
    # the pot: chips, coins and one brave pea
    chip_stack(420, 774, 5, RED)
    chip_stack(478, 786, 7, (52, 96, 220))
    chip_stack(536, 772, 4, (240, 190, 40))
    for cx, cy in ((452, 804), (500, 812), (392, 796), (566, 800)):
        ellipse(cx, cy, 20, 8, (250, 205, 80))
        ellipse(cx, cy - 2, 13, 5, (255, 226, 140))
    circle(472, 738, 13, (110, 200, 90))
    circle(467, 733, 4, CREAM)
    # community cards face up in the middle
    card(356, 664, 52, 72, "spade")
    card(418, 656, 52, 72, "heart")
    card(480, 664, 52, 72, "diamond")
    # a folded hand, tossed away in disgust
    card(598, 800, 46, 64, "club")
    card(628, 806, 46, 64, "spade")
    # sign nailed to the table edge
    rrect(322, 866, 300, 44, 8, WOOD_D)
    rrect(328, 872, 288, 32, 6, (240, 222, 180))
    text(472, 880, "LEFTOVERS ONLY", 3, WOOD_D, "center")



def egg():
    # back-left player: a boiled egg, cracking under pressure
    ellipse(332, 486, 96, 124, INK)
    ellipse(332, 482, 90, 118, CREAM)
    ellipse(300, 430, 34, 62, (255, 255, 248))
    # crack zig-zagging down from the crown
    pts = [(332, 366), (318, 392), (340, 404), (322, 428), (344, 440)]
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 5, INK)
    # yolk belly
    circle(332, 548, 46, YOLK)
    circle(316, 532, 14, (255, 205, 110))
    # wide panicked eyes, glancing at the pickle
    eyes(332, 472, 30, 11, look=-6)
    line(292, 444, 318, 456, 7, INK)      # worried brows
    line(372, 444, 346, 456, 7, INK)
    ellipse(332, 510, 13, 17, INK)        # small round "oh no" mouth
    ellipse(332, 516, 7, 8, RED)
    circle(282, 502, 13, PINK, 0.7)
    circle(382, 502, 13, PINK, 0.7)
    sweat(238, 430, 1.1)
    sweat(428, 452, 0.9)
    sweat(262, 372, 0.8)


def milk_dealer():
    # back-right: the milk bottle deals, deadpan, green visor
    rrect(548, 398, 158, 232, 42, INK)
    rrect(554, 404, 146, 220, 38, (246, 250, 252))
    rect(592, 352, 70, 62, (246, 250, 252))
    line(592, 356, 592, 410, 6, INK)
    line(662, 356, 662, 410, 6, INK)
    rrect(584, 318, 86, 42, 10, RED)      # cap
    for gx in range(598, 664, 14):
        line(gx, 324, gx, 354, 4, (170, 34, 44))
    # label
    rrect(574, 520, 106, 78, 12, SKY)
    text(627, 540, "MILK", 3, INK, "center")
    text(627, 570, "FRESH", 2, INK, "center")
    # dealer visor
    poly([(566, 448), (688, 448), (716, 478), (538, 478)], (20, 120, 80))
    poly([(566, 448), (688, 448), (700, 462), (554, 462)], (28, 150, 98))
    # unimpressed half-lidded eyes + flat mouth
    eyes(627, 492, 28, 9, look=-4)
    rect(578, 476, 98, 9, INK)
    line(606, 516, 648, 516, 6, INK)
    # bow tie
    poly([(627, 632), (588, 614), (588, 650)], RED)
    poly([(627, 632), (666, 614), (666, 650)], RED)
    circle(627, 632, 11, (170, 34, 44))


def pickle():
    # left player: the pickle, sunglasses on, going all in
    ellipse(188, 574, 84, 176, INK)
    ellipse(188, 570, 78, 170, PICKLE)
    ellipse(158, 540, 30, 128, (112, 186, 84))
    for bx, by in ((150, 452), (216, 486), (140, 560), (228, 612),
                   (162, 668), (220, 700), (146, 716)):
        circle(bx, by, 9, PICKLE_D)
        circle(bx - 3, by - 3, 3, (150, 214, 120))
    # stem like a jaunty hair tuft
    line(188, 402, 204, 368, 13, PICKLE_D)
    line(204, 368, 228, 378, 10, PICKLE_D)
    # gold chain with a pea pendant: he has won before
    arc(188, 556, 52, 0.15 * math.pi, 0.85 * math.pi, 7, (250, 205, 80))
    circle(188, 612, 13, (110, 200, 90))
    circle(183, 607, 4, CREAM)
    # sunglasses
    rrect(118, 466, 62, 44, 14, INK)
    rrect(196, 466, 62, 44, 14, INK)
    rect(176, 480, 24, 10, INK)
    line(118, 478, 104, 462, 8, INK)
    line(258, 478, 272, 462, 8, INK)
    poly([(128, 502), (150, 472), (164, 472), (142, 502)], SKY, 0.55)
    poly([(206, 502), (228, 472), (242, 472), (220, 502)], SKY, 0.55)
    # smug grin with one gold tooth
    arc(188, 528, 34, 0.1 * math.pi, 0.9 * math.pi, 8, INK)
    rect(196, 552, 13, 15, (250, 205, 80))
    circle(128, 532, 12, PINK, 0.55)


def cheese():
    # right player: a cheese wedge who has seen the pickle's cards
    poly([(668, 742), (852, 742), (852, 470)], INK)
    poly([(678, 732), (842, 732), (842, 484)], CHEESE)
    poly([(678, 732), (842, 732), (842, 660), (742, 700)], CHEESE_D)
    for hx, hy, hr in ((796, 560, 24), (742, 664, 18), (812, 668, 15),
                       (806, 628, 11)):
        circle(hx, hy, hr, CHEESE_D)
        circle(hx - 4, hy - 4, hr // 2, (240, 172, 48))
    # rind along the tall edge
    rect(826, 484, 16, 248, (236, 130, 40))
    # eyes squeezed shut, mouth wobbling
    arc(752, 586, 15, 1.05 * math.pi, 1.95 * math.pi, 7, INK)
    arc(806, 586, 15, 1.05 * math.pi, 1.95 * math.pi, 7, INK)
    line(730, 556, 766, 566, 7, INK)
    line(828, 556, 792, 566, 7, INK)
    pts = [(748, 640), (766, 630), (784, 640), (802, 630), (818, 638)]
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 6, INK)
    circle(716, 622, 13, PINK, 0.7)
    sweat(862, 520, 1.0)
    sweat(700, 512, 0.8)
    # tremble lines
    for tx, ty in ((660, 560), (648, 620), (664, 676)):
        line(tx, ty - 22, tx - 10, ty, 5, SKY)
        line(tx - 10, ty, tx, ty + 22, 5, SKY)


def foreground():
    # pickle's arm shoves his whole stack into the pot
    line(242, 652, 344, 728, 30, PICKLE_D)
    line(242, 652, 344, 728, 22, PICKLE)
    circle(352, 730, 21, PICKLE)
    chip_stack(392, 748, 6, (150, 90, 220))
    # his cards, face down, tapped twice for luck
    card(232, 786, 52, 72, "heart")
    rrect(232, 786, 52, 72, 7, (52, 96, 220))
    poly([(258, 806), (272, 822), (258, 838), (244, 822)], CREAM)
    card(278, 794, 52, 72, "spade")
    rrect(278, 794, 52, 72, 7, (52, 96, 220))
    poly([(304, 814), (318, 830), (304, 846), (290, 830)], CREAM)
    # egg clutches his cards to his yolk
    line(252, 566, 300, 622, 24, CREAM)
    line(412, 566, 364, 622, 24, CREAM)
    card(288, 600, 48, 66, "club")
    card(330, 600, 48, 66, "diamond")
    circle(292, 636, 15, CREAM)
    circle(372, 636, 15, CREAM)
    chip_stack(238, 742, 3, RED)
    # milk deals one more card, mid-slide
    line(566, 600, 520, 662, 26, (246, 250, 252))
    card(548, 668, 48, 66, "heart")
    circle(522, 668, 16, (246, 250, 252))
    chip_stack(700, 748, 5, (52, 96, 220))
    # cheese holds his cards far away, like they might bite
    line(712, 676, 656, 724, 24, CHEESE_D)
    card(600, 706, 48, 66, "spade")
    card(638, 714, 48, 66, "club")
    circle(658, 730, 15, CHEESE)
    chip_stack(782, 806, 2, (240, 190, 40))
    # the olive lookout on the table edge, toothpick flag raised
    line(764, 852, 764, 918, 7, (220, 190, 140))
    circle(764, 884, 34, INK)
    circle(764, 882, 30, (96, 140, 52))
    circle(764, 868, 11, RED)
    eyes(764, 894, 12, 5, look=3)
    poly([(764, 852), (764, 816), (810, 828), (764, 840)], RED)
    text(778, 824, "!", 2, CREAM)
    # speech bubble: the pickle makes his move
    poly([(196, 402), (210, 468), (248, 412)], CREAM)
    ellipse(258, 362, 124, 54, INK)
    ellipse(258, 358, 118, 50, CREAM)
    text(258, 340, "ALL IN!", 5, RED, "center")
    # a hush falls: tiny "shhh" drifting from the shelf
    text(478, 384, "SHHH", 3, (170, 220, 240), "center")


def write_png(path):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y * SS + dy) * CW + x * SS) * 3
                for dx in range(SS):
                    i = base + dx * 3
                    r += px[i]
                    g += px[i + 1]
                    b += px[i + 2]
            n = SS * SS
            raw += bytes((r // n, g // n, b // n))

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        return out + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    fridge_shell()
    egg()
    milk_dealer()
    pickle()
    cheese()
    table()
    foreground()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    size = write_png(os.path.join(out_dir, "entry.png"))
    print(f"entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
