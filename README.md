# TOP BINS

TOP BINS is a playable 3D penalty shootout built with Python and the Ursina Engine. Its free-kick presentation takes high-level inspiration from [CrazyGames' Free Kick Classic](https://www.crazygames.com/game/free-kick-classic): it starts with an open goal, then introduces animated 3D player characters as the keeper and defender wall. The camera smoothly follows the ball's position throughout each shot and its return. A detailed stadium panorama fills the background, and the pitch uses repeating grass texture and alternating mowing stripes. Mouse drags aim and set power, with in-flight swipes adding spin; keyboard controls remain available. It also includes a modeled stadium, three game modes, four difficulty settings, and locally saved career statistics.

## Install and run (Windows 11)

Use Python 3.10 or later. Open this folder in VS Code, then run these commands in the integrated terminal:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

If PowerShell blocks activation, use the venv interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

To check that the 3D scene, aiming, scoring zones, and shot setup initialize correctly:

```powershell
python main.py --smoke-test
```

## How to play

- Choose **Play**, a game mode, and a goalkeeper difficulty.
- Drag with the **left mouse button** to aim and set shot power; draw a curve during the drag to make the ball follow that route, then release to shoot. Drag downward to target the pitch ground; drag upward to aim at the net. The HUD writing turns black while the shot is in flight.
- Swipe the mouse while the ball is in flight to add side-spin.
- **WASD** or the **arrow keys** move the on-goal aiming marker; hold **Shift** for 3× faster movement. Press **C** to toggle the follow-through arrow; **A/D** steer its curve direction and **W/S** adjust curve strength. Hold **Space** to charge power and release to shoot.
- Power controls shot speed and height: underpowered shots stay low and roll, while maximum-power shots can sail over the crossbar.
- Shots curve according to the follow-through arrow and can gain extra side-spin from mid-flight swipes.
- Press **Esc** or the **Ⅱ** button to pause. Use the pause screen to resume, restart, or return to the menu.
- The shootout starts with an open goal, brings in the goalkeeper on the second kick, and adds a defensive wall from the fourth kick.
- **Practice** has unlimited penalties, **Challenge** has up to 10 kicks, and **Time Attack** gives you 60 seconds. Challenge and Time Attack end after three missed or saved shots.

The goal awards 100 points for top corners, 60 for bottom corners, 40 for the sides, and 10 for the center. A successful scoring streak adds a 25-point bonus per consecutive goal after the first. The goalkeeper can save shots; better placement and charged power make shots more difficult to stop.

Results are based on the whole ball crossing the goal line inside the posts and beneath the crossbar. With the goalkeeper active, the keeper chooses left or right with a 50% chance for each side and dives in that direction for every attempt. Shots aimed into the diving side can be saved; shots directed elsewhere can still score. Goals show an animated celebration with cheering, a shaking net, and lightweight fireworks; misses report whether the shot went wide or over, while keeper and wall blocks, posts, and the crossbar have distinct feedback. Player and frame contacts use swept ball collisions and rebound the ball away from the contact.

Career goals, misses, saves, games played, and best score are stored in `top_bins_save.json` beside `main.py`.

## Player models and license

The goalkeeper is assembled from optimized Ursina 3D shapes with a green number-1 kit, long socks, cleats, and gloves; it dives toward the predicted shot path and returns to its ready position after the attempt. The defenders use Kenney's **Mini Characters** models, sourced from [kenney.nl/assets/mini-characters](https://kenney.nl/assets/mini-characters). Their shared texture is recolored into red-and-white striped outfield kits with navy accents. The models and kit atlases are included in `assets/players/`; Kenney's CC0 license is included as `assets/players/License.txt`. `panda3d-gltf` loads the rigged defender models and their animations.

The stadium turf uses the **Grass005** short-grass texture from [ambientCG](https://ambientcg.com/a/Grass005), licensed CC0 1.0. The color map and license details are included in `assets/grass/`.

The stadium panorama uses **Stadium 01** from [Poly Haven](https://polyhaven.com/a/stadium_01), licensed CC0. The resized panorama and license details are included in `assets/stadium/`.
