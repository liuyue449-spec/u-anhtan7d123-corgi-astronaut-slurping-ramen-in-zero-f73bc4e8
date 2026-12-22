#!/usr/bin/env python3
"""Corgi Astronaut Slurping Ramen in Zero Gravity.

Draws one original 1024x1024 picture with the standard library only:
a cheerful corgi in a tiny spacesuit floats beside a round window over
Earth, slurping instant ramen with chopsticks while noodles escape.
Rendered at 2x and box-downsampled for smooth edges, written as PNG.
"""
import math
import os
import struct
import zlib

SS = 2
W = 1024
S = W * SS


def C(hexstr, a=255):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


# palette
WALL_TOP, WALL_BOT = C("#1d4e5e"), C("#123140")
PANEL = C("#ffffff", 26)
SPACE = C("#0a0f2e")
EARTH = C("#2e7fd9")
EARTH_D = C("#1c5cae")
LAND = C("#43b06a")
LAND_D = C("#2f8a4e")
CLOUD = C("#ffffff", 225)
METAL = C("#9fb4c4")
METAL_D = C("#5f7688")
METAL_L = C("#d7e6f0")
ORANGE = C("#e8893a")
ORANGE_D = C("#c96a24")
CREAM = C("#fff6ea")
WHITE = C("#ffffff")
PINK = C("#f7a8b8")
TONGUE = C("#f2789a")
DARK = C("#33231c")
SUIT = C("#f4f7fa")
SUIT_SH = C("#cfdce8")
TRIM = C("#f0732c")
RED = C("#d63a2e")
RED_D = C("#a8241b")
NOODLE = C("#ffd873")
NOODLE_D = C("#eda93e")
BROTH = C("#f2a541")
GLASS = C("#bfeaff", 120)
GOLD = C("#ffc94d")


class Canvas:
    def __init__(self):
        self.buf = bytearray(S * S * 3)

    def blend(self, x, y, col):
        if x < 0 or y < 0 or x >= S or y >= S:
            return
        i = (y * S + x) * 3
        a = col[3]
        if a >= 255:
            self.buf[i], self.buf[i + 1], self.buf[i + 2] = col[0], col[1], col[2]
        elif a > 0:
            inv = 255 - a
            self.buf[i] = (col[0] * a + self.buf[i] * inv) // 255
            self.buf[i + 1] = (col[1] * a + self.buf[i + 1] * inv) // 255
            self.buf[i + 2] = (col[2] * a + self.buf[i + 2] * inv) // 255

    def span(self, y, x0, x1, col, clip=None):
        if y < 0 or y >= S:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(S - 1, int(math.floor(x1)))
        if clip is not None:
            cx, cy, r = clip
            dy = y - cy
            if abs(dy) > r:
                return
            dx = math.sqrt(max(0.0, r * r - dy * dy))
            x0 = max(x0, int(math.ceil(cx - dx)))
            x1 = min(x1, int(math.floor(cx + dx)))
        if x1 < x0:
            return
        if col[3] >= 255:
            row = bytes(col[:3]) * (x1 - x0 + 1)
            i = (y * S + x0) * 3
            self.buf[i:i + len(row)] = row
        else:
            for x in range(x0, x1 + 1):
                self.blend(x, y, col)

    def gradient(self, top, bot):
        for y in range(S):
            t = y / (S - 1)
            col = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3)) + (255,)
            self.span(y, 0, S - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0, clip=None):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        if clip is not None:
            clip = (clip[0] * SS, clip[1] * SS, clip[2] * SS)
        th = math.radians(rot)
        ct, st = math.cos(th), math.sin(th)
        ext = math.sqrt((rx * ct) ** 2 + (ry * st) ** 2)
        eyt = math.sqrt((rx * st) ** 2 + (ry * ct) ** 2)
        for y in range(int(cy - eyt), int(cy + eyt) + 1):
            dy = y - cy
            # solve ((dx ct + dy st)/rx)^2 + ((-dx st + dy ct)/ry)^2 = 1
            A = (ct / rx) ** 2 + (st / ry) ** 2
            B = 2 * dy * (ct * st / rx ** 2 - st * ct / ry ** 2)
            Cc = (dy * st / rx) ** 2 + (dy * ct / ry) ** 2 - 1
            disc = B * B - 4 * A * Cc
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            self.span(y, cx + (-B - sq) / (2 * A), cx + (-B + sq) / (2 * A), col, clip)

    def circle(self, cx, cy, r, col, clip=None):
        self.ellipse(cx, cy, r, r, col, clip=clip)

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, col)

    def rrect(self, x, y, w, h, r, col, rot=0.0):
        if rot == 0:
            self.rect(x + r, y, w - 2 * r, h, col)
            self.rect(x, y + r, w, h - 2 * r, col)
            for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                           (x + r, y + h - r), (x + w - r, y + h - r)):
                self.circle(cx, cy, r, col)
        else:
            th = math.radians(rot)
            cx, cy = x + w / 2, y + h / 2
            pts = []
            for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)):
                dx, dy = px - cx, py - cy
                pts.append((cx + dx * math.cos(th) - dy * math.sin(th),
                            cy + dx * math.sin(th) + dy * math.cos(th)))
            self.poly(pts, col)

    def poly(self, pts, col, clip=None):
        pts = [(x * SS, y * SS) for x, y in pts]
        if clip is not None:
            clip = (clip[0] * SS, clip[1] * SS, clip[2] * SS)
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], col, clip)

    def line(self, x1, y1, x2, y2, w, col):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * SS / max(1.0, w * SS * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col)

    def arc(self, cx, cy, r, w, a0, a1, col):
        steps = max(2, int(abs(a1 - a0) * r * SS / 90))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a), w / 2, col)

    def curve(self, p0, p1, p2, w, col, w2=None):
        steps = 90
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
            ww = w if w2 is None else w + (w2 - w) * t
            self.circle(x, y, ww / 2, col)


FONT = {
    "Z": ["11111", "00010", "00100", "01000", "10000", "10000", "11111"],
    "E": ["11111", "10000", "11110", "10000", "10000", "10000", "11111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    " ": ["00000"] * 7,
}


def draw_text(cv, text, cx, cy, px, col):
    w = len(text) * 6 * px - px
    x = cx - w / 2
    for ch in text:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    cv.rect(x + gx * px, cy - 3.5 * px + gy * px, px * 0.94, px * 0.94, col)
        x += 6 * px


def stars(cv, clip, seed_pts):
    for x, y, r, a in seed_pts:
        cv.circle(x, y, r, C("#ffffff", a), clip=clip)
        if r > 3:
            cv.line(x - r * 2.4, y, x + r * 2.4, y, 1.6, C("#ffffff", a // 2))
            cv.line(x, y - r * 2.4, x, y + r * 2.4, 1.6, C("#ffffff", a // 2))


def draw(cv):
    # ---- cabin wall ----
    cv.gradient(WALL_TOP, WALL_BOT)
    for x in (64, 320, 576, 832):
        cv.rect(x, 0, 3, W, PANEL)
    for y in (170, 850):
        cv.rect(0, y, W, 3, PANEL)
    for x in (90, 290, 610, 930):
        for y in (60, 960):
            cv.circle(x, y, 7, C("#ffffff", 40))
            cv.circle(x, y, 3, C("#0c2836", 160))
    # warm cabin glow behind the corgi
    for r, a in ((430, 16), (340, 20), (250, 26)):
        cv.circle(430, 540, r, C("#ffd9a0", a))

    # ---- porthole window over Earth ----
    wx, wy = 705, 330
    cv.circle(wx + 10, wy + 16, 272, C("#000000", 90))
    cv.circle(wx, wy, 272, METAL_D)
    cv.circle(wx, wy, 258, METAL)
    cv.circle(wx, wy, 236, METAL_D)
    clip = (wx, wy, 228)
    cv.circle(wx, wy, 228, SPACE)
    stars(cv, clip, [
        (540, 180, 3, 220), (600, 130, 2, 180), (700, 120, 3.4, 240),
        (820, 150, 2.4, 200), (880, 240, 3, 220), (520, 300, 2, 160),
        (900, 380, 2.4, 190), (640, 200, 1.8, 170), (770, 105, 1.8, 170),
        (560, 420, 2, 150), (860, 470, 2, 150), (660, 150, 1.6, 150),
    ])
    # Earth rising in the window
    cv.circle(790, 520, 215, C("#7cc4ff", 90), clip=clip)
    cv.circle(790, 520, 202, EARTH, clip=clip)
    cv.circle(725, 455, 202, C("#ffffff", 0), clip=clip)
    for cx, cy, rx, ry, col in (
        (700, 420, 62, 42, LAND), (742, 398, 40, 30, LAND), (668, 448, 38, 28, LAND_D),
        (790, 392, 44, 30, LAND_D), (855, 452, 54, 40, LAND), (820, 428, 34, 26, LAND),
        (735, 512, 50, 34, LAND_D), (772, 492, 32, 24, LAND_D),
        (838, 545, 58, 32, LAND), (665, 485, 30, 22, LAND_D),
    ):
        cv.ellipse(cx, cy, rx, ry, col, rot=-18, clip=clip)
    cv.circle(880, 560, 190, C("#0a2a5e", 70), clip=clip)   # night terminator
    for cx, cy, r in (
        (665, 400, 20), (692, 392, 25), (720, 400, 19), (778, 434, 22),
        (808, 426, 27), (838, 436, 20), (712, 480, 20), (740, 472, 24),
        (766, 482, 17), (838, 510, 21), (866, 502, 17), (745, 564, 24),
        (778, 556, 28), (810, 566, 20), (648, 452, 15), (672, 446, 18),
    ):  # puffy cloud clusters, not plates
        cv.ellipse(cx, cy, r * 1.45, r * 0.62, C("#ffffff", 215), rot=-8, clip=clip)
    cv.arc(wx, wy, 214, 26, 115, 205, C("#ffffff", 42))   # glass sheen
    cv.arc(wx, wy, 196, 10, 125, 180, C("#ffffff", 60))
    for i in range(12):                                    # bolts
        a = math.radians(i * 30 + 15)
        bx, by = wx + 247 * math.cos(a), wy + 247 * math.sin(a)
        cv.circle(bx, by, 10, METAL_L)
        cv.circle(bx, by, 5, METAL_D)
    cv.arc(wx, wy, 264, 7, 150, 330, C("#ffffff", 90))

    # small wall details: gauge + sticky note
    cv.circle(120, 150, 52, METAL_D)
    cv.circle(120, 150, 44, C("#eaf4fa"))
    cv.arc(120, 150, 33, 7, 180, 320, C("#7fd08a"))
    cv.arc(120, 150, 33, 7, 320, 360, RED)
    cv.line(120, 150, 142, 128, 6, DARK)
    cv.circle(120, 150, 7, DARK)
    cv.rrect(838, 700, 118, 118, 6, C("#ffe98a"), rot=6)
    cv.line(858, 738, 936, 730, 6, C("#b89a3a"))
    cv.line(860, 764, 922, 757, 6, C("#b89a3a"))
    cv.circle(897, 770, 17, ORANGE)
    cv.poly([(884, 758), (878, 738), (894, 750)], ORANGE)
    cv.poly([(910, 758), (916, 738), (900, 750)], ORANGE)
    cv.circle(890, 768, 3, DARK)
    cv.circle(904, 768, 3, DARK)

    # ---- floating bits behind the corgi ----
    cv.ellipse(150, 420, 44, 30, NOODLE, rot=-20)          # escaped noodle blob
    cv.ellipse(150, 420, 32, 20, NOODLE_D, rot=-20)
    cv.ellipse(150, 418, 20, 12, NOODLE, rot=-20)
    cv.curve((150, 448), (135, 500), (165, 540), 7, NOODLE)
    for x, y, r in ((210, 300, 13), (250, 255, 9), (180, 640, 11), (905, 610, 10)):
        cv.circle(x, y, r, C("#7fd08a"))                   # peas
        cv.circle(x - r * 0.35, y - r * 0.35, r * 0.32, C("#c9f0c9"))
    cv.rrect(95, 735, 74, 52, 8, RED, rot=-14)             # sauce packet
    cv.rrect(95, 735, 74, 16, 8, GOLD, rot=-14)
    for x, y, r in ((300, 150, 15), (355, 105, 10), (905, 555, 13), (140, 560, 9)):
        cv.circle(x, y, r, C("#bfeaff", 70))               # steam bubbles
        cv.arc(x, y, r - 3, 3, 150, 260, C("#ffffff", 170))

    # ---- corgi: backpack, tail, legs ----
    cv.rrect(215, 520, 105, 185, 34, METAL)
    cv.rrect(232, 545, 72, 60, 14, C("#7cc4ff"))
    cv.circle(268, 640, 17, RED)
    cv.circle(268, 640, 8, GOLD)
    cv.circle(252, 700, 34, CREAM)                         # fluffy tail
    cv.circle(228, 672, 26, CREAM)
    cv.circle(278, 668, 24, WHITE)
    # kicking suit legs + orange boots
    cv.line(385, 745, 330, 845, 74, SUIT)
    cv.line(385, 745, 330, 845, 74, C("#000000", 0))
    cv.ellipse(322, 862, 52, 34, TRIM, rot=28)
    cv.ellipse(308, 850, 30, 18, C("#ff9a55"), rot=28)
    cv.line(520, 750, 585, 835, 74, SUIT)
    cv.ellipse(600, 850, 52, 34, TRIM, rot=-24)
    cv.ellipse(614, 838, 30, 18, C("#ff9a55"), rot=-24)
    cv.arc(300, 800, 58, 7, 100, 190, C("#ffffff", 110))   # kick motion
    cv.arc(625, 790, 58, 7, -20, 70, C("#ffffff", 110))

    # ---- suit body ----
    cv.ellipse(450, 640, 172, 158, SUIT_SH)
    cv.ellipse(442, 632, 168, 154, SUIT)
    cv.ellipse(442, 672, 104, 102, CREAM)                  # belly patch
    cv.arc(442, 640, 150, 16, 25, 155, TRIM)               # belt arc
    cv.rrect(372, 578, 140, 92, 18, METAL_L)               # chest panel
    cv.arc(442, 632, 128, 5, 35, 145, SUIT_SH)
    cv.curve((300, 560), (345, 640), (392, 655), 13, METAL_D)
    cv.curve((300, 560), (345, 640), (392, 655), 7, METAL_L)
    cv.circle(402, 610, 15, RED)
    cv.circle(442, 610, 15, C("#43b06a"))
    cv.circle(482, 610, 15, C("#2e7fd9"))
    cv.rrect(392, 638, 100, 16, 8, METAL_D)
    cv.circle(345, 545, 20, GOLD)                          # mission badge
    cv.circle(345, 545, 12, TRIM)
    cv.ellipse(345, 545, 6, 4, CREAM)

    # waving left arm
    cv.curve((320, 590), (235, 545), (205, 445), 66, SUIT)
    cv.circle(200, 432, 40, ORANGE)                        # paw
    for dx, dy in ((-26, -22), (0, -34), (26, -22)):
        cv.circle(200 + dx, 432 + dy, 15, ORANGE)
    cv.circle(200, 438, 19, PINK)
    cv.arc(200, 432, 66, 7, 140, 235, C("#ffffff", 120))
    cv.arc(200, 432, 88, 7, 150, 225, C("#ffffff", 70))

    # right arm reaching to the chopsticks
    cv.curve((555, 600), (620, 545), (618, 468), 62, SUIT)
    cv.circle(620, 458, 37, ORANGE)

    # ---- ramen cup ----
    cup_x, cup_y = 700, 612
    cv.poly([(cup_x - 92, cup_y - 62), (cup_x + 92, cup_y - 62),
             (cup_x + 66, cup_y + 92), (cup_x - 66, cup_y + 92)], RED)
    cv.poly([(cup_x - 84, cup_y - 8), (cup_x + 84, cup_y - 8),
             (cup_x + 76, cup_y + 42), (cup_x - 76, cup_y + 42)], CREAM)
    cv.circle(cup_x, cup_y + 17, 27, GOLD)
    cv.circle(cup_x, cup_y + 17, 18, RED)
    cv.ellipse(cup_x, cup_y + 17, 10, 7, CREAM)
    cv.ellipse(cup_x, cup_y - 62, 96, 30, RED_D)           # rim
    cv.ellipse(cup_x, cup_y - 64, 86, 24, BROTH)
    for cx, cy, rx, ry in ((660, 542, 40, 15), (712, 536, 44, 16),
                           (688, 552, 48, 15), (738, 550, 32, 12)):
        cv.ellipse(cx, cy, rx, ry, NOODLE)
    cv.ellipse(650, 532, 27, 19, WHITE)                    # egg half
    cv.circle(650, 532, 11, GOLD)
    cv.circle(752, 534, 19, WHITE)                         # narutomaki
    cv.arc(752, 534, 11, 6, 0, 300, PINK)
    cv.circle(752, 534, 4, PINK)
    for x, y in ((700, 528), (725, 545), (672, 552)):
        cv.circle(x, y, 8, C("#43b06a"))
    # paw gripping the cup
    cv.circle(612, 640, 34, ORANGE)
    for dy in (-18, 0, 18):
        cv.circle(640, 640 + dy, 13, ORANGE)

    # chopsticks lifting noodles
    cv.line(585, 405, 690, 548, 12, C("#8a5a2b"))
    cv.line(628, 392, 708, 542, 12, C("#a06a33"))
    cv.circle(612, 450, 33, ORANGE)                        # paw over sticks
    for dx, dy in ((-18, -16), (8, -22), (24, -6)):
        cv.circle(612 + dx, 450 + dy, 14, ORANGE)

    # ---- head ----
    hx, hy = 430, 392
    cv.poly([(hx - 118, hy - 62), (hx - 152, hy - 196), (hx - 38, hy - 118)], ORANGE_D)
    cv.poly([(hx + 118, hy - 62), (hx + 152, hy - 196), (hx + 38, hy - 118)], ORANGE_D)
    cv.poly([(hx - 112, hy - 84), (hx - 132, hy - 168), (hx - 60, hy - 112)], PINK)
    cv.poly([(hx + 112, hy - 84), (hx + 132, hy - 168), (hx + 60, hy - 112)], PINK)
    cv.ellipse(hx, hy, 152, 128, ORANGE)
    cv.ellipse(hx, hy - 58, 96, 62, C("#f4a558"))         # forehead light
    cv.ellipse(hx, hy + 58, 104, 74, CREAM)                # muzzle blaze
    cv.ellipse(hx, hy - 6, 34, 88, CREAM)
    cv.ellipse(hx - 112, hy + 42, 34, 22, C("#f7a8b8", 170))  # blush
    cv.ellipse(hx + 112, hy + 42, 34, 22, C("#f7a8b8", 170))
    # happy eyes
    for ex in (hx - 62, hx + 62):
        cv.ellipse(ex, hy - 22, 21, 27, DARK)
        cv.circle(ex - 7, hy - 33, 8, WHITE)
        cv.circle(ex + 6, hy - 12, 4, WHITE)
    cv.arc(hx - 62, hy - 62, 30, 8, 200, 320, ORANGE_D)    # brows
    cv.arc(hx + 62, hy - 62, 30, 8, 220, 340, ORANGE_D)
    cv.ellipse(hx, hy + 34, 27, 19, DARK)                  # nose
    cv.ellipse(hx - 8, hy + 27, 9, 6, C("#ffffff", 200))
    # open slurping mouth + tongue
    cv.ellipse(hx + 8, hy + 82, 46, 34, C("#7a2d2d"))
    cv.ellipse(hx + 8, hy + 96, 34, 20, TONGUE)
    cv.ellipse(hx + 8, hy + 122, 22, 26, TONGUE)
    cv.line(hx + 8, hy + 104, hx + 8, hy + 140, 5, C("#d6537c"))

    # helmet bubble over the head
    cv.arc(hx, hy - 8, 192, 15, 0, 360, C("#cfeeff", 150))
    cv.arc(hx, hy - 8, 192, 5, 0, 360, C("#ffffff", 210))
    cv.arc(hx, hy - 8, 168, 13, 140, 235, C("#ffffff", 110))
    cv.arc(hx, hy - 8, 150, 7, 155, 215, C("#ffffff", 150))
    cv.rrect(hx - 78, hy + 168, 156, 30, 14, METAL)        # collar ring
    cv.circle(hx - 52, hy + 183, 8, METAL_D)
    cv.circle(hx + 52, hy + 183, 8, METAL_D)
    # a stray noodle stuck on the helmet
    cv.curve((hx + 128, hy - 128), (hx + 168, hy - 88), (hx + 142, hy - 40), 8, NOODLE)
    cv.circle(hx + 142, hy - 36, 9, NOODLE)

    # ---- the great slurp: noodles from chopsticks to mouth ----
    for off, col, w in ((-14, NOODLE_D, 9), (0, NOODLE, 11), (14, NOODLE_D, 8)):
        cv.curve((694 + off, 545), (640 + off, 505), (575, 472 + off // 2), w, col)
        cv.curve((575, 472 + off // 2), (530, 448 + off // 2), (494, 470 + off // 2), w, col)
    cv.curve((762, 548), (800, 605), (772, 655), 8, NOODLE)  # dangling strand
    cv.circle(772, 659, 8, NOODLE)
    for x, y, r in ((560, 452, 7), (600, 478, 5), (525, 488, 5)):
        cv.circle(x, y, r, C("#ffd9a0"))                   # broth droplets

    # foreground floating treats
    cv.ellipse(868, 858, 34, 24, WHITE)                    # drifting egg
    cv.circle(868, 858, 13, GOLD)
    cv.curve((120, 880), (175, 845), (225, 888), 8, NOODLE)
    cv.circle(228, 890, 8, NOODLE)

    # ---- plaque ----
    cv.rrect(312, 918, 400, 62, 16, C("#0c2836", 225))
    cv.rrect(312, 918, 400, 62, 16, C("#000000", 0))
    draw_text(cv, "ZERO-G RAMEN!", 512, 949, 6.4, GOLD)


def downsample(cv):
    out = bytearray(W * W * 3)
    src = cv.buf
    for y in range(W):
        r0 = (2 * y) * S * 3
        r1 = (2 * y + 1) * S * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    cv = Canvas()
    draw(cv)
    rgb = downsample(cv)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, rgb)
    print(f"wrote {path}: {W}x{W} PNG, {size} bytes")


if __name__ == "__main__":
    main()
