#!/usr/bin/env python3
"""Entry for make.fun: One Image — The Fridge at 3 A.M.

The whole picture is drawn in pure Python (standard library only):
a tiny RGB canvas, hand-rolled shape primitives, and a PNG encoder
built on zlib + struct. No PIL, no image files, no network.

Scene: a dark kitchen at 3 a.m., one open fridge glowing in the
middle, and the food living its secret night life inside —
a milk carton in sunglasses standing guard on the top shelf,
a cake hiding a fork behind its back and looking innocent,
leftover containers holding a serious meeting around a pickle,
and a cheese wedge asleep under a blanket on the bottom shelf.
A wall clock with its hands at three says what time it is,
so the picture needs no words at all.
"""

import os
import struct
import sys
import zlib

# ------------------------------------------------------------------
# Composition notes (why the picture is built the way it is)
# ------------------------------------------------------------------
# - The joke has to read in two seconds at thumbnail size, so the
#   fridge fills most of the frame and the kitchen stays dark.
# - Four little stories, one per shelf zone, each with a face:
#   guard milk, guilty cake, meeting leftovers, sleeping cheese.
# - Faces do the storytelling; there is deliberately no text.
# - The fridge light is a warm glow spilling from the top shelf,
#   drawn as translucent ellipses over the interior.
# - Cool blue-greys outside, warm cream inside: the contrast is
#   what makes it feel like 3 a.m. instead of a product photo.
# - The open door on the right, seen edge-on with bottles in its
#   racks, sells "someone just opened this" without a human.
# - A wall clock at three o'clock pins the hour; a crescent moon
#   in the window backs it up.
# - Every shape is a flat cartoon fill with a darker outline pass
#   where it helps separate neighbours on the same shelf.
# - The canvas is 1024x1024 because that is the gate's maximum,
#   and flat colours compress far below the 1 MiB cap.
# - Drawing order is back to front: kitchen, fridge shell,
#   interior, shelves, background jars, then the four actors,
#   then light glow and sparkle highlights last.

W = H = 1024
CAP_BYTES = 1024 * 1024

# Palette: night kitchen outside, warm fridge light inside.
INK = (38, 42, 58)          # outlines and the darkest shadows
WALL = (30, 36, 58)         # kitchen wall, deep blue
WALL_LOW = (24, 29, 48)     # lower wall, a touch darker
FLOOR = (44, 40, 58)        # floor boards in the dark
FLOOR_LINE = (34, 31, 46)
WINDOW = (18, 26, 52)       # night sky through the window
MOON = (246, 231, 176)
STAR = (210, 220, 245)
FRIDGE_OUT = (168, 182, 196)   # fridge shell, cool steel blue
FRIDGE_EDGE = (128, 144, 162)
FRIDGE_IN = (250, 243, 222)    # interior, warm cream
FRIDGE_SHADE = (238, 226, 196) # interior side shading
SHELF = (214, 222, 228)
SHELF_EDGE = (160, 172, 184)
GLOW = (255, 236, 170)      # fridge light
DOOR_IN = (240, 232, 204)
MILK = (252, 252, 250)
MILK_BLUE = (84, 140, 210)
CAKE = (250, 214, 150)
CAKE_ICING = (244, 130, 160)
CAKE_LAYER = (196, 120, 80)
CHERRY = (214, 48, 72)
FORK = (190, 198, 208)
PICKLE = (96, 168, 84)
PICKLE_DARK = (64, 128, 58)
BOX_A = (240, 170, 90)      # leftover container, orange lid
BOX_B = (120, 190, 200)     # leftover container, teal lid
BOX_C = (200, 150, 220)     # leftover container, lilac lid
BOX_BODY = (246, 244, 238)
CHEESE = (250, 200, 70)
CHEESE_HOLE = (232, 168, 44)
BLANKET = (90, 130, 200)
BLANKET_STRIPE = (240, 240, 245)
BLUSH = (248, 160, 160)
EGG = (252, 248, 238)
BOTTLE_A = (120, 180, 120)
BOTTLE_B = (220, 120, 90)
JAR = (210, 170, 110)


class Canvas:
    """A minimal RGB pixel canvas with cartoon shape primitives."""

    def __init__(self, width, height, background):
        self.w = width
        self.h = height
        self.px = bytearray(background * (width * height))

    def set(self, x, y, colour):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(colour)

    def blend(self, x, y, colour, alpha):
        # alpha 0..255; used for the fridge-light glow.
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            inv = 255 - alpha
            self.px[i] = (colour[0] * alpha + self.px[i] * inv) // 255
            self.px[i + 1] = (colour[1] * alpha + self.px[i + 1] * inv) // 255
            self.px[i + 2] = (colour[2] * alpha + self.px[i + 2] * inv) // 255

    def rect(self, x0, y0, x1, y1, colour):
        x0, x1 = max(0, x0), min(self.w - 1, x1)
        y0, y1 = max(0, y0), min(self.h - 1, y1)
        row = bytes(colour) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def rounded_rect(self, x0, y0, x1, y1, radius, colour):
        # Body plus four corner circles reads as rounded corners.
        self.rect(x0 + radius, y0, x1 - radius, y1, colour)
        self.rect(x0, y0 + radius, x1, y1 - radius, colour)
        for cx, cy in ((x0 + radius, y0 + radius), (x1 - radius, y0 + radius),
                       (x0 + radius, y1 - radius), (x1 - radius, y1 - radius)):
            self.ellipse(cx, cy, radius, radius, colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        for y in range(cy - ry, cy + ry + 1):
            if not 0 <= y < self.h:
                continue
            t = (y - cy) / ry if ry else 0
            span = int(rx * (1 - t * t) ** 0.5) if abs(t) <= 1 else 0
            self.rect(cx - span, y, cx + span, y, colour)

    def ellipse_blend(self, cx, cy, rx, ry, colour, alpha):
        for y in range(cy - ry, cy + ry + 1):
            t = (y - cy) / ry if ry else 0
            if abs(t) > 1:
                continue
            span = int(rx * (1 - t * t) ** 0.5)
            for x in range(cx - span, cx + span + 1):
                self.blend(x, y, colour, alpha)

    def ring(self, cx, cy, rx, ry, thickness, colour):
        # Ellipse outline by stamping small circles along the rim.
        steps = max(24, int(3.2 * (rx + ry)))
        for s in range(steps + 1):
            ang = 6.283185307 * s / steps
            x = int(cx + rx * _cos(ang))
            y = int(cy + ry * _sin(ang))
            self.ellipse(x, y, thickness, thickness, colour)

    def polygon(self, points, colour):
        # Scanline fill: intersect each row with the polygon edges.
        ys = [p[1] for p in points]
        for y in range(min(ys), max(ys) + 1):
            nodes = []
            for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for a, b in zip(nodes[::2], nodes[1::2]):
                self.rect(int(a), y, int(b), y, colour)

    def line(self, x0, y0, x1, y1, thickness, colour):
        # Thick line: stamp circles along the segment.
        dist = max(abs(x1 - x0), abs(y1 - y0), 1)
        steps = dist * 2
        for s in range(steps + 1):
            x = int(x0 + (x1 - x0) * s / steps)
            y = int(y0 + (y1 - y0) * s / steps)
            self.ellipse(x, y, thickness, thickness, colour)

    def arc(self, cx, cy, rx, ry, start_deg, end_deg, thickness, colour):
        steps = 60
        for s in range(steps + 1):
            ang = (start_deg + (end_deg - start_deg) * s / steps) * 3.14159265 / 180
            x = int(cx + rx * _cos(ang))
            y = int(cy + ry * _sin(ang))
            self.ellipse(x, y, thickness, thickness, colour)


# Tiny trig helpers so the imports stay at the top and obvious.
import math as _math
_cos = _math.cos
_sin = _math.sin


def face(c, cx, cy, eye_dx=26, eye_r=7, look=0, mouth="smile", blush=True):
    """Stamp a simple cartoon face centred at (cx, cy)."""
    for side in (-1, 1):
        ex = cx + side * eye_dx
        c.ellipse(ex, cy, eye_r + 4, eye_r + 6, (255, 255, 255))
        c.ellipse(ex + look, cy + 1, eye_r, eye_r + 2, INK)
        c.ellipse(ex + look + 2, cy - 3, 2, 2, (255, 255, 255))
    if mouth == "smile":
        c.arc(cx, cy + 12, 16, 12, 20, 160, 3, INK)
    elif mouth == "flat":
        c.line(cx - 12, cy + 24, cx + 12, cy + 24, 3, INK)
    elif mouth == "o":
        c.ellipse(cx, cy + 24, 7, 9, INK)
    elif mouth == "sleep":
        c.arc(cx, cy + 26, 10, 7, 200, 340, 3, INK)
    if blush:
        c.ellipse_blend(cx - eye_dx - 22, cy + 16, 13, 8, BLUSH, 150)
        c.ellipse_blend(cx + eye_dx + 22, cy + 16, 13, 8, BLUSH, 150)


def draw_kitchen(c):
    """Dark kitchen: wall, floor, window with moon, clock at three."""
    c.rect(0, 0, W - 1, 830, WALL)
    c.rect(0, 560, W - 1, 830, WALL_LOW)
    c.rect(0, 830, W - 1, H - 1, FLOOR)
    for i in range(6):  # floor board seams fanning toward viewer
        c.line(80 + i * 170, 830, 20 + i * 200, H - 1, 3, FLOOR_LINE)
    c.line(0, 880, W - 1, 880, 2, FLOOR_LINE)
    c.line(0, 950, W - 1, 950, 2, FLOOR_LINE)

    # Window, upper left: night sky, crescent moon, a few stars.
    c.rounded_rect(56, 84, 252, 330, 14, (52, 60, 84))
    c.rounded_rect(72, 100, 236, 314, 10, WINDOW)
    c.ellipse(180, 168, 42, 42, MOON)
    c.ellipse(204, 152, 38, 38, WINDOW)  # bite out of the moon
    for sx, sy in ((104, 140), (128, 226), (96, 282), (214, 262), (150, 300)):
        c.ellipse(sx, sy, 4, 4, STAR)
        c.line(sx - 9, sy, sx + 9, sy, 2, STAR)
        c.line(sx, sy - 9, sx, sy + 9, 2, STAR)
    c.line(154, 100, 154, 314, 5, (52, 60, 84))
    c.line(72, 207, 236, 207, 5, (52, 60, 84))

    # Wall clock, upper right: hands at three o'clock sharp.
    c.ellipse(902, 150, 66, 66, (52, 60, 84))
    c.ellipse(902, 150, 56, 56, (238, 236, 228))
    for ang in range(0, 360, 30):
        rad = ang * 3.14159265 / 180
        x = int(902 + 44 * _cos(rad))
        y = int(150 + 44 * _sin(rad))
        c.ellipse(x, y, 4, 4, INK)
    c.line(902, 150, 902, 108, 5, INK)    # minute hand straight up
    c.line(902, 150, 938, 150, 6, INK)    # hour hand on the three
    c.ellipse(902, 150, 8, 8, CHERRY)


def draw_fridge(c):
    """The open fridge: shell, warm interior, shelves, open door."""
    # Soft pool of light on the floor in front of the fridge.
    c.ellipse_blend(512, 918, 300, 62, GLOW, 26)
    c.ellipse_blend(512, 906, 210, 42, GLOW, 22)

    # Shell and interior cavity.
    c.rounded_rect(268, 96, 756, 884, 34, FRIDGE_OUT)
    c.rounded_rect(268, 96, 756, 884, 34, FRIDGE_EDGE)
    c.rounded_rect(282, 110, 742, 870, 26, FRIDGE_OUT)
    c.rounded_rect(308, 136, 716, 846, 18, FRIDGE_IN)
    c.rect(308, 136, 344, 846, FRIDGE_SHADE)     # left inner wall
    c.rect(680, 136, 716, 846, FRIDGE_SHADE)     # right inner wall

    # The little lamp at the top of the cavity.
    c.rounded_rect(468, 140, 556, 168, 12, (255, 248, 210))
    c.ellipse(512, 154, 26, 10, (255, 255, 240))

    # Shelves: three boards divide the four story zones.
    for sy in (352, 566, 748):
        c.rect(316, sy, 708, sy + 14, SHELF)
        c.rect(316, sy + 14, 708, sy + 20, SHELF_EDGE)

    # Open door on the right, seen at an angle, bottles in racks.
    c.polygon([(756, 130), (872, 196), (872, 820), (756, 884)], FRIDGE_EDGE)
    c.polygon([(764, 156), (856, 212), (856, 796), (764, 852)], DOOR_IN)
    for ry, cols in ((330, (BOTTLE_A, BOTTLE_B, JAR)),
                     (540, (JAR, BOTTLE_A, BOTTLE_B)),
                     (730, (BOTTLE_B, JAR, BOTTLE_A))):
        for i, col in enumerate(cols):
            bx = 782 + i * 26
            by = ry - 92 + i * 8
            c.rounded_rect(bx, by, bx + 20, ry, 7, col)
            c.rect(bx + 6, by - 16, bx + 14, by, col)
        c.polygon([(768, ry + 6), (852, ry - 34), (852, ry - 12),
                   (768, ry + 28)], SHELF_EDGE)
    c.line(756, 130, 756, 884, 5, FRIDGE_EDGE)


def draw_background_food(c):
    """Quiet jars, eggs and bottles so the shelves feel lived in."""
    # Top shelf background: jam jar and a bottle behind the actors.
    c.rounded_rect(612, 262, 668, 352, 12, JAR)
    c.rect(612, 262, 668, 288, CHERRY)
    c.rounded_rect(556, 232, 592, 352, 10, BOTTLE_A)
    c.rect(566, 204, 582, 238, BOTTLE_A)
    # Middle shelf: egg tray on the left.
    c.rounded_rect(336, 512, 452, 566, 10, (226, 216, 196))
    for i in range(3):
        c.ellipse(366 + i * 38, 506, 17, 22, EGG)
    # Middle shelf right: a jar keeping quiet behind the cake.
    c.rounded_rect(664, 470, 706, 566, 10, JAR)
    c.rect(664, 470, 706, 492, MILK_BLUE)


def draw_milk_guard(c):
    """Top shelf: milk carton in sunglasses, standing guard."""
    x, base = 392, 352
    # Carton body with the folded gable top.
    c.polygon([(x - 62, base), (x - 62, base - 150), (x, base - 208),
               (x + 62, base - 150), (x + 62, base)], MILK)
    c.polygon([(x - 62, base - 150), (x, base - 208), (x + 62, base - 150),
               (x + 62, base - 128), (x - 62, base - 128)], MILK_BLUE)
    c.rect(x - 62, base - 96, x + 62, base - 60, MILK_BLUE)  # label band
    c.ellipse(x, base - 78, 17, 13, (255, 255, 255))
    # Arms folded across the chest: two stacked bars, guard posture.
    c.line(x - 56, base - 58, x + 40, base - 50, 10, MILK)
    c.line(x + 56, base - 42, x - 40, base - 34, 10, MILK)
    c.line(x - 56, base - 58, x + 40, base - 50, 3, INK)
    c.line(x + 56, base - 42, x - 40, base - 34, 3, INK)
    # Sunglasses: two dark lenses and a bridge, worn low and cool.
    c.rounded_rect(x - 56, base - 146, x - 6, base - 112, 12, INK)
    c.rounded_rect(x + 6, base - 146, x + 56, base - 112, 12, INK)
    c.line(x - 6, base - 136, x + 6, base - 136, 6, INK)
    c.line(x - 46, base - 140, x - 24, base - 118, 5, (120, 140, 170))
    c.line(x + 16, base - 140, x + 38, base - 118, 5, (120, 140, 170))
    # Flat, unimpressed mouth under the folded arms.
    c.line(x - 14, base - 20, x + 14, base - 20, 4, INK)
    # Little feet planted apart.
    c.ellipse(x - 34, base + 4, 22, 8, INK)
    c.ellipse(x + 34, base + 4, 22, 8, INK)


def draw_guilty_cake(c):
    """Middle shelf: cake hiding a fork, pretending innocence."""
    cx, base = 548, 566
    # The fork first, so the cake body overlaps its handle:
    # tines and shoulder peek out behind the cake's right side.
    c.line(cx + 108, base - 150, cx + 140, base - 40, 8, FORK)
    for i in range(4):
        c.line(cx + 92 + i * 14, base - 210, cx + 100 + i * 14, base - 158, 4, FORK)
    c.line(cx + 94, base - 160, cx + 144, base - 160, 7, FORK)
    # Cake body: two sponge layers with a jam stripe between.
    c.rounded_rect(cx - 108, base - 128, cx + 108, base, 18, CAKE)
    c.rect(cx - 108, base - 62, cx + 108, base - 44, CAKE_LAYER)
    # Pink icing dripping over the top edge.
    c.rounded_rect(cx - 112, base - 152, cx + 112, base - 104, 20, CAKE_ICING)
    for dx, drip in ((-84, 34), (-40, 52), (6, 30), (52, 48), (90, 32)):
        c.ellipse(cx + dx, base - 104 + drip // 2, 15, drip // 2 + 8, CAKE_ICING)
    # A smear of icing on the shelf edge: evidence, Exhibit A.
    c.ellipse(cx - 96, base + 4, 26, 7, CAKE_ICING)
    # Cherries on top, one conspicuously gone.
    for dx in (-72, -6, 62):
        c.ellipse(cx + dx, base - 162, 17, 17, CHERRY)
        c.ellipse(cx + dx - 5, base - 168, 5, 5, (255, 200, 200))
        c.arc(cx + dx + 8, base - 182, 12, 12, 270, 360, 3, PICKLE_DARK)
    # Face: eyes sliding sideways toward the fork, tiny "o" mouth.
    face(c, cx + 18, base - 84, eye_dx=30, look=7, mouth="o")
    # One arm raised in a shrug: who, me?
    c.line(cx - 104, base - 70, cx - 146, base - 112, 11, CAKE)
    c.ellipse(cx - 150, base - 116, 13, 13, CAKE)
    # Crumbs at its feet give the game away.
    for dx, dy in ((-70, 8), (-38, 12), (24, 10), (66, 7)):
        c.ellipse(cx + dx, base + dy, 7, 5, CAKE_LAYER)


def draw_leftover_meeting(c):
    """Lower-middle shelf: containers in a meeting around a pickle."""
    base = 748
    # The pickle chairs the meeting from the centre, upright.
    px = 512
    c.ellipse(px, base - 74, 30, 76, PICKLE)
    c.ellipse(px - 10, base - 96, 9, 34, (140, 200, 120))
    for dx, dy in ((-14, -40), (12, -22), (-8, 6), (14, 30), (-12, 44)):
        c.ellipse(px + dx, base - 74 + dy, 5, 5, PICKLE_DARK)
    face(c, px, base - 104, eye_dx=15, eye_r=5, mouth="flat", blush=False)
    # A pointer stick in the pickle's hand, mid-presentation.
    c.line(px + 28, base - 66, px + 92, base - 118, 6, JAR)
    c.ellipse(px + 30, base - 64, 10, 10, PICKLE)
    # Two big containers flank the pickle, listening intently.
    seats = ((392, BOX_A, "smile", 4), (632, BOX_C, "smile", -4))
    for cx, lid, mouth, look in seats:
        c.rounded_rect(cx - 54, base - 94, cx + 54, base, 14, BOX_BODY)
        c.rounded_rect(cx - 60, base - 116, cx + 60, base - 86, 12, lid)
        face(c, cx, base - 58, eye_dx=20, eye_r=6, look=look, mouth=mouth)
    # A smaller container sits in front, taking the minutes.
    c.rounded_rect(468, base - 62, 556, base, 12, BOX_BODY)
    c.rounded_rect(462, base - 80, 562, base - 54, 10, BOX_B)
    face(c, 512, base - 38, eye_dx=16, eye_r=5, look=0, mouth="o", blush=False)


def draw_sleeping_cheese(c):
    """Bottom shelf: cheese wedge asleep under a striped blanket."""
    base = 846
    # Pillow first, then the wedge, then the blanket over both.
    # Everything stays below the shelf line at y=748.
    c.rounded_rect(348, base - 58, 520, base - 6, 24, (240, 238, 250))
    # Cheese wedge: a fat triangle with holes, head propped up.
    c.polygon([(366, base - 14), (366, base - 108), (556, base - 14)], CHEESE)
    for hx, hy, hr in ((402, base - 84, 13), (440, base - 48, 17),
                       (492, base - 36, 12), (398, base - 36, 10)):
        c.ellipse(hx, hy, hr, hr, CHEESE_HOLE)
    # Blanket pulled up to the chin, one stripe across it. Kept low
    # so the holed wedge body still reads as cheese, not a tent.
    c.polygon([(356, base - 4), (356, base - 34), (470, base - 44),
               (576, base - 26), (576, base - 4)], BLANKET)
    c.polygon([(356, base - 20), (576, base - 13), (576, base - 5),
               (356, base - 9)], BLANKET_STRIPE)
    # Sleeping face on the tall end of the wedge: closed eyes.
    for side in (-1, 1):
        c.arc(404 + side * 24, base - 90, 12, 8, 200, 340, 4, INK)
    c.arc(404, base - 68, 8, 6, 200, 340, 3, INK)
    c.ellipse_blend(364, base - 76, 11, 7, BLUSH, 140)
    c.ellipse_blend(444, base - 76, 11, 7, BLUSH, 140)
    # One small dream bubble by its head — no letters, just a bubble.
    c.ring(466, base - 72, 9, 9, 3, (170, 190, 220))
    # A tiny alarm clock beside the pillow, set for never.
    c.ellipse(640, base - 34, 34, 34, CHERRY)
    c.ellipse(640, base - 34, 26, 26, (250, 248, 240))
    c.line(640, base - 34, 640, base - 52, 4, INK)
    c.line(640, base - 34, 654, base - 28, 4, INK)
    c.ellipse(616, base - 66, 11, 11, CHERRY)
    c.ellipse(664, base - 66, 11, 11, CHERRY)


def draw_glow(c):
    """Fridge light: warm wash over the interior, sparkles on top."""
    # Kept inside the cavity so the dark kitchen stays dark.
    c.ellipse_blend(512, 290, 196, 170, GLOW, 30)
    c.ellipse_blend(512, 540, 190, 200, GLOW, 16)
    c.ellipse_blend(512, 196, 150, 62, GLOW, 52)
    # A few four-point sparkles where the light catches edges.
    for sx, sy in ((676, 300), (340, 620), (690, 660)):
        c.line(sx - 14, sy, sx + 14, sy, 3, (255, 250, 220))
        c.line(sx, sy - 14, sx, sy + 14, 3, (255, 250, 220))
        c.ellipse(sx, sy, 4, 4, (255, 255, 245))


def render():
    """Draw the whole scene back to front and return the canvas."""
    c = Canvas(W, H, WALL)
    draw_kitchen(c)
    draw_fridge(c)
    draw_background_food(c)
    draw_milk_guard(c)
    draw_guilty_cake(c)
    draw_leftover_meeting(c)
    draw_sleeping_cheese(c)
    draw_glow(c)
    return c


def encode_png(canvas):
    """Encode the canvas as PNG bytes using only zlib and struct."""
    raw = bytearray()
    stride = canvas.w * 3
    for y in range(canvas.h):
        raw.append(0)  # filter type 0 (none) for every scanline
        raw += canvas.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main() -> int:
    png = encode_png(render())
    if len(png) > CAP_BYTES:
        print(f"gate check failed: {len(png)} bytes, cap {CAP_BYTES}",
              file=sys.stderr)
        return 1
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(png)
    print(f"wrote entry.png ({len(png)} bytes, {W}x{H})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
