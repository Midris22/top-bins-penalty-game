---
marp: true
theme: default
paginate: true
style: |
  section {
    font-family: "Aptos", "Segoe UI", sans-serif;
    background: #08111f;
    color: #eef5ff;
  }
  h1, h2 { color: #7de3b5; }
  h3 { color: #ffd66b; }
  strong { color: #ffffff; }
  table { font-size: 0.72em; }
  th { background: #173451; color: #ffffff; }
  td { background: #0d1c2d; }
  code { background: #101f31; color: #ffd66b; }
  blockquote {
    border-left: 5px solid #69d9ab;
    background: #10243a;
    color: #d9e7f5;
  }
---

# TOP BINS

## 3D Penalty Shootout

**Built in Python with Ursina**

Presentation prepared from the project source, documentation, assets, and local save data

---

# 1. Project at a Glance

TOP BINS is an interactive football penalty game that combines:

- A complete 3D stadium
- Mouse and keyboard aiming
- Power, spin, and curved shots
- A reactive goalkeeper and defensive wall
- Multiple game modes and difficulty levels
- Persistent career progression
- Audio, visual effects, and slow-motion replay

**Core experience:** choose a target, control the shot, beat the keeper, and build a high score.

> **Speaker note:** This is a playable desktop game rather than a game-engine concept. The main source file initializes the scene, UI, gameplay, physics, and progression in one integrated application.

---

# 2. The Problem It Solves

Traditional penalty training or mini-games can feel repetitive when they offer:

1. **Limited shot control**
2. **One-dimensional difficulty**
3. **Static goalkeeper behavior**
4. **Little feedback after a miss**
5. **No long-term progression**

TOP BINS adds a layered challenge:

- Placement
- Power
- Timing
- Curve
- Mid-flight spin
- Defender and goalkeeper awareness

---

# 3. Design Goal

| Goal | Implementation |
|---|---|
| Immediate fun | Drag-and-release shooting |
| Skill expression | Aim, power, curve, and spin |
| Clear feedback | Goal, save, miss, post, bar, and wall results |
| Replayability | Practice, challenge, timed, and target modes |
| Visual energy | Stadium, crowd, fireworks, net movement |
| Progression | Score, streak, XP, coins, levels, and unlocks |

> **Speaker note:** The design separates easy-to-understand actions from more advanced techniques, allowing a new player to shoot immediately while giving experienced players additional control.

---

# 4. The Player Experience

```text
Main Menu
   |
   +--> Practice / Challenge / Time Attack / Target Practice
   |
   +--> Easy / Normal / Hard / Pro
   |
   +--> Settings
   |      - Sensitivity
   |      - Volume
   |      - Fullscreen
   |      - Weather
   |
   +--> Career
            |
            +--> Statistics and progression
```

The game moves from setup to active play, shot resolution, replay, and return of the ball.

---

# 5. Game Modes

| Mode | Structure | Player Goal |
|---|---|---|
| **Practice** | Unlimited kicks | Experiment safely |
| **Challenge** | Maximum 10 kicks | Score as highly as possible |
| **Time Attack** | 60 seconds | Build a score before time expires |
| **Target Practice** | 45-second target challenge | Hit moving or fixed targets |

**Challenge and Time Attack end after three misses or saves.**

> **Speaker note:** Practice has a different failure rule from the competitive modes. This makes it useful for learning the trajectory and collision system.

---

# 6. Difficulty and Match Progression

The defender setup progressively changes the test:

| Kick | Active opposition |
|---|---|
| 1 | Open goal |
| 2+ | Goalkeeper enabled |
| 4+ | Defensive wall enabled |

Keeper difficulty can be set to:

- Easy
- Normal
- Hard
- Pro

The goalkeeper chooses left or right with a 50% random-side decision, then dives toward the predicted shot behavior.

---

# 7. Shot Controls

### Mouse

1. Hover over the ball
2. Drag to choose direction and height
3. Drag farther for more power
4. Release to shoot
5. Swipe during flight to add spin

### Keyboard

- **WASD / Arrow keys:** move the aiming marker
- **Shift:** move three times faster
- **C:** toggle curve mode
- **A / D:** choose curve direction
- **W / S:** increase or reduce curve strength
- **Space:** charge power
- **Esc:** pause

---

# 8. Shot Physics

The shot system combines a calculated ballistic trajectory with post-shot collision physics.

### Ballistic model

- Shot power determines duration and speed
- Gravity affects the vertical arc
- Target position is converted into velocity
- Curve adds lateral acceleration
- Wind adds directional force
- In-flight mouse movement adds spin

### Power behavior

- Low power: low, slower, and underpowered shots
- Medium power: controlled arc
- Maximum power: fast shot with risk of clearing the bar

> **Speaker note:** The visible trajectory preview estimates the current shot, while the final ball path also includes spin, wind, and collision effects.

---

# 9. Collision and Result System

Every attempt can end in one of several outcomes:

| Result | Meaning |
|---|---|
| **GOAL** | Entire ball crosses within posts and below bar |
| **SAVE** | Goalkeeper or glove makes contact |
| **WALL** | Defensive player blocks the ball |
| **POST** | Ball rebounds from a goalpost |
| **CROSSBAR** | Ball rebounds from the bar |
| **WIDE** | Ball misses to the left or right |
| **OVER** | Ball rises above the crossbar |
| **LOW** | Ball stays too low or short |

Collision detection uses swept ellipsoid and capsule calculations to reduce missed contacts between frames.

---

# 10. Scoring System

| Placement | Points |
|---|---|
| Top corner | 100 |
| Bottom corner | 60 |
| Side of goal | 40 |
| Center | 10 |

### Consecutive goals

- First goal: normal placement points
- Each later consecutive goal:
  - +25 points per goal of the streak
- Target Practice can award 100, 150, 300, or 500 target points

**A streak rewards accuracy and confidence.**

---

# 11. Stadium and Visual World

The scene is assembled from Ursina and Panda3D primitives and assets:

- Repeating Grass005 texture
- Alternating mowing bands
- White pitch markings
- 3D goalposts and net
- Tiered stands and spectators
- Stadium panorama
- Floodlights
- Shadow lighting
- Animated camera tracking

The camera follows both the ball and the target, then returns to the penalty position.

---

# 12. Characters and Animation

### Goalkeeper

- Procedurally built in 3D
- Green/yellow goalkeeper styling
- Number, gloves, socks, and cleats
- Dive, roll, arm, leg, and recovery animations
- Random left/right decision
- Predicted-shot dive behavior

### Defenders

- Kenney Mini Characters GLB models
- Recolored outfield kit textures
- Loaded by `panda3d-gltf`
- Positioned in a compact wall

### Kicker

- Procedurally detailed outfield player
- Kick and celebration animations
- Idle breathing and stance movement

---

# 13. Goal Celebration

A goal triggers a coordinated feedback sequence:

1. Placement points are calculated
2. Streak and career rewards are applied
3. The kicker celebrates
4. The goal net shakes
5. The crowd cheers
6. Lightweight fireworks launch
7. Slow-motion replay begins for spectacular goals and saves
8. The ball returns to the penalty spot

Misses and saves receive separate visual and audio responses.

---

# 14. Audio and Feedback

The project includes both bundled and generated sounds:

| Type | Examples |
|---|---|
| Shot | Kick, soft kick |
| Impact | Post, crossbar, net, ground |
| Player | Dive, landing, body impact |
| Save | Glove save, crowd save |
| Crowd | Cheer, disappointment, ambience |
| Interface | Click, pause, resume |

At startup, missing generated WAV effects are created automatically. Volume and UI sounds are controlled through the settings menu.

---

# 15. Career and Persistence

The game stores progress in `top_bins_save.json` beside `main.py`.

### Saved statistics

- Best score
- Goals
- Misses
- Saves
- Games played
- Shots
- Top-corner goals
- Target hits
- XP
- Coins
- Level
- Unlocked items

### Progression examples

- Goal: 100 XP
- Save: 25 XP
- Miss: 10 XP
- Level unlocks can add cosmetics such as a gold ball or alternate kit

---

# 16. Technical Architecture

The application is centered in `main.py`:

| Component | Responsibility |
|---|---|
| `PenaltyGame` | Overall state, UI, loop, and save data |
| `GameController` | Ursina update and input bridge |
| `Stadium` | Pitch, goal, stands, and environment |
| `Goalkeeper` | Keeper model and dive/recovery |
| `DetailedFootballPlayer` | Kicker and procedural players |
| `DefensiveWall` | Wall placement and collision boxes |
| `GameAudio` | Loading, generation, and playback |

### Core update cycle

```text
Input -> Aim / Power -> Trajectory -> Ball Update
      -> Collision Checks -> Goal-Line Check
      -> Result -> Feedback -> Replay / Reset
```

---

# 17. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.10+ | Main application language |
| Ursina Engine | Scene graph, UI, entities, and game loop |
| Panda3D | Rendering and node hierarchy |
| `panda3d-gltf` | GLB player model loading |
| JSON | Local save and career data |
| Wave/struct | Runtime generation of simple WAV sounds |

### Dependencies

- `ursina>=7.0.0`
- `panda3d-gltf>=1.2.1`

---

# 18. Validation and Reliability

The project includes a built-in smoke test:

```powershell
python main.py --smoke-test
```

It validates:

- Stadium, pitch, sky, and goal initialization
- Player and goalkeeper construction
- Goal-zone scoring boundaries
- Weak versus strong shot trajectories
- Left/right curve
- Mouse drag shooting
- Keyboard aiming and charging
- Keeper and wall activation
- Goal, miss, save, and frame outcomes
- Swept post, crossbar, keeper, and wall collisions

This test exercises both visual setup and gameplay logic.

---

# 19. Assets and Licensing

| Asset | Source | License |
|---|---|---|
| Mini Characters | Kenney | CC0 |
| Grass005 | ambientCG | CC0 1.0 |
| Stadium 01 panorama | Poly Haven | CC0 |

The repository keeps related license information beside or with the assets:

- `assets/players/License.txt`
- `assets/grass/LICENSE.txt`
- `assets/stadium/LICENSE.txt`

The generated stadium and procedural players also reduce reliance on additional assets.

---

# 20. Product Strengths

- Fully playable vertical slice
- Broad set of controls and modes
- Strong visual presentation
- Clear score and shot feedback
- Robust result handling
- Persistent career state
- Modular systems inside a compact codebase
- Automated smoke testing
- Offline and local operation
- Accessible setup on Windows

**Main distinction:** TOP BINS combines arcade scoring with real-time spatial control and collision-aware presentation.

---

# 21. Current Data Snapshot

The existing `top_bins_save.json` contains:

| Metric | Value |
|---|---|
| Best score | 490 |
| Goals | 93 |
| Misses | 47 |
| Saves | 54 |
| Games | 44 |

This demonstrates that persistent data is already being written and reused by the player experience.

> **Speaker note:** These are local test/save values, not a predefined benchmark or guaranteed project score.

---

# 22. Possible Next Steps

### Gameplay

- Online or local two-player mode
- Ranking and leaderboards
- Additional keeper personalities
- Goalkeeper difficulty tuning
- Multiplayer penalties and shootouts

### Presentation

- Main-menu game preview
- Custom unlockable balls
- Kit and stadium selection
- Match statistics screen

### Engineering

- Split `main.py` into smaller modules
- Add unit tests for trajectory and collision math
- Add configuration file support
- Package an executable for Windows

---

# 23. Recommended 3–Minute Demo

1. Open the main menu and display the save summary
2. Start **Practice** on **Normal**
3. Drag to aim at a bottom corner and release
4. Show a second attempt, then enable the goalkeeper
5. Use **C**, **A/D**, and **W/S** to show curve control
6. Charge a shot with **Space**
7. Demonstrate a goal, save, and replay
8. Open **Challenge** or **Target Practice**
9. Display pause, settings, weather, and career screens

> **Speaker note:** End the demo at a spectacular goal so the audience sees the celebration, net, fireworks, replay, and reset sequence.

---

# 24. Presentation Summary

### TOP BINS delivers

- A complete 3D penalty experience
- Layered control over aim, power, curve, and spin
- Progressive opposition
- Responsive physical and visual feedback
- Multiple modes and career progression
- Local persistence and automated validation

### The central idea

**Make every shot feel controllable, readable, and rewarding.**

---

# Thank You

## TOP BINS

**Questions and Discussion**

Run:

```powershell
python main.py
```
