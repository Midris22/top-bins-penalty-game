<div align="center">

# ⚽ TOP BINS

### Can you beat the keeper?

A 3D penalty-shootout game made with **Python** and the **Ursina Engine**. Pick your spot, bend the ball, and find the back of the net.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Engine-Ursina](https://img.shields.io/badge/Engine-Ursina-31A6A6)](https://www.ursinaengine.org/)
[![Platform-Windows](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows&logoColor=white)](https://www.microsoft.com/windows)

</div>

## Screenshots

<p align="center">
  <img src="assets/screenshots/goal-celebration.png" alt="A goal celebration in TOP BINS" width="49%">
  <img src="assets/screenshots/goal-replay.png" alt="Goal replay with the keeper diving" width="49%">
</p>
<p align="center"><em>Score in the corner and watch the keeper try to catch up.</em></p>

<p align="center">
  <img src="assets/screenshots/keeper-save.png" alt="The goalkeeper diving to save a shot" width="75%">
</p>
<p align="center"><em>Place your shots carefully: the keeper can make the save.</em></p>

## What’s in the game

- **Aim your way:** drag to set direction and power, draw a curved path for the ball to follow, and swipe during flight to add spin.
- **Follow the action:** the camera tracks the ball during shots and replays.
- **Take on the defense:** face an open goal first, then an animated goalkeeper and a defensive wall.
- **Choose your challenge:** play Practice, Challenge, or Time Attack, with four goalkeeper difficulty settings.
- **Feel the result:** goals bring cheering, fireworks, and a shaking net; misses, saves, wall blocks, and frame hits have distinct feedback.
- **Build your record:** career goals, misses, saves, games played, and best score are saved locally.

The ball must fully cross the goal line between the posts and beneath the crossbar to score. Goals award 100 points for top corners, 60 for bottom corners, 40 for the sides, and 10 for the center. Consecutive goals earn a 25-point streak bonus after the first.

## Get started

TOP BINS runs on **Windows 11** with **Python 3.10 or later**. Open this folder in VS Code, then run these commands in the integrated PowerShell terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

If PowerShell blocks virtual-environment activation, call its Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

To check that the scene, aiming, scoring zones, and shot setup initialize correctly:

```powershell
python main.py --smoke-test
```

## Controls

| Action | Control |
| --- | --- |
| Aim and set power | Drag with the **left mouse button**, then release to shoot |
| Draw a shot path | Make a curved drag; the ball follows the drawn route |
| Aim at the ground | Drag downward; drag upward to aim at the net |
| Add spin in flight | Swipe the mouse while the ball is moving |
| Adjust the aiming marker | **WASD** or **arrow keys**; hold **Shift** for 3× speed |
| Change curve direction / strength | **A/D** to steer; **W/S** to adjust strength |
| Toggle the follow-through arrow | **C** |
| Charge and take a shot | Hold **Space** to charge, then release |
| Pause | **Esc** or the **Ⅱ** button |
| Skip a replay | **R** |

Power affects shot speed and height: weak shots stay low and roll, while maximum power can send the ball over the crossbar. With an active goalkeeper, the keeper chooses a side and dives; shot placement and power affect whether the attempt beats the save.

## Game modes

- **Practice:** unlimited penalties.
- **Challenge:** up to 10 kicks.
- **Time Attack:** score as much as possible in 60 seconds.

Challenge and Time Attack end after three missed or saved shots. The goalkeeper joins from the second kick, and the defensive wall appears from the fourth.

## Assets and credits

- **Player models:** Kenney’s [Mini Characters](https://kenney.nl/assets/mini-characters), licensed CC0. The license is included in [`assets/players/`](assets/players/).
- **Grass texture:** [Grass005](https://ambientcg.com/a/Grass005) from ambientCG, licensed CC0 1.0. Texture and license are in [`assets/grass/`](assets/grass/).
- **Stadium panorama:** [Stadium 01](https://polyhaven.com/a/stadium_01) from Poly Haven, licensed CC0. Image and license are in [`assets/stadium/`](assets/stadium/).
- **Inspiration:** the free-kick presentation takes high-level inspiration from [Free Kick Classic](https://www.crazygames.com/game/free-kick-classic).

The defenders use rigged Kenney models loaded with `panda3d-gltf`; their shared texture is recolored for the game. The goalkeeper is assembled from Ursina shapes.

Career data is stored locally in `top_bins_save.json` beside `main.py`.
