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

## 🎮 Controls

| Key | Action |
| :--- | :--- |
| **Mouse Click** | Drop a Food Pellet |
| **N** | Cycle Lighting Modes (23 Modes) |
| **M** | Cycle Background Music |
| **B** | Cycle Background Wall Art (9 Options) |
| **V** | Toggle Audio Mute |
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