#!/usr/bin/env python3
"""A tiny earnest kitchen robot, dusted in flour, proudly holding a
hilariously lopsided sourdough loaf. Pure standard library: the whole
1024x1024 picture is drawn programmatically (2x supersampled for smooth
edges) and written as a PNG to /output/entry.png.
"""
import math
import os
import struct
import sys
import zlib

S = 1024          # final size
SS = 2            # supersampling factor
W = S * SS


def C(hexstr):
    h = hexstr.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


# palette
INK = C('#4a2c20')        # warm dark outline
WALL_T, WALL_B = C('#f8dcb4'), C('#f2b183')
HALO = C('#ffedc9')
COUNTER_T, COUNTER_B = C('#c07a45'), C('#8a4f2a')
MINT, MINT_D, MINT_L = C('#7fd1c0'), C('#4aa893'), C('#b8ecdd')
FACE = C('#22404e')
CREAM = C('#fff6e3')
PINK = C('#ff9d9d')
CRUST, CRUST_D, CRUST_L = C('#dd9040'), C('#b96a26'), C('#f6bd72')
SCORE = C('#ffe3b3')
WOOD, WOOD_D = C('#a96a38'), C('#7d4a22')
WHITE = C('#ffffff')
RED = C('#e4573d')
YELLOW = C('#ffc94d')


class Canvas:
    def __init__(self):
        self.px = bytearray(W * W * 3)

    def span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(W - 1, int(round(x1)))
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.px[i:i + n * 3] = bytes(col) * n
        else:
            a = alpha
            b = 1.0 - a
            r, g, bl = col
            px = self.px
            for j in range(i, i + n * 3, 3):
                px[j] = int(px[j] * b + r * a)
                px[j + 1] = int(px[j + 1] * b + g * a)
                px[j + 2] = int(px[j + 2] * b + bl * a)

    def vgrad(self, y0, y1, top, bot):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = (y / SS - y0) / max(1.0, y1 - y0)
            col = tuple(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
            self.span(y, 0, W - 1, col)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0, outline=None, ow=5):
        if outline is not None:
            self.ellipse(cx, cy, rx + ow, ry + ow, outline, alpha)
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0, outline=None, ow=5):
        self.ellipse(cx, cy, r, r, col, alpha, outline, ow)

    def rrect(self, x0, y0, x1, y1, r, col, alpha=1.0, outline=None, ow=5):
        if outline is not None:
            self.rrect(x0 - ow, y0 - ow, x1 + ow, y1 + ow, r + ow, outline, alpha)
        r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
        for yy in range(int(y0 * SS), int(y1 * SS) + 1):
            y = yy / SS
            inset = 0.0
            if y < y0 + r:
                d = y0 + r - y
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            elif y > y1 - r:
                d = y - (y1 - r)
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            self.span(yy, (x0 + inset) * SS, (x1 - inset) * SS, col, alpha)

    def poly(self, pts, col, alpha=1.0, outline=None, ow=5):
        if outline is not None:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            big = []
            for x, y in pts:
                dx, dy = x - cx, y - cy
                d = math.hypot(dx, dy) or 1.0
                big.append((x + dx / d * ow, y + dy / d * ow))
            self.poly(big, outline, alpha)
        ys = [p[1] for p in pts]
        n = len(pts)
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS + 0.001
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, col, alpha)

    def capsule(self, x1, y1, x2, y2, r, col, alpha=1.0, outline=None, ow=4):
        if outline is not None:
            self.capsule(x1, y1, x2, y2, r + ow, outline, alpha)
        dx, dy = x2 - x1, y2 - y1
        d = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / d * r, dx / d * r
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
        self.circle(x1, y1, r, col, alpha)
        self.circle(x2, y2, r, col, alpha)

    def line(self, pts, r, col, alpha=1.0, outline=None, ow=3):
        for i in range(len(pts) - 1):
            self.capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                         r, col, alpha, outline, ow)

    def arc(self, cx, cy, rx, ry, a0, a1, r, col, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * 40))
        pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
                cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
               for i in range(steps + 1)]
        self.line(pts, r, col, alpha)


def chaikin(pts, iters=3, closed=True):
    for _ in range(iters):
        out = []
        n = len(pts)
        rng = range(n) if closed else range(n - 1)
        if not closed:
            out.append(pts[0])
        for i in rng:
            p, q = pts[i], pts[(i + 1) % n]
            out.append((p[0] * 0.75 + q[0] * 0.25, p[1] * 0.75 + q[1] * 0.25))
            out.append((p[0] * 0.25 + q[0] * 0.75, p[1] * 0.25 + q[1] * 0.75))
        if not closed:
            out.append(pts[-1])
        pts = out
    return pts


def blob(cv, cx, cy, r, col, alpha=1.0, outline=None, wob=0.16, seed=1.0, squash=1.0):
    pts = []
    for i in range(28):
        a = i / 28 * 2 * math.pi
        rr = r * (1 + wob * math.sin(3 * a + seed) + wob * 0.6 * math.sin(5 * a + seed * 2))
        pts.append((cx + rr * math.cos(a), cy + rr * squash * math.sin(a)))
    cv.poly(chaikin(pts, 2), col, alpha, outline, 4)


def heart(cv, cx, cy, s, col, alpha=1.0):
    pts = []
    for i in range(40):
        t = i / 40 * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s / 16, cy - y * s / 16))
    cv.poly(pts, col, alpha)


def sparkle(cv, cx, cy, s, col=YELLOW):
    pts = []
    for i in range(8):
        a = i * math.pi / 4
        r = s if i % 2 == 0 else s * 0.32
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    cv.poly(pts, col)


def draw():
    cv = Canvas()
    # --- backdrop: warm kitchen wall, halo, counter ---
    cv.vgrad(0, 836, WALL_T, WALL_B)
    cv.circle(512, 452, 392, HALO, 0.75)
    cv.circle(512, 452, 318, HALO, 0.55)
    for y in (150, 300, 620, 740):                     # faint tile lines
        cv.rrect(0, y, 1024, y + 4, 2, WHITE, 0.13)
    cv.vgrad(836, 1024, COUNTER_T, COUNTER_B)
    cv.rrect(0, 830, 1024, 846, 4, WOOD_D)
    for x in (140, 420, 700, 920):                     # counter planks
        cv.rrect(x, 850, x + 5, 1024, 2, WOOD_D, 0.35)
    cv.ellipse(512, 872, 300, 34, INK, 0.18)           # soft shadow

    # flour sack (left) and rolling pin (right): small kitchen cues
    cv.poly(chaikin([(118, 838), (112, 742), (140, 712), (206, 712),
                     (232, 744), (228, 838)], 2), C('#e8d3ac'), 1, INK, 4)
    cv.ellipse(172, 716, 46, 18, WHITE, 1, INK, 4)
    heart(cv, 172, 786, 26, C('#d9a05b'))
    cv.capsule(726, 856, 884, 836, 20, C('#e3b47e'), 1, INK, 4)
    cv.capsule(698, 860, 732, 855, 10, WOOD_D, 1, INK, 3)
    cv.capsule(878, 837, 912, 832, 10, WOOD_D, 1, INK, 3)
    blob(cv, 300, 856, 42, WHITE, 0.85, None, 0.25, 3.0, 0.32)   # spilt flour
    blob(cv, 712, 866, 34, WHITE, 0.7, None, 0.25, 5.0, 0.3)

    # --- arms up, straining proudly (behind body/tray) ---
    for sx, ex, hx in ((424, 356, 336), (600, 668, 690)):
        cv.capsule(sx, 648, ex, 500, 27, MINT_D, 1, INK, 5)
        cv.capsule(ex, 500, hx, 362, 24, MINT_D, 1, INK, 5)
        cv.circle(ex, 500, 30, MINT, 1, INK, 5)        # elbow joint
        cv.circle(ex, 500, 11, YELLOW, 1, INK, 3)
        cv.circle(sx, 648, 34, MINT, 1, INK, 5)        # shoulder

    # --- legs and feet (one knee buckled under the weight) ---
    cv.capsule(468, 782, 458, 830, 24, MINT_D, 1, INK, 5)
    cv.capsule(556, 782, 588, 812, 24, MINT_D, 1, INK, 5)
    cv.capsule(588, 812, 566, 834, 22, MINT_D, 1, INK, 5)
    cv.ellipse(452, 846, 52, 24, RED, 1, INK, 5)
    cv.ellipse(578, 848, 52, 24, RED, 1, INK, 5)
    blob(cv, 452, 834, 26, WHITE, 0.8, None, 0.3, 7.0, 0.4)  # flour on shoe

    # --- body ---
    cv.rrect(408, 606, 616, 800, 74, MINT, 1, INK, 6)
    cv.rrect(408, 606, 520, 800, 74, MINT_L, 0.45)     # sheen
    cv.rrect(452, 650, 572, 762, 44, CREAM, 1, INK, 5)  # belly panel
    cv.circle(512, 700, 34, WHITE, 1, INK, 4)          # gauge
    cv.arc(512, 700, 24, 24, math.pi * 0.85, math.pi * 2.05, 5, RED)
    cv.capsule(512, 700, 530, 682, 5, INK)             # needle: max pride
    cv.circle(512, 700, 7, INK)
    heart(cv, 512, 745, 15, RED)
    for bx in (448, 576):                              # rivets
        cv.circle(bx, 632, 8, YELLOW, 1, INK, 3)
    blob(cv, 592, 640, 30, WHITE, 0.85, None, 0.3, 2.0, 0.7)  # flour dust
    blob(cv, 438, 772, 24, WHITE, 0.8, None, 0.3, 9.0, 0.7)

    # --- head ---
    cv.rrect(356, 428, 668, 640, 96, MINT, 1, INK, 6)
    cv.rrect(356, 428, 486, 640, 96, MINT_L, 0.4)
    cv.circle(348, 540, 30, YELLOW, 1, INK, 5)         # ear knobs
    cv.circle(676, 540, 30, YELLOW, 1, INK, 5)
    cv.circle(348, 540, 12, RED, 1, INK, 3)
    cv.circle(676, 540, 12, RED, 1, INK, 3)
    cv.rrect(390, 462, 634, 612, 72, FACE, 1, INK, 5)  # face screen
    # big eyes gazing up at the loaf, full of pride
    for ex in (462, 562):
        cv.ellipse(ex, 528, 37, 46, WHITE)
        cv.ellipse(ex, 508, 19, 25, INK)
        cv.circle(ex - 7, 498, 8, WHITE)
        cv.circle(ex + 8, 518, 4, WHITE)
    mouth = chaikin([(474, 556), (550, 556), (538, 592), (512, 600), (486, 592)], 3)
    cv.poly(mouth, C('#7a2e22'))                       # open proud grin
    cv.ellipse(512, 588, 18, 10, PINK)                 # tongue
    cv.rrect(482, 554, 542, 566, 6, WHITE)             # top teeth
    cv.ellipse(420, 562, 24, 14, PINK, 0.85)           # cheeks
    cv.ellipse(604, 562, 24, 14, PINK, 0.85)
    blob(cv, 618, 486, 26, WHITE, 0.9, None, 0.3, 4.0, 0.75)  # flour smudge
    blob(cv, 398, 606, 20, WHITE, 0.75, None, 0.3, 6.0, 0.7)

    # --- the board, tilted under the load ---
    board = [(214, 352), (810, 306), (818, 340), (222, 386)]
    cv.poly(chaikin(board, 1), WOOD, 1, INK, 6)
    cv.line([(250, 362), (780, 318)], 4, WOOD_D, 0.6)

    # --- THE LOAF: enormous, gloriously lopsided, drooping off the board ---
    loaf = [(268, 344), (252, 262), (292, 176), (372, 116), (470, 96),
            (560, 122), (630, 176), (700, 214), (766, 238), (806, 292),
            (812, 362), (788, 428), (736, 452), (700, 420), (688, 366),
            (640, 338), (520, 330), (392, 340)]
    loaf = chaikin(loaf, 3)
    cv.poly(loaf, CRUST, 1, INK, 7)
    # shading: pale dome highlight, deep shadow under the droop
    cv.ellipse(430, 196, 168, 92, CRUST_L, 0.4)
    cv.ellipse(392, 168, 96, 52, SCORE, 0.35)
    cv.ellipse(742, 392, 66, 58, CRUST_D, 0.55)
    cv.ellipse(520, 322, 220, 30, CRUST_D, 0.35)
    # score slashes
    for (x, y, ln) in ((338, 208, 66), (442, 174, 76), (552, 190, 62), (650, 238, 50)):
        leaf = chaikin([(x - ln / 2, y + 16), (x - ln / 6, y - 20),
                        (x + ln / 2, y - 16), (x + ln / 6, y + 18)], 3)
        cv.poly(leaf, SCORE, 0.95)
        cv.capsule(x - ln / 3, y + 8, x + ln / 3, y - 8, 3, CRUST_D, 0.45)
    # flour dusting on the crust
    blob(cv, 330, 286, 40, WHITE, 0.55, None, 0.3, 11.0, 0.55)
    blob(cv, 606, 156, 34, WHITE, 0.5, None, 0.3, 13.0, 0.55)
    blob(cv, 756, 300, 30, WHITE, 0.45, None, 0.3, 15.0, 0.6)

    # hands gripping the board from below
    for hx, hy in ((336, 376), (690, 348)):
        cv.circle(hx, hy, 34, MINT, 1, INK, 5)
        for fx in (-18, 0, 18):
            cv.capsule(hx + fx, hy - 6, hx + fx, hy - 34, 10, MINT, 1, INK, 3)
        blob(cv, hx - 12, hy + 12, 18, WHITE, 0.85, None, 0.3, 17.0, 0.7)

    # --- chef hat, squished flat between head and board ---
    hat = [(368, 472), (356, 428), (322, 410), (330, 372), (380, 356),
           (420, 338), (478, 340), (524, 356), (566, 366), (578, 402),
           (548, 434), (520, 460), (496, 476)]
    cv.poly(chaikin(hat, 3), WHITE, 1, INK, 6)
    cv.poly([(374, 436), (504, 440), (496, 476), (368, 472)],
            C('#f1e4cb'), 1, INK, 4)                   # hat band
    cv.arc(430, 398, 44, 34, math.pi * 1.15, math.pi * 1.75, 4, C('#e3d2b2'))
    cv.arc(500, 402, 36, 28, math.pi * 1.2, math.pi * 1.8, 4, C('#e3d2b2'))
    blob(cv, 432, 392, 30, C('#f6ead2'), 0.9, None, 0.25, 8.0, 0.75)

    # --- steam curls and pride sparkles ---
    for sx, ph in ((392, 0.0), (512, 1.6), (624, 3.1)):
        pts = [(sx + 22 * math.sin(ph + t * 2.4), 78 - t * 46) for t in
               [i / 16 for i in range(17)]]
        cv.line(pts, 9, WHITE, 0.75)
    heart(cv, 512, 44, 17, PINK, 0.95)
    sparkle(cv, 196, 196, 30)
    sparkle(cv, 836, 168, 26)
    sparkle(cv, 858, 470, 22)
    sparkle(cv, 168, 500, 20)
    # flour puffs drifting in the air
    for (x, y, r, a) in ((262, 452, 20, 0.6), (772, 540, 24, 0.55),
                         (300, 640, 16, 0.5), (724, 668, 18, 0.5)):
        blob(cv, x, y, r, WHITE, a, None, 0.3, x * 0.01, 0.8)
    return cv


def downsample(cv):
    """2x2 box filter -> final 1024x1024 RGB bytes."""
    src, out = cv.px, bytearray(S * S * 3)
    row = W * 3
    for y in range(S):
        i0 = (2 * y) * row
        i1 = i0 + row
        o = y * S * 3
        for x in range(S):
            a = i0 + x * 6
            b = i1 + x * 6
            out[o] = (src[a] + src[a + 3] + src[b] + src[b + 3]) >> 2
            out[o + 1] = (src[a + 1] + src[a + 4] + src[b + 1] + src[b + 4]) >> 2
            out[o + 2] = (src[a + 2] + src[a + 5] + src[b + 2] + src[b + 5]) >> 2
            o += 3
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = S * 3
    for y in range(S):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', struct.pack('>IIBBBBB', S, S, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', zlib.compress(bytes(raw), 9)) +
           chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)
    return len(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else '/output/entry.png'
    try:
        os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    except OSError:
        out = 'entry.png'
    n = write_png(out, downsample(draw()))
    print(f'wrote {out}: {S}x{S} PNG, {n} bytes')


if __name__ == '__main__':
    main()
