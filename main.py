import pygame
import random
import math
import sys
import os
from collections import deque
from array import array
import json
import time

is_muted = False
pygame.init()
info = pygame.display.Info()
ASSET_PATH = "doodads"
# Full-screen: the world is drawn at 1/WORLD_SCALE of the monitor's resolution and scaled up, so the tank fills the
# whole display (more water, bigger fish) while the frame stays cheap. By default the world is about 1.1 million pixels
# (about 1400x790 on a 1080p monitor); set the AQUARIUM_SCALE environment variable (e.g. 1.0 = native, 2.0 = chunky) to override.
WORLD_SCALE = float(os.environ.get("AQUARIUM_SCALE", 0)) or max(1.0, math.sqrt(info.current_w * info.current_h / 1.1e6))
display = pygame.display.set_mode((info.current_w, info.current_h), pygame.FULLSCREEN)
DISPLAY_W, DISPLAY_H = display.get_size()   # what we actually got
SCREEN_WIDTH = int(math.ceil(DISPLAY_W / WORLD_SCALE))
SCREEN_HEIGHT = int(math.ceil(DISPLAY_H / WORLD_SCALE))
VS = SCREEN_HEIGHT / 600     # vertical stretch vs. the original 600px tank, used to spread fish through the extra height


def world_mouse(p):
    """Display pixels -> world pixels."""
    return (p[0] / WORLD_SCALE, p[1] / WORLD_SCALE)
SAND_HEIGHT = 40
WATER_TOP = 80
ALGAE_SPAWN_RATE = 15
MAX_HUNGER = 100
DEBUG_EVENTS = False

CLR_WATER_TOP = (40, 100, 180)
CLR_WATER_BOTTOM = (10, 30, 80)
CLR_SAND = (163, 148, 125)
CLR_ALGAE = (60, 180, 60)
CLR_FOOD = (150, 100, 50)

STATE_WELCOME = 0
STATE_AQUARIUM = 1
current_state = STATE_WELCOME

LIGHT_MODES = [
    {"name": "LED RGB WHITE", "color": (255, 255, 255, 0)},
    {"name": "WARM WHITE",    "color": (255, 240, 200, 30)},
    {"name": "WARM",          "color": (255, 200, 100, 60)},
    {"name": "COOL",          "color": (150, 200, 255, 40)},
    {"name": "DEEP AMAZON",   "color": (100, 65, 20, 70)},
    {"name": "MOONLIGHT",     "color": (10, 20, 80, 110)},
    {"name": "PLANTED GROW",  "color": (255, 100, 255, 25)},
    {"name": "ACTINIC",       "color": (0, 0, 255, 50)},
    {"name": "SUNSET GOLD",   "color": (255, 140, 0, 45)},
    {"name": "MILD GREEN",    "color": (150, 255, 180, 35)},
    {"name": "RGB STROBE",    "color": (0, 0, 0, 0)},
    {"name": "BLACKWATER CREEK", "color": (70, 40, 10, 90)},
    {"name": "MANGROVE SHADOW", "color": (120, 130, 80, 55)},
    {"name": "ARCTIC CHILL", "color": (200, 230, 255, 35)},
    {"name": "SHALLOW REEF", "color": (0, 200, 255, 30)},
    {"name": "DAWN BREAK", "color": (255, 180, 150, 50)},
    {"name": "HIGH NOON", "color": (255, 255, 240, 15)},
    {"name": "TWILIGHT", "color": (60, 40, 100, 80)},
    {"name": "MIDNIGHT ABYSS", "color": (5, 5, 25, 160)},
    {"name": "THUNDERSTORM", "color": (80, 80, 100, 100)},
    {"name": "BIOLUME", "color": (0, 255, 180, 45)},
    {"name": "VINTAGE SEPIA", "color": (150, 100, 50, 65)},
    {"name": "NEON NIGHT", "color": (255, 20, 147, 40)}
]
current_light_idx = 0
light_notif_text = ""
light_notif_alpha = 0

def get_path(filename):
    return os.path.join(ASSET_PATH, filename)


# Sprites are drawn at SS times their size and smooth-scaled down, which gives soft anti-aliased edges
SS = 2


def tone(color, factor):
    """Brighten (factor > 1) or darken (factor < 1) the RGB part of a color."""
    return tuple(max(0, min(255, int(c * factor))) for c in color[:3])


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def lerp_point(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def shaded_ellipse(surface, rect, top_col, bottom_col, steps=10):
    """Fill an ellipse with a top-to-bottom gradient by stacking shrinking ellipses."""
    x, y, w, h = rect
    for i in range(steps):
        t = i / (steps - 1)
        pygame.draw.ellipse(surface, mix(bottom_col, top_col, t),
                            (x + w * 0.04 * t, y, w * (1 - 0.08 * t), h * (1 - 0.8 * t)))


def shaded_polygon(surface, points, top_col, bottom_col):
    """Fill a polygon with a top-to-bottom gradient: a gradient strip clipped by the polygon's mask."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, y0 = int(min(xs)), int(min(ys))
    w, h = int(max(xs)) - x0 + 2, int(max(ys)) - y0 + 2
    local = [(px - x0, py - y0) for px, py in points]

    strip = pygame.Surface((w, h), pygame.SRCALPHA)
    for row in range(h):
        pygame.draw.line(strip, (*mix(top_col, bottom_col, row / (h - 1)), 255), (0, row), (w, row))
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), local)
    strip.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    surface.blit(strip, (x0, y0))


def fin_rays(surface, rect, count, color):
    """Draw rays from the fin's root (where it meets the body) across its far edge."""
    x, y, w, h = rect
    root = (x + w * 0.85, y + h * 0.5)
    for i in range(count):
        a = math.pi / 2 + math.pi * (i + 0.5) / count  # Far (left) half of the fin
        edge = (x + w * 0.5 + math.cos(a) * w * 0.5, y + h * 0.5 + math.sin(a) * h * 0.5)
        pygame.draw.aaline(surface, color, root, edge)


def fan_rays(surface, base, tip_a, tip_b, count, color):
    """Fan rays from a base point across the edge between two tips (tail fins)."""
    for k in range(count + 1):
        pygame.draw.aaline(surface, color, base, lerp_point(tip_a, tip_b, k / count))


def _cr(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                        + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1))


def smooth_closed(points, sub=5):
    """Catmull-Rom spline through a closed loop of points: turns a few corner points into an organic outline."""
    n = len(points)
    return [_cr(points[i - 1], points[i], points[(i + 1) % n], points[(i + 2) % n], k / sub)
            for i in range(n) for k in range(sub)]


def smooth_open(points, sub=5):
    pts = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        out += [_cr(pts[i - 1], pts[i], pts[i + 1], pts[i + 2], k / sub) for k in range(sub)]
    out.append(points[-1])
    return out


def body_outline(cx, cy, length, ht, hb, peak=0.5, pt=0.75, pn=0.55, ped=0.12, n=26):
    """A fish silhouette from tail (u=0) to nose (u=1): ht/hb are the half-heights above and below the axis at the
    deepest point (u=peak); pt/pn shape how quickly it swells behind and in front of it; ped is the tail-stalk width."""
    top, bot = [], []
    for k in range(n + 1):
        u = k / n
        if u < peak:
            f = math.sin(u / peak * math.pi / 2) ** pt
            f = max(f, ped * (1 - u / peak))
        else:
            f = math.sin((1 - u) / (1 - peak) * math.pi / 2) ** pn
        x = cx - length / 2 + u * length
        top.append((x, cy - ht * f))
        bot.append((x, cy + hb * f))
    return top + bot[::-1]


def clip_to_polygon(layer, pts):
    mask = pygame.Surface(layer.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), pts)
    layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return layer


def paint_body(surf, pts, top, mid, belly, scale=None, shine=0.3, mid_at=0.45):
    """Fill a body outline with a three-stop gradient (dark back, body colour, pale belly), faint scales and a soft
    highlight along the back, so it reads as a rounded, glossy form."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0 = int(min(xs)) - 1, int(min(ys)) - 1
    w, h = int(max(xs)) - x0 + 3, int(max(ys)) - y0 + 3
    local = [(px - x0, py - y0) for px, py in pts]
    strip = pygame.Surface((w, h), pygame.SRCALPHA)
    for row in range(h):
        v = row / max(1, h - 1)
        col = mix(top, mid, v / mid_at) if v < mid_at else mix(mid, belly, (v - mid_at) / (1 - mid_at))
        pygame.draw.line(strip, (*col, 255), (0, row), (w, row))
    if scale:
        size, scol, sa = scale
        tex = pygame.Surface((w, h), pygame.SRCALPHA)
        for r in range(int(h / (size * 0.8)) + 1):
            off = size * 0.5 if r % 2 else 0
            for c in range(int(w / size) + 2):
                pygame.draw.arc(tex, (*scol, sa), (c * size + off - size, r * size * 0.8, size, size), math.pi / 2, math.pi * 1.5, 1)
        strip.blit(tex, (0, 0))
    hl = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.ellipse(hl, (255, 255, 255, int(255 * shine * 0.45)), (w * 0.12, h * 0.07, w * 0.74, h * 0.26))
    pygame.draw.ellipse(hl, (255, 255, 255, int(255 * shine)), (w * 0.22, h * 0.12, w * 0.5, h * 0.12))
    strip.blit(hl, (0, 0))
    mask = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), local)
    strip.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    surf.blit(strip, (x0, y0))


def draw_fin(surf, pts, color, rays=0, root=None, alpha=215, edge=None, width=1, ray_col=None):
    """A translucent fin: pts is a closed outline whose first/last points sit on the body; rays fan from root to the
    free edge (the points in between)."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0 = int(min(xs)) - 2, int(min(ys)) - 2
    w, h = int(max(xs)) - x0 + 4, int(max(ys)) - y0 + 4
    local = [(px - x0, py - y0) for px, py in pts]
    layer = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.polygon(layer, (*color, alpha), local)
    free = local[1:-1]
    if rays and root is not None and len(free) > 1:
        rx, ry = root[0] - x0, root[1] - y0
        for k in range(rays):
            i = (k + 0.5) / rays * (len(free) - 1)
            a, b = free[int(i)], free[min(len(free) - 1, int(i) + 1)]
            tip = lerp_point(a, b, i - int(i))
            pygame.draw.line(layer, (*(ray_col or tone(color, 0.7)), 120), (rx, ry), tip, 1)
    if edge and len(free) > 1:
        pygame.draw.lines(layer, (*edge, 230), False, free, width)
    surf.blit(layer, (x0, y0))


def draw_eye(surf, ex, ey, r, iris=(235, 200, 90), ring=(20, 20, 20)):
    """Round eye: dark rim, coloured iris, black pupil, two highlights."""
    r = max(2.0, r)
    pygame.draw.circle(surf, ring, (ex, ey), int(r * 1.12))
    pygame.draw.circle(surf, iris, (ex, ey), int(r * 0.92))
    pygame.draw.circle(surf, tone(iris, 0.55), (ex, ey), int(r * 0.92), max(1, int(r * 0.18)))
    pygame.draw.circle(surf, (8, 8, 10), (ex, ey), max(1, int(r * 0.55)))
    pygame.draw.circle(surf, (255, 255, 255), (int(ex - r * 0.3), int(ey - r * 0.32)), max(1, int(r * 0.26)))
    pygame.draw.circle(surf, (255, 255, 255, 160), (int(ex + r * 0.28), int(ey + r * 0.3)), max(1, int(r * 0.12)))


def fin_shape(root_a, free, root_b, sub=5):
    """Outline for draw_fin: two points on the body and a smoothed free edge between them."""
    return [root_a] + smooth_open(free, sub) + [root_b]


def is_dark(color):
    return sum(color[:3]) < 260


def render_clown(f, surface, fin_col, snout_col=None):
    """Clownfish (and its colour variants): plump, tapered body, full dorsal fin, rounded tail, curved bands edged in black."""
    f.draw_shadow(surface, 15)
    z = f.z * SS
    if getattr(f, "mouth_open_timer", 0) > 0:
        f.mouth_open_timer -= 1
    else:
        f.mouth_open_timer = 0
    W, H = int(200 * z), int(150 * z)
    fs = pygame.Surface((W, H), pygame.SRCALPHA)
    cx, cy = W // 2, H // 2
    body_c = f.get_depth_color(f.base_color)
    fin_c = f.get_depth_color(fin_col)
    trim = tone(f.trim_color, 1.0)
    t = pygame.time.get_ticks() * 0.008
    bulge = max(0.0, (f.full_threshold - f.hunger) * 0.15) * z
    L, ht, hb = 104 * z, 25 * z, 23 * z + bulge
    root_x, nose = cx - L / 2, cx + L / 2
    sway = math.sin(t) * 7 * z

    tail = fin_shape((root_x + 5 * z, cy - 4 * z), [(root_x - 12 * z, cy - 20 * z + sway), (root_x - 27 * z, cy - 12 * z + sway),
                                                    (root_x - 31 * z, cy + sway), (root_x - 27 * z, cy + 12 * z + sway),
                                                    (root_x - 12 * z, cy + 20 * z + sway)], (root_x + 5 * z, cy + 4 * z))
    draw_fin(fs, tail, fin_c, 9, (root_x + 4 * z, cy), 240, trim, SS)
    dorsal = fin_shape((cx + L * 0.27, cy - ht * 0.84), [(cx + L * 0.18, cy - ht - 8 * z), (cx + L * 0.02, cy - ht - 13 * z),
                                                          (cx - L * 0.16, cy - ht - 11 * z), (cx - L * 0.32, cy - ht * 0.82)],
                       (cx - L * 0.39, cy - ht * 0.5))
    draw_fin(fs, dorsal, fin_c, 8, (cx - L * 0.05, cy - ht * 0.7), 240, trim, SS)
    anal = fin_shape((cx - L * 0.04, cy + hb * 0.85), [(cx - L * 0.14, cy + hb + 9 * z), (cx - L * 0.3, cy + hb + 7 * z)],
                     (cx - L * 0.36, cy + hb * 0.55))
    draw_fin(fs, anal, fin_c, 5, (cx - L * 0.2, cy + hb * 0.7), 240, trim, SS)
    pelvic = fin_shape((cx + L * 0.14, cy + hb * 0.8), [(cx + L * 0.04, cy + hb + 13 * z), (cx - L * 0.06, cy + hb + 8 * z)],
                       (cx - L * 0.03, cy + hb * 0.75))
    draw_fin(fs, pelvic, fin_c, 4, (cx + L * 0.05, cy + hb * 0.7), 240, trim, SS)

    outline = body_outline(cx, cy, L, ht, hb, peak=0.6, pt=0.8, pn=0.55, ped=0.15)
    if is_dark(body_c):
        top, mid, belly = tone(body_c, 0.9), tone(body_c, 1.5), tone(body_c, 2.1)
    else:
        top, mid, belly = tone(body_c, 0.78), tone(body_c, 1.1), mix(body_c, (255, 228, 175), 0.34)
    paint_body(fs, outline, top, mid, belly, scale=(6 * z, tone(body_c, 0.6), 34), shine=0.3)

    layer = pygame.Surface((W, H), pygame.SRCALPHA)
    if snout_col is not None:
        sc = f.get_depth_color(snout_col)
        pygame.draw.ellipse(layer, (*sc, 255), (nose - 26 * z, cy - ht * 0.9, 34 * z, (ht + hb) * 0.9))
    for s in f.stripes:
        x0, bw = cx + s['ox'] * z, s['w'] * z * 1.1
        left, right = [], []
        for k in range(9):
            v = -1.4 + 2.8 * k / 8
            bow = -0.2 * bw * (1 - min(1.0, v * v)) - 0.1 * bw * v
            yy = cy + v * (ht * 0.8 if v < 0 else hb * 0.8) * s['h_m']
            left.append((x0 - bw / 2 + bow, yy))
            right.append((x0 + bw / 2 + bow, yy))
        band = left + right[::-1]
        stripe = f.get_depth_color(f.stripe_color)
        pygame.draw.polygon(layer, (*stripe, 255), band)
        pygame.draw.lines(layer, (*trim, 255), False, left, max(1, int(1.6 * z)))
        pygame.draw.lines(layer, (*trim, 255), False, right, max(1, int(1.6 * z)))
    clip_to_polygon(layer, outline)
    fs.blit(layer, (0, 0))
    pygame.draw.aalines(fs, tone(body_c, 0.4), True, outline)
    pygame.draw.arc(fs, (*trim, 160), (cx + L * 0.2, cy - ht * 0.8, 16 * z, (ht + hb) * 0.85), math.pi / 2, math.pi * 1.5, max(1, int(z)))

    flap = math.sin(t * 3) * 2.5 * z
    pect = fin_shape((cx + L * 0.14, cy + ht * 0.05), [(cx + L * 0.02, cy + ht * 0.2 + 5 * z + flap), (cx - L * 0.04, cy + ht * 0.5 + flap)],
                     (cx + L * 0.1, cy + ht * 0.55))
    draw_fin(fs, pect, fin_c, 5, (cx + L * 0.12, cy + ht * 0.25), 150, None)
    draw_eye(fs, int(cx + L * 0.3), int(cy - ht * 0.3), 6 * z, (232, 178, 60))
    if f.mouth_open_timer > 0:
        pygame.draw.polygon(fs, (70, 12, 12), [(nose - 1 * z, cy - 3 * z), (nose - 11 * z, cy + z), (nose - 1 * z, cy + 10 * z)])
        pygame.draw.aalines(fs, trim, True, [(nose - 1 * z, cy - 3 * z), (nose - 11 * z, cy + z), (nose - 1 * z, cy + 10 * z)])
    else:
        pygame.draw.line(fs, (*tone(body_c, 0.35),), (nose - 1 * z, cy + 2 * z), (nose - 8 * z, cy + 3 * z), max(1, int(z)))
    blit_fish(surface, fs, (f.pos.x, f.pos.y), f.vel.x >= 0, f.angle)


_capture = None  # while a sprite is being cached, blit_fish hands over the finished surface instead of drawing it


def blit_fish(surface, fish_surf, center, facing, angle):
    """Scale a supersampled fish sprite down, mirror it to its heading, rotate it and blit it."""
    if _capture is not None:
        _capture.append(fish_surf)
        return
    sprite = pygame.transform.smoothscale(fish_surf, (fish_surf.get_width() // SS, fish_surf.get_height() // SS))
    if not facing:
        sprite = pygame.transform.flip(sprite, True, False)
    rotated = pygame.transform.rotate(sprite, angle if facing else -angle)
    surface.blit(rotated, rotated.get_rect(center=(int(center[0]), int(center[1]))))


def draw_ribbon(surface, p0, p1, w0, w1, color):
    """Fill the quad between two points whose widths taper from w0 to w1 (blades, grass)."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    pts = [
        (p0[0] + nx * w0 / 2, p0[1] + ny * w0 / 2),
        (p1[0] + nx * w1 / 2, p1[1] + ny * w1 / 2),
        (p1[0] - nx * w1 / 2, p1[1] - ny * w1 / 2),
        (p0[0] - nx * w0 / 2, p0[1] - ny * w0 / 2),
    ]
    pygame.draw.polygon(surface, color, pts)
    pygame.draw.aalines(surface, color, True, pts)


LEAF_CACHE = {}


def render_leaf(length, width, top_col, bottom_col, vein_col):
    """Render an upright, shaded oval leaf with a midrib and side veins at SS times its size, then scale it down."""
    w, h = max(2, int(length * SS)), max(2, int(width * SS))
    leaf = pygame.Surface((w, h), pygame.SRCALPHA)
    shaded_ellipse(leaf, (0, 0, w, h), top_col, bottom_col)
    mid = h / 2
    pygame.draw.line(leaf, vein_col, (w * 0.06, mid), (w * 0.94, mid), SS)
    for k in range(1, 5):
        vx = w * (0.1 + 0.2 * k)
        pygame.draw.aaline(leaf, vein_col, (vx, mid), (vx + w * 0.1, h * 0.12))
        pygame.draw.aaline(leaf, vein_col, (vx, mid), (vx + w * 0.1, h * 0.88))
    return pygame.transform.smoothscale(leaf, (max(2, int(length)), max(2, int(width))))


def draw_leaf(surface, center, length, width, angle, top_col, bottom_col, vein_col):
    """Blit a leaf rotated by angle (degrees). Leaf sprites are cached: only the rotation changes per frame."""
    key = (round(length), round(width), *(c // 4 for col in (top_col, bottom_col, vein_col) for c in col[:3]))
    sprite = LEAF_CACHE.get(key)
    if sprite is None:
        sprite = render_leaf(round(length), round(width), top_col, bottom_col, vein_col)
        LEAF_CACHE[key] = sprite
    rotated = pygame.transform.rotate(sprite, angle)
    surface.blit(rotated, rotated.get_rect(center=(int(center[0]), int(center[1]))))

pygame.mixer.init()


class Pebble:
    def __init__(self):
        # Using the same z and positioning logic from your main.py
        self.z = random.uniform(0.5, 1.6)
        self.pos_x = random.randint(0, SCREEN_WIDTH)
        self.base_y = (SCREEN_HEIGHT - SAND_HEIGHT) + \
                      math.sin(self.pos_x * 0.02) * 5 + \
                      math.cos(self.pos_x * 0.05) * 2

        # Procedural Generation instead of loading from disk
        width = int(random.randint(6, 12) * self.z)
        height = int(random.randint(4, 8) * self.z)
        self.image = pygame.Surface((width, height), pygame.SRCALPHA)

        # Pick a base stony color with slight variation
        gray_val = random.randint(100, 140)
        base_col = [gray_val, gray_val - 5, gray_val - 10]

        # Apply depth shading once at creation to save CPU cycles per frame
        shade = 0.4 + (self.z - 0.7) * (0.6 / 0.5)
        shade = max(0.3, min(1.0, shade))
        final_col = (int(base_col[0] * shade), int(base_col[1] * shade), int(base_col[2] * shade))

        # Draw the pebble shape
        pygame.draw.ellipse(self.image, final_col, (0, 0, width, height))

        # Add a tiny "highlight" speck for texture
        highlight_col = (min(255, final_col[0] + 30), min(255, final_col[1] + 30), min(255, final_col[2] + 30))
        pygame.draw.ellipse(self.image, highlight_col, (width // 4, height // 4, width // 3, height // 3))

    def draw(self, surface):
        # Using the sink logic to bed the pebble into the sand
        sink = int(8 * self.z)
        rect = self.image.get_rect(midbottom=(self.pos_x, int(self.base_y + sink)))

        # Blit the pre-shaded image directly
        surface.blit(self.image, rect)
def create_pebbles(count=60):
    return sorted((Pebble() for _ in range(count)), key=lambda p: p.z)


def shade_for_depth(image, z):
    """Bake depth shading into a sprite once; it only depends on the sprite's z."""
    shade = max(0.2, min(1.0, 0.3 + (z - 0.7) * (0.7 / 0.5)))
    v = int(255 * shade)
    image.fill((v, v, v), special_flags=pygame.BLEND_RGB_MULT)
    return image


def render_rock(width, height, rng):
    """Draw a lumpy, faceted stone at SS times its size, then scale it down."""
    w, h = int(width * SS), int(height * SS)
    pts = []
    for k in range(20):
        a = math.tau * k / 20
        r = 1 + rng.uniform(-0.1, 0.1)
        flat = 0.7 if math.sin(a) > 0 else 1.0  # Flatter underside, rounder top
        pts.append((w / 2 + math.cos(a) * w / 2 * 0.92 * r,
                    h / 2 + math.sin(a) * h / 2 * 0.92 * r * flat))

    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    grey = rng.randint(115, 145)
    stone = (grey, grey - 4, grey - 10)
    shaded_polygon(surf, pts, tone(stone, 1.3), tone(stone, 0.55))

    # A lighter facet on the upper left catches the light
    facet = [(w / 2 + (px - w / 2) * 0.5 - w * 0.1, h / 2 + (py - h / 2) * 0.45 - h * 0.12) for px, py in pts]
    pygame.draw.polygon(surf, tone(stone, 1.45), facet)

    # Fractures across the stone
    for _ in range(3):
        x1, y1 = rng.uniform(0.25, 0.75) * w, rng.uniform(0.35, 0.65) * h
        x2, y2 = x1 + rng.uniform(-0.2, 0.2) * w, y1 + rng.uniform(0.05, 0.15) * h
        pygame.draw.aaline(surf, tone(stone, 0.45), (x1, y1), (x2, y2))

    return pygame.transform.smoothscale(surf, (max(2, int(width)), max(2, int(height))))


CORAL_PALETTES = [(255, 110, 60), (240, 90, 140), (150, 80, 200), (240, 200, 70), (80, 200, 190)]


def render_coral(kind, width, height, col, rng):
    """Draw a coral colony (branching, mound or tube) at SS times its size, then scale it down."""
    w, h = int(width * SS), int(height * SS)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)

    if kind == "branch":
        def branch(x, y, angle, length, thickness, depth):
            x2, y2 = x + math.cos(angle) * length, y - math.sin(angle) * length
            pygame.draw.line(surf, tone(col, 0.6 + 0.12 * depth), (x, y), (x2, y2), max(1, int(thickness)))
            if depth == 0:
                pygame.draw.circle(surf, tone(col, 1.25), (int(x2), int(y2)), max(2, int(thickness * 1.3)))
                return
            for side in (-1, 1):
                branch(x2, y2, angle + side * rng.uniform(0.3, 0.7), length * rng.uniform(0.6, 0.8),
                       thickness * 0.7, depth - 1)
            if rng.random() < 0.5:
                branch(x2, y2, angle + rng.uniform(-0.2, 0.2), length * 0.7, thickness * 0.6, depth - 1)

        for _ in range(rng.randint(3, 5)):
            branch(w * rng.uniform(0.3, 0.7), h, math.pi / 2 + rng.uniform(-0.4, 0.4),
                   h * 0.35, w * 0.07, 3)

    elif kind == "mound":
        pts = []
        for k in range(18):
            a = math.tau * k / 18
            r = 1 + rng.uniform(-0.08, 0.08)
            pts.append((w / 2 + math.cos(a) * w / 2 * 0.92 * r, h / 2 + math.sin(a) * h / 2 * 0.92 * r))
        shaded_polygon(surf, pts, tone(col, 1.25), tone(col, 0.65))
        for _ in range(5):  # Brain-coral grooves
            gx, gy = rng.uniform(0.15, 0.6) * w, rng.uniform(0.2, 0.6) * h
            gw, gh = rng.uniform(0.2, 0.35) * w, rng.uniform(0.2, 0.35) * h
            pygame.draw.arc(surf, tone(col, 0.5), (gx, gy, gw, gh), 0.3, math.pi - 0.3, SS)

    else:  # tube
        for _ in range(rng.randint(3, 6)):
            x = rng.uniform(0.15, 0.85) * w
            tw = rng.uniform(0.08, 0.14) * w
            th = rng.uniform(0.5, 1.0) * h
            shaded_ellipse(surf, (x - tw / 2, h - th, tw, th), tone(col, 1.3), tone(col, 0.6))
            pygame.draw.ellipse(surf, tone(col, 0.3), (x - tw * 0.3, h - th - tw * 0.2, tw * 0.6, tw * 0.4))

    return pygame.transform.smoothscale(surf, (max(2, int(width)), max(2, int(height))))


class Rock:
    def __init__(self, x=None, z=None, y_offset=0):
        self.z = z if z is not None else random.uniform(0.7, 1.2)
        self.pos_x = x if x is not None else random.randint(0, SCREEN_WIDTH)

        self.base_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(self.pos_x * 0.02) * 5 + math.cos(self.pos_x * 0.05) * 2
        self.y_offset = y_offset

        # Rocks are rendered once and cached as sprites
        width = random.uniform(55, 80) * self.z * (1.0 if y_offset == 0 else 0.8)
        height = width * random.uniform(0.5, 0.7)
        if y_offset < -20:
            height *= 0.7
        self.image = shade_for_depth(render_rock(width, height, random.Random(random.random())), self.z)
        if random.random() > 0.5:
            self.image = pygame.transform.flip(self.image, True, False)
        self.img0, self.sc, self.fl = self.image, 1.0, False

    kind = "ROCK"

    def draw(self, surface):
        sink = int(35 * self.z) if self.y_offset >= 0 else 0
        rect = self.image.get_rect(midbottom=(self.pos_x, int(self.base_y + self.y_offset + sink)))
        surface.blit(self.image, rect)


class Coral(Rock):
    def __init__(self, x=None, z=None, y_offset=0):
        self.z = z if z is not None else random.uniform(0.7, 1.1)
        self.pos_x = x if x is not None else random.randint(0, SCREEN_WIDTH)
        self.base_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(self.pos_x * 0.02) * 5 + math.cos(self.pos_x * 0.05) * 2
        self.y_offset = y_offset

        rng = random.Random(random.random())
        size = rng.uniform(70, 110) * self.z
        kind = rng.choice(["branch", "mound", "tube"])
        self.image = shade_for_depth(
            render_coral(kind, size, size * rng.uniform(0.6, 0.9), rng.choice(CORAL_PALETTES), rng), self.z)
        self.img0, self.sc, self.fl = self.image, 1.0, False

    kind = "CORAL"


class _Hard(Rock):
    """Shared plumbing for the built pieces: caves, clay pots, a wreck and a stone bridge are painted once and then behave like rocks."""

    def __init__(self, x=None, z=None, y_offset=0):
        self.z = z if z is not None else random.uniform(0.8, 1.1)
        self.pos_x = x if x is not None else random.randint(100, SCREEN_WIDTH - 100)
        self.base_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(self.pos_x * 0.02) * 5 + math.cos(self.pos_x * 0.05) * 2
        self.y_offset = y_offset
        rng = random.Random(random.random())
        self.image = shade_for_depth(self.paint(rng, self.z), self.z)
        if rng.random() < 0.5:
            self.image = pygame.transform.flip(self.image, True, False)
        self.img0, self.sc, self.fl = self.image, 1.0, False


class Cave(_Hard):
    kind = "CAVE"

    def paint(self, rng, z):
        w = rng.uniform(120, 160) * z
        img = render_rock(w, w * rng.uniform(0.62, 0.78), rng)
        W, H = img.get_size()
        ow, oh = int(W * 0.44), int(H * 0.6)
        ox, oy = (W - ow) // 2 + int(rng.uniform(-0.08, 0.08) * W), H - oh
        pygame.draw.ellipse(img, (14, 12, 20), (ox - 3, oy - 3, ow + 6, oh * 2 + 6))
        pygame.draw.ellipse(img, (24, 22, 32), (ox, oy, ow, oh * 2))
        pygame.draw.ellipse(img, (10, 9, 14), (ox + ow * 0.12, oy + oh * 0.22, ow * 0.76, oh * 1.6))
        pygame.draw.ellipse(img, (56, 50, 60), (ox + ow * 0.1, H - max(3, oh * 0.18), ow * 0.8, max(3, oh * 0.3)))
        return img


class ClayPot(_Hard):
    kind = "POT"

    def paint(self, rng, z):
        u = SS
        w = rng.uniform(58, 76) * z
        h = w * 0.74
        W, H = int(w * u), int(h * u)
        sf = pygame.Surface((W, H), pygame.SRCALPHA)
        terra, dark, light = (190, 100, 62), (126, 60, 40), (224, 140, 92)
        pygame.draw.polygon(sf, terra, [(0.05 * W, 0.52 * H), (0.22 * W, 0.15 * H), (0.74 * W, 0.1 * H), (0.74 * W, 0.97 * H), (0.22 * W, 0.88 * H)])
        for fx in (0.3, 0.46, 0.62):
            pygame.draw.line(sf, dark, (fx * W, 0.14 * H), (fx * W, 0.93 * H), int(2 * u))
        pygame.draw.line(sf, light, (0.12 * W, 0.4 * H), (0.7 * W, 0.16 * H), int(3 * u))
        pygame.draw.ellipse(sf, light, (0.6 * W, 0.04 * H, 0.3 * W, 0.94 * H))
        pygame.draw.ellipse(sf, dark, (0.66 * W, 0.12 * H, 0.2 * W, 0.78 * H))
        pygame.draw.ellipse(sf, (36, 20, 18), (0.69 * W, 0.18 * H, 0.15 * W, 0.66 * H))
        return pygame.transform.smoothscale(sf, (max(2, W // u), max(2, H // u)))


class Shipwreck(_Hard):
    kind = "SHIP"

    def paint(self, rng, z):
        u = SS
        w = rng.uniform(170, 210) * z
        h = w * 0.64
        W, H = int(w * u), int(h * u)
        sf = pygame.Surface((W, H), pygame.SRCALPHA)
        wood, wood_d, wood_l = (92, 62, 42), (56, 38, 28), (138, 100, 66)
        pygame.draw.polygon(sf, wood, [(0.04 * W, 0.56 * H), (0.12 * W, 0.92 * H), (0.78 * W, 0.97 * H), (0.97 * W, 0.62 * H), (0.88 * W, 0.5 * H), (0.5 * W, 0.62 * H)])
        for k in range(1, 5):   # planks
            y = 0.56 * H + k * 0.085 * H
            pygame.draw.line(sf, wood_d, (0.08 * W + k * 0.012 * W, y), (0.9 * W - k * 0.03 * W, y - 0.02 * H), int(2 * u))
        for k in range(9):   # broken ribs standing up from the deck edge
            x = (0.14 + 0.085 * k) * W
            top = 0.52 * H - rng.uniform(0.08, 0.34) * H * (1 - 0.5 * abs(k - 4) / 4)
            pygame.draw.line(sf, wood_l if k % 2 else wood, (x, 0.58 * H), (x + rng.uniform(-6, 6) * u, top), int(4 * u))
        pygame.draw.line(sf, wood_d, (0.5 * W, 0.6 * H), (0.46 * W, 0.04 * H), int(6 * u))   # the mast
        pygame.draw.line(sf, wood_d, (0.36 * W, 0.2 * H), (0.58 * W, 0.17 * H), int(4 * u))
        sail = [(0.37 * W, 0.22 * H), (0.57 * W, 0.19 * H), (0.55 * W, 0.34 * H), (0.5 * W, 0.4 * H), (0.46 * W, 0.34 * H), (0.4 * W, 0.42 * H)]
        pygame.draw.polygon(sf, (206, 196, 172, 210), sail)
        for px, py in ((0.3, 0.76), (0.46, 0.8), (0.62, 0.78)):
            pygame.draw.circle(sf, (22, 40, 44), (int(px * W), int(py * H)), int(5 * u))
            pygame.draw.circle(sf, (120, 150, 140), (int(px * W), int(py * H)), int(5 * u), int(1.5 * u))
        return pygame.transform.smoothscale(sf, (max(2, W // u), max(2, H // u)))


class StoneBridge(_Hard):
    kind = "BRIDGE"

    def paint(self, rng, z):
        u = SS
        w = rng.uniform(180, 220) * z
        h = w * 0.56
        W, H = int(w * u), int(h * u)
        sf = pygame.Surface((W, H), pygame.SRCALPHA)
        stone, edge, lite = (126, 124, 134), (74, 72, 84), (164, 162, 172)
        pygame.draw.rect(sf, stone, (0.02 * W, 0.36 * H, 0.17 * W, 0.64 * H))
        pygame.draw.rect(sf, stone, (0.81 * W, 0.36 * H, 0.17 * W, 0.64 * H))
        cx, cy = 0.5 * W, 0.98 * H
        outer, inner = [], []
        for k in range(25):
            a = math.pi + math.pi * k / 24
            outer.append((cx + math.cos(a) * 0.49 * W, cy + math.sin(a) * 0.83 * H))
            inner.append((cx + math.cos(a) * 0.31 * W, cy + math.sin(a) * 0.58 * H))
        pygame.draw.polygon(sf, stone, outer + inner[::-1])
        for k in range(1, 24, 2):   # the arch stones
            pygame.draw.line(sf, edge, outer[k], inner[k], int(2 * u))
        for y in (0.5, 0.64, 0.8):
            pygame.draw.line(sf, edge, (0.02 * W, y * H), (0.19 * W, y * H), int(2 * u))
            pygame.draw.line(sf, edge, (0.81 * W, y * H), (0.98 * W, y * H), int(2 * u))
        pygame.draw.lines(sf, lite, False, outer[3:22], int(3 * u))
        pygame.draw.polygon(sf, edge, outer + inner[::-1], int(2 * u))
        return pygame.transform.smoothscale(sf, (max(2, W // u), max(2, H // u)))


ROCK_KINDS = {"ROCK": Rock, "CORAL": Coral, "CAVE": Cave, "POT": ClayPot, "SHIP": Shipwreck, "BRIDGE": StoneBridge}


def rock_look(r):
    """Rebuild a piece's picture from its original sprite, its scale and its flip."""
    img = r.img0
    if abs(r.sc - 1.0) > 0.01:
        img = pygame.transform.smoothscale(img, (max(4, int(img.get_width() * r.sc)), max(4, int(img.get_height() * r.sc))))
    if r.fl:
        img = pygame.transform.flip(img, True, False)
    r.image = img


def create_hardscape():
    new_rocks = []
    # Define how many main reef "outcroppings" we want
    num_clusters = round(random.randint(4, 6) * SCREEN_WIDTH / 1320)

    for _ in range(num_clusters):
        # Pick a center for this reef cluster
        cluster_x = random.randint(50, SCREEN_WIDTH - 50)
        cluster_z = random.uniform(0.7, 1.2)  # Keep depth consistent per cluster

        # Decide how many rocks are in this specific outcropping
        cluster_size = random.randint(3, 8)

        for i in range(cluster_size):
            # Rocks get more scattered as we move from the cluster center
            spread = 20 + (i * 10)
            x = cluster_x + random.randint(-spread, spread)

            # Stack rocks more aggressively in the center of clusters
            # i < 3 ensures the "core" of the reef is taller
            num_layers = random.randint(1, max(3, round(3 * VS))) if i < 3 else 1

            for layer in range(num_layers):
                # Vertical stacking with slight horizontal jitter for crags
                y_off = -(layer * 18)
                jitter_x = x + random.randint(-10, 10)

                new_rocks.append(Rock(x=jitter_x, z=cluster_z, y_offset=y_off))

    # Add a few "stray" rocks in the sandy channels for realism
    for _ in range(5):
        new_rocks.append(Rock())

    # Coral clusters on the sand, drawn with the rocks so they sort by depth too
    for _ in range(random.randint(3, 5)):
        cluster_x = random.randint(60, SCREEN_WIDTH - 60)
        cluster_z = random.uniform(0.7, 1.1)
        for _ in range(random.randint(2, 4)):
            new_rocks.append(Coral(x=cluster_x + random.randint(-40, 40), z=cluster_z * random.uniform(0.9, 1.1)))

    # Standard depth sorting for proper rendering
    return sorted(new_rocks, key=lambda r: (r.z, -r.y_offset))

class TinyShrimp:
    def __init__(self):
        self.pos = pygame.Vector2(random.randint(50, SCREEN_WIDTH - 50), random.randint(WATER_TOP + 50, SCREEN_HEIGHT - 100))
        self.vel = pygame.Vector2(random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5))
        self.acc = pygame.Vector2(0, 0)
        self.z = random.uniform(0.2, 0.4)
        self.max_speed = 3.5
        self.base_color = (255, 50, 50, 200)
        self.trail = []
        self.is_eating = False
        self.eating_timer = 0
        self.target_algae = None

    def update(self, algae_list):
        self.trail.append(list(self.pos))
        if len(self.trail) > 40:
            self.trail.pop(0)

        if not self.target_algae and algae_list:
            nearby = [a for a in algae_list if self.pos.distance_to(pygame.Vector2(a)) < 120]
            if nearby:
                self.target_algae = nearby[0]

        if self.target_algae:
            direction = (pygame.Vector2(self.target_algae) - self.pos)
            if direction.length() > 2:
                self.pos += direction.normalize() * 0.3
            else:
                if self.target_algae in algae_list:
                    algae_list.remove(self.target_algae)
                self.target_algae = None
        else:
            self.pos += self.vel
            if random.random() < 0.01:
                self.vel = pygame.Vector2(random.uniform(-0.2, 0.2), random.uniform(-0.2, 0.2))

        if self.pos.x < 10 or self.pos.x > SCREEN_WIDTH - 10: self.vel.x *= -1
        if self.pos.y < WATER_TOP + 10 or self.pos.y > SCREEN_HEIGHT - 30: self.vel.y *= -1

    def draw(self, surface):
        z, x, y = self.z, self.pos.x, self.pos.y
        facing = self.vel.x >= 0
        t = pygame.time.get_ticks() * 0.01

        s_size = 40 * z
        shrimp_surf = pygame.Surface((s_size * 2, s_size), pygame.SRCALPHA)
        cx, cy = s_size, s_size // 2

        leg_speed = 5 if self.is_eating else 1
        leg_wave = math.sin(t * leg_speed) * (4 * z)

        ant_wave = math.sin(t) * (5 * z)
        ant_col = (255, 255, 255, 120)
        pygame.draw.line(shrimp_surf, ant_col, (cx + 2 * z, cy - 2 * z), (cx + 15 * z, cy - 10 * z + ant_wave), 1)

        pygame.draw.ellipse(shrimp_surf, self.base_color, (cx - 5 * z, cy - 6 * z, 12 * z, 10 * z))
        for i in range(4):
            sx, sy = cx - (i * 5 * z), cy + (i * 2 * z)
            pygame.draw.circle(shrimp_surf, (255, 80 + (i * 20), 80 + (i * 20), 180), (int(sx), int(sy)),
                               int((5 - i) * z))

        tail_flick = math.sin(t * 2) * (3 * z)
        pygame.draw.polygon(shrimp_surf, self.base_color,
                            [(cx - 15 * z, cy + 6 * z), (cx - 22 * z, cy + 10 * z + tail_flick),
                             (cx - 22 * z, cy + 2 * z + tail_flick)])

        pygame.draw.circle(shrimp_surf, (10, 10, 10), (int(cx + 4 * z), int(cy - 2 * z)), max(1, int(1.5 * z)))

        if self.is_eating:
            pygame.draw.line(shrimp_surf, (255, 255, 255, 200), (cx + 2 * z, cy + 2 * z),
                             (cx + 6 * z + leg_wave, cy + 8 * z), 1)
            pygame.draw.line(shrimp_surf, (255, 255, 255, 200), (cx + 4 * z, cy + 2 * z),
                             (cx + 8 * z - leg_wave, cy + 8 * z), 1)

        for i in range(3):
            lx = cx - (i * 4 * z)
            pygame.draw.line(shrimp_surf, (255, 255, 255, 100), (lx, cy + 4 * z),
                             (lx - 2 * z, cy + 8 * z + (leg_wave if self.is_eating else 0)), 1)

        final = shrimp_surf if facing else pygame.transform.flip(shrimp_surf, True, False)
        surface.blit(final, final.get_rect(center=(int(x), int(y))))

class Krill:
    def __init__(self):
        self.pos = pygame.Vector2(random.randint(50, SCREEN_WIDTH - 50), random.randint(WATER_TOP + 50, SCREEN_HEIGHT - 100))
        self.vel = pygame.Vector2(random.uniform(-0.5, 0.5), random.uniform(-0.5, 0.5))
        self.acc = pygame.Vector2(0, 0)
        self.z = random.uniform(0.15, 0.3)
        self.max_speed = 2.5
        self.base_color = (255, 200, 150, 150)
        self.glow_color = (100, 255, 200, 100)
        self.nutrition = 5
        self.is_alive = True
        self.phase = random.uniform(0, math.tau)

    def apply_force(self, force):
        self.acc += force

    def behavior(self):
        if random.random() < 0.01:
            self.apply_force(pygame.Vector2(random.uniform(-2, 2), random.uniform(-2, 2)))
        self.apply_force(pygame.Vector2(0.01, 0))

    def update(self):
        self.vel += self.acc
        if self.vel.length() > self.max_speed:
            self.vel.scale_to_length(self.max_speed)
        self.pos += self.vel
        self.acc *= 0
        self.vel *= 0.99

    def draw(self, surface):
        z, x, y = self.z, self.pos.x, self.pos.y
        facing = self.vel.x >= 0
        t = pygame.time.get_ticks() * 0.01

        s_size = 35 * z
        krill_surf = pygame.Surface((s_size * 2, s_size), pygame.SRCALPHA)
        cx, cy = s_size, s_size // 2

        glow_pulse = int(abs(math.sin(t)) * 5 * z)
        pygame.draw.circle(krill_surf, self.glow_color, (int(cx), int(cy)), int(8 * z + glow_pulse))

        for i in range(5):
            gx = cx - (i * 3 * z)
            wave = math.sin(t * 2 + i) * 3 * z
            pygame.draw.line(krill_surf, (200, 255, 255, 100), (gx, cy + 2 * z), (gx - 2 * z, cy + 6 * z + wave), 1)

        for i in range(6):
            seg_x = cx - (i * 4 * z)
            pygame.draw.circle(krill_surf, (200, 50, 50, 200), (int(seg_x), int(cy)), max(1, int(1.5 * z)))
            pygame.draw.circle(krill_surf, self.base_color, (int(seg_x), int(cy)), int((6 - i) * z), 1)

        pygame.draw.circle(krill_surf, (0, 0, 0), (int(cx + 4 * z), int(cy - 1 * z)), max(1, int(2 * z)))

        pygame.draw.polygon(krill_surf, self.base_color, [
            (cx - 20 * z, cy), (cx - 26 * z, cy - 4 * z), (cx - 26 * z, cy + 4 * z)
        ])

        final = krill_surf if facing else pygame.transform.flip(krill_surf, True, False)
        surface.blit(final, final.get_rect(center=(int(x), int(y))))

# ---- plants: a little physics (water flow, wakes, springy sway) and natural, shaded shapes ----
PLANT_CLOCK = 0
PLANT_BUCKETS = {}


def water_flow(x, t, cur):
    """Sideways push of the water at a position: slow swells that travel across the tank, a gusty envelope, and the
    event current on top."""
    gust = 1.0 + 0.5 * math.sin(t * 0.0021 + x * 0.0007)
    return (5.0 * math.sin(x * 0.0042 - t * 0.010) + 2.2 * math.sin(x * 0.011 + t * 0.017 + 2.0)) * gust + cur


def blade_normals(pts):
    nrm = []
    n = len(pts)
    for i in range(n):
        a, b = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        nrm.append((-dy / ln, dx / ln))
    return nrm


def draw_blade(surface, pts, widths, cols, highlight=None):
    """A tapered ribbon along a centre line, painted in bands from base colour to tip colour so it reads as a gradient.
    cols is (base, mid, tip)."""
    n = len(pts)
    nrm = blade_normals(pts)
    left = [(p[0] + nx * w * 0.5, p[1] + ny * w * 0.5) for p, (nx, ny), w in zip(pts, nrm, widths)]
    right = [(p[0] - nx * w * 0.5, p[1] - ny * w * 0.5) for p, (nx, ny), w in zip(pts, nrm, widths)]
    cuts = (0, max(1, n // 3), max(2, 2 * n // 3), n - 1)
    for b in range(3):
        a, z = cuts[b], min(n - 1, cuts[b + 1] + 1)
        if z - a < 1:
            continue
        pygame.draw.polygon(surface, cols[b], left[a:z + 1] + right[a:z + 1][::-1])
    if highlight is not None and n > 2:
        pygame.draw.lines(surface, highlight, False, pts[1:-1], 1)


def blade_centerline(px, py, length, n, tilt, curl, lean, flutter, phase, clock, droop=0.0):
    pts = []
    for i in range(n + 1):
        s = i / n
        x = px + length * s * math.sin(tilt) + curl * length * s * s
        y = py - length * s * math.cos(tilt) + droop * length * s * s * 0.45
        x += lean * length / 110.0 * s ** 1.6
        x += math.sin(clock * 0.05 + phase + s * 3.2) * flutter * s * s * (length / 140.0)
        pts.append((x, y))
    return pts


class Plant:
    lift = 0       # pixels above the sand (a plant standing on a rock)
    hp = 1.0       # health 0.2..1: pale and yellow when the water is poor or the light is off
    nib = 0        # fresh nibble marks from grazing fish
    bloom = 0      # days of flowering / spawning left
    psize = 1.0    # how much bigger or smaller than the plant it was born as
    hang = False

    def __init__(self, x, species_type):
        self.pos_x = x
        self.species = species_type
        self.tint = random.randint(-18, 18)
        self.phase = random.uniform(0, math.tau)
        self.lean = 0.0   # how far the water is currently pushing it (springy: overshoots, settles)
        self.vel = 0.0
        self.push = 0.0   # extra push this frame from fish swimming past
        self.segments = 10
        self.wake = 1.0   # how strongly passing fish stir it
        hs = VS ** 0.75
        if species_type == "Kelp":
            self.height = random.randint(250, 470) * hs
            self.gain, self.stiff, self.damp = 1.0, 0.0035, 0.05
            self.hue = random.random() * 0.55
            self.nodes = 14
            self.fronds = [(i, 1 if i % 2 else -1, random.uniform(42, 88) * (1.0 - 0.3 * i / 14), random.uniform(9, 15),
                            random.uniform(0, math.tau)) for i in range(2, 14)]
        elif species_type == "Vallisneria":
            self.height = random.randint(130, 260) * hs
            self.gain, self.stiff, self.damp = 0.9, 0.006, 0.07
            self.blades = [(random.uniform(-9, 9), random.uniform(-0.22, 0.22), random.uniform(0.6, 1.0) * self.height,
                            random.uniform(5, 8), random.uniform(0, math.tau), random.uniform(-0.12, 0.12))
                           for _ in range(random.randint(6, 9))]
        elif species_type == "SeaGrass":
            self.height = random.randint(55, 100) * hs
            self.gain, self.stiff, self.damp = 1.1, 0.009, 0.09
            self.wake = 1.4
            self.blades = [(random.uniform(-12, 12), random.uniform(-0.5, 0.5), random.uniform(0.65, 1.0) * self.height,
                            random.uniform(3, 5), random.uniform(0, math.tau), random.uniform(0.4, 1.0))
                           for _ in range(random.randint(8, 11))]
        elif species_type == "TigerLotus":
            self.height = random.randint(80, 160) * hs
            self.gain, self.stiff, self.damp = 0.55, 0.008, 0.08
            self.stalks = [(random.uniform(-8, 8), random.uniform(-0.35, 0.35), random.uniform(0.6, 1.0) * self.height,
                            random.uniform(0.85, 1.2), random.uniform(0, math.tau)) for _ in range(random.randint(3, 5))]
        elif species_type == "Anubias":
            self.height = 50
            self.gain, self.stiff, self.damp = 0.15, 0.02, 0.15
            self.wake = 0.4
            self.leaves = sorted([(random.uniform(-1.25, 1.25), random.uniform(10, 24), random.uniform(24, 36),
                                   random.uniform(0, math.tau)) for _ in range(random.randint(6, 8))], key=lambda l: abs(l[0]), reverse=True)
        elif species_type == "SeaFan":   # a gorgonian: a flat purple or orange fan of forking branches
            self.height = random.randint(90, 170) * hs
            self.gain, self.stiff, self.damp = 0.4, 0.01, 0.1
            self.wake = 0.5
            self.hue = random.random()
            self.stalks = [(random.uniform(-10, 10), random.uniform(-0.2, 0.2), random.uniform(0.7, 1.0) * self.height,
                            random.uniform(0.9, 1.15), random.uniform(0, math.tau)) for _ in range(random.randint(1, 2))]
        elif species_type == "SeaGrapes":   # caulerpa: creeping stems hung with bright green beads
            self.height = random.randint(40, 90) * hs
            self.gain, self.stiff, self.damp = 0.9, 0.01, 0.09
            self.wake = 1.2
            self.stems = [(random.uniform(-14, 14), random.uniform(-0.4, 0.4), random.uniform(0.6, 1.0) * self.height,
                           random.uniform(0, math.tau)) for _ in range(random.randint(4, 6))]
        else:  # Anemone
            self.height = 110
            self.segments = random.randint(8, 14)
            self.gain, self.stiff, self.damp = 0.6, 0.01, 0.12

    def step(self, t, cur):
        target = water_flow(self.pos_x, t, cur) * self.gain + max(-14.0, min(14.0, self.push))
        self.push = 0.0
        self.vel += (target - self.lean) * self.stiff - self.vel * self.damp
        self.lean = max(-24.0, min(24.0, self.lean + self.vel))

    # ---- drawing ----
    def draw(self, surface, frame):
        base_y = ground_y(self.pos_x) - self.lift
        if random.random() < 0.002:
            bubbles.append(Bubble(self.pos_x, base_y))
        if not self.lift:
            pygame.draw.ellipse(surface, (52, 42, 28, 120), (self.pos_x - 15, base_y - 3, 30, 8))
        getattr(self, "_draw_" + self.species.lower())(surface, base_y, PLANT_CLOCK)
        if self.bloom:
            self._draw_bloom(surface, base_y, PLANT_CLOCK)
        if self.nib >= 2:   # grazed: a few pale patches
            r = random.Random(int(self.phase * 1000))
            for _ in range(min(7, self.nib + 1)):
                hh = max(30, self.height)
                pygame.draw.circle(surface, (176, 150, 96), (int(self.pos_x + r.uniform(-18, 18) + self.lean * 0.1), int(base_y - r.uniform(0.15, 0.8) * hh)), r.choice((2, 2, 3)))

    def _draw_bloom(self, surface, base_y, clock):
        x = self.pos_x + self.lean * 0.15
        if self.species == "Anemone":   # spawning: a drift of pale spheres rises from the crown
            for k in range(6):
                t = (clock * 0.02 + k * 0.17 + self.phase) % 1.0
                pygame.draw.circle(surface, (255, 226, 236), (int(x + math.sin(k * 2.1 + clock * 0.04) * 10), int(base_y - 110 - t * 60)), 2)
        elif self.species == "Anubias":
            sway = math.sin(clock * 0.03 + self.phase) * 2
            pygame.draw.line(surface, (110, 150, 90), (x + 4, base_y - 2), (x + 6 + sway, base_y - 34), 2)
            pygame.draw.ellipse(surface, (246, 244, 226), (x + 1 + sway, base_y - 52, 11, 22))
            pygame.draw.ellipse(surface, (236, 206, 84), (x + 4 + sway, base_y - 44, 4, 12))

    def _col(self, rgb, k=1.0):
        t = self.tint
        c = (max(0, min(255, int((rgb[0] + t) * k))), max(0, min(255, int((rgb[1] + t * 0.6) * k))),
             max(0, min(255, int((rgb[2] + t * 0.3) * k))))
        if self.hp < 0.99:   # poor water or no light: pale and yellowing
            c = mix(c, (170, 150, 80), min(0.8, (1.0 - self.hp) * 0.95))
        return c

    def _draw_seafan(self, surface, base_y, clock):
        c1 = mix((176, 54, 110), (232, 132, 48), self.hue)
        for dx, tilt, length, size, ph in self.stalks:
            x0 = self.pos_x + dx

            def branch(x, y, ang, ln, depth, w):
                a = ang + math.sin(clock * 0.03 + ph + depth) * 0.05 + self.lean * 0.003
                x2, y2 = x + math.sin(a) * ln, y - math.cos(a) * ln
                pygame.draw.line(surface, self._col(c1, 0.75 + 0.1 * depth), (x, y), (x2, y2), w)
                if depth > 0:
                    branch(x2, y2, a - 0.5, ln * 0.74, depth - 1, max(1, w - 1))
                    branch(x2, y2, a + 0.5, ln * 0.74, depth - 1, max(1, w - 1))
                    if depth > 2:
                        branch(x2, y2, a + 0.05, ln * 0.62, depth - 2, 1)
                else:
                    pygame.draw.circle(surface, self._col(c1, 1.25), (int(x2), int(y2)), 2)
            branch(x0, base_y, tilt, length * 0.28 * size, 4, 3)

    def _draw_seagrapes(self, surface, base_y, clock):
        for dx, tilt, length, ph in self.stems:
            pts = blade_centerline(self.pos_x + dx, base_y, length, 7, tilt, 0.05, self.lean, 2.0 + abs(self.lean) * 0.2, ph, clock)
            pygame.draw.lines(surface, self._col((70, 128, 70)), False, pts, 2)
            for i in range(2, 8):
                px, py = pts[i]
                for k in range(3):
                    ox = math.sin(ph + i * 1.7 + k * 2.1) * 6
                    oy = k * 2.5 - 2
                    pygame.draw.circle(surface, self._col((86, 186, 96)), (int(px + ox), int(py + oy)), 3)
                    pygame.draw.circle(surface, self._col((170, 232, 150)), (int(px + ox - 1), int(py + oy - 1)), 1)

    def _draw_kelp(self, surface, base_y, clock):
        n = self.nodes
        stipe_c = mix((98, 80, 36), (62, 98, 44), self.hue)
        pts = []
        for i in range(n + 1):
            s = i / n
            x = (self.pos_x + self.lean * self.height / 110.0 * s ** 1.6 + math.sin(self.phase * 1.7 + s * 3.0) * 16 * s
             + math.sin(clock * 0.03 + self.phase + s * 2.5) * 2.2 * s)
            pts.append((x, base_y - self.height * s))
        draw_blade(surface, pts, [5.0 * (1 - s) + 1.8 for s in (i / n for i in range(n + 1))],
                   (self._col(stipe_c, 0.8), self._col(stipe_c), self._col(stipe_c, 1.15)))
        base_c = mix((104, 88, 34), (52, 110, 48), self.hue)
        mid_c = mix((146, 122, 42), (74, 148, 56), self.hue)
        tip_c = mix((186, 160, 64), (118, 186, 84), self.hue)
        for i, side, length, wmax, ph in self.fronds:
            px, py = pts[i]
            steps = 6
            fx, fy = px, py
            fpts = [(fx, fy)]
            for k in range(steps):
                s = (k + 0.5) / steps
                ang = side * (1.05 - 0.75 * s) + math.sin(clock * 0.045 + ph + s * 2.6) * 0.22 + self.lean * 0.012 * s
                fx += math.sin(ang) * length / steps
                fy -= math.cos(ang) * length / steps
                fpts.append((fx, fy))
            widths = [wmax * math.sin(math.pi * (0.1 + 0.9 * s)) ** 0.8 * (1 + 0.22 * math.sin(s * 13 + ph)) + 0.6
                      for s in (k / steps for k in range(steps + 1))]
            draw_blade(surface, fpts, widths, (self._col(base_c), self._col(mid_c), self._col(tip_c)), self._col(tip_c, 1.2))
            pygame.draw.ellipse(surface, self._col(stipe_c, 1.25), (px - 2, py - 4, 5, 7))  # gas bladder at the frond base
        for j in range(5):  # holdfast
            pygame.draw.line(surface, (60, 50, 30), (self.pos_x, base_y), (self.pos_x + (j - 2) * 6, base_y + 7), 2)

    def _draw_vallisneria(self, surface, base_y, clock):
        flut = 2.0 + abs(self.lean) * 0.25
        for dx, tilt, length, width, ph, curl in self.blades:
            pts = blade_centerline(self.pos_x + dx, base_y, length, 9, tilt, curl, self.lean, flut, ph, clock)
            pts = [(x, max(WATER_TOP + 4, y)) for x, y in pts]
            widths = [width * (1 - (i / 9) ** 4) * (0.85 + 0.15 * math.sin(i * 1.3 + ph)) + 0.6 for i in range(10)]
            draw_blade(surface, pts, widths, (self._col((20, 70, 34)), self._col((38, 118, 52)), self._col((100, 168, 76))),
                       self._col((130, 196, 110)))

    def _draw_seagrass(self, surface, base_y, clock):
        flut = 3.0 + abs(self.lean) * 0.35
        for dx, tilt, length, width, ph, droop in self.blades:
            pts = blade_centerline(self.pos_x + dx, base_y, length, 7, tilt, math.sin(ph) * 0.18, self.lean, flut, ph, clock, droop)
            widths = [max(0.8, width * (1 - i / 7) ** 0.7) for i in range(8)]
            draw_blade(surface, pts, widths, (self._col((24, 82, 40)), self._col((42, 130, 56)), self._col((108, 172, 78))), None)

    def _draw_tigerlotus(self, surface, base_y, clock):
        flut = 2.0 + abs(self.lean) * 0.2
        red = (176 + self.tint, 52, 66)
        for dx, tilt, length, size, ph in self.stalks:
            pts = blade_centerline(self.pos_x + dx, base_y, length, 6, tilt, 0.05, self.lean, flut, ph, clock)
            pygame.draw.lines(surface, (118, 40, 48), False, pts, 2)
            tx, ty = pts[-1]
            ang = (pts[-2][0] - pts[-1][0]) * 1.2 + math.sin(clock * 0.04 + ph) * 6
            draw_leaf(surface, (tx, ty - 6), 44 * size, 28 * size, ang, tone(red, 1.25), tone(red, 0.6), (96, 28, 40))
            mx, my = pts[3]
            draw_leaf(surface, (mx + (10 if dx > 0 else -10), my), 26 * size, 16 * size, 20 + math.sin(clock * 0.05 + ph) * 8,
                      tone(red, 1.0), tone(red, 0.55), (96, 28, 40))

    def _draw_anubias(self, surface, base_y, clock):
        pygame.draw.line(surface, (95, 75, 50), (self.pos_x - 14, base_y), (self.pos_x + 14, base_y), 3)
        for ang, petiole, length, ph in self.leaves:
            a = ang + self.lean * 0.01 + math.sin(clock * 0.02 + ph) * 0.04
            tip = (self.pos_x + math.sin(a) * petiole, base_y - 4 - math.cos(a) * petiole)
            pygame.draw.line(surface, (70, 110, 55), (self.pos_x, base_y - 2), tip, 2)
            c = (tip[0] + math.sin(a) * length * 0.5, tip[1] - math.cos(a) * length * 0.5)
            draw_leaf(surface, c, length, length * 0.62, 90 - math.degrees(a), (96, 156, 76), (28, 74, 34), (170, 214, 140))

    def _draw_anemone(self, surface, base_y, clock):
        path = []
        for i in range(self.segments):
            taper = 1.0 - (i / self.segments)
            sway = math.sin(clock * 0.03 + self.phase + i * 0.2) * (i ** 1.5) * 0.8
            lean = self.lean * 0.8 * (i / self.segments) ** 1.5
            path.append((self.pos_x + sway + lean, base_y - (i * 10 * (0.8 + taper * 0.2)), sway, taper))
        t = pygame.time.get_ticks() * 0.003
        for i, (px, py, _, taper) in enumerate(path):
            pink_factor = i / self.segments
            r = int(100 * (1 - pink_factor) + (220 + self.tint) * pink_factor)
            g = int((80 + self.tint) * (1 - pink_factor) + 120 * pink_factor)
            b = int(120 * (1 - pink_factor) + 200 * pink_factor)
            tentacle_col = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
            base_col = tone(tentacle_col, 0.6)
            if i == 0:
                shaded_ellipse(surface, (px - 15, py - 5, 30, 15), tone(base_col, 1.3), base_col)
            thickness = max(1, int(4 * (1 - i / self.segments) + 1))
            for j in range(8):
                angle = (j * (math.pi * 2 / 8)) + (i * 0.2)
                sway = math.sin(t + i * 0.5 + j) * (i * 2)
                length = (12 * taper + 10)
                lx = px + math.cos(angle) * length + sway
                ly = py + math.sin(angle) * (length * 0.5) - (i * 2)
                mid = (px + math.cos(angle) * length * 0.5 + sway * 0.4, py + math.sin(angle) * length * 0.25 - i)
                pygame.draw.lines(surface, tentacle_col, False, [(px, py), mid, (lx, ly)], thickness)
                if i > self.segments * 0.5:
                    tip_col = (min(255, r + 60), min(255, g + 30), min(255, b + 20))
                    pygame.draw.circle(surface, tip_col, (int(lx), int(ly)), 2 if i == self.segments else 1)
            pygame.draw.circle(surface, base_col, (int(px), int(py)), thickness + 1)


def scale_plant(p, k):
    for attr in ("stems", "blades", "stalks", "vines"):
        lst = getattr(p, attr, None)
        if lst:
            setattr(p, attr, [(t[0], t[1], t[2] * k) + tuple(t[3:]) for t in lst])
    lv = getattr(p, "leaves", None)
    if lv:
        if p.species in ("Sword", "JavaFern"):   # (tilt, length, width, phase)
            p.leaves = [(t[0], t[1] * k, t[2] * k ** 0.5, t[3]) for t in lv]
        else:                                    # (angle, stalk, length, phase)
            p.leaves = [(t[0], t[1] * k, t[2] * k, t[3]) for t in lv]
    if hasattr(p, "radius"):
        p.radius *= k
    p.height *= k
    p.psize = p.psize * k


def update_plants():
    """Every frame: advance each plant's springy sway in the water flow, then let swimming fish stir the ones they pass."""
    global PLANT_CLOCK
    PLANT_CLOCK += 1
    cur = eco.current * 170
    PLANT_BUCKETS.clear()
    for p in plants:
        p.step(PLANT_CLOCK, cur)
        PLANT_BUCKETS.setdefault(int(p.pos_x // 48), []).append(p)
    floor = SCREEN_HEIGHT - SAND_HEIGHT
    for f in fishes + predators:
        vx = getattr(f, "vel", None)
        if vx is None or abs(vx.x) < 0.5 or f.pos.y < floor - 480:
            continue
        reach = 50 + 45 * f.z
        bx = int(f.pos.x // 48)
        for b in (bx - 1, bx, bx + 1, bx + 2):
            for p in PLANT_BUCKETS.get(b, ()):
                dx = p.pos_x - f.pos.x
                if abs(dx) < reach and f.pos.y > floor - p.height - 30:
                    p.push += vx.x * 3.2 * (1 - abs(dx) / reach) * p.wake


def create_plants(count=None):
    """Lay out the planting in natural drifts: kelp forests and ribbon grass at the sides, mixed bushes in the middle
    band, a sparse open centre with anemones and short grass, with irregular gaps between plants."""
    new_plants = []
    width = SCREEN_WIDTH
    x = random.randint(10, 30)
    while x < width - 5:
        d = abs(x - width / 2) / (width / 2)
        if d > 0.7:
            species = random.choices(["Kelp", "Vallisneria", "SeaGrass"], [5, 3, 1])[0]
            step = random.randint(14, 34)
        elif d > 0.3:
            species = random.choices(["TigerLotus", "Anubias", "Vallisneria", "SeaGrass", "Kelp"], [3, 3, 3, 2, 1])[0]
            step = random.randint(16, 42)
        else:
            species = random.choice(["SeaGrass", "Anemone", "Anubias", "Anemone"]) if random.random() < 0.45 else None
            step = random.randint(20, 50)
        if species:
            new_plants.append(Plant(x, species))
        x += step
    while sum(1 for p in new_plants if p.species == "Anemone") < 4:
        new_plants.append(Plant(random.randint(int(width * 0.25), int(width * 0.75)), "Anemone"))
    new_plants.sort(key=lambda p: p.pos_x)
    return new_plants


TALL_PLANTS = ("Kelp", "Vallisneria", "TigerLotus", "SeaFan")


def trim_plants(x):
    done = 0
    for p in plants[:]:
        if p.species not in TALL_PLANTS or abs(p.pos_x - x) > 75:
            continue
        base = getattr(p, "base_h", p.height)
        if p.height <= base * 1.12:
            continue
        was = p.height
        scale_plant(p, base * 0.9 / p.height)
        burst((p.pos_x, SCREEN_HEIGHT - SAND_HEIGHT - was * 0.8), (90, 170, 70), 7, 1.0, 70, 2, 0.01)
        done += 1
        if was > base * 1.4 and random.random() < 0.5 and len(plants) < 150:   # a clipping takes root
            kid = Plant(p.pos_x + random.choice((-34, 34)), p.species)
            kid.base_h = kid.height
            plants.append(kid)
            plants.sort(key=PLANT_ORDER)
    if done:
        X["trims"] += done
        play_sfx("click", 0.5)
        notify(f"Pruned {done} plant" + ("s" if done > 1 else ""), log=False)
    else:
        notify("Nothing overgrown here to prune", log=False)




class FoodPellet:
    def __init__(self, x, y):
        self.pos = pygame.Vector2(x, y)
        self.vel = pygame.Vector2(0, 1.2)

    def update(self):
        dune_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(self.pos.x * 0.02) * 5 + math.cos(self.pos.x * 0.05) * 2
        if self.pos.y < dune_y:
            self.pos += self.vel

    def draw(self, surface):
        pygame.draw.rect(surface, CLR_FOOD, (int(self.pos.x), int(self.pos.y), 4, 4))

class Bubble:
    def __init__(self, x, y):
        self.pos = pygame.Vector2(x, y)
        self.speed = random.uniform(0.5, 1.2)

    def update(self):
        self.pos.y -= self.speed
        self.pos.x += math.sin(pygame.time.get_ticks() * 0.01) * 0.5 + eco.current * 6

    def draw(self, surface):
        pygame.draw.circle(surface, (220, 240, 255), (int(self.pos.x), int(self.pos.y)), 1)

GROW_FRAMES = 7200        # a fry reaches full size after this many frames
LIFESPAN = 54000          # a reef fish lives about this long (varies per fish)


_HUE_CACHE = {}


def hue_shift(c, lvl):
    """Rotate a colour's hue by a whole number of steps (the colour line gene)."""
    if not lvl:
        return tuple(c[:3])
    key = (tuple(c[:3]), lvl)
    out = _HUE_CACHE.get(key)
    if out is None:
        import colorsys
        h, l, sat = colorsys.rgb_to_hls(c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)
        r, g, b = colorsys.hls_to_rgb((h + 0.06 * lvl) % 1.0, l, sat)
        out = _HUE_CACHE[key] = (int(r * 255), int(g * 255), int(b * 255))
    return out


class Fish:
    @property
    def gene_key(self):
        return (int(round(max(-2.0, min(2.0, getattr(self, "hl", 0.0))))), 0)

    def __init__(self, x, y):
        self.pos = pygame.Vector2(x, y)
        self.z = random.uniform(0.6, 1.1)
        self.z_speed = random.uniform(-0.002, 0.002)
        self.vel = pygame.Vector2(random.uniform(-1, 1), random.uniform(-1, 1))
        self.acc = pygame.Vector2(0, 0)
        self.hunger = 0.0
        self.id = random.randint(1000, 9999)
        self.health = 100.0
        self.max_speed = 2
        self.alive = True

    def update_hunger(self):
        self.hunger = min(100, self.hunger + 0.02)

    def eat(self):
        self.hunger = max(0, self.hunger - 25)

    @property
    def dz(self):
        """Depth of the swimming lane. A fry is small, but it still swims in its adult lane."""
        return getattr(self, "adult_z", self.z)

    def life_frac(self):
        return getattr(self, "age", 0) / getattr(self, "lifespan", LIFESPAN)

    def vigor(self):
        """-1 (pale and old) .. 0 (dull juvenile / plain) .. 1 (prime of life: richer and brighter)."""
        if not hasattr(self, "age"):
            return 0.0
        if self.growth < 1.0:
            return -0.1
        life = self.life_frac()
        if life < 0.2:
            return 0.3 + 0.7 * life / 0.2
        if life < 0.55:
            return 1.0
        if life < 0.8:
            return 1.0 - (life - 0.55) / 0.25
        return -min(1.0, (life - 0.8) / 0.3)

    def life_stage(self):
        if not hasattr(self, "age"):
            return "adult"
        if self.growth < 0.5:
            return "fry"
        if self.growth < 1.0:
            return "juvenile"
        life = self.life_frac()
        return "elder" if life > 0.8 else "prime" if self.vigor() > 0.8 else "adult"

    def get_depth_color(self, base_color):
        if hasattr(self, "hl"):
            base_color = hue_shift(base_color, self.gene_key[0])   # the colour line gene
        r, g, b = base_color[0], base_color[1], base_color[2]
        v = self.vigor()
        if v > 0.02:      # prime: richer colour, a touch brighter
            lum = 0.3 * r + 0.59 * g + 0.11 * b
            k = 1.0 + 0.22 * v
            br = 1.0 + 0.10 * v
            r, g, b = (lum + (r - lum) * k) * br, (lum + (g - lum) * k) * br, (lum + (b - lum) * k) * br
        elif v < -0.02:   # old (or a dull fry): washed out towards a pale grey
            lum = 0.3 * r + 0.59 * g + 0.11 * b
            t = -v * 0.55
            grey = lum * 0.6 + 120
            r, g, b = r * (1 - t) + grey * t, g * (1 - t) + grey * t, b * (1 - t) + grey * t
        dim = 0.4 + (self.dz * 0.6)
        return (max(0, min(255, int(r * dim))), max(0, min(255, int(g * dim))), max(0, min(255, int(b * dim))))

    def apply_force(self, force):
        self.acc += force

    def update(self, pellets, algae):
        self.z += self.z_speed
        if self.z < 0.6 or self.z > 1.1:
            self.z_speed *= -1

        self.hunger += 0.05
        if self.hunger >= MAX_HUNGER:
            self.hunger = MAX_HUNGER
            self.health -= 0.1
            if self.health <= 0:
                self.alive = False

        target_pos, target_ref, is_alg = None, None, False

        if self.hunger > 40:
            candidates = [(p.pos, p, False) for p in pellets] + \
                         [(pygame.Vector2(a), a, True) for a in algae]
            if candidates:
                target_pos, target_ref, is_alg = min(candidates, key=lambda c: self.pos.distance_to(c[0]))

        if target_pos and self.pos.distance_to(target_pos) < 250:
            to_target = target_pos - self.pos
            if to_target.length_squared() > 0:
                self.apply_force(to_target.normalize() * 0.2)
            if self.pos.distance_to(target_pos) < 10:
                self.hunger = max(0, self.hunger - (20 if is_alg else 60))
                if is_alg:
                    algae.remove(target_ref)
                else:
                    pellets.remove(target_ref)
                if DEBUG_EVENTS:
                    print(f"{self.__class__, self.id} has Eaten {target_ref.__class__}")

        self.vel += self.acc
        if self.vel.length() > self.max_speed:
            self.vel.scale_to_length(self.max_speed)
        self.pos += self.vel
        self.acc *= 0

        if self.pos.x < 0 or self.pos.x > SCREEN_WIDTH:
            self.vel.x *= -1
        if self.pos.y < WATER_TOP or self.pos.y > SCREEN_HEIGHT - SAND_HEIGHT:
            self.vel.y *= -1

        if random.random() < 0.005:
            bubbles.append(Bubble(self.pos.x, self.pos.y))

    def draw_shadow(self, surface, width):
        dune_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(self.pos.x * 0.02) * 5 + math.cos(self.pos.x * 0.05) * 2
        s_col = (20, 20, 20, 70) if self.health > 30 else (80, 20, 20, 90)
        pygame.draw.ellipse(surface, s_col, (self.pos.x, dune_y, width * self.z, 5))

class ClownFish(Fish):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.z = random.uniform(0.3, 0.5)
        self.max_speed = 3.0
        self.lerp_speed = 0.15
        self.angle = 0.0
        self.base_color = (255, 140, 0)
        self.stripe_color = (255, 255, 255)
        self.trim_color = (20, 20, 20)
        self.hunger = 0.0
        self.hunger_rate = 0.05
        self.full_threshold = 30.0
        self.detection_range = 250
        self.eat_range = 15
        num_stripes = random.randint(2, 4)
        self.stripes = []
        for i in range(num_stripes):
            width = random.uniform(10, 20)
            x_offset = -45 + (80 / num_stripes) * i + random.uniform(-5, 5)
            y_shift = random.uniform(-2, 2)
            height_mult = random.uniform(0.8, 1.0)
            self.stripes.append({'w': width, 'ox': x_offset, 'oy': y_shift, 'h_m': height_mult})

    def behavior(self, fishes, algaes, krills):
        self.hunger = min(100, self.hunger + self.hunger_rate)
        target = None
        if self.hunger > self.full_threshold:
            min_dist = self.detection_range
            for k in krills:
                dist = self.pos.distance_to(k.pos)
                if dist < min_dist:
                    min_dist = dist
                    target = k

        if target:
            direction = target.pos - self.pos
            if direction.length_squared() > 0:
                hunger_drive = 0.4 + (self.hunger / 200.0)
                self.apply_force(direction.normalize() * hunger_drive)

            if min_dist < self.eat_range:
                if target in krills:
                    krills.remove(target)
                    self.hunger = max(0, self.hunger - 40)
                    self.mouth_open_timer = 15
                    krills.append(Krill())
        else:
            if random.random() < 0.05:
                wobble_strength = 0.5 if self.hunger < self.full_threshold else 1.0
                wobble = pygame.Vector2(random.uniform(-wobble_strength, wobble_strength),
                                        random.uniform(-wobble_strength, wobble_strength))
                self.apply_force(wobble)

        for o in fishes:
            if isinstance(o, ClownFish) and o != self:
                dist = self.pos.distance_to(o.pos)
                if dist < 100:
                    self.vel += o.vel * 0.03

        if self.vel.length() > 0.1:
            target_angle = math.degrees(math.atan2(-self.vel.y, abs(self.vel.x)))
            target_angle = max(-30, min(30, target_angle))
            self.angle += (target_angle - self.angle) * self.lerp_speed

    def draw(self, surface):
        render_clown(self, surface, self.base_color)


class BlackClownFish(ClownFish):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.base_color = (30, 30, 35)
        self.trim_color = (10, 10, 15)
        self.max_speed = 2.8


class SebaeClownFish(ClownFish):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.base_color = (35, 30, 25)  # Dark "Melanistic" body
        self.accent_color = (255, 200, 20)  # Bright Sebae Yellow
        self.stripe_color = (250, 250, 255)
        self.trim_color = (15, 15, 15)

        # Sebae typically have 2 very thick, prominent white bars
        self.stripes = []
        for i in range(2):
            width = random.uniform(22, 30)
            x_offset = -25 + (60 * i)
            y_shift = random.uniform(-1, 1)
            # The first stripe (head) is often taller and wraps the face
            height_mult = 1.2 if i == 0 else 1.0
            self.stripes.append({'w': width, 'ox': x_offset, 'oy': y_shift, 'h_m': height_mult})

    def draw(self, surface):
        render_clown(self, surface, self.accent_color, (255, 196, 40))


class YellowTang(Fish):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.z = random.uniform(0.4, 0.6)
        self.max_speed = 3.5
        self.lerp_speed = 0.2
        self.angle = 0.0
        self.base_color = (255, 225, 0)
        self.eye_color = (40, 40, 0)
        self.peck_timer = 0
        self.is_pecking = False
        self.target_spot = None

    def behavior(self, fishes):
        if self.is_pecking:
            self.vel *= 0.5
            self.peck_timer -= 1
            if self.peck_timer <= 0:
                self.is_pecking = False
        else:
            if random.random() < 0.01:
                self.is_pecking = True
                self.peck_timer = random.randint(30, 60)
            if self.vel.length() > 0.1:
                target_angle = math.degrees(math.atan2(-self.vel.y, abs(self.vel.x)))
                self.angle += (target_angle - self.angle) * self.lerp_speed

    def draw(self, surface):
        self.draw_shadow(surface, 12)
        z = self.z * SS
        W, H = int(200 * z), int(190 * z)
        fs = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = W // 2, H // 2
        yel = self.get_depth_color(self.base_color)
        t = pygame.time.get_ticks() * 0.01
        L, hh = 100 * z, 43 * z
        root_x, nose = cx - L / 2, cx + L / 2
        sway = math.sin(t * 2.0) * 7 * z
        fin_c = mix(yel, (255, 255, 120), 0.25)

        tail = fin_shape((root_x + 6 * z, cy - 4 * z), [(root_x - 8 * z, cy - 18 * z + sway), (root_x - 26 * z, cy - 36 * z + sway),
                                                        (root_x - 17 * z, cy - 8 * z + sway), (root_x - 15 * z, cy + sway),
                                                        (root_x - 17 * z, cy + 8 * z + sway), (root_x - 26 * z, cy + 36 * z + sway),
                                                        (root_x - 8 * z, cy + 18 * z + sway)], (root_x + 6 * z, cy + 4 * z))
        draw_fin(fs, tail, tone(yel, 0.95), 9, (root_x + 5 * z, cy), 235, tone(yel, 1.25), SS)
        dorsal = fin_shape((cx + L * 0.3, cy - hh * 0.8), [(cx + L * 0.16, cy - hh - 10 * z), (cx - L * 0.05, cy - hh - 16 * z),
                                                            (cx - L * 0.26, cy - hh - 12 * z), (cx - L * 0.4, cy - hh * 0.5)],
                           (cx - L * 0.44, cy - hh * 0.2))
        draw_fin(fs, dorsal, fin_c, 10, (cx - L * 0.05, cy - hh * 0.55), 230, tone(yel, 1.2), SS)
        anal = fin_shape((cx + L * 0.12, cy + hh * 0.9), [(cx - L * 0.02, cy + hh + 12 * z), (cx - L * 0.22, cy + hh + 11 * z),
                                                          (cx - L * 0.38, cy + hh * 0.5)], (cx - L * 0.43, cy + hh * 0.25))
        draw_fin(fs, anal, fin_c, 8, (cx - L * 0.1, cy + hh * 0.55), 230, tone(yel, 1.2), SS)

        outline = body_outline(cx, cy, L, hh, hh, peak=0.5, pt=0.7, pn=0.7, ped=0.1)
        paint_body(fs, outline, tone(yel, 0.88), tone(yel, 1.05), mix(yel, (255, 255, 200), 0.42),
                   scale=(6 * z, tone(yel, 0.7), 36), shine=0.4)
        # snout tube with a tiny mouth that works while grazing
        peck = math.sin(t * 10) * 3 * z if self.is_pecking else 0
        snout = [(nose - 10 * z, cy - 9 * z), (nose + 10 * z, cy - 4 * z), (nose + 15 * z + peck, cy - 1 * z),
                 (nose + 15 * z + peck, cy + 4 * z), (nose + 9 * z, cy + 6 * z), (nose - 10 * z, cy + 11 * z)]
        paint_body(fs, smooth_closed(snout, 3), tone(yel, 0.9), yel, tone(yel, 1.1), shine=0.2)
        pygame.draw.line(fs, tone(yel, 0.55), (nose + 8 * z, cy + 1 * z), (nose + 14 * z + peck, cy + 2 * z), max(1, int(z)))
        pygame.draw.aalines(fs, tone(yel, 0.6), True, outline)
        # lateral sheen and the white tail-spine
        pygame.draw.line(fs, (255, 255, 215, 120), (cx - L * 0.25, cy + 2 * z), (cx + L * 0.2, cy - 1 * z), max(1, int(1.4 * z)))
        pygame.draw.ellipse(fs, (250, 250, 240), (root_x + 4 * z, cy - 3 * z, 11 * z, 5 * z))
        pygame.draw.ellipse(fs, tone(yel, 0.55), (root_x + 4 * z, cy - 3 * z, 11 * z, 5 * z), 1)
        flap = math.sin(t * 4) * 2 * z
        pect = fin_shape((cx + L * 0.16, cy + hh * 0.1), [(cx + L * 0.02, cy + hh * 0.2 + flap), (cx - L * 0.06, cy + hh * 0.55 + flap)],
                         (cx + L * 0.12, cy + hh * 0.5))
        draw_fin(fs, pect, (255, 245, 150), 5, (cx + L * 0.14, cy + hh * 0.3), 150, None)
        draw_eye(fs, int(cx + L * 0.32), int(cy - hh * 0.2), 5.5 * z, (232, 218, 110), tone(yel, 0.4))
        peck_shake = math.sin(t * 15) * 5 if self.is_pecking else 0
        blit_fish(surface, fs, (self.pos.x, self.pos.y), self.vel.x >= 0, self.angle + peck_shake)


class BlueTrevally(Fish):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.z = random.uniform(0.5, 0.8)
        self.max_speed = 8.0
        self.lerp_speed = 0.25
        self.angle = 0.0
        self.base_color = (160, 190, 210)
        self.fin_blue = (0, 160, 255)
        self.spot_color = (0, 255, 255)

    def behavior(self, fishes):
        # 1. Vertical Constraint: Stay away from the bottom
        # Define a 'soft floor' threshold (e.g., 150 pixels above the sand)
        bottom_threshold = (SCREEN_HEIGHT - SAND_HEIGHT) - 150

        vision_radius = 200
        chase_strength = 0.15

        for other in fishes:
            if other is not self and type(other) is type(self):
                dist_sq = self.pos.distance_squared_to(other.pos)

                # If within vision but not too close (avoid overlapping)
                if 400 < dist_sq < (vision_radius ** 2):
                    # Calculate vector toward the other fish
                    direction = (other.pos - self.pos).normalize()
                    # Apply a force to "chase"
                    self.apply_force(direction * chase_strength)
                    break  # Only chase one friend at a time to keep it snappy

        if self.pos.y > bottom_threshold:
            # Calculate how far deep the fish is into the "forbidden" zone
            depth_penalty = (self.pos.y - bottom_threshold) / 150
            # Apply an upward steering force proportional to the depth
            upward_force = pygame.Vector2(0, -0.5 * depth_penalty)
            self.apply_force(upward_force)

        # 2. Random Movement / Bursts
        if random.random() < 0.03:
            # Bias random vertical bursts slightly upward (-2 to 1)
            # instead of the original (-1 to 1)
            burst = pygame.Vector2(random.uniform(-3, 3), random.uniform(-2, 1))
            self.apply_force(burst)

        # 3. Rotation Logic
        if self.vel.length() > 0.1:
            target_angle = math.degrees(math.atan2(-self.vel.y, abs(self.vel.x)))
            self.angle += (target_angle - self.angle) * self.lerp_speed

    def draw(self, surface):
        self.draw_shadow(surface, 22)
        z = self.z * SS
        W, H = int(250 * z), int(190 * z)
        fs = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = W // 2, H // 2
        silver = self.get_depth_color(self.base_color)
        back = self.get_depth_color((52, 88, 128))
        electric = self.get_depth_color((20, 150, 245))
        cyan = (120, 240, 255)
        t = pygame.time.get_ticks() * 0.01
        gen = random.Random(self.id)
        L, ht, hb = 158 * z, 38 * z, 33 * z
        root_x, nose = cx - L / 2, cx + L / 2
        sway = math.sin(t * 1.5) * 11 * z

        tail = fin_shape((root_x + 8 * z, cy - 4 * z), [(root_x - 12 * z, cy - 22 * z + sway), (root_x - 38 * z, cy - 50 * z + sway),
                                                         (root_x - 22 * z, cy - 10 * z + sway), (root_x - 17 * z, cy + sway),
                                                         (root_x - 22 * z, cy + 10 * z + sway), (root_x - 38 * z, cy + 50 * z + sway),
                                                         (root_x - 12 * z, cy + 22 * z + sway)], (root_x + 8 * z, cy + 4 * z))
        draw_fin(fs, tail, electric, 12, (root_x + 7 * z, cy), 235, cyan, SS)
        dorsal = fin_shape((cx + L * 0.1, cy - ht * 0.95), [(cx - L * 0.02, cy - ht - 22 * z), (cx - L * 0.2, cy - ht - 34 * z),
                                                             (cx - L * 0.3, cy - ht * 0.7)], (cx - L * 0.3, cy - ht * 0.45))
        draw_fin(fs, dorsal, electric, 9, (cx - L * 0.1, cy - ht * 0.8), 225, cyan, SS)
        anal = fin_shape((cx - L * 0.02, cy + hb * 0.95), [(cx - L * 0.14, cy + hb + 20 * z), (cx - L * 0.3, cy + hb + 28 * z),
                                                           (cx - L * 0.34, cy + hb * 0.5)], (cx - L * 0.34, cy + hb * 0.3))
        draw_fin(fs, anal, electric, 8, (cx - L * 0.15, cy + hb * 0.75), 225, cyan, SS)

        outline = body_outline(cx, cy, L, ht, hb, peak=0.42, pt=0.85, pn=0.7, ped=0.1)
        paint_body(fs, outline, back, mix(silver, (200, 225, 240), 0.2), (238, 246, 250),
                   scale=(7 * z, (80, 120, 150), 40), shine=0.45, mid_at=0.5)
        for k in range(7):  # scutes along the tail stalk
            sx = root_x + 8 * z + k * 4.5 * z
            pygame.draw.line(fs, tone(silver, 0.55), (sx, cy - 3 * z), (sx + 2 * z, cy + 3 * z), max(1, int(z * 0.9)))
        pygame.draw.aalines(fs, tone(back, 0.8), True, outline)
        line = [(cx + L * 0.34 - i * 9 * z, cy - 5 * z + math.cos(i * 0.3) * 3 * z) for i in range(13)]
        pygame.draw.lines(fs, (190, 200, 215, 150), False, line, SS)
        for px, py in line:
            if gen.random() > 0.55:
                pygame.draw.circle(fs, cyan, (int(px), int(py + gen.uniform(-9, 9) * z)), max(1, int(1.4 * z)))
        pygame.draw.arc(fs, (60, 90, 120, 170), (cx + L * 0.2, cy - ht * 0.9, 16 * z, (ht + hb) * 0.95), math.pi / 2, math.pi * 1.5, max(1, int(z)))
        p_sway = math.cos(t * 0.8) * 3 * z
        pec = fin_shape((cx + L * 0.17, cy + 2 * z), [(cx + L * 0.02, cy + 16 * z + p_sway), (cx - L * 0.14, cy + 30 * z + p_sway)],
                        (cx + L * 0.12, cy + 14 * z))
        draw_fin(fs, pec, (190, 220, 245), 6, (cx + L * 0.15, cy + 8 * z), 170, None)
        draw_eye(fs, int(cx + L * 0.36), int(cy - 4 * z), 7.5 * z, (225, 205, 120), (30, 40, 55))
        pygame.draw.line(fs, tone(silver, 0.45), (nose - 1 * z, cy + 5 * z), (nose - 16 * z, cy + 8 * z), max(1, int(z)))
        blit_fish(surface, fs, (self.pos.x, self.pos.y), self.vel.x >= 0, self.angle)


IDOL_SPRITES = {}


class MoorishIdol(Fish):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.max_speed = 2.5
        self.filament_length = 12
        self.history = deque([pygame.Vector2(x, y) for _ in range(self.filament_length)], maxlen=self.filament_length)
        self.vel = pygame.Vector2(random.uniform(-2, 2), random.uniform(-1, 1))

    def behavior(self,fishes):
        steering = pygame.Vector2(self.vel.y, -self.vel.x) * 0.05
        self.apply_force(steering)
        filament_root = self.pos + pygame.Vector2(0, -20 * self.z)
        self.history.appendleft(pygame.Vector2(filament_root))

    def draw(self, surface):
        if not self.alive: return
        flip = 1 if self.vel.x > 0 else -1
        z = self.z * SS
        gen = random.Random(self.id)
        stripe_pos_vari = gen.uniform(-5, 5)

        color_white = self.get_depth_color((245, 245, 240))
        color_yellow = self.get_depth_color((255, 210, 40))
        color_black = self.get_depth_color((25, 25, 30))
        color_orange = self.get_depth_color((255, 120, 0))

        # The dorsal filament trails in screen space as the fish moves
        peak = pygame.Vector2(self.pos.x - 5 * self.z * flip, self.pos.y - 45 * self.z)
        self.history.appendleft(peak)
        points = list(self.history)
        for i in range(len(points) - 1):
            thickness = max(1, int(3 * self.z * (1 - i / self.filament_length)))
            pygame.draw.line(surface, color_white, points[i], points[i + 1], thickness)

        key = (self.id, flip, round(self.z * 100), getattr(self, "sex", ""), int((self.vigor() + 1) * 4))  # the body never animates; only the filament moves, and that is drawn above
        sprite = IDOL_SPRITES.get(key)
        if sprite is None:
            sprite = apply_sex(self, self.build_sprite(flip, z, color_white, color_yellow, color_black, color_orange, stripe_pos_vari))
            if len(IDOL_SPRITES) > 300:
                IDOL_SPRITES.clear()
            IDOL_SPRITES[key] = sprite
        surface.blit(sprite, sprite.get_rect(center=(int(self.pos.x), int(self.pos.y))))

    def build_sprite(self, flip, z, color_white, color_yellow, color_black, color_orange, stripe_pos_vari):
        # Drawn facing right, mirrored at the end if the fish faces left. Cached per fish, so cost is paid once.
        sw, sh = int(130 * z), int(120 * z)
        sprite = pygame.Surface((sw, sh), pygame.SRCALPHA)
        cx, cy = sw / 2, sh / 2 + 2 * z

        def P(x, y):
            return (cx + x * z, cy + y * z)

        pearl = color_white
        # fins behind the body: long dorsal sail, anal fin and the forked black tail
        dorsal = fin_shape(P(10, -34), [P(2, -52), P(-12, -60), P(-26, -44)], P(-30, -22))
        draw_fin(sprite, dorsal, color_black, 0, None, 240, None)
        draw_fin(sprite, fin_shape(P(-34, -34), [P(-26, -44)], P(-26, -30)), color_white, 0, None, 200, None)
        anal = fin_shape(P(-4, 34), [P(-16, 48), P(-30, 36)], P(-30, 22))
        draw_fin(sprite, anal, color_black, 0, None, 240, None)
        tail = fin_shape(P(-34, -3), [P(-52, -22), P(-46, -4), P(-52, 20), P(-46, 24)], P(-34, 6))
        draw_fin(sprite, tail, color_black, 7, P(-34, 1), 240, tone(pearl, 0.95), SS)

        body_pts = smooth_closed([P(42, 6), P(33, -2), P(26, -14), P(14, -34), P(-4, -40), P(-20, -30), P(-32, -8),
                                  P(-32, 8), P(-22, 26), P(-4, 38), P(14, 30), P(28, 17), P(38, 12)], 5)
        paint_body(sprite, body_pts, tone(pearl, 0.92), tone(pearl, 1.04), (255, 252, 240),
                   scale=(6 * z, tone(pearl, 0.7), 30), shine=0.35)
        layer = pygame.Surface((sw, sh), pygame.SRCALPHA)
        # yellow rear half, two black bands, orange saddle on the snout
        pygame.draw.polygon(layer, (*color_yellow, 255), smooth_closed([P(-6, -40), P(8, -38), P(12, -6), P(14, 30), P(-6, 40),
                                                                         P(-36, 30), P(-36, -30)], 3))
        band1 = smooth_closed([P(18, -38), P(30, -26), P(34, -6), P(32, 20), P(22, 32), P(10, 22), P(8, -8), P(10, -30)], 3)
        pygame.draw.polygon(layer, (*color_black, 255), band1)
        band2 = smooth_closed([P(-12, -42), P(2, -38), P(2, -4), P(-2, 38), P(-18, 34), P(-14, 0)], 3)
        pygame.draw.polygon(layer, (*color_black, 255), band2)
        pygame.draw.ellipse(layer, (*color_orange, 255), (cx + 26 * z, cy + 2 * z, 14 * z, 8 * z))
        clip_to_polygon(layer, body_pts)
        sprite.blit(layer, (0, 0))
        pygame.draw.aalines(sprite, tone(pearl, 0.5), True, body_pts)
        flap = fin_shape(P(14, 8), [P(2, 14), P(-12, 24)], P(8, 20))
        draw_fin(sprite, flap, color_white, 4, P(10, 12), 150, None)
        draw_eye(sprite, int(cx + 24 * z), int(cy - 6 * z), 4.5 * z, (235, 235, 235), (10, 10, 10))
        pygame.draw.circle(sprite, (255, 255, 255), (int(cx + 22.5 * z), int(cy - 7.5 * z)), max(1, int(1.2 * z)))
        if flip < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        return pygame.transform.smoothscale(sprite, (sw // SS, sh // SS))

    def draw_shadow(self, surface):
        super().draw_shadow(surface, 40)

class ReefFish(Fish):
    """Shared plumbing for the newer species: heading-based tilt, a gentle wander and a preferred depth band."""
    family_name = None

    def tilt(self):
        if self.vel.length() > 0.1:
            ta = max(-30, min(30, math.degrees(math.atan2(-self.vel.y, abs(self.vel.x)))))
            self.angle += (ta - self.angle) * self.lerp_speed

    def wobble(self, strength=0.4, chance=0.04):
        if random.random() < chance:
            self.apply_force(pygame.Vector2(random.uniform(-strength, strength), random.uniform(-strength, strength) * 0.6))

    def prefer_depth(self, lo, hi, strength=0.004):
        if self.pos.y < lo:
            self.apply_force(pygame.Vector2(0, (lo - self.pos.y) * strength))
        elif self.pos.y > hi:
            self.apply_force(pygame.Vector2(0, (hi - self.pos.y) * strength))

    def eye(self, surf, ex, ey, z, iris=(235, 235, 235)):
        pygame.draw.circle(surf, iris, (int(ex), int(ey)), max(2, int(5.5 * z)))
        pygame.draw.circle(surf, (10, 10, 10), (int(ex), int(ey)), max(1, int(3.6 * z)))
        pygame.draw.circle(surf, (255, 255, 255), (int(ex - 1.3 * z), int(ey - 1.3 * z)), max(1, int(1.2 * z)))


class RegalTang(ReefFish):
    """Blue tang: cobalt disc, black palette on the back, yellow tail. Schools like the yellow tang."""
    family_name = "tang"

    def __init__(self, x, y):
        super().__init__(x, y)
        self.z = random.uniform(0.42, 0.62)
        self.max_speed = 3.2
        self.lerp_speed = 0.2
        self.angle = 0.0
        self.base_color = (30, 100, 230)

    def behavior(self, fishes):
        self.wobble(0.5, 0.05)
        self.prefer_depth(200, SCREEN_HEIGHT - SAND_HEIGHT - 70)
        self.tilt()

    def draw(self, surface):
        self.draw_shadow(surface, 12)
        z = self.z * SS
        W, H = int(200 * z), int(180 * z)
        fs = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = W // 2, H // 2
        blue = self.get_depth_color(self.base_color)
        black = self.get_depth_color((12, 16, 38))
        yellow = self.get_depth_color((255, 214, 24))
        t = pygame.time.get_ticks() * 0.01
        L, hh = 106 * z, 40 * z
        root_x, nose = cx - L / 2, cx + L / 2
        sway = math.sin(t * 2.0) * 7 * z

        tail = fin_shape((root_x + 6 * z, cy - 4 * z), [(root_x - 8 * z, cy - 18 * z + sway), (root_x - 24 * z, cy - 33 * z + sway),
                                                        (root_x - 16 * z, cy - 7 * z + sway), (root_x - 15 * z, cy + sway),
                                                        (root_x - 16 * z, cy + 7 * z + sway), (root_x - 24 * z, cy + 33 * z + sway),
                                                        (root_x - 8 * z, cy + 18 * z + sway)], (root_x + 6 * z, cy + 4 * z))
        draw_fin(fs, tail, yellow, 9, (root_x + 5 * z, cy), 240, tone(yellow, 1.1), SS)
        dorsal = fin_shape((cx + L * 0.28, cy - hh * 0.8), [(cx + L * 0.14, cy - hh - 8 * z), (cx - L * 0.08, cy - hh - 12 * z),
                                                            (cx - L * 0.3, cy - hh - 6 * z), (cx - L * 0.4, cy - hh * 0.5)],
                           (cx - L * 0.43, cy - hh * 0.2))
        draw_fin(fs, dorsal, tone(blue, 0.62), 9, (cx - L * 0.05, cy - hh * 0.55), 240, tone(blue, 1.3), SS)
        anal = fin_shape((cx + L * 0.1, cy + hh * 0.9), [(cx - L * 0.04, cy + hh + 9 * z), (cx - L * 0.25, cy + hh + 8 * z),
                                                         (cx - L * 0.38, cy + hh * 0.5)], (cx - L * 0.43, cy + hh * 0.25))
        draw_fin(fs, anal, tone(blue, 0.62), 8, (cx - L * 0.1, cy + hh * 0.55), 240, tone(blue, 1.3), SS)

        outline = body_outline(cx, cy, L, hh, hh, peak=0.5, pt=0.7, pn=0.7, ped=0.1)
        paint_body(fs, outline, tone(blue, 0.72), tone(blue, 1.12), tone(blue, 1.55),
                   scale=(6 * z, tone(blue, 0.5), 40), shine=0.42, mid_at=0.55)
        snout = smooth_closed([(nose - 10 * z, cy - 8 * z), (nose + 8 * z, cy - 3 * z), (nose + 12 * z, cy + 1 * z),
                               (nose + 8 * z, cy + 5 * z), (nose - 10 * z, cy + 10 * z)], 3)
        paint_body(fs, snout, tone(blue, 0.85), blue, tone(blue, 1.2), shine=0.2)
        layer = pygame.Surface((W, H), pygame.SRCALPHA)
        palette = smooth_closed([(cx + L * 0.27, cy - 9 * z), (cx + L * 0.12, cy - hh * 0.78), (cx - L * 0.12, cy - hh * 1.02),
                                 (cx - L * 0.4, cy - hh * 0.66), (cx - L * 0.52, cy - 2 * z), (cx - L * 0.34, cy + 3 * z),
                                 (cx - L * 0.16, cy - 3 * z), (cx - L * 0.02, cy + hh * 0.17), (cx + L * 0.1, cy - hh * 0.1),
                                 (cx + L * 0.2, cy - hh * 0.2)], 5)
        pygame.draw.polygon(layer, (*black, 255), palette)
        pygame.draw.lines(layer, (*tone(blue, 1.25), 150), True, palette, max(1, int(z * 0.8)))
        clip_to_polygon(layer, outline)
        fs.blit(layer, (0, 0))
        pygame.draw.aalines(fs, tone(blue, 0.45), True, outline)
        pygame.draw.ellipse(fs, (240, 245, 255), (root_x + 4 * z, cy + 1 * z, 10 * z, 5 * z))
        flap = math.sin(t * 4) * 2 * z
        pect = fin_shape((cx + L * 0.16, cy + hh * 0.1), [(cx + L * 0.02, cy + hh * 0.2 + flap), (cx - L * 0.06, cy + hh * 0.55 + flap)],
                         (cx + L * 0.12, cy + hh * 0.5))
        draw_fin(fs, pect, yellow, 5, (cx + L * 0.14, cy + hh * 0.3), 170, None)
        draw_eye(fs, int(cx + L * 0.33), int(cy - hh * 0.18), 5.5 * z, (240, 230, 120), (10, 10, 20))
        blit_fish(surface, fs, (self.pos.x, self.pos.y), self.vel.x >= 0, self.angle)



class CopperbandButterfly(ReefFish):
    """Pale, tall-bodied butterflyfish with copper bands, a long snout for probing crevices, and a false eyespot.
    Patrols in pairs and stops to pick at the rocks."""
    family_name = "butterfly"

    def __init__(self, x, y):
        super().__init__(x, y)
        self.z = random.uniform(0.55, 0.8)
        self.max_speed = 2.2
        self.lerp_speed = 0.15
        self.angle = 0.0
        self.base_color = (242, 242, 236)
        self.probe = 0

    def behavior(self, fishes):
        self.wobble(0.3, 0.03)
        self.prefer_depth(SCREEN_HEIGHT - SAND_HEIGHT - 330 * VS, SCREEN_HEIGHT - SAND_HEIGHT - 60)
        if self.probe > 0:
            self.probe -= 1
            self.vel *= 0.6
        elif random.random() < 0.006:
            self.probe = random.randint(40, 90)
        self.tilt()
        if self.probe > 0:
            self.angle = -22.0  # nose down, picking at the reef

    def draw(self, surface):
        self.draw_shadow(surface, 16)
        z = self.z * SS
        W, H = int(200 * z), int(160 * z)
        fs = pygame.Surface((W, H), pygame.SRCALPHA)
        cx, cy = W // 2, H // 2
        white = self.get_depth_color(self.base_color)
        copper = self.get_depth_color((226, 132, 38))
        gold = self.get_depth_color((247, 208, 96))
        dark = (46, 34, 30)
        t = pygame.time.get_ticks() * 0.008

        def P(x, y):
            return (cx + x * z, cy + y * z)

        sway = math.sin(t * 1.6) * 3 * z
        draw_fin(fs, fin_shape(P(-34, -4), [P(-48, -10 + sway / z), P(-50, 0), P(-48, 10 + sway / z)], P(-34, 4)), (250, 232, 150), 5, P(-36, 0), 190, tone(copper, 0.9), SS)
        dorsal = fin_shape(P(14, -34), [P(2, -52), P(-14, -54), P(-30, -38)], P(-36, -20))
        draw_fin(fs, dorsal, gold, 9, P(-8, -32), 230, tone(copper, 0.85), SS)
        anal = fin_shape(P(8, 32), [P(-6, 48), P(-22, 46), P(-32, 30)], P(-36, 14))
        draw_fin(fs, anal, gold, 8, P(-12, 30), 230, tone(copper, 0.85), SS)

        body = smooth_closed([P(34, -2), P(28, -18), P(14, -36), P(-8, -42), P(-28, -32), P(-40, -10), P(-38, 8),
                              P(-28, 28), P(-6, 40), P(14, 34), P(28, 20), P(34, 6)], 5)
        paint_body(fs, body, tone(white, 0.9), tone(white, 1.05), (255, 255, 248), scale=(6 * z, tone(white, 0.7), 40), shine=0.45)
        layer = pygame.Surface((W, H), pygame.SRCALPHA)
        for x0, wd, lean in ((-26, 11, 6), (-2, 12, 6), (22, 9, 5)):  # copper bands, curving back at the top
            band = smooth_closed([P(x0 + lean, -44), P(x0 + lean + wd, -44), P(x0 + wd + 1, 0), P(x0 + wd - 2, 44), P(x0 - 3, 44), P(x0 - 1, 0)], 3)
            pygame.draw.polygon(layer, (*copper, 255), band)
        pygame.draw.polygon(layer, (*dark, 230), [P(24, -14), P(34, -12), P(34, -6), P(24, -8)])  # thin eye mask
        clip_to_polygon(layer, body)
        fs.blit(layer, (0, 0))
        pygame.draw.aalines(fs, tone(white, 0.5), True, body)
        # the long forceps snout
        snout = smooth_closed([P(28, -9), P(50, -4), P(76, 0), P(76, 3), P(50, 6), P(28, 12)], 3)
        paint_body(fs, snout, gold, tone(gold, 1.05), tone(gold, 0.85), shine=0.2)
        pygame.draw.aalines(fs, tone(copper, 0.8), True, snout)
        # false eyespot near the tail, a real eye near the front
        pygame.draw.circle(fs, (12, 10, 10), (int(P(-24, -22)[0]), int(P(-24, -22)[1])), max(2, int(7 * z)))
        pygame.draw.circle(fs, (250, 250, 245), (int(P(-24, -22)[0]), int(P(-24, -22)[1])), max(2, int(7 * z)), max(1, int(z * 1.3)))
        draw_eye(fs, int(P(24, -8)[0]), int(P(24, -8)[1]), 5 * z, (240, 235, 220), (15, 12, 12))
        blit_fish(surface, fs, (self.pos.x, self.pos.y), self.vel.x >= 0, self.angle)



class LyretailAnthias(ReefFish):
    """Small, bright schooling fish that hang in the water high above the reef, facing into the current."""
    family_name = "anthias"

    def __init__(self, x, y):
        super().__init__(x, y)
        self.z = random.uniform(0.3, 0.45)
        self.max_speed = 2.6
        self.lerp_speed = 0.2
        self.angle = 0.0
        self.male = random.random() < 0.4
        self.base_color = (255, 128, 60) if self.male else (246, 112, 160)

    def behavior(self, fishes):
        self.wobble(0.35, 0.06)
        self.prefer_depth(SCREEN_HEIGHT - SAND_HEIGHT - 360 * VS, SCREEN_HEIGHT - SAND_HEIGHT - 190 * VS, 0.006)
        self.apply_force(pygame.Vector2(-eco.current * 2.0, 0))  # they face into the flow
        self.tilt()

    def draw(self, surface):
        self.draw_shadow(surface, 8)
        z = self.z * SS
        surf_w, surf_h = int(190 * z), int(120 * z)
        fish_surf = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        cx, cy = surf_w // 2, surf_h // 2
        col = self.get_depth_color(self.base_color)
        belly = self.get_depth_color(mix(self.base_color, (255, 232, 205), 0.55))
        purple = self.get_depth_color((190, 60, 190))
        t = pygame.time.get_ticks() * 0.012

        sway = math.sin(t * 2.0) * 5 * z
        for sgn in (-1, 1):  # forked "lyre" tail with trailing filaments
            lobe = [(cx - 34 * z, cy), (cx - 62 * z, cy + sgn * 24 * z + sway), (cx - 48 * z, cy + sgn * 2 * z)]
            pygame.draw.polygon(fish_surf, col, lobe)
            pygame.draw.aaline(fish_surf, tone(col, 1.2), lobe[1], (cx - 84 * z, cy + sgn * 38 * z + sway))
        ray = (32 if self.male else 18) * z
        pygame.draw.polygon(fish_surf, purple, [(cx - 18 * z, cy - 13 * z), (cx - 6 * z, cy - 13 * z - ray), (cx + 14 * z, cy - 12 * z)])
        shaded_ellipse(fish_surf, (cx - 38 * z, cy - 15 * z, 76 * z, 30 * z), tone(col, 1.1), belly)
        pygame.draw.line(fish_surf, purple, (cx + 22 * z, cy - 5 * z), (cx - 30 * z, cy - 7 * z), max(1, int(2.5 * z)))
        pygame.draw.polygon(fish_surf, tone(col, 1.1), [(cx + 6 * z, cy + 5 * z), (cx - 6 * z, cy + 16 * z + math.sin(t * 5) * 2 * z), (cx + 12 * z, cy + 10 * z)])
        self.eye(fish_surf, cx + 27 * z, cy - 3 * z, z * 0.9)
        blit_fish(surface, fish_surf, (self.pos.x, self.pos.y), self.vel.x >= 0, self.angle)


class SpottedPuffer(ReefFish):
    """Slow, round and dotted. When scared it swallows water and swells into a spiny ball that predators skip."""
    family_name = "puffer"

    def __init__(self, x, y):
        super().__init__(x, y)
        self.z = random.uniform(0.6, 0.9)
        self.max_speed = 1.5
        self.lerp_speed = 0.1
        self.angle = 0.0
        self.puff = 0.0

    def behavior(self, fishes):
        goal = 1.0 if getattr(self, "fear", 0.0) > 0.4 else 0.0
        self.puff += (goal - self.puff) * 0.06
        self.wobble(0.25, 0.03)
        self.prefer_depth(SCREEN_HEIGHT - SAND_HEIGHT - 260 * VS, SCREEN_HEIGHT - SAND_HEIGHT - 60)
        self.tilt()

    def draw(self, surface):
        self.draw_shadow(surface, 22)
        z = self.z * SS
        size = int(170 * z)
        fs = pygame.Surface((size, size), pygame.SRCALPHA)
        cx, cy = size // 2, size // 2
        t = pygame.time.get_ticks() * 0.01
        puff = self.puff
        r = (20 + 17 * puff) * z
        cream = self.get_depth_color((228, 214, 160))
        belly = self.get_depth_color((252, 248, 232))
        dark = self.get_depth_color((34, 26, 18))
        sway = math.sin(t * 2.0) * 4 * z

        tail = fin_shape((cx - r * 0.8, cy - 3 * z), [(cx - r - 14 * z, cy - 13 * z + sway), (cx - r - 20 * z, cy + sway),
                                                      (cx - r - 14 * z, cy + 13 * z + sway)], (cx - r * 0.8, cy + 3 * z))
        draw_fin(fs, tail, tone(cream, 0.92), 7, (cx - r * 0.8, cy), 225, tone(cream, 0.6), SS)
        dfin = fin_shape((cx - r * 0.35, cy - r * 0.8), [(cx - r * 0.5, cy - r * 0.9 - 7 * z + math.sin(t * 8) * 1.5 * z), (cx - r * 0.7, cy - r * 0.7)],
                         (cx - r * 0.8, cy - r * 0.5))
        draw_fin(fs, dfin, tone(cream, 0.95), 4, (cx - r * 0.5, cy - r * 0.7), 215, None)
        outline = []
        for k in range(36):  # slightly pear-shaped: broader behind the eye, tapering toward the beak
            a = math.tau * k / 36
            outline.append((cx + math.cos(a) * r * (1.0 + 0.06 * math.cos(a)), cy + math.sin(a) * r * 0.92))
        if puff > 0.35:
            for k in range(34):
                a = math.tau * k / 34
                ln = (3 + 10 * puff) * z
                p0 = (cx + math.cos(a) * r * 0.97, cy + math.sin(a) * r * 0.9)
                pygame.draw.line(fs, tone(belly, 0.85), p0, (p0[0] + math.cos(a) * ln, p0[1] + math.sin(a) * ln), max(1, int(z * 0.9)))
        paint_body(fs, outline, tone(cream, 0.82), tone(cream, 1.04), belly, scale=(5 * z, tone(cream, 0.6), 30), shine=0.4, mid_at=0.5)
        gen = random.Random(self.id)
        layer = pygame.Surface((size, size), pygame.SRCALPHA)
        for _ in range(22):  # dark spots on the back, a clean pale belly
            a, d = gen.uniform(0, math.tau), gen.uniform(0, 0.88) * r
            px, py = cx + math.cos(a) * d, cy + math.sin(a) * d * 0.9 - r * 0.12
            if py < cy + r * 0.28:
                rr = max(1, int(gen.uniform(1.4, 2.8) * z * (1 + 0.5 * puff)))
                pygame.draw.circle(layer, (*dark, 235), (int(px), int(py)), rr)
        clip_to_polygon(layer, outline)
        fs.blit(layer, (0, 0))
        pygame.draw.aalines(fs, tone(cream, 0.5), True, outline)
        # beak-like mouth and lips
        mx, my = cx + r * 0.95, cy + r * 0.08
        pygame.draw.ellipse(fs, tone(belly, 0.95), (mx - 7 * z, my - 4 * z, 11 * z, 8 * z))
        pygame.draw.ellipse(fs, dark, (mx - 7 * z, my - 4 * z, 11 * z, 8 * z), max(1, int(z * 0.9)))
        pygame.draw.line(fs, dark, (mx - 6 * z, my), (mx + 2 * z, my), max(1, int(z * 0.9)))
        flutter = math.sin(t * 8) * 3 * z
        pect = fin_shape((cx + r * 0.1, cy + r * 0.05), [(cx - 10 * z, cy + r * 0.25 + flutter), (cx - 16 * z, cy + r * 0.5 + flutter)],
                         (cx + r * 0.0, cy + r * 0.4))
        draw_fin(fs, pect, tone(cream, 0.95), 5, (cx + r * 0.05, cy + r * 0.2), 190, None)
        draw_eye(fs, int(cx + r * 0.52), int(cy - r * 0.26), 5.8 * z * (1 + 0.15 * puff), (228, 190, 70), (30, 22, 14))
        blit_fish(surface, fs, (self.pos.x, self.pos.y), self.vel.x >= 0, self.angle)



# A reef community per 30 fish: lots of small residents (anthias clouds, tangs in schools, clownfish families at the
# anemones), a few mid-water grazers (butterflyfish and Moorish idols in pairs, puffers near the bottom) and a
# couple of open-water pelagics (trevally).
REEF_TARGET = {LyretailAnthias: 7, YellowTang: 5, RegalTang: 3, ClownFish: 3, SebaeClownFish: 2, BlackClownFish: 2,
               CopperbandButterfly: 2, MoorishIdol: 2, BlueTrevally: 2, SpottedPuffer: 2}
REEF_GROUP = {LyretailAnthias: (5, 7), YellowTang: (4, 5), RegalTang: (3, 3), ClownFish: (2, 3), SebaeClownFish: (2, 2),
              BlackClownFish: (2, 2), CopperbandButterfly: (2, 2), MoorishIdol: (2, 2), BlueTrevally: (2, 3),
              SpottedPuffer: (1, 1)}


def habitat_anchor(fish_class):
    """Where this species likes to hang out: clownfish by an anemone, tangs by the rocks, idols mid-water,
    trevally high in the open water."""
    floor = SCREEN_HEIGHT - SAND_HEIGHT
    if issubclass(fish_class, ClownFish) and anemone_spots:
        spot = random.choice(anemone_spots)
        return pygame.Vector2(spot.x, spot.y - random.randint(20, 90))
    if fish_class is YellowTang:
        if rock_spots:
            spot = random.choice(rock_spots)[0]
            return pygame.Vector2(spot.x, spot.y - random.randint(20, 120))
        return pygame.Vector2(random.randint(60, SCREEN_WIDTH - 60), random.randint(floor - 220, floor - 70))
    if fish_class is RegalTang:
        return pygame.Vector2(random.randint(80, SCREEN_WIDTH - 80), random.randint(int(floor - 300 * VS), floor - 120))
    if fish_class is LyretailAnthias:
        return pygame.Vector2(random.randint(100, SCREEN_WIDTH - 100), random.randint(int(floor - 360 * VS), int(floor - 220 * VS)))
    if fish_class is CopperbandButterfly or fish_class is SpottedPuffer:
        if rock_spots:
            spot = random.choice(rock_spots)[0]
            return pygame.Vector2(spot.x, spot.y - random.randint(10, 70))
    if fish_class is MoorishIdol:
        return pygame.Vector2(random.randint(80, SCREEN_WIDTH - 80), random.randint(int(floor - 320 * VS), int(floor - 130 * VS)))
    if fish_class is BlueTrevally:
        return pygame.Vector2(random.randint(80, SCREEN_WIDTH - 80), random.randint(WATER_TOP + 60, int(WATER_TOP + 230 * VS)))
    return pygame.Vector2(random.randint(60, SCREEN_WIDTH - 60), random.randint(int(floor - 300 * VS), floor - 80))


def spawn_group(fish_class, count):
    anchor = habitat_anchor(fish_class)
    group = []
    for _ in range(count):
        x = max(30, min(SCREEN_WIDTH - 30, anchor.x + random.randint(-45, 45)))
        y = max(WATER_TOP + 30, min(SCREEN_HEIGHT - SAND_HEIGHT - 30, anchor.y + random.randint(-35, 35)))
        group.append(fish_class(x, y))
    return group


# ---- carrying capacity: how many fish the tank can hold, worked out from geometry, water chemistry and frame budget ----
# Space:  every species claims "personal water" = (its drawn body area) x (how much room that lifestyle wants).
#         Schooling fish tolerate crowding (small factor); lone roamers and territorial fish need far more.
#         The tank's usable water area, times the number of depth lanes the z-sorting gives us, is the supply.
# Water:  update_water() adds  0.05 + 0.0015/plant + 0.03/crawler  per tick-pair and each fish costs 0.003, so the
#         filter can carry (gain * WATER_MARGIN) / 0.003 fish before quality starts to fall; the margin leaves room for
#         algae and uneaten food.
# Speed:  a hard ceiling so the sim stays smooth.
SPACE_FACTOR = {"anthias": 6.0, "tang": 7.0, "clown": 6.0, "butterfly": 10.0, "idol": 10.0, "trev": 9.0, "puffer": 12.0}
DEPTH_LANES = 2.2        # fish at different z overlap on screen without actually crowding each other
WATER_MARGIN = 0.7       # use at most 70% of the water-cleaning budget for fish
FRAME_BUDGET = 56        # most fish the frame time will tolerate
FILL_TARGET = 0.85       # seed the tank at this share of its capacity; the rest is headroom for breeding
FOOTPRINTS = {}


def family_of(cls):
    return (getattr(cls, "family_name", None) or ("clown" if issubclass(cls, ClownFish) else "tang"
            if issubclass(cls, YellowTang) else "trev" if issubclass(cls, BlueTrevally) else "idol"))


def footprint(cls):
    """Average on-screen body area (px^2) of an adult of this species, measured by drawing it and taking the
    bounding box of the pixels (clipped so the sand shadow is ignored)."""
    if cls not in FOOTPRINTS:
        canvas = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        cx, cy = SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 60
        window = pygame.Rect(cx - 220, cy - 150, 440, 300)
        draw = ORIGINAL_DRAW.get(cls, cls.draw)
        areas = []
        for _ in range(4):
            canvas.fill((0, 0, 0, 0))
            canvas.set_clip(window)
            probe = cls(cx, cy)
            probe.vel = pygame.Vector2(1, 0)
            draw(probe, canvas)
            r = canvas.subsurface(window).get_bounding_rect()
            areas.append(0.72 * r.w * r.h)  # a fish fills about 72% of its bounding box
        FOOTPRINTS[cls] = sum(areas) / len(areas)
    return FOOTPRINTS[cls]


def demand(cls):
    """Square pixels of water one fish of this species needs to live comfortably."""
    return footprint(cls) * SPACE_FACTOR[family_of(cls)]


def tank_budget():
    """Total 'personal water' the tank can supply, as the lower of the space and water-quality limits."""
    area = SCREEN_WIDTH * (SCREEN_HEIGHT - WATER_TOP - SAND_HEIGHT) * DEPTH_LANES
    water_fish = (0.05 + 0.0015 * len(plants) + 0.03 * len(crawlers)) * WATER_MARGIN / 0.003
    mean_demand = sum(demand(c) * s for c, s in REEF_TARGET.items()) / sum(REEF_TARGET.values())
    return min(area, water_fish * mean_demand, FRAME_BUDGET * mean_demand)


def tank_load(extra=()):
    return sum(demand(type(f)) for f in fishes if f.alive) + sum(demand(c) for c in extra)


def tank_capacity():
    """How many fish of the reef mix fit."""
    mean_demand = sum(demand(c) * s for c, s in REEF_TARGET.items()) / sum(REEF_TARGET.values())
    return int(tank_budget() / mean_demand)


def has_room(cls, count=1):
    return tank_load([cls] * count) <= tank_budget()


def spawn_reef_population(total=None):
    """A starting community in the reef's proportions, placed in species groups at their habitats and sized so
    the stocked load stays at FILL_TARGET of the tank's budget."""
    if total is None:
        total = int(tank_capacity() * FILL_TARGET)
    scale = total / sum(REEF_TARGET.values())
    population = []
    for fish_class, share in REEF_TARGET.items():
        quota = max(1, round(share * scale))
        while quota > 0:
            lo, hi = REEF_GROUP[fish_class]
            size = min(quota, random.randint(lo, hi))
            population += spawn_group(fish_class, size)
            quota -= size
    while len(population) > 1 and sum(demand(type(f)) for f in population) > tank_budget() * FILL_TARGET:
        population.pop()  # rounding pushed us over: drop the last arrivals
    return population


def spawn_random_fish(fishes=None):
    """One replacement fish, favouring whichever species is furthest below its share of the reef."""
    current = globals().get("fishes") or []
    counts = {cls: 0 for cls in REEF_TARGET}
    for f in current:
        if type(f) in counts:
            counts[type(f)] += 1
    total = max(len(current), 1)
    weights = [max(0.4, share * total / 30 - counts[cls] + 0.5) for cls, share in REEF_TARGET.items()]
    fish_class = random.choices(list(REEF_TARGET), weights)[0]
    return spawn_group(fish_class, 1)[0]


class Shark:
    def __init__(self, speed, z, y_pos, direction):
        self.direction = direction  # 1 for Right, -1 for Left
        self.z = z  # Background depth
        self.pos = pygame.Vector2(-150 if direction == 1 else SCREEN_WIDTH + 150, y_pos)
        self.speed = speed * direction
        self.wave_offset = random.uniform(0, math.pi * 2)
        self.size_mult = z * 0.8

    def update(self):
        # Move across screen
        self.pos.x += self.speed
        # Real shark-like "glide" using sine for subtle vertical movement
        self.pos.y += math.sin(pygame.time.get_ticks() * 0.002 + self.wave_offset) * 0.5

    def draw(self, surface):
        z, x, y = self.z, self.pos.x, self.pos.y
        facing = self.direction == 1
        t = pygame.time.get_ticks() * 0.01

        # Deep background transparency
        alpha = int(60 + (self.z * 60))

        # Shark dimensions
        sw, sh = int(220 * self.size_mult), int(80 * self.size_mult)
        shark_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
        cx, cy = sw // 2, sh // 2

        # Colors - desaturated for distance
        body_clr = (80, 95, 110, alpha)
        belly_clr = (140, 150, 160, alpha)

        # 1. Tail (Swaying movement)
        tail_sway = math.sin(t * 0.5 + self.wave_offset) * 15 * z
        tail_pts = [(cx - 40 * z, cy), (cx - 90 * z, cy - 35 * z + tail_sway), (cx - 90 * z, cy + 35 * z + tail_sway)]
        pygame.draw.polygon(shark_surf, body_clr, tail_pts)

        # 2. Body (Fusiform shape)
        pygame.draw.ellipse(shark_surf, body_clr, (cx - 70 * z, cy - 25 * z, 140 * z, 45 * z))
        pygame.draw.ellipse(shark_surf, belly_clr, (cx - 50 * z, cy + 5 * z, 100 * z, 15 * z))

        # 3. Fins (Dorsal and Pectoral)
        pygame.draw.polygon(shark_surf, body_clr,
                            [(cx - 10 * z, cy - 20 * z), (cx - 25 * z, cy - 50 * z), (cx + 15 * z, cy - 15 * z)])
        pygame.draw.polygon(shark_surf, body_clr,
                            [(cx + 10 * z, cy + 10 * z), (cx - 5 * z, cy + 35 * z), (cx + 25 * z, cy + 5 * z)])

        # 4. Eye (Small/Black)
        pygame.draw.circle(shark_surf, (10, 10, 10, alpha), (int(cx + 45 * z), int(cy - 5 * z)), int(2 * z))

        final = shark_surf if facing else pygame.transform.flip(shark_surf, True, False)
        surface.blit(final, final.get_rect(center=(int(x), int(y))))


class SharkSchool:
    def __init__(self):
        self.members = []
        self.active = False
        self.cooldown = random.randint(600, 1800)  # Frames between sightings

    def spawn(self):
        self.active = True
        eco.scare(0.4)
        notify("Shadows pass overhead - sharks!")
        direction = random.choice([1, -1])

        # Restrict base_y to the upper portion of the tank (near WATER_TOP)
        # We use a smaller range to keep the "core" of the school high up
        base_y = random.randint(WATER_TOP + 20, WATER_TOP + 120)

        num_sharks = random.randint(3, 6)
        speed = random.uniform(1.5, 2.5)

        for i in range(num_sharks):
            offset_x = random.randint(-150, 150)
            # Reduced y-offset to keep the school tight and near the surface
            offset_y = random.randint(-40, 40)

            z = random.uniform(0.3, 0.5)

            # Ensure the final position doesn't go above the water line
            final_y = max(WATER_TOP + 30, base_y + offset_y)

            self.members.append(Shark(speed, z, final_y, direction))
            self.members[-1].pos.x -= (offset_x * direction)

    def update_and_draw(self, surface):
        if not self.active:
            self.cooldown -= 1
            if self.cooldown <= 0:
                self.spawn()
            return

        all_gone = True
        for s in self.members:
            s.update()
            s.draw(surface)
            # Check if shark is still on screen (with margin)
            if -300 < s.pos.x < SCREEN_WIDTH + 300:
                all_gone = False

        if all_gone and len(self.members) > 0:
            self.active = False
            self.members = []
            self.cooldown = random.randint(100, 1000)  # Long wait for next school


# =====================================================================
#  ECOSYSTEM LAYER
#  Day/night, tank mood, random events, hunters (barracuda, moray eel,
#  octopus) and the social life of the reef fish: fear, hiding, sleep,
#  curiosity, mobbing and cleaning stations.
# =====================================================================
DAY_LENGTH = 14400  # frames in one full day/night cycle (about four minutes)
BASE_KRILL = 40
EMOTE_SIZE = 22

eco = None
predators, stations = [], []
fx, emotes, ripples, inks, respawn_queue = [], [], [], [], []
anemone_spots, rock_spots = [], []
mouse_track = {"pos": pygame.Vector2(-999, -999), "still": 0, "speed": 0.0, "inside": False}


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def unit(v, fallback=(1.0, 0.0)):
    return v.normalize() if v.length_squared() > 1e-9 else pygame.Vector2(fallback)


def ground_y(x):
    return (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(x * 0.02) * 5 + math.cos(x * 0.05) * 2


journal = []  # (stamp, text) pairs, newest last


def notify(text, log=True):
    global light_notif_text, light_notif_alpha
    light_notif_text = text
    light_notif_alpha = 255
    if log and eco is not None:
        hours = eco.clock * 24
        journal.append((f"Day {eco.day} {int(hours):02d}:{int((hours % 1) * 60):02d}", text))
        del journal[:-80]


# ---- procedural sound effects (no asset files needed) ----
SFX = {}


def build_sfx():
    init = pygame.mixer.get_init()
    if not init or init[1] != -16:
        return
    freq, _, channels = init

    def make(fn, dur):
        buf = array("h")
        for i in range(int(freq * dur)):
            v = int(max(-1.0, min(1.0, fn(i / freq, i / (freq * dur)))) * 12000)
            buf.extend([v] * channels)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    rnd = random.Random(7)
    SFX["thump"] = make(lambda t, u: (math.sin(math.tau * (90 - 50 * u) * t) * 0.9 + rnd.uniform(-0.25, 0.25)) * (1 - u) ** 2, 0.4)
    SFX["knock"] = make(lambda t, u: (math.sin(math.tau * 210 * t) * 0.7 + rnd.uniform(-0.3, 0.3)) * (1 - u) ** 3, 0.14)
    SFX["bubble"] = make(lambda t, u: math.sin(math.tau * (420 + 700 * u) * t) * 0.5 * (1 - u) ** 1.5, 0.09)
    SFX["chime"] = make(lambda t, u: (math.sin(math.tau * 660 * t) + math.sin(math.tau * 880 * (t - 0.12 if t > 0.12 else 0))) * 0.3 * (1 - u) ** 1.2, 0.5)
    SFX["click"] = make(lambda t, u: rnd.uniform(-1, 1) * (1 - u) ** 4, 0.06)
    SFX["hatch"] = make(lambda t, u: math.sin(math.tau * (500 + 900 * ((u * 3) % 1)) * t) * 0.4 * (1 - u), 0.3)


def play_sfx(name, volume=0.6):
    snd = SFX.get(name)
    if snd is not None and not is_muted:
        snd.set_volume(volume)
        snd.play()


def nice_name(obj):
    name = obj.__name__ if isinstance(obj, type) else obj.__class__.__name__
    return "".join(" " + c if c.isupper() and i else c for i, c in enumerate(name))


class Fleck:
    """A tiny drifting speck: scales from a catch, sparkles from a cleaning, jet bubbles."""

    def __init__(self, pos, vel, color, life, size=2, gravity=0.015):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.color = color
        self.life = self.max_life = life
        self.size = size
        self.gravity = gravity

    def update(self):
        self.vel *= 0.96
        self.vel.y += self.gravity
        self.pos += self.vel
        self.life -= 1

    def draw(self, surface):
        col = mix((20, 50, 100), self.color, clamp(self.life / self.max_life))
        pygame.draw.circle(surface, col, (int(self.pos.x), int(self.pos.y)), self.size)


def burst(pos, color, count=10, speed=2.0, life=60, size=2, gravity=0.015):
    for _ in range(count):
        if len(fx) > 400:
            return
        ang = random.uniform(0, math.tau)
        sp = random.uniform(0.3, speed)
        fx.append(Fleck(pos, (math.cos(ang) * sp, math.sin(ang) * sp), color,
                        random.randint(max(2, life // 2), life), size, gravity))


MIST_CACHE = {}


class Mist:
    """A cloud of blood that blooms around a bitten fish and thins out."""

    def __init__(self, pos, size, delay=0):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(random.uniform(-0.4, 0.4), random.uniform(-0.3, 0.05))
        self.size = size
        self.delay = delay
        self.t = 0
        self.max_life = 120
        self.life = self.max_life + delay

    def update(self):
        self.life -= 1
        if self.delay > 0:
            self.delay -= 1
            return
        self.t += 1
        self.pos += self.vel
        self.vel *= 0.97
        self.pos.x += eco.current * 4

    def draw(self, surface):
        if self.delay > 0:
            return
        r = int(self.size * (0.3 + 0.9 * (1 - math.exp(-self.t / 30)))) // 3 * 3
        if r < 3:
            return
        spr = MIST_CACHE.get(r)
        if spr is None:
            spr = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            for k in range(r, 0, -2):
                pygame.draw.circle(spr, (175, 18, 28, int(120 * (1 - k / r) ** 0.7) + 14), (r, r), k)
            MIST_CACHE[r] = spr
        spr.set_alpha(int(255 * clamp(1 - self.t / self.max_life) ** 1.3))
        surface.blit(spr, spr.get_rect(center=(int(self.pos.x), int(self.pos.y))))


class Chunk:
    """A torn bit of flesh or scale that tumbles away from the bite."""

    def __init__(self, pos, color):
        ang = random.uniform(0, math.tau)
        sp = random.uniform(1.0, 3.4)
        self.pos = pygame.Vector2(pos) + (random.uniform(-6, 6), random.uniform(-4, 4))
        self.vel = pygame.Vector2(math.cos(ang) * sp, math.sin(ang) * sp - 0.4)
        self.color = color
        self.rot = random.uniform(0, math.tau)
        self.spin = random.uniform(-0.45, 0.45)
        r = random.uniform(2.2, 5.0)
        self.shape = [(random.uniform(0.5, 1.0) * r, k * math.tau / 5 + random.uniform(-0.4, 0.4)) for k in range(5)]
        self.life = self.max_life = random.randint(55, 95)

    def update(self):
        self.vel *= 0.95
        self.vel.y += 0.035
        self.pos += self.vel
        self.rot += self.spin
        self.life -= 1

    def draw(self, surface):
        f = clamp(self.life / self.max_life)
        col = mix((20, 50, 100), self.color, f ** 0.6)
        pts = [(self.pos.x + math.cos(a + self.rot) * rr, self.pos.y + math.sin(a + self.rot) * rr) for rr, a in self.shape]
        pygame.draw.polygon(surface, col, pts)
        pygame.draw.line(surface, mix((20, 50, 100), (170, 20, 30), f), pts[0], pts[2], 1)


def bite_effect(prey):
    """Blood mist plus a spray of flesh bits and scales around the bitten fish."""
    if len(fx) > 360:
        return
    pos = pygame.Vector2(prey.pos)
    col = getattr(prey, "base_color", (220, 170, 150))
    size = 34 + 40 * max(getattr(prey, "z", 0.6), 0.3)
    for i in range(3):
        fx.append(Mist(pos + (random.uniform(-10, 10), random.uniform(-7, 7)), size * random.uniform(0.8, 1.2), i * 7))
    for _ in range(7):
        fx.append(Chunk(pos, col if random.random() < 0.6 else (215, 70, 75)))
    burst(pos, (190, 25, 35), 10, 2.4, 60, 2, 0.0)
    burst(pos, mix(col, (255, 255, 255), 0.35), 8, 2.8, 60, 1)


def eat_fish(hunter, prey, scare=0.5):
    """Shared kill routine for every hunter: the prey dies, blood clouds the water, scraps sink."""
    prey.alive = False
    hunter.kills = getattr(hunter, "kills", 0) + 1
    eco.kills += 1
    eco.scare(scare)
    bite_effect(prey)
    play_sfx("thump")
    for _ in range(2):
        pellets.append(Scrap(prey.pos.x + random.uniform(-14, 14), prey.pos.y + random.uniform(-8, 8)))
    who = f"{hunter.name} the {getattr(hunter, 'label', nice_name(hunter))}" if hasattr(hunter, "name") else hunter.label
    notify(f"{who} caught {getattr(prey, 'name', 'a')} the {nice_name(prey)}!" if hasattr(prey, "name")
           else f"{who} caught a {nice_name(prey)}!")


INK_BASE = None


class Ink:
    """An octopus ink cloud: swells quickly, then thins out. Fish steer clear of it."""

    def __init__(self, pos):
        self.pos = pygame.Vector2(pos)
        self.age = 0
        self.life = 280

    @property
    def radius(self):
        return 14 + 54 * (1 - math.exp(-self.age / 55))

    def update(self):
        self.age += 1
        self.pos.x += eco.current * 8
        self.pos.y -= 0.03

    def draw(self, surface):
        global INK_BASE
        if INK_BASE is None:
            INK_BASE = pygame.Surface((96, 96), pygame.SRCALPHA)
            for r in range(48, 0, -2):
                pygame.draw.circle(INK_BASE, (16, 12, 24, min(255, int(215 * (1 - r / 48) ** 0.5) + 40)), (48, 48), r)
        r = int(self.radius)
        sprite = pygame.transform.smoothscale(INK_BASE, (r * 2, r * 2))
        sprite.set_alpha(int(255 * clamp(1 - self.age / self.life) ** 0.8))
        surface.blit(sprite, sprite.get_rect(center=(int(self.pos.x), int(self.pos.y))))


# ---- emotes: little speech bubbles that show what a fish is feeling ----
_emote_font = None
EMOTE_CACHE = {}
EMOTE_COLORS = {"!": (210, 40, 40), "?": (40, 100, 200), "z": (90, 90, 170), "*": (220, 160, 20), "<3": (225, 60, 110)}


def emote_sprite(glyph):
    global _emote_font
    spr = EMOTE_CACHE.get(glyph)
    if spr is None:
        if _emote_font is None:
            _emote_font = pygame.font.SysFont("Arial", 15, bold=True)
        spr = pygame.Surface((EMOTE_SIZE, EMOTE_SIZE), pygame.SRCALPHA)
        c = EMOTE_SIZE // 2
        pygame.draw.circle(spr, (250, 250, 255, 235), (c, c), c)
        pygame.draw.circle(spr, (50, 70, 110, 255), (c, c), c, 1)
        txt = _emote_font.render(glyph, True, EMOTE_COLORS.get(glyph, (40, 40, 40)))
        spr.blit(txt, txt.get_rect(center=(c, c)))
        EMOTE_CACHE[glyph] = spr
    return spr


def add_emote(f, glyph, life=75):
    if f.emote_cd > 0 or len(emotes) > 40:
        return
    f.emote_cd = 140
    emotes.append({"who": f, "glyph": glyph, "life": life, "max": life})


def draw_emotes(surface):
    for e in emotes[:]:
        e["life"] -= 1
        if e["life"] <= 0:
            emotes.remove(e)
            continue
        f = e["who"]
        age = e["max"] - e["life"]
        spr = emote_sprite(e["glyph"])
        surface.blit(spr, spr.get_rect(center=(int(f.pos.x), int(f.pos.y - 24 - 30 * f.z - age * 0.2))))


# ---- the world clock, mood and random events ----
MOOD_COLORS = {"CALM": (130, 220, 160), "CURIOUS": (130, 200, 255), "HUNGRY": (255, 200, 100),
               "TENSE": (255, 190, 90), "PANIC": (255, 90, 90), "DANGER": (255, 70, 70),
               "SLEEPING": (160, 160, 255), "FEEDING FRENZY": (110, 255, 200)}


class Ecosystem:
    def __init__(self):
        self.t = 0
        self.clock = 0.36           # 0 = midnight, 0.5 = noon
        self.cycle_on = True
        self.daylight = 1.0
        self.night = 0.0
        self.fear = 0.0             # ambient jumpiness of the whole tank
        self.avg_fear = 0.0
        self.current = 0.0
        self.current_goal = 0.0
        self.bloom = 0.0
        self.bloom_goal = 0.0
        self.event = None
        self.event_timer = 0
        self.next_event = random.randint(1800, 3000)
        self.kills = 0
        self.births = 0
        self.show_hud = True
        self.mood_counts = {}
        self.tank_mood = "CALM"
        self.day = 1
        self.moon_done = -1
        self.water = 90.0           # water quality, 0..100
        self.selected = None        # the fish being followed
        self.follow = False
        self.cam = pygame.Vector2(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
        self.show_journal = False
        self.feed_idx = 0
        self.decor_idx = 0
        self.photo = False

    @property
    def full_moon(self):
        return self.day % 4 == 0

    def scare(self, amount):
        self.fear = clamp(self.fear + amount)

    def update(self):
        self.t += 1
        if self.cycle_on:
            self.clock += 1.0 / DAY_LENGTH
            if self.clock >= 1.0:
                self.clock -= 1.0
                self.day += 1
                notify(f"Day {self.day} begins", log=False)
        if self.event == "MOON SPAWNING" and self.t % 3 == 0 and fishes:
            f = random.choice(fishes)
            burst(f.pos, random.choice([(255, 190, 230), (170, 240, 255)]), 3, 0.8, 120, 2, -0.012)
        update_water()
        update_breeding()
        self.daylight = 0.5 + 0.5 * math.sin(math.tau * (self.clock - 0.25))
        self.night = clamp((0.32 - self.daylight) / 0.27)
        self.fear = max(0.0, self.fear - 0.0035)
        self.current += (self.current_goal - self.current) * 0.01
        self.bloom += (self.bloom_goal - self.bloom) * 0.01
        if self.event:
            self.event_timer -= 1
            if self.event_timer <= 0:
                self.end_event()
        elif self.night > 0.6 and self.full_moon and self.moon_done != self.day:
            self.moon_done = self.day
            self.start_event("MOON SPAWNING")
        elif self.t >= self.next_event:
            self.start_event()

    def start_event(self, name=None):
        if self.event:
            self.end_event()
        options = ["CURRENT SURGE", "PLANKTON BLOOM"]
        if sum(isinstance(p, Barracuda) for p in predators) < 2:
            options.append("BARRACUDA VISITOR")
        if not any(isinstance(v, (Manta, SeaTurtle)) for v in visitors):
            options.append("RARE VISITOR")
        if name not in options and name != "MOON SPAWNING":
            name = random.choice(options)
        self.event = name
        play_sfx("chime", 0.4)
        if name == "CURRENT SURGE":
            side = random.choice([-1, 1])
            self.current_goal = side * random.uniform(0.05, 0.1)
            self.event_timer = 840
            notify("Current surge! Fish and plants are swept " + ("east" if side > 0 else "west"))
        elif name == "PLANKTON BLOOM":
            self.bloom_goal = 1.0
            self.event_timer = 1500
            for _ in range(36):
                if len(krills) < 100:
                    krills.append(Krill())
            notify("Plankton bloom! The krill are glowing")
        elif name == "MOON SPAWNING":
            self.bloom_goal = 0.6
            self.event_timer = 1500
            notify("Full moon! The reef is spawning")
            return
        elif name == "RARE VISITOR":
            spawn_rare_visitor()
            self.event_timer = 300
        else:
            spawn_visitor()
            self.event_timer = 300
            notify("A barracuda cruises in from the open sea")
        self.next_event = self.t + self.event_timer + random.randint(2400, 4800)

    def end_event(self):
        if self.event == "PLANKTON BLOOM":
            del krills[BASE_KRILL:]
        if self.event == "MOON SPAWNING":
            notify("The spawn drifts away into the dark")
            if not any(isinstance(v, Manta) for v in visitors):
                spawn_rare_visitor("manta")
            self.next_event = self.t + random.randint(1800, 3600)
        self.current_goal = 0.0
        self.bloom_goal = 0.0
        self.event = None

    def tap(self, pos):
        """Knocking on the glass: nearby fish bolt, hunters lose the scent."""
        pos = pygame.Vector2(pos)
        ripples.append([pos, 4.0, 50])
        play_sfx("knock")
        for f in fishes:
            d = f.pos.distance_to(pos)
            if d < 300 and hasattr(f, "bravery"):
                f.fear = max(f.fear, 0.7 * (1 - d / 300) * (1.2 - 0.5 * f.bravery))
        for p in predators:
            p.startle(pos)
        self.scare(0.1)

    def refresh_moods(self):
        if self.t % 20:
            return
        prey = [f for f in fishes if hasattr(f, "mood")]
        n = max(1, len(prey))
        counts = {}
        for f in prey:
            counts[f.mood] = counts.get(f.mood, 0) + 1
        self.mood_counts = counts
        self.avg_fear = sum(f.fear for f in prey) / n
        scared = counts.get("scared", 0) / n
        sleeping = (counts.get("sleeping", 0) + counts.get("hiding", 0)) / n
        hunters = [p for p in predators if p.hunts_fish]
        if any(p.state == "strike" for p in hunters):
            self.tank_mood = "DANGER"
        elif scared > 0.35:
            self.tank_mood = "PANIC"
        elif scared > 0.12 or any(p.state == "stalk" for p in hunters):
            self.tank_mood = "TENSE"
        elif self.night > 0.5 and sleeping > 0.4:
            self.tank_mood = "SLEEPING"
        elif self.event == "PLANKTON BLOOM":
            self.tank_mood = "FEEDING FRENZY"
        elif counts.get("hungry", 0) / n > 0.4:
            self.tank_mood = "HUNGRY"
        elif counts.get("curious", 0) / n > 0.2:
            self.tank_mood = "CURIOUS"
        else:
            self.tank_mood = "CALM"


def spawn_visitor():
    side = random.choice([-1, 1])
    b = Barracuda(-90 if side == 1 else SCREEN_WIDTH + 90, random.randint(160, 340), visitor=True)
    b.vel = pygame.Vector2(side * 2.0, 0)
    predators.append(b)


def update_mouse_track():
    mx, my = world_mouse(pygame.mouse.get_pos())
    p = pygame.Vector2(mx, my)
    speed = p.distance_to(mouse_track["pos"])
    mouse_track["speed"] += (speed - mouse_track["speed"]) * 0.3
    mouse_track["still"] = mouse_track["still"] + 1 if speed < 2.5 else 0
    mouse_track["pos"] = p
    mouse_track["inside"] = bool(pygame.mouse.get_focused()) and 0 <= mx < SCREEN_WIDTH \
        and WATER_TOP < my < SCREEN_HEIGHT - SAND_HEIGHT


def process_respawns():
    for item in respawn_queue[:]:
        due, kind = item
        if eco.t < due:
            continue
        respawn_queue.remove(item)
        if kind == "fish":
            nf = spawn_random_fish()
            if not has_room(type(nf)):
                respawn_queue.append((eco.t + 600, "fish"))  # tank is full: the newcomer waits
                continue
            side = random.choice([-1, 1])
            nf.pos = pygame.Vector2(30 if side == 1 else SCREEN_WIDTH - 30,
                                    random.randint(WATER_TOP + 80, SCREEN_HEIGHT - 150))
            nf.vel = pygame.Vector2(side * 1.5, 0)
            fishes.append(nf)
            eco.births += 1
        else:
            shimps.append(TinyShrimp())


def update_krill(k):
    """Krill drift on a lazy wander, ride the current, and jump away from fish that get close."""
    k.phase += 0.02
    k.apply_force(pygame.Vector2(math.cos(k.phase * 1.3), math.sin(k.phase)) * 0.012)
    k.apply_force(pygame.Vector2(eco.current * 0.6, 0))
    for f in fishes:
        off = k.pos - f.pos
        if off.length_squared() < 50 * 50:
            k.apply_force(unit(off) * 0.9)
            break
    k.update()
    if k.pos.x < 10:
        k.vel.x = abs(k.vel.x)
    elif k.pos.x > SCREEN_WIDTH - 10:
        k.vel.x = -abs(k.vel.x)
    if k.pos.y < WATER_TOP + 30:
        k.vel.y = abs(k.vel.y)
    elif k.pos.y > SCREEN_HEIGHT - 70:
        k.vel.y = -abs(k.vel.y)


def shrimp_flee(s):
    for p in predators:
        if isinstance(p, Octopus) and p.state in ("hunt", "flee"):
            off = s.pos - p.pos
            if off.length_squared() < 110 * 110:
                s.pos += unit(off) * 1.6


GLOW_SPRITES = []


def draw_krill_glow(surface):
    """Krill are bioluminescent: they light up at night and during a plankton bloom."""
    glow = clamp(eco.night + eco.bloom * 0.9)
    if glow < 0.05:
        return
    if not GLOW_SPRITES:
        for level in range(1, 5):
            spr = pygame.Surface((28, 28))
            for r in range(14, 0, -1):
                v = int(level * 11 * (1 - r / 14) ** 1.6)
                pygame.draw.circle(spr, (v // 3, v, int(v * 0.8)), (14, 14), r)
            GLOW_SPRITES.append(spr)
    spr = GLOW_SPRITES[min(3, int(glow * 3.99))]
    for k in krills:
        surface.blit(spr, (int(k.pos.x) - 14, int(k.pos.y) - 14), special_flags=pygame.BLEND_RGB_ADD)


night_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)


def draw_daylight(surface):
    alpha = int(eco.night * 105)
    if alpha > 0:
        night_surf.fill((6, 12, 48, alpha))
        surface.blit(night_surf, (0, 0))
    dusk = clamp(1.0 - abs(eco.daylight - 0.42) / 0.2)
    if dusk > 0.03:
        night_surf.fill((255, 120, 60, int(40 * dusk)))
        surface.blit(night_surf, (0, 0))
    murk = clamp((60 - eco.water) / 60)  # dirty water turns murky green
    if murk > 0.02:
        night_surf.fill((70, 100, 40, int(95 * murk)))
        surface.blit(night_surf, (0, 0))


def draw_fx(surface):
    for f in fx[:]:
        f.update()
        if f.life <= 0:
            fx.remove(f)
        else:
            f.draw(surface)
    for ink in inks[:]:
        ink.update()
        if ink.age >= ink.life:
            inks.remove(ink)
        else:
            ink.draw(surface)
    for r in ripples[:]:
        r[1] += 4.0
        r[2] -= 1
        if r[2] <= 0:
            ripples.remove(r)
            continue
        col = mix((20, 50, 100), (220, 240, 255), r[2] / 50.0)
        pygame.draw.circle(surface, col, (int(r[0].x), int(r[0].y)), int(r[1]), 2)


_hud_font = None
_day_strip = None


def hud_font():
    global _hud_font
    if _hud_font is None:
        _hud_font = pygame.font.SysFont("Arial", 13, bold=True)
    return _hud_font


HUD_DIM = (150, 175, 205)


def draw_bar(panel, label, x, y, value, color, width=150):
    panel.blit(hud_font().render(label, True, HUD_DIM), (x, y - 5))
    pygame.draw.rect(panel, (40, 55, 80), (x + 46, y, width, 6), border_radius=3)
    pygame.draw.rect(panel, color, (x + 46, y, int(width * clamp(value)), 6), border_radius=3)


def make_panel(w, h):
    panel = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(panel, (6, 18, 38, 195), (0, 0, w, h), border_radius=10)
    pygame.draw.rect(panel, (130, 180, 230, 110), (0, 0, w, h), 1, border_radius=10)
    return panel


def draw_hud(surface):
    global _day_strip
    if not eco.show_hud:
        return
    font = hud_font()
    if _day_strip is None:
        _day_strip = pygame.Surface((220, 6))
        for x in range(220):
            dl = 0.5 + 0.5 * math.sin(math.tau * (x / 220 - 0.25))
            pygame.draw.line(_day_strip, mix((24, 32, 80), (255, 215, 120), dl), (x, 0), (x, 5))
    panel = make_panel(250, 168)
    panel.blit(font.render("TANK MOOD", True, HUD_DIM), (12, 8))
    panel.blit(font.render(eco.tank_mood, True, MOOD_COLORS.get(eco.tank_mood, (230, 230, 230))), (92, 8))
    panel.blit(_day_strip, (12, 32))
    mx = 12 + int(eco.clock * 220)
    pygame.draw.circle(panel, (255, 255, 255) if eco.daylight > 0.3 else (190, 200, 255), (mx, 35), 5)
    pygame.draw.circle(panel, (30, 50, 90), (mx, 35), 5, 1)
    if eco.night > 0.5:
        phase = "NIGHT"
    elif eco.daylight < 0.55 and eco.clock < 0.5:
        phase = "DAWN"
    elif eco.daylight < 0.55:
        phase = "DUSK"
    else:
        phase = "DAY"
    if not eco.cycle_on:
        phase += " (paused)"
    if eco.full_moon and eco.night > 0.3:
        phase += "  - FULL MOON"
    panel.blit(font.render(phase, True, HUD_DIM), (12, 44))
    panel.blit(font.render(f"Day {eco.day}", True, (225, 235, 245)), (200, 44))
    draw_bar(panel, "FEAR", 12, 70, max(eco.fear, eco.avg_fear), mix((255, 210, 90), (255, 70, 70), max(eco.fear, eco.avg_fear)))
    draw_bar(panel, "WATER", 12, 88, eco.water / 100, mix((255, 90, 70), (90, 220, 170), eco.water / 100))
    panel.blit(font.render(f"Prey {len(fishes)}/{tank_capacity()}   Hunters {len(predators)}   Caught {eco.kills}   Born {eco.births}", True,
                           (225, 235, 245)), (12, 102))
    tool = DECOR_TOOLS[eco.decor_idx]
    panel.blit(font.render(f"Feed: {FEEDS[eco.feed_idx]}" + (f"   Build: {tool}" if tool != "OFF" else ""), True,
                           (200, 225, 255)), (12, 120))
    line = eco.event if eco.event else "H hud  J journal  P photo  W water"
    panel.blit(font.render(line, True, (255, 230, 150) if eco.event else HUD_DIM), (12, 138))
    surface.blit(panel, (12, 12))


def draw_card(surface):
    f = eco.selected
    if f is None or not eco.show_hud:
        return
    font = hud_font()
    panel = make_panel(250, 156)
    panel.blit(font.render(f"{f.name} the {nice_name(f)}", True, (255, 240, 150)), (12, 8))
    if isinstance(f, Predator):
        panel.blit(font.render(f"{f.mood.upper()}  -  hunter  -  {f.kills} caught", True, HUD_DIM), (12, 26))
        draw_bar(panel, "HUNGER", 12, 52, f.hunger / 100, mix((120, 220, 150), (255, 90, 70), f.hunger / 100))
        draw_bar(panel, "ALERT", 12, 70, clamp(f.flash), mix((255, 210, 90), (255, 70, 70), clamp(f.flash)))
        draw_bar(panel, "ANNOY", 12, 88, clamp(f.annoyance / 900), (230, 150, 90))
        draw_bar(panel, "SPEED", 12, 106, clamp(f.vel.length() / max(f.strike_speed, 1)), (120, 180, 255))
        panel.blit(font.render("Z: follow cam   click empty water: drop", True, HUD_DIM), (12, 138))
        surface.blit(panel, (12, 188))
        return
    sex = {"M": "male", "F": "female"}.get(getattr(f, "sex", ""), "")
    panel.blit(font.render(f"{f.mood.upper()}  -  {f.life_stage()} {sex}" + ("  -  SICK" if f.sick else ""), True, HUD_DIM), (12, 26))
    draw_bar(panel, "HUNGER", 12, 52, f.hunger / 100, mix((120, 220, 150), (255, 90, 70), f.hunger / 100))
    draw_bar(panel, "FEAR", 12, 70, f.fear, mix((255, 210, 90), (255, 70, 70), f.fear))
    draw_bar(panel, "STRESS", 12, 88, f.stress / 100, (230, 150, 90))
    draw_bar(panel, "BRAVE", 12, 106, f.bravery, (120, 180, 255))
    draw_bar(panel, "AGE", 12, 124, clamp(f.life_frac()), mix((150, 220, 255), (200, 200, 205), clamp(f.life_frac())))
    note = ""
    if f.partner is not None and f.partner.alive:
        note = f"mate: {f.partner.name}"
    if f.guard_t > 0:
        note = (note + "  " if note else "") + "guarding"
    panel.blit(font.render(note or "Z: follow cam   click empty water: drop", True, HUD_DIM), (12, 138))
    surface.blit(panel, (12, 188))


def draw_journal(surface):
    if not eco.show_journal:
        return
    font = hud_font()
    entries = journal[-10:]
    panel = make_panel(380, 30 + 17 * max(1, len(entries)))
    panel.blit(font.render("JOURNAL", True, (255, 240, 150)), (12, 7))
    for i, (stamp, text) in enumerate(entries):
        line = f"{stamp}  {text}"
        panel.blit(font.render(line[:56], True, (210, 225, 240) if i == len(entries) - 1 else HUD_DIM), (12, 28 + 17 * i))
    surface.blit(panel, (SCREEN_WIDTH - 392, 56))


def draw_ui(surface):
    draw_hud(surface)
    draw_card(surface)
    draw_journal(surface)


# ---- places to hide, and the cleaner-shrimp stations ----
cave_spots, thicket_spots = [], []
PLANT_ORDER = lambda p: (p.height < 70, p.pos_x)


def build_cover():
    """Cover spots: anemone tentacles for clownfish, rock faces for everyone else."""
    anemone_spots.clear()
    rock_spots.clear()
    cave_spots.clear()
    thicket_spots.clear()
    for p in plants:
        if p.species == "Anemone":
            anemone_spots.append(pygame.Vector2(p.pos_x, ground_y(p.pos_x) - 38))
    tall = [p for p in plants if p.height >= 80 and not p.hang]
    for p in tall:   # a thick stand of kelp or fans is a refuge for the small and shy
        if sum(1 for q in tall if abs(q.pos_x - p.pos_x) < 90) >= 5 and not any(abs(t.x - p.pos_x) < 110 for t in thicket_spots):
            thicket_spots.append(pygame.Vector2(p.pos_x, ground_y(p.pos_x) - 0.4 * p.height))
    for r in rocks:
        if isinstance(r, Coral) or r.z < 0.7:
            continue
        sink = int(35 * r.z) if r.y_offset >= 0 else 0
        bottom = r.base_y + r.y_offset + sink
        rock_spots.append((pygame.Vector2(r.pos_x, bottom - r.image.get_height() * 0.45), r.z))
        if r.kind in ("CAVE", "POT"):
            cave_spots.append(pygame.Vector2(r.pos_x, bottom - r.image.get_height() * 0.3))


def find_cover(f):
    best, best_d = None, 520
    if f.family == "clown" or f.growth < 0.7:
        for s in (anemone_spots if f.family == "clown" else thicket_spots):
            d = f.pos.distance_to(s)
            if d < best_d:
                best, best_d = s, d
    for s, rz in rock_spots:
        if f.z < rz and (rz >= 0.95 or f.z <= 0.9):
            d = f.pos.distance_to(s) * (1.3 if f.family == "clown" else 1.0)
            if d < best_d:
                best, best_d = s, d
    return best


class CleaningStation:
    """A cleaner shrimp perched on a rock. Stressed fish queue up here to be tidied."""

    def __init__(self, rock):
        self.z = rock.z
        sink = int(35 * rock.z) if rock.y_offset >= 0 else 0
        bottom = rock.base_y + rock.y_offset + sink
        self.pos = pygame.Vector2(rock.pos_x + random.randint(-8, 8), bottom - rock.image.get_height() * 0.9)
        self.hover = self.pos + pygame.Vector2(0, -36)
        self.occupied = 0
        self.anim = random.uniform(0, 6)

    def draw(self, surface):
        self.anim += 0.08 + 0.1 * (self.occupied > 0)
        x, y = int(self.pos.x), int(self.pos.y)
        wave = math.sin(self.anim * 2) * (3 + 3 * self.occupied)
        pygame.draw.aaline(surface, (255, 255, 255), (x + 3, y - 3), (x + 12, y - 12 + wave))
        pygame.draw.aaline(surface, (255, 255, 255), (x + 3, y - 3), (x + 9, y - 14 - wave * 0.5))
        pygame.draw.ellipse(surface, (215, 50, 40), (x - 6, y - 5, 12, 6))
        pygame.draw.line(surface, (255, 245, 235), (x - 5, y - 3), (x + 4, y - 3), 1)
        pygame.draw.circle(surface, (215, 50, 40), (x - 7, y - 3), 2)
        if self.occupied and random.random() < 0.08:
            burst(self.hover + (random.uniform(-14, 14), random.uniform(-6, 10)), (255, 240, 160), 2, 0.6, 30, 1, -0.01)


def draw_stations(surface, front):
    for st in stations:
        if (st.z >= 0.95) == front:
            st.draw(surface)


# ---- the social life of the reef fish ----
def init_traits(f):
    f.family = (f.family_name if getattr(f, "family_name", None)
                else "clown" if isinstance(f, ClownFish) else "tang" if isinstance(f, YellowTang)
                else "trev" if isinstance(f, BlueTrevally) else "idol")
    f.bravery = random.uniform(0.15, 1.0)
    f.curious = random.uniform(0.1, 1.0)
    if isinstance(f, SpottedPuffer):
        f.bravery = max(f.bravery, 0.5)
    f.social = {"clown": 0.8, "tang": 1.0, "trev": 0.7, "idol": 0.15, "butterfly": 0.3, "anthias": 1.0,
                "puffer": 0.1}[f.family] * random.uniform(0.7, 1.2)
    f.base_max = f.max_speed
    f.fear = 0.0
    f.stress = 0.0
    f.sleepy = 0.0
    f.hidden = False
    f.settled = False
    f.refuge = None
    f.refuge_covered = False
    f.safe = 0
    f.refuge_cd = 0
    f.mobbing = False
    f.cleaning = 0
    f.clean_cd = random.randint(0, 600)
    f.station = None
    f.emote_cd = random.randint(0, 120)
    f.interest = 0
    f.mood = "calm"
    f.name = random.choice(FISH_NAMES)
    f.growth = 1.0
    f.adult_z = f.z
    f.sick = False
    f.sick_t = 0
    f.spots = []
    f.nesting = 0
    f.breed_cd = random.randint(600, 2400)
    f.age = random.randint(int(GROW_FRAMES * 1.2), int(LIFESPAN * 0.7))
    f.lifespan = LIFESPAN * random.uniform(0.8, 1.2)
    if isinstance(f, LyretailAnthias):
        f.sex = "M" if f.male else "F"
    elif f.family == "clown":
        f.sex = "F" if random.random() < 0.3 else "M"   # clownfish are born male; the dominant one becomes the female
    else:
        f.sex = random.choice("MF")
    if f.sex == "M":
        f.bravery = min(1.0, f.bravery + 0.12)           # males are bolder and do the defending
    else:
        f.bravery = max(0.1, f.bravery - 0.08)
    f.partner = None
    f.bond_t = 0
    f.courting = 0
    f.site = None
    f.widow_t = 0
    f.guard_pos = None
    f.guard_t = 0
    f.parents = ()
    f.nest = None
    f.nest_t = 0
    f.hunting = 0
    f.hunt_target = None
    f.hunt_cd = random.randint(0, 400)


FISH_NAMES = ["Bubbles", "Pip", "Coral", "Finn", "Marlo", "Sunny", "Tango", "Ziggy", "Pearl", "Rusty", "Skye", "Mochi",
              "Biscuit", "Pebble", "Kiwi", "Dot", "Comet", "Olive", "Waffles", "Nimbus", "Poppy", "Gizmo", "Lemon", "Ripple"]


PAIRING = ("clown", "butterfly", "idol", "puffer")   # these species pair for life; the others only pair up to spawn


def pick_site(m):
    """Where a pair will lay: the foot of an anemone for clownfish, a quiet patch of sand for everyone else."""
    if m.family == "clown" and anemone_spots:
        return pygame.Vector2(min(anemone_spots, key=lambda sp: m.pos.distance_squared_to(sp)))
    x = clamp(m.pos.x, 110, SCREEN_WIDTH - 110)
    return pygame.Vector2(x, ground_y(x) - 38)


def find_mate(f, need_ready):
    best, bd = None, 330 * 330
    for o in fishes:
        sex = getattr(o, "sex", None)
        if (o is f or sex is None or sex == f.sex or type(o) is not type(f) or o.partner is not None
                or o.growth < 1.0 or o.age < GROW_FRAMES * 1.3 or not o.alive):
            continue
        if need_ready and (o.breed_cd > 0 or o.hunger > 50 or o.guard_t > 0):
            continue
        d = o.pos.distance_squared_to(f.pos)
        if d < bd:
            best, bd = o, d
    return best


def bond(a, b):
    a.partner, b.partner = b, a
    for x in (a, b):
        x.bond_t, x.courting, x.site, x.nesting = 0, 0, None, 0
    if a.family in PAIRING:
        notify(f"{a.name} and {b.name} paired up", log=False)


def unbond(f):
    p = f.partner
    for x in (f, p):
        if x is not None:
            x.partner, x.courting, x.site, x.nesting, x.bond_t = None, 0, None, 0, 0


def release_refuge(f):
    f.refuge = None
    f.settled = False
    f.hidden = False
    f.refuge_cd = 240
    f.safe = 0


def prey_social(f):
    """Everything a reef fish does besides eating: scare, hide, sleep, school, wonder, get cleaned."""
    if not f.alive:
        return
    if not hasattr(f, "family"):
        init_traits(f)
    pos = f.pos
    f.emote_cd = max(0, f.emote_cd - 1)
    f.refuge_cd = max(0, f.refuge_cd - 1)
    f.clean_cd = max(0, f.clean_cd - 1)
    f.mobbing = False

    # ---- what frightens me? ----
    threat, away = 0.0, pygame.Vector2()
    for p in predators:
        if not p.hunts_fish:
            continue
        s = p.scare_level(f)
        if s > 0.0:
            off = pos - p.pos
            if off.length_squared() > 0:
                away += off.normalize() * s
            threat = max(threat, s)
    if shark_school.active and pos.y < WATER_TOP + 240:  # sharks pass high up: fish near the surface duck low
        threat = max(threat, 0.2)
        away += pygame.Vector2(0, 0.6)
    for ink in inks:
        if pos.distance_squared_to(ink.pos) < ink.radius ** 2:
            threat = max(threat, 0.3)
    brave_mod = 1.2 - 0.6 * f.bravery
    target = max(threat, eco.fear * 0.8) * brave_mod

    mt = mouse_track
    mouse_d = pos.distance_to(mt["pos"]) if mt["inside"] else 1e9
    if mt["speed"] > 16 and mouse_d < 150:  # a hand slapping at the glass
        target = max(target, 0.45 * (1.15 - f.bravery))

    # ---- who is around me? ----
    mates, centroid = 0, pygame.Vector2()
    avg_vel, sep, panic = pygame.Vector2(), pygame.Vector2(), pygame.Vector2()
    panic_n, bold = 0, 0
    for o in fishes:
        if o is f or not hasattr(o, "family"):
            continue
        off = pos - o.pos
        d2 = off.length_squared()
        if d2 > 170 * 170:
            continue
        if o.fear > 0.55 and not o.hidden and d2 < 150 * 150:  # alarm spreads through the school
            panic += o.pos
            panic_n += 1
            target = max(target, o.fear * 0.7 * f.social * brave_mod)
        if o.mobbing:
            bold += 1
        if o.hunting and d2 > 0 and d2 < 160 * 160 and (f.family in ("anthias", "clown") or f.growth < 0.7):
            target = max(target, 0.7 * brave_mod)        # a hunting trevally is a predator too
            away += off.normalize() * 0.9
        if o.family == f.family:
            mates += 1
            centroid += o.pos
            avg_vel += o.vel
            if 0 < d2 < 40 * 40:
                sep += off.normalize()
    if away.length_squared() == 0 and panic_n:
        away = pos - panic / panic_n

    # ---- fear rises fast and fades slowly ----
    if target > f.fear:
        f.fear += (target - f.fear) * 0.35
    else:
        f.fear = max(0.0, f.fear - (0.004 if f.hidden else 0.012))

    # ---- growing up, and getting sick ----
    f.age += 1
    if f.growth < 1.0:
        f.growth = min(1.0, f.age / GROW_FRAMES)
        f.z = f.adult_z * (0.3 + 0.7 * f.growth)   # a fry is tiny and grows to full size with age
    elif f.age > f.lifespan and random.random() < 1 / 2400:
        f.alive = False
        notify(f"{f.name} the {nice_name(f)} died of old age")
        return
    if f.sick:
        f.sick_t += 1
        target = max(target, 0.0)
        f.stress = max(f.stress, 60.0)
        if eco.water > 75:
            f.sick_t -= 2  # clean water lets a fish recover on its own
        if f.sick_t <= 0:
            f.sick = False
            notify(f"{f.name} the {nice_name(f)} recovered", log=False)
        elif f.sick_t > 3600:
            f.alive = False
            notify(f"{f.name} the {nice_name(f)} died of the sickness")
            return

    # ---- sleep: the reef fish bed down at night (but not during a moon spawn) ----
    sleep_goal = eco.night if f.fear < 0.3 and eco.event != "MOON SPAWNING" else 0.0
    f.sleepy += (sleep_goal - f.sleepy) * 0.01

    # ---- find a refuge when scared or sleepy ----
    if (f.fear > 0.5 or f.sleepy > 0.55) and f.refuge is None and f.refuge_cd <= 0 and f.cleaning <= 0:
        spot = find_cover(f)
        if spot is not None:
            f.refuge, f.refuge_covered = spot, True
        elif f.sleepy > 0.55 and f.fear < 0.3:
            f.refuge, f.refuge_covered = pygame.Vector2(pos.x, ground_y(pos.x) - 48 * f.z - 14), False
        else:
            f.refuge_cd = 90  # nowhere to hide: keep running
    if f.refuge is not None:
        to = f.refuge - pos
        if not f.settled:
            if to.length() < 24:
                f.settled = True
                f.safe = 0
            else:
                f.apply_force(unit(to) * (0.5 + 0.5 * f.fear))
        if f.settled:
            f.hidden = f.refuge_covered
            f.apply_force(to * 0.04)
            f.vel *= 0.82
            if threat < 0.05 and f.fear < 0.3 and f.sleepy < 0.4:
                f.safe += 1
            else:
                f.safe = 0
            if f.safe > 150 or (f.hunger > 75 and threat < 0.5 and f.sleepy < 0.5):  # starving fish take risks
                release_refuge(f)
                f.refuge_cd = 600 if f.hunger > 75 else 240

    # ---- cleaning station ----
    if f.cleaning > 0 and f.fear > 0.5:
        f.cleaning = 1
    if f.cleaning > 0:
        f.cleaning -= 1
        f.apply_force((f.station.hover - pos) * 0.03)
        f.vel *= 0.85
        f.angle = 30.0
        f.stress = max(0.0, f.stress - 0.5)
        if f.cleaning == 0:
            f.station.occupied = max(0, f.station.occupied - 1)
            f.station = None
            f.clean_cd = 1500
            if f.sick:
                f.sick, f.sick_t = False, 0
                notify(f"The cleaner shrimp cured {f.name}!")
    elif (stations and f.stress > 55 and f.clean_cd <= 0 and f.fear < 0.25 and f.refuge is None
          and f.sleepy < 0.4):
        if f.station is None:
            free = [s for s in stations if s.occupied < 2 and pos.distance_to(s.pos) < 700]
            if free:
                f.station = min(free, key=lambda s: pos.distance_squared_to(s.pos))
            else:
                f.clean_cd = 300
        if f.station is not None:
            to = f.station.hover - pos
            if to.length() < 28:
                f.cleaning = 260
                f.station.occupied += 1
                add_emote(f, "*")
            else:
                f.apply_force(unit(to) * 0.35)
    else:
        f.station = None

    # ---- mates, courtship and spawning ----
    ready = (f.growth >= 1.0 and f.age > GROW_FRAMES * 1.5 and f.life_frac() < 0.85 and not f.sick and f.hunger < 40
             and f.fear < 0.2 and f.sleepy < 0.3 and f.refuge is None and f.cleaning <= 0 and f.breed_cd <= 0
             and f.guard_t <= 0 and eco.water > 60)
    f.breed_cd = max(0, f.breed_cd - 1)
    mate = f.partner
    if mate is not None and not mate.alive:           # a mate was lost
        f.partner, f.courting, f.site, f.nesting, f.bond_t = None, 0, None, 0, 0
        if f.family in PAIRING:
            f.stress = min(100.0, f.stress + 25)
            add_emote(f, "?")
            if f.family == "clown" and f.sex == "M" and mate.sex == "F":
                f.widow_t = 1800                       # the male may take her place and change sex
        mate = None
    if mate is None and (eco.t + f.id) % 40 == 0 and f.growth >= 1.0:
        if f.family in PAIRING and f.age > GROW_FRAMES * 1.3:
            other = find_mate(f, False)
            if other is not None:
                bond(f, other)
                mate = other
        elif ready:
            other = find_mate(f, True)
            if other is not None:
                bond(f, other)
                mate = other
    if f.widow_t > 0:
        f.widow_t -= 1
        if (f.widow_t == 0 and f.partner is None and f.sex == "M" and f.family == "clown"
                and not any(getattr(o, "sex", None) == "F" and type(o) is type(f) and o.alive for o in fishes)):
            f.sex = "F"
            notify(f"{f.name} changed sex and became the new female")
            burst(f.pos, (255, 190, 220), 12, 1.6, 50, 2, -0.01)
    if mate is not None:
        f.bond_t += 1
        off = mate.pos - pos
        dl = off.length()
        if f.family not in PAIRING and f.bond_t > 2400:
            unbond(f)
        else:
            if dl > 80:
                f.apply_force(unit(off) * min(0.12, 0.0016 * (dl - 80)))
            both_ready = ready and mate.breed_cd <= 0 and mate.hunger < 50 and mate.guard_t <= 0
            if both_ready and f.fear < 0.3:
                m = f if f.sex == "M" else mate
                if f.sex == "M":
                    f.courting += 1
                if m.courting < 260:                    # the male displays; the female plays coy
                    if f.sex == "M":
                        if dl < 170:
                            f.apply_force(unit(pygame.Vector2(-off.y, off.x)) * math.sin(eco.t * 0.18 + f.id) * 0.34)
                            f.apply_force(unit(off) * (0.07 if dl > 55 else -0.04))
                        if random.random() < 0.012:
                            add_emote(f, "<3")
                    elif dl < 60:
                        f.apply_force(unit(-off) * 0.04)
                else:                                   # then they swim to the nest site together
                    if f.sex == "M" and m.site is None:
                        m.site = pick_site(m)
                    if m.site is not None:
                        to = m.site - pos
                        if to.length() > 40:
                            f.apply_force(unit(to) * (0.16 if f.sex == "M" else 0.12))
                        else:
                            f.vel *= 0.9
                        if f.sex == "M":
                            if to.length() < 60 and dl < 100:
                                f.nesting += 1
                            else:
                                f.nesting = max(0, f.nesting - 1)
                    if f.sex == "M" and f.courting > 2600:   # no luck: give up for a while
                        f.breed_cd = mate.breed_cd = 1500
                        if f.family in PAIRING:
                            f.courting, f.site, f.nesting = 0, None, 0
                        else:
                            unbond(f)
            else:
                f.nesting = max(0, f.nesting - 1)
    else:
        f.nesting = 0

    # ---- parents defend the nest, the eggs and the fry ----
    if f.guard_t > 0:
        f.guard_t -= 1
        gp = f.guard_pos
        if f.fear < (0.65 if f.sex == "M" else 0.45) and gp is not None:
            off = gp - pos
            if off.length() > (70 if f.sex == "M" else 120):
                f.apply_force(unit(off) * 0.1)
            if off.length() < 170:
                for o in fishes:
                    if o is f or not hasattr(o, "family") or o.partner is f or f in o.parents:
                        continue
                    if o.pos.distance_squared_to(gp) < 100 * 100:
                        f.apply_force(unit(o.pos - pos) * (0.7 if f.sex == "M" else 0.45))
                        push = o.pos - gp
                        if push.length_squared() > 0:
                            o.apply_force(push.normalize() * 0.28)
                        add_emote(f, "!")
                        break
        if f.guard_t == 0:
            f.guard_pos = None
    if f.nest is not None:                            # fry stay close to the nest until they have grown
        if f.nest_t > 0 and f.fear < 0.5:
            f.nest_t -= 1
            off = f.nest - pos
            if off.length() > 90:
                f.apply_force(unit(off) * 0.08)
        else:
            f.nest = None

    # ---- the trevally is a hunter too: it picks off small fish and fry ----
    if f.family == "trev":
        f.hunt_cd = max(0, f.hunt_cd - 1)
        t = f.hunt_target
        if f.hunting > 0:
            f.hunting -= 1
            if t is None or not t.alive or t.hidden or f.fear > 0.5 or f.hunting <= 0:
                f.hunting, f.hunt_target, f.hunt_cd = 0, None, 420
            else:
                f.apply_force(unit(t.pos + t.vel * 5 - pos) * 1.1)
                if pos.distance_to(t.pos) < 24 + 12 * f.z:
                    eat_fish(f, t, 0.35)
                    f.hunger = max(0.0, f.hunger - 60)
                    f.hunting, f.hunt_target, f.hunt_cd = 0, None, 1200
        elif (f.hunt_cd <= 0 and f.growth >= 1.0 and not f.sick and f.fear < 0.3 and f.sleepy < 0.3 and f.refuge is None
              and f.guard_t <= 0 and f.hunger > (80 if len(fishes) < 0.45 * tank_capacity() else 55)):
            best, bd = None, 340 * 340
            for o in fishes:
                if o is f or not hasattr(o, "family") or o.hidden or o.family == "trev":
                    continue
                if not (o.family in ("anthias", "clown") or o.growth < 0.7):
                    continue
                d2 = o.pos.distance_squared_to(pos)
                if d2 < bd:
                    best, bd = o, d2
            if best is not None:
                f.hunting, f.hunt_target = 300, best
                add_emote(f, "!")
            else:
                f.hunt_cd = 120

    # ---- mobbing: brave fish gang up on a lurking hunter ----
    if f.refuge is None and f.fear < 0.5 and f.sleepy < 0.3 and f.family in ("clown", "tang"):
        ready = f.bravery > 0.75 or (bold >= 2 and f.bravery > 0.5)
        if ready:
            for p in predators:
                if p.mobbable and (p.state in ("digest", "recover") or (p.state == "cruise" and p.hunger < 35)):
                    to = p.pos - pos
                    d = to.length()
                    if d < 330:
                        f.mobbing = True
                        if d > 120:
                            f.apply_force(unit(to) * 0.22)
                        else:
                            side = 1 if f.id % 2 else -1
                            f.apply_force(pygame.Vector2(-to.y, to.x) * (side / max(d, 1.0)) * 0.25)
                            if d < 85:
                                f.apply_force(unit(-to) * 0.2)
                        if random.random() < 0.004:
                            add_emote(f, "!")
                        break

    # ---- curiosity: drift over to a still cursor ----
    if (mt["inside"] and mt["still"] > 70 and f.curious > 0.35 and f.fear < 0.2 and f.sleepy < 0.4
            and f.hunger < 60 and f.refuge is None and f.cleaning <= 0 and not f.mobbing and mouse_d < 450):
        if mouse_d > 80:
            f.apply_force(unit(mt["pos"] - pos) * 0.07 * f.curious)
        else:
            f.vel *= 0.9
        f.interest = 20
        if mouse_d < 200:
            add_emote(f, "?")

    # ---- run! ----
    if f.fear > 0.12 and f.refuge is None and not f.mobbing and away.length_squared() > 0:
        f.apply_force(away.normalize() * (0.25 + 0.9 * f.fear))
        if random.random() < 0.08:  # zig-zag so a fleeing school looks frantic
            f.apply_force(pygame.Vector2(random.uniform(-1, 1), random.uniform(-1, 1)) * f.fear)
    if f.fear > 0.5 and not f.settled:
        add_emote(f, "!")

    # ---- schooling: tighter when scared ----
    school = f.social * (1.0 + f.fear * 2.5)
    if mates:
        f.apply_force((centroid / mates - pos) * 0.0008 * school)
        f.apply_force((avg_vel / mates - f.vel) * 0.02 * school)
    f.apply_force(sep * 0.25)

    # ---- tank walls, current ----
    margin = 70
    if pos.x < margin:
        f.apply_force(pygame.Vector2((margin - pos.x) * 0.004, 0))
    elif pos.x > SCREEN_WIDTH - margin:
        f.apply_force(pygame.Vector2((SCREEN_WIDTH - margin - pos.x) * 0.004, 0))
    if pos.y < WATER_TOP + 30:
        f.apply_force(pygame.Vector2(0, (WATER_TOP + 30 - pos.y) * 0.004))
    f.apply_force(pygame.Vector2(eco.current * (1.2 - 0.3 * f.z), 0))

    # ---- speed, stress, mood ----
    f.hunger = max(0.0, f.hunger - 0.09 * clamp(f.sleepy))  # a sleeping fish burns almost nothing
    mult = (1.0 + 0.9 * f.fear) * (1.0 - 0.7 * clamp(f.sleepy))
    if f.cleaning > 0 or f.settled:
        mult = min(mult, 0.45)
    if f.sick:
        mult *= 0.75
    if f.hunting:
        mult *= 1.25
    f.max_speed = f.base_max * mult
    if eco.water < 50:
        f.stress = min(100.0, f.stress + 0.04 * (50 - eco.water) / 50)
    if f.fear > 0.3:
        f.stress = min(100.0, f.stress + 0.18)
    elif f.hunger > 85:
        f.stress = min(100.0, f.stress + 0.05)
    else:
        f.stress = max(0.0, f.stress - 0.02)
    if f.settled and f.sleepy > 0.5:
        f.mood = "sleeping"
        if random.random() < 0.006:
            add_emote(f, "z", 90)
    elif f.settled and f.hidden:
        f.mood = "hiding"
    elif f.fear > 0.45:
        f.mood = "scared"
    elif f.cleaning > 0:
        f.mood = "cleaning"
    elif f.hunting:
        f.mood = "hunting"
    elif f.guard_t > 0 and f.fear < 0.45:
        f.mood = "guarding"
    elif f.partner is not None and f.courting > 0 and f.nesting == 0 and f.courting < 260 and f.sex == "M":
        f.mood = "courting"
    elif f.mobbing:
        f.mood = "bold"
    elif f.interest > 0:
        f.mood = "curious"
        f.interest -= 1
    elif f.hunger > 65:
        f.mood = "hungry"
    else:
        f.mood = "calm"


# ---- hunters ----
class Scrap(FoodPellet):
    """Bits left over from a kill. They sink slowly and any fish will take them."""

    def __init__(self, x, y):
        super().__init__(x, y)
        self.vel = pygame.Vector2(random.uniform(-0.2, 0.2), random.uniform(0.35, 0.7))

    def draw(self, surface):
        pygame.draw.rect(surface, (225, 150, 150), (int(self.pos.x), int(self.pos.y), 3, 3))


class Predator(Fish):
    """Base class for the hunters. They ignore food pellets and live off the reef fish."""
    label = "Predator"
    hunts_fish = True
    mobbable = False

    def __init__(self, x, y, z):
        super().__init__(x, y)
        self.z = z
        self.z_speed = 0.0
        self.vel = pygame.Vector2(random.choice([-1, 1]), 0) * 0.8
        self.state = "cruise"
        self.timer = 0
        self.cooldown = random.randint(200, 600)
        self.target = None
        self.hunger = random.uniform(10, 40)
        self.annoyance = 0.0
        self.flash = 0.0
        self.mouth = 0.0
        self.anim = random.randint(0, 600)
        self.beat = random.uniform(0, 6)
        self.angle = 0.0
        self.kills = 0
        self.lifetime = None
        self.waypoint = None
        self.way_timer = 0
        self.desired = pygame.Vector2()
        self.accel = 0.04
        self.cruise_speed = 1.2
        self.strike_speed = 12.0
        self.strike_range = 185
        self.strike_dir = pygame.Vector2(1, 0)
        self.name = random.choice(FISH_NAMES)
        self.growth = 1.0
        self.sick = False

    @property
    def mood(self):
        return {"cruise": "prowling", "stalk": "stalking", "strike": "attacking", "digest": "digesting",
                "recover": "recovering", "flee": "fleeing", "leave": "leaving"}.get(self.state, self.state)

    def hunger_rate(self):
        rate = 0.03 * (1.0 + 0.9 * eco.night)  # hunters hunt harder after dark
        if len(fishes) < 0.45 * tank_capacity():
            rate *= 0.3  # a thin reef gets some mercy
        return rate

    def scare_level(self, f):
        r, s = {"stalk": (190, 0.85), "strike": (300, 1.0), "cruise": (130, 0.35),
                "flee": (90, 0.2), "leave": (90, 0.2)}.get(self.state, (80, 0.12))
        d = self.pos.distance_to(f.pos)
        return s * (1.0 - d / r) ** 0.6 if d < r else 0.0

    def startle(self, pos):
        if self.state == "stalk" and self.pos.distance_to(pos) < 380:
            self.state, self.cooldown, self.target = "cruise", 360, None

    def wander(self, speed):
        self.way_timer -= 1
        if self.waypoint is None or self.way_timer <= 0 or self.pos.distance_squared_to(self.waypoint) < 1600:
            self.waypoint = pygame.Vector2(random.randint(90, SCREEN_WIDTH - 90),
                                           random.randint(WATER_TOP + 70, int(SCREEN_HEIGHT - SAND_HEIGHT - 160)))
            self.way_timer = random.randint(300, 600)
        self.desired = unit(self.waypoint - self.pos) * speed

    def pick_target(self, origin, max_dist):
        """Choose the easiest meal: close, alone, sleepy or stressed. A school is hard to single out."""
        best, best_score = None, 1e9
        for f in fishes:
            if not f.alive or getattr(f, "hidden", False) or abs(f.z - self.z) > 0.6 or getattr(f, "puff", 0.0) > 0.7:
                continue
            d = origin.distance_to(f.pos)
            if d > max_dist:
                continue
            score = d - 120 * getattr(f, "sleepy", 0.0) - 0.7 * getattr(f, "stress", 0.0)
            score += 28 * sum(1 for o in fishes if o is not f and o.pos.distance_squared_to(f.pos) < 100 * 100)
            if score < best_score:
                best, best_score = f, score
        return best

    def catch(self, point, radius):
        for f in fishes:
            if not f.alive or getattr(f, "hidden", False) or abs(f.z - self.z) > 0.6 or getattr(f, "puff", 0.0) > 0.7:
                continue
            r = radius * (1.0 - 0.35 * getattr(f, "fear", 0.0))
            if point.distance_squared_to(f.pos) < r * r and random.random() < 0.55:
                return f
        return None

    def kill(self, prey):
        burst(prey.pos, (210, 220, 235), 10, 2.6, 70, 2)
        eat_fish(self, prey, 0.5)

    def check_mobbing(self):
        """Enough brave fish nagging a resting hunter will drive it off."""
        if not self.mobbable:
            return
        self.annoyance = max(0.0, self.annoyance - 0.4)
        if self.state not in ("cruise", "digest", "recover"):
            return
        mobbers = sum(1 for f in fishes if getattr(f, "mobbing", False)
                      and f.pos.distance_squared_to(self.pos) < 220 * 220)
        if mobbers >= 3:
            self.annoyance += mobbers * 0.5
        if self.annoyance > 900:
            self.annoyance = 0.0
            self.state, self.timer, self.cooldown = "flee", 420, 700
            notify(f"The reef fish drove off the {self.label.lower()}!")

    def move(self):
        self.vel += (self.desired - self.vel) * self.accel
        cap = self.strike_speed if self.state == "strike" else self.max_speed
        if self.vel.length() > cap:
            self.vel.scale_to_length(cap)
        self.pos += self.vel
        if self.state != "leave":
            if self.pos.y < WATER_TOP + 40:
                self.vel.y += 0.05
            if self.pos.y > ground_y(self.pos.x) - 45:
                self.vel.y -= 0.05
            if self.pos.x < 30:
                self.vel.x += 0.06
            elif self.pos.x > SCREEN_WIDTH - 30:
                self.vel.x -= 0.06
        if self.vel.length() > 0.1:
            ta = max(-35, min(35, math.degrees(math.atan2(-self.vel.y, abs(self.vel.x)))))
            self.angle += (ta - self.angle) * 0.15


class Barracuda(Predator):
    """Open-water ambusher: lurks, stalks slowly, then blasts in. Goes after strays and sleepers."""
    label = "Barracuda"
    mobbable = True

    def __init__(self, x, y, visitor=False):
        super().__init__(x, y, random.uniform(0.62, 0.8))
        self.max_speed = 5.0
        self.cruise_speed = 1.3
        self.strike_speed = 13.0
        self.strike_range = 185
        self.visitor = visitor
        self.lifetime = random.randint(2800, 4200) if visitor else None

    def wants_prey(self):
        if self.hunger > 55:
            return True
        if self.hunger > 25:
            for f in fishes:
                if (getattr(f, "sleepy", 0) > 0.6 and not getattr(f, "hidden", False)
                        and f.pos.distance_squared_to(self.pos) < 240 * 240):
                    return True
        return False

    def update(self):
        self.anim += 1
        self.timer -= 1
        self.cooldown -= 1
        self.hunger = min(100.0, self.hunger + self.hunger_rate())
        arousal = {"strike": 1.0, "stalk": 0.65, "flee": 0.5}.get(self.state, 0.1)
        self.flash += (arousal - self.flash) * 0.06
        self.mouth += ((9.0 if self.state == "strike" else 0.0) - self.mouth) * 0.3
        self.beat += 0.1 + 0.045 * self.vel.length()
        if self.lifetime is not None:
            self.lifetime -= 1
            if self.lifetime <= 0 and self.state != "leave":
                self.state = "leave"
        self.check_mobbing()
        self.accel = 0.04
        getattr(self, "state_" + self.state)()
        self.move()
        if self.state == "leave" and (self.pos.x < -160 or self.pos.x > SCREEN_WIDTH + 160):
            self.alive = False

    def state_cruise(self):
        self.wander(self.cruise_speed)
        if self.cooldown <= 0 and self.wants_prey():
            self.target = self.pick_target(self.pos, 650)
            if self.target:
                self.state, self.timer = "stalk", 720
            else:
                self.cooldown = 90

    def state_stalk(self):
        t = self.target
        if t is None or not t.alive or getattr(t, "hidden", False) or self.timer <= 0:
            self.state, self.cooldown, self.target = "cruise", 240, None
            return
        to = t.pos - self.pos
        d = to.length()
        self.desired = unit(to) * (1.5 + 1.3 * clamp(1.0 - d / 380.0))
        if d < self.strike_range and random.random() < 0.15:
            lead = t.pos + t.vel * (d / self.strike_speed)
            self.strike_dir = unit(lead - self.pos)
            self.state, self.timer = "strike", 32

    def state_strike(self):
        self.accel = 0.45
        self.desired = self.strike_dir * self.strike_speed
        victim = self.catch(self.pos + self.strike_dir * 92 * self.z, 34)
        if victim:
            self.kill(victim)
            self.state, self.timer, self.target = "digest", random.randint(900, 1500), None
            self.hunger = max(0.0, self.hunger - 80)
        elif self.timer <= 0:
            self.state, self.timer, self.cooldown, self.target = "recover", 160, 300, None
            eco.scare(0.08)

    def state_recover(self):
        self.wander(self.cruise_speed * 0.5)
        if self.timer <= 0:
            self.state = "cruise"

    def state_digest(self):
        self.wander(self.cruise_speed * 0.6)
        if self.timer <= 0:
            self.state = "cruise"

    def state_flee(self):
        side = 1 if self.pos.x > SCREEN_WIDTH / 2 else -1
        self.desired = pygame.Vector2(side * 3.2, -0.3)
        self.accel = 0.06
        if self.timer <= 0:
            self.state, self.waypoint = "cruise", None

    def state_leave(self):
        side = 1 if self.pos.x > SCREEN_WIDTH / 2 else -1
        self.desired = pygame.Vector2(side * 2.8, 0)

    def draw(self, surface):
        self.draw_shadow(surface, 46)
        x, y = self.pos.x, self.pos.y
        facing = self.vel.x >= 0
        z = self.z * SS
        surf_w, surf_h = int(250 * z), int(110 * z)
        fish_surf = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        cx, cy = surf_w // 2, surf_h // 2
        top = self.get_depth_color(mix((58, 78, 96), (120, 140, 160), self.flash * 0.6))
        belly = self.get_depth_color((222, 230, 235))
        fin = self.get_depth_color((72, 74, 64))

        sway = math.sin(self.beat) * 10 * z
        tail = [(cx - 76 * z, cy), (cx - 112 * z, cy - 28 * z + sway), (cx - 100 * z, cy + sway * 0.5),
                (cx - 112 * z, cy + 28 * z + sway)]
        pygame.draw.polygon(fish_surf, fin, tail)
        fan_rays(fish_surf, tail[0], tail[1], tail[3], 7, tone(fin, 1.5))
        for pts in ([(cx - 10 * z, cy - 16 * z), (cx - 24 * z, cy - 34 * z), (cx + 12 * z, cy - 16 * z)],
                    [(cx - 52 * z, cy - 8 * z), (cx - 62 * z, cy - 20 * z), (cx - 42 * z, cy - 8 * z)],
                    [(cx - 50 * z, cy + 8 * z), (cx - 60 * z, cy + 20 * z), (cx - 40 * z, cy + 8 * z)]):
            pygame.draw.polygon(fish_surf, fin, pts)

        profile = [(-78 + 168 * u, 3 + 16 * math.sin(math.pi * u ** 0.8)) for u in (k / 24 for k in range(25))]
        body_pts = ([(cx + px * z, cy - py * z) for px, py in profile]
                    + [(cx + px * z, cy + py * z) for px, py in reversed(profile)])
        shaded_polygon(fish_surf, body_pts, top, belly)
        pygame.draw.lines(fish_surf, tone(top, 0.55), True, body_pts, SS)

        # Dark bars show when it is excited: pale and plain while lurking, barred when hunting
        bars = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        alpha = int(50 + 170 * clamp(self.flash + 0.1))
        for i in range(8):
            bx = cx + (-60 + i * 16) * z
            pygame.draw.polygon(bars, (25, 35, 45, alpha), [(bx, cy - 22 * z), (bx + 6 * z, cy - 22 * z),
                                                            (bx + 10 * z, cy + 2 * z), (bx + 4 * z, cy + 2 * z)])
        mask = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), body_pts)
        bars.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        fish_surf.blit(bars, (0, 0))

        nose = cx + 90 * z
        gape = self.mouth * z
        pygame.draw.polygon(fish_surf, tone(belly, 0.85), [(nose - 24 * z, cy + 2 * z), (nose + 10 * z, cy + 4 * z + gape * 0.6),
                                                           (nose + 6 * z, cy + 8 * z + gape), (nose - 22 * z, cy + 10 * z + gape * 0.3)])
        pygame.draw.line(fish_surf, tone(top, 0.45), (nose - 24 * z, cy + 1 * z), (nose + 2 * z, cy + 1 * z), SS)
        if self.mouth > 1.0:
            for k in range(6):
                tx = nose - 22 * z + k * 5 * z
                pygame.draw.polygon(fish_surf, (245, 245, 235), [(tx, cy + 1 * z), (tx + 2.5 * z, cy + 1 * z),
                                                                 (tx + 1.2 * z, cy + 1 * z + 3.5 * z + gape * 0.3)])
        pygame.draw.arc(fish_surf, tone(top, 0.55), (nose - 50 * z, cy - 13 * z, 16 * z, 26 * z), -math.pi / 2, math.pi / 2, SS)
        ex, ey = int(nose - 30 * z), int(cy - 6 * z)
        pygame.draw.circle(fish_surf, (225, 205, 70), (ex, ey), int(6 * z))
        pygame.draw.circle(fish_surf, (10, 10, 10), (ex, ey), int(3.6 * z))
        pygame.draw.circle(fish_surf, (255, 255, 255), (ex - int(1.5 * z), ey - int(1.5 * z)), max(1, int(1.2 * z)))
        blit_fish(surface, fish_surf, (x, y), facing, self.angle)


class MorayEel(Predator):
    """Lives in a rock. Peeks out, scans, and lunges at anything that swims past its lair."""
    label = "Moray eel"

    def __init__(self, rock):
        super().__init__(rock.pos_x, rock.base_y, max(0.5, rock.z - 0.03))
        self.rock = rock
        sink = int(35 * rock.z) if rock.y_offset >= 0 else 0
        bottom = rock.base_y + rock.y_offset + sink
        self.lair = pygame.Vector2(rock.pos_x, bottom - rock.image.get_height() * 0.42)
        self.pos = pygame.Vector2(self.lair)
        self.dir = 1 if rock.pos_x < SCREEN_WIDTH / 2 else -1
        self.edge = rock.image.get_width() * 0.5
        self.scale = self.z
        self.reach = self.edge + 185 * self.scale
        self.ext = self.edge * 0.55
        self.ext_goal = self.ext
        self.aim = 0.0
        self.state = "hidden"
        self.timer = random.randint(120, 360)
        self.path = []
        self.spots = [(random.uniform(-0.5, 0.5), random.uniform(0.9, 1.6)) for _ in range(40)]
        self.head_dir = pygame.Vector2(self.dir, 0)

    def hunger_ready(self):
        return self.hunger > 45 or (eco.night > 0.5 and self.hunger > 25)

    def scare_level(self, f):
        if self.ext < self.edge * 0.9:
            return 0.0
        r, s = (150, 0.9) if self.state == "strike" else (110, 0.6) if self.state == "scan" else (60, 0.2)
        d = self.pos.distance_to(f.pos)
        return s * (1.0 - d / r) ** 0.6 if d < r else 0.0

    def startle(self, pos):
        if self.state in ("peek", "scan") and self.lair.distance_to(pos) < 380:
            self.state, self.timer, self.cooldown = "retreat", 200, 300

    def aim_at(self, point, rate=0.35):
        to = point - self.lair
        ang = math.atan2(to.y, abs(to.x))
        if to.x * self.dir < 0:
            ang = math.copysign(1.2, to.y)
        self.aim += (max(-1.25, min(1.25, ang)) - self.aim) * rate

    def pick_victim(self):
        best, best_d = None, self.reach * 0.92
        for f in fishes:
            if not f.alive or getattr(f, "hidden", False) or abs(f.z - self.z) > 0.6:
                continue
            if (f.pos.x - self.lair.x) * self.dir < -20:
                continue
            d = self.lair.distance_to(f.pos)
            if self.edge * 0.8 < d < best_d:
                best, best_d = f, d
        return best

    def update(self):
        self.anim += 1
        self.timer -= 1
        self.cooldown -= 1
        self.hunger = min(100.0, self.hunger + self.hunger_rate())
        self.flash += ((1.0 if self.state in ("scan", "strike") else 0.0) - self.flash) * 0.08
        self.mouth += ((10.0 if self.state == "strike" else 2.5 if self.state == "scan" else 0.0) - self.mouth) * 0.2
        getattr(self, "state_" + self.state)()
        self.ext = clamp(self.ext, self.edge * 0.5, self.reach)
        self.path = self.compute_path()
        self.pos = pygame.Vector2(self.path[-1])
        self.head_dir = unit(self.path[-1] - self.path[-3], (self.dir, 0))

    def state_hidden(self):
        self.ext += (self.edge * 0.55 - self.ext) * 0.1
        if self.timer <= 0:
            if self.hunger_ready() and self.cooldown <= 0:
                self.state, self.timer = "scan", 520
            else:
                self.state, self.timer = "peek", random.randint(90, 220)

    def state_peek(self):
        goal = self.edge + 22 * self.scale
        self.ext += (goal - self.ext) * 0.1
        mt = mouse_track
        if mt["inside"] and mt["still"] > 30 and mt["pos"].distance_to(self.lair) < 320:
            self.aim_at(mt["pos"], 0.08)  # curious about the cursor
        else:
            self.aim += (math.sin(self.anim * 0.02) * 0.4 - self.aim) * 0.05
        if self.hunger_ready() and self.cooldown <= 0 and self.pick_victim():
            self.state, self.timer = "scan", 520
        elif self.timer <= 0:
            self.state, self.timer = "hidden", random.randint(150, 420)

    def state_scan(self):
        goal = self.edge + 70 * self.scale
        self.ext += (goal - self.ext) * 0.1
        victim = self.pick_victim()
        if victim:
            self.aim_at(victim.pos, 0.12)
            if random.random() < 0.07:
                self.target = victim
                self.state, self.timer = "strike", 28
        else:
            self.aim += (math.sin(self.anim * 0.03) * 0.5 - self.aim) * 0.05
        if self.timer <= 0:
            self.state, self.timer, self.cooldown = "retreat", 200, 300

    def state_strike(self):
        t = self.target
        if t is not None and t.alive:
            self.aim_at(t.pos, 0.5)
            goal = min(self.reach, self.lair.distance_to(t.pos) + 12)
        else:
            goal = self.ext
        self.ext = min(goal, self.ext + 18)
        mouth = self.pos + self.head_dir * 20 * self.scale
        victim = self.catch(mouth, 26 + 14 * self.scale)
        if victim:
            self.kill(victim)
            self.state, self.timer = "retreat", random.randint(1100, 1700)
            self.hunger = max(0.0, self.hunger - 80)
            self.target = None
        elif self.timer <= 0:
            self.state, self.timer, self.cooldown, self.target = "retreat", 200, 300, None

    def state_retreat(self):
        self.ext -= 6
        self.aim *= 0.9
        if self.ext <= self.edge * 0.56:
            self.state = "hidden"

    def compute_path(self):
        n = 28
        tip_dir = pygame.Vector2(math.cos(self.aim) * self.dir, math.sin(self.aim))
        tip = self.lair + tip_dir * self.ext
        ctrl = self.lair + pygame.Vector2(self.dir, 0) * self.ext * 0.55
        pts = []
        for i in range(n):
            u = i / (n - 1)
            p = (1 - u) ** 2 * self.lair + 2 * (1 - u) * u * ctrl + u ** 2 * tip
            tangent = 2 * (1 - u) * (ctrl - self.lair) + 2 * u * (tip - ctrl)
            if tangent.length_squared() > 0:
                nrm = pygame.Vector2(-tangent.y, tangent.x).normalize()
                p = p + nrm * (math.sin(self.anim * 0.09 - u * 7.0) * (3 + 8 * self.flash) * self.scale * u)
            pts.append(p)
        return pts

    def draw(self, surface):
        pts = self.path
        if len(pts) < 3 or self.ext < self.edge * 0.62:
            return
        s = self.scale
        base = self.get_depth_color((96, 98, 52))
        belly = self.get_depth_color((196, 176, 84))
        dark = tone(base, 0.55)
        n = len(pts)
        radii = [s * (9.5 - 3.0 * i / (n - 1)) for i in range(n)]
        for p, r in zip(pts, radii):
            pygame.draw.circle(surface, dark, (int(p.x), int(p.y)), max(1, int(r)))
        for p, r in zip(pts, radii):
            pygame.draw.circle(surface, base, (int(p.x), int(p.y - r * 0.18)), max(1, int(r * 0.82)))
        for p, r in zip(pts, radii):
            pygame.draw.circle(surface, belly, (int(p.x), int(p.y + r * 0.42)), max(1, int(r * 0.4)))
        for i in range(2, n - 2, 2):
            ox, rr = self.spots[i]
            p, r = pts[i], radii[i]
            pygame.draw.circle(surface, (230, 210, 100), (int(p.x + ox * r * 0.5), int(p.y - r * 0.2)), max(1, int(s * rr)))
        pygame.draw.lines(surface, tone(base, 0.75), False,
                          [(p.x, p.y - r * 0.95) for p, r in zip(pts, radii)], max(1, int(2 * s)))

        # Head: jaws open wider as it strikes
        hs = s * SS
        hw, hh = int(64 * hs), int(44 * hs)
        head = pygame.Surface((hw, hh), pygame.SRCALPHA)
        cy = hh // 2
        gape = self.mouth * hs
        pygame.draw.polygon(head, tone(base, 0.8), [(4 * hs, cy), (40 * hs, cy + 2 * hs + gape),
                                                    (46 * hs, cy + 7 * hs + gape), (6 * hs, cy + 12 * hs)])
        pygame.draw.polygon(head, base, [(0, cy - 9 * hs), (22 * hs, cy - 12 * hs), (48 * hs, cy - 4 * hs),
                                         (48 * hs, cy + 1 * hs), (4 * hs, cy + 5 * hs)])
        if self.mouth > 1.0:
            for k in range(6):
                tx = 18 * hs + k * 5 * hs
                pygame.draw.polygon(head, (245, 245, 235), [(tx, cy + 1 * hs), (tx + 2.5 * hs, cy + 1 * hs), (tx + 1.2 * hs, cy + 5 * hs)])
                pygame.draw.polygon(head, (245, 245, 235), [(tx, cy + 4 * hs + gape * 0.5), (tx + 2.5 * hs, cy + 4 * hs + gape * 0.5),
                                                            (tx + 1.2 * hs, cy + 1 * hs + gape * 0.5)])
        pygame.draw.circle(head, (235, 215, 90), (int(30 * hs), int(cy - 6 * hs)), max(1, int(4.2 * hs)))
        pygame.draw.circle(head, (10, 10, 10), (int(30.5 * hs), int(cy - 6 * hs)), max(1, int(2.4 * hs)))
        pygame.draw.circle(head, dark, (int(44 * hs), int(cy - 3 * hs)), max(1, int(1.4 * hs)))
        head = pygame.transform.smoothscale(head, (max(2, hw // SS), max(2, hh // SS)))
        hd = self.head_dir
        if hd.x < 0:
            head = pygame.transform.flip(head, False, True)
        head = pygame.transform.rotate(head, math.degrees(math.atan2(-hd.y, hd.x)))
        c = pts[-1] + hd * 14 * s
        surface.blit(head, head.get_rect(center=(int(c.x), int(c.y))))


class Octopus(Predator):
    """A clever bottom-dweller: camouflaged at rest, hunts shrimp, inks and jets away from danger,
    and reaches an arm toward a still cursor."""
    label = "Octopus"
    hunts_fish = False

    def __init__(self):
        x = random.randint(150, SCREEN_WIDTH - 150)
        super().__init__(x, ground_y(x) - 24, 0.93)  # z above 0.9: drawn in front of the plants
        self.state = "rest"
        self.timer = random.randint(200, 500)
        self.cooldown = 0
        self.ink_cd = 0
        self.max_speed = 7.0
        self.col = [150.0, 105.0, 80.0]
        self.camo = 1.0
        self.goal_x = x
        self.flee_dir = pygame.Vector2(1, 0)
        self.reach_amt = 0.0
        self.reach_pt = pygame.Vector2()
        self.arms = [{"phase": random.uniform(0, 6.28), "len": random.uniform(58, 74),
                      "curl": random.choice([-1, 1])} for _ in range(8)]

    def scare_level(self, f):
        return 0.0

    def startle(self, pos):
        if self.pos.distance_to(pos) < 280 and self.state in ("rest", "crawl"):
            if self.ink_cd <= 0 and random.random() < 0.5:
                self.begin_flee(pos)
            else:
                self.col = [235.0, 215.0, 205.0]  # a startled flash of white

    def begin_flee(self, src):
        self.flee_dir = unit(self.pos - pygame.Vector2(src), (random.choice([-1, 1]), -0.3))
        self.state, self.timer = "flee", 90
        self.ink_cd = 900
        inks.append(Ink(self.pos))
        burst(self.pos, (200, 220, 240), 10, 2.5, 40, 2, -0.02)
        self.col = [235.0, 215.0, 205.0]

    def update(self):
        self.anim += 1
        self.timer -= 1
        self.cooldown -= 1
        self.ink_cd -= 1
        self.hunger = min(100.0, self.hunger + 0.03)
        if self.state != "flee" and self.ink_cd <= 0:
            for p in predators:
                if p is not self and p.hunts_fish and p.scare_level(self) > 0.45:
                    self.begin_flee(p.pos)
                    break
        mt = mouse_track
        want = (mt["inside"] and mt["still"] > 45 and self.state in ("rest", "crawl")
                and mt["pos"].distance_to(self.pos) < 240)
        self.reach_amt += ((1.0 if want else 0.0) - self.reach_amt) * 0.06
        if want:
            self.reach_pt = pygame.Vector2(mt["pos"])
        self.camo_goal = 0.0
        self.accel = 0.05
        getattr(self, "state_" + self.state)()
        self.move()
        if self.camo_goal > 0.5:
            goal = mix(mix((176, 156, 122), (112, 106, 98), 0.5 + 0.5 * math.sin(self.pos.x * 0.01)),
                       (60, 70, 110), eco.night * 0.5)
        elif self.state == "hunt":
            goal = (176, 70, 52)
        else:
            goal = (150, 105, 80)
        for i in range(3):
            self.col[i] += (goal[i] - self.col[i]) * 0.04
        self.camo += (self.camo_goal - self.camo) * 0.04

    def move(self):
        self.vel += (self.desired - self.vel) * self.accel
        if self.vel.length() > self.max_speed:
            self.vel.scale_to_length(self.max_speed)
        self.pos += self.vel
        self.pos.x = max(40, min(SCREEN_WIDTH - 40, self.pos.x))
        self.pos.y = max(WATER_TOP + 60, min(ground_y(self.pos.x) - 20 * self.z - 2, self.pos.y))

    def rest_y(self):
        return ground_y(self.pos.x) - 20 * self.z - 4

    def state_rest(self):
        self.camo_goal = 1.0
        self.desired = pygame.Vector2()
        self.pos.y += (self.rest_y() - self.pos.y) * 0.05
        if self.timer <= 0:
            if self.hunger > 40 and shimps and self.cooldown <= 0:
                near = min(shimps, key=lambda s: self.pos.distance_squared_to(s.pos))
                if self.pos.distance_to(near.pos) < 520:
                    self.target, self.state, self.timer = near, "hunt", 700
                    return
                self.cooldown = 300
            self.goal_x = max(100, min(SCREEN_WIDTH - 100, self.pos.x + random.randint(-260, 260)))
            self.state, self.timer = "crawl", 600

    def state_crawl(self):
        self.camo_goal = 1.0
        self.pos.y += (self.rest_y() - self.pos.y) * 0.05
        dx = self.goal_x - self.pos.x
        self.desired = pygame.Vector2(math.copysign(0.7, dx), 0)
        if abs(dx) < 8 or self.timer <= 0:
            self.state, self.timer = "rest", random.randint(300, 700)

    def state_hunt(self):
        s = self.target
        if s not in shimps or self.timer <= 0:
            self.state, self.timer, self.cooldown, self.target = "rest", 300, 300, None
            return
        to = s.pos - self.pos
        d = to.length()
        if d < 26:
            shimps.remove(s)
            respawn_queue.append((eco.t + 900, "shrimp"))
            burst(s.pos, (255, 130, 110), 8, 1.8, 40, 2)
            self.hunger = max(0.0, self.hunger - 70)
            self.state, self.timer, self.cooldown, self.target = "rest", 400, 900, None
            return
        self.desired = unit(to) * (1.1 if d > 130 else 6.0)  # sneak up, then pounce
        self.accel = 0.05 if d > 130 else 0.15
        if d <= 130 and random.random() < 0.1:
            bubbles.append(Bubble(self.pos.x, self.pos.y))

    def state_flee(self):
        self.accel = 0.2
        self.desired = self.flee_dir * (6.5 if self.timer > 55 else 1.5)
        if self.timer <= 0:
            self.state, self.timer = "rest", 500

    def draw(self, surface):
        self.draw_shadow(surface, 40)
        s = self.z
        x, y = self.pos.x, self.pos.y
        t = self.anim * 0.05
        speed = self.vel.length()
        body = self.get_depth_color(tuple(int(c) for c in self.col))
        dark, light = tone(body, 0.6), tone(body, 1.25)
        mv = clamp(speed / 3.0)
        trail = unit(-self.vel) if speed > 0.05 else pygame.Vector2(0, 1)
        root_y = y + 14 * s
        grounded = self.state in ("rest", "crawl")

        for i, arm in enumerate(self.arms):
            base = math.pi / 2 + (i - 3.5) * 0.36
            heading = pygame.Vector2(math.cos(base), math.sin(base)).lerp(trail, mv * 0.8)
            ang = math.atan2(heading.y, heading.x)
            length = arm["len"] * s
            seg = length / 9
            pts = [pygame.Vector2(x + (i - 3.5) * 5.5 * s, root_y)]
            for k in range(1, 10):
                ang += math.sin(t + arm["phase"] + k * 0.7) * 0.12 * (0.4 + mv) + arm["curl"] * 0.06 * (1 - mv)
                p = pts[-1] + pygame.Vector2(math.cos(ang), math.sin(ang)) * seg
                gy = ground_y(p.x) + 3
                if grounded and p.y > gy:
                    p.y = gy
                    ang += ((math.pi if i < 4 else 0.0) - ang) * 0.5
                pts.append(p)
            if i == 3 and self.reach_amt > 0.03:
                to = self.reach_pt - pts[0]
                if to.length() > length * 1.05:
                    to = unit(to) * length * 1.05
                for k in range(1, len(pts)):
                    straight = pts[0] + to * (k / 9) + pygame.Vector2(0, math.sin(t * 2 + k * 0.8) * 3 * s * (k / 9))
                    pts[k] = pts[k].lerp(straight, self.reach_amt)
            for k in range(1, len(pts)):
                w0, w1 = (10 * (1 - (k - 1) / 9) + 1.5) * s, (10 * (1 - k / 9) + 1.5) * s
                draw_ribbon(surface, pts[k - 1], pts[k], w0, w1, body)
                if k % 2 == 0 and k < 8:
                    pygame.draw.circle(surface, light, (int(pts[k].x), int(pts[k].y) + 1), max(1, int(1.4 * s)))

        w, h = int(110 * s), int(130 * s)
        sprite = pygame.Surface((w, h), pygame.SRCALPHA)
        cx, cy = w // 2, int(h * 0.55)
        shaded_ellipse(sprite, (cx - 26 * s, cy - 56 * s, 52 * s, 80 * s), light, body)
        shaded_ellipse(sprite, (cx - 23 * s, cy - 22 * s, 46 * s, 44 * s), light, tone(body, 0.9))
        pygame.draw.ellipse(sprite, dark, (cx - 26 * s, cy - 56 * s, 52 * s, 80 * s), 1)
        gen = random.Random(self.id)
        blotch = mix(body, dark, 0.35 + 0.5 * (1 - self.camo))
        for _ in range(12):
            pygame.draw.circle(sprite, blotch, (int(cx + gen.uniform(-20, 20) * s), int(cy + gen.uniform(-48, 18) * s)),
                               max(1, int(gen.uniform(2, 5) * s)))
        for sx in (-1, 1):
            ex, ey = int(cx + sx * 14 * s), int(cy - 2 * s)
            pygame.draw.circle(sprite, (228, 208, 112), (ex, ey), max(2, int(7 * s)))
            pygame.draw.rect(sprite, (10, 10, 10), (ex - int(5 * s), ey - max(1, int(1.5 * s)), int(10 * s), max(2, int(3 * s))))
            pygame.draw.circle(sprite, dark, (ex, ey), max(2, int(7 * s)), 1)
        lean = max(-30, min(30, -self.vel.x * 6))
        rot = pygame.transform.rotate(sprite, lean)
        surface.blit(rot, rot.get_rect(center=(int(x), int(y - 4 * s))))


# ---- water quality, disease, feeding ----
FEEDS = ["PELLET", "FLAKES", "LIVE KRILL"]
eggs, visitors, crawlers, placed = [], [], [], []


def infect(f):
    f.disease = pick_disease(f)
    f.sick, f.sick_t = True, 200
    f.spots = [(random.uniform(-1, 1), random.uniform(-0.6, 0.6)) for _ in range(5)]
    notify(f"{f.name} the {nice_name(f)} has {DISEASES[f.disease]} (U: medicine)")


def update_water():
    """Slow bookkeeping, twice a second: leftovers rot, plants and crawlers clean, dirty water breeds disease."""
    if eco.t % 30:
        return
    resting = [p for p in pellets if p.pos.y >= ground_y(p.pos.x) - 6]
    for p in resting:
        p.rot = getattr(p, "rot", 0) + 30
        if p.rot > 1200:
            pellets.remove(p)
            eco.water -= 1.2
    gain = 0.05 + 0.0015 * len(plants) + 0.03 * len(crawlers)
    loss = 0.003 * len(fishes) + 0.002 * len(algae) + 0.01 * len(resting)
    eco.water = clamp(eco.water + gain - loss, 0.0, 100.0)
    if eco.t % 60:
        return
    if eco.water < 45 and random.random() < (45 - eco.water) / 45 * 0.3:
        well = [f for f in fishes if hasattr(f, "sick") and not f.sick and f.growth >= 1.0]
        if well:
            infect(random.choice(well))
    for f in fishes:
        if getattr(f, "sick", False):
            for o in fishes:
                if (o is not f and hasattr(o, "sick") and not o.sick and random.random() < 0.08
                        and o.pos.distance_squared_to(f.pos) < 70 * 70):
                    infect(o)


def draw_sick(surface):
    for f in fishes:
        if getattr(f, "sick", False) and getattr(f, "disease", "ich") == "ich":
            for ox, oy in f.spots:
                pygame.draw.circle(surface, (240, 245, 255), (int(f.pos.x + ox * 38 * f.z), int(f.pos.y + oy * 38 * f.z)), 2)


class Flake(FoodPellet):
    """Fish flakes: lighter than a pellet and they hang in the water longer."""

    def __init__(self, x, y):
        super().__init__(x, y)
        self.vel = pygame.Vector2(random.uniform(-0.15, 0.15), random.uniform(0.25, 0.45))

    def draw(self, surface):
        pygame.draw.rect(surface, (235, 215, 150), (int(self.pos.x), int(self.pos.y), 3, 2))


def drop_feed(pos):
    kind = FEEDS[eco.feed_idx]
    if kind == "PELLET":
        pellets.append(FoodPellet(*pos))
    elif kind == "FLAKES":
        for _ in range(6):
            pellets.append(Flake(pos[0] + random.uniform(-22, 22), pos[1] + random.uniform(-10, 10)))
    else:
        for _ in range(4):
            if len(krills) < 110:
                k = Krill()
                k.pos = pygame.Vector2(pos[0] + random.uniform(-15, 15), pos[1] + random.uniform(-10, 10))
                krills.append(k)
    play_sfx("bubble", 0.3)


# ---- breeding ----
class Eggs:
    """A clutch laid by a pair. Hungry fish will eat unguarded eggs; otherwise it hatches into fry that the parents defend."""

    def __init__(self, spot, male, female):
        self.pos = pygame.Vector2(spot) + pygame.Vector2(0, 24)
        self.kind = type(male)
        self.parents = (male, female)
        self.age = 0
        self.tint = (255, 170, 70) if isinstance(male, ClownFish) else (236, 226, 190)
        self.dots = [(random.uniform(-9, 9), random.uniform(-4, 4)) for _ in range(14)]

    def guarded(self):
        return any(p.alive and p.guard_t > 0 and p.pos.distance_squared_to(self.pos) < 120 * 120 for p in self.parents)

    def update(self):
        self.age += 1
        for f in fishes:
            if (f.hunger > 75 and random.random() < 0.01 and f.pos.distance_squared_to(self.pos) < 30 * 30
                    and f not in self.parents and not self.guarded()):
                eggs.remove(self)
                notify(f"{f.name} ate a clutch of eggs")
                return
        if self.age >= 1800:
            self.hatch()

    def hatch(self):
        eggs.remove(self)
        n = random.randint(3, 5)
        while n > 0 and not has_room(self.kind, n):
            n -= 1  # only as many fry as the tank can carry
        if n == 0:
            notify("The clutch failed: the tank is too crowded")
            return
        clown = issubclass(self.kind, ClownFish)
        for _ in range(n):
            kid = self.kind(self.pos.x + random.uniform(-12, 12), self.pos.y - 20)
            init_traits(kid)
            kid.growth = 0.0
            kid.age = 0
            kid.sex = "M" if clown else random.choice("MF")
            if isinstance(kid, LyretailAnthias):
                kid.male = kid.sex == "M"
                kid.base_color = (255, 128, 60) if kid.male else (246, 112, 160)
            kid.bravery = random.uniform(0.1, 0.4)
            kid.z = kid.adult_z * 0.3
            kid.hunger = 20.0
            kid.breed_cd = 4000
            kid.parents = self.parents
            inherit_line(kid, self.parents)
            kid.nest, kid.nest_t = pygame.Vector2(self.pos) + (0, -24), 2600
            fishes.append(kid)
        eco.births += n
        notify(f"{n} {nice_name(self.kind)} fry hatched!")
        play_sfx("hatch")
        burst(self.pos, self.tint, 12, 1.5, 50, 2, -0.01)

    def draw(self, surface):
        ripe = self.age > 1200
        for ox, oy in self.dots:
            p = (int(self.pos.x + ox), int(self.pos.y + oy))
            pygame.draw.circle(surface, self.tint, p, 2)
            if ripe:
                pygame.draw.circle(surface, (40, 25, 10), p, 1)


def lay_eggs(m, f):
    """The male and female spawn at the male's site; both stay to guard (the male longest)."""
    site = m.site
    eggs.append(Eggs(site, m, f))
    for x in (m, f):
        x.nesting, x.courting, x.breed_cd = 0, 0, 4800
        x.guard_pos = pygame.Vector2(site) + (0, 24)
        x.guard_t = 3000 if x is m else 1800
    m.site = None
    if m.family not in PAIRING:
        unbond(m)
    burst(site + (0, 20), eggs[-1].tint, 14, 1.2, 55, 2, -0.01)
    add_emote(m, "<3")
    notify(f"{m.name} and {f.name} spawned ({nice_name(m)})", log=False)


def update_breeding():
    for e in eggs[:]:
        e.update()
    if eco.t % 30 or eco.water < 55 or len(eggs) >= 6:
        return
    for m in fishes:
        if getattr(m, "sex", None) != "M" or m.partner is None or m.nesting <= 90 or m.site is None:
            continue
        mate = m.partner
        if not mate.alive:
            continue
        if any(e.pos.distance_squared_to(m.site) < 60 * 60 for e in eggs):
            m.nesting = 0
            continue
        if not has_room(type(m), 3):
            m.nesting, m.breed_cd, mate.breed_cd = 0, 1500, 1500
            continue
        lay_eggs(m, mate)
        break


# ---- rare visitors ----
class Visitor:
    """Guests that cross the tank and leave. Not hunted, not hunting."""
    z = 0.5

    @property
    def dz(self):
        return self.z

    def __init__(self):
        self.alive = True
        self.anim = random.uniform(0, 6)

    def update(self):
        self.anim += 0.04


class Manta(Visitor):
    """A manta ray gliding overhead, seen from below as a soft silhouette."""

    def __init__(self):
        super().__init__()
        self.dir = random.choice([-1, 1])
        self.pos = pygame.Vector2(-300 if self.dir == 1 else SCREEN_WIDTH + 300, random.randint(WATER_TOP + 60, WATER_TOP + 190))
        self.z = 0.45
        self.speed = random.uniform(0.9, 1.3)

    def update(self):
        super().update()
        self.pos.x += self.speed * self.dir
        self.pos.y += math.sin(self.anim) * 0.25
        if (self.dir == 1 and self.pos.x > SCREEN_WIDTH + 320) or (self.dir == -1 and self.pos.x < -320):
            self.alive = False

    def draw(self, surface):
        s = 1.1
        w, h = int(320 * s), int(230 * s)
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        cx, cy = w // 2, h // 2
        flap = math.sin(self.anim * 3) * 26 * s
        pts = [(cx + 90 * s, cy), (cx + 20 * s, cy - 28 * s), (cx - 30 * s, cy - 100 * s + flap), (cx - 70 * s, cy - 62 * s),
               (cx - 48 * s, cy), (cx - 70 * s, cy + 62 * s), (cx - 30 * s, cy + 100 * s - flap), (cx + 20 * s, cy + 28 * s)]
        pygame.draw.polygon(surf, (205, 215, 226, 150), pts)
        pygame.draw.polygon(surf, (35, 50, 70, 170), pts, 2)
        pygame.draw.line(surf, (35, 50, 70, 170), (cx - 48 * s, cy), (cx - 150 * s, cy + math.sin(self.anim * 2) * 8 * s), 3)
        for dx, dy in ((12, -10), (-6, 12), (-24, -9), (22, 11), (-34, 6)):
            pygame.draw.circle(surf, (40, 55, 75, 150), (int(cx + dx * s), int(cy + dy * s)), int(4 * s))
        for sgn in (-1, 1):
            pygame.draw.polygon(surf, (45, 60, 80, 170), [(cx + 88 * s, cy), (cx + 112 * s, cy + sgn * 8 * s), (cx + 80 * s, cy + sgn * 15 * s)])
        if self.dir == -1:
            surf = pygame.transform.flip(surf, True, False)
        surface.blit(surf, surf.get_rect(center=(int(self.pos.x), int(self.pos.y))))


class SeaTurtle(Visitor):
    """A green sea turtle paddling slowly across the tank."""

    def __init__(self):
        super().__init__()
        self.dir = random.choice([-1, 1])
        self.base_y = random.randint(190, 400)
        self.pos = pygame.Vector2(-140 if self.dir == 1 else SCREEN_WIDTH + 140, self.base_y)
        self.z = 0.8
        self.speed = random.uniform(0.7, 1.0)

    def update(self):
        super().update()
        self.pos.x += self.speed * self.dir
        self.pos.y = self.base_y + math.sin(self.anim * 0.5) * 22
        if (self.dir == 1 and self.pos.x > SCREEN_WIDTH + 160) or (self.dir == -1 and self.pos.x < -160):
            self.alive = False

    def draw(self, surface):
        u = SS
        w, h = 170 * u, 120 * u
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        cx, cy = w // 2, h // 2
        a = math.sin(self.anim * 1.6)
        col = (84, 120, 66)
        # far flippers, then body, then near flippers
        pygame.draw.polygon(surf, (62, 92, 52), [(cx + 14 * u, cy - 4 * u), (cx + (26 + 8 * a) * u, cy - (30 - 14 * a) * u), (cx - 2 * u, cy - 8 * u)])
        pygame.draw.polygon(surf, (62, 92, 52), [(cx - 30 * u, cy + 6 * u), (cx - 48 * u, cy + (12 + 6 * a) * u), (cx - 26 * u, cy + 12 * u)])
        pygame.draw.polygon(surf, (110, 140, 80), [(cx - 38 * u, cy + 4 * u), (cx - 56 * u, cy + 8 * u), (cx - 38 * u, cy + 10 * u)])
        shaded_ellipse(surf, (cx - 40 * u, cy - 26 * u, 80 * u, 52 * u), (176, 150, 80), (74, 88, 46))
        pygame.draw.ellipse(surf, (60, 66, 36), (cx - 40 * u, cy - 26 * u, 80 * u, 52 * u), u)
        for k in range(-1, 2):
            pygame.draw.line(surf, (70, 76, 40), (cx + k * 22 * u, cy - 22 * u), (cx + k * 20 * u, cy + 12 * u), u)
        pygame.draw.line(surf, (70, 76, 40), (cx - 32 * u, cy - 6 * u), (cx + 34 * u, cy - 6 * u), u)
        pygame.draw.ellipse(surf, (126, 152, 92), (cx + 32 * u, cy - 14 * u, 30 * u, 20 * u))
        pygame.draw.circle(surf, (12, 12, 12), (int(cx + 52 * u), int(cy - 9 * u)), int(2.2 * u))
        pygame.draw.polygon(surf, col, [(cx + 16 * u, cy + 12 * u), (cx + (34 + 10 * a) * u, cy + (38 - 18 * a) * u), (cx + 2 * u, cy + 20 * u)])
        surf = pygame.transform.smoothscale(surf, (w // u, h // u))
        if self.dir == -1:
            surf = pygame.transform.flip(surf, True, False)
        surface.blit(surf, surf.get_rect(center=(int(self.pos.x), int(self.pos.y))))



class Seahorse(Visitor):
    """Clings to a plant stem, bobbing in the current. A permanent resident."""
    z = 1.0

    def __init__(self):
        super().__init__()
        cands = [p for p in plants if p.species in ("Vallisneria", "SeaGrass", "Kelp")] or plants
        pl = random.choice(cands)
        self.anchor = pygame.Vector2(pl.pos_x + 12, ground_y(pl.pos_x) - random.randint(55, 85))
        self.pos = pygame.Vector2(self.anchor)

    def update(self):
        super().update()
        self.pos.x = self.anchor.x + math.sin(self.anim) * 4 + eco.current * 60
        self.pos.y = self.anchor.y + math.sin(self.anim * 0.7) * 3

    def draw(self, surface):
        gold, dark = (236, 176, 64), (170, 110, 30)
        x, y = self.pos.x, self.pos.y
        pts = [(x + 5 * math.sin(i * 0.5 + 0.3), y + i * 3.2) for i in range(10)]
        cx, cy = pts[-1][0] - 7, pts[-1][1]
        pts += [(cx + 7 * math.cos(math.pi * 0.2 + k * 0.55), cy + 7 * math.sin(math.pi * 0.2 + k * 0.55) * 0.9) for k in range(1, 7)]
        for i, (px, py) in enumerate(pts):
            r = max(1.5, 5.5 - i * 0.28 + (2 if 3 <= i <= 6 else 0))
            pygame.draw.circle(surface, dark, (int(px), int(py)), int(r + 1))
        for i, (px, py) in enumerate(pts):
            r = max(1.5, 5.5 - i * 0.28 + (2 if 3 <= i <= 6 else 0))
            pygame.draw.circle(surface, gold, (int(px), int(py - 0.5)), int(r))
        pygame.draw.line(surface, dark, (x + 2, y - 2), (x + 11, y - 1), 2)
        pygame.draw.circle(surface, (15, 15, 15), (int(x + 1), int(y - 2)), 1)
        pygame.draw.polygon(surface, (255, 220, 140), [(x - 4, y + 8), (x - 9, y + 13 + math.sin(self.anim * 6) * 2), (x - 4, y + 16)])


def spawn_rare_visitor(kind=None):
    kind = kind or random.choice(["manta", "turtle"])
    visitors.append(Manta() if kind == "manta" else SeaTurtle())
    notify("A manta ray glides overhead" if kind == "manta" else "A sea turtle paddles through the reef")


# ---- crawlers on the sand ----
class HermitCrab:
    """Wanders the sand and tidies up leftover food, which keeps the water cleaner."""

    def __init__(self):
        self.x = random.uniform(80, SCREEN_WIDTH - 80)
        self.dir = random.choice([-1, 1])
        self.pause = random.randint(60, 300)
        self.anim = random.uniform(0, 6)
        self.shell = random.choice([(210, 150, 120), (190, 170, 210), (220, 200, 140)])

    def update(self):
        self.pause -= 1
        if self.pause <= 0:
            self.anim += 0.2
            self.x += 0.35 * self.dir
            if random.random() < 0.004:
                self.pause = random.randint(60, 300)
                if random.random() < 0.5:
                    self.dir *= -1
        if self.x < 40 or self.x > SCREEN_WIDTH - 40:
            self.dir *= -1
            self.x = max(41, min(SCREEN_WIDTH - 41, self.x))
        if eco.t % 20 == 0:
            for p in pellets:
                if abs(p.pos.x - self.x) < 18 and p.pos.y >= ground_y(p.pos.x) - 6:
                    pellets.remove(p)
                    eco.water = clamp(eco.water + 0.8, 0.0, 100.0)
                    break

    def draw(self, surface):
        d = self.dir
        x, y = int(self.x), int(ground_y(self.x) + 12)
        for k in range(3):
            lx = x - 4 * d + k * 4 * d
            pygame.draw.line(surface, (200, 90, 50), (lx, y - 2), (lx + d * 2 + math.sin(self.anim + k * 2) * 2, y + 3), 1)
        pygame.draw.ellipse(surface, (232, 120, 70), (x - 5, y - 6, 12, 7))
        pygame.draw.ellipse(surface, self.shell, (x - 9 * d - 5 + (3 if d < 0 else 0), y - 13, 14, 12))
        pygame.draw.arc(surface, tone(self.shell, 0.6), (x - 7 * d - 3 + (3 if d < 0 else 0), y - 11, 9, 8), 0.4, 5.0, 1)
        pygame.draw.line(surface, (232, 120, 70), (x + 5 * d, y - 5), (x + 8 * d, y - 10), 1)
        pygame.draw.circle(surface, (15, 15, 15), (x + 8 * d, y - 10), 1)
        pygame.draw.circle(surface, (210, 70, 50), (x + 9 * d, y - 2), 2)


class Urchin:
    """A slow spiny grazer. Its picking keeps the water a little cleaner."""

    def __init__(self):
        self.x = random.uniform(80, SCREEN_WIDTH - 80)
        self.dir = random.choice([-1, 1])
        self.anim = random.uniform(0, 6)

    def update(self):
        self.anim += 0.03
        self.x += 0.04 * self.dir
        if self.x < 40 or self.x > SCREEN_WIDTH - 40 or random.random() < 0.001:
            self.dir *= -1
        eco.water = clamp(eco.water + 0.0004, 0.0, 100.0)

    def draw(self, surface):
        x, y = self.x, ground_y(self.x) + 9
        for k in range(22):
            ang = math.tau * k / 22 + math.sin(self.anim + k) * 0.06
            r = 12 + 2 * math.sin(self.anim * 2 + k)
            pygame.draw.line(surface, (110, 70, 160), (x, y), (x + math.cos(ang) * r, y + math.sin(ang) * r * 0.9), 1)
        pygame.draw.circle(surface, (46, 28, 74), (int(x), int(y)), 7)
        pygame.draw.circle(surface, (80, 55, 120), (int(x - 2), int(y - 2)), 3)


# ---- building: drop decorations into the reef ----
DECOR_TOOLS = ["OFF", "ROCK", "CORAL", "ANEMONE", "KELP", "SEAGRASS", "SEAFAN", "SEAGRAPES", "CAVE", "POT", "SHIP", "BRIDGE", "UNDO", "TRIM"]
PLANT_KINDS = {"KELP": "Kelp", "SEAGRASS": "SeaGrass", "SEAFAN": "SeaFan", "SEAGRAPES": "SeaGrapes", "ANEMONE": "Anemone",
               "VALLIS": "Vallisneria", "LOTUS": "TigerLotus", "ANUBIAS": "Anubias"}
KIND_OF = {v: k for k, v in PLANT_KINDS.items()}


def seeded(seed, fn):
    """Run fn with its own random seed, so a decoration can be rebuilt exactly from a saved layout."""
    st = random.getstate()
    random.seed(seed)
    try:
        return fn()
    finally:
        random.setstate(st)


def make_item(kind, x, z=None, seed=None, yo=0):
    seed = seed if seed is not None else random.getrandbits(30)
    if kind in ROCK_KINDS:
        item = seeded(seed, lambda: ROCK_KINDS[kind](x=x, z=z, y_offset=yo))
    else:
        item = seeded(seed, lambda: Plant(x, PLANT_KINDS[kind]))
    item.iseed = seed
    return item


def place_decor(kind, x, z=None, yo=0):
    kind = {"SEA GRASS": "SEAGRASS"}.get(kind, kind)
    if kind == "UNDO":
        if placed:
            _, _, _, item = placed.pop()
            for lst in (rocks, plants):
                if item in lst:
                    lst.remove(item)
            build_cover()
        return
    z = z if z is not None else random.uniform(0.75, 1.1)
    item = make_item(kind, x, z, None, yo)
    if kind in ROCK_KINDS:
        rocks.append(item)
        rocks.sort(key=lambda r: (r.z, -r.y_offset))
    else:
        plants.append(item)
    placed.append((kind, x, z, item))
    build_cover()


# ---- following a fish ----
def pick_fish(pos):
    best, bd = None, 60
    for f in fishes + predators:
        d = f.pos.distance_to(pos) / (1.0 + 1.2 * isinstance(f, Predator))  # hunters are big: easier to click
        if d < bd and hasattr(f, "name"):
            best, bd = f, d
    eco.selected = best
    if best is None:
        eco.follow = False
    else:
        notify(f"Selected {best.name} the {nice_name(best)}", log=False)


def draw_selection(surface):
    f = eco.selected
    if f is None:
        return
    if not f.alive or (f not in fishes and f not in predators):
        eco.selected, eco.follow = None, False
        return
    pygame.draw.circle(surface, (255, 240, 120), (int(f.pos.x), int(f.pos.y)), int(34 * max(f.z, 0.5) + 10), 2)
    label = hud_font().render(f.name, True, (255, 240, 150))
    surface.blit(label, label.get_rect(midbottom=(int(f.pos.x), int(f.pos.y - 34 * max(f.z, 0.5) - 14))))


def apply_follow_cam(surface):
    f = eco.selected
    if not (eco.follow and f is not None and f.alive):
        return
    zoom = 1.8
    vw, vh = SCREEN_WIDTH / zoom, SCREEN_HEIGHT / zoom
    eco.cam += (pygame.Vector2(f.pos) - eco.cam) * 0.1
    x = clamp(eco.cam.x - vw / 2, 0, SCREEN_WIDTH - vw)
    y = clamp(eco.cam.y - vh / 2, 0, SCREEN_HEIGHT - vh)
    view = surface.subsurface(pygame.Rect(int(x), int(y), int(vw), int(vh))).copy()
    pygame.transform.scale(view, (SCREEN_WIDTH, SCREEN_HEIGHT), surface)


# ---- photo mode ----
VIGNETTE = None


def take_photo(surface):
    global VIGNETTE
    if VIGNETTE is None:
        VIGNETTE = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        for i in range(34):
            pygame.draw.rect(VIGNETTE, (0, 0, 0, int(120 * (1 - i / 34) ** 2)),
                             (i * 3, i * 2, SCREEN_WIDTH - i * 6, SCREEN_HEIGHT - i * 4), 3)
    surface.blit(VIGNETTE, (0, 0))
    os.makedirs("screenshots", exist_ok=True)
    name = time.strftime("screenshots/aquarium_%Y%m%d_%H%M%S.png")
    pygame.image.save(surface, name)
    album_add(name)
    X["photos"] += 1
    play_sfx("click")
    notify(f"Photo saved: {name}", log=False)


# ---- save / load ----
SAVE_PATH = "aquarium_save.json"
world_seed = 0
LAYOUT = {"custom": False}   # True once the planting mode has changed the seeded layout (then the save stores every item)
PM = {"on": False, "tool": "MOVE", "sel": None, "drag": None, "ops": [], "clear_t": -99999, "rocks_dirty": False, "z": None}
FISH_CLASSES = {c.__name__: c for c in (ClownFish, BlackClownFish, SebaeClownFish, YellowTang, BlueTrevally, MoorishIdol,
                                           RegalTang, CopperbandButterfly, LyretailAnthias, SpottedPuffer)}


def rebuild_world(seed=None):
    """Build the reef and plants from a seed, so a saved tank can get its exact layout back."""
    global plants, rocks, pebbles, world_seed
    world_seed = seed if seed is not None else random.randrange(1 << 30)
    state = random.getstate()
    random.seed(world_seed)
    plants = create_plants()
    rocks = create_hardscape()
    pebbles = create_pebbles(400)
    random.setstate(state)
    for i, r in enumerate(rocks):   # a saved custom layout refers to the original pieces by these numbers
        r.orig = i
    for i, p in enumerate(plants):
        p.orig = i
    LAYOUT["custom"] = False


def save_game():
    fish_data = []
    for f in fishes:
        if not hasattr(f, "family"):
            continue
        fish_data.append({"cls": type(f).__name__, "x": f.pos.x, "y": f.pos.y, "vx": f.vel.x, "vy": f.vel.y, "z": f.z,
                          "hunger": f.hunger, "health": f.health, "bravery": f.bravery, "curious": f.curious,
                          "growth": f.growth, "adult_z": f.adult_z, "name": f.name, "sick": f.sick, "sick_t": f.sick_t,
                          "age": f.age, "lifespan": f.lifespan, "sex": f.sex, "x21": fish_extra(f)})
    data = {"seed": world_seed, "chem": save_chem(),
            "eco": {"clock": eco.clock, "day": eco.day, "kills": eco.kills, "births": eco.births, "water": eco.water},
            "fish": fish_data,
            "hunger": {type(p).__name__: p.hunger for p in predators},
            "placed": [[k, x, z] for k, x, z, _ in placed],
            "layout": layout_snapshot() if LAYOUT["custom"] else None,
            "journal": journal[-40:]}
    try:
        with open(SAVE_PATH, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        notify(f"Tank saved ({len(fish_data)} fish, day {eco.day})", log=False)
    except OSError as err:
        notify(f"Could not save: {err}", log=False)


def load_game():
    try:
        with open(SAVE_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        notify("No saved tank found (press F5 to save one)", log=False)
        return
    rebuild_world(data.get("seed"))
    lay = data.get("layout")
    if isinstance(lay, dict):
        layout_apply(lay)
    init_ecosystem()
    if not isinstance(lay, dict):
        for k, x, z in data.get("placed", []):
            place_decor(k, x, z)
    e = data.get("eco", {})
    eco.clock, eco.day = e.get("clock", eco.clock), e.get("day", 1)
    eco.kills, eco.births, eco.water = e.get("kills", 0), e.get("births", 0), e.get("water", 90.0)
    new_fish = []
    for d in data.get("fish", []):
        cls = FISH_CLASSES.get(d["cls"])
        if cls is None:
            continue
        f = cls(d["x"], d["y"])
        init_traits(f)
        f.vel = pygame.Vector2(d["vx"], d["vy"])
        f.z, f.hunger, f.health = d["z"], d["hunger"], d["health"]
        f.bravery, f.curious, f.growth, f.adult_z = d["bravery"], d["curious"], d["growth"], d["adult_z"]
        f.name, f.sick, f.sick_t = d["name"], d["sick"], d["sick_t"]
        f.age, f.lifespan, f.sex = d.get("age", f.age), d.get("lifespan", f.lifespan), d.get("sex", f.sex)
        fish_extra_apply(f, d.get("x21"))
        if isinstance(f, LyretailAnthias):
            f.male = f.sex == "M"
            f.base_color = (255, 128, 60) if f.male else (246, 112, 160)
        if f.sick:
            f.spots = [(random.uniform(-1, 1), random.uniform(-0.6, 0.6)) for _ in range(5)]
        new_fish.append(f)
    fishes[:] = new_fish
    load_chem(data.get("chem"))
    relink_friends()
    for p in predators:
        p.hunger = data.get("hunger", {}).get(type(p).__name__, p.hunger)
    journal[:] = [tuple(j) for j in data.get("journal", [])]
    notify("Tank loaded", log=False)



# ---- small panels, points and the clip recorder (shared with the freshwater game) ----
F21 = {}


def f21(kind):
    if "t" not in F21:
        F21["t"] = pygame.font.SysFont("Arial", 26, bold=True)
        F21["h"] = pygame.font.SysFont("Arial", 17, bold=True)
        F21["d"] = pygame.font.SysFont("Arial", 14)
        F21["s"] = pygame.font.SysFont("Arial", 12)
    return F21[kind]


HUD_DIM = (150, 175, 205)
UI21 = {"panel": None, "judge": None, "web": False, "rename": None, "mem": False}
X = {"points": 0, "best_scape": 0, "tours": 0, "blooms": 0, "clips": 0, "memorial": [], "deaths": 0, "owned": [], "goals": [], "weeks": [], "photos": 0, "trims": 0, "cycled": 0,
     "strains": {}, "reqs": 0, "shows": 0, "wins": 0, "show_day": -9, "sound": "AUTO", "cured": 0, "scapes": 0}
REC = {"on": False, "frames": [], "n": 0}
ALB_PATH = os.path.join("screenshots", "album.json")
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aquarium_config.json")


def load_prefs():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return
    ex = data.get("extra")
    if isinstance(ex, dict):
        for k in X:
            if k in ex and type(ex[k]) is type(X[k]):
                X[k] = ex[k]
        GOALS_DONE.update(g for g in X["goals"] if isinstance(g, str))


def save_prefs():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError):
        return   # a broken or half-edited file is never overwritten
    data["extra"] = X
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
    except OSError:
        pass




def begin_panel(w, h, title):
    panel = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(panel, (8, 20, 40, 240), (0, 0, w, h), border_radius=14)
    pygame.draw.rect(panel, (120, 190, 230, 255), (0, 0, w, h), 2, border_radius=14)
    panel.blit(f21("t").render(title, True, (235, 245, 255)), (26, 18))
    return panel


def end_panel(surface, panel, hint="Esc to close"):
    panel.blit(f21("d").render(hint, True, (150, 175, 200)), (26, panel.get_height() - 26))
    dim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    dim.fill((0, 0, 0, 110))
    surface.blit(dim, (0, 0))
    surface.blit(panel, panel.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)))


def txt21(panel, text, x, y, kind="d", col=(200, 215, 232)):
    panel.blit(f21(kind).render(text, True, col), (x, y))


def album_load():
    try:
        with open(ALB_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
        return [a for a in data if isinstance(a, dict) and "file" in a]
    except (OSError, ValueError):
        return []


def album_add(name):
    items = album_load()
    items.append({"file": name, "day": eco.day, "fish": len(fishes), "water": int(eco.water), "when": time.strftime("%Y-%m-%d %H:%M")})
    try:
        with open(ALB_PATH, "w", encoding="utf-8") as fh:
            json.dump(items[-400:], fh)
    except OSError:
        pass


def rec_toggle():
    if REC["on"]:
        rec_stop()
    else:
        REC.update(on=True, frames=[], n=0, every=20)
        notify("Recording a timelapse clip (F12 to stop)", log=False)


def rec_capture(surface):
    if not REC["on"]:
        return
    REC["n"] += 1
    if REC["n"] % REC.get("every", 20):
        return
    w = 480
    h = int(w * SCREEN_HEIGHT / SCREEN_WIDTH)
    small = pygame.transform.smoothscale(surface, (w, h))
    REC["frames"].append((small.get_size(), pygame.image.tostring(small, "RGB")))
    if len(REC["frames"]) >= 400:
        rec_stop()


def _rec_save(name, frames):
    try:
        from PIL import Image
        ims = [Image.frombytes("RGB", sz, raw) for sz, raw in frames]
        ims[0].save(name, save_all=True, append_images=ims[1:], duration=100, loop=0)
    except Exception as err:   # no Pillow, disk full...: the game carries on
        print("timelapse clip not saved:", err)


def rec_stop():
    frames = REC["frames"]
    REC.update(on=False, frames=[], n=0)
    if len(frames) < 4:
        notify("Clip too short to save", log=False)
        return
    import threading
    os.makedirs("screenshots", exist_ok=True)
    name = time.strftime("screenshots/timelapse_%Y%m%d_%H%M%S.gif")
    threading.Thread(target=_rec_save, args=(name, frames), daemon=True).start()
    X["clips"] += 1
    notify(f"Timelapse clip saved: {name}", log=True)
    save_prefs()




# ---------------------------------------------------------------- personalities, friends, rivals, names, life stories, memorial
PERSONAS = ("greedy", "shy", "bossy", "explorer", "calm")
PERSONA_TXT = {"greedy": "first to every meal", "shy": "hides, stays low", "bossy": "shoves other fish about",
               "explorer": "roams the whole reef", "calm": "hard to rattle"}


def lane(frac):
    return WATER_TOP + 30 + frac * (SCREEN_HEIGHT - SAND_HEIGHT - WATER_TOP - 70)


def story(f, text):
    bio = getattr(f, "bio", None)
    if bio is None:
        return
    if len(bio) >= 16:
        del bio[2]
    bio.append((eco.day, text))


def ensure_life(f):
    if hasattr(f, "persona"):
        return
    f.persona = random.choice(PERSONAS)
    if f.persona == "shy":
        f.bravery = min(f.bravery, 0.3)
    elif f.persona == "bossy":
        f.bravery = max(f.bravery, 0.7)
    f.fav = False
    f.friend = f.rival = None
    f.meet = f.mourn = f.rival_t = 0
    f.xt, f.xt_t = None, 0
    f.bio = []
    f.born_day = eco.day - int(f.age // DAY_LENGTH)
    f._sk = f.sick
    f._elder = False
    if not hasattr(f, "hl"):
        f.hl = random.gauss(0.0, 0.35)    # a colour line gene
    if not hasattr(f, "gen"):
        f.gen = 1
    story(f, f"Hatched on day {eco.day}" if f.age < 900 else "Joined the reef")


def fish_life(f):
    """Per-fish extras, run right after prey_social: ageing, personality, friends, rivals, grief."""
    if not hasattr(f, "family") or not f.alive or isinstance(f, Predator):
        return
    ensure_life(f)
    t, pos, pers = eco.t, f.pos, f.persona
    key = (t + f.id) % 30
    if f.life_frac() > 0.8:
        f.max_speed *= 0.82
        if not f._elder:
            f._elder = True
            story(f, "Grew old and slow")
    if f.mourn > 0:
        f.mourn -= 1
        f.max_speed *= 0.6
        f.stress = min(100.0, f.stress + 0.01)
    if f.sick != f._sk:
        f._sk = f.sick
        story(f, f"Fell ill: {DISEASES.get(getattr(f, 'disease', 'ich'), 'a sickness')}" if f.sick else "Recovered")
    if f.sick:
        disease_effects(f)
    if f.growth < 1.0:
        return
    if pers == "greedy" and f.hunger > 20 and t % 3 == 0 and pellets:
        best, bd = None, 380 * 380
        for p in pellets:
            d2 = pos.distance_squared_to(p.pos)
            if d2 < bd:
                best, bd = p, d2
        if best is not None:
            f.apply_force(unit(best.pos - pos) * 0.12)
        f.hunger = min(100.0, f.hunger + 0.012)
    elif pers == "shy":
        lo, hi = lane(0.5), lane(0.92)
        if pos.y < lo:
            f.apply_force(pygame.Vector2(0, (lo - pos.y) * 0.002))
    elif pers == "calm":
        f.fear *= 0.985
        f.stress = max(0.0, f.stress - 0.02)
    elif pers == "explorer":
        if f.xt is None or f.xt_t <= 0:
            if random.random() < 0.004:
                f.xt = pygame.Vector2(random.uniform(80, SCREEN_WIDTH - 80), random.uniform(WATER_TOP + 60, SCREEN_HEIGHT - SAND_HEIGHT - 40))
                f.xt_t = 420
        else:
            f.xt_t -= 1
            d = f.xt - pos
            if d.length_squared() < 3600:
                f.xt_t = 0
            else:
                f.apply_force(unit(d) * 0.03)
    if pers == "bossy" and key == 0:
        for o in fishes:
            if o is f or not hasattr(o, "persona") or o.growth < 1.0:
                continue
            if pos.distance_squared_to(o.pos) < 6400:
                if o.persona == "bossy" and f.rival is None and o.rival is None and random.random() < 0.25:
                    f.rival, o.rival = o, f
                    f.rival_t = o.rival_t = 3600
                    story(f, f"Fell out with {o.name}")
                    story(o, f"Fell out with {f.name}")
                elif o is not f.friend and o is not f.partner and o.persona != "bossy":
                    o.apply_force(unit(o.pos - pos) * 0.5)
                    o.stress = min(100.0, o.stress + 0.8)
                break
    r = f.rival
    if r is not None:
        f.rival_t -= 1
        if f.rival_t <= 0 or not r.alive or r.rival is not f:
            f.rival = None
        else:
            d = r.pos - pos
            if d.length_squared() < 180 * 180:
                f.apply_force(unit(d) * 0.03 * (1 if f.bravery >= r.bravery else -1))
                f.stress = min(100.0, f.stress + 0.01)
    fr = f.friend
    if fr is not None:
        if not fr.alive:
            f.friend = None
        else:
            d = fr.pos - pos
            dist = d.length()
            if dist > 120:
                f.apply_force(d / dist * min(0.02, 0.0001 * (dist - 120)))
    elif key == 1:
        near = None
        for o in fishes:
            if (o is not f and type(o) is type(f) and getattr(o, "friend", 1) is None and o.growth >= 1.0 and o is not f.rival
                    and o is not f.partner and pos.distance_squared_to(o.pos) < 8100):
                near = o
                break
        if near is not None:
            f.meet += 30
            if f.meet >= 1200:
                f.friend, near.friend = near, f
                f.meet = near.meet = 0
                story(f, f"Became friends with {near.name}")
                story(near, f"Became friends with {f.name}")
                notify(f"{f.name} and {near.name} have become friends", log=False)
        else:
            f.meet = max(0, f.meet - 15)


def record_death(f, cause=None):
    if not hasattr(f, "persona"):
        return
    X["deaths"] += 1
    if cause is None:
        if f.sick:
            cause = "illness"
        elif f.age >= f.lifespan * 0.95:
            cause = "old age"
        elif f.hunger >= 98:
            cause = "hunger"
        elif eco.water < 40:
            cause = "poor water"
        else:
            cause = "unknown causes"
    if f.growth < 1.0 and not f.fav:
        return    # fry come and go; the memorial is for grown fish
    story(f, f"Died: {cause}")
    X["memorial"].append({"name": f.name, "cls": nice_name(f), "days": max(1, int(f.age // DAY_LENGTH)), "cause": cause,
                          "day": eco.day, "persona": f.persona,
                          "note": f.bio[-2][1] if len(f.bio) > 1 else ""})
    del X["memorial"][:-80]
    fr = f.friend
    if fr is not None and fr.alive and fr is not f:
        fr.friend = None
        fr.mourn = 2400
        story(fr, f"Mourned {f.name}")
        add_emote(fr, "..")
        notify(f"{fr.name} is mourning {f.name}", log=False)
    if f.rival is not None:
        f.rival.rival = None
    save_prefs()


def fish_extra(f):
    ensure_life(f)
    return {"persona": f.persona, "fav": f.fav, "bio": f.bio[-16:], "born": f.born_day,
            "friend": f.friend.name if f.friend is not None else None, "hl": f.hl, "gen": f.gen,
            "disease": getattr(f, "disease", "ich")}


def fish_extra_apply(f, d):
    if not isinstance(d, dict):
        return
    try:
        ensure_life(f)
        if d.get("persona") in PERSONAS:
            f.persona = d["persona"]
        bio = [tuple(b) for b in d.get("bio", []) if isinstance(b, (list, tuple)) and len(b) == 2]
        if bio:
            f.bio = bio
        f.fav = bool(d.get("fav"))
        f.born_day = int(d.get("born", f.born_day))
        f._friend_name = d.get("friend")
        f.gen = int(d.get("gen", 1))
        if "hl" in d:
            f.hl = clamp(float(d["hl"]), -2.4, 2.4)
        if d.get("disease") in DISEASES:
            f.disease = d["disease"]
    except (TypeError, ValueError):
        pass


def relink_friends():
    by = {f.name: f for f in fishes if hasattr(f, "persona")}
    for f in fishes:
        nm = getattr(f, "_friend_name", None)
        if nm and nm in by and by[nm] is not f:
            f.friend = by[nm]


def life_event(e):
    """Rename typing, F2 social web, F6 rename, F7 star, F8 story / memorial. True when the event was used."""
    u = UI21
    if e.type == pygame.MOUSEBUTTONDOWN:
        return u["panel"] == "story" or u["rename"] is not None
    if e.type != pygame.KEYDOWN:
        return False
    k = e.key
    if u["rename"] is not None:
        f = eco.selected
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            nm = u["rename"].strip()
            if nm and f is not None:
                story(f, f"Renamed from {f.name} to {nm}")
                f.name = nm
                notify(f"Renamed to {nm}", log=False)
            u["rename"] = None
        elif k == pygame.K_ESCAPE:
            u["rename"] = None
        elif k == pygame.K_BACKSPACE:
            u["rename"] = u["rename"][:-1]
        elif getattr(e, "unicode", "") and e.unicode.isprintable() and len(u["rename"]) < 14:
            u["rename"] += e.unicode
        return True
    if u["panel"] == "story":
        if k == pygame.K_ESCAPE:
            u["panel"] = None
            return True
        if k == pygame.K_m:
            u["mem"] = not u["mem"]
            return True
    if k == pygame.K_F2:
        u["web"] = not u["web"]
        notify("Social web: " + ("ON (green friends, red rivals)" if u["web"] else "OFF"), log=False)
    elif k == pygame.K_F6:
        f = eco.selected
        if f is not None and hasattr(f, "persona"):
            u["rename"] = ""
        else:
            notify("Select a fish first (Shift-click), then press F6 to rename it", log=False)
    elif k == pygame.K_F7:
        f = eco.selected
        if f is not None and hasattr(f, "persona"):
            f.fav = not f.fav
            notify(f"{f.name} {'is now a favourite' if f.fav else 'is no longer a favourite'}", log=False)
        else:
            notify("Select a fish first (Shift-click), then press F7 to star it", log=False)
    elif k == pygame.K_F8:
        u["panel"] = None if u["panel"] == "story" else "story"
    else:
        return False
    return True


def draw_social(surface):
    """Under the glass: algae, sick-fish marks, favourite stars and the social web."""
    draw_algae_world(surface)
    for f in fishes:
        if not hasattr(f, "persona"):
            continue
        x, y = int(f.pos.x), int(f.pos.y)
        d = getattr(f, "disease", "ich")
        if f.sick and d == "finrot":
            ang = math.atan2(f.vel.y, f.vel.x) + math.pi if f.vel.length_squared() > 0.01 else math.pi
            for k in range(4):
                a = ang + (k - 1.5) * 0.35
                r0, r1 = 24 * f.z, 36 * f.z
                pygame.draw.line(surface, (150, 40, 44), (x + math.cos(a) * r0, y + math.sin(a) * r0 * 0.6),
                                 (x + math.cos(a) * r1, y + math.sin(a) * r1 * 0.6), 2)
        elif f.sick and d == "velvet":
            for ox, oy in f.spots:
                pygame.draw.circle(surface, (226, 196, 96), (int(x + ox * 36 * f.z), int(y + oy * 36 * f.z)), 1)
        if f.fav:
            sx, sy = x, y - int(38 * max(f.z, 0.5)) - 22
            pts = []
            for i in range(10):
                r = 7 if i % 2 == 0 else 3
                a = -math.pi / 2 + i * math.pi / 5
                pts.append((sx + math.cos(a) * r, sy + math.sin(a) * r))
            pygame.draw.polygon(surface, (255, 220, 90), pts)
    if UI21["web"]:
        for f in fishes:
            if not hasattr(f, "persona"):
                continue
            if f.friend is not None and f.friend.alive and id(f) < id(f.friend):
                pygame.draw.line(surface, (110, 235, 150), f.pos, f.friend.pos, 2)
            if f.rival is not None and f.rival.alive and id(f) < id(f.rival):
                pygame.draw.line(surface, (255, 100, 90), f.pos, f.rival.pos, 2)
            if f.mourn > 0:
                pygame.draw.circle(surface, (150, 160, 230), (int(f.pos.x), int(f.pos.y)), int(30 * f.z) + 6, 1)
            if f.friend is not None or f.rival is not None or f.fav or f is eco.selected:
                lab = f21("s").render(f"{f.name} - {f.persona}", True, (235, 245, 255))
                surface.blit(lab, lab.get_rect(midtop=(int(f.pos.x), int(f.pos.y + 26 * max(f.z, 0.5)))))


def draw_persona_card(surface):
    f = eco.selected
    if f is None or not eco.show_hud or not hasattr(f, "persona") or isinstance(f, Predator):
        return
    lines = [(("* " if f.fav else "") + f.persona.upper() + ": " + PERSONA_TXT[f.persona], (255, 232, 140))]
    if f.friend is not None:
        lines.append((f"friend: {f.friend.name}", (130, 235, 160)))
    if f.rival is not None:
        lines.append((f"rival: {f.rival.name}", (255, 130, 120)))
    if f.mourn > 0:
        lines.append(("grieving a lost friend", (170, 180, 240)))
    if f.sick:
        lines.append((DISEASES.get(getattr(f, "disease", "ich"), "sick"), (255, 160, 130)))
    lines.append((gene_text(f), HUD_DIM))
    lines.append(("F6 rename  F7 star  F8 story", HUD_DIM))
    font = hud_font()
    panel = make_panel(250, 14 + 16 * len(lines))
    for i, (txt, col) in enumerate(lines):
        panel.blit(font.render(txt[:40], True, col), (10, 7 + 16 * i))
    surface.blit(panel, (12, 188 + 156 + 6))


def draw_life_panels(surface):
    if UI21["rename"] is not None and eco.selected is not None:
        sf = f21("h").render(f"Rename {eco.selected.name}:  {UI21['rename']}_", True, (255, 240, 150))
        box = pygame.Rect(0, 0, max(380, sf.get_width() + 40), 44)
        box.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT - 120)
        pygame.draw.rect(surface, (8, 20, 40), box, border_radius=10)
        pygame.draw.rect(surface, (120, 190, 230), box, 2, border_radius=10)
        surface.blit(sf, sf.get_rect(center=box.center))
    if UI21["panel"] != "story":
        return
    f = eco.selected if (eco.selected is not None and hasattr(eco.selected, "persona")) else None
    if f is not None and not UI21["mem"]:
        panel = begin_panel(760, 150 + 24 * max(1, len(f.bio)), f"{f.name} the {nice_name(f)}")
        txt21(panel, f"{f.persona}  -  {PERSONA_TXT[f.persona]}  -  {f.life_stage()}  -  born day {f.born_day}", 26, 56)
        txt21(panel, gene_text(f), 26, 74, "d", HUD_DIM)
        for i, (day, text) in enumerate(f.bio):
            txt21(panel, f"Day {day}", 26, 100 + 24 * i, "h", (255, 232, 140))
            txt21(panel, text, 110, 102 + 24 * i)
        end_panel(surface, panel, "Esc to close   M: memorial of lost fish")
    else:
        mem = X["memorial"][-14:][::-1]
        panel = begin_panel(860, 110 + 30 * max(1, len(mem)), f"Memorial   {len(X['memorial'])} remembered")
        if not mem:
            txt21(panel, "Nobody has been lost yet.", 26, 70)
        for i, m in enumerate(mem):
            y = 70 + 30 * i
            txt21(panel, f"{m['name']} the {m['cls']}", 26, y, "h", (255, 232, 140))
            txt21(panel, f"lived {m['days']} days, {m['persona']}  -  {m['cause']} (day {m['day']})", 300, y + 2)
        end_panel(surface, panel, "Esc to close   (select a fish and press F8 for its story)")



# ---------------------------------------------------------------- water chemistry, the equipment shop, goals, the dashboard
CHEM = {"nh3": 0.0, "no2": 0.0, "no3": 6.0, "ph": 8.2, "b1": 1.0, "b2": 1.0, "done": True}
WARN = set()
DASH = {k: [] for k in ("pop", "water", "births", "deaths", "no3", "ph")}
WEEK = {"day": 1, "births": 0, "deaths": 0, "water": []}
GOALS_DONE = set()
SHOP = [("skimmer", "Protein skimmer", 30, "Pulls waste out of the water: the water stays fresher and the filter bacteria cope better"),
        ("refugium", "Algae refugium", 40, "A tub of macroalgae that eats nitrate all day long"),
        ("starter", "Bacteria starter", 12, "Reseeds both filter colonies after a water change or a clean-out (buy again any time)"),
        ("shrimp", "Cleaner shrimp x2", 15, "Two more shrimp for the reef (buy again any time)")]
REPEAT = ("starter", "shrimp")


def chem_tick():
    c = CHEM
    n = sum(1 for f in fishes if hasattr(f, "family"))
    resting = sum(1 for p in pellets if p.pos.y >= ground_y(p.pos.x) - 6)
    c["nh3"] += 0.00015 * n + 0.0004 * resting
    fl = 0.7 + (0.3 if "skimmer" in X["owned"] else 0.0)
    floor = 0.55 if c["done"] else 0.02
    c["b1"] = clamp(c["b1"] * (1.002 if c["nh3"] > 0.05 else 0.99995), floor, 1.0)
    c["b2"] = clamp(c["b2"] * (1.002 if c["no2"] > 0.05 else 0.99995), floor, 1.0)
    k1 = min(c["nh3"], 0.012 * c["b1"] * fl)
    c["nh3"] -= k1
    c["no2"] += k1
    k2 = min(c["no2"], 0.012 * c["b2"] * fl)
    c["no2"] -= k2
    c["no3"] += k2 * 15
    c["no3"] = max(0.0, c["no3"] - 0.0004 * len(plants) - (0.06 if "refugium" in X["owned"] else 0.0))
    c["nh3"] = min(8.0, c["nh3"])
    c["no2"] = min(8.0, c["no2"])
    c["no3"] = min(200.0, c["no3"])
    c["ph"] += ((8.25 - 0.004 * c["no3"]) - c["ph"]) * 0.02
    tox = max(0.0, c["nh3"] - 0.4) + 0.8 * max(0.0, c["no2"] - 0.5) + 0.01 * max(0.0, c["no3"] - 80)
    if tox > 0:
        eco.water = clamp(eco.water - 0.12 * tox, 0.0, 100.0)
        for f in fishes:
            if hasattr(f, "stress"):
                f.stress = min(100.0, f.stress + 0.3 * tox)
        if "tox" not in WARN:
            WARN.add("tox")
            notify("Ammonia / nitrite / nitrate is high: do a water change (W), check the test kit (;)", log=False)
    elif c["nh3"] < 0.2 and c["no2"] < 0.3:
        WARN.discard("tox")


def chem_water_change():
    for k, v in (("nh3", 0.6), ("no2", 0.6), ("no3", 0.65)):
        CHEM[k] *= v
    CHEM["ph"] += (8.2 - CHEM["ph"]) * 0.4
    for i in range(GLASS_COLS):
        HAIR[i] *= 0.9


def buy_item(i):
    if not 0 <= i < len(SHOP):
        return
    iid, name, cost, _ = SHOP[i]
    if iid not in REPEAT and iid in X["owned"]:
        notify(f"You already own the {name}", log=False)
        return
    if X["points"] < cost:
        notify(f"The {name} costs {cost} points (you have {X['points']})", log=False)
        return
    if iid == "shrimp":
        if len(shimps) >= 40:
            notify("The reef has all the shrimp it can use", log=False)
            return
        shimps.extend(TinyShrimp() for _ in range(2))
    elif iid == "starter":
        CHEM["b1"] = CHEM["b2"] = 1.0
        CHEM["nh3"] *= 0.5
    else:
        X["owned"].append(iid)
    X["points"] -= cost
    play_sfx("chime", 0.6)
    notify(f"Bought: {name}", log=True)
    save_prefs()


def shop_tick():
    if "skimmer" in X["owned"]:
        eco.water = min(100.0, eco.water + 0.04)


def dash_sample():
    DASH["pop"].append(len(fishes))
    DASH["water"].append(eco.water)
    DASH["births"].append(eco.births)
    DASH["deaths"].append(X["deaths"])
    DASH["no3"].append(CHEM["no3"])
    DASH["ph"].append(CHEM["ph"])
    for v in DASH.values():
        del v[:-240]
    WEEK["water"].append(eco.water)


def week_tick():
    if "init" not in WEEK:
        WEEK.update(init=True, day=eco.day, births=eco.births, deaths=X["deaths"])
    if eco.day - WEEK["day"] < 7:
        return
    w = WEEK["water"]
    summary = {"week": len(X["weeks"]) + 1, "fish": len(fishes), "births": eco.births - WEEK["births"],
               "deaths": X["deaths"] - WEEK["deaths"], "water": int(sum(w) / len(w)) if w else int(eco.water), "day": eco.day}
    X["weeks"].append(summary)
    del X["weeks"][:-8]
    WEEK.update(day=eco.day, births=eco.births, deaths=X["deaths"], water=[])
    notify(f"Week {summary['week']} summary is ready (press /)", log=True)
    save_prefs()


GOALS = [
    ("first_fry", "First fry", "A clutch hatches", lambda: eco.births >= 1),
    ("boom", "Baby boom", "Have 8 youngsters at once", lambda: sum(1 for f in fishes if getattr(f, "growth", 1.0) < 1.0) >= 8),
    ("week", "Week one", "Reach day 7", lambda: eco.day >= 7),
    ("pairs", "Reef romance", "Two fish pair up", lambda: any(getattr(f, "partner", None) is not None for f in fishes)),
    ("friends", "Best friends", "Two fish become friends (F2 shows the web)", lambda: any(getattr(f, "friend", None) is not None for f in fishes)),
    ("memorial", "Gone but remembered", "A grown fish is added to the memorial (F8)", lambda: len(X["memorial"]) >= 1),
    ("crystal", "Crystal reef", "Water 90+ on day 3 or later", lambda: eco.day >= 3 and eco.water >= 90),
    ("diverse", "Diverse reef", "Ten species in the tank", lambda: len({type(f).__name__ for f in fishes}) >= 10),
    ("photog", "Photographer", "Take a photo (P)", lambda: X["photos"] >= 1),
    ("planter", "Reef gardener", "Redesign the reef in planting mode (Home)", lambda: LAYOUT["custom"]),
    ("designer", "Award-winning scape", "Score 90 or more with the judge", lambda: X["best_scape"] >= 90),
    ("tour", "Director", "Film a reef tour (PgDn)", lambda: X["tours"] >= 1),
    ("bloom", "In bloom", "See an anemone spawn or an anubias flower", lambda: X["blooms"] >= 1),
    ("prune", "Green thumb", "Prune an overgrown plant (D, TRIM)", lambda: X["trims"] >= 1),
    ("clip", "Time traveller", "Record a timelapse clip (F12)", lambda: X["clips"] >= 1),
    ("shopper", "First purchase", "Buy something from the shop (,)", lambda: len(X["owned"]) >= 1),
    ("strain", "Own strain", "Breed a third-generation fish", lambda: any(getattr(f, "gen", 1) >= 3 for f in fishes)),
    ("book", "Strain collector", "Record 5 strains (Tab)", lambda: len(X["strains"]) >= 5),
    ("request", "Special order", "Fill a breeding request", lambda: X["reqs"] >= 1),
    ("show", "Show ring", "Place at the genetic show (F4)", lambda: X["wins"] >= 1),
    ("doctor", "Reef doctor", "Cure a sick fish with medicine (U)", lambda: X["cured"] >= 1),
    ("scaper", "Aquascaper", "Apply an aquascape preset (.)", lambda: X.get("scapes", 0) >= 1),
    ("algae", "Clean sweep", "Hair algae under 5% on day 3 or later", lambda: eco.day >= 3 and sum(HAIR) / GLASS_COLS < 0.05),
]


def check_goals():
    for gid, title, desc, fn in GOALS:
        if gid in GOALS_DONE:
            continue
        try:
            ok = bool(fn())
        except Exception:
            ok = False
        if ok:
            GOALS_DONE.add(gid)
            X["goals"] = sorted(GOALS_DONE)
            X["points"] += 3
            notify(f"Goal unlocked: {title}  (+3 points)")
            play_sfx("chime", 0.5)
            save_prefs()


def reef_update():
    """Called every frame while the reef is running."""
    t = eco.t
    if t % 60 == 0:
        chem_tick()
        algae_tick()
        shop_tick()
    if t % 30 == 0:
        sound_tick()
    request_tick()
    if t % 600 == 0:
        dash_sample()
        week_tick()
        check_goals()


def save_chem():
    d = dict(CHEM)
    d["hair"] = [round(h, 3) for h in HAIR]
    d["req"] = REQ["cur"]
    d["req_next"] = REQ["next"]
    return d


def load_chem(d):
    if not isinstance(d, dict):
        return
    h = d.get("hair")
    if isinstance(h, list) and len(h) == GLASS_COLS:
        HAIR[:] = [clamp(float(v)) for v in h]
    r = d.get("req")
    REQ["cur"] = r if isinstance(r, dict) and "cls" in r and "text" in r else None
    if REQ["cur"]:
        REQ["cur"]["swatch"] = tuple(REQ["cur"].get("swatch", (150, 190, 220)))
    REQ["next"] = int(d.get("req_next", 2))
    for k in CHEM:
        v = d.get(k)
        if isinstance(CHEM[k], bool):
            if isinstance(v, bool):
                CHEM[k] = v
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            CHEM[k] = type(CHEM[k])(v)



# ---------------------------------------------------------------- genes, strains, breeding requests, the genetic show
DISEASES = {"ich": "marine white spot", "velvet": "velvet (gold dust)", "finrot": "fin rot"}
FIN_NAMES = ("round", "delta", "long")
REQ = {"cur": None, "next": 2}
SHOWR = {"rows": [], "day": 0}
MED = {"cd": 0}
ALGAE_EATERS = ("YellowTang", "RegalTang")
GLASS_COLS = 40
HAIR = [0.0] * GLASS_COLS


def pick_disease(f):
    w = {"ich": 6 if CHEM["no3"] > 40 else 2,
         "finrot": 6 if (eco.water < 55 or CHEM["nh3"] > 0.4) else 1,
         "velvet": 6 if f.stress > 45 else 2}
    return random.choices(list(w), list(w.values()))[0]


def disease_effects(f):
    d = getattr(f, "disease", "ich")
    if "skimmer" in X["owned"]:
        f.sick_t -= 0.25
    if d == "ich":
        if eco.water < 60:
            f.sick_t += 0.15
        elif eco.water >= 85:
            f.sick_t -= 0.3
    elif d == "velvet":
        if f.stress > 50:
            f.sick_t += 0.2
        elif eco.water >= 85:
            f.sick_t -= 0.5      # calm fish in clean water throw it off sooner
    elif d == "finrot":
        if eco.water >= 80 and CHEM["nh3"] < 0.3:
            f.sick_t -= 0.6      # clean water lets the fins regrow
        elif eco.water < 50:
            f.sick_t += 0.25


def medicine():
    if MED["cd"] > eco.t:
        notify("The medicine has not worn off yet", log=False)
        return
    sick = [f for f in fishes if getattr(f, "sick", False)]
    if not sick:
        notify("Nobody is sick", log=False)
        return
    MED["cd"] = eco.t + 1800
    for f in sick:
        f.sick_t -= 700
        if f.sick_t <= 0:
            f.sick, f.sick_t = False, 0
            X["cured"] += 1
            story(f, "Cured with medicine")
    play_sfx("bubble")
    notify(f"Medicine dosed: {len(sick)} sick fish treated", log=True)


def record_strain(kid, born=False):
    key = f"{type(kid).__name__}|{kid.gene_key[0]}|{kid.gene_key[1]}"
    new = key not in X["strains"]
    rec = X["strains"].setdefault(key, [kid.gen, 0])
    rec[0] = max(rec[0], kid.gen)
    if born:
        rec[1] += 1
        if new:
            notify(f"New {nice_name(kid)} strain recorded (Tab)", log=False)
            save_prefs()


def inherit_line(kid, parents):
    """The colour line is passed down; breeding the same shift again builds a strain."""
    try:
        m, f = parents
    except (TypeError, ValueError):
        return
    kid.hl = clamp((getattr(m, "hl", 0.0) + getattr(f, "hl", 0.0)) / 2 + random.gauss(0, 0.45), -2.4, 2.4)
    kid.gen = max(getattr(m, "gen", 1), getattr(f, "gen", 1)) + 1
    record_strain(kid, True)


def gene_text(f):
    return f"colour line {f.gene_key[0]:+d}   gen {getattr(f, 'gen', 1)}"


def class_color(cls):
    h = (sum(ord(c) * (i + 3) for i, c in enumerate(cls.__name__)) % 100) / 100.0
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(h, 0.6, 0.9)
    return (int(r * 255), int(g * 255), int(b * 255))


def hue_word(h):
    return ("much " if abs(h) > 1 else "") + ("greener/bluer" if h > 0 else "redder")


def new_request():
    oth = sorted({type(f) for f in fishes if hasattr(f, "hl") and not isinstance(f, Predator)
                  and sum(1 for g in fishes if type(g) is type(f)) >= 2}, key=lambda c: c.__name__)
    if not oth:
        return None
    c = random.choice(oth)
    h = random.choice((-1, 1, -1, 1, 2, -2))
    return {"cls": c.__name__, "hue": h, "reward": 6 * abs(h), "text": f"{nice_name(c)} line shifted {hue_word(h)}",
            "swatch": hue_shift(class_color(c), h), "due": eco.day + 10}


def req_match(r):
    for f in fishes:
        if (type(f).__name__ != r["cls"] or not hasattr(f, "persona") or f.growth < 1.0 or getattr(f, "gen", 1) < 2
                or f.sick or not f.alive):
            continue
        if f.gene_key[0] * (1 if r["hue"] > 0 else -1) < abs(r["hue"]):
            continue
        return f
    return None


def request_tick():
    r = REQ["cur"]
    if r is None:
        if eco.day >= REQ["next"] and eco.t % 300 == 0:
            REQ["cur"] = new_request()
            if REQ["cur"]:
                notify("New breeding request: " + REQ["cur"]["text"], log=False)
            else:
                REQ["next"] = eco.day + 1
        return
    if eco.t % 120:
        return
    f = req_match(r)
    if f is not None:
        X["points"] += r["reward"]
        X["reqs"] += 1
        story(f, f"Filled a breeding request (+{r['reward']} points)")
        notify(f"Request done with {f.name}! +{r['reward']} points", log=True)
        play_sfx("chime", 0.6)
        REQ["cur"], REQ["next"] = None, eco.day + 1
        save_prefs()
    elif eco.day > r["due"]:
        notify("The breeding request expired", log=False)
        REQ["cur"], REQ["next"] = None, eco.day + 2


def show_score(f):
    s = 8.0 * abs(f.gene_key[0]) + 3.0 * (getattr(f, "gen", 1) - 1)
    s += 0.12 * f.health + 0.06 * max(0.0, 100.0 - f.hunger) - 0.05 * f.stress
    if f.sick:
        s -= 10.0
    return max(0.0, s)


def run_show():
    if eco.day - X["show_day"] < 3:
        notify(f"The next genetic show is in {3 - (eco.day - X['show_day'])} day(s)", log=False)
        return False
    mine = sorted((f for f in fishes if hasattr(f, "persona") and f.growth >= 1.0 and not f.sick and f.alive and not isinstance(f, Predator)),
                  key=show_score, reverse=True)[:3]
    if not mine:
        notify("No healthy adult fish to enter", log=False)
        return False
    pool = [(show_score(f), f.name, f) for f in mine]
    lvl = 18 + 4 * min(X["wins"], 6)
    for i in range(3):
        pool.append((random.uniform(lvl - 10, lvl + 14), "Rival " + random.choice(FISH_NAMES), None))
    pool.sort(key=lambda r: r[0], reverse=True)
    SHOWR["rows"] = [(sc, nm, f is not None) for sc, nm, f in pool]
    SHOWR["day"] = eco.day
    X["show_day"] = eco.day
    X["shows"] += 1
    prize = {0: 25, 1: 15, 2: 8}
    won = 0
    for rank, (sc, nm, f) in enumerate(pool[:3]):
        if f is not None:
            won += prize[rank]
            story(f, f"Placed #{rank + 1} at the genetic show")
            if rank == 0:
                X["wins"] += 1
    X["points"] += won
    notify(f"Genetic show: {won} points won" if won else "Genetic show: no placings this time", log=True)
    play_sfx("chime", 0.6)
    save_prefs()
    return True


# ---------------------------------------------------------------- aquascape presets
SCAPES_PATH = "aquarium_scapes.json"
SCAPE_BUILTIN = [
    ("Reef wall", 11, [("ROCK", .12), ("CORAL", .20), ("ROCK", .30), ("CORAL", .40), ("SEAFAN", .50), ("ROCK", .62), ("CORAL", .72), ("SEAFAN", .84), ("ANEMONE", .92)]),
    ("Kelp forest", 23, [("KELP", .10), ("KELP", .18), ("KELP", .28), ("KELP", .36), ("SEAGRASS", .46), ("KELP", .60), ("KELP", .70), ("KELP", .82), ("ROCK", .52)]),
    ("Lagoon", 37, [("SEAGRASS", .10), ("SEAGRASS", .22), ("SEAGRAPES", .32), ("POT", .48), ("SEAGRASS", .62), ("SEAGRAPES", .74), ("ANEMONE", .86)]),
    ("Wreck dive", 53, [("SHIP", .45), ("ROCK", .20), ("CORAL", .28), ("SEAFAN", .68), ("KELP", .82), ("CAVE", .12), ("SEAGRASS", .92)])]
SCAPE_PLACEABLE = ("ROCK", "CORAL", "ANEMONE", "KELP", "SEAGRASS", "SEAFAN", "SEAGRAPES", "CAVE", "POT", "SHIP", "BRIDGE")


def load_user_scapes():
    try:
        with open(SCAPES_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
        return [sc for sc in data if isinstance(sc, dict) and "name" in sc and "seed" in sc and isinstance(sc.get("placed"), list)]
    except (OSError, ValueError):
        return []


def all_scapes():
    out = []
    for name, seed, items in SCAPE_BUILTIN:
        out.append({"name": name, "seed": seed, "placed": [[k, int(fr * SCREEN_WIDTH), 0.9] for k, fr in items]})
    return out + load_user_scapes()[-5:]


def apply_scape(sc):
    rebuild_world(int(sc["seed"]))
    placed.clear()
    if isinstance(sc.get("layout"), dict):
        layout_apply(sc["layout"])
        PM["rocks_dirty"] = True
        pm_finalize()
    else:
        for k, x, z in sc["placed"]:
            if k in SCAPE_PLACEABLE:
                place_decor(k, float(x), float(z))
    build_cover()
    X["scapes"] = X.get("scapes", 0) + 1
    notify(f"Aquascape: {sc['name']}", log=True)
    save_prefs()


def save_scape():
    mine = load_user_scapes()
    mine.append({"name": f"My scape {len(mine) + 1}", "seed": world_seed, "placed": [[k, x, z] for k, x, z, _ in placed]})
    if LAYOUT["custom"]:
        mine[-1]["layout"] = layout_snapshot()
    try:
        with open(SCAPES_PATH, "w", encoding="utf-8") as fh:
            json.dump(mine[-20:], fh)
        notify(f"Saved as {mine[-1]['name']}", log=False)
    except OSError as err:
        notify(f"Could not save the scape: {err}", log=False)


# ---------------------------------------------------------------- hair algae on the reef floor
def algae_tick():
    lit = 1.0 - 0.8 * eco.night
    feed = 0.25 + clamp(CHEM["no3"] / 40.0, 0.0, 2.0)
    rate = 0.004 * lit * feed
    for _ in range(2):
        i = random.randrange(GLASS_COLS)
        HAIR[i] = min(1.0, HAIR[i] + rate * random.random() * 3)
        if HAIR[i] > 0.4:
            j = i + random.choice((-1, 1))
            if 0 <= j < GLASS_COLS:
                HAIR[j] = min(1.0, HAIR[j] + 0.01)

    def col(x):
        return max(0, min(GLASS_COLS - 1, int(x / SCREEN_WIDTH * GLASS_COLS)))
    low = SCREEN_HEIGHT - SAND_HEIGHT - 90
    for sh in shimps:
        if sh.pos.y > low:
            HAIR[col(sh.pos.x)] = max(0.0, HAIR[col(sh.pos.x)] - 0.01)
    for cr in crawlers:
        HAIR[col(cr.x)] = max(0.0, HAIR[col(cr.x)] - 0.02)
    for f in fishes:
        if type(f).__name__ in ALGAE_EATERS and f.pos.y > low - 60:
            HAIR[col(f.pos.x)] = max(0.0, HAIR[col(f.pos.x)] - 0.012)
    avg = sum(HAIR) / GLASS_COLS
    if avg > 0.3 and "hair" not in WARN:
        WARN.add("hair")
        notify("Hair algae is spreading: tangs, shrimp and urchins graze it; less nitrate helps", log=False)
    elif avg < 0.12:
        WARN.discard("hair")


def draw_algae_world(surface):
    clk = eco.t * 0.03
    for i in range(GLASS_COLS):
        hv = HAIR[i]
        if hv < 0.12:
            continue
        x = (i + 0.5) * SCREEN_WIDTH / GLASS_COLS
        y = ground_y(x)
        for k in range(int(hv * 6) + 2):
            h = 22 + hv * 70 + k * 5
            bx = x + (k - 2) * 6
            pts = [(bx + math.sin(clk + i + k + j * 0.7) * j * 2.0, y + 4 - h * j / 5) for j in range(6)]
            pygame.draw.lines(surface, (126 + 24 * (k % 2), 176, 70), False, pts, 3)
            pygame.draw.lines(surface, (170, 206, 96), False, pts, 1)


# ---------------------------------------------------------------- reef soundscape: surf, snapping shrimp, a low hum
SND21 = {"ready": False, "chan": [], "snd": [], "cur": [0.0, 0.0, 0.0]}


def build_soundscape():
    SND21["ready"] = True
    if pygame.mixer.get_init() is None:
        return
    try:
        import numpy as np
        freq, _, chans = pygame.mixer.get_init()
        n = freq * 4
        t = np.arange(n) / freq
        rng = np.random.default_rng(5)

        def mk(a):
            a = (np.clip(a, -1, 1) * 9000).astype(np.int16)
            if chans > 1:
                a = np.repeat(a[:, None], chans, axis=1)
            return pygame.mixer.Sound(buffer=np.ascontiguousarray(a).tobytes())
        surf = np.convolve(rng.standard_normal(n), np.ones(60) / 60, "same") * 4.0 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t))
        snap = np.zeros(n)
        for pos in rng.integers(0, n - 200, 90):
            snap[pos:pos + 120] += rng.standard_normal(120) * np.exp(-np.arange(120) / 18.0) * 0.8
        hum = np.sin(2 * np.pi * 55 * t) * 0.14 + np.sin(2 * np.pi * 110 * t) * 0.05 + np.convolve(rng.standard_normal(n), np.ones(300) / 300, "same") * 6
        pygame.mixer.set_reserved(3)
        SND21["snd"] = [mk(surf), mk(snap), mk(hum)]
        SND21["chan"] = [pygame.mixer.Channel(i) for i in range(3)]
        for ch, snd in zip(SND21["chan"], SND21["snd"]):
            ch.set_volume(0.0)
            ch.play(snd, loops=-1)
    except Exception as err:
        print("soundscape unavailable:", err)
        SND21["chan"] = []


def sound_tick():
    on = X["sound"] == "AUTO"
    if on and not SND21["ready"]:
        build_soundscape()
    if not SND21["chan"]:
        return
    surge = eco.event == "CURRENT SURGE"
    night = clamp((eco.night - 0.2) / 0.6)
    target = [0.45 if surge else 0.12, 0.3 * night + 0.08, 0.14 * (1.0 - 0.3 * night)]
    master = 0.0 if (is_muted or not on) else 0.8
    for i, ch in enumerate(SND21["chan"]):
        SND21["cur"][i] += (target[i] * master - SND21["cur"][i]) * 0.15
        try:
            ch.set_volume(max(0.0, SND21["cur"][i]))
        except pygame.error:
            pass


def cycle_sound():
    X["sound"] = "OFF" if X["sound"] == "AUTO" else "AUTO"
    notify("Soundscape: " + X["sound"] + ("  (surf, snapping shrimp at night, a low hum)" if X["sound"] == "AUTO" else ""), log=False)
    save_prefs()


def draw_strains_panel(surface):
    items = sorted(X["strains"].items(), key=lambda kv: (-kv[1][0], -kv[1][1]))[:30]
    rows = max(1, (len(items) + 2) // 3)
    panel = begin_panel(1020, 120 + rows * 54, f"Strain book   {len(X['strains'])} recorded")
    if not items:
        txt21(panel, "Breed fish to record colour-line strains here.", 26, 80)
    for i, (key, (best, born)) in enumerate(items):
        cname, gh, gt = key.split("|")
        cls = FISH_CLASSES.get(cname)
        if cls is None:
            continue
        x, y = 26 + (i % 3) * 330, 74 + (i // 3) * 54
        body = hue_shift(class_color(cls), int(gh))
        pygame.draw.polygon(panel, body, [(x + 30, y + 22), (x + 12, y + 4), (x + 12, y + 40)])
        pygame.draw.ellipse(panel, body, (x + 26, y + 12, 44, 20))
        pygame.draw.circle(panel, (20, 20, 20), (x + 62, y + 20), 2)
        txt21(panel, nice_name(cls), x + 84, y + 4, "h", (255, 232, 140) if best >= 4 else (200, 215, 232))
        txt21(panel, f"best gen {best}   bred {born}" + ("   * line" if best >= 4 else ""), x + 84, y + 26, "d", (150, 175, 200))
    end_panel(surface, panel, "Press Tab or Esc to close")


def draw_x2_panels(surface):
    p = UI21["panel"]
    r = REQ["cur"]
    if r and not PM["on"] and eco.show_hud and p is None:
        pygame.draw.circle(surface, r.get("swatch", (150, 190, 220)), (30, SCREEN_HEIGHT - 82), 7)
        surface.blit(f21("d").render(f"REQUEST: {r['text']}   +{r['reward']} pts   {max(0, r['due'] - eco.day)} days left", True, (210, 225, 240)), (44, SCREEN_HEIGHT - 90))
    if p == "strains":
        draw_strains_panel(surface)
    elif p == "show":
        rows = SHOWR["rows"]
        panel = begin_panel(700, 140 + 34 * max(1, len(rows)), f"Genetic show   day {SHOWR['day']}")
        for i, (sc, nm, mine) in enumerate(rows):
            y = 70 + 34 * i
            txt21(panel, f"#{i + 1}", 26, y, "t", (255, 232, 140) if i < 3 else (130, 150, 180))
            txt21(panel, nm, 90, y + 4, "h", (150, 235, 170) if mine else (200, 215, 232))
            txt21(panel, f"{sc:.1f}", 360, y + 4, "h")
            if mine and i < 3:
                txt21(panel, f"+{(25, 15, 8)[i]} points", 460, y + 6, "d", (255, 232, 140))
        txt21(panel, "Score: colour-line shift, generation, health and condition.", 26, 90 + 34 * max(1, len(rows)), "d", HUD_DIM)
        end_panel(surface, panel, "Esc to close   (one show every three reef days)")
    elif p == "scape":
        sc = all_scapes()
        panel = begin_panel(720, 130 + 36 * len(sc), "Aquascapes")
        for i, sp in enumerate(sc):
            y = 70 + 36 * i
            txt21(panel, f"{i + 1}", 26, y, "t", (130, 190, 235))
            txt21(panel, sp["name"], 62, y + 2, "h", (255, 232, 140))
            n = len(sp["layout"]["items"]) if isinstance(sp.get("layout"), dict) else len(sp["placed"])
            txt21(panel, f"{n} pieces" + ("  (yours)" if i >= len(SCAPE_BUILTIN) else "  (preset)"), 260, y + 4, "d", HUD_DIM)
        end_panel(surface, panel, "1-9: replace the layout (your fish stay)   N: save the current layout   Esc: close")


def bar21(panel, x, y, w, frac, col, label, val):
    txt21(panel, label, x, y - 2, "h")
    pygame.draw.rect(panel, (24, 44, 74), (x + 150, y, w, 14), border_radius=5)
    pygame.draw.rect(panel, col, (x + 150, y, max(3, int(w * clamp(frac))), 14), border_radius=5)
    txt21(panel, val, x + 160 + w, y - 1, "d", (210, 225, 240))


def chart21(panel, rect, data, color, title, fmt="{:.0f}"):
    x, y, w, h = rect
    pygame.draw.rect(panel, (14, 34, 60), rect, border_radius=6)
    txt21(panel, title, x + 8, y + 4, "d", (200, 215, 232))
    d = list(data)
    if len(d) >= 2:
        lo, hi = min(d), max(d)
        if hi - lo < 1e-6:
            hi = lo + 1.0
        pts = [(x + 8 + (w - 16) * i / (len(d) - 1), y + h - 10 - (h - 44) * (v - lo) / (hi - lo)) for i, v in enumerate(d)]
        pygame.draw.lines(panel, color, False, pts, 2)
        txt21(panel, fmt.format(d[-1]), x + w - 70, y + 4, "h", color)
        txt21(panel, f"{fmt.format(lo)} - {fmt.format(hi)}", x + 8, y + h - 18, "s", (130, 155, 185))
    else:
        txt21(panel, "collecting data...", x + 8, y + 40, "s", (130, 155, 185))


X_PANEL_KEYS = {pygame.K_COMMA: "shop", pygame.K_SLASH: "dash", pygame.K_SEMICOLON: "test", pygame.K_g: "goals", pygame.K_PAGEUP: "album",
                pygame.K_TAB: "strains", pygame.K_F4: "show", pygame.K_PERIOD: "scape"}
ALB_THUMBS = {}
UI21["page"] = 0


def x_event(e):
    """The shop, dashboard, test kit, goals and album panels."""
    u = UI21
    p = u["panel"]
    if e.type == pygame.MOUSEBUTTONDOWN:
        return p in X_PANEL_KEYS.values()
    if e.type != pygame.KEYDOWN:
        return False
    k = e.key
    if p in X_PANEL_KEYS.values():
        if k == pygame.K_ESCAPE:
            u["panel"] = None
            return True
        if p == "shop" and pygame.K_1 <= k <= pygame.K_4:
            buy_item(k - pygame.K_1)
            return True
        if p == "album" and k in (pygame.K_LEFT, pygame.K_RIGHT):
            u["page"] = max(0, u["page"] + (1 if k == pygame.K_RIGHT else -1))
            return True
        if p == "show" and k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            run_show()
            return True
        if p == "scape":
            if pygame.K_1 <= k <= pygame.K_9:
                sc = all_scapes()
                if k - pygame.K_1 < len(sc):
                    apply_scape(sc[k - pygame.K_1])
                return True
            if k == pygame.K_n:
                save_scape()
                return True
    if PM["on"]:
        return False
    if k == pygame.K_BACKQUOTE:
        cycle_sound()
        return True
    if k == pygame.K_u:
        medicine()
        return True
    if k in X_PANEL_KEYS:
        name = X_PANEL_KEYS[k]
        u["panel"] = None if p == name else name
        u["page"] = 0
        if u["panel"] == "show" and not run_show() and not SHOWR["rows"]:
            u["panel"] = None
        return True
    return False


def draw_x_panels(surface):
    p = UI21["panel"]
    if p == "shop":
        panel = begin_panel(900, 120 + 52 * len(SHOP), f"Equipment shop   {X['points']} points")
        for i, (iid, name, cost, desc) in enumerate(SHOP):
            y = 70 + 52 * i
            own = iid not in REPEAT and iid in X["owned"]
            txt21(panel, f"{i + 1}", 26, y, "t", (130, 190, 235))
            txt21(panel, name, 62, y, "h", (150, 230, 170) if own else (255, 232, 140) if X["points"] >= cost else (200, 215, 232))
            txt21(panel, desc, 62, y + 22, "d", HUD_DIM)
            txt21(panel, "OWNED" if own else f"{cost} pts", 780, y + 4, "h", (150, 230, 170) if own else (235, 245, 255))
        end_panel(surface, panel, "Press 1-4 to buy   Esc to close   (earn points from goals and good reef design)")
    elif p == "test":
        c = CHEM
        panel = begin_panel(760, 400, "Water test kit")
        rows = [("Ammonia NH3", c["nh3"] / 2.0, c["nh3"] < 0.25, c["nh3"] < 0.6, f"{c['nh3']:.2f} ppm"),
                ("Nitrite NO2", c["no2"] / 2.0, c["no2"] < 0.25, c["no2"] < 0.8, f"{c['no2']:.2f} ppm"),
                ("Nitrate NO3", c["no3"] / 120.0, c["no3"] < 30, c["no3"] < 60, f"{c['no3']:.0f} ppm"),
                ("pH", (c["ph"] - 7.0) / 1.8, 8.0 <= c["ph"] <= 8.4, 7.7 <= c["ph"] <= 8.5, f"{c['ph']:.2f}")]
        for i, (lab, fr, good, ok, val) in enumerate(rows):
            bar21(panel, 26, 76 + 34 * i, 340, fr, (110, 215, 140) if good else (240, 200, 90) if ok else (240, 90, 80), lab, val)
        bar21(panel, 26, 226, 340, c["b1"], (120, 190, 235), "Bacteria: ammonia", f"{int(c['b1'] * 100)}%")
        bar21(panel, 26, 260, 340, c["b2"], (120, 190, 235), "Bacteria: nitrite", f"{int(c['b2'] * 100)}%")
        txt21(panel, "Fish and leftover food make ammonia; two bacteria colonies turn it to nitrite, then nitrate. Plants, a refugium and water changes (W) remove nitrate.", 26, 300, "s", HUD_DIM)
        txt21(panel, f"Hair algae  {int(sum(HAIR) / GLASS_COLS * 100)}%   (tangs, shrimp and urchins graze it; nitrate feeds it; water changes (W) trim it)", 26, 330, "h")
        end_panel(surface, panel, "Esc to close   (high readings poison the water and stress the fish)")
    elif p == "dash":
        panel = begin_panel(980, 640, "Reef dashboard")
        cw, ch = 460, 150
        specs = [("pop", (120, 200, 255), "Fish in the tank"), ("water", (110, 215, 140), "Water quality"),
                 ("births", (255, 200, 110), "Births (total)"), ("deaths", (255, 120, 110), "Deaths (total)"),
                 ("no3", (190, 150, 240), "Nitrate ppm"), ("ph", (255, 160, 90), "pH")]
        for i, (k, col, title) in enumerate(specs):
            chart21(panel, (26 + (i % 2) * (cw + 20), 64 + (i // 2) * (ch + 12), cw, ch), DASH[k], col, title,
                    "{:.2f}" if k == "ph" else "{:.0f}")
        wk = X["weeks"][-1] if X["weeks"] else None
        if wk:
            txt21(panel, f"Week {wk['week']} summary (day {wk['day']}):  {wk['fish']} fish,  {wk['births']} born,  {wk['deaths']} lost,  water {wk['water']}%", 26, 560, "h", (255, 232, 140))
        else:
            txt21(panel, "The first weekly summary appears after seven reef days.", 26, 560, "d", HUD_DIM)
        end_panel(surface, panel, "Esc to close   (a sample every ten seconds)")
    elif p == "goals":
        rows = (len(GOALS) + 1) // 2
        w, h = 26 + 2 * 390, 110 + rows * 46
        panel = begin_panel(w, h, f"Goals   {len(GOALS_DONE)} / {len(GOALS)}")
        for i, (gid, title, desc, _fn) in enumerate(GOALS):
            x, y = 26 + (i // rows) * 390, 76 + (i % rows) * 46
            done = gid in GOALS_DONE
            pygame.draw.rect(panel, (90, 210, 140) if done else (70, 90, 120), (x, y + 2, 20, 20), 0 if done else 2, border_radius=4)
            if done:
                pygame.draw.lines(panel, (8, 30, 20), False, [(x + 4, y + 12), (x + 9, y + 17), (x + 16, y + 6)], 3)
            txt21(panel, title, x + 30, y, "h", (255, 232, 140) if done else (200, 215, 232))
            txt21(panel, desc, x + 30, y + 21, "d", (150, 175, 200))
        end_panel(surface, panel, "Press G or Esc to close   (+3 points per goal)")
    elif p == "album":
        items = album_load()[::-1]
        per = 6
        pages = max(1, (len(items) + per - 1) // per)
        UI21["page"] = min(UI21["page"], pages - 1)
        panel = begin_panel(1040, 600, f"Photo album   {len(items)} photos   page {UI21['page'] + 1}/{pages}")
        if not items:
            txt21(panel, "Press P to take a photo; it will be filed here with the day and the tank stats.", 26, 80)
        for i, a in enumerate(items[UI21["page"] * per:(UI21["page"] + 1) * per]):
            x, y = 26 + (i % 3) * 330, 70 + (i // 3) * 250
            th = ALB_THUMBS.get(a["file"])
            if th is None:
                try:
                    th = pygame.transform.smoothscale(pygame.image.load(a["file"]).convert(), (300, 169))
                except (pygame.error, OSError, FileNotFoundError):
                    th = pygame.Surface((300, 169))
                    th.fill((30, 40, 60))
                if len(ALB_THUMBS) > 24:
                    ALB_THUMBS.clear()
                ALB_THUMBS[a["file"]] = th
            panel.blit(th, (x, y))
            txt21(panel, f"Day {a.get('day', '?')}  -  {a.get('when', '')}", x, y + 174, "h", (255, 232, 140))
            txt21(panel, f"{a.get('fish', '?')} fish, water {a.get('water', '?')}%", x, y + 196)
        end_panel(surface, panel, "Left / Right: pages   Esc to close   (F12 records a timelapse clip into the same folder)")


def panel_event(e):
    """The judge and the before / after slider are modal: they swallow the mouse and close with Esc."""
    p = UI21["panel"]
    if p not in ("ba", "judge"):
        return False
    if e.type == pygame.MOUSEBUTTONDOWN:
        return True
    if e.type == pygame.KEYDOWN:
        if e.key == pygame.K_ESCAPE:
            UI21["panel"] = None
        elif p == "ba" and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            ba_save()
        return True
    return False


def draw_panels(surface):
    p = UI21["panel"]
    if p == "ba":
        draw_ba(surface)
    elif p == "judge":
        draw_judge(surface)
    if X["points"] and not PM["on"] and p is None:
        t = f21("d").render(f"POINTS {X['points']}", True, (255, 232, 140))
        surface.blit(t, (22, SCREEN_HEIGHT - 52))


# ---- planting mode: put the fish away and lay out every plant, rock and piece of driftwood by hand ----
PM.update(fill=False, stroke=None, edits=0, shots={"before": None, "after": None})
PM_TOOLS = [("MOVE", "Move"), ("ROCK", "Rock"), ("CORAL", "Coral"), ("CAVE", "Cave"), ("POT", "Amphora"), ("SHIP", "Shipwreck"),
            ("BRIDGE", "Reef arch"), ("KELP", "Kelp"), ("SEAGRASS", "Sea grass"), ("SEAFAN", "Sea fan"), ("SEAGRAPES", "Sea grapes"),
            ("ANEMONE", "Anemone"), ("VALLIS", "Ribbon grass"), ("LOTUS", "Red algae"), ("ANUBIAS", "Anubias"), ("TRIM", "Prune")]
PM_LABEL = dict(PM_TOOLS, UNDO="Undo", CLEAR="Clear all", DONE="Done", FILL="Fill", MIRROR="Mirror", JUDGE="Judge")
PM_ROWS = 3
PM_BAR_BOTTOM = 10 + PM_ROWS * 34 + 6


def rock_set_x(r, x):
    r.pos_x = x
    r.base_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(x * 0.02) * 5 + math.cos(x * 0.05) * 2


def item_kind(it):
    return it.kind if isinstance(it, Rock) else KIND_OF.get(it.species, "SWORD")


def layout_snapshot():
    """Every rock and plant as plain data: seeded originals by number, new pieces by kind and seed, with position, height, size and flip."""
    items = []
    for r in rocks:
        d = {"t": "r", "x": r.pos_x, "yo": r.y_offset, "sc": round(r.sc, 3), "fl": r.fl}
        if getattr(r, "orig", None) is not None:
            d["o"] = r.orig
        else:
            d.update(k=r.kind, z=r.z, s=getattr(r, "iseed", 0))
        items.append(d)
    for p in plants:
        d = {"t": "p", "x": p.pos_x, "lift": p.lift, "sz": round(p.psize, 3), "hp": round(p.hp, 2)}
        if getattr(p, "orig", None) is not None:
            d["o"] = p.orig
        else:
            d.update(k=KIND_OF.get(p.species, "SWORD"), s=getattr(p, "iseed", 0))
        items.append(d)
    return {"items": items}


def layout_apply(snap):
    orig_r = {r.orig: r for r in rocks if getattr(r, "orig", None) is not None}
    orig_p = {p.orig: p for p in plants if getattr(p, "orig", None) is not None}
    new_r, new_p = [], []
    for d in snap.get("items", []):
        try:
            if d["t"] == "r":
                if "o" in d:
                    it = orig_r.get(d["o"])
                    if it is None:
                        continue
                    rock_set_x(it, float(d["x"]))
                else:
                    it = make_item(d["k"], float(d["x"]), float(d["z"]), int(d["s"]), int(d.get("yo", 0)))
                it.y_offset = int(d.get("yo", it.y_offset))
                it.sc, it.fl = float(d.get("sc", 1.0)), bool(d.get("fl", False))
                if it.sc != 1.0 or it.fl:
                    rock_look(it)
                new_r.append(it)
            else:
                if "o" in d:
                    it = orig_p.get(d["o"])
                    if it is None:
                        continue
                    it.pos_x = float(d["x"])
                else:
                    it = make_item(d["k"], float(d["x"]), None, int(d["s"]))
                it.lift = d.get("lift", it.lift)
                sz = float(d.get("sz", 1.0))
                if abs(sz - it.psize) > 0.01:
                    scale_plant(it, sz / it.psize)
                it.hp = float(d.get("hp", 1.0))
                new_p.append(it)
        except (KeyError, TypeError, ValueError):
            continue
    rocks[:] = sorted(new_r, key=lambda r: (r.z, -r.y_offset))
    plants[:] = sorted(new_p, key=PLANT_ORDER)
    LAYOUT["custom"] = True
    build_cover()


def pm_finalize():
    """After designing: rebuild the hiding places, and give the fire eel and cleaner shrimp a rock that still exists."""
    build_cover()
    if not PM["rocks_dirty"]:
        return
    PM["rocks_dirty"] = False
    had_eel = any(isinstance(p, MorayEel) for p in predators)
    predators[:] = [p for p in predators if not isinstance(p, MorayEel)]
    eel, chosen = build_world_extras()
    stations[:] = chosen
    if had_eel and eel is not None:
        predators.append(eel)


def pm_item_rect(it):
    if isinstance(it, Rock):
        sink = int(35 * it.z) if it.y_offset >= 0 else 0
        return it.image.get_rect(midbottom=(int(it.pos_x), int(it.base_y + it.y_offset + sink)))
    if it.hang:
        return pygame.Rect(int(it.pos_x) - 26, 0, 52, int(min(420, max(v[2] for v in it.vines) + 70)))
    base = ground_y(it.pos_x) - it.lift
    h = max(40, it.height)
    return pygame.Rect(int(it.pos_x) - 30, int(base - h), 60, int(h + 6))


def pm_pick(pos):
    best, bs = None, 1e9
    for it in list(plants) + list(rocks):
        if not pm_item_rect(it).collidepoint(pos):
            continue
        dx = abs(it.pos_x - pos[0])
        sc = dx + (10 + 0.25 * dx if isinstance(it, Rock) else 0)   # a plant wins a tie with the rock it stands beside
        if sc < bs:
            best, bs = it, sc
    return best


def pm_note_edit():
    PM["edits"] += 1
    LAYOUT["custom"] = True


def pm_enter():
    PM.update(on=True, tool="MOVE", sel=None, drag=None, stroke=None, ops=[], clear_t=-99999, edits=0)
    PM["shots"] = {"before": None, "after": None}
    CAP.update(want="before", delay=0)   # the tank as it is now, fish and all, for the before / after slider
    eco.selected, eco.follow = None, False
    notify("Planting mode: the fish are put away", log=False)


def pm_exit():
    PM.update(on=False, drag=None, sel=None, stroke=None)
    pm_finalize()
    save_prefs()
    if PM["edits"]:
        CAP.update(want="after", delay=4)
    notify("Planting mode done: the fish are back", log=False)


def pm_remove(it, record=True):
    if it in rocks:
        rocks.remove(it)
        PM["rocks_dirty"] = True
    elif it in plants:
        plants.remove(it)
    else:
        return
    if PM["sel"] is it:
        PM["sel"] = None
    pm_note_edit()
    if record:
        PM["ops"].append(("del", it))
    build_cover()


def pm_insert(it):
    if isinstance(it, Rock):
        rocks.append(it)
        rocks.sort(key=lambda r: (r.z, -r.y_offset))
        PM["rocks_dirty"] = True
    else:
        plants.append(it)
        plants.sort(key=PLANT_ORDER)
    pm_note_edit()
    build_cover()


def pm_replace(old, new):
    lst = rocks if isinstance(old, Rock) else plants
    if old in lst:
        lst[lst.index(old)] = new
    if isinstance(new, Rock):
        rocks.sort(key=lambda r: (r.z, -r.y_offset))
        PM["rocks_dirty"] = True
    else:
        plants.sort(key=PLANT_ORDER)
    if PM["sel"] is old:
        PM["sel"] = new
    pm_note_edit()
    build_cover()


def pm_add(kind, x, record=True, z=None, yo=0):
    x = clamp(x, 8, SCREEN_WIDTH - 8)
    if kind in ROCK_KINDS:
        z = z if z is not None else PM["z"]
    place_decor(kind, x, z if kind in ROCK_KINDS else None, yo)
    it = placed[-1][3]
    plants.sort(key=PLANT_ORDER)
    if record:
        PM["ops"].append(("add", it))
    PM["sel"] = it
    PM["rocks_dirty"] = PM["rocks_dirty"] or isinstance(it, Rock)
    pm_note_edit()
    return it


def pm_stack(kind, base):
    """Drop a rock on top of another: same depth, one layer higher than whatever is already stacked there."""
    layers = sum(1 for r in rocks if abs(r.pos_x - base.pos_x) < 30 and abs(r.z - base.z) < 0.06 and r.y_offset < 0)
    yo = max(-90, -18 * (layers + 1))
    return pm_add(kind, base.pos_x + random.randint(-12, 12), z=base.z, yo=yo)


def pm_set_prop(it, **kw):
    old = {k: getattr(it, k) for k in kw}
    for k, v in kw.items():
        setattr(it, k, v)
    if isinstance(it, Rock):
        rocks.sort(key=lambda r: (r.z, -r.y_offset))
        PM["rocks_dirty"] = True
    pm_note_edit()
    build_cover()
    return old


def pm_lift(it, up):
    if isinstance(it, Rock):
        yo = clamp(it.y_offset + (-18 if up else 18), -90, 0)
        if yo != it.y_offset:
            PM["ops"].append(("prop", it, pm_set_prop(it, y_offset=int(yo))))
    else:
        lf = clamp(it.lift + (8 if up else -8), 0, 320)
        if lf != it.lift:
            PM["ops"].append(("prop", it, pm_set_prop(it, lift=lf)))


def pm_resize(it, k):
    if isinstance(it, Rock):
        sc = clamp(it.sc * k, 0.5, 2.2)
        if sc != it.sc:
            PM["ops"].append(("prop", it, pm_set_prop(it, sc=sc)))
            rock_look(it)
    else:
        new = clamp(it.psize * k, 0.5, 2.2)
        k2 = new / it.psize
        if abs(k2 - 1.0) > 0.001:
            scale_plant(it, k2)
            PM["ops"].append(("size", it, k2))
            plants.sort(key=PLANT_ORDER)
            pm_note_edit()
            build_cover()


def pm_flip(it):
    if isinstance(it, Rock):
        it.fl = not it.fl
        rock_look(it)
        PM["ops"].append(("flip", it))
        pm_note_edit()


def pm_depth(it, dz):
    """A new depth redraws the piece (shading is baked into its picture), so it is rebuilt from a seed."""
    if not isinstance(it, Rock):
        return
    z = round(clamp(it.z + dz, 0.6, 1.2), 2)
    if z == it.z:
        return
    seed = getattr(it, "iseed", None) or random.getrandbits(30)
    new = make_item(it.kind, it.pos_x, z, seed, it.y_offset)
    new.sc, new.fl = it.sc, it.fl
    rock_look(new)
    pm_replace(it, new)
    PM["ops"].append(("swap", it, new))


def pm_mirror(record=True):
    for r in rocks:
        rock_set_x(r, SCREEN_WIDTH - r.pos_x)
        r.fl = not r.fl
        rock_look(r)
    for p in plants:
        p.pos_x = SCREEN_WIDTH - p.pos_x
    rocks.sort(key=lambda r: (r.z, -r.y_offset))
    plants.sort(key=PLANT_ORDER)
    PM["rocks_dirty"] = True
    pm_note_edit()
    build_cover()
    if record:
        PM["ops"].append(("mirror",))


def pm_undo():
    if not PM["ops"]:
        return
    op = PM["ops"].pop()
    kind = op[0]
    if kind == "add":
        pm_remove(op[1], record=False)
    elif kind == "group":
        for it in op[1]:
            pm_remove(it, record=False)
    elif kind == "del":
        pm_insert(op[1])
    elif kind == "move":
        it, ox = op[1], op[2]
        if isinstance(it, Rock):
            rock_set_x(it, ox)
            PM["rocks_dirty"] = True
        else:
            it.pos_x = ox
        plants.sort(key=PLANT_ORDER)
        pm_note_edit()
        build_cover()
    elif kind == "prop":
        for k, v in op[2].items():
            setattr(op[1], k, v)
        if isinstance(op[1], Rock):
            rock_look(op[1])
            rocks.sort(key=lambda r: (r.z, -r.y_offset))
            PM["rocks_dirty"] = True
        pm_note_edit()
        build_cover()
    elif kind == "size":
        scale_plant(op[1], 1.0 / op[2])
        plants.sort(key=PLANT_ORDER)
        pm_note_edit()
        build_cover()
    elif kind == "flip":
        op[1].fl = not op[1].fl
        rock_look(op[1])
        pm_note_edit()
    elif kind == "swap":
        pm_replace(op[2], op[1])
    elif kind == "mirror":
        pm_mirror(record=False)
    elif kind == "clear":
        rocks[:] = op[1]
        plants[:] = op[2]
        PM["rocks_dirty"] = True
        pm_note_edit()
        build_cover()


def pm_clear_all():
    PM["ops"].append(("clear", list(rocks), list(plants)))
    rocks.clear()
    plants.clear()
    placed.clear()
    PM["sel"], PM["drag"], PM["stroke"] = None, None, None
    PM["rocks_dirty"] = True
    pm_note_edit()
    build_cover()
    notify("Tank cleared: start your design from scratch", log=False)


PM_ACTIONS = ("UNDO", "FILL", "MIRROR", "JUDGE", "CLEAR", "DONE")


def pm_layout():
    ids = [t[0] for t in PM_TOOLS] + list(PM_ACTIONS)
    x0, per = 380, 10
    bw = max(72, min(118, (SCREEN_WIDTH - x0 - 20) // per - 4))
    return [(pygame.Rect(x0 + (i % per) * (bw + 4), 10 + (i // per) * 34, bw, 30), b) for i, b in enumerate(ids)]


def pm_button(b):
    if b == "DONE":
        pm_exit()
    elif b == "UNDO":
        pm_undo()
    elif b == "FILL":
        PM["fill"] = not PM["fill"]
    elif b == "MIRROR":
        pm_mirror()
    elif b == "JUDGE":
        judge_run()
    elif b == "CLEAR":
        now = pygame.time.get_ticks()
        if now - PM["clear_t"] < 3000:
            PM["clear_t"] = -99999
            pm_clear_all()
        else:
            PM["clear_t"] = now
    else:
        PM["tool"] = b


def pm_event(e):
    """While planting, the mouse and a few keys belong to the mode. Returns True when the event was used."""
    if e.type == pygame.KEYDOWN:
        if e.key == pygame.K_HOME:
            if PM["on"]:
                pm_exit()
            elif not TOUR["on"]:
                pm_enter()
            return True
        if e.key == pygame.K_PAGEDOWN and not PM["on"]:
            tour_toggle()
            return True
        if e.key == pygame.K_ESCAPE and TOUR["on"]:
            tour_end()
            return True
        if e.key == pygame.K_INSERT and not PM["on"]:
            if PM["shots"]["before"] is not None and PM["shots"]["after"] is not None:
                UI21["panel"] = "ba"
            else:
                notify("Nothing to compare yet: change the layout in planting mode (Home) first", log=False)
            return True
    if not PM["on"] or UI21["panel"] is not None:
        return False
    if e.type == pygame.MOUSEBUTTONDOWN:
        pos = world_mouse(e.pos)
        if e.button == 1:
            for r, b in pm_layout():
                if r.collidepoint(pos):
                    pm_button(b)
                    return True
            if pos[0] > 370 and pos[1] < PM_BAR_BOTTOM + 80:
                return True
            tool = PM["tool"]
            if tool == "MOVE":
                it = pm_pick(pos)
                PM["sel"] = it
                PM["drag"] = (it, it.pos_x, pos[0] - it.pos_x) if it is not None else None
            elif tool == "TRIM":
                trim_plants(pos[0])
                pm_note_edit()
            elif PM["fill"] and tool != "TRIM":
                it = pm_add(tool, pos[0], record=False)
                PM["stroke"] = {"kind": tool, "x": pos[0], "gap": 18 if tool not in ROCK_KINDS else 60, "items": [it]}
            else:
                base = pm_pick(pos) if tool in ROCK_KINDS else None
                if isinstance(base, Rock):
                    pm_stack(tool, base)
                else:
                    pm_add(tool, pos[0])
        elif e.button == 3:
            it = pm_pick(pos)
            if it is not None:
                pm_remove(it)
        return True
    if e.type == pygame.MOUSEWHEEL:
        PM["z"] = clamp(round((PM["z"] or 0.9) + 0.05 * e.y, 2), 0.6, 1.2)
        return True
    if e.type == pygame.MOUSEBUTTONUP:
        d, st = PM["drag"], PM["stroke"]
        PM["drag"], PM["stroke"] = None, None
        if d is not None and abs(d[0].pos_x - d[1]) > 1:
            PM["ops"].append(("move", d[0], d[1]))
        if st is not None:
            PM["ops"].append(("group", st["items"]))
        return True
    if e.type == pygame.KEYDOWN:
        k = e.key
        it = PM["sel"]
        if k == pygame.K_ESCAPE:
            pm_exit()
        elif k in (pygame.K_DELETE, pygame.K_BACKSPACE) and it is not None:
            pm_remove(it)
        elif k == pygame.K_z and pygame.key.get_mods() & pygame.KMOD_CTRL:
            pm_undo()
        elif k == pygame.K_TAB:
            ids = [t[0] for t in PM_TOOLS]
            PM["tool"] = ids[(ids.index(PM["tool"]) + 1) % len(ids)]
        elif it is not None and k in (pygame.K_LEFT, pygame.K_RIGHT):
            nx = clamp(it.pos_x + (1 if k == pygame.K_RIGHT else -1) * (20 if pygame.key.get_mods() & pygame.KMOD_SHIFT else 4), 0, SCREEN_WIDTH)
            if isinstance(it, Rock):
                rock_set_x(it, nx)
                PM["rocks_dirty"] = True
            else:
                it.pos_x = nx
            pm_note_edit()
            build_cover()
        elif it is not None and k in (pygame.K_UP, pygame.K_DOWN):
            pm_lift(it, k == pygame.K_UP)
        elif it is not None and k in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            pm_resize(it, 1.1 if k == pygame.K_PAGEUP else 1 / 1.1)
        elif it is not None and k in (pygame.K_LEFTBRACKET, pygame.K_RIGHTBRACKET):
            pm_depth(it, 0.05 if k == pygame.K_RIGHTBRACKET else -0.05)
        elif it is not None and k == pygame.K_f:
            pm_flip(it)
        else:
            return False
        return True
    return False


def pm_update():
    d, st = PM["drag"], PM["stroke"]
    mx = world_mouse(pygame.mouse.get_pos())[0]
    if st is not None and abs(mx - st["x"]) >= st["gap"]:
        st["items"].append(pm_add(st["kind"], mx + random.uniform(-3, 3), record=False))
        st["x"] = mx
        st["gap"] = random.uniform(14, 26) if st["kind"] not in ROCK_KINDS else random.uniform(50, 80)
    if d is None:
        return
    it = d[0]
    nx = clamp(mx - d[2], 0, SCREEN_WIDTH)
    if abs(nx - it.pos_x) < 0.5:
        return
    if isinstance(it, Rock):
        rock_set_x(it, nx)
        PM["rocks_dirty"] = True
    else:
        it.pos_x = nx
        plants.sort(key=PLANT_ORDER)
    LAYOUT["custom"] = True


def pm_sel_text(it):
    if isinstance(it, Rock):
        return f"{PM_LABEL.get(it.kind, it.kind.title())}   depth {it.z:.2f}   size {it.sc:.2f}   height {-it.y_offset}"
    txt = f"{it.species}   health {int(it.hp * 100)}%   size {it.psize:.2f}   lift {int(it.lift)}"
    if it.bloom:
        txt += "   in flower"
    if it.nib >= 2:
        txt += "   nibbled"
    return txt


def draw_plant_mode(surface):
    if not PM["on"]:
        return
    pm_update()
    mx, my = world_mouse(pygame.mouse.get_pos())
    low = PM_BAR_BOTTOM + 80
    if PM["tool"] == "MOVE" and PM["drag"] is None:
        hov = pm_pick((mx, my))
        if hov is not None and hov is not PM["sel"]:
            pygame.draw.rect(surface, (255, 255, 255), pm_item_rect(hov), 1, border_radius=4)
    if PM["sel"] is not None:
        pygame.draw.rect(surface, (255, 232, 120), pm_item_rect(PM["sel"]), 2, border_radius=4)
    if PM["tool"] not in ("MOVE", "TRIM") and my > low:
        gy = ground_y(mx)
        for y in range(int(gy) - 150, int(gy), 10):
            pygame.draw.line(surface, (255, 255, 255), (mx, y), (mx, y + 5), 1)
        lab = f21("d").render(PM_LABEL[PM["tool"]] + ("  (fill: drag)" if PM["fill"] else ""), True, (255, 255, 255))
        surface.blit(lab, lab.get_rect(midbottom=(int(mx), int(gy) - 154)))
    elif PM["tool"] == "TRIM" and my > low:
        pygame.draw.circle(surface, (255, 255, 255), (int(mx), int(my)), 75, 1)
    now = pygame.time.get_ticks()
    for r, b in pm_layout():
        on = b == PM["tool"] or (b == "FILL" and PM["fill"])
        sure = b == "CLEAR" and now - PM["clear_t"] < 3000
        col = (170, 60, 50) if b == "CLEAR" else (40, 130, 90) if b in ("DONE", "JUDGE") else (60, 130, 210) if on else (14, 30, 54)
        pygame.draw.rect(surface, col, r, border_radius=8)
        pygame.draw.rect(surface, (255, 232, 140) if on else (120, 190, 230), r, 2, border_radius=8)
        text = "Sure? click again" if sure else (("Fill: on" if PM["fill"] else "Fill: off") if b == "FILL" else PM_LABEL[b])
        t = f21("d").render(text, True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=r.center))
    zt = f"{PM['z']:.2f}" if PM["z"] else "random"
    lines = ["PLANTING MODE - the fish are away.   Pick a tool, then click the tank.   Click a rock with a rock tool to stack on it.   Esc or Home when done.",
             f"MOVE: drag, arrows nudge.  Up/Down raise or lower.  PgUp/PgDn size.  [ ] depth.  F flip.  Right-click or Del removes.  Ctrl+Z undo.  Wheel: new rock depth ({zt})"]
    if PM["sel"] is not None:
        lines.append("Selected:  " + pm_sel_text(PM["sel"]))
    ts = [f21("d").render(m, True, (255, 232, 150) if i == 2 else (235, 245, 255)) for i, m in enumerate(lines)]
    bar = pygame.Surface((max(t.get_width() for t in ts) + 24, 8 + 22 * len(ts)), pygame.SRCALPHA)
    pygame.draw.rect(bar, (8, 20, 40, 210), bar.get_rect(), border_radius=8)
    for i, t in enumerate(ts):
        bar.blit(t, (12, 4 + 22 * i))
    surface.blit(bar, (380, PM_BAR_BOTTOM))


# ---------------------------------------------------------------- plant and reef care: health, grazing, flowers, runners, growth
PT = {"day": -1}
NIBBLERS = ("YellowTang", "RegalTang", "SpottedPuffer", "CopperbandButterfly")
RUNNERS = ("SeaGrass", "SeaGrapes")
BLOOMERS = ("Anubias", "Anemone")


def plant_care():
    """Every ten seconds: plants react to the light, the water and grazing fish. Once a day: marks heal, some bloom, creepers spread."""
    if PM["on"] or not plants:
        return
    new_day = eco.day != PT["day"]
    PT["day"] = eco.day
    dark = getattr(eco, "lights", "ON") == "OFF"
    murky = eco.water < 45
    for f in fishes:
        if type(f).__name__ in NIBBLERS and f.growth >= 1.0 and random.random() < 0.35:
            near = [p for p in plants if not p.hang and p.species not in ("Anemone", "SeaFan") and abs(p.pos_x - f.pos.x) < 70]
            if near:
                v = random.choice(near)
                v.nib = min(10, v.nib + 1)
                if v.nib == 3:
                    notify(f"{f.name} is grazing the {v.species.lower()}", log=False)
    for p in plants:
        t = 1.0 - (0.3 if dark else 0.0) - (0.35 if murky else 0.0) - (0.2 if eco.water < 20 else 0.0)
        t = clamp(t - min(0.4, p.nib * 0.08), 0.2, 1.0)
        p.hp += (t - p.hp) * 0.2
    if not new_day:
        return
    grown = 0
    for p in list(plants):
        p.nib = max(0, p.nib - 1)
        if p.bloom:
            p.bloom -= 1
        elif p.species in BLOOMERS and p.hp > 0.75 and random.random() < 0.012:
            p.bloom = random.randint(3, 6)
            X["blooms"] += 1
            notify(("The anemone is spawning" if p.species == "Anemone" else f"The {p.species.lower()} is in flower"), log=False)
        if p.species in TALL_PLANTS and p.hp > 0.6:
            if not hasattr(p, "base_h"):
                p.base_h = p.height
            if p.height < p.base_h * 1.8:
                scale_plant(p, 1.015)
                grown += 1
        if (p.species in RUNNERS and p.hp > 0.6 and len(plants) < 260 and random.random() < 0.06
                and sum(1 for q in plants if q.species == p.species and abs(q.pos_x - p.pos_x) < 60) < 5):
            x = clamp(p.pos_x + random.choice((-1, 1)) * random.uniform(16, 30), 8, SCREEN_WIDTH - 8)
            plants.append(make_item(KIND_OF[p.species], x))
            LAYOUT["custom"] = True
            grown += 1
    if grown:
        plants.sort(key=PLANT_ORDER)
        build_cover()


# ---------------------------------------------------------------- 9: the aquascape judge
COLOR_GROUP = {"TigerLotus": "red", "SeaFan": "red", "Anemone": "pink", "SeaGrass": "lime", "SeaGrapes": "lime",
               "Kelp": "deep", "Vallisneria": "deep", "Anubias": "deep"}
JUDGE_TIPS = {
    "Balance": "Spread the weight: keep a focal point off-centre and no empty third of the tank.",
    "Layers": "Mix carpet, mid-height and tall plants, and put rocks at more than one depth.",
    "Colour": "Add contrast: red stem plants, lime greens and deep greens side by side.",
    "Shelter": "Give the fish caves, rock faces and thick kelp stands, and use more kinds of piece.",
}


def judge_layout():
    W = SCREEN_WIDTH
    mass = [0.0, 0.0, 0.0]
    com_num = 0.0
    for p in plants:
        m = max(20.0, p.height) * (0.5 if p.height < 70 else 1.0)
        mass[min(2, int(p.pos_x / W * 3))] += m
        com_num += m * p.pos_x
    for r in rocks:
        m = r.image.get_width() * r.image.get_height() / 55.0
        mass[min(2, int(r.pos_x / W * 3))] += m
        com_num += m * r.pos_x
    total = sum(mass)
    if total <= 0:
        return {"Balance": 0, "Layers": 0, "Colour": 0, "Shelter": 0, "overall": 0}
    com = com_num / total / W
    shares = [m / total for m in mass]
    bal = 100 - 220 * max(0.0, abs(com - 0.5) - 0.15) - 320 * max(0.0, 0.15 - min(shares))
    cols = set()   # open water matters: a tank packed edge to edge leaves the fish nowhere to swim
    for it in list(plants) + list(rocks):
        if isinstance(it, Rock) or it.height > 120:
            rc = pm_item_rect(it)
            cols.update(range(max(0, rc.left // 40), min(W // 40, rc.right // 40) + 1))
    open_frac = 1.0 - len(cols) / max(1, W // 40 + 1)
    bal -= 260 * max(0.0, 0.22 - open_frac) + 140 * max(0.0, open_frac - 0.7)
    n_pl = [p for p in plants if not p.hang]
    hc = sum(1 for lo, hi in ((0, 70), (70, 170), (170, 9999)) if sum(1 for p in n_pl if lo <= p.height < hi) >= 2)
    zb = len({0 if r.z < 0.8 else 1 if r.z < 0.95 else 2 for r in rocks})
    lay = (100 * (0.6 * hc / 3 + 0.4 * zb / 3)) * min(1.0, len(n_pl) / 10.0)
    groups = {}
    for p in plants:
        g = COLOR_GROUP.get(p.species)
        if g:
            groups[g] = groups.get(g, 0) + 1
    for r in rocks:
        if r.kind == "CORAL":
            groups["coral"] = groups.get("coral", 0) + 1
    ng = sum(1 for v in groups.values() if v >= 2)
    col = (0, 35, 70, 100, 100)[min(4, ng)]
    if groups and max(groups.values()) > 0.6 * sum(groups.values()):   # one colour everywhere is dull
        col -= 30
    spots = len(rock_spots) + len(anemone_spots) + len(cave_spots) * 2 + len(thicket_spots)
    need = max(3.0, len(fishes) / 6.0)
    kinds = len({item_kind(it) for it in list(plants) + list(rocks)})
    shel = 0.6 * min(100.0, 100.0 * spots / need) + 0.4 * min(100.0, kinds * 100 / 9.0)
    out = {"Balance": int(clamp(bal, 0, 100)), "Layers": int(clamp(lay, 0, 100)), "Colour": int(clamp(col, 0, 100)), "Shelter": int(clamp(shel, 0, 100))}
    out["overall"] = int(sum(out.values()) / 4)
    return out


def judge_run():
    r = judge_layout()
    gain = max(0, r["overall"] - X["best_scape"])
    pts = min(25, gain // 4)
    r["pts"] = pts
    if r["overall"] > X["best_scape"]:
        X["best_scape"] = r["overall"]
    if pts:
        X["points"] += pts
        notify(f"The judge awards {pts} points for the new design", log=True)
    save_prefs()
    UI21["judge"] = r
    UI21["panel"] = "judge"
    check_goals()


def draw_judge(surface):
    r = UI21["judge"] or judge_layout()
    panel = begin_panel(760, 410, f"Aquascape judge   {r['overall']} / 100")
    worst = min(("Balance", "Layers", "Colour", "Shelter"), key=lambda k: r[k])
    for i, name in enumerate(("Balance", "Layers", "Colour", "Shelter")):
        y = 74 + i * 52
        txt21(panel, name, 26, y, "h", (255, 232, 140))
        pygame.draw.rect(panel, (24, 44, 70), (170, y + 2, 480, 22), border_radius=6)
        v = r[name]
        col = (110, 210, 140) if v >= 70 else (235, 200, 90) if v >= 40 else (225, 110, 90)
        pygame.draw.rect(panel, col, (170, y + 2, int(480 * v / 100), 22), border_radius=6)
        txt21(panel, str(v), 668, y, "h", (235, 245, 255))
    txt21(panel, f"Best so far: {X['best_scape']}   " + (f"+{r.get('pts', 0)} points just now" if r.get("pts") else "no new points"), 26, 290, "d", HUD_DIM)
    txt21(panel, "Tip:  " + JUDGE_TIPS[worst], 26, 318, "d", (200, 215, 232))
    end_panel(surface, panel, "Esc to close   (points come only when you beat your best score)")


# ---------------------------------------------------------------- 10: before / after
CAP = {"want": None, "delay": 0}


def cap_tick(surface):
    w = CAP["want"]
    if not w:
        return
    if CAP["delay"] > 0:
        CAP["delay"] -= 1
        return
    CAP["want"] = None
    PM["shots"][w] = surface.copy()
    if w == "after":
        UI21["panel"] = "ba"


def draw_ba(surface):
    b, a = PM["shots"]["before"], PM["shots"]["after"]
    if b is None or a is None:
        return
    W, H = surface.get_size()
    mx = int(clamp(world_mouse(pygame.mouse.get_pos())[0], 0, W))
    surface.blit(a, (0, 0))
    if mx > 0:
        surface.blit(b, (0, 0), area=pygame.Rect(0, 0, mx, H))
    pygame.draw.line(surface, (255, 255, 255), (mx, 0), (mx, H), 3)
    pygame.draw.circle(surface, (255, 255, 255), (mx, H // 2), 14)
    pygame.draw.circle(surface, (40, 100, 190), (mx, H // 2), 10)
    for text, x in (("BEFORE", 40), ("AFTER", W - 160)):
        t = f21("t").render(text, True, (255, 255, 255))
        box = pygame.Surface((t.get_width() + 24, t.get_height() + 10), pygame.SRCALPHA)
        pygame.draw.rect(box, (8, 20, 40, 190), box.get_rect(), border_radius=8)
        box.blit(t, (12, 5))
        surface.blit(box, (x, 30))
    hint = f21("d").render("Slide the mouse to compare   Enter: save the picture to the album   Esc: close", True, (235, 245, 255))
    box = pygame.Surface((hint.get_width() + 24, 30), pygame.SRCALPHA)
    pygame.draw.rect(box, (8, 20, 40, 200), box.get_rect(), border_radius=8)
    box.blit(hint, (12, 6))
    surface.blit(box, box.get_rect(midbottom=(W // 2, H - 24)))


def ba_save():
    b, a = PM["shots"]["before"], PM["shots"]["after"]
    if b is None or a is None:
        return
    W, H = b.get_size()
    both = pygame.Surface((W * 2, H))
    both.blit(b, (0, 0))
    both.blit(a, (W, 0))
    os.makedirs("screenshots", exist_ok=True)
    name = time.strftime("screenshots/scape_before_after_%Y%m%d_%H%M%S.png")
    pygame.image.save(both, name)
    album_add(name)
    notify(f"Before / after saved: {name}", log=False)


# ---------------------------------------------------------------- 12: a day in the life, filmed as a camera tour
TOUR = {"on": False, "t": 0, "len": 1000, "clock0": 0.0, "hud": True}


def tour_toggle():
    if TOUR["on"]:
        tour_end()
        return
    if PM["on"] or REC["on"]:
        return
    TOUR.update(on=True, t=0, clock0=eco.clock, hud=eco.show_hud)
    eco.show_hud, eco.selected, eco.follow = False, None, False
    REC.update(on=True, frames=[], n=0, every=10)
    notify("Filming a tank tour: one whole day (Esc stops)", log=False)


def tour_end():
    TOUR["on"] = False
    eco.clock = TOUR["clock0"]
    eco.show_hud = TOUR["hud"]
    X["tours"] += 1
    rec_stop()


def apply_tour_cam(surface):
    if not TOUR["on"]:
        return
    TOUR["t"] += 1
    p = TOUR["t"] / TOUR["len"]
    ease = p * p * (3 - 2 * p)
    eco.clock = (TOUR["clock0"] + p) % 1.0
    zoom = 1.7
    vw, vh = SCREEN_WIDTH / zoom, SCREEN_HEIGHT / zoom
    x = (SCREEN_WIDTH - vw) * ease
    y = clamp(SCREEN_HEIGHT * 0.62 - vh / 2 + math.sin(p * math.tau) * SCREEN_HEIGHT * 0.07, 0, SCREEN_HEIGHT - vh)
    view = surface.subsurface(pygame.Rect(int(x), int(y), int(vw), int(vh))).copy()
    pygame.transform.scale(view, (SCREEN_WIDTH, SCREEN_HEIGHT), surface)
    if TOUR["t"] >= TOUR["len"]:
        rec_capture(surface)
        tour_end()



# ---- sprite cache: fish are drawn once per animation frame instead of every frame ----
SPRITE_CACHE = {}
ROT_CACHE = {}
ORIGINAL_DRAW = {}


def cache_fish_sprites(cls, period, shadow_w, buckets=12):
    """Wrap cls.draw so each fish renders a handful of tail-beat frames once, then just rotates and blits them."""
    original = cls.draw
    ORIGINAL_DRAW[cls] = original
    step = period / buckets

    def draw(self, surface):
        global _capture
        if getattr(self, "is_pecking", False) or not self.alive:
            return original(self, surface)
        b = int((pygame.time.get_ticks() % period) / step) % buckets
        key = (type(self).__name__, self.id, b, round(self.z * 100), min(30, int(self.hunger)) // 6,
               getattr(self, "mouth_open_timer", 0) > 1, round(getattr(self, "puff", 0.0) * 10),
               getattr(self, "sex", ""), int((self.vigor() + 1) * 4))
        sprite = SPRITE_CACHE.get(key)
        if sprite is None:
            real_ticks = pygame.time.get_ticks
            pygame.time.get_ticks = lambda: int(b * step)  # render at the bucket's canonical moment
            _capture = []
            try:
                original(self, surface)
                big = _capture[0] if _capture else None
            finally:
                _capture = None
                pygame.time.get_ticks = real_ticks
            if big is None:
                return
            big = apply_sex(self, big)
            sprite = pygame.transform.smoothscale(big, (big.get_width() // SS, big.get_height() // SS))
            if len(SPRITE_CACHE) > 2500:
                SPRITE_CACHE.clear()
            SPRITE_CACHE[key] = sprite
        else:
            self.draw_shadow(surface, shadow_w)
            if getattr(self, "mouth_open_timer", 0) > 0:
                self.mouth_open_timer -= 1
        facing = self.vel.x >= 0
        ab = int(round(self.angle / 3.0))  # rotations are cached per 3 degrees; flip + rotate were a big share of the frame
        rkey = (key, facing, ab)
        img = ROT_CACHE.get(rkey)
        if img is None:
            img = sprite if facing else pygame.transform.flip(sprite, True, False)
            img = pygame.transform.rotate(img, ab * 3.0 if facing else -ab * 3.0)
            if len(ROT_CACHE) > 2500:
                ROT_CACHE.clear()
            ROT_CACHE[rkey] = img
        surface.blit(img, img.get_rect(center=(int(self.pos.x), int(self.pos.y))))

    cls.draw = draw


SEX_ACCENT = {"ClownFish": (255, 70, 10), "BlackClownFish": (255, 90, 30), "SebaeClownFish": (255, 60, 30),
              "YellowTang": (80, 210, 255), "RegalTang": (255, 235, 70), "CopperbandButterfly": (255, 215, 60),
              "SpottedPuffer": (255, 150, 50), "BlueTrevally": (40, 190, 255), "MoorishIdol": (255, 235, 90)}


def apply_sex(f, big):
    """Sexual dimorphism, painted on a finished sprite: females are bigger and have a pale gravid belly,
    males are smaller with a bright nuptial streak and fin-tip dots. (Anthias already differ in colour.)"""
    sex = getattr(f, "sex", None)
    if sex is None:
        return big
    cls = type(f).__name__
    r = big.get_bounding_rect()
    if r.w < 8 or r.h < 8:
        return big
    accent = SEX_ACCENT.get(cls)
    mark = pygame.Surface(big.get_size(), pygame.SRCALPHA)
    w, h = r.w, r.h
    if sex == "M" and accent:
        y = r.centery - h * 0.05
        pygame.draw.line(mark, (*accent, 185), (r.left + w * 0.30, y), (r.right - w * 0.22, y - h * 0.02), max(2, int(h * 0.05)))
        for k in range(5):
            pygame.draw.circle(mark, (*accent, 210), (int(r.left + w * (0.34 + 0.09 * k)), int(r.top + h * (0.12 + 0.02 * abs(k - 2)))),
                               max(2, int(h * 0.03)))
    elif sex == "F":
        pygame.draw.ellipse(mark, (255, 246, 228, 80), (r.left + w * 0.26, r.centery + h * 0.02, w * 0.44, h * 0.27))
    mask = big.copy()
    mask.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGB_MAX)
    mark.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    out = big.copy()
    out.blit(mark, (0, 0))
    if cls == "LyretailAnthias":
        return out
    size = ({"M": 0.88, "F": 1.16} if isinstance(f, ClownFish) else {"M": 0.95, "F": 1.07})[sex]
    return pygame.transform.smoothscale(out, (max(2, int(out.get_width() * size)), max(2, int(out.get_height() * size))))


cache_fish_sprites(ClownFish, 785.4, 15)
cache_fish_sprites(SebaeClownFish, 785.4, 15)
cache_fish_sprites(YellowTang, 314.16, 12)
cache_fish_sprites(RegalTang, 314.16, 12)
cache_fish_sprites(CopperbandButterfly, 490.87, 15)
cache_fish_sprites(LyretailAnthias, 523.6, 16)
cache_fish_sprites(SpottedPuffer, 314.16, 12)
cache_fish_sprites(BlueTrevally, 418.88, 12)


def build_world_extras():
    """Pick the moray's rock and the cleaning stations from the freshly built reef."""
    build_cover()
    cands = [r for r in rocks if not isinstance(r, Coral) and r.y_offset == 0 and r.z >= 0.96
             and 120 < r.pos_x < SCREEN_WIDTH - 120]
    if not cands:
        cands = [r for r in rocks if not isinstance(r, Coral)]
    moray = MorayEel(random.choice(cands))
    spots = [r for r in rocks if not isinstance(r, Coral) and r is not moray.rock and r.y_offset == 0 and r.z >= 0.75]
    random.shuffle(spots)
    chosen = []
    for r in spots:
        if all(abs(r.pos_x - st.pos.x) > 250 for st in chosen):
            chosen.append(CleaningStation(r))
        if len(chosen) == 2:
            break
    return moray, chosen


def init_ecosystem():
    """(Re)build everything the ecosystem layer owns; call after the reef and plants exist."""
    global eco
    eco = Ecosystem()
    for lst in (fx, emotes, ripples, inks, respawn_queue, eggs, placed, journal):
        lst.clear()
    moray, chosen = build_world_extras()
    predators[:] = [Barracuda(random.randint(150, SCREEN_WIDTH - 150), random.randint(180, 330)), moray, Octopus()]
    stations[:] = chosen
    visitors[:] = [Seahorse()]
    crawlers[:] = [HermitCrab(), HermitCrab(), Urchin(), Urchin()]


load_prefs()
pygame.display.set_caption("Pixel Aquarium")
screen = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), 0, display)  # the world; scaled up to the display each frame
clock = pygame.time.Clock()

try:
    splash_img = pygame.transform.scale(pygame.image.load(get_path('splash.png')).convert(),
                                        (SCREEN_WIDTH, SCREEN_HEIGHT))
except:
    splash_img = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    splash_img.fill((20, 40, 80))

welcome_font = pygame.font.SysFont("Arial", 32, bold=True)
notif_font = pygame.font.SysFont("Arial", 16, italic=True)

def draw_welcome_screen():
    screen.blit(splash_img, (0, 0))
    bw, bh = 240, 60
    bx, by = (SCREEN_WIDTH // 2) - (bw // 2), (SCREEN_HEIGHT // 2) + 100
    m_pos = world_mouse(pygame.mouse.get_pos())
    br = pygame.Rect(bx, by, bw, bh)
    col = (60, 160, 240) if br.collidepoint(m_pos) else (40, 100, 200)
    pygame.draw.rect(screen, col, br, border_radius=15)
    pygame.draw.rect(screen, (255, 255, 255), br, 2, border_radius=15)
    txt = welcome_font.render("WELCOME", True, (255, 255, 255))
    screen.blit(txt, txt.get_rect(center=br.center))
    return br

music_files = ["bgmusic.mp3", "bgmusic2.mp3", "bgmusic3.mp3", "bgmusic4.mp3"]
current_music_idx = 0
try:
    pygame.mixer.music.load(get_path(music_files[current_music_idx]))
    pygame.mixer.music.play(-1)
except pygame.error:
    print(f"Could not load initial music: {music_files[0]}")

bg_files, bg_index = ["wallart.png", "wallart2.png", "wallart3.png", "wallart4.png","wallart5.png","wallart6.png","wallart7.png","wallart8.png","wallart9.png"], 0
BG_MARGIN = 24  # the wall art is larger than the screen so it can slide behind the glass


def load_bg(name):
    size = (SCREEN_WIDTH + 2 * BG_MARGIN, SCREEN_HEIGHT + 2 * BG_MARGIN)
    return pygame.transform.smoothscale(pygame.image.load(get_path(name)).convert(), size)


try:
    bg_image = load_bg(bg_files[bg_index])
except Exception:
    bg_image = pygame.Surface((SCREEN_WIDTH + 2 * BG_MARGIN, SCREEN_HEIGHT + 2 * BG_MARGIN))
    bg_image.fill((10, 20, 40))

fishes = []  # filled by spawn_reef_population() once the reef and anemones exist
krills = [Krill() for _ in range(40)]
shimps = [TinyShrimp() for _ in range(20)]
shark_school = SharkSchool()
auto_feed_timer = random.randint(100, 300)
plants = create_plants()
grains = [(random.randint(0, SCREEN_WIDTH), random.randint(SCREEN_HEIGHT - 60, SCREEN_HEIGHT), random.choice([(190, 170, 110), (225, 200, 140)]))
          for _ in range(600)]
algae, pellets, bubbles, frame = [], [], [], 0
rebuild_world()
build_sfx()
init_ecosystem()
fishes[:] = spawn_reef_population()

# Caustics: sunlight rippling through the surface, pre-rendered as a short loop of additive overlays
CAUSTIC_FRAMES = 8
CAUSTIC_SCALE = 4  # One caustic pixel covers this many screen pixels


def build_caustic_overlays():
    cw, ch = SCREEN_WIDTH // CAUSTIC_SCALE, SCREEN_HEIGHT // CAUSTIC_SCALE
    overlays = []
    for f in range(CAUSTIC_FRAMES):
        t = f / CAUSTIC_FRAMES * math.tau
        small = pygame.Surface((cw, ch))
        for py in range(ch):
            fall = max(0.0, 1.0 - py / (ch * 0.75))  # Light is strongest near the surface
            y = py * CAUSTIC_SCALE * 0.03
            for px in range(cw):
                x = px * CAUSTIC_SCALE * 0.03
                u = x + math.sin(y * 0.7 + t) * 2.0
                v = y + math.cos(x * 0.8 - t) * 2.0
                c = (math.sin(u * 2.1 + t) + math.sin(v * 2.3 - t * 1.1) + math.sin((u + v) * 1.7 + t * 0.7)) / 3
                val = int(max(0.0, c) ** 2.5 * fall * 70)
                small.set_at((px, py), (val, val, int(val * 0.85)))
        overlays.append(pygame.transform.smoothscale(small, (SCREEN_WIDTH, SCREEN_HEIGHT)))
    return overlays


CAUSTIC_OVERLAYS = build_caustic_overlays()

# Sand is static, so its shading, ripples and grains are rendered once into a layer
sand_top_points = [(x, SCREEN_HEIGHT - 60 + math.sin(x * 0.02) * 5 + math.cos(x * 0.05) * 2) for x in range(0, SCREEN_WIDTH + 11, 10)]
sand_layer = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
shaded_polygon(sand_layer, sand_top_points + [(SCREEN_WIDTH, SCREEN_HEIGHT), (0, SCREEN_HEIGHT)],
               (200, 184, 144), (118, 106, 86))
for row in range(4):  # Wind/current ripples across the sand
    y0 = SCREEN_HEIGHT - 44 + row * 11
    ripple = [(x, y0 + math.sin(x * 0.07 + row * 2) * 1.5) for x in range(0, SCREEN_WIDTH + 9, 8)]
    pygame.draw.aalines(sand_layer, (120, 104, 80, 150), False, ripple)
for gx, gy, col in grains:
    if gy > SCREEN_HEIGHT - 60 + math.sin(gx * 0.02) * 5 + math.cos(gx * 0.05) * 2:
        pygame.draw.rect(sand_layer, col, (gx, gy, 2, 2))


class MarineSnow:
    """Slow drifting detritus that makes the water feel alive and gives depth."""

    def __init__(self):
        self.reset(random.uniform(WATER_TOP, SCREEN_HEIGHT - SAND_HEIGHT))

    def reset(self, y):
        self.pos = pygame.Vector2(random.uniform(0, SCREEN_WIDTH), y)
        self.speed = random.uniform(0.15, 0.45)
        self.phase = random.uniform(0, math.tau)
        self.size = random.choice([1, 1, 1, 2])
        self.col = random.choice([(230, 235, 240), (210, 225, 235)])

    def update(self):
        self.phase += 0.02
        self.pos.y += self.speed
        self.pos.x = (self.pos.x + math.sin(self.phase) * 0.25 + eco.current * 14) % SCREEN_WIDTH
        if self.pos.y > SCREEN_HEIGHT - SAND_HEIGHT:
            self.reset(WATER_TOP)

    def draw(self, surface):
        ox, oy = poff("snow_near" if self.size > 1 else "snow_far")  # big flakes are close to the glass
        pygame.draw.circle(surface, self.col, (int(self.pos.x + ox), int(self.pos.y + oy)), self.size)


snow = [MarineSnow() for _ in range(90)]
LOG_INTERVAL = 180

# Static layers and reusable surfaces, built once instead of every frame
water_gradient = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
for y in range(SCREEN_HEIGHT):
    t = y / SCREEN_HEIGHT
    col = [int(top * (1 - t) + bottom * t) for top, bottom in zip(CLR_WATER_TOP, CLR_WATER_BOTTOM)]
    pygame.draw.line(water_gradient, (*col, 150), (0, y), (SCREEN_WIDTH, y))

surface_haze = pygame.Surface((SCREEN_WIDTH, 120), pygame.SRCALPHA)
for y in range(120):
    pygame.draw.line(surface_haze, (255, 255, 220, max(0, 100 - y)), (0, y), (SCREEN_WIDTH, y))

light_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)

# ---- 2.5D: the tank is drawn as depth layers that slide against each other (parallax) ----
# The mid layer is the focal plane where the fish live and food is eaten, so it never moves; layers behind it drift with
# the viewpoint and layers in front drift against it. Fish are assigned to a layer by their z.
PARALLAX_ON = True
PARALLAX = {"bg": 15.0, "far": 8.0, "mid": 0.0, "plants": -8.0, "near": -20.0, "snow_far": 4.0, "snow_near": -40.0, "fore": -95.0}
par = pygame.Vector2()   # smoothed viewpoint in -1..1 (mouse position, plus a slow idle sway so it never looks frozen)
plant_tick = 0
LAYER_FAR, LAYER_MID = 0.5, 0.9   # z cut-offs between the far, mid and near layers
layer_surfs = {name: pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA) for name in ("far", "mid", "plants", "near")}
layer_surfs["far"].set_alpha(205)   # distance haze: the far layer is a little washed out into the water


def update_parallax():
    t = pygame.time.get_ticks() * 0.001
    idle = pygame.Vector2(math.sin(t * 0.23), math.sin(t * 0.31 + 1.3) * 0.6) * 0.55
    if mouse_track["inside"]:
        mx, my = mouse_track["pos"]
        goal = pygame.Vector2((mx / SCREEN_WIDTH - 0.5) * 2, (my / SCREEN_HEIGHT - 0.5) * 2) * 0.95 + idle * 0.25
    else:
        goal = idle
    par.update(par + (goal - par) * 0.05 if PARALLAX_ON else par * 0.9)


def poff(name):
    f = PARALLAX[name]
    return (int(par.x * f), int(par.y * f * 0.3))


def build_far_ridge():
    """A dim silhouette of distant reef along the back wall, sitting behind everything else."""
    w, h = SCREEN_WIDTH + 80, SCREEN_HEIGHT
    ridge = pygame.Surface((w, h), pygame.SRCALPHA)
    rng = random.Random(77)
    base = h - SAND_HEIGHT - 50
    pts = [(x, base - (40 + 26 * math.sin(x * 0.011 + 1.0) + 18 * math.sin(x * 0.027 + 2.0)
                       + 12 * math.sin(x * 0.061)) * VS) for x in range(0, w + 16, 16)]
    pygame.draw.polygon(ridge, (14, 44, 96, 120), pts + [(w, h), (0, h)])
    for _ in range(max(6, w // 140)):  # coral fingers and stacks on the skyline
        x = rng.randint(0, w)
        y = base - (40 + 26 * math.sin(x * 0.011 + 1.0) + 18 * math.sin(x * 0.027 + 2.0)) * VS
        for k in range(rng.randint(2, 4)):
            bx, ln = x + k * rng.randint(8, 14), rng.randint(30, 80) * VS
            pygame.draw.line(ridge, (16, 52, 108, 120), (bx, y + 6), (bx + rng.randint(-12, 12), y - ln), rng.randint(5, 9))
    return ridge


far_ridge = build_far_ridge()
FORE_W = 320
fore_strip = pygame.Surface((FORE_W, SCREEN_HEIGHT), pygame.SRCALPHA)
fore_strip.set_alpha(165)
FORE_BLADES = [(random.randint(60, FORE_W - 40), random.randint(int(0.22 * SCREEN_HEIGHT), int(0.5 * SCREEN_HEIGHT)),
                random.randint(26, 46), random.uniform(0, math.tau), random.randint(-8, 8)) for _ in range(6)]


def draw_foreground(surface, frame):
    """Big dark kelp blades hugging the glass at both edges. They sit furthest forward, so they slide the most."""
    fore_strip.fill((0, 0, 0, 0))
    for bx, height, width, phase, tint in FORE_BLADES:
        pts_l, pts_r = [], []
        steps = 14
        for i in range(steps + 1):
            u = i / steps
            sway = math.sin(frame * 0.012 + phase + u * 2.2) * 30 * u * u
            x = bx + sway + 60 * math.sin(phase) * u * u
            y = SCREEN_HEIGHT - u * height
            wd = width * 0.5 * (1 - u) ** 0.8 + 1
            pts_l.append((x - wd, y))
            pts_r.append((x + wd, y))
        col = (10 + tint, 38 + tint, 44 + tint)
        pygame.draw.polygon(fore_strip, col, pts_l + pts_r[::-1])
        pygame.draw.lines(fore_strip, (col[0] + 18, col[1] + 30, col[2] + 28), False, pts_l, 2)
    ox, oy = poff("fore")
    surface.blit(fore_strip, (-110 + ox, oy))
    surface.blit(pygame.transform.flip(fore_strip, True, False), (SCREEN_WIDTH - FORE_W + 110 + ox, oy))


# ---- doodads: extra scenery in the back and front layers, so the parallax has plenty to slide against ----
PARALLAX.update({"deep": 11.0, "deep2": 6.0, "fg1": -85.0, "fg2": -68.0, "fg3": -115.0})
_doodad_rng = random.Random(4242)


def soft_blur(surf, factor=4):
    """Cheap depth-of-field: shrink then enlarge with smoothing."""
    w, h = surf.get_size()
    small = pygame.transform.smoothscale(surf, (max(1, w // factor), max(1, h // factor)))
    return pygame.transform.smoothscale(small, (w, h))


# --- distant kelp forest: dim silhouettes that sway slowly, deep behind everything ---
def build_deep_stalk(h, seed):
    rng = random.Random(seed)
    w = 96
    surf = pygame.Surface((w, int(h) + 12), pygame.SRCALPHA)
    col = (14, 50, 102, 255)
    pts = [(w / 2 + math.sin(i * 0.55 + seed) * 4, h + 6 - i * h / 14) for i in range(15)]
    pygame.draw.lines(surf, col, False, pts, 4)
    for i in range(2, 15):
        side = 1 if i % 2 else -1
        px, py = pts[i]
        ln = rng.uniform(46, 78) * (1 - i / 26)
        a = side * 0.95
        fx, fy = px + math.sin(a) * ln * 0.55, py - math.cos(a) * ln * 0.55
        ex, ey = px + math.sin(a * 0.4) * ln, py - ln * 0.95
        nx, ny = (-(ey - py), ex - px)
        nl = math.hypot(nx, ny) or 1.0
        wd = 9.0
        pygame.draw.polygon(surf, col, [(px, py), (fx + nx / nl * wd, fy + ny / nl * wd), (ex, ey), (fx - nx / nl * wd, fy - ny / nl * wd)])
    return surf


DEEP_SHAPES = [(build_deep_stalk(random.Random(i).uniform(230, 520) * VS ** 0.8, i)) for i in range(4)]
DEEP_ROT = {}
DEEP_STALKS = [(_doodad_rng.uniform(-40, SCREEN_WIDTH + 40), _doodad_rng.randrange(4), _doodad_rng.uniform(0, math.tau))
               for _ in range(max(14, SCREEN_WIDTH // 80))]


def deep_sprite(shape, step):
    key = (shape, step)
    spr = DEEP_ROT.get(key)
    if spr is None:
        spr = pygame.transform.rotate(DEEP_SHAPES[shape], step * 1.6)
        spr.set_alpha(62)
        DEEP_ROT[key] = spr
    return spr


# --- drifting jellyfish ---
def build_jelly(size, frame_i):
    w, h = int(size * 1.4), int(size * 3.2)
    spr = pygame.Surface((w, h), pygame.SRCALPHA)
    pulse = math.sin(frame_i / 6 * math.tau)
    bw, bh = size * (1.0 + 0.1 * pulse), size * (0.72 - 0.12 * pulse)
    cx = w / 2
    for k in range(6):
        tx = cx + (k - 2.5) * size * 0.16
        pts = [(tx + math.sin(k + j * 0.7 + frame_i * 0.5) * size * 0.08, bh * 0.6 + j * size * 0.3) for j in range(8)]
        pygame.draw.lines(spr, (170, 205, 245, 130), False, pts, 1)
    shaded_ellipse(spr, (cx - bw / 2, 2, bw, bh), (196, 220, 255), (110, 150, 225), 8)
    pygame.draw.ellipse(spr, (225, 240, 255, 150), (cx - bw * 0.28, 5, bw * 0.56, bh * 0.35))
    pygame.draw.arc(spr, (230, 240, 255, 200), (cx - bw / 2, 2, bw, bh * 1.5), 0.15, math.pi - 0.15, 1)
    spr.set_alpha(120)
    return spr


JELLY_FRAMES = {s: [build_jelly(s, i) for i in range(6)] for s in (30, 44, 58)}
JELLIES = [[_doodad_rng.uniform(0, SCREEN_WIDTH), _doodad_rng.uniform(WATER_TOP + 60, SCREEN_HEIGHT - 200),
            _doodad_rng.choice([30, 44, 58]), _doodad_rng.uniform(0, 6), _doodad_rng.uniform(-0.18, 0.18)] for _ in range(4)]


# --- a distant school of tiny fish crossing the back of the tank ---
def build_micro_fish():
    spr = pygame.Surface((26, 12), pygame.SRCALPHA)
    pygame.draw.ellipse(spr, (28, 74, 132, 255), (6, 2, 18, 8))
    pygame.draw.polygon(spr, (28, 74, 132, 255), [(8, 6), (0, 1), (0, 11)])
    spr.set_alpha(120)
    return spr


MICRO_FISH = build_micro_fish()
MICRO_FLIP = pygame.transform.flip(MICRO_FISH, True, False)
SCHOOL = {"x": SCREEN_WIDTH * 0.3, "y": WATER_TOP + 220 * VS, "dir": 1,
          "members": [(_doodad_rng.uniform(-90, 90), _doodad_rng.uniform(-40, 40), _doodad_rng.uniform(0, math.tau)) for _ in range(14)]}


def draw_deep_doodads(surface, clock):
    ox, oy = poff("deep")
    base_y = SCREEN_HEIGHT - SAND_HEIGHT - 50 + oy
    for x, shape, ph in DEEP_STALKS:
        step = max(-3, min(3, round((math.sin(clock * 0.011 + ph + x * 0.004) * 2.4 + eco.current * 20) / 1.6)))
        spr = deep_sprite(shape, step)
        r = DEEP_SHAPES[shape].get_height() / 2 - 6
        a = math.radians(step * 1.6)
        cxs, cys = x + ox - r * math.sin(a), base_y - r * math.cos(a)
        surface.blit(spr, spr.get_rect(center=(int(cxs), int(cys))))
    ox2, oy2 = poff("deep2")
    for j in JELLIES:
        j[1] -= 0.18
        j[0] += j[4] + math.sin(clock * 0.01 + j[3]) * 0.12
        if j[1] < WATER_TOP + 20:
            j[1] = SCREEN_HEIGHT - 150
            j[0] = _doodad_rng.uniform(0, SCREEN_WIDTH)
        frames = JELLY_FRAMES[j[2]]
        spr = frames[int(clock / 7 + j[3]) % 6]
        surface.blit(spr, (int(j[0] % SCREEN_WIDTH) + ox2, int(j[1]) + oy2))
    SCHOOL["x"] += 0.35 * SCHOOL["dir"]
    SCHOOL["y"] += math.sin(clock * 0.004) * 0.15
    if SCHOOL["x"] > SCREEN_WIDTH + 140 or SCHOOL["x"] < -140:
        SCHOOL["dir"] *= -1
        SCHOOL["y"] = WATER_TOP + _doodad_rng.uniform(120, 360) * VS
    spr = MICRO_FISH if SCHOOL["dir"] > 0 else MICRO_FLIP
    for mx, my, ph in SCHOOL["members"]:
        surface.blit(spr, (int(SCHOOL["x"] + mx + math.sin(clock * 0.02 + ph) * 12) + ox2, int(SCHOOL["y"] + my + math.cos(clock * 0.017 + ph) * 8) + oy2))


# --- foreground: big out-of-focus reef at the bottom corners, bokeh, bubbles and a passing silhouette ---
def build_fg_reef(seed, flip):
    rng = random.Random(seed)
    w, h = 230, 190   # drawn at half size, then blown up and blurred
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    for k in range(4):  # rounded rock mounds that fall away from the corner
        rw, rh = rng.randint(60, 110), rng.randint(40, 80)
        rx, ry = rng.randint(0, w - rw - 30), h - rh - rng.randint(0, 30)
        pts = smooth_closed([(rx, h + 4), (rx + 4, ry + rh * 0.5), (rx + rw * 0.3, ry + 6), (rx + rw * 0.7, ry), (rx + rw, ry + rh * 0.6), (rx + rw + 8, h + 4)], 5)
        shaded_polygon(surf, pts, (70, 104, 110), (20, 40, 54))
    cx = rng.randint(70, w - 100)
    for k in range(7):  # brain-coral dome
        r = 38 - k * 4
        pygame.draw.ellipse(surf, mix((130, 78, 108), (64, 32, 74), k / 7), (cx - r, h - 78 - r * 0.7 + k * 3, r * 2, r * 1.4))
    fx = w - rng.randint(60, 90)  # sea fan
    for k in range(15):
        a = math.pi * (0.12 + 0.76 * k / 14)
        pygame.draw.line(surf, (104, 56, 128), (fx, h - 28), (fx + math.cos(a) * 54, h - 36 - math.sin(a) * 66), 2)
    for ring in (0.5, 0.75, 0.97):
        pts = [(fx + math.cos(math.pi * (0.12 + 0.76 * k / 14)) * 54 * ring, h - 36 - math.sin(math.pi * (0.12 + 0.76 * k / 14)) * 66 * ring) for k in range(15)]
        pygame.draw.lines(surf, (130, 76, 156), False, pts, 1)
    for k in range(6):  # tube worms and a few kelp blades
        tx = rng.randint(10, w - 20)
        pygame.draw.line(surf, (200, 90, 70), (tx, h - 10), (tx, h - 10 - rng.randint(16, 34)), 3)
    for k in range(3):
        bx = rng.randint(10, w - 30)
        pygame.draw.lines(surf, (50, 100, 70), False, [(bx, h), (bx + 8, h - 40), (bx - 4, h - 80), (bx + 6, h - 120)], 6)
    big = pygame.transform.smoothscale(surf, (w * 2, h * 2))
    big = soft_blur(big, 5)
    big.fill((150, 172, 196, 255), special_flags=pygame.BLEND_RGBA_MULT)
    big.set_alpha(215)
    return pygame.transform.flip(big, True, False) if flip else big


FG_REEF_L = build_fg_reef(11, False)
FG_REEF_R = build_fg_reef(23, True)


def build_bokeh(r):
    spr = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
    for k in range(r, 0, -1):
        pygame.draw.circle(spr, (210, 235, 255, int(46 * (1 - k / r) ** 0.5 + 8)), (r + 1, r + 1), k)
    return spr


BOKEH = {r: build_bokeh(r) for r in (7, 11, 16)}
BOKEH_LIST = [[_doodad_rng.uniform(0, SCREEN_WIDTH), _doodad_rng.uniform(WATER_TOP, SCREEN_HEIGHT), _doodad_rng.choice([7, 11, 16]),
               _doodad_rng.uniform(0.12, 0.38), _doodad_rng.uniform(0, math.tau)] for _ in range(16)]


def build_big_bubble(r):
    spr = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
    pygame.draw.circle(spr, (210, 235, 255, 40), (r + 2, r + 2), r)
    pygame.draw.circle(spr, (235, 248, 255, 190), (r + 2, r + 2), r, 2)
    pygame.draw.ellipse(spr, (255, 255, 255, 220), (r * 0.5, r * 0.45, r * 0.5, r * 0.3))
    return spr


BIG_BUBBLES = {r: build_big_bubble(r) for r in (6, 9, 13)}
FG_BUBBLES = []


def build_passing_fish():
    w, h = 300, 130
    spr = pygame.Surface((w, h), pygame.SRCALPHA)
    col = (8, 30, 70, 255)
    pygame.draw.ellipse(spr, col, (60, 24, 210, 82))
    pygame.draw.polygon(spr, col, [(76, 64), (10, 14), (30, 64), (10, 114)])
    pygame.draw.polygon(spr, col, [(150, 26), (190, 0), (225, 30)])
    spr = soft_blur(spr, 4)
    spr.set_alpha(110)
    return spr


PASSING_FISH = build_passing_fish()
PASSING = {"x": -400.0, "y": 300.0, "dir": 1, "wait": 900}


def draw_fore_doodads(surface, clock):
    # passing, very out-of-focus fish
    p = PASSING
    if p["wait"] > 0:
        p["wait"] -= 1
        if p["wait"] == 0:
            p["dir"] = random.choice([-1, 1])
            p["x"] = -340 if p["dir"] > 0 else SCREEN_WIDTH + 340
            p["y"] = random.uniform(WATER_TOP + 120, SCREEN_HEIGHT - 260)
    else:
        p["x"] += 1.1 * p["dir"]
        spr = PASSING_FISH if p["dir"] > 0 else pygame.transform.flip(PASSING_FISH, True, False)
        ox, oy = poff("fg3")
        surface.blit(spr, (int(p["x"]) + ox, int(p["y"] + math.sin(clock * 0.01) * 14) + oy))
        if p["x"] < -420 or p["x"] > SCREEN_WIDTH + 420:
            p["wait"] = random.randint(1500, 3600)
    ox, oy = poff("fg2")
    for b in BOKEH_LIST:
        b[1] -= b[3]
        b[0] += math.sin(clock * 0.01 + b[4]) * 0.2
        if b[1] < WATER_TOP - 20:
            b[1] = SCREEN_HEIGHT + 20
            b[0] = random.uniform(0, SCREEN_WIDTH)
        spr = BOKEH[b[2]]
        surface.blit(spr, (int(b[0]) + ox - b[2], int(b[1]) + oy - b[2]))
    if clock % 140 == 0 and len(FG_BUBBLES) < 7:
        FG_BUBBLES.append([random.uniform(40, SCREEN_WIDTH - 40), SCREEN_HEIGHT + 10, random.choice([6, 9, 13]), random.uniform(1.0, 2.2), random.uniform(0, 6)])
    for b in FG_BUBBLES[:]:
        b[1] -= b[3]
        b[0] += math.sin(clock * 0.05 + b[4]) * 0.6
        if b[1] < WATER_TOP - 20:
            FG_BUBBLES.remove(b)
            continue
        spr = BIG_BUBBLES[b[2]]
        surface.blit(spr, (int(b[0]) + ox - b[2], int(b[1]) + oy - b[2]))
    fx, fy = poff("fg1")
    surface.blit(FG_REEF_L, (-200 + fx, SCREEN_HEIGHT - FG_REEF_L.get_height() + 90 + fy))
    surface.blit(FG_REEF_R, (SCREEN_WIDTH - FG_REEF_R.get_width() + 200 + fx, SCREEN_HEIGHT - FG_REEF_R.get_height() + 90 + fy))


HELP_COLUMNS = [
    ("TANK", [("1 - 3", "Choose feed type"), ("Left click", "Drop food / place tool"), ("Shift-click", "Select a fish"),
              ("Right click", "Tap the glass"), ("Z", "Follow selected fish"), ("W", "Water change"), ("E", "Random event"),
              ("D", "Cycle build tool"), ("F5 / F9", "Save / load tank"), ("R", "Reset the reef")]),
    ("VIEW", [("H", "Show / hide HUD"), ("J", "Show / hide journal"), ("P", "Take a photo"), ("N", "Cycle lighting mode"),
              ("T", "Pause day / night"), ("B", "Cycle background art"), ("X", "Parallax on / off"), ("M", "Next music track"),
              ("V", "Mute / unmute")]),
    ("DESIGN", [("Home", "Planting mode"), ("Ins", "Before / after"), ("PgDn", "Record a reef tour"), ("F12", "Record timelapse"),
                ("D > TRIM", "Prune plants"), ("F2", "Social web"), ("F6 / F7", "Rename / star fish"), ("F8", "Fish story, M memorial"), (",  /  ;", "Shop, dashboard, test kit"),
                ("G / PgUp", "Goals / photo album"), ("Tab / F4 / .", "Strains / show / scapes"), ("U / `", "Medicine / soundscape"),
                ("F1", "This help"), ("Esc", "Close help / quit")]),
]
show_help = False
_help_surf = [None]
def draw_help(surface):
    """A modal listing every control (F1). Built once and cached."""
    if _help_surf[0] is None:
        title_f = pygame.font.SysFont("Arial", 26, bold=True)
        head_f = pygame.font.SysFont("Arial", 17, bold=True)
        key_f = pygame.font.SysFont("Consolas", 16, bold=True)
        txt_f = pygame.font.SysFont("Arial", 16)
        row_h, col_w, pad = 24, 316, 26
        per_row = max(1, min(len(HELP_COLUMNS), (SCREEN_WIDTH - 2 * pad - 40) // col_w))   # wrap the columns to fit the screen
        bands = [HELP_COLUMNS[i:i + per_row] for i in range(0, len(HELP_COLUMNS), per_row)]
        band_h = [34 + max(len(c[1]) for c in band) * row_h + 10 for band in bands]
        w, h = pad * 2 + col_w * per_row, pad * 2 + 40 + sum(band_h) + 22
        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(panel, (8, 20, 40, 238), (0, 0, w, h), border_radius=14)
        pygame.draw.rect(panel, (120, 190, 230, 255), (0, 0, w, h), 2, border_radius=14)
        panel.blit(title_f.render("Keyboard & mouse", True, (235, 245, 255)), (pad, pad - 4))
        y0 = pad + 40
        for band, bh in zip(bands, band_h):
            for ci, (head, items) in enumerate(band):
                x = pad + ci * col_w
                panel.blit(head_f.render(head, True, (120, 200, 240)), (x, y0))
                for ri, (key, desc) in enumerate(items):
                    y = y0 + 30 + ri * row_h
                    panel.blit(key_f.render(key, True, (255, 214, 120)), (x, y))
                    panel.blit(txt_f.render(desc, True, (214, 226, 238)), (x + 128, y + 1))
            y0 += bh
        panel.blit(txt_f.render("Press F1 or Esc to close", True, (150, 175, 200)), (pad, h - pad - 2))
        _help_surf[0] = panel
    panel = _help_surf[0]
    dim = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    dim.fill((0, 0, 0, 110))
    surface.blit(dim, (0, 0))
    surface.blit(panel, panel.get_rect(center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)))



while True:
    if current_state == STATE_WELCOME:
        br = draw_welcome_screen()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.MOUSEBUTTONDOWN and br.collidepoint(world_mouse(e.pos)):
                current_state = STATE_AQUARIUM
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_SPACE:
                    current_state = STATE_AQUARIUM

    else:
        frame += 1
        if frame % LOG_INTERVAL == 0:
            starving_count = 0
            log_output = ""
            fish_counts = {}

            for f in fishes:
                fish_type = f.__class__.__name__
                fish_counts[fish_type] = fish_counts.get(fish_type, 0) + 1
                if f.hunger > 70:
                    log_output += f"[{fish_type} #{getattr(f, 'id', '???')}] "
                    starving_count += 1

            print("--- Current Tank Population ---")
            sorted_fish = sorted(fish_counts.items(), key=lambda item: item[1], reverse=True)
            for species, count in sorted_fish:
                print(f"{species}: {count}")

            if starving_count > 0:
                print(f"\n--- ALERT: STARVING FISH DETECTED ({starving_count}) ---")
                print(log_output.strip())
                print("---------------------------------------------------\n")
            if starving_count > 10:
                print("!!! CRITICAL STARVATION: MASSIVE ALGAE BLOOM TRIGGERED !!!")
                for _ in range(50):
                    new_algae = (
                        random.randint(20, SCREEN_WIDTH - 20),
                        random.randint(int(WATER_TOP + 220 * VS), SCREEN_HEIGHT - SAND_HEIGHT)
                    )
                    algae.append(new_algae)

        update_parallax()
        bgx, bgy = poff("bg")
        screen.blit(bg_image, (bgx - BG_MARGIN, bgy - BG_MARGIN))
        screen.blit(water_gradient, (0, 0))
        screen.blit(far_ridge, (-40 + poff("far")[0], poff("far")[1]))
        draw_deep_doodads(screen, PLANT_CLOCK)

        auto_feed_timer -= 1
        if auto_feed_timer <= 0:
            if len(pellets) < 15:
                pellets.append(FoodPellet(random.randint(50, SCREEN_WIDTH - 50), WATER_TOP))
            auto_feed_timer = 100

        update_mouse_track()
        eco.update()
        process_respawns()
        if not PM["on"]:
            reef_update()
        if eco.t % 600 == 0:
            plant_care()
        for p in (() if PM["on"] else predators[:]):
            p.update()
            if not p.alive:
                predators.remove(p)
        for v in (() if PM["on"] else visitors[:]):
            v.update()
            if not v.alive:
                visitors.remove(v)

        for f in (() if PM["on"] else fishes[:]):   # planting mode: the fish are put away, nothing swims or ages
            if not f.alive:  # eaten this frame; a newcomer swims in later
                record_death(f, "eaten")
                fishes.remove(f)
                respawn_queue.append((eco.t + random.randint(300, 800), "fish"))
                continue
            if isinstance(f, ClownFish):
                f.behavior(fishes, algae, krills)
            else:
                f.behavior(fishes)
            prey_social(f)
            fish_life(f)
            f.update(pellets, algae)
            if not f.alive:  # starved, old or ill
                record_death(f)
                fishes.remove(f)
                respawn_queue.append((eco.t + random.randint(120, 360), "fish"))
        eco.refresh_moods()
        update_plants()

        plant_tick += 1
        plants_turn = plant_tick % 3 == 0   # plants sway slowly and are the costliest layer: redraw them every third frame
        for name, layer in layer_surfs.items():
            if name != "plants" or plants_turn:
                layer.fill((0, 0, 0, 0))
        L_far, L_mid, L_plants, L_near = (layer_surfs[k] for k in ("far", "mid", "plants", "near"))
        if not PM["on"]:
            shark_school.update_and_draw(L_far)
        entities = [] if PM["on"] else sorted(fishes + predators + visitors, key=lambda e: e.z)
        for e in entities:
            if e.dz <= LAYER_FAR:
                e.draw(L_far)
        for r in rocks:
            if r.z < LAYER_FAR:
                r.draw(L_far)
        for e in entities:
            if LAYER_FAR < e.dz <= LAYER_MID:
                e.draw(L_mid)
        for r in rocks:
            if LAYER_FAR <= r.z < 0.95:
                r.draw(L_mid)
        draw_stations(L_mid, False)
        if plants_turn:
            for p in plants:
                p.draw(L_plants, frame)
        for e in entities:
            if e.dz > LAYER_MID:
                e.draw(L_near)
        for r in rocks:
            if r.z >= 0.95:
                r.draw(L_near)
        draw_stations(L_near, True)
        for egg in eggs:
            egg.draw(L_near)
        for p in pebbles:
            p.draw(L_near)
        for c in (() if PM["on"] else crawlers):
            c.update()
            c.draw(L_near)

        screen.blit(L_far, poff("far"))
        screen.blit(sand_layer, (0, SCREEN_HEIGHT - 120), area=pygame.Rect(0, SCREEN_HEIGHT - 120, SCREEN_WIDTH, 120))
        screen.blit(L_mid, (0, 0))
        screen.blit(L_plants, poff("plants"))
        screen.blit(L_near, poff("near"))

        draw_sick(screen)
        for s in (() if PM["on"] else shimps):
            s.update(algae)
            shrimp_flee(s)
            s.draw(screen)
        for k in (() if PM["on"] else krills):
            update_krill(k)
            k.draw(screen)

        for s in snow:
            s.update()
            s.draw(screen)

        screen.blit(CAUSTIC_OVERLAYS[(frame // 4) % CAUSTIC_FRAMES], (poff('bg')[0] // 2, 0), special_flags=pygame.BLEND_RGB_ADD)

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if pm_event(e):
                continue
            if life_event(e):
                continue
            if x_event(e):
                continue
            if panel_event(e):
                continue
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_F1:
                    show_help = not show_help
                elif e.key == pygame.K_ESCAPE and show_help:
                    show_help = False
                elif e.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if e.key == pygame.K_F12:
                    rec_toggle()
                if e.key == pygame.K_x:
                    PARALLAX_ON = not PARALLAX_ON
                    light_notif_text = "Parallax: " + ("ON" if PARALLAX_ON else "OFF")
                    light_notif_alpha = 255
                if e.key == pygame.K_v:
                    is_muted = not is_muted
                    if is_muted:
                        pygame.mixer.music.set_volume(0)
                        light_notif_text = "Audio: MUTED"
                    else:
                        pygame.mixer.music.set_volume(0.7)
                        light_notif_text = "Audio: ON"
                    light_notif_alpha = 255
                if e.key == pygame.K_m:
                    current_music_idx = (current_music_idx + 1) % len(music_files)
                    try:
                        pygame.mixer.music.stop()
                        pygame.mixer.music.load(get_path(music_files[current_music_idx]))
                        pygame.mixer.music.set_volume(0.7)
                        pygame.mixer.music.play(-1)
                        light_notif_text = f"NOW PLAYING: {music_files[current_music_idx]}"
                        light_notif_alpha = 255
                    except pygame.error:
                        print(f"Error loading: {music_files[current_music_idx]}")
                if e.key == pygame.K_n:
                    current_light_idx = (current_light_idx + 1) % len(LIGHT_MODES)
                    light_notif_text = f"Mode: {LIGHT_MODES[current_light_idx]['name']}"
                    light_notif_alpha = 255
                if e.key == pygame.K_b:
                    bg_index = (bg_index + 1) % len(bg_files)
                    light_notif_text = f"ART CHANGED TO: {bg_files[bg_index]}"
                    light_notif_alpha = 255
                    try:
                        bg_image = load_bg(bg_files[bg_index])
                    except Exception:
                        pass
                if e.key == pygame.K_r:
                    current_state, frame = STATE_WELCOME, 0
                    fishes = []
                    shimps = [TinyShrimp() for _ in range(20)]
                    shark_school = SharkSchool()
                    krills = [Krill() for _ in range(40)]
                    rebuild_world()
                    algae.clear()
                    pellets.clear()
                    bubbles.clear()
                    init_ecosystem()
                    fishes[:] = spawn_reef_population()
                if e.key == pygame.K_h:
                    eco.show_hud = not eco.show_hud
                if e.key == pygame.K_t:
                    eco.cycle_on = not eco.cycle_on
                    notify("Day/night cycle: " + ("RUNNING" if eco.cycle_on else "PAUSED"))
                if e.key == pygame.K_e:
                    eco.start_event()
                if e.key == pygame.K_j:
                    eco.show_journal = not eco.show_journal
                if e.key == pygame.K_p:
                    eco.photo = True
                if e.key == pygame.K_z and eco.selected is not None:
                    eco.follow = not eco.follow
                if e.key == pygame.K_w:
                    eco.water = min(100.0, eco.water + 35)
                    chem_water_change()
                    play_sfx("bubble")
                    notify("Water change: the tank is fresher", log=True)
                if e.key == pygame.K_d:
                    eco.decor_idx = (eco.decor_idx + 1) % len(DECOR_TOOLS)
                    notify("Build tool: " + DECOR_TOOLS[eco.decor_idx] + (" (click to place)" if eco.decor_idx else ""), log=False)
                if e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    eco.feed_idx = e.key - pygame.K_1
                    notify("Feed: " + FEEDS[eco.feed_idx], log=False)
                if e.key == pygame.K_F5:
                    save_game()
                if e.key == pygame.K_F9:
                    load_game()
            if e.type == pygame.MOUSEBUTTONDOWN:
                tool = DECOR_TOOLS[eco.decor_idx]
                if e.button == 2 or (e.button == 1 and pygame.key.get_mods() & pygame.KMOD_SHIFT):
                    pick_fish(pygame.Vector2(world_mouse(e.pos)))
                elif e.button == 1 and tool == "TRIM":
                    trim_plants(world_mouse(e.pos)[0])
                elif e.button == 1 and tool != "OFF":
                    place_decor(tool, world_mouse(e.pos)[0])
                elif e.button == 1:
                    if eco.selected is not None and eco.follow is False and not any(
                            f.pos.distance_to(pygame.Vector2(world_mouse(e.pos))) < 60 for f in fishes):
                        eco.selected = None
                    drop_feed(world_mouse(e.pos))
                elif e.button == 3:
                    eco.tap(world_mouse(e.pos))

        if frame % ALGAE_SPAWN_RATE == 0 and len(algae) < 35:
            algae.append((random.randint(10, SCREEN_WIDTH - 10), random.randint(WATER_TOP + 20, SCREEN_HEIGHT - SAND_HEIGHT - 60)))

        for a in algae:
            pygame.draw.circle(screen, CLR_ALGAE, a, 3)

        for p in pellets[:]:
            p.update()
            p.draw(screen)

        for b in bubbles[:]:
            b.update()
            b.draw(screen)
            if b.pos.y < 80:
                bubbles.remove(b)

        draw_fx(screen)
        draw_fore_doodads(screen, PLANT_CLOCK)
        draw_foreground(screen, frame)
        screen.blit(surface_haze, (0, 0))
        draw_daylight(screen)
        draw_krill_glow(screen)

        mode = LIGHT_MODES[current_light_idx]

        if mode["name"] == "RGB STROBE":
            t = pygame.time.get_ticks() * 0.0005
            r = int(127 + 127 * math.sin(t))
            g = int(127 + 127 * math.sin(t + 2))
            b = int(127 + 127 * math.sin(t + 4))
            light_surf.fill((r, g, b, 40))
        else:
            light_surf.fill(mode["color"])

        draw_social(screen)
        screen.blit(light_surf, (0, 0))
        draw_emotes(screen)
        draw_selection(screen)
        apply_follow_cam(screen)
        apply_tour_cam(screen)
        cap_tick(screen)
        if eco.photo:  # captured before the HUD goes on, so the picture is clean
            eco.photo = False
            take_photo(screen)
        rec_capture(screen)
        draw_ui(screen)
        draw_persona_card(screen)
        draw_plant_mode(screen)
        draw_panels(screen)
        draw_life_panels(screen)
        draw_x_panels(screen)
        draw_x2_panels(screen)
        if show_help:
            draw_help(screen)
    if light_notif_alpha > 0:
        text_surf = notif_font.render(light_notif_text, True, (220, 220, 220))
        notif_surf = pygame.Surface(text_surf.get_size(), pygame.SRCALPHA)
        notif_surf.blit(text_surf, (0, 0))
        notif_surf.set_alpha(light_notif_alpha)
        padding = 20
        screen.blit(notif_surf, (SCREEN_WIDTH - text_surf.get_width() - padding, padding))
        light_notif_alpha = max(0, light_notif_alpha - 2)

    try:
        pygame.transform.smoothscale(screen, (DISPLAY_W, DISPLAY_H), display)
    except (ValueError, pygame.error):
        display.blit(pygame.transform.scale(screen, (DISPLAY_W, DISPLAY_H)), (0, 0))
    pygame.display.flip()
    clock.tick(60)
    frame += 1