# 🐠 Advanced Pixel Aquarium (Reef Edition)

![image](https://github.com/mcflj0911/pixel_aquarium_sea/blob/main/doodads/splash.png)

A high-fidelity, interactive marine ecosystem built with Python and **Pygame-CE**. This updated version shifts the focus to saltwater and reef environments, featuring specialized crustacean AI, bioluminescent entities, and an expanded library of over 20 lighting modes.

## 🌟 Key Features

### 🐟 Advanced Marine Ecosystem
*   **Diverse Species**: Features **Clownfish**, **Black Clownfish**, **Yellow Tangs**, **Blue Trevally**, and the elegant **Moorish Idol**.
*   **Specialized AI**:
    *   **Clownfish/Black Clownfish**: Schooling behavior with a unique "hunting mode" targeting Krill. They feature "mouth-gape" animations when feeding.
    *   **Yellow Tang**: High-energy swimmers with "pecking" behavior, where they periodically stop to graze on the glass or rocks.
    *   **Blue Trevally**: Fast, patrolling predators with metallic "electric blue" highlights and sudden speed bursts.
    *   **Moorish Idol**: Elegant swimmers that leave a sinuous, trailing dorsal filament (whip) behind them as they move in graceful arcs.
*   **Micro-Life**: Includes **Tiny Shrimp** (scavengers) and **Krill** (bioluminescent swarmers) that serve as a living food source for the larger fish.
*   **Starvation Logic**: If fish are not fed, they begin to lose health. Critical starvation levels (over 10 starving fish) trigger a **Massive Algae Bloom**.

### 🌿 Procedural Flora & Hardscape
*   **Marine Plants**: Species include **Sea Grass**, **Kelp** (with animated gas bladders), **Vallisneria**, and **Tiger Lotus**.
*   **Anemones**: Procedural tentacles with sinuous water-sway movement and glowing "nematocyst" tips.
*   **Cave Systems**: Rocks are procedurally stacked to create natural archways and caves that respect Z-axis depth sorting.

### 💡 Dynamic Atmosphere
*   **Lighting Engine (Toggle: 'N')**: 23 unique lighting modes including:
    *   **Biolume**: An ethereal radioactive glow.
    *   **Midnight Abyss**: Near-total darkness focusing on silhouettes.
    *   **Neon Night**: A cyberpunk pink overlay.
    *   **Thunderstorm**: Gloomy, heavy grey tones.
*   **Caustics**: Dynamic light beams simulate the shimmering effect of sunlight through moving water.

## 🦈 Ecosystem & Mood Layer

*   **Hunters**: a **Barracuda** (lurks, stalks, then blasts in; picks off strays, sleepers and stressed fish), a **Moray Eel** (lives in a rock, peeks out, scans, lunges) and an **Octopus** (camouflaged at rest, hunts shrimp, inks and jets away from danger, reaches an arm toward a still cursor).
*   **Prey behaviour**: fish have personalities (bravery, curiosity, sociability). They flee, spread alarm through the school, tighten into bait balls, hide (clownfish in anemones, others behind rocks), and sleep at night. Brave fish can **mob** a resting hunter and drive it off.
*   **Cleaning stations**: stressed fish queue at cleaner shrimp on the rocks to calm down.
*   **Curiosity**: leave the cursor still and curious fish drift over to it.
*   **Day/night cycle** (about 4 minutes): fish sleep, hunters hunt harder, krill glow.
*   **Random events**: Current Surge, Plankton Bloom, Barracuda Visitor.
*   **Food chain**: kills leave scraps that sink and feed the fish; eaten fish and shrimp are replaced by newcomers after a delay.
*   **HUD**: tank mood (calm, tense, panic, sleeping...), time of day, fear, population and kill count.

### More to discover

*   **Reef community**: ten species start in reef-style proportions (per 30 fish): clouds of **Lyretail Anthias** hanging high above the reef (7), **Yellow Tangs** (5) and **Regal Blue Tangs** (3) schooling near the rocks, clownfish families at the anemones (7 across three kinds), **Copperband Butterflyfish** pairs that stop to pick at the rocks (2), **Spotted Puffers** that swell into spiny balls when scared and are skipped by hunters (2), plus Moorish idols (2) and blue trevally (2). Replacements favour whichever species is furthest below its share, so predation doesn't wipe a species out. Tune it in `REEF_TARGET` / `REEF_GROUP`.
*   **Breeding**: well-fed adult clownfish gather at an anemone, lay eggs, and the eggs hatch into small fry that grow up over time. Hungry fish will eat a clutch if they find one.
*   **Water quality**: uneaten food rots, fish and algae foul the water, plants, hermit crabs and urchins clean it. Murky water stresses fish and spreads **disease**; sick fish show white spots and the cleaner shrimp can cure them.
*   **Feed types**: pellets, flakes (hang in the water longer) or live krill.
*   **Moon spawning**: every fourth night is a full moon. The reef spawns in glowing clouds and a manta ray follows.
*   **Rare visitors**: manta ray, sea turtle, and a seahorse that lives on a plant.
*   **Fish have names**: click one with Shift (or middle mouse) to see its mood, hunger and bravery, and press Z for a follow cam.
*   **Journal** of everything that happens, **photo mode**, **build mode** (drop rocks, coral, anemones, kelp, sea grass) and **save/load**.
*   **Hand-shaded fish**: every species is drawn from a shared kit (tapered body outlines, three-tone gradients with a glossy back highlight and faint scales, translucent finned rays, ringed eyes), so the clownfish, tangs, trevally, idols, butterflyfish and puffers share one look with the anthias.
*   Sprite caching makes the fish much cheaper to draw. A procedural sound effect set (strikes, taps, chimes) plays unless muted with V.

## 🧬 Life cycle, sex and hunting

- **Hunters are fish too**: click (or Shift/middle-click) the barracuda, moray or octopus for a stats card and follow them with `Z`. The **blue trevally** also hunts: a hungry one picks off small fish (anthias, clownfish) and fry in a fast burst.
- **Every kill** clouds the water with a blood mist and sprays tumbling bits of flesh and scales around the bitten fish.
- **Ageing**: fry hatch tiny (30% size) and grow over ~2 minutes; adults are brightest and most saturated in their prime, then fade to a paler, greyer colour as elders, and eventually die of old age (the tank restocks).
- **Male / female**: females are larger with a pale gravid belly, males smaller with a bright nuptial streak and fin-tip dots (anthias keep their orange/pink colouring). Males are bolder.
- **Mating**: clownfish, butterflyfish, idols and puffers pair up (a clown pair is male + female; if the female dies, the widowed male may change sex). Other species pair only to spawn. The male courts with a zig-zag dance, the female plays coy, then the pair leads each other to a nest site (anemone for clowns, sand for the rest) and spawns.
- **Territory**: after spawning both parents stay to guard (the male longest), chasing off intruders with a `!`; hungry fish won't eat a guarded clutch, and the fry stay near the nest until they are bigger. The card shows mate and guarding status.

## 🖥️ Full screen, 2.5D layers and parallax

*   **Full screen**: the tank fills the whole monitor (press **Esc** to quit). The world is drawn at a reduced resolution (about 1.1 million pixels, roughly 1400x790 on a 1080p screen) and scaled up, which keeps it fast and keeps the pixel-art look. Set the `AQUARIUM_SCALE` environment variable to override (`1.0` = native resolution and most room, `2.0` = chunky and fastest).
*   **Depth layers**: the back wall art, a distant reef silhouette, far fish, the mid-water fish (the focal plane where feeding happens), the plants, and the near fish, rocks and corals are drawn as separate layers. Far layers are hazier.
*   **Parallax**: the layers slide against each other as you move the mouse (plus a slow idle sway), with marine snow and big dark kelp blades at the glass sliding the most. Press **X** to turn it off.
*   **Living plants**: kelp forests, ribbon grass, sea grass, tiger lotus, anubias and anemones sway with a real spring model. Slow swells travel across the tank, events like Current Surge push them, and fish stir the plants they swim past. Each species has its own stiffness and shape, and they are planted in natural drifts with gaps.
*   **Scenery for the parallax**: a distant kelp forest, drifting jellyfish and a tiny fish school behind the reef; out-of-focus reef corners, bokeh, big bubbles and an occasional blurred fish passing in front.
*   **Carrying capacity**: the number of fish scales with the tank. It is worked out from each species' body size, the water-cleaning budget (plants and crawlers) and a frame-rate ceiling, and shown as `Prey n/cap` in the HUD.

## 🎮 Controls

| Key | Action |
| :--- | :--- |
| **Left Click** | Drop a Food Pellet |
| **Right Click** | Tap the glass (scares nearby fish, can spook a stalking hunter) |
| **H** | Toggle the mood HUD |
| **T** | Pause / resume the day-night cycle |
| **E** | Trigger a random event |
| **1 / 2 / 3** | Feed type: pellet, flakes, live krill |
| **Shift+Click / Middle Click** | Select a fish (its stats card appears) |
| **Z** | Follow cam on the selected fish |
| **J** | Toggle the journal |
| **P** | Photo mode: saves a clean screenshot to `screenshots/` |
| **W** | Water change |
| **D** | Cycle build tool (rock, coral, anemone, kelp, sea grass, undo); click to place |
| **F5 / F9** | Save / load the tank (`aquarium_save.json`) |
| **N** | Cycle Lighting Modes (23 Modes) |
| **M** | Cycle Background Music |
| **B** | Cycle Background Wall Art (9 Options) |
| **V** | Toggle Audio Mute |
| **X** | Toggle parallax |
| **Esc** | Quit |
| **R** | Reset Aquarium (Full Re-spawn) |
| **Space** | Start from Welcome Screen |

## 🛠️ Technical Details

*   **Depth Sorting**: All entities (fish, rocks, pebbles, and plants) are sorted by their `z` coordinate to ensure correct foreground/background overlapping.
*   **Perspective Rendering**: High-Z (closer) objects are drawn lower on the screen with darker shading to simulate 2.5D depth.
*   **Physics**: Implementation of steering forces, friction, and acceleration for realistic aquatic movement.

## 🛠️ Developer Guide: Adding New Marine Life

The system is modular. To add a new species:

1.  **Inherit from `Fish`**:
    ```python
    class MyFish(Fish):
        def __init__(self, x, y):
            super().__init__(x, y)
            self.base_color = (R, G, B)
            
        def behavior(self, fishes):
        # Add custom steering or school logic
            pass
    ```
2.  **Register in `spawn_table`**: Update the `spawn_random_fish` function with your new class and its spawn probability (0.0 to 1.0).

## 🚀 Installation

1.  **Clone the Repository**:
    ```bash
    git clone [https://github.com/mcflj0911/pixel_aquarium.git](https://github.com/mcflj0911/pixel_aquarium.git)
    cd pixel_aquarium
    ```
2.  **Install Dependencies**:
    ```bash
    python -m pip install pygame-ce
    ```
3.  **Run the Simulator**:
    ```bash
    python main.py
    ```

---
*Developed with Python and Pygame-CE.*
## Freshwater features ported to the reef

Planting mode (Home), before/after (Ins), reef tour (PgDn), timelapse (F12), judge, plant health / grazing / blooms / growth, F1 help.
Fish life: personalities, friends and rivals, F2 social web, F6 rename, F7 star, F8 story and memorial, colour-line genes and the
strain book (Tab), breeding requests, genetic show (F4), aquascape presets (.), diseases with medicine (U).
Care and economy: water test kit (;), nitrogen cycle, hair algae, shop (,), goals (G), dashboard (/), photo album (PgUp),
soundscape (backquote). Not ported because the reef has no matching system: glass film, filter/heater/lights/power cuts, seasons,
guppy genes, nursery net and quarantine.
