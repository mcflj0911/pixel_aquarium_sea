import pygame
import random
import math
import sys
import os
from collections import deque

is_muted = False
pygame.init()
info = pygame.display.Info()
ASSET_PATH = "doodads"
SCREEN_WIDTH = info.current_w - 300
SCREEN_HEIGHT = 600
SAND_HEIGHT = 40
WATER_TOP = 80
ALGAE_SPAWN_RATE = 10
MAX_HUNGER = 100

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
    new_pebbles = []
    for i in range(count):
        p = Pebble()
        section_width = SCREEN_WIDTH / count
        p.x = (i * section_width) + random.randint(-20, 20)
        p.z = random.uniform(0.5, 1.6)
        floor_min = SCREEN_HEIGHT - SAND_HEIGHT
        floor_max = SCREEN_HEIGHT - 10
        z_factor = (p.z - 0.5) / (1.6 - 0.5)
        p.y_offset = (z_factor * (SAND_HEIGHT - 20)) + random.randint(-5, 5)
        p.y = floor_min + p.y_offset
        new_pebbles.append(p)
    return sorted(new_pebbles, key=lambda p: p.z)


class Rock:
    def __init__(self, x=None, z=None, y_offset=0):
        self.z = z if z is not None else random.uniform(0.7, 1.2)
        self.pos_x = x if x is not None else random.randint(0, SCREEN_WIDTH)

        self.base_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(self.pos_x * 0.02) * 5 + math.cos(self.pos_x * 0.05) * 2
        self.y_offset = y_offset

        try:
            original_img = pygame.image.load(get_path('rock.png')).convert_alpha()
            size_mod = 0.25 if y_offset == 0 else 0.2
            width = int(original_img.get_width() * self.z * size_mod)
            height = int(original_img.get_height() * self.z * size_mod)

            if y_offset < -20:
                height = int(height * 0.7)

            self.image = pygame.transform.scale(original_img, (width, height))
            if random.random() > 0.5:
                self.image = pygame.transform.flip(self.image, True, False)
        except:
            self.image = pygame.Surface((int(30 * self.z), int(20 * self.z)), pygame.SRCALPHA)
            pygame.draw.ellipse(self.image, (70, 72, 75), self.image.get_rect())

    def draw(self, surface):
        sink = int(35 * self.z) if self.y_offset >= 0 else 0
        rect = self.image.get_rect(midbottom=(self.pos_x, int(self.base_y + self.y_offset + sink)))

        temp_img = self.image.copy()

        shade = 0.3 + (self.z - 0.7) * (0.7 / 0.5)
        shade = max(0.2, min(1.0, shade))

        temp_img.fill((int(255 * shade), int(255 * shade), int(255 * shade)),
                      special_flags=pygame.BLEND_RGB_MULT)

        surface.blit(temp_img, rect)


def create_hardscape():
    new_rocks = []
    # Define how many main reef "outcroppings" we want
    num_clusters = random.randint(4, 6)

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
            num_layers = random.randint(1, 3) if i < 3 else 1

            for layer in range(num_layers):
                # Vertical stacking with slight horizontal jitter for crags
                y_off = -(layer * 18)
                jitter_x = x + random.randint(-10, 10)

                new_rocks.append(Rock(x=jitter_x, z=cluster_z, y_offset=y_off))

    # Add a few "stray" rocks in the sandy channels for realism
    for _ in range(5):
        new_rocks.append(Rock())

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

class Plant:
    def __init__(self, x, species_type):
        self.pos_x = x
        self.species = species_type
        if species_type == "Vallisneria":
            self.segments = random.randint(15, 25)
            self.sway_speed = random.uniform(0.01, 0.02)
        elif species_type == "Anubias":
            self.segments = random.randint(4, 7)
            self.sway_speed = random.uniform(0.005, 0.01)
        else:
            self.segments = random.randint(8, 14)
            self.sway_speed = random.uniform(0.02, 0.04)

        self.sway_offset = random.uniform(0, math.pi * 2)
        self.tint = random.randint(-20, 20)

    def draw(self, surface, frame):
        base_y = (SCREEN_HEIGHT - SAND_HEIGHT) + math.sin(self.pos_x * 0.02) * 5 + math.cos(self.pos_x * 0.05) * 2

        if random.random() < 0.002:
            bubbles.append(Bubble(self.pos_x, base_y))

        for i in range(self.segments):
            taper = 1.0 - (i / self.segments)
            sway_intensity = (i ** 1.5) * 0.8
            sway = math.sin(frame * self.sway_speed + self.sway_offset + (i * 0.2)) * sway_intensity
            px, py = self.pos_x + sway, base_y - (i * 10 * (0.8 + taper * 0.2))

            if self.species == "Anemone":
                pink_factor = i / self.segments
                r = int(100 * (1 - pink_factor) + (220 + self.tint) * pink_factor)
                g = int((80 + self.tint) * (1 - pink_factor) + 120 * pink_factor)
                b = int(120 * (1 - pink_factor) + 200 * pink_factor)

                tentacle_col = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
                base_col = (max(0, min(255, r - 40)), max(0, min(255, g - 40)), max(0, min(255, b - 40)))

                if i == 0:
                    pygame.draw.ellipse(surface, base_col, (px - 15, py - 5, 30, 15))

                num_tentacles = 8
                t = pygame.time.get_ticks() * 0.003

                for j in range(num_tentacles):
                    angle = (j * (math.pi * 2 / num_tentacles)) + (i * 0.2)
                    sway = math.sin(t + i * 0.5 + j) * (i * 2)
                    length = (12 * taper + 10)
                    lx = px + math.cos(angle) * length + sway
                    ly = py + math.sin(angle) * (length * 0.5) - (i * 2)
                    thickness = max(1, int(4 * (1 - i / self.segments) + 1))
                    pygame.draw.line(surface, tentacle_col, (px, py), (lx, ly), thickness)

                    if i > self.segments * 0.5:
                        tip_size = 2 if i == self.segments else 1
                        pygame.draw.circle(surface, (min(255, r + 50), min(255, g + 20), b), (int(lx), int(ly)),
                                           tip_size)

                pygame.draw.circle(surface, base_col, (int(px), int(py)), thickness + 1)

            elif self.species == "TigerLotus":
                pulse = math.sin(frame * 0.05) * 15
                r = max(0, min(255, 160 + self.tint + pulse))
                g = max(0, min(255, 40 + self.tint // 2))
                b = max(0, min(255, 60 + self.tint))

                leaf_col = (r, g, b)
                mottle_col = (max(0, r - 60), max(0, g - 20), max(0, b - 20))
                stem_col = (max(0, r - 80), 30, 40)

                prev_py = base_y - ((i - 1) * 12) if i > 0 else base_y
                prev_px = self.pos_x + math.sin(frame * self.sway_speed + self.sway_offset + ((i - 1) * 0.2)) * (
                            (i - 1) ** 1.5) * 0.8 if i > 0 else self.pos_x
                pygame.draw.line(surface, stem_col, (px, py), (prev_px, prev_py), 2)

                lw, lh = (20 * (1 - taper) + 15), (12 * (1 - taper) + 8)
                leaf_surf = pygame.Surface((lw * 2, lh * 2), pygame.SRCALPHA)
                pygame.draw.ellipse(leaf_surf, (*leaf_col, 210), (0, 0, lw * 2, lh * 2))

                for s in range(3):
                    dot_x = random.Random(i + s).randint(int(lw * 0.5), int(lw * 1.5))
                    dot_y = random.Random(i + s).randint(int(lh * 0.5), int(lh * 1.5))
                    pygame.draw.circle(leaf_surf, (*mottle_col, 150), (dot_x, dot_y), int(3 * (1 - taper) + 2))

                rot_angle = (i * 45) + (sway * 2)
                final_leaf = pygame.transform.rotate(leaf_surf, rot_angle)
                surface.blit(final_leaf, (px - final_leaf.get_width() // 2, py - final_leaf.get_height() // 2))

                if i == self.segments - 1:
                    shine_rect = (px - 5, py - 5, 10, 5)
                    pygame.draw.ellipse(surface, (255, 255, 255, 100), shine_rect)

            elif self.species == "SeaGrass":
                prev_px, prev_py = self.pos_x, base_y
                r = max(0, min(255, 30 + (i * 12) + self.tint))
                g = max(0, min(255, 130 + (i * 8) + self.tint))
                b = max(0, min(255, 40))
                grass_col = (r, g, b, 210)

                short_py = base_y - (base_y - py) * 0.5
                prev_short_py = base_y - (base_y - prev_py) * 0.5
                num_blades = 8

                for j in range(num_blades):
                    blade_offset = (j - num_blades // 2) * 7
                    minimal_sway = (sway * 0.4) * (i * 0.1 + 1)
                    subtle_shiver = math.sin(pygame.time.get_ticks() * 0.002 + j * 0.8) * 3
                    total_offset = minimal_sway + subtle_shiver
                    cur_px = px + blade_offset + total_offset
                    cur_py = short_py
                    p_px = prev_px + blade_offset if i > 0 else self.pos_x + blade_offset
                    p_py = prev_short_py if i > 0 else base_y
                    thickness = max(1, int(5 * taper))
                    pygame.draw.line(surface, (max(0, r - 20), max(0, g - 30), 20), (p_px + 1, p_py),
                                     (cur_px + 1, cur_py), thickness)
                    pygame.draw.line(surface, grass_col, (p_px, p_py), (cur_px, cur_py), thickness)

                if i == 0:
                    pygame.draw.ellipse(surface, (90, 85, 70), (self.pos_x - 30, base_y - 3, 60, 10))

            elif self.species == "Vallisneria":
                v_green = max(0, min(255, 90 + self.tint + (i * 2)))
                leaf_col, edge_col = (30, v_green, 40), (40, v_green + 30, 50)
                current_y, width = base_y - (i * 12), 10 * taper + 3
                final_px, final_py = px, py

                if current_y < WATER_TOP:
                    over_surface = WATER_TOP - current_y
                    trail_offset = over_surface * (1.2 + math.sin(frame * 0.02) * 0.2)
                    final_px, final_py = px + trail_offset, WATER_TOP

                pygame.draw.line(surface, leaf_col, (px, py), (final_px, final_py), int(width))
                if width > 4:
                    pygame.draw.line(surface, edge_col, (px - width // 3, py), (final_px - width // 3, final_py), 1)

                highlight_surf = pygame.Surface((int(width), 12), pygame.SRCALPHA)
                pygame.draw.rect(highlight_surf, (200, 255, 200, 40), (0, 0, int(width // 2), 12))
                surface.blit(highlight_surf, (final_px - width // 2, final_py))

            elif self.species == "Kelp":
                r = max(0, min(255, 100 + self.tint))
                g = max(0, min(255, 90 + self.tint))
                b = max(0, min(255, 40))
                stem_col = (r - 20, g - 20, b - 10)
                blade_col = (r, g, b, 180)
                prev_px, prev_py = self.pos_x, base_y

                pygame.draw.line(surface, stem_col, (self.pos_x, base_y) if i == 0 else (prev_px, prev_py), (px, py), 3)

                if i >= 1:
                    bw, bh = 15 * taper + 5, 60 * taper + 40
                    blade_surf = pygame.Surface((bw * 4, bh * 2), pygame.SRCALPHA)
                    bulb_y = bh // 2
                    pygame.draw.ellipse(blade_surf, stem_col, (bw, bulb_y, 8 * taper + 4, 12 * taper + 6))

                    blade_pts = [
                        (bw + 4, bulb_y),
                        (bw + 15, bulb_y - bh // 2),
                        (bw + 5, bulb_y - bh),
                        (bw - 5, bulb_y - bh // 2)
                    ]

                    pygame.draw.polygon(blade_surf, blade_col, blade_pts)
                    pygame.draw.lines(blade_surf, stem_col, False, [blade_pts[0], blade_pts[2]], 1)

                    blade_rot = sway * 5 + math.sin(pygame.time.get_ticks() * 0.002 + i) * 20
                    rot_blade = pygame.transform.rotate(blade_surf, blade_rot)
                    surface.blit(rot_blade, rot_blade.get_rect(center=(px, py)))

                if i == 0:
                    for j in range(5):
                        root_x = self.pos_x + (j - 2) * 8
                        mid_x = self.pos_x + (j - 2) * 4
                        points = [
                            (self.pos_x, base_y),
                            (mid_x, base_y + 5),
                            (root_x, base_y + 12)
                        ]
                        pygame.draw.lines(surface, (60, 50, 30), False, points, 2)

def create_plants(count=80):
    new_plants = []
    for i in range(count):
        section_width = SCREEN_WIDTH / count
        x = (i * section_width) + random.randint(-15, 15)
        dist_from_center = abs(x - SCREEN_WIDTH // 2)

        if dist_from_center > SCREEN_WIDTH * 0.35:
            species = random.choice(["Kelp", "Vallisneria"])
        elif dist_from_center > SCREEN_WIDTH * 0.15:
            species = random.choice(["TigerLotus", "Anubias", "Vallisneria"])
        else:
            if random.random() > 0.6:
                species = random.choice(["SeaGrass", "Anemone", "Anubias"])
            else:
                continue
        new_plants.append(Plant(x, species))
    return new_plants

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
        self.pos.x += math.sin(pygame.time.get_ticks() * 0.01) * 0.5

    def draw(self, surface):
        pygame.draw.circle(surface, (220, 240, 255), (int(self.pos.x), int(self.pos.y)), 1)

class Fish:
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

    def get_depth_color(self, base_color):
        dim = 0.4 + (self.z * 0.6)
        r = max(0, min(255, int(base_color[0] * dim)))
        g = max(0, min(255, int(base_color[1] * dim)))
        b = max(0, min(255, int(base_color[2] * dim)))
        return (r, g, b)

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
            self.apply_force((target_pos - self.pos).normalize() * 0.2)
            if self.pos.distance_to(target_pos) < 10:
                self.hunger = max(0, self.hunger - (20 if is_alg else 60))
                if is_alg:
                    algae.remove(target_ref)
                else:
                    pellets.remove(target_ref)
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
            dir = (target.pos - self.pos).normalize()
            hunger_drive = 0.4 + (self.hunger / 200.0)
            self.apply_force(dir * hunger_drive)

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
        self.draw_shadow(surface, 15)
        z, x, y = self.z, self.pos.x, self.pos.y
        facing = self.vel.x >= 0

        if hasattr(self, 'mouth_open_timer') and self.mouth_open_timer > 0:
            self.mouth_open_timer -= 1
        else:
            self.mouth_open_timer = 0

        surf_w, surf_h = int(180 * z), int(140 * z)
        fish_surf = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        cx, cy = surf_w // 2, surf_h // 2
        main_color = self.get_depth_color(self.base_color)
        t = pygame.time.get_ticks() * 0.008

        def draw_clown_fin(rect):
            pygame.draw.ellipse(fish_surf, main_color, rect)
            pygame.draw.ellipse(fish_surf, self.trim_color, rect, max(1, int(2 * z)))

        draw_clown_fin((cx - 20 * z, cy - 35 * z, 50 * z, 30 * z))
        draw_clown_fin((cx - 10 * z, cy + 10 * z, 30 * z, 25 * z))

        belly_bulge = max(0, (self.full_threshold - self.hunger) * 0.15 * z)
        body_rect = (cx - 50 * z, cy - 25 * z, 100 * z, 50 * z + belly_bulge)
        pygame.draw.ellipse(fish_surf, main_color, body_rect)

        if self.mouth_open_timer > 0:
            gape = 8 * z
            mouth_rect = (cx + 35 * z, cy - 5 * z, 15 * z, 12 * z + gape)
            pygame.draw.ellipse(fish_surf, (40, 10, 0), mouth_rect)
            pygame.draw.ellipse(fish_surf, self.trim_color, mouth_rect, 1)

        for s in self.stripes:
            sw = s['w'] * z
            sh = (48 * z + belly_bulge) * s['h_m']
            sx = cx + s['ox'] * z
            sy = cy - (sh / 2) + s['oy'] * z
            s_rect = (sx, sy, sw, sh)
            pygame.draw.ellipse(fish_surf, self.stripe_color, s_rect)
            pygame.draw.ellipse(fish_surf, self.trim_color, s_rect, 1)

        sway = math.sin(t) * 8 * z
        tail_rect = (cx - 75 * z, cy - 20 * z + sway, 35 * z, 40 * z)
        pygame.draw.ellipse(fish_surf, main_color, tail_rect)
        pygame.draw.ellipse(fish_surf, self.trim_color, tail_rect, max(1, int(2 * z)))

        ex, ey = int(cx + 35 * z), int(cy - 8 * z)
        pygame.draw.circle(fish_surf, (255, 255, 255), (ex, ey), int(7 * z))
        pygame.draw.circle(fish_surf, (10, 10, 10), (ex, ey), int(4 * z))

        final = fish_surf if facing else pygame.transform.flip(fish_surf, True, False)
        rotated = pygame.transform.rotate(final, self.angle if facing else -self.angle)
        surface.blit(rotated, rotated.get_rect(center=(int(x), int(y))))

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
        self.draw_shadow(surface, 15)
        z, x, y = self.z, self.pos.x, self.pos.y
        facing = self.vel.x >= 0

        surf_w, surf_h = int(180 * z), int(140 * z)
        fish_surf = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        cx, cy = surf_w // 2, surf_h // 2

        body_color = self.get_depth_color(self.base_color)
        fin_color = self.get_depth_color(self.accent_color)
        t = pygame.time.get_ticks() * 0.008

        # 1. Draw Fins First (so they are 'underneath' the body edges)
        def draw_sebae_fin(rect, color):
            pygame.draw.ellipse(fish_surf, color, rect)
            pygame.draw.ellipse(fish_surf, self.trim_color, rect, max(1, int(2 * z)))

        draw_sebae_fin((cx - 20 * z, cy - 35 * z, 55 * z, 30 * z), fin_color)
        draw_sebae_fin((cx - 10 * z, cy + 10 * z, 35 * z, 28 * z), fin_color)

        sway = math.sin(t) * 8 * z
        tail_rect = (cx - 75 * z, cy - 20 * z + sway, 35 * z, 42 * z)
        draw_sebae_fin(tail_rect, fin_color)

        # 2. Draw Body & Snout
        belly_bulge = max(0, (self.full_threshold - self.hunger) * 0.15 * z)
        body_rect = pygame.Rect(cx - 50 * z, cy - 25 * z, 100 * z, 50 * z + belly_bulge)
        pygame.draw.ellipse(fish_surf, body_color, body_rect)

        snout_rect = (cx + 30 * z, cy - 10 * z, 25 * z, 25 * z)
        pygame.draw.ellipse(fish_surf, fin_color, snout_rect)

        # 3. MASKED STRIPES: Draw stripes only where the body exists
        # We create a temporary surface just for the body shape to act as a mask
        stripe_mask = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        pygame.draw.ellipse(stripe_mask, (255, 255, 255), body_rect)

        # Create a surface for the stripes themselves
        stripe_layer = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        for s in self.stripes:
            sw = s['w'] * z
            sh = (55 * z + belly_bulge) * s['h_m']  # Slightly taller to ensure it covers vertical span
            sx = cx + s['ox'] * z
            sy = cy - (sh / 2) + s['oy'] * z
            s_rect = (sx, sy, sw, sh)
            pygame.draw.ellipse(stripe_layer, self.stripe_color, s_rect)
            # Subtle trim inside the stripe
            pygame.draw.ellipse(stripe_layer, self.trim_color, s_rect, 1)

        # Blend the stripes with the body mask using BLEND_RGBA_MIN
        # This keeps only the parts of the stripes that overlap the white body ellipse
        stripe_layer.blit(stripe_mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        fish_surf.blit(stripe_layer, (0, 0))

        # 4. Eye (Drawn last so it's on top of everything)
        ex, ey = int(cx + 35 * z), int(cy - 8 * z)
        pygame.draw.circle(fish_surf, (255, 255, 255), (ex, ey), int(7 * z))
        pygame.draw.circle(fish_surf, (10, 10, 10), (ex, ey), int(4 * z))

        # 5. Final Transform and Blit
        final = fish_surf if facing else pygame.transform.flip(fish_surf, True, False)
        rotated = pygame.transform.rotate(final, self.angle if facing else -self.angle)
        surface.blit(rotated, rotated.get_rect(center=(int(x), int(y))))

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
        z, x, y = self.z, self.pos.x, self.pos.y
        facing = self.vel.x >= 0
        surf_w, surf_h = int(180 * z), int(180 * z)
        fish_surf = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        cx, cy = surf_w // 2, surf_h // 2
        main_yellow = self.get_depth_color(self.base_color)
        highlight_yellow = (255, 255, 150)
        shadow_yellow = (200, 170, 0)
        t = pygame.time.get_ticks() * 0.01

        pygame.draw.ellipse(fish_surf, shadow_yellow, (cx - 35 * z, cy - 65 * z, 80 * z, 130 * z))
        pygame.draw.ellipse(fish_surf, highlight_yellow, (cx - 30 * z, cy - 62 * z, 70 * z, 124 * z),
                            max(1, int(2 * z)))

        body_pts = [
            (cx + 55 * z, cy - 5 * z),
            (cx + 30 * z, cy - 45 * z),
            (cx - 30 * z, cy - 40 * z),
            (cx - 50 * z, cy),
            (cx - 30 * z, cy + 40 * z),
            (cx + 30 * z, cy + 45 * z),
            (cx + 55 * z, cy + 5 * z),
        ]
        pygame.draw.polygon(fish_surf, main_yellow, body_pts)

        peck_offset = math.sin(t * 10) * 4 * z if self.is_pecking else 0
        mouth_col = (220, 180, 0)
        pygame.draw.ellipse(fish_surf, mouth_col, (cx + 52 * z + peck_offset, cy - 4 * z, 8 * z, 5 * z))
        pygame.draw.ellipse(fish_surf, mouth_col, (cx + 52 * z + peck_offset, cy, 8 * z, 5 * z))
        pygame.draw.circle(fish_surf, (255, 255, 255), (int(cx - 38 * z), int(cy)), int(3 * z))
        pygame.draw.line(fish_surf, (255, 255, 200, 150), (cx - 20 * z, cy), (cx + 25 * z, cy), max(1, int(1.5 * z)))

        sway = math.sin(t * 2.0) * 8 * z
        tail_pts = [
            (cx - 50 * z, cy),
            (cx - 75 * z, cy - 30 * z + sway),
            (cx - 65 * z, cy + sway),
            (cx - 75 * z, cy + 30 * z + sway)
        ]
        pygame.draw.polygon(fish_surf, main_yellow, tail_pts)
        pygame.draw.lines(fish_surf, highlight_yellow, False, tail_pts[1:], max(1, int(1.5 * z)))

        ex, ey = int(cx + 28 * z), int(cy - 8 * z)
        pygame.draw.circle(fish_surf, (20, 20, 0), (ex, ey), int(5 * z))
        pygame.draw.circle(fish_surf, (255, 255, 255), (ex + 1, ey - 1), int(1.5 * z))

        peck_shake = math.sin(t * 15) * 5 if self.is_pecking else 0
        final_angle = (self.angle + peck_shake) if facing else (-self.angle - peck_shake)
        final = fish_surf if facing else pygame.transform.flip(fish_surf, True, False)
        rotated = pygame.transform.rotate(final, final_angle)
        surface.blit(rotated, rotated.get_rect(center=(int(x), int(y))))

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
        z, x, y = self.z, self.pos.x, self.pos.y
        facing = self.vel.x >= 0
        surf_w, surf_h = int(240 * z), int(180 * z)
        fish_surf = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        cx, cy = surf_w // 2, surf_h // 2
        silver_main = self.get_depth_color(self.base_color)
        dark_top_color = self.get_depth_color((60, 90, 120))
        electric = (0, 180, 255)
        neon_cyan = (100, 255, 255)
        t = pygame.time.get_ticks() * 0.01

        for pts, is_top in [([(cx - 5 * z, cy - 15 * z), (cx - 45 * z, cy - 65 * z), (cx + 15 * z, cy - 15 * z)], True),
                            ([(cx - 5 * z, cy + 15 * z), (cx - 45 * z, cy + 65 * z), (cx + 15 * z, cy + 15 * z)],
                             False)]:
            pygame.draw.polygon(fish_surf, electric, pts)
            pygame.draw.lines(fish_surf, neon_cyan, False, [pts[0], pts[1]], max(1, int(2 * z)))

        body_pts = [
            (cx + 85 * z, cy + 2 * z),
            (cx + 50 * z, cy - 40 * z),
            (cx - 30 * z, cy - 35 * z),
            (cx - 65 * z, cy - 5 * z),
            (cx - 65 * z, cy + 5 * z),
            (cx - 30 * z, cy + 40 * z),
            (cx + 50 * z, cy + 38 * z),
        ]
        pygame.draw.polygon(fish_surf, silver_main, body_pts)

        top_shading_pts = [
            body_pts[0], body_pts[1], body_pts[2],
            (cx - 20 * z, cy + 5 * z),
            (cx + 40 * z, cy + 5 * z)
        ]
        temp_top = pygame.Surface((surf_w, surf_h), pygame.SRCALPHA)
        pygame.draw.polygon(temp_top, (*dark_top_color, 210), top_shading_pts)
        fish_surf.blit(temp_top, (0, 0))

        line_pts = []
        for i in range(12):
            px = cx + 50 * z - (i * 9 * z)
            py = cy - 5 * z + (math.cos(i * 0.3) * 3 * z)
            line_pts.append((px, py))
            if random.random() > 0.7:
                pygame.draw.circle(fish_surf, neon_cyan, (int(px), int(py + random.uniform(-8, 8) * z)), int(1.5 * z))

        if len(line_pts) > 1:
            pygame.draw.lines(fish_surf, (180, 180, 200, 150), False, line_pts, max(1, int(1.5 * z)))

        sway = math.sin(t * 1.5) * 12 * z
        tail_pts = [
            (cx - 65 * z, cy),
            (cx - 105 * z, cy - 50 * z + sway),
            (cx - 88 * z, cy + sway),
            (cx - 105 * z, cy + 50 * z + sway)
        ]
        pygame.draw.polygon(fish_surf, electric, tail_pts)
        pygame.draw.polygon(fish_surf, silver_main, [tail_pts[0], tail_pts[1], tail_pts[2]])

        ex, ey = int(cx + 58 * z), int(cy - 4 * z)
        pygame.draw.circle(fish_surf, (255, 255, 255), (ex, ey), int(7 * z))
        pygame.draw.circle(fish_surf, (10, 10, 10), (ex, ey), int(4 * z))
        pygame.draw.circle(fish_surf, (255, 255, 255), (ex + 2, ey - 2), int(1.5 * z))

        p_sway = math.cos(t * 0.8) * 4 * z
        pec_pts = [(cx + 15 * z, cy + 5 * z), (cx - 15 * z, cy + 20 * z + p_sway), (cx + 5 * z, cy + 10 * z)]
        pygame.draw.polygon(fish_surf, (180, 180, 200, 180), pec_pts)

        final = fish_surf if facing else pygame.transform.flip(fish_surf, True, False)
        rotated = pygame.transform.rotate(final, self.angle if facing else -self.angle)
        surface.blit(rotated, rotated.get_rect(center=(int(x), int(y))))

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
        z = self.z
        cx, cy = self.pos.x, self.pos.y
        gen = random.Random(self.id)
        stripe_w_vari = gen.uniform(0.8, 1.3)
        stripe_pos_vari = gen.uniform(-5, 5)

        color_white = self.get_depth_color((245, 245, 240))
        color_yellow = self.get_depth_color((255, 210, 40))
        color_black = self.get_depth_color((25, 25, 30))
        color_orange = self.get_depth_color((255, 120, 0))

        peak_x, peak_y = cx - 5 * z * flip, cy - 45 * z
        self.history.appendleft(pygame.Vector2(peak_x, peak_y))

        points = list(self.history)
        if len(points) > 1:
            for i in range(len(points) - 1):
                thickness = max(1, int(3 * z * (1 - i / self.filament_length)))
                pygame.draw.line(surface, color_white, points[i], points[i + 1], thickness)

        body_pts = [
            (cx - 38 * z * flip, cy + 5 * z),
            (cx - 20 * z * flip, cy - 10 * z),
            (peak_x, peak_y),
            (cx + 25 * z * flip, cy - 5 * z),
            (cx + 25 * z * flip, cy + 15 * z),
            (cx - 2 * z * flip, cy + 38 * z),
        ]
        pygame.draw.polygon(surface, color_white, body_pts)
        yellow_pts = [body_pts[2], body_pts[3], body_pts[4], body_pts[5]]
        pygame.draw.polygon(surface, color_yellow, yellow_pts)

        b1_offset = stripe_pos_vari * z * flip
        band1_pts = [
            (cx - (25 * z * flip) + b1_offset, cy - 25 * z),
            (cx - (15 * z * flip) + b1_offset, cy - 35 * z),
            (cx - (5 * z * flip) + b1_offset, cy + 25 * z),
            (cx - (18 * z * flip) + b1_offset, cy + 20 * z)
        ]
        pygame.draw.polygon(surface, color_black, band1_pts)

        b2_offset = (stripe_pos_vari * 0.5) * z * flip
        band2_pts = [
            (cx + (5 * z * flip) + b2_offset, cy - 30 * z),
            (cx + (20 * z * flip) + b2_offset, cy - 10 * z),
            (cx + (20 * z * flip) + b2_offset, cy + 20 * z),
            (cx + (8 * z * flip) + b2_offset, cy + 35 * z)
        ]
        pygame.draw.polygon(surface, color_black, band2_pts)

        eye_x = cx - 21 * z * flip + b1_offset
        eye_y = cy - 6 * z
        pygame.draw.circle(surface, (10, 10, 10), (int(eye_x), int(eye_y)), int(3 * z))
        pygame.draw.circle(surface, (200, 200, 200), (int(eye_x - 1), int(eye_y - 1)), 1)
        saddle_x = cx - 33 * z * flip if flip > 0 else cx - 21 * z * flip
        pygame.draw.ellipse(surface, color_orange, (saddle_x, cy - 3 * z, 12 * z, 5 * z))

        tail_pts = [
            (cx + 25 * z * flip, cy - 5 * z),
            (cx + 42 * z * flip, cy - 18 * z),
            (cx + 36 * z * flip, cy + 5 * z),
            (cx + 42 * z * flip, cy + 28 * z),
            (cx + 25 * z * flip, cy + 15 * z)
        ]
        pygame.draw.polygon(surface, color_black, tail_pts)

    def draw_shadow(self, surface):
        super().draw_shadow(surface, 40)

def spawn_random_fish(fishes=None):
    sx = random.randint(50, SCREEN_WIDTH - 50)
    mid_zone = random.randint(200, 500)
    spawn_table = [
        (0.05, BlueTrevally, mid_zone - 40),
        (0.10, MoorishIdol, mid_zone - 40),
        (0.15, YellowTang, mid_zone - 40),
        (0.50, ClownFish, mid_zone - 40),
        (0.60, SebaeClownFish, mid_zone - 40),
        (0.40, BlackClownFish, mid_zone - 40)
    ]
    choice = random.random()
    for chance, fish_class, y_pos in spawn_table:
        if choice < chance:
            return fish_class(sx, y_pos)

    clown_species = [ClownFish, BlackClownFish, SebaeClownFish]
    selected_species = random.choice(clown_species)
    return selected_species(sx, mid_zone)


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


pygame.display.set_caption("Pixel Aquarium")
screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
clock = pygame.time.Clock()

try:
    splash_img = pygame.transform.scale(pygame.image.load(get_path('splash.png')).convert(),
                                        (SCREEN_WIDTH, SCREEN_HEIGHT))
except:
    splash_img = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    splash_img.fill((20, 40, 80))

def draw_welcome_screen():
    screen.blit(splash_img, (0, 0))
    bw, bh = 240, 60
    bx, by = (SCREEN_WIDTH // 2) - (bw // 2), (SCREEN_HEIGHT // 2) + 100
    m_pos = pygame.mouse.get_pos()
    br = pygame.Rect(bx, by, bw, bh)
    col = (60, 160, 240) if br.collidepoint(m_pos) else (40, 100, 200)
    pygame.draw.rect(screen, col, br, border_radius=15)
    pygame.draw.rect(screen, (255, 255, 255), br, 2, border_radius=15)
    txt = pygame.font.SysFont("Arial", 32, bold=True).render("WELCOME", True, (255, 255, 255))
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
try:
    bg_image = pygame.transform.scale(pygame.image.load(get_path(bg_files[bg_index])), (SCREEN_WIDTH, SCREEN_HEIGHT))
except:
    bg_image = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
    bg_image.fill((10, 20, 40))

fishes = [spawn_random_fish() for _ in range(30)]
krills = [Krill() for _ in range(40)]
shimps = [TinyShrimp() for _ in range(20)]
shark_school = SharkSchool()
auto_feed_timer = random.randint(100, 300)
plants = create_plants()
grains = [(random.randint(0, SCREEN_WIDTH), random.randint(540, 600), random.choice([(190, 170, 110), (225, 200, 140)]))
          for _ in range(600)]
algae, pellets, bubbles, frame = [], [], [], 0
rocks = create_hardscape()
pebbles = create_pebbles(400)

caustic_beams = [
    [random.randint(0, SCREEN_WIDTH), random.randint(20, 60), random.uniform(0.5, 1.5), random.uniform(0, 2 * math.pi)]
    for _ in range(8)]
LOG_INTERVAL = 180

while True:
    if current_state == STATE_WELCOME:
        br = draw_welcome_screen()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.MOUSEBUTTONDOWN and br.collidepoint(e.pos):
                current_state = STATE_AQUARIUM
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_SPACE:
                    current_state = STATE_AQUARIUM

    else:
        frame += 1
        LOG_INTERVAL = 180
        if frame % LOG_INTERVAL == 0:
            starving_count = 0
            log_output = ""
            fish_counts = {}

            for f in fishes:
                fish_type = f.__class__.__name__
                fish_counts[fish_type] = fish_counts.get(fish_type, 0) + 1
                if f.hunger > 70:
                    status = "STARVING"
                    fish_id = getattr(f, 'id', '???')
                    log_output += f"[{fish_type}"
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
                        random.randint(300, SCREEN_HEIGHT - SAND_HEIGHT)
                    )
                    algae.append(new_algae)

        screen.blit(bg_image, (0, 0))
        bg_s = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        for y in range(SCREEN_HEIGHT):
            r = int(CLR_WATER_TOP[0] * (1 - y / SCREEN_HEIGHT) + CLR_WATER_BOTTOM[0] * y / SCREEN_HEIGHT)
            g = int(CLR_WATER_TOP[1] * (1 - y / SCREEN_HEIGHT) + CLR_WATER_BOTTOM[1] * y / SCREEN_HEIGHT)
            b = int(CLR_WATER_TOP[2] * (1 - y / SCREEN_HEIGHT) + CLR_WATER_BOTTOM[2] * y / SCREEN_HEIGHT)
            pygame.draw.line(bg_s, (r, g, b, 150), (0, y), (SCREEN_WIDTH, y))
        screen.blit(bg_s, (0, 0))

        s_pts = [(x, 540 + math.sin(x * 0.02) * 5 + math.cos(x * 0.05) * 2) for x in range(0, SCREEN_WIDTH + 11, 10)]
        pygame.draw.polygon(screen, CLR_SAND, s_pts + [(SCREEN_WIDTH, SCREEN_HEIGHT), (0, SCREEN_HEIGHT)])
        for gx, gy, col in grains:
            if gy > 540 + math.sin(gx * 0.02) * 5 + math.cos(gx * 0.05) * 2:
                pygame.draw.rect(screen, col, (gx, gy, 2, 2))

        auto_feed_timer -= 1
        if auto_feed_timer <= 0:
            if len(pellets) < 15:
                pellets.append(FoodPellet(random.randint(50, SCREEN_WIDTH - 50), WATER_TOP))
            auto_feed_timer = 100

        for f in fishes[:]:
            if isinstance(f, ClownFish):
                f.behavior(fishes, algae, krills)
            elif isinstance(f, BlackClownFish):
                f.behavior(fishes, algae, krills)
            else:
                f.behavior(fishes)

            f.update(pellets, algae)
            if not f.alive:
                    fishes.remove(f)
                    fishes.append(spawn_random_fish(fishes))

        shark_school.update_and_draw(screen)
        sorted_f = sorted(fishes, key=lambda f: f.z)
        for f in sorted_f:
            if f.z <= 0.9:
                f.draw(screen)
        for r in rocks:
            if r.z < 0.95:
                r.draw(screen)
        ticks = pygame.time.get_ticks()
        for p in plants:
            p.draw(screen, frame)
        for f in sorted_f:
            if f.z > 0.9:
                f.draw(screen)
        for r in rocks:
            if r.z >= 0.95:
                r.draw(screen)
        for s in shimps:
            s.update(algae)
            s.draw(screen)
        for k in krills:
            k.draw(screen)
        for p in pebbles:
            p.draw(screen)

        cs = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        for b in caustic_beams:
            b[0] = b[0] + b[2] if b[0] < SCREEN_WIDTH + 100 else -100
            p = math.sin(frame * 0.02 + b[3]) * 10 + 15
            pts = [(b[0] + math.sin(cy * 0.005 + frame * 0.03) * 15, cy) for cy in range(0, SCREEN_HEIGHT + 21, 40)]
            if len(pts) > 1:
                pygame.draw.lines(cs, (255, 255, 230, int(p)), False, pts, b[1])
        screen.blit(cs, (0, 0))

        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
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
                        bg_image = pygame.transform.scale(pygame.image.load(get_path(bg_files[bg_index])),
                                                          (SCREEN_WIDTH, SCREEN_HEIGHT))
                    except:
                        pass
                if e.key == pygame.K_r:
                    current_state, frame = STATE_WELCOME, 0
                    fishes = [spawn_random_fish() for _ in range(30)]
                    shimps = [TinyShrimp() for _ in range(20)]
                    shark_school = SharkSchool()
                    krills = [Krill() for _ in range(40)]
                    plants = create_plants()
                    rocks = create_hardscape()
                    pebbles = create_pebbles(400)
                    algae.clear()
                    pellets.clear()
                    bubbles.clear()
            if e.type == pygame.MOUSEBUTTONDOWN:
                pellets.append(FoodPellet(*e.pos))

        if frame % ALGAE_SPAWN_RATE == 0 and len(algae) < 35:
            algae.append((random.randint(10, SCREEN_WIDTH - 10), random.randint(100, 500)))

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

        l_s = pygame.Surface((SCREEN_WIDTH, 120), pygame.SRCALPHA)
        for y in range(120):
            pygame.draw.line(l_s, (255, 255, 220, max(0, 100 - y)), (0, y), (SCREEN_WIDTH, y))
        screen.blit(l_s, (0, 0))

        mode = LIGHT_MODES[current_light_idx]
        light_surf = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)

        if mode["name"] == "RGB STROBE":
            t = pygame.time.get_ticks() * 0.0005
            r = int(127 + 127 * math.sin(t))
            g = int(127 + 127 * math.sin(t + 2))
            b = int(127 + 127 * math.sin(t + 4))
            light_surf.fill((r, g, b, 40))
        else:
            light_surf.fill(mode["color"])

        screen.blit(light_surf, (0, 0))
    if light_notif_alpha > 0:
        temp_font = pygame.font.SysFont("Arial", 16, italic=True)
        text_surf = temp_font.render(light_notif_text, True, (220, 220, 220))
        notif_surf = pygame.Surface(text_surf.get_size(), pygame.SRCALPHA)
        notif_surf.blit(text_surf, (0, 0))
        notif_surf.set_alpha(light_notif_alpha)
        padding = 20
        screen.blit(notif_surf, (SCREEN_WIDTH - text_surf.get_width() - padding, padding))
        light_notif_alpha = max(0, light_notif_alpha - 2)

    pygame.display.flip()
    clock.tick(60)
    frame += 1