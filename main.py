#!/usr/bin/env python3
"""Deny Everything: a cat caught on the keyboard, drawn from scratch.

Stdlib-only deterministic renderer. Writes one 1024x1024 PNG to
$MAKEFUN_OUTPUT_DIR/entry.png (falling back to this script's folder).
The gag, in one glance: a huge orange cat sits ON the keyboard, one
paw raised in denial, the other still planted on ENTER, a crooked
halo over its innocent face -- while the screen behind it glows with
gibberish and the words SENT TO BOSS.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for antialiased edges

# palette (r, g, b)
INK = (38, 30, 46)
WALL_TOP = (24, 34, 66)
WALL_BOT = (16, 58, 74)
DESK = (52, 38, 58)
BEZEL = (26, 28, 44)
SCREEN = (196, 246, 220)
SCREEN_LINE = (18, 92, 70)
BANNER = (220, 48, 64)
CREAM = (255, 246, 226)
FUR = (245, 150, 52)
FUR_DARK = (205, 102, 30)
FUR_LIGHT = (255, 205, 140)
PINK = (250, 140, 160)
GOLD = (255, 205, 60)
KEY = (238, 240, 248)
KEY_EDGE = (150, 158, 190)
BOARD = (58, 62, 96)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.w = W * SS
        self.h = H * SS
        self.px = bytearray(self.w * self.h * 3)

    def _set(self, x, y, col, alpha=255):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha == 255:
                self.px[i:i + 3] = bytes(col)
            else:
                a = alpha / 255.0
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - a) + col[k] * a)

    def rect(self, x0, y0, x1, y1, col, alpha=255):
        for y in range(int(y0 * SS), int(y1 * SS)):
            for x in range(int(x0 * SS), int(x1 * SS)):
                self._set(x, y, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        for y in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            for x in range(int((cx - rx) * SS), int((cx + rx) * SS) + 1):
                dx = (x / SS - cx) / rx
                dy = (y / SS - cy) / ry
                if dx * dx + dy * dy <= 1.0:
                    self._set(x, y, col, alpha)

    def ring(self, cx, cy, rx, ry, col, tilt=0.0, inner=0.62):
        ct, st = math.cos(tilt), math.sin(tilt)
        R = max(rx, ry) + 4
        for y in range(int((cy - R) * SS), int((cy + R) * SS) + 1):
            for x in range(int((cx - R) * SS), int((cx + R) * SS) + 1):
                dx, dy = x / SS - cx, y / SS - cy
                u = (dx * ct + dy * st) / rx
                v = (-dx * st + dy * ct) / ry
                d = u * u + v * v
                if inner <= d <= 1.0:
                    self._set(x, y, col)

    def polygon(self, pts, col, alpha=255):
        ys = [p[1] for p in pts]
        for y in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = y / SS
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= fy < y1) or (y1 <= fy < y0):
                    nodes.append(x0 + (fy - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                for x in range(int(nodes[i] * SS), int(nodes[i + 1] * SS) + 1):
                    self._set(x, y, col, alpha)

    def rrect(self, x0, y0, x1, y1, r, col, alpha=255):
        self.rect(x0 + r, y0, x1 - r, y1, col, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, col, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.ellipse(cx, cy, r, r, col, alpha)

    def line(self, x0, y0, x1, y1, width, col, alpha=255):
        r = width / 2.0
        lo_x, hi_x = min(x0, x1) - r, max(x0, x1) + r
        lo_y, hi_y = min(y0, y1) - r, max(y0, y1) + r
        dx, dy = x1 - x0, y1 - y0
        seg = dx * dx + dy * dy or 1.0
        for y in range(int(lo_y * SS), int(hi_y * SS) + 1):
            for x in range(int(lo_x * SS), int(hi_x * SS) + 1):
                fx, fy = x / SS, y / SS
                t = max(0.0, min(1.0, ((fx - x0) * dx + (fy - y0) * dy) / seg))
                ex, ey = fx - (x0 + t * dx), fy - (y0 + t * dy)
                if ex * ex + ey * ey <= r * r:
                    self._set(x, y, col, alpha)

    def curve(self, p0, p1, p2, width, col, alpha=255):
        prev = p0
        for i in range(1, 25):
            t = i / 24.0
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            self.line(prev[0], prev[1], x, y, width, col, alpha)
            prev = (x, y)

    def outline_ellipse(self, cx, cy, rx, ry, width, col):
        self.ring(cx, cy, rx, ry, col, inner=max(0.0, 1.0 - width / min(rx, ry)))

    def save_png(self, path):
        raw = bytearray()
        for y in range(H):
            raw.append(0)
            for x in range(W):
                acc = [0, 0, 0]
                for sy in range(SS):
                    base = ((y * SS + sy) * self.w + x * SS) * 3
                    for sx in range(SS):
                        i = base + sx * 3
                        acc[0] += self.px[i]
                        acc[1] += self.px[i + 1]
                        acc[2] += self.px[i + 2]
                n = SS * SS
                raw += bytes((acc[0] // n, acc[1] // n, acc[2] // n))

        def chunk(tag, data):
            body = tag + data
            return (struct.pack(">I", len(data)) + body
                    + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as fh:
            fh.write(png)


# 5x7 bitmap glyphs, one string per row
FONT = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "J": ("..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", ".#.#.", "..#..", "..#..", "..#..", ".#.#.", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    "0": (".###.", "#..##", "#.#.#", "##..#", "#...#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": ("#####", "...#.", "..#..", "...#.", "....#", "#...#", ".###."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", "..#..", "..#..", "..#.."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    ";": (".....", "..#..", "..#..", ".....", "..#..", "..#..", ".#..."),
    ":": (".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."),
    ",": (".....", ".....", ".....", ".....", "..#..", "..#..", ".#..."),
    ".": (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "?": (".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."),
    "'": ("..#..", "..#..", ".#...", ".....", ".....", ".....", "....."),
    "/": ("....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."),
    "-": (".....", ".....", ".....", "#####", ".....", ".....", "....."),
    " ": (".....",) * 7,
}


def text(c, x, y, s, scale, col, bold=False, spacing=1):
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT["?"])
        for row, line in enumerate(glyph):
            for col_i, bit in enumerate(line):
                if bit == "#":
                    px = cx + col_i * scale
                    py = y + row * scale
                    c.rect(px, py, px + scale, py + scale, col)
                    if bold:
                        c.rect(px + scale * 0.55, py,
                               px + scale * 1.55, py + scale, col)
        cx += (5 + spacing) * scale
    return cx


def text_w(s, scale, spacing=1):
    return len(s) * (5 + spacing) * scale - spacing * scale


def draw_room(c):
    for y in range(0, 1024, 4):
        t = y / 1024.0
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        c.rect(0, y, 1024, y + 4, col)
    # faint stars / dust in the dark room
    for sx, sy, r in ((60, 300, 4), (150, 470, 3), (950, 500, 4),
                      (880, 560, 3), (40, 620, 3), (990, 640, 3)):
        c.ellipse(sx, sy, r, r, (150, 200, 220), alpha=120)
    c.rect(0, 930, 1024, 1024, DESK)
    c.rect(0, 930, 1024, 944, (84, 62, 92))


def draw_monitor(c):
    # stand peeking behind the keyboard
    c.polygon([(700, 430), (800, 430), (840, 760), (660, 760)], BEZEL)
    c.rrect(330, 36, 996, 452, 26, BEZEL)
    c.rrect(356, 62, 970, 426, 14, SCREEN)
    # window dots
    for i, col in enumerate(((240, 90, 90), (250, 200, 80), (90, 210, 130))):
        c.ellipse(386 + i * 34, 88, 10, 10, col)
    # the gibberish the cat just typed, big and glowing
    lines = ("ASDFGHJKL;;;;", "QWERTYUIOP123", "ZXCVBNM,,,,,,")
    for i, line in enumerate(lines):
        text(c, 392, 178 + i * 56, line, 7, SCREEN_LINE, bold=True)
    # cursor block after the last line
    c.rect(392 + text_w(lines[2], 7) + 14, 290 + 34, 392 + text_w(lines[2], 7) + 44, 290 + 56, SCREEN_LINE)
    # twist banner up top where nothing covers it: it already went out
    c.rrect(552, 66, 950, 138, 14, BANNER)
    msg = "SENT TO BOSS!"
    text(c, 751 - text_w(msg, 5) / 2, 84, msg, 5, WHITE, bold=True)
    # screen glow spilling onto the desk
    c.ellipse(700, 470, 330, 60, (120, 240, 200), alpha=36)


def draw_keyboard(c):
    # board in slight perspective
    c.polygon([(28, 768), (996, 768), (1024, 1006), (0, 1006)], BOARD)
    c.polygon([(28, 768), (996, 768), (1004, 812), (20, 812)], (84, 90, 132))
    rows = ("QWERTYUIOP", "ASDFGHJKL;", "ZXCVBNM,.")
    for r, row in enumerate(rows):
        y = 786 + r * 66
        x = 52 + r * 34
        for ch in row:
            c.rrect(x, y, x + 76, y + 54, 10, KEY_EDGE)
            c.rrect(x + 3, y + 3, x + 73, y + 46, 8, KEY)
            text(c, x + 38 - text_w(ch, 4) / 2, y + 12, ch, 4, INK, bold=True)
            x += 88
    # space bar, half sat on
    c.rrect(300, 950, 700, 998, 12, KEY_EDGE)
    c.rrect(304, 953, 696, 990, 10, KEY)
    # the big red ENTER key the paw is still pressing
    c.rrect(742, 884, 982, 992, 14, (150, 30, 44))
    c.rrect(748, 888, 976, 978, 12, BANNER)
    text(c, 862 - text_w("ENTER", 6) / 2, 940, "ENTER", 6, WHITE, bold=True)
    # a couple of keycaps knocked into the air
    for kx, ky, ch, tilt in ((120, 690, "?", 0), (922, 668, "!", 0), (856, 596, "K", 0)):
        c.rrect(kx - 34, ky - 34, kx + 34, ky + 34, 12, KEY_EDGE)
        c.rrect(kx - 30, ky - 30, kx + 30, ky + 24, 10, KEY)
        text(c, kx - text_w(ch, 6) / 2, ky - 21, ch, 6, BANNER, bold=True)


def draw_cat(c):
    # tail curling up on the right, striped
    c.curve((640, 880), (880, 900), (905, 640), 62, FUR)
    c.curve((640, 880), (880, 900), (905, 640), 62, FUR)
    for tx, ty in ((852, 842), (888, 762), (900, 682)):
        c.line(tx - 26, ty + 10, tx + 26, ty - 14, 20, FUR_DARK)
    # body: a loaf planted squarely ON the keys
    c.ellipse(430, 800, 300, 210, FUR)
    c.ellipse(430, 846, 210, 150, FUR_LIGHT)
    for sx in (250, 340, 520, 600):
        c.line(sx, 640, sx - 14, 716, 22, FUR_DARK)
    # hind paw draped over the front keys
    c.ellipse(212, 936, 96, 52, FUR)
    c.ellipse(212, 944, 62, 34, FUR_LIGHT)
    for dx in (-34, 0, 34):
        c.line(212 + dx, 912, 212 + dx, 938, 7, FUR_DARK)

    # raised denying paw: pad facing the viewer, "stop, not me"
    c.line(600, 760, 742, 600, 92, FUR)
    c.ellipse(758, 560, 78, 88, FUR)
    c.ellipse(758, 580, 40, 46, PINK)
    for dx, dy in ((-48, -52), (-16, -70), (18, -70), (50, -50)):
        c.ellipse(758 + dx, 560 + dy, 19, 25, PINK)
    c.outline_ellipse(758, 560, 78, 88, 7, FUR_DARK)

    # planted paw on ENTER, toes splayed
    c.line(560, 820, 790, 868, 96, FUR)
    c.ellipse(824, 878, 96, 56, FUR)
    for dx in (-58, -20, 20, 58):
        c.ellipse(824 + dx, 852, 24, 30, FUR)
        c.line(824 + dx, 832, 824 + dx, 860, 7, FUR_DARK)
    # click burst where paw meets key
    for ang in (-2.6, -2.0, -1.2, -0.5):
        x0 = 824 + 108 * math.cos(ang)
        y0 = 872 + 84 * math.sin(ang)
        x1 = 824 + 150 * math.cos(ang)
        y1 = 872 + 118 * math.sin(ang)
        c.line(x0, y0, x1, y1, 11, GOLD)

    # ears (one folded back, guilty)
    c.polygon([(196, 392), (176, 196), (356, 292)], FUR)
    c.polygon([(216, 356), (208, 248), (312, 304)], PINK)
    c.polygon([(560, 300), (688, 208), (668, 420)], FUR)
    c.polygon([(584, 316), (652, 256), (642, 380)], PINK)

    # head, huge and close
    c.ellipse(430, 480, 262, 228, FUR)
    c.ellipse(430, 566, 170, 128, FUR_LIGHT)
    # forehead stripes
    for dx, tilt in ((-92, -18), (0, 0), (92, 18)):
        c.line(430 + dx, 272, 430 + dx + tilt, 348, 24, FUR_DARK)
    c.line(196, 470, 262, 492, 20, FUR_DARK)
    c.line(664, 470, 598, 492, 20, FUR_DARK)

    # crooked halo: innocence, slightly slipped
    c.ring(492, 188, 122, 32, GOLD, tilt=-0.16, inner=0.55)
    c.ring(492, 188, 122, 32, (255, 236, 150), tilt=-0.16, inner=0.78)

    # raised innocent brows
    c.curve((252, 392), (318, 356), (388, 388), 17, INK)
    c.curve((472, 388), (542, 356), (608, 392), 17, INK)
    # enormous pleading eyes, glancing up at the viewer
    for ex in (322, 538):
        c.ellipse(ex, 472, 74, 86, WHITE)
        c.outline_ellipse(ex, 472, 74, 86, 8, INK)
        c.ellipse(ex - 12, 452, 40, 52, (34, 120, 90))
        c.ellipse(ex - 12, 452, 21, 34, INK)
        c.ellipse(ex - 26, 428, 13, 17, WHITE)
        c.ellipse(ex + 8, 478, 7, 9, WHITE)
    # nose and tiny "o" of denial
    c.polygon([(404, 560), (456, 560), (430, 590)], PINK)
    c.outline_ellipse(430, 632, 27, 34, 11, INK)
    # blush and one guilty sweat drop
    c.ellipse(258, 584, 52, 26, PINK, alpha=150)
    c.ellipse(602, 584, 52, 26, PINK, alpha=150)
    c.polygon([(668, 330), (638, 398), (698, 398)], (110, 200, 250))
    c.ellipse(668, 398, 30, 26, (110, 200, 250))
    c.ellipse(656, 392, 9, 13, WHITE)
    # whiskers
    for wy, tilt in ((548, -16), (584, 0), (620, 18)):
        c.line(300, wy, 128, wy + tilt, 7, WHITE)
        c.line(560, wy, 688, wy + tilt, 7, WHITE)


def draw_front_keys(c):
    # front row of keys in front of the belly: the cat is ON the board,
    # and the board keeps going under it
    for kx, ch in ((352, "B"), (448, "N"), (544, "M")):
        c.rrect(kx, 952, kx + 84, 1004, 10, KEY_EDGE)
        c.rrect(kx + 3, 955, kx + 81, 996, 8, KEY)
        text(c, kx + 42 - text_w(ch, 4) / 2, 964, ch, 4, INK, bold=True)


def draw_bubble(c):
    # speech bubble top-left, tail down to the cat
    c.polygon([(210, 196), (300, 196), (356, 300)], CREAM)
    c.rrect(24, 28, 452, 210, 44, CREAM)
    c.rrect(24, 28, 452, 210, 44, CREAM)
    for x0, y0, x1, y1 in ((24, 72, 24, 166), (452, 72, 452, 166),
                           (68, 28, 408, 28), (68, 210, 408, 210)):
        c.line(x0, y0, x1, y1, 9, INK)
    line1, line2 = "I DID", "NOTHING!"
    text(c, 238 - text_w(line1, 9) / 2, 50, line1, 9, INK, bold=True)
    text(c, 238 - text_w(line2, 8) / 2, 132, line2, 8, BANNER, bold=True)


def main():
    c = Canvas()
    draw_room(c)
    draw_monitor(c)
    draw_keyboard(c)
    draw_cat(c)
    draw_front_keys(c)
    draw_bubble(c)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.path.dirname(
        os.path.abspath(__file__))
    os.makedirs(out_dir, exist_ok=True)
    c.save_png(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
