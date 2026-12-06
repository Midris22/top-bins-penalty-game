"""TOP BINS - a 3D football penalty game built with Ursina."""

import math
import json
import random
import sys
import struct
import wave
import time as python_time
from pathlib import Path

import gltf
from direct.actor.Actor import Actor
from panda3d.core import NodePath, Texture as PandaTexture, TextureAttrib
from ursina import (
    AmbientLight,
    Audio,
    Button,
    camera,
    color,
    curve,
    DirectionalLight,
    Entity,
    application,
    held_keys,
    invoke,
    Mesh,
    Text,
    time,
    mouse,
    Ursina,
    Vec2,
    Vec3,
    window,
)
from ursina.shaders.lit_with_shadows_shader import lit_with_shadows_shader
from ursina.shaders.unlit_shader import unlit_shader
from ursina.texture import Texture


FIELD_LENGTH = 46
GOAL_Z = 20
GOAL_WIDTH = 7.32
GOAL_HEIGHT = 2.44
BALL_RADIUS = 0.31
GOAL_POST_RADIUS = 0.065
BALL_START = Vec3(0, 0.22, -9)
PLAYER_ASSET_DIR = Path(__file__).parent / "assets" / "players"
GRASS_TEXTURE_PATH = Path(__file__).parent / "assets" / "grass" / "Grass005_Color.jpg"
STADIUM_BACKGROUND_PATH = Path(__file__).parent / "assets" / "stadium" / "stadium_01.jpg"
GRASS_TILE_SIZE = 3.5
KIT_TEXTURES = {}


def _ensure_generated_sounds():
    sound_dir = Path(__file__).parent / "assets" / "sounds"
    sound_dir.mkdir(parents=True, exist_ok=True)
    sample_rate = 22050

    def write_tone(filename, duration, low_freq, high_freq, volume=0.22,
                   noise=0.0, stereo=False):
        path = sound_dir / filename
        if path.is_file():
            return
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(2 if stereo else 1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            frames = []
            rng = random.Random(filename)
            for index in range(int(duration * sample_rate)):
                t = index / sample_rate
                fade = max(0.0, 1.0 - t / duration)
                freq = low_freq + (high_freq - low_freq) * t / duration
                envelope = fade * (0.35 + 0.65 * math.sin(math.pi * t / duration))
                tone = math.sin(2 * math.pi * freq * t)
                sample_noise = rng.uniform(-1.0, 1.0) if noise else 0.0
                value = max(-1.0, min(1.0, volume * envelope * (tone + noise * sample_noise)))
                pcm = int(value * 32767)
                if stereo:
                    frames.append(struct.pack("<hh", pcm, pcm))
                else:
                    frames.append(struct.pack("<h", pcm))
            wav.writeframes(b"".join(frames))

    write_tone("kick.wav", 0.22, 105, 58, 0.35, 0.32)
    write_tone("kick_soft.wav", 0.18, 92, 48, 0.24, 0.20)
    write_tone("post.wav", 0.30, 620, 240, 0.24, 0.12)
    write_tone("crossbar.wav", 0.34, 760, 270, 0.26, 0.12)
    write_tone("net.wav", 0.48, 180, 72, 0.19, 0.28)
    write_tone("ground.wav", 0.16, 150, 55, 0.16, 0.22)
    write_tone("body_impact.wav", 0.20, 125, 62, 0.25, 0.30)
    write_tone("glove_save.wav", 0.24, 210, 85, 0.24, 0.26)
    write_tone("dive.wav", 0.20, 95, 46, 0.16, 0.20)
    write_tone("landing.wav", 0.24, 130, 48, 0.20, 0.30)
    write_tone("crowd_cheer.wav", 1.90, 210, 480, 0.18, 0.75, stereo=True)
    write_tone("crowd_save.wav", 1.10, 260, 390, 0.15, 0.70, stereo=True)
    write_tone("crowd_disappointment.wav", 1.30, 360, 155, 0.14, 0.65, stereo=True)
    write_tone("crowd_ambience.wav", 4.00, 80, 115, 0.055, 0.50, stereo=True)
    write_tone("ui_click.wav", 0.08, 440, 660, 0.12, 0.02)
    write_tone("pause.wav", 0.15, 330, 220, 0.13, 0.02)
    write_tone("resume.wav", 0.15, 220, 330, 0.13, 0.02)


class GameAudio:
    def __init__(self):
        _ensure_generated_sounds()
        self.sound_dir = Path(__file__).parent / "assets" / "sounds"
        self.master_volume = 0.75
        self._last_played = {}
        self.ambience = self._load("crowd_ambience.wav", loop=True, volume=0.45)
        if self.ambience:
            self.ambience.play()

    def _load(self, filename, loop=False, volume=1.0):
        path = self.sound_dir / filename
        if not path.is_file():
            print(f"Missing optional sound: {path}")
            return None
        try:
            relative_path = path.relative_to(Path(__file__).parent).as_posix()
            return Audio(relative_path, loop=loop, autoplay=False, volume=volume * self.master_volume)
        except Exception as error:
            print(f"Could not load sound {filename}: {error}")
            return None

    def play(self, filename, volume=1.0, cooldown=0.05):
        now = python_time.monotonic()
        if now - self._last_played.get(filename, -10.0) < cooldown:
            return None
        self._last_played[filename] = now
        try:
            audio = self._load(filename, volume=volume)
            if audio:
                audio.play()
            return audio
        except Exception as error:
            print(f"Could not play sound {filename}: {error}")
            return None

    def set_volume(self, value):
        self.master_volume = max(0.0, min(1.0, value))
        if self.ambience:
            self.ambience.volume = 0.45 * self.master_volume


def _load_player_actor(model_name, parent, kit="outfield"):
    model_path = PLAYER_ASSET_DIR / f"{model_name}.glb"
    if not model_path.is_file():
        raise FileNotFoundError(f"Missing player model: {model_path}")

    actor = Actor(NodePath(gltf.load_model(str(model_path))))
    actor.reparent_to(parent)
    actor.set_scale(2.8)
    actor.set_h(0)
    texture_key = (kit, model_name)
    if texture_key not in KIT_TEXTURES:
        texture_path = PLAYER_ASSET_DIR / f"{kit}_{model_name}_kit.png"
        if not texture_path.is_file():
            raise FileNotFoundError(f"Missing {kit} player kit texture: {texture_path}")
        KIT_TEXTURES[texture_key] = Texture(texture_path, filtering="bilinear")._texture
    if not _apply_player_kit(actor, KIT_TEXTURES[texture_key]):
        raise RuntimeError(f"No base-color texture stage found for player model: {model_path}")
    actor.loop("idle")
    return actor


def _apply_player_kit(actor, kit_texture):
    applied = False
    for geom_path in actor.findAllMatches("**/+GeomNode"):
        geom_node = geom_path.node()
        for geom_index in range(geom_node.getNumGeoms()):
            geom_state = geom_node.getGeomState(geom_index)
            if not geom_state.hasAttrib(TextureAttrib.getClassType()):
                continue
            texture_attrib = geom_state.getAttrib(TextureAttrib.getClassType())
            for stage_index in range(texture_attrib.getNumOnStages()):
                stage = texture_attrib.getOnStage(stage_index)
                if stage.getName() == "Base Color":
                    actor.setTexture(stage, kit_texture, 1)
                    applied = True
    return applied


def _has_player_kit(actor, kit_name):
    if hasattr(actor, "kit_name"):
        return actor.kit_name == kit_name
    for geom_path in actor.findAllMatches("**/+GeomNode"):
        geom_node = geom_path.node()
        for geom_index in range(geom_node.getNumGeoms()):
            geom_state = geom_node.getGeomState(geom_index)
            if not geom_state.hasAttrib(TextureAttrib.getClassType()):
                continue
            texture_attrib = geom_state.getAttrib(TextureAttrib.getClassType())
            for stage_index in range(texture_attrib.getNumOnStages()):
                stage = texture_attrib.getOnStage(stage_index)
                if stage.getName() != "Base Color":
                    continue
                texture = actor.getTexture(stage)
                if texture and texture.getName().startswith(f"{kit_name}_"):
                    return True
    return False


def _face_kicker(actor, world_x, world_z):
    actor.set_h(
        math.degrees(
            math.atan2(BALL_START.x - world_x, world_z - BALL_START.z)
        )
    )


def _unit_cylinder_model(sides=12):
    vertices = []
    triangles = []
    for y in (-0.5, 0.5):
        for side in range(sides):
            angle = 2 * math.pi * side / sides
            vertices.append((0.5 * math.cos(angle), y, 0.5 * math.sin(angle)))

    bottom_center = len(vertices)
    vertices.append((0, -0.5, 0))
    top_center = len(vertices)
    vertices.append((0, 0.5, 0))
    for side in range(sides):
        next_side = (side + 1) % sides
        bottom = side
        top = sides + side
        next_bottom = next_side
        next_top = sides + next_side
        triangles.extend(
            (
                (bottom, top, next_bottom),
                (top, next_top, next_bottom),
                (bottom_center, bottom, next_bottom),
                (top_center, next_top, top),
            )
        )

    model = Mesh(vertices=vertices, triangles=triangles, mode="triangle")
    model.generate()
    return model


def _equirectangular_sphere(stacks=32, slices=64):
    vertices = []
    uvs = []
    triangles = []
    for stack in range(stacks + 1):
        latitude = math.pi * stack / stacks
        for slice_index in range(slices + 1):
            longitude = 2 * math.pi * slice_index / slices
            vertices.append(
                (
                    math.sin(latitude) * math.sin(longitude),
                    math.cos(latitude),
                    math.sin(latitude) * math.cos(longitude),
                )
            )
            uvs.append((slice_index / slices, 1 - stack / stacks))

    for stack in range(stacks):
        for slice_index in range(slices):
            top_left = stack * (slices + 1) + slice_index
            bottom_left = top_left + slices + 1
            top_right = top_left + 1
            bottom_right = bottom_left + 1
            triangles.extend(
                (
                    (top_left, bottom_left, top_right),
                    (top_right, bottom_left, bottom_right),
                )
            )

    model = Mesh(vertices=vertices, triangles=triangles, uvs=uvs, mode="triangle")
    model.generate()
    return model


class Stadium:
    """Build the pitch, goal, stands, crowd, and floodlights from 3D geometry."""

    def __init__(self):
        self.pitch = Entity(
            model="plane",
            scale=(42, 1, FIELD_LENGTH),
            position=(0, 0, 4),
            texture=Texture(GRASS_TEXTURE_PATH, filtering="mipmap"),
            texture_scale=(42 / GRASS_TILE_SIZE, FIELD_LENGTH / GRASS_TILE_SIZE),
            shader=lit_with_shadows_shader,
            color=color.rgb32(150, 205, 160),
        )
        grass_texture = self.pitch.texture._texture
        grass_texture.setWrapU(PandaTexture.WMRepeat)
        grass_texture.setWrapV(PandaTexture.WMRepeat)
        grass_texture.generateRamMipmapImages()
        grass_texture.setMinfilter(PandaTexture.FTLinearMipmapLinear)
        grass_texture.setMagfilter(PandaTexture.FTLinear)
        grass_texture.setAnisotropicDegree(8)
        self._pitch_markings()
        self._mowing_bands()
        self._goal()
        self._stands()
        self._floodlights()

    def _line(self, start, end, width=0.055, shade=color.white):
        middle = (Vec3(*start) + Vec3(*end)) / 2
        direction = Vec3(*end) - Vec3(*start)
        length = direction.length()
        scale = (length, 0.035, width) if abs(direction.x) > abs(direction.z) else (width, 0.035, length)
        return Entity(
            model="cube",
            position=middle,
            scale=scale,
            color=shade,
        )

    def _pitch_markings(self):
        line = color.rgb32(224, 239, 215)
        self._line((-21, 0.035, -19), (21, 0.035, -19), shade=line)
        self._line((-21, 0.035, 27), (21, 0.035, 27), shade=line)
        self._line((-21, 0.035, -19), (-21, 0.035, 27), shade=line)
        self._line((21, 0.035, -19), (21, 0.035, 27), shade=line)
        self._line((-21, 0.035, 4), (21, 0.035, 4), shade=line)
        self._line((0, 0.04, -19), (0, 0.04, 27), width=0.04, shade=line)
        Entity(
            model="circle",
            position=(0, 0.045, 4),
            rotation=(90, 0, 0),
            scale=(9, 0.025, 9),
            color=line,
        )
        self._line((-20, 0.04, GOAL_Z - 16.5), (20, 0.04, GOAL_Z - 16.5), shade=line)
        for x in (-20, 20):
            self._line((x, 0.04, GOAL_Z - 16.5), (x, 0.04, GOAL_Z), shade=line)
        self._line((-9.16, 0.04, GOAL_Z - 5.5), (9.16, 0.04, GOAL_Z - 5.5), shade=line)
        for x in (-9.16, 9.16):
            self._line((x, 0.04, GOAL_Z - 5.5), (x, 0.04, GOAL_Z), shade=line)
        Entity(
            model="circle",
            position=(0, 0.055, -6.5),
            rotation=(90, 0, 0),
            scale=(0.24, 0.08, 0.24),
            color=color.white,
        )
        Entity(
            model="circle",
            position=(0, 0.045, GOAL_Z - 11),
            rotation=(90, 0, 0),
            scale=(0.22, 0.08, 0.22),
            color=line,
        )

    def _mowing_bands(self):
        self.mowing_bands = []
        stripe_length = FIELD_LENGTH / 12
        for index in range(12):
            shade = (
                color.rgba32(220, 255, 220, 20)
                if index % 2 == 0
                else color.rgba32(30, 75, 38, 24)
            )
            self.mowing_bands.append(
                Entity(
                    model="plane",
                    position=(0, 0.008, -19 + (index + 0.5) * stripe_length),
                    scale=(41.9, 1, stripe_length),
                    color=shade,
                )
            )

    def _goal(self):
        post_color = color.rgb32(245, 248, 250)
        post_radius = 0.13
        self.net_entities = []
        for x in (-GOAL_WIDTH / 2, GOAL_WIDTH / 2):
            Entity(
                model="cube",
                position=(x, GOAL_HEIGHT / 2, GOAL_Z),
                scale=(post_radius, GOAL_HEIGHT, post_radius),
                color=post_color,
            )
        Entity(
            model="cube",
            position=(0, GOAL_HEIGHT, GOAL_Z),
            scale=(GOAL_WIDTH + post_radius, post_radius, post_radius),
            color=post_color,
        )
        net_color = color.rgba32(220, 237, 244, 125)
        net_back = GOAL_Z + 2.1
        for x in [round(-GOAL_WIDTH / 2 + i * 0.4, 2) for i in range(19)]:
            net = Entity(
                model="cube",
                position=(x, GOAL_HEIGHT / 2, net_back),
                scale=(0.018, GOAL_HEIGHT, 0.018),
                color=net_color,
            )
            self.net_entities.append(net)
        for y in [round(i * 0.35, 2) for i in range(8)]:
            net = Entity(
                model="cube",
                position=(0, y, net_back),
                scale=(GOAL_WIDTH, 0.018, 0.018),
                color=net_color,
            )
            self.net_entities.append(net)
        for x in (-GOAL_WIDTH / 2, GOAL_WIDTH / 2):
            for z in (GOAL_Z + 0.7, net_back):
                Entity(
                    model="cube",
                    position=(x, GOAL_HEIGHT / 2, z),
                    scale=(0.018, GOAL_HEIGHT, 0.018),
                    color=net_color,
                )
            for z in (GOAL_Z + 0.7, net_back):
                Entity(
                    model="cube",
                    position=(x / 2, GOAL_HEIGHT, z),
                    scale=(GOAL_WIDTH / 2, 0.018, 0.018),
                    color=net_color,
                )
            for y in [round(i * 0.35, 2) for i in range(1, 7)]:
                Entity(
                    model="cube",
                    position=(x, y, GOAL_Z + 1.4),
                    scale=(0.018, 0.018, 1.4),
                    color=net_color,
                )
        for x in [round(-GOAL_WIDTH / 2 + i * 0.5, 2) for i in range(1, 15)]:
            Entity(
                model="cube",
                position=(x, GOAL_HEIGHT, GOAL_Z + 1.4),
                scale=(0.018, 0.018, 1.4),
                color=net_color,
            )

    def _stands(self):
        stand_colors = (
            color.rgb32(19, 34, 56),
            color.rgb32(27, 47, 73),
            color.rgb32(33, 54, 80),
        )
        for tier, z in enumerate((30, 34.2, 38.4)):
            Entity(
                model="cube",
                position=(0, 2.1 + tier * 2.9, z),
                scale=(52, 0.42, 4),
                color=stand_colors[tier],
            )
        for side in (-1, 1):
            for tier, x in enumerate((23.7, 27.8, 31.9)):
                Entity(
                    model="cube",
                    position=(side * x, 4.0 + tier * 2.3, 5),
                    scale=(4, 4.4, 46),
                    color=stand_colors[tier],
                )

        # Tiny individual spectators form visible, varied crowd sections.
        crowd_palette = (
            color.rgb32(236, 76, 80),
            color.rgb32(245, 193, 72),
            color.rgb32(67, 151, 221),
            color.rgb32(234, 237, 242),
            color.rgb32(99, 194, 139),
        )
        rng = random.Random(23)
        for side in (-1, 1):
            for row in range(3):
                for seat in range(38):
                    Entity(
                        model="sphere",
                        position=(
                            -24 + seat * 1.3 + rng.uniform(-0.2, 0.2),
                            3.0 + row * 2.3 + rng.uniform(-0.15, 0.2),
                            27.75 + row * 4.2 + rng.uniform(-0.2, 0.2),
                        ),
                        scale=(0.28, 0.38, 0.24),
                        color=rng.choice(crowd_palette),
                    )
                    Entity(
                        model="sphere",
                        position=(
                            side * (21.6 + row * 4.1 + rng.uniform(-0.15, 0.15)),
                            3.0 + row * 2.3 + rng.uniform(-0.15, 0.2),
                            -17 + seat * 1.3 + rng.uniform(-0.2, 0.2),
                        ),
                        scale=(0.27, 0.38, 0.24),
                        color=rng.choice(crowd_palette),
                    )

    def _floodlights(self):
        for x in (-24, 24):
            for z in (-8, 22):
                Entity(
                    model="cube",
                    position=(x, 12, z),
                    scale=(0.25, 18, 0.25),
                    color=color.rgb32(111, 130, 151),
                )
                Entity(
                    model="cube",
                    position=(x, 21, z),
                    scale=(3.6, 0.35, 0.65),
                    color=color.rgb32(233, 241, 252),
                )


class DetailedFootballPlayer:
    """Procedural, animatable football player used for the kicker and defensive wall."""

    def __init__(self, position=(0, 0, 0), kit="outfield"):
        self.kit_name = kit
        self.root = Entity(position=position)
        self.visual = Entity(parent=self.root, rotation_y=180)
        self.cylinder_model = _unit_cylinder_model()
        self.left_leg_parts = []
        self.right_leg_parts = []
        self.left_arm_parts = []
        self.right_arm_parts = []
        self._build_model()

    def _build_model(self):
        skin = color.rgb32(177, 125, 91)
        jersey = (
            color.rgb32(26, 92, 205)
            if self.kit_name == "outfield"
            else color.rgb32(210, 50, 68)
        )
        jersey_shadow = color.rgb32(18, 68, 158)
        shorts = color.rgb32(238, 242, 248)
        socks = color.rgb32(242, 246, 250)
        boots = color.rgb32(18, 21, 27)

        # Head and facial details
        Entity(parent=self.visual, model="sphere", position=(0, 1.82, 0),
               scale=(0.27, 0.34, 0.25), color=skin)
        Entity(parent=self.visual, model="sphere", position=(0, 1.98, 0.015),
               scale=(0.275, 0.09, 0.255), color=color.rgb32(34, 26, 22))
        for x in (-0.10, 0.10):
            Entity(parent=self.visual, model="sphere", position=(x, 1.84, 0.218),
                   scale=(0.038, 0.028, 0.018), color=color.rgb32(58, 49, 43))
            Entity(parent=self.visual, model="cube", position=(x, 1.895, 0.222),
                   scale=(0.105, 0.018, 0.018), color=color.rgb32(44, 31, 24))
            Entity(parent=self.visual, model="sphere", position=(x * 1.45, 1.80, 0.01),
                   scale=(0.055, 0.075, 0.035), color=skin)
        Entity(parent=self.visual, model="cube", position=(0, 1.74, 0.225),
               scale=(0.055, 0.025, 0.018), color=color.rgb32(104, 61, 48))
        Entity(parent=self.visual, model="cube", position=(0, 1.675, 0.226),
               scale=(0.105, 0.018, 0.018), color=color.rgb32(122, 55, 57))

        # Neck, torso, jersey sleeves, collar and shirt details
        Entity(parent=self.visual, model=self.cylinder_model, position=(0, 1.57, 0),
               scale=(0.14, 0.20, 0.14), color=skin)
        Entity(parent=self.visual, model="cube", position=(0, 1.58, 0.205),
               scale=(0.19, 0.035, 0.018), color=jersey_shadow)
        Entity(parent=self.visual, model="sphere", position=(0, 1.24, 0),
               scale=(0.52, 0.72, 0.31), color=jersey)
        Entity(parent=self.visual, model="cube", position=(0, 1.42, 0.164),
               scale=(0.24, 0.055, 0.018), color=color.rgb32(248, 250, 252))
        Entity(parent=self.visual, model="cube", position=(0, 1.30, 0.166),
               scale=(0.035, 0.46, 0.018), color=jersey_shadow)
        Entity(parent=self.visual, model="cube", position=(0, 1.29, 0.169),
               scale=(0.11, 0.16, 0.018), color=color.white)
        Entity(parent=self.visual, model="cube", position=(0, 1.15, 0.171),
               scale=(0.22, 0.025, 0.018), color=jersey_shadow)

        # Short and legs
        Entity(parent=self.visual, model="sphere", position=(0, 0.79, 0),
               scale=(0.57, 0.31, 0.34), color=shorts)
        for side in (-1, 1):
            Entity(parent=self.visual, model="sphere", position=(side * 0.20, 0.60, 0),
                   scale=(0.19, 0.30, 0.19), color=skin)
            shin = Entity(parent=self.visual, model=self.cylinder_model, position=(side * 0.20, 0.38, 0),
                          scale=(0.14, 0.36, 0.14), color=socks)
            Entity(parent=self.visual, model="cube", position=(side * 0.20, 0.40, 0.075),
                   scale=(0.12, 0.025, 0.018), color=jersey_shadow)
            Entity(parent=self.visual, model="sphere", position=(side * 0.20, 0.14, -0.02),
                   scale=(0.16, 0.12, 0.29), color=boots)
            Entity(parent=self.visual, model="cube", position=(side * 0.20, 0.045, -0.11),
                   scale=(0.27, 0.055, 0.48), color=boots)
            for stud_x in (-0.07, 0.07):
                for stud_z in (-0.10, 0.10):
                    Entity(parent=self.visual, model=self.cylinder_model,
                           position=(side * 0.20 + stud_x, 0.015, stud_z - 0.11),
                           scale=(0.018, 0.028, 0.018), color=color.rgb32(90, 96, 102))

            shoulder = (side * 0.27, 1.46, 0)
            elbow = (side * 0.48, 1.30, 0)
            wrist = (side * 0.68, 1.20, 0)
            upper_arm = self._segment(shoulder, elbow, 0.18, jersey)
            forearm = self._segment(elbow, wrist, 0.12, skin)
            hand = Entity(parent=self.visual, model="sphere", position=(side * 0.70, 1.18, 0),
                          scale=(0.13, 0.16, 0.09), color=skin)
            Entity(parent=self.visual, model="sphere", position=(side * 0.28, 1.48, 0),
                   scale=(0.20, 0.20, 0.18), color=jersey)
            for finger in range(4):
                Entity(
                    parent=self.visual,
                    model="cube",
                    position=(side * (0.68 + finger * 0.035), 1.09, 0.03),
                    scale=(0.025, 0.09, 0.025),
                    color=skin,
                )
            (self.left_leg_parts if side < 0 else self.right_leg_parts).append(shin)
            (self.left_arm_parts if side < 0 else self.right_arm_parts).extend(
                (upper_arm, forearm, hand)
            )

    def set_pos(self, x, y, z):
        self.root.position = (x, y, z)

    def set_h(self, heading):
        self.visual.rotation_y = heading

    def getH(self):
        return self.visual.rotation_y

    def kick(self):
        self.visual.animate_rotation(Vec3(-4, 180, 0), duration=0.18, curve=curve.out_quad)
        for part in self.right_leg_parts:
            part.animate_rotation(Vec3(0, 0, -28), duration=0.16, curve=curve.out_quad)
        for part in self.right_arm_parts:
            part.animate_rotation(Vec3(0, 0, -14), duration=0.14, curve=curve.out_quad)
        invoke(self.visual.animate_rotation, Vec3(0, 180, 0), delay=0.22,
               duration=0.32, curve=curve.out_quad)
        invoke(self._finish_kick, delay=0.22)

    def _finish_kick(self):
        for part in self.right_leg_parts + self.right_arm_parts:
            part.animate_rotation(Vec3(0, 0, 0), duration=0.32, curve=curve.out_quad)

    def celebrate(self):
        self.visual.animate_rotation(Vec3(0, 180, 8), duration=0.22, curve=curve.out_back)
        invoke(self.visual.animate_rotation, Vec3(0, 180, 0), delay=0.85,
               duration=0.35, curve=curve.out_quad)

    def update_idle(self, elapsed):
        if getattr(self.root, "enabled", True):
            self.visual.position_y = math.sin(elapsed * 1.7) * 0.012
            self.visual.rotation_z = math.sin(elapsed * 1.35) * 1.2

    def _segment(self, start, end, diameter, shade):
        start = Vec3(*start)
        end = Vec3(*end)
        direction = end - start
        return Entity(
            parent=self.visual,
            model=self.cylinder_model,
            position=(start + end) / 2,
            scale=(diameter, direction.length(), diameter),
            rotation_z=math.degrees(math.atan2(-direction.x, direction.y)),
            color=shade,
        )


class Goalkeeper:
    """A detailed, lightweight goalkeeper with a responsive dive."""

    def __init__(self):
        self.root = Entity(position=(0, 0, GOAL_Z - 0.45))
        self.visual = Entity(parent=self.root, rotation_y=180)
        self.cylinder_model = _unit_cylinder_model()
        self.number_parts = []
        self.gloves = []
        self._build_model()
        self.diving = False

    def _build_model(self):
        shirt = color.rgb32(239, 139, 30)
        shirt_shadow = color.rgb32(188, 91, 18)
        shorts = color.rgb32(28, 45, 80)
        skin = color.rgb32(188, 132, 96)
        glove_color = color.rgb32(238, 239, 79)
        boot = color.rgb32(22, 25, 31)

        # Head and detailed face
        Entity(parent=self.visual, model="sphere", position=(0, 1.82, 0),
               scale=(0.29, 0.36, 0.27), color=skin)
        Entity(parent=self.visual, model="sphere", position=(0, 2.05, -0.01),
               scale=(0.30, 0.11, 0.27), color=color.rgb32(52, 38, 29))
        for x in (-0.11, 0.11):
            Entity(parent=self.visual, model="sphere", position=(x, 1.84, 0.235),
                   scale=(0.035, 0.028, 0.018), color=color.rgb32(60, 51, 44))
            Entity(parent=self.visual, model="cube", position=(x, 1.90, 0.238),
                   scale=(0.11, 0.018, 0.018), color=color.rgb32(47, 33, 27))
            Entity(parent=self.visual, model="sphere", position=(x * 1.45, 1.80, 0.01),
                   scale=(0.055, 0.075, 0.035), color=skin)
        Entity(parent=self.visual, model="cube", position=(0, 1.74, 0.245),
               scale=(0.055, 0.028, 0.018), color=color.rgb32(118, 75, 58))
        Entity(parent=self.visual, model="cube", position=(0, 1.675, 0.246),
               scale=(0.105, 0.018, 0.018), color=color.rgb32(128, 58, 60))

        # Neck and long-sleeved jersey
        Entity(parent=self.visual, model=self.cylinder_model, position=(0, 1.58, 0),
               scale=(0.15, 0.20, 0.15), color=skin)
        Entity(parent=self.visual, model="sphere", position=(0, 1.24, 0),
               scale=(0.58, 0.70, 0.36), color=shirt)
        Entity(parent=self.visual, model="cube", position=(0, 1.42, 0.19),
               scale=(0.25, 0.055, 0.018), color=color.rgb32(238, 245, 247))
        Entity(parent=self.visual, model="cube", position=(0, 1.30, 0.192),
               scale=(0.035, 0.44, 0.018), color=shirt_shadow)
        for position, scale in (
            ((0, 1.30, 0.194), (0.045, 0.28, 0.025)),
            ((-0.045, 1.54, 0.194), (0.09, 0.045, 0.025)),
            ((0, 1.16, 0.194), (0.15, 0.045, 0.025)),
        ):
            self.number_parts.append(
                Entity(parent=self.visual, model="cube", position=position,
                       scale=scale, color=color.white)
            )

        # Shorts and two-piece legs
        Entity(parent=self.visual, model="sphere", position=(0, 0.78, 0),
               scale=(0.60, 0.34, 0.36), color=shorts)
        self.left_leg = []
        self.right_leg = []
        for side in (-1, 1):
            thigh = Entity(parent=self.visual, model=self.cylinder_model,
                           position=(side * 0.20, 0.58, 0),
                           scale=(0.16, 0.36, 0.16), color=skin)
            sock = Entity(parent=self.visual, model=self.cylinder_model,
                          position=(side * 0.20, 0.32, 0),
                          scale=(0.14, 0.30, 0.14), color=glove_color)
            Entity(parent=self.visual, model="cube",
                   position=(side * 0.20, 0.42, 0.075),
                   scale=(0.12, 0.025, 0.018), color=shirt_shadow)
            boot_entity = Entity(parent=self.visual, model="sphere",
                                 position=(side * 0.20, 0.12, -0.02),
                                 scale=(0.19, 0.12, 0.32), color=boot)
            sole = Entity(parent=self.visual, model="cube",
                          position=(side * 0.20, 0.045, -0.11),
                          scale=(0.30, 0.055, 0.50), color=boot)
            for stud_x in (-0.08, 0.08):
                for stud_z in (-0.11, 0.11):
                    Entity(parent=self.visual, model=self.cylinder_model,
                           position=(side * 0.20 + stud_x, 0.012, stud_z - 0.11),
                           scale=(0.018, 0.028, 0.018),
                           color=color.rgb32(92, 98, 105))
            (self.left_leg if side < 0 else self.right_leg).extend((thigh, sock, boot_entity, sole))

            shoulder = (side * 0.28, 1.48, 0)
            elbow = (side * 0.50, 1.31, 0)
            wrist = (side * 0.72, 1.23, 0)
            upper_arm = self._segment(shoulder, elbow, 0.19, shirt)
            forearm = self._segment(elbow, wrist, 0.14, shirt_shadow)
            palm = Entity(parent=self.visual, model="sphere",
                          position=(side * 0.77, 1.21, 0.015),
                          scale=(0.18, 0.15, 0.11), color=glove_color)
            self.gloves.append(palm)
            for finger_index in range(4):
                Entity(parent=self.visual, model="cube",
                       position=(side * (0.78 + finger_index * 0.038), 1.14, 0.02),
                       scale=(0.035, 0.10, 0.045), color=glove_color)
            if side < 0:
                self.left_arm_upper, self.left_arm_forearm = upper_arm, forearm
            else:
                self.right_arm_upper, self.right_arm_forearm = upper_arm, forearm

    def _segment(self, start, end, diameter, shade):
        start = Vec3(*start)
        end = Vec3(*end)
        direction = end - start
        segment = Entity(
            parent=self.visual,
            model=self.cylinder_model,
            position=(start + end) / 2,
            scale=(diameter, direction.length(), diameter),
            rotation_z=math.degrees(math.atan2(-direction.x, direction.y)),
            color=shade,
        )
        return segment

    def reset(self):
        self.root.position = (0, 0, GOAL_Z - 0.45)
        self.root.rotation = (0, 0, 0)
        self.visual.rotation_z = 0
        self.visual.position = (0, 0, 0)
        for arm_name in ("left_arm_upper", "left_arm_forearm",
                         "right_arm_upper", "right_arm_forearm"):
            getattr(self, arm_name).rotation = (0, 0, 0)
        for leg in (getattr(self, "left_leg", []) + getattr(self, "right_leg", [])):
            leg.rotation = (0, 0, 0)
        self.diving = False

    def dive(self, target_x, target_y):
        self.diving = True

        dive_x = max(-2.9, min(2.9, target_x * 0.88))
        dive_height = max(-12, min(18, (target_y - 1.22) * 15))
        direction = 1 if target_x > 0 else -1 if target_x < 0 else 0

        self.root.animate_position(
            Vec3(dive_x, 0, GOAL_Z - 0.45),
            duration=0.38,
            curve=curve.out_quad,
        )

        roll = 48 if direction > 0 else -48 if direction < 0 else 0

        self.root.animate_rotation(
            Vec3(dive_height, 0, roll),
            duration=0.38,
            curve=curve.out_quad,
        )

        if direction != 0:
            for arm_name in ("left_arm_upper", "left_arm_forearm",
                             "right_arm_upper", "right_arm_forearm"):
                arm = getattr(self, arm_name)
                arm.animate_rotation(
                    Vec3(0, 0, direction * (62 if "upper" in arm_name else 38)),
                    duration=0.32,
                    curve=curve.out_quad,
                )
            for leg in (getattr(self, "left_leg", []) + getattr(self, "right_leg", [])):
                if leg in getattr(self, "left_leg", []):
                    leg.animate_rotation(
                        Vec3(0, 0, direction * (-24)),
                        duration=0.34,
                        curve=curve.out_quad,
                    )
                else:
                    leg.animate_rotation(
                        Vec3(0, 0, direction * 24),
                        duration=0.34,
                        curve=curve.out_quad,
                    )

    def recover(self):
        self.root.animate_position(
            Vec3(0, 0, GOAL_Z - 0.45),
            duration=0.55,
            curve=curve.out_quad,
        )
        self.root.animate_rotation(
            Vec3(0, 0, 0),
            duration=0.55,
            curve=curve.out_quad,
        )
        for arm_name in ("left_arm_upper", "left_arm_forearm",
                         "right_arm_upper", "right_arm_forearm"):
            getattr(self, arm_name).animate_rotation(
                Vec3(0, 0, 0),
                duration=0.55,
                curve=curve.out_quad,
            )
        for leg in (getattr(self, "left_leg", []) + getattr(self, "right_leg", [])):
            leg.animate_rotation(
                Vec3(0, 0, 0),
                duration=0.55,
                curve=curve.out_quad,
            )
        invoke(self._finish_recovery, delay=0.56)

    def _finish_recovery(self):
        self.diving = False

    def update_idle(self, elapsed):
        if not self.diving:
            self.visual.position_y = math.sin(elapsed * 1.8) * 0.012
            self.visual.rotation_z = math.sin(elapsed * 1.4) * 1.0


class DefensiveWall:
    """A compact line of defenders used in the later free-kick rounds."""

    def __init__(self):
        self.root = Entity(position=(0, 0, 7.5), enabled=False)
        self.positions = (-1.5, -0.5, 0.5, 1.5)
        self.players = []
        for x in self.positions:
            player = DetailedFootballPlayer(position=(x, 0, 0), kit="outfield")
            player.root.parent = self.root
            player.set_h(0)
            if x < 0:
                player.visual.rotation_y = 18
            elif x > 0:
                player.visual.rotation_y = -18
            self.players.append(player)

    def blocks(self, x, y):
        return any(abs(x - defender_x) < 0.38 and 0.35 < y < 2.0 for defender_x in self.positions)


class GameController(Entity):
    """Register the game loop and input callbacks with Ursina's scene."""

    def __init__(self, game):
        super().__init__()
        self.game = game

    def update(self):
        self.game.update()

    def input(self, key):
        return self.game.input(key)


class PenaltyGame:
    def __init__(self):
        self.app = Ursina(title="TOP BINS", vsync=False)
        self.audio = GameAudio()
        self.master_volume = 0.75
        window.borderless = False
        window.color = color.rgb32(8, 16, 29)
        window.exit_button.visible = False
        window.fps_counter.enabled = True
        self.camera_home = Vec3(0.25, 2.55, -12.6)
        camera.position = self.camera_home
        camera.fov = 43
        self.camera_focus = Vec3(0, 1.35, GOAL_Z - 2.0)
        camera.look_at(self.camera_focus)
        stadium_texture = Texture(STADIUM_BACKGROUND_PATH, filtering="mipmap")
        stadium_map = stadium_texture._texture
        stadium_map.setWrapU(PandaTexture.WMRepeat)
        stadium_map.setWrapV(PandaTexture.WMClamp)
        stadium_map.generateRamMipmapImages()
        stadium_map.setMinfilter(PandaTexture.FTLinearMipmapLinear)
        stadium_map.setMagfilter(PandaTexture.FTLinear)
        stadium_map.setAnisotropicDegree(8)
        self.sky = Entity(
            model=_equirectangular_sphere(),
            position=(0, 0, 0),
            scale=500,
            texture=stadium_texture,
            shader=unlit_shader,
            rotation=(-15, 180, 0),
        )
        self.sky.setTwoSided(True)
        self.sky.setDepthWrite(False)
        self.sky.setBin("background", 0)
        AmbientLight(color=color.rgba(0.57, 0.64, 0.75, 0.8))
        sun = DirectionalLight(shadow_map_resolution=(512, 512))
        sun.look_at(Vec3(-1, -2, 1))
        sun.shadows = True

        self.stadium = Stadium()
        self.keeper = Goalkeeper()
        self.wall = DefensiveWall()
        self.kicker = DetailedFootballPlayer(
            position=(BALL_START.x, 0, BALL_START.z - 1.15),
            kit="outfield",
        )
        self.kicker.set_h(0)
        self.ball = Entity(
            model="sphere",
            position=BALL_START,
            scale=0.62,
            color=color.rgb32(247, 248, 244),
            collider="sphere",
        )
        self.ball_shadow = Entity(
            model="circle",
            position=(BALL_START.x, 0.025, BALL_START.z),
            rotation=(90, 0, 0),
            scale=(0.58, 0.01, 0.42),
            color=color.rgba32(12, 19, 13, 105),
        )
        self.ball.rotation = (12, 18, 0)
        for panel_position in (
            (0, 0.43, 0.0),
            (0.36, 0.18, 0.0),
            (-0.36, -0.18, 0.0),
            (0, -0.42, 0.0),
            (-0.36, 0.18, 0.0),
            (0.36, -0.18, 0.0),
        ):
            Entity(
                parent=self.ball,
                model="sphere",
                position=panel_position,
                scale=0.17,
                color=color.rgb32(25, 30, 38),
            )
        self.followthrough_arrow = Entity(
            position=(BALL_START.x, 0.07, BALL_START.z),
            enabled=False,
        )
        Entity(
            parent=self.followthrough_arrow,
            model="cube",
            position=(0, 0, 0.38),
            scale=(0.055, 0.045, 0.72),
            color=color.rgb32(255, 215, 83),
        )
        for side in (-1, 1):
            Entity(
                parent=self.followthrough_arrow,
                model="cube",
                position=(side * 0.075, 0, 0.73),
                scale=(0.045, 0.045, 0.24),
                rotation_y=side * 35,
                color=color.rgb32(255, 215, 83),
            )
        self.followthrough_mode = False
        self.followthrough_angle = 0.0
        self.followthrough_strength = 0.5
        self.aim_x = 0.0
        self.aim_y = 1.22
        self.aim_z = GOAL_Z - 0.08
        self.aim_ground = False
        self.aim_step = 0.15
        self.dragging = False
        self.drag_mode = None
        self.drag_origin = Vec2(0, 0)
        self.drag_previous = Vec2(0, 0)
        self.drag_path_points = []
        self.shot_path = []
        self.shot_path_segments = []
        self.power = 0.0
        self.charging = False
        self.shot_active = False
        self.ball_returning = False
        self.return_time = 0.0
        self.shot_time = 0.0
        self.shot_duration = 0.0
        self.velocity = Vec3(0, 0, 0)
        self.curve_acceleration = 0.0
        self.spin_velocity = 0.0
        self.spin_offset = 0.0
        self.character_time = 0.0
        self.ball_velocity = Vec3(0, 0, 0)
        self.physics_active = False
        self.collision_cooldown = {}
        self.pending_shot_result = None
        self.frame_contact = None
        self.shot_resolved = True
        self.shot_elapsed_after_target = 0.0
        self.top_corner_shot = False
        self.top_corner_keeper_save = None
        self.net_reaction_time = 0.0
        self.net_reaction_strength = 0.0
        self.net_reaction_hit = Vec3(0, 1.22, GOAL_Z + 1.05)
        self.shots = 0
        self.misses_this_run = 0
        self.score = 0
        self.streak = 0
        self.selected_mode = "Challenge"
        self.current_mode = "Challenge"
        self.difficulty = "Normal"
        self.target_score = 0
        self.target_time_left = 45.0
        self.target_hits = 0
        self.target_entity = None
        self.target_position = Vec3(0, 1.22, GOAL_Z - 0.08)
        self.target_moving = False
        self.target_time = 0.0
        self.weather = "Sunny"
        self.wind_strength = 0.0
        self.wind_direction = 0
        self.weather_particles = []
        self.replay_active = False
        self.replay_frames = []
        self.replay_index = 0
        self.replay_timer = 0.0
        self.game_state = "menu"
        self.time_left = 60.0
        self.save_path = Path(__file__).with_name("top_bins_save.json")
        self.save_data = self._load_save()
        self.fullscreen = False
        self.status_text = Text(
            text="DRAG FROM THE BALL TOWARD YOUR TARGET  •  RELEASE TO SHOOT",
            origin=(0, 0),
            position=(0, -0.43),
            scale=0.82,
            color=color.rgb32(235, 241, 248),
        )
        self.score_text = Text(text="SCORE  0     SHOTS  0", position=(-0.84, 0.45), scale=1.1)
        self.power_text = Text(text="POWER", position=(0.70, -0.37), scale=0.8)
        self.power_bg = Entity(
            parent=camera.ui,
            model="quad",
            position=(0.81, -0.44),
            scale=(0.25, 0.028),
            color=color.rgba32(255, 255, 255, 55),
        )
        self.power_fill = Entity(
            parent=camera.ui,
            model="quad",
            position=(0.685, -0.44),
            scale=(0, 0.02),
            origin=(-0.5, 0),
            color=color.rgb32(72, 219, 148),
        )
        self.aim_marker = Entity(
            position=self._target_position(),
        )
        Entity(
            parent=self.aim_marker,
            model="cube",
            scale=(0.38, 0.025, 0.025),
            color=color.rgb32(87, 241, 173),
        )
        Entity(
            parent=self.aim_marker,
            model="cube",
            scale=(0.025, 0.38, 0.025),
            color=color.rgb32(87, 241, 173),
        )
        Entity(
            parent=self.aim_marker,
            model="sphere",
            scale=0.085,
            color=color.rgb32(235, 255, 246),
        )
        for _ in range(24):
            self.shot_path_segments.append(
                Entity(
                    model="cube",
                    scale=(0.045, 0.045, 0.1),
                    color=color.rgb32(255, 215, 83),
                    enabled=False,
                )
            )
        self._build_ui()
        self.result_text = Text(
            parent=camera.ui,
            text="",
            origin=(0, 0),
            position=(0, 0.20),
            scale=3.2,
            color=color.white,
            enabled=False,
        )
        self.result_detail_text = Text(
            parent=camera.ui,
            text="",
            origin=(0, 0),
            position=(0, 0.12),
            scale=0.9,
            color=color.white,
            enabled=False,
        )
        self.result_effect_time = 0.0
        self.result_rgb = (255, 255, 255)
        self.firework_particles = []
        self.impact_particles = []
        self.impact_particle_index = 0
        self.firework_schedule = []
        self.firework_rng = random.Random()
        for _ in range(60):
            particle = Entity(
                model="sphere",
                scale=0.075,
                color=color.rgba32(255, 220, 100, 255),
                enabled=False,
            )
            self.firework_particles.append({
                "entity": particle,
                "velocity": Vec3(0, 0, 0),
                "life": 0.0,
                "duration": 0.0,
                "rgb": (255, 220, 100),
            })
        for _ in range(8):
            self.impact_particles.append(
                Entity(model="sphere", scale=0.1, enabled=False)
            )
        self._set_ui_state()
        self.controller = GameController(self)

        if "--smoke-test" in sys.argv:
            self._smoke_test()
            invoke(application.quit, delay=0.45)
            self.app.run()
        else:
            self.app.run()

    def _target_position(self):
        return Vec3(self.aim_x, self.aim_y, self.aim_z)

    def _smoke_test(self):
        assert self.stadium.pitch.enabled
        assert self.stadium.pitch.texture is not None
        assert len(self.stadium.mowing_bands) == 12
        assert self.sky.texture is not None
        assert self.ball.enabled and self.keeper.root.enabled
        assert self.keeper.visual.enabled
        assert len(self.keeper.number_parts) == 3
        assert len(self.keeper.gloves) == 2
        assert len(self.wall.players) == len(self.wall.positions)
        assert all(
            _has_player_kit(player, "outfield")
            for player in self.wall.players
        )
        assert self._points_for_goal(-3.0, 2.0) == 100
        assert self._points_for_goal(3.0, 2.0) == 100
        assert self._points_for_goal(-3.0, 0.4) == 60
        assert self._points_for_goal(3.0, 0.4) == 60
        assert self._points_for_goal(3.0, 1.2) == 40
        assert self._points_for_goal(0.0, 1.2) == 10
        assert self.keeper.visual.rotation_y == 180
        assert self.wall.players[0].getH() > 0
        assert self.wall.players[-1].getH() < 0
        original_ball_position = Vec3(self.ball.position)
        original_replay_active = self.replay_active
        original_shot_active = self.shot_active
        original_ball_returning = self.ball_returning
        self.ball.position = Vec3(2.0, 2.0, GOAL_Z)
        self.replay_active = True
        self.shot_active = False
        self.ball_returning = False
        replay_camera, replay_focus = self._camera_targets()
        assert math.isclose(replay_camera.z, GOAL_Z - 7.5)
        assert math.isclose(replay_focus.z, GOAL_Z + 4.0)
        self.ball.position = original_ball_position
        self.replay_active = original_replay_active
        self.shot_active = original_shot_active
        self.ball_returning = original_ball_returning
        center_target = Vec3(0, 1.22, GOAL_Z - 0.08)
        weak_duration, weak_velocity, _ = self._shot_trajectory(
            0.2, center_target, 0
        )
        strong_duration, strong_velocity, _ = self._shot_trajectory(
            1.0, center_target, 0
        )
        left_curve = self._shot_trajectory(0.65, center_target, -1)[2]
        right_curve = self._shot_trajectory(0.65, center_target, 1)[2]
        weak_height = max(
            BALL_START.y,
            BALL_START.y + weak_velocity.y * weak_duration - 4.9 * weak_duration**2,
        )
        strong_height = (
            BALL_START.y
            + strong_velocity.y * strong_duration
            - 4.9 * strong_duration**2
        )
        assert math.isclose(weak_height, center_target.y, abs_tol=0.01)
        assert math.isclose(strong_height, center_target.y, abs_tol=0.01)
        assert strong_velocity.length() > weak_velocity.length()
        assert left_curve < 0 < right_curve
        assert self.menu_root.children[0].color.rgba32 == (6, 14, 27, 165)
        assert len(self.buttons) > 0
        self.game_state = "playing"
        self._set_ui_state()
        assert self.ball.scale_x > 0.6
        assert self._power_from_drag(0.35) > self._power_from_drag(0.10)
        assert self._power_from_drag(2.0) == 1.0

        self.drag_origin = Vec2(0, 0)
        self._set_drag_aim(Vec2(0.20, -0.50))
        assert self.aim_ground
        assert self.aim_y == 0.22 and BALL_START.z < self.aim_z < GOAL_Z
        self.aim_x = 0.0
        self.aim_y = 1.22
        self.aim_z = GOAL_Z - 0.08
        self.aim_ground = False
        self.aim_marker.position = self._target_position()

        # Simulate the real mouse down, move, live-preview, and release sequence.
        original_mouse_position = self._as_vec2(mouse.position)
        original_hovered_entity = mouse.hovered_entity
        mouse.hovered_entity = None
        mouse.position = Vec2(-0.02, -0.18)
        self.input("left mouse down")
        assert self.dragging and self.drag_mode == "aim"
        drag_start = self._as_vec2(mouse.position)
        mouse.position = drag_start + Vec2(0.22, 0.15)
        self.update()
        assert self.aim_x > 0 and self.aim_y > 1.22
        assert any(segment.enabled for segment in self.shot_path_segments)
        self.input("left mouse up")
        assert self.shot_active and self.velocity.x > 0 and self.velocity.y > 0
        assert self.status_text.color.rgba32 == color.black.rgba32
        assert len(self.shot_path) == 33
        assert not any(segment.enabled for segment in self.shot_path_segments)
        assert not self.dragging and self.drag_mode is None
        self.shot_active = False
        self._set_shot_text_color(False)
        self.shots = 0
        self.power = 0.0
        self.ball.position = BALL_START
        self.keeper.reset()
        self.keeper.root.enabled = True
        self.wall.root.enabled = False
        self.dragging = False
        self.drag_mode = None
        mouse.position = original_mouse_position
        mouse.hovered_entity = original_hovered_entity
        self.aim_x = 0.0
        self.aim_y = 1.22
        self.aim_marker.position = self._target_position()
        self._set_ui_state()
        old_y = self.aim_y
        self.app.input("w", is_raw=True)
        self.app.input("up arrow", is_raw=True)
        assert self.aim_y == old_y and self.aim_marker.enabled
        self.aim_x = 0
        self.app.input("left arrow", is_raw=True)
        assert self.aim_x == 0
        self.app.input("shift", is_raw=True)
        self.app.input("left arrow", is_raw=True)
        self.app.input("shift up", is_raw=True)
        assert self.aim_x == 0
        self.aim_x = 0
        original_aim_x = self.aim_x
        self.app.input("c", is_raw=True)
        assert self.followthrough_mode and self.followthrough_arrow.enabled
        self.app.input("d", is_raw=True)
        assert self.followthrough_angle > 0 and self.aim_x == original_aim_x
        old_curve_strength = self.followthrough_strength
        self.app.input("w", is_raw=True)
        assert self.followthrough_strength > old_curve_strength
        self.app.input("c", is_raw=True)
        assert not self.followthrough_mode and not self.followthrough_arrow.enabled
        self.app.input("space", is_raw=True)
        assert self.charging
        self.app.input("space up", is_raw=True)
        assert self.shot_active and self.ball.z == BALL_START.z
        assert self.curve_acceleration > 0
        assert not self.keeper.root.enabled and not self.wall.root.enabled
        self.shoot()
        assert self.keeper.root.enabled and not self.wall.root.enabled
        self.shots = 3
        self.shoot()
        assert self.wall.root.enabled
        assert self.wall.blocks(-1.5, 1.0) and not self.wall.blocks(0, 3.0)
        self.shot_active = False
        self.ball_returning = True
        self.return_start = Vec3(1, 1, GOAL_Z)
        self.return_time = 0.7
        self.aim_marker.enabled = False
        self._set_ui_state()
        assert not self.aim_marker.enabled
        self.update()
        assert not self.ball_returning and self.aim_marker.enabled
        self._smoke_test_shot_results_and_collisions()
        print("TOP BINS 3D core initialized successfully.")

    def _load_save(self):
        defaults = {
            "best_score": 0,
            "goals": 0,
            "misses": 0,
            "saves": 0,
            "games": 0,
            "xp": 0,
            "coins": 0,
            "level": 1,
            "shots": 0,
            "top_corner_goals": 0,
            "target_hits": 0,
            "unlocked": ["Classic Ball"],
        }
        try:
            data = json.loads(self.save_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Save file root must be a JSON object.")
            loaded = {}
            for key, default in defaults.items():
                if key == "unlocked":
                    value = data.get(key, default)
                    loaded[key] = value if isinstance(value, list) else default
                else:
                    loaded[key] = max(0, int(data.get(key, default)))
            loaded["level"] = max(1, loaded["level"])
            return loaded
        except FileNotFoundError:
            return defaults
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as error:
            print(f"Could not load TOP BINS statistics: {error}")
            self.save_error = str(error)
            return defaults

    def _save_progress(self):
        try:
            self.save_path.write_text(json.dumps(self.save_data, indent=2), encoding="utf-8")
        except OSError as error:
            self.save_error = str(error)
            print(f"Could not save TOP BINS statistics: {error}")
            self.status_text.text = "SAVE FAILED  •  CHECK FOLDER PERMISSIONS"

    def _with_ui_sound(self, callback):
        def wrapped(*args, **kwargs):
            self.audio.play("ui_click.wav", volume=0.45, cooldown=0.08)
            return callback(*args, **kwargs)
        return wrapped

    def _button(self, parent, label, position, callback, scale=(0.32, 0.075)):
        button = Button(
            parent=parent,
            text=label,
            position=position,
            scale=scale,
            color=color.rgb32(28, 48, 71),
            highlight_color=color.rgb32(43, 83, 112),
            pressed_color=color.rgb32(35, 122, 103),
            text_color=color.rgb32(243, 247, 252),
            text_size=0.72,
            on_click=self._with_ui_sound(callback),
        )
        self.buttons.append(button)
        return button

    def _build_ui(self):
        self.buttons = []
        self.menu_root = Entity(parent=camera.ui)
        Entity(
            parent=self.menu_root,
            model="quad",
            scale=(2, 2),
            color=color.rgba32(6, 14, 27, 165),
        )
        Text(
            parent=self.menu_root,
            text="TOP BINS",
            origin=(0, 0),
            position=(0, 0.32),
            scale=3.2,
            color=color.rgb32(247, 249, 252),
        )
        Text(
            parent=self.menu_root,
            text="THE ULTIMATE PENALTY SHOOTOUT",
            origin=(0, 0),
            position=(0, 0.22),
            scale=0.82,
            color=color.rgb32(113, 227, 183),
        )
        self._button(self.menu_root, "PLAY", (0, 0.06), self._open_mode, (0.36, 0.09))
        self._button(self.menu_root, "SETTINGS", (0, -0.07), self._open_settings)
        self._button(self.menu_root, "CAREER", (0, -0.15), self._open_career)
        self.menu_stats_text = Text(
            parent=self.menu_root,
            text=self._stats_summary(),
            origin=(0, 0),
            position=(0, -0.23),
            scale=0.74,
            color=color.rgb32(201, 214, 230),
        )

        self.mode_root = Entity(parent=camera.ui, enabled=False)
        Entity(
            parent=self.mode_root,
            model="quad",
            scale=(2, 2),
            color=color.rgba32(6, 14, 27, 205),
        )
        Text(
            parent=self.mode_root,
            text="SELECT YOUR SHOOTOUT",
            origin=(0, 0),
            position=(0, 0.34),
            scale=1.8,
            color=color.white,
        )
        self.mode_buttons = {}
        for x, y, mode_name in (
            (-0.43, 0.19, "Practice"),
            (0, 0.19, "Challenge"),
            (0.43, 0.19, "Time Attack"),
            (0, 0.09, "Target Practice"),
        ):
            self.mode_buttons[mode_name] = self._button(
                self.mode_root,
                mode_name.upper(),
                (x, y),
                lambda mode=mode_name: self._select_mode(mode),
                (0.34, 0.085),
            )
        Text(
            parent=self.mode_root,
            text="DIFFICULTY",
            origin=(0, 0),
            position=(0, 0.04),
            scale=0.82,
            color=color.rgb32(181, 198, 218),
        )
        self.difficulty_buttons = {}
        for x, level in zip((-0.39, -0.13, 0.13, 0.39), ("Easy", "Normal", "Hard", "Pro")):
            self.difficulty_buttons[level] = self._button(
                self.mode_root,
                level.upper(),
                (x, -0.04),
                lambda choice=level: self._select_difficulty(choice),
                (0.22, 0.07),
            )
        self._button(self.mode_root, "KICK OFF", (0, -0.18), self._start_game, (0.34, 0.085))
        self._button(self.mode_root, "BACK", (0, -0.31), self._show_menu, (0.25, 0.065))

        self.settings_root = Entity(parent=camera.ui, enabled=False)
        Entity(
            parent=self.settings_root,
            model="quad",
            scale=(2, 2),
            color=color.rgba32(6, 14, 27, 205),
        )
        Text(
            parent=self.settings_root,
            text="SETTINGS",
            origin=(0, 0),
            position=(0, 0.27),
            scale=2.2,
            color=color.white,
        )
        Text(
            parent=self.settings_root,
            text="AIM SENSITIVITY",
            origin=(0, 0),
            position=(0, 0.08),
            scale=0.9,
            color=color.rgb32(192, 208, 226),
        )
        self.sensitivity_label = Text(
            parent=self.settings_root,
            text="1.0x",
            origin=(0, 0),
            position=(0, -0.01),
            scale=1.0,
            color=color.rgb32(113, 227, 183),
        )
        self._button(self.settings_root, "−", (-0.15, -0.01), self._adjust_sensitivity(-1), (0.1, 0.065))
        self._button(self.settings_root, "+", (0.15, -0.01), self._adjust_sensitivity(1), (0.1, 0.065))
        Text(
            parent=self.settings_root,
            text="MASTER VOLUME",
            origin=(0, 0),
            position=(0, -0.18),
            scale=0.72,
            color=color.rgb32(192, 208, 226),
        )
        self.volume_label = Text(
            parent=self.settings_root,
            text="75%",
            origin=(0, 0),
            position=(0, -0.205),
            scale=0.88,
            color=color.rgb32(113, 227, 183),
        )
        self._button(self.settings_root, "−", (-0.15, -0.205),
                     lambda: self._adjust_volume(-0.1), (0.1, 0.055))
        self._button(self.settings_root, "+", (0.15, -0.205),
                     lambda: self._adjust_volume(0.1), (0.1, 0.055))
        self.fullscreen_button = self._button(
            self.settings_root,
            "FULLSCREEN: OFF",
            (0, -0.14),
            self._toggle_fullscreen,
            (0.38, 0.075),
        )
        Text(
            parent=self.settings_root,
            text="WEATHER",
            origin=(0, 0),
            position=(0, 0.20),
            scale=0.72,
            color=color.rgb32(192, 208, 226),
        )
        self.weather_buttons = {}
        for x, weather_name in zip((-0.39, -0.13, 0.13, 0.39), ("Sunny", "Rainy", "Snowy", "Windy")):
            self.weather_buttons[weather_name] = self._button(
                self.settings_root,
                weather_name.upper(),
                (x, 0.14),
                lambda weather=weather_name: self._select_weather(weather),
                (0.22, 0.06),
            )
        self._button(self.settings_root, "BACK", (0, -0.27), self._show_menu, (0.25, 0.065))

        self.career_root = Entity(parent=camera.ui, enabled=False)
        Entity(parent=self.career_root, model="quad", scale=(2, 2), color=color.rgba32(6, 14, 27, 205))
        Text(parent=self.career_root, text="CAREER", origin=(0, 0), position=(0, 0.28), scale=2.2)
        self.career_summary_text = Text(
            parent=self.career_root,
            text="",
            origin=(0, 0),
            position=(0, 0.08),
            scale=0.82,
            color=color.rgb32(185, 212, 232),
        )
        self._button(self.career_root, "BACK", (0, -0.25), self._show_menu, (0.25, 0.065))

        self.pause_root = Entity(parent=camera.ui, enabled=False)
        Entity(parent=self.pause_root, model="quad", scale=(2, 2), color=color.rgba32(5, 12, 24, 205))
        Text(parent=self.pause_root, text="PAUSED", origin=(0, 0), position=(0, 0.23), scale=2.4)
        self._button(self.pause_root, "RESUME", (0, 0.06), self._resume)
        self._button(self.pause_root, "RESTART", (0, -0.06), self._start_game)
        self._button(self.pause_root, "MAIN MENU", (0, -0.18), self._show_menu)

        self.gameover_root = Entity(parent=camera.ui, enabled=False)
        Entity(parent=self.gameover_root, model="quad", scale=(2, 2), color=color.rgba32(5, 12, 24, 205))
        self.gameover_title = Text(
            parent=self.gameover_root,
            text="SHOOTOUT COMPLETE",
            origin=(0, 0),
            position=(0, 0.23),
            scale=1.9,
        )
        self.gameover_summary = Text(
            parent=self.gameover_root,
            text="",
            origin=(0, 0),
            position=(0, 0.08),
            scale=1.0,
            color=color.rgb32(185, 212, 232),
        )
        self._button(self.gameover_root, "PLAY AGAIN", (0, -0.08), self._start_game)
        self._button(self.gameover_root, "MAIN MENU", (0, -0.20), self._show_menu)

        self.hud_root = Entity(parent=camera.ui, enabled=False)
        self.score_text.parent = self.hud_root
        self.power_text.parent = self.hud_root
        self.power_bg.parent = self.hud_root
        self.power_fill.parent = self.hud_root
        self.status_text.parent = self.hud_root
        self.followthrough_text = Text(
            parent=self.hud_root,
            text="CURVE +0%",
            position=(0.35, -0.37),
            scale=0.68,
            color=color.rgb32(165, 181, 198),
        )
        self.score_text.position = (-0.86, 0.45)
        self.status_text.position = (0, -0.34)
        self.mode_text = Text(parent=self.hud_root, text="", position=(-0.86, 0.39), scale=0.75)
        self.aim_help = Text(
            parent=self.hud_root,
            text="DRAG FROM THE BALL TO AIM AND RELEASE TO SHOOT • C CURVE MODE • A/D CURVE • W/S CURVE STRENGTH • SPACE CHARGE • ESC PAUSE",
            origin=(0, 0),
            position=(0, -0.46),
            scale=0.56,
            color=color.rgb32(196, 209, 224),
        )
        self._button(self.hud_root, "Ⅱ", (0.88, 0.45), self._pause, (0.075, 0.06))
        self.shot_text_colors = (
            (self.status_text, self.status_text.color),
            (self.score_text, self.score_text.color),
            (self.power_text, self.power_text.color),
            (self.mode_text, self.mode_text.color),
            (self.followthrough_text, self.followthrough_text.color),
            (self.aim_help, self.aim_help.color),
        )

    def _set_shot_text_color(self, shooting):
        for text_entity, default_color in self.shot_text_colors:
            text_entity.color = color.black if shooting else default_color

    def _stats_summary(self):
        stats = self.save_data
        return (
            f"BEST SCORE  {stats['best_score']}     "
            f"GOALS  {stats['goals']}     MISSES  {stats['misses']}     "
            f"SAVES  {stats['saves']}"
        )

    def _set_ui_state(self):
        self.menu_root.enabled = self.game_state == "menu"
        self.mode_root.enabled = self.game_state == "mode"
        self.settings_root.enabled = self.game_state == "settings"
        self.career_root.enabled = self.game_state == "career"
        self.pause_root.enabled = self.game_state == "paused"
        self.gameover_root.enabled = self.game_state == "gameover"
        self.hud_root.enabled = self.game_state == "playing"
        self.aim_marker.enabled = (
            self.game_state == "playing"
            and not self.shot_active
            and not self.ball_returning
        )

    def _show_menu(self):
        self.game_state = "menu"
        self.menu_stats_text.text = self._stats_summary()
        self._set_ui_state()

    def _open_mode(self):
        self.game_state = "mode"
        self._update_difficulty_buttons()
        self._update_mode_buttons()
        self._set_ui_state()

    def _open_settings(self):
        self.game_state = "settings"
        self._update_settings()
        self._set_ui_state()

    def _open_career(self):
        self.game_state = "career"
        stats = self.save_data
        total_shots = stats["shots"]
        accuracy = (100 * stats["goals"] / total_shots) if total_shots else 0
        level = stats["level"]
        xp_next = level * 500
        unlocked = ", ".join(stats["unlocked"]) if stats["unlocked"] else "Classic Ball"
        self.career_summary_text.text = (
            f"LEVEL {level}     XP {stats['xp']}/{xp_next}     COINS {stats['coins']}\n"
            f"GOALS {stats['goals']}     SHOTS {total_shots}     ACCURACY {accuracy:.1f}%\n"
            f"TOP-CORNER GOALS {stats['top_corner_goals']}     TARGET HITS {stats['target_hits']}\n"
            f"UNLOCKED: {unlocked}"
        )
        self._set_ui_state()

    def _select_weather(self, weather_name):
        self.weather = weather_name
        for name, button in getattr(self, "weather_buttons", {}).items():
            button.color = color.rgb32(35, 122, 103) if name == weather_name else color.rgb32(28, 48, 71)
        self._apply_weather()

    def _select_mode(self, mode_name):
        self.selected_mode = mode_name
        self._update_mode_buttons()

    def _update_mode_buttons(self):
        for mode_name, button in self.mode_buttons.items():
            button.color = color.rgb32(35, 122, 103) if mode_name == self.selected_mode else color.rgb32(28, 48, 71)

    def _select_difficulty(self, level):
        self.difficulty = level
        self._update_difficulty_buttons()

    def _update_difficulty_buttons(self):
        for level, button in self.difficulty_buttons.items():
            button.color = color.rgb32(35, 122, 103) if level == self.difficulty else color.rgb32(28, 48, 71)

    def _adjust_sensitivity(self, direction):
        def adjust():
            self.aim_step = max(0.06, min(0.3, self.aim_step + direction * 0.03))
            self._update_settings()
        return adjust

    def _adjust_volume(self, direction):
        self.master_volume = max(0.0, min(1.0, self.master_volume + direction))
        self.audio.set_volume(self.master_volume)
        self._update_settings()

    def _apply_weather(self):
        for particle in getattr(self, "weather_particles", []):
            particle.enabled = False
        if self.weather in ("Rainy", "Snowy"):
            if not self.weather_particles:
                for _ in range(55):
                    particle = Entity(
                        model="sphere",
                        scale=(0.018, 0.12, 0.018) if self.weather == "Rainy" else 0.055,
                        color=color.rgba32(190, 220, 255, 180) if self.weather == "Rainy" else color.white,
                        enabled=True,
                    )
                    self.weather_particles.append(particle)
            for particle in self.weather_particles:
                particle.enabled = True
                particle.position = (
                    random.uniform(-18, 18),
                    random.uniform(1, 16),
                    random.uniform(-12, 28),
                )
        if self.weather == "Windy":
            self.wind_direction = random.choice((-1, 1))
            self.wind_strength = random.uniform(0.65, 1.25)
        else:
            self.wind_direction = 0
            self.wind_strength = 0.0

    def _update_weather(self):
        if self.weather not in ("Rainy", "Snowy"):
            return
        fall = -18.0 * time.dt if self.weather == "Rainy" else -3.2 * time.dt
        drift = 1.8 * time.dt if self.weather == "Rainy" else math.sin(python_time.monotonic()) * 0.8 * time.dt
        for particle in self.weather_particles:
            if not particle.enabled:
                continue
            particle.y += fall
            particle.x += drift
            if particle.y < 0:
                particle.position = (
                    random.uniform(-18, 18),
                    random.uniform(12, 16),
                    random.uniform(-12, 28),
                )

    def _update_settings(self):
        self.sensitivity_label.text = f"{self.aim_step / 0.15:.1f}x"
        self.volume_label.text = f"{round(self.master_volume * 100)}%"
        self.fullscreen_button.text = f"FULLSCREEN: {'ON' if self.fullscreen else 'OFF'}"

    def _toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        window.fullscreen = self.fullscreen
        self._update_settings()

    def _start_game(self):
        self.current_mode = self.selected_mode
        self.game_state = "playing"
        self.shots = 0
        self.misses_this_run = 0
        self.score = 0
        self.streak = 0
        self.target_score = 0
        self.target_hits = 0
        self.target_time_left = 45.0
        self.time_left = 60.0
        self.power = 0
        self.followthrough_mode = False
        self.followthrough_angle = 0.0
        self.followthrough_strength = 0.5
        self.aim_x = 0.0
        self.aim_y = 1.22
        self.aim_z = GOAL_Z - 0.08
        self.aim_ground = False
        self.charging = False
        self.shot_active = False
        self.shot_resolved = True
        self.pending_shot_result = None
        self.frame_contact = None
        self.top_corner_shot = False
        self.top_corner_keeper_save = None
        self.ball_returning = False
        self.dragging = False
        self.drag_mode = None
        self.ball.position = BALL_START
        self.physics_active = False
        self.result_text.enabled = False
        self.result_detail_text.enabled = False
        self.firework_schedule = []
        for particle in self.firework_particles:
            particle["entity"].enabled = False
        self.drag_path_points = []
        self.shot_path = []
        self._hide_shot_path()
        self._set_shot_text_color(False)

        self.keeper.reset()
        self.keeper.root.enabled = False
        self.wall.root.enabled = False
        if self.current_mode == "Target Practice":
            self._spawn_target()
        elif self.target_entity:
            self.target_entity.enabled = False
        self.save_data["games"] += 1
        self._save_progress()
        self.status_text.text = "PICK YOUR CORNER"
        self.aim_marker.enabled = True
        self._update_followthrough_arrow()
        self._update_hud()
        self._set_ui_state()

    def _spawn_target(self):
        corners = (
            Vec3(-2.65, 1.82, GOAL_Z - 0.05),
            Vec3(2.65, 1.82, GOAL_Z - 0.05),
            Vec3(0, 1.22, GOAL_Z - 0.05),
            Vec3(-2.65, 0.48, GOAL_Z - 0.05),
            Vec3(2.65, 0.48, GOAL_Z - 0.05),
        )
        self.target_moving = random.random() < 0.35
        self.target_position = random.choice(corners)
        if self.target_entity is None:
            self.target_entity = Entity(
                model="sphere",
                position=self.target_position,
                scale=0.34,
                color=color.rgb32(255, 211, 77),
                collider="sphere",
            )
            Entity(
                parent=self.target_entity,
                model="cube",
                scale=(0.06, 1.25, 0.06),
                color=color.rgb32(255, 255, 255),
            )
        else:
            self.target_entity.position = self.target_position
        self.target_entity.enabled = True
        self.target_time = 0.0

    def _update_target_practice(self):
        if self.current_mode != "Target Practice" or self.game_state != "playing":
            return
        self.target_time_left = max(0.0, self.target_time_left - time.dt)
        if self.target_time_left <= 0:
            self._finish_game()
            return
        if self.target_entity:
            if self.target_moving:
                self.target_time += time.dt
                self.target_entity.x = max(-2.65, min(2.65, self.target_position.x + math.sin(self.target_time * 2.2) * 1.1))
            self.target_entity.rotation_y += time.dt * 180

    def _target_hit_award(self, x, y):
        if self.current_mode != "Target Practice" or not self.target_entity or not self.target_entity.enabled:
            return 0
        distance = math.sqrt((x - self.target_entity.x) ** 2 + (y - self.target_entity.y) ** 2)
        if distance > 0.55:
            return 0
        is_upper = abs(self.target_entity.y - 1.82) < 0.35
        is_centre = abs(self.target_entity.x) < 0.7 and abs(self.target_entity.y - 1.22) < 0.35
        points = 500 if self.target_moving else 300 if is_upper else 150 if is_centre else 100
        self.target_hits += 1
        self.target_score += points
        self.save_data["target_hits"] += 1
        self.target_entity.enabled = False
        invoke(self._spawn_target, delay=0.65)
        return points

    def _pause(self):
        if self.game_state == "playing":
            self.game_state = "paused"
            self.charging = False
            self.dragging = False
            self.drag_mode = None
            self.aim_marker.enabled = False
            self.audio.play("pause.wav", volume=0.55)
            self._set_ui_state()

    def _resume(self):
        if self.game_state == "paused":
            self.game_state = "playing"
            self.audio.play("resume.wav", volume=0.55)
            self._set_ui_state()

    def _update_hud(self):
        if self.current_mode == "Challenge":
            progress = f"{max(0, 10 - self.shots)} LEFT"
        elif self.current_mode == "Time Attack":
            progress = f"{max(0, math.ceil(self.time_left))} SEC"
        elif self.current_mode == "Target Practice":
            progress = f"{max(0, math.ceil(self.target_time_left))} SEC"
        else:
            progress = "UNLIMITED"
        self.score_text.text = f"SCORE  {self.score}     {progress}"
        stage = "OPEN GOAL" if self.shots == 0 else "DEFENSIVE WALL" if self.shots >= 3 else "GOALKEEPER"
        strikes_left = max(0, 3 - self.misses_this_run)
        self.mode_text.text = (
            f"{self.current_mode.upper()}  •  {self.difficulty.upper()}  •  {stage}  •  "
            f"STRIKES {strikes_left}"
            + (f"  •  WIND {'RIGHT' if self.wind_direction > 0 else 'LEFT' if self.wind_direction < 0 else 'CALM'}"
               f" {self.wind_strength:.1f}" if self.weather == "Windy" else "")
        )

    def input(self, key):
        if key == "escape":
            if self.replay_active:
                self._skip_replay()
                return
            if self.game_state == "playing":
                self._pause()
            elif self.game_state == "paused":
                self._resume()
            elif self.game_state in ("mode", "settings", "career"):
                self._show_menu()
            return
        if key == "r" and self.replay_active:
            self._skip_replay()
            return
        if self.game_state != "playing":
            return
        if key == "left mouse down":
            if mouse.hovered_entity in self.buttons:
                return
            if self.ball_returning:
                return
            self.dragging = True
            self.drag_mode = "spin" if self.shot_active else "aim"
            self.drag_origin = self._as_vec2(mouse.position)
            self.drag_previous = self._as_vec2(mouse.position)
            self.drag_path_points = (
                [Vec2(self.drag_origin)] if self.drag_mode == "aim" else []
            )
            self._hide_shot_path()
            return
        if key == "left mouse up" and self.dragging:
            pointer_position = self._as_vec2(mouse.position)
            was_aiming = self.drag_mode == "aim"
            self.dragging = False
            self.drag_mode = None
            if was_aiming:
                self._finish_aim_drag(pointer_position)
            return
        if (
            key == "c"
            and not self.shot_active
            and not self.ball_returning
            and not self.charging
        ):
            self.followthrough_mode = not self.followthrough_mode
            self.status_text.text = (
                "CURVE MODE  •  A/D DIRECTION  •  W/S STRENGTH"
                if self.followthrough_mode
                else "DRAG FROM THE BALL TO AIM"
            )
            self._update_followthrough_arrow()
            return
        if self.followthrough_mode and not self.shot_active and not self.ball_returning:
            step_multiplier = 3 if held_keys["shift"] else 1
            curve_step = 10 * step_multiplier
            strength_step = 0.1 * step_multiplier
            if key in ("a", "left arrow"):
                self.followthrough_angle = max(-60, self.followthrough_angle - curve_step)
                self._update_followthrough_arrow()
                return
            elif key in ("d", "right arrow"):
                self.followthrough_angle = min(60, self.followthrough_angle + curve_step)
                self._update_followthrough_arrow()
                return
            elif key in ("w", "up arrow"):
                self.followthrough_strength = min(1.0, self.followthrough_strength + strength_step)
                self._update_followthrough_arrow()
                return
            elif key in ("s", "down arrow"):
                self.followthrough_strength = max(0.0, self.followthrough_strength - strength_step)
                self._update_followthrough_arrow()
                return
        if key == "space" and not self.shot_active and not self.ball_returning:
            self.charging = True
        elif key == "space up" and self.charging and not self.ball_returning:
            self.charging = False
            self.shoot()

    @staticmethod
    def _power_from_drag(distance):
        return max(0.18, min(1.0, 0.18 + distance * 1.35))

    @staticmethod
    def _as_vec2(position):
        return Vec2(position.x, position.y)

    def _finish_aim_drag(self, pointer_position):
        if self.shot_active or self.ball_returning:
            return
        pointer_position = self._as_vec2(pointer_position)
        self._append_drag_path_point(pointer_position)
        drag_distance = (pointer_position - self.drag_origin).length()
        self._set_drag_aim(pointer_position)
        if drag_distance < 0.025:
            self.power = 0.0
            return
        self.power = self._power_from_drag(drag_distance)
        self.shoot()

    def _append_drag_path_point(self, pointer):
        if not self.drag_path_points:
            self.drag_path_points.append(Vec2(pointer))
            return
        if (pointer - self.drag_path_points[-1]).length() >= 0.012:
            if len(self.drag_path_points) >= 96:
                self.drag_path_points = self.drag_path_points[::2]
            self.drag_path_points.append(Vec2(pointer))

    def _build_shot_path(self, duration, velocity, curve_acceleration):
        screen_points = self.drag_path_points
        if len(screen_points) < 2:
            screen_points = []
        screen_progress = []
        if screen_points:
            screen_distances = [0.0]
            for index in range(1, len(screen_points)):
                screen_distances.append(
                    screen_distances[-1]
                    + (screen_points[index] - screen_points[index - 1]).length()
                )
            total_distance = screen_distances[-1]
            if total_distance > 1e-5:
                screen_progress = [distance / total_distance for distance in screen_distances]
            else:
                screen_points = []

        path = []
        point_count = 32
        sensitivity = self.aim_step / 0.15
        screen_start = screen_points[0] if screen_points else Vec2(0, 0)
        screen_end = screen_points[-1] if screen_points else Vec2(0, 0)
        for index in range(point_count + 1):
            progress = index / point_count
            elapsed = progress * duration
            point = Vec3(
                BALL_START.x
                + velocity.x * elapsed
                + 0.5 * curve_acceleration * elapsed * elapsed
                + 0.5 * self.wind_direction * self.wind_strength * elapsed * elapsed,
                max(
                    0.22,
                    BALL_START.y
                    + velocity.y * elapsed
                    - 4.9 * elapsed * elapsed,
                ),
                BALL_START.z + velocity.z * elapsed,
            )
            if screen_points:
                screen_point = self._sample_screen_path(
                    progress, screen_points, screen_progress
                )
                straight_point = screen_start + (screen_end - screen_start) * progress
                point.x += (screen_point.x - straight_point.x) * 12.0 * sensitivity
                point.y += (screen_point.y - straight_point.y) * 7.0 * sensitivity
            path.append((progress, point))
        return path

    @staticmethod
    def _sample_screen_path(progress, points, point_progress):
        for index in range(1, len(points)):
            if progress <= point_progress[index]:
                span = point_progress[index] - point_progress[index - 1]
                amount = 0.0 if span <= 1e-8 else (
                    (progress - point_progress[index - 1]) / span
                )
                return points[index - 1] + (points[index] - points[index - 1]) * amount
        return Vec2(points[-1])

    def _sample_shot_path(self, progress):
        if not self.shot_path:
            return Vec3(BALL_START)
        progress = max(0.0, min(1.0, progress))
        for index in range(1, len(self.shot_path)):
            if progress <= self.shot_path[index][0]:
                start_progress, start = self.shot_path[index - 1]
                end_progress, end = self.shot_path[index]
                span = end_progress - start_progress
                amount = 0.0 if span <= 1e-8 else (
                    (progress - start_progress) / span
                )
                return start + (end - start) * amount
        return Vec3(self.shot_path[-1][1])

    def _shot_path_velocity(self, progress):
        if len(self.shot_path) < 2:
            return Vec3(self.velocity)
        progress = max(0.0, min(1.0, progress))
        for index in range(1, len(self.shot_path)):
            if progress <= self.shot_path[index][0] or index == len(self.shot_path) - 1:
                start_progress, start = self.shot_path[index - 1]
                end_progress, end = self.shot_path[index]
                elapsed = (end_progress - start_progress) * self.shot_duration
                if elapsed <= 1e-8:
                    return Vec3(self.velocity)
                return (end - start) / elapsed
        return Vec3(self.velocity)

    def _update_shot_path_preview(self):
        if not self.drag_path_points or self.drag_mode != "aim":
            self._hide_shot_path()
            return
        preview_power = max(0.45, self.power)
        duration, velocity, curve_acceleration = self._shot_trajectory(
            preview_power,
            self._target_position(),
            self._followthrough_amount(),
        )
        self.shot_path = self._build_shot_path(
            duration, velocity, curve_acceleration
        )
        for index, segment in enumerate(self.shot_path_segments):
            start_progress = index / len(self.shot_path_segments)
            end_progress = (index + 1) / len(self.shot_path_segments)
            start = self._sample_shot_path(start_progress)
            end = self._sample_shot_path(end_progress)
            direction = end - start
            length = direction.length()
            if length <= 1e-5:
                segment.enabled = False
                continue
            horizontal = math.sqrt(direction.x * direction.x + direction.z * direction.z)
            segment.position = (start + end) / 2
            segment.scale = (0.045, 0.045, length)
            segment.rotation = (
                -math.degrees(math.atan2(direction.y, horizontal)),
                math.degrees(math.atan2(direction.x, direction.z)),
                0,
            )
            segment.enabled = True

    def _hide_shot_path(self):
        for segment in self.shot_path_segments:
            segment.enabled = False

    def _set_drag_aim(self, pointer_position):
        drag = self._as_vec2(pointer_position) - self.drag_origin
        sensitivity = self.aim_step / 0.15
        self.aim_ground = drag.y < -0.12
        if self.aim_ground:
            self.aim_x = max(-20.0, min(20.0, drag.x * 12.0 * sensitivity))
            self.aim_y = 0.22
            self.aim_z = max(
                BALL_START.z + 1.0,
                min(GOAL_Z - 0.8, BALL_START.z + 3.0 - drag.y * 16.0),
            )
            self.status_text.text = "GROUND AIM  •  DRAG UP TO AIM AT THE NET"
        else:
            self.aim_x = max(
                -GOAL_WIDTH / 2 + BALL_RADIUS + GOAL_POST_RADIUS + 0.10,
                min(
                    GOAL_WIDTH / 2 - BALL_RADIUS - GOAL_POST_RADIUS - 0.10,
                    drag.x * 12.0 * sensitivity,
                ),
            )
            self.aim_y = max(
                BALL_RADIUS + 0.04,
                min(
                    GOAL_HEIGHT - BALL_RADIUS - GOAL_POST_RADIUS - 0.04,
                    1.22 + drag.y * 7.0 * sensitivity,
                ),
            )
            self.aim_z = GOAL_Z - 0.08
            self.status_text.text = "NET AIM  •  DRAG DOWN TO TARGET THE PITCH"
        self.aim_marker.position = self._target_position()

    def _followthrough_amount(self):
        return math.sin(math.radians(self.followthrough_angle)) * self.followthrough_strength

    def _update_followthrough_arrow(self):
        self.followthrough_arrow.rotation_y = self.followthrough_angle
        self.followthrough_arrow.scale_z = 0.65 + 0.75 * self.followthrough_strength
        self.followthrough_arrow.enabled = (
            self.game_state == "playing"
            and self.followthrough_mode
            and not self.shot_active
            and not self.ball_returning
        )
        self.followthrough_text.text = f"CURVE {self._followthrough_amount():+.0%}"
        self.followthrough_text.color = (
            color.rgb32(255, 215, 83)
            if self.followthrough_mode
            else color.rgb32(165, 181, 198)
        )

    def update(self):
        self._update_followthrough_arrow()
        self._update_net_reaction()
        self._update_result_effects()
        self._update_fireworks()
        self._update_weather()
        self._update_target_practice()
        self._update_replay()
        self.character_time += time.dt
        self.keeper.update_idle(self.character_time)
        self.kicker.update_idle(self.character_time)
        for defender in self.wall.players:
            defender.update_idle(self.character_time)
        if self.game_state == "playing" and self.current_mode == "Time Attack":
            self.time_left = max(0.0, self.time_left - time.dt)
            if self.time_left <= 0 and not self.shot_active:
                self._finish_game()
        if self.game_state == "playing" and self.charging:
            self.power = min(1.0, self.power + time.dt * 0.58)
        if self.dragging and self.game_state == "playing":
            pointer = self._as_vec2(mouse.position)
            delta = pointer - self.drag_previous
            if self.drag_mode == "aim":
                self._append_drag_path_point(pointer)
                self._set_drag_aim(pointer)
                distance = (pointer - self.drag_origin).length()
                self.power = self._power_from_drag(distance)
                self._update_shot_path_preview()
            elif self.drag_mode == "spin" and self.shot_active:
                self.spin_velocity = max(-2.2, min(2.2, self.spin_velocity + delta.x * 12.0))
            self.drag_previous = pointer
        self.power_fill.scale_x = max(0.002, self.power * 0.25)
        if self.game_state == "playing":
            self._update_hud()
        if self.ball_returning and self.game_state != "paused":
            self.return_time += time.dt
            amount = min(1.0, self.return_time / 0.7)
            eased = amount * amount * (3 - 2 * amount)
            self.ball.position = self.return_start + (BALL_START - self.return_start) * eased
            if amount >= 1:
                self.ball.position = BALL_START
                self.ball_returning = False
                self.aim_marker.position = self._target_position()
                self.aim_marker.enabled = self.game_state == "playing"
        if self.charging:
            self.aim_marker.enabled = False
        if self.shot_active and self.game_state == "playing":
            self._update_ball()
        self._update_ball_shadow()
        self._update_camera()

    def _camera_targets(self):
        tracking = self.shot_active or self.ball_returning or self.replay_active
        if tracking:
            desired_position = Vec3(
                self.camera_home.x * 0.55 + self.ball.x * 0.45,
                self.camera_home.y
                + max(-0.1, min(0.7, (self.ball.y - 1.2) * 0.12)),
                self.ball.z - 7.5,
            )
            focus = Vec3(
                self.ball.x * 0.2,
                1.35 + max(-0.3, min(0.7, (self.ball.y - 1.2) * 0.12)),
                max(GOAL_Z - 2.0, self.ball.z + 4.0),
            )
        else:
            desired_position = self.camera_home
            focus = Vec3(0, 1.35, GOAL_Z - 2.0)
        return desired_position, focus

    def _update_camera(self):
        desired_position, focus = self._camera_targets()
        blend = 1.0 - math.exp(-4.5 * time.dt)
        camera.position += (desired_position - camera.position) * blend
        self.camera_focus += (focus - self.camera_focus) * blend
        camera.look_at(self.camera_focus)

    def _update_ball_shadow(self):
        height = max(0.0, self.ball.y)
        self.ball_shadow.position = (self.ball.x, 0.025, self.ball.z)
        self.ball_shadow.scale = (0.72 + height * 0.10, 0.01, 0.54 + height * 0.06)

    def _start_replay(self, spectacular):
        if not spectacular or len(self.replay_frames) < 2:
            return
        self.replay_active = True
        self.replay_index = 0
        self.replay_timer = 0.0
        self.ball_returning = False
        self.status_text.text = "SLOW-MOTION REPLAY  •  PRESS R TO SKIP"

    def _skip_replay(self):
        if not self.replay_active:
            return
        self.replay_active = False
        self.replay_index = 0
        self.ball_returning = True
        self.return_time = 0
        self.return_start = Vec3(self.ball.position)

    def _update_replay(self):
        if not self.replay_active:
            return
        self.replay_timer += time.dt
        target_index = min(
            len(self.replay_frames) - 1,
            int(self.replay_timer / 0.06),
        )
        if target_index != self.replay_index:
            self.replay_index = target_index
            _, position, rotation = self.replay_frames[target_index]
            self.ball.position = position
            self.ball.rotation = rotation
        if target_index >= len(self.replay_frames) - 1:
            self._skip_replay()

    @staticmethod
    def _shot_trajectory(power, target, followthrough):
        duration = 1.30 - power * 0.50
        displacement = target - BALL_START
        gravity = 9.8
        velocity = Vec3(
            displacement.x / duration,
            (displacement.y + 0.5 * gravity * duration**2) / duration,
            displacement.z / duration,
        )
        curve_acceleration = max(-0.48, min(0.48, followthrough * 0.48))
        return duration, velocity, curve_acceleration

    def shoot(self):
        self.power = max(0.12, min(1.0, self.power))
        self.replay_frames = []
        self.save_data["shots"] += 1
        self.dragging = False
        self.drag_mode = None
        self.shot_active = True
        self.shot_resolved = False
        self.pending_shot_result = None
        self.frame_contact = None
        self.top_corner_shot = False
        self.top_corner_keeper_save = None
        self.shot_elapsed_after_target = 0.0
        self.shot_time = 0
        self.physics_active = False
        self.ball_velocity = Vec3(0, 0, 0)
        self.collision_cooldown = {}
        self.result_text.enabled = False
        self.result_detail_text.enabled = False
        self.shots += 1
        self.kicker.kick()
        self.audio.play(
            "kick.wav" if self.power >= 0.68 else "kick_soft.wav",
            volume=0.55 + 0.45 * self.power,
            cooldown=0.08,
        )
        self.aim_marker.enabled = False
        self.keeper.reset()
        self.keeper.root.enabled = self.shots >= 2
        self.wall.root.enabled = self.shots >= 4
        self.spin_velocity = 0.0
        self.spin_offset = 0.0
        target = self._target_position()
        (
            self.shot_duration,
            self.velocity,
            self.curve_acceleration,
        ) = self._shot_trajectory(
            self.power,
            target,
            self._followthrough_amount(),
        )
        self.shot_path = self._build_shot_path(
            self.shot_duration, self.velocity, self.curve_acceleration
        )
        self._hide_shot_path()
        self.drag_path_points = []
        impact_time = self.shot_duration
        impact_x = (
            BALL_START.x
            + self.velocity.x * impact_time
            + 0.5 * self.curve_acceleration * impact_time**2
        )
        impact_y = max(
            BALL_START.y,
            BALL_START.y
            + self.velocity.y * impact_time
            - 4.9 * impact_time**2,
        )
        dive_target_x, dive_target_y = self._keeper_dive_target(
            target, impact_x, impact_y
        )
        self.keeper.dive(dive_target_x, dive_target_y)
        if self.keeper.root.enabled:
            self.audio.play("dive.wav", volume=0.48, cooldown=0.12)
            invoke(
                lambda: self.audio.play("landing.wav", volume=0.42, cooldown=0.12),
                delay=0.38,
            )
        self.ball.position = BALL_START
        self.status_text.text = f"SHOT TAKEN  •  {self.difficulty.upper()} KEEPER"
        self._set_shot_text_color(True)

    def _update_ball(self):
        remaining = max(0.0, time.dt)
        while remaining > 0 and self.shot_active:
            dt = min(remaining, 0.02)
            remaining -= dt
            previous_position = Vec3(self.ball.position)
            self.shot_time += dt
            self.spin_offset += self.spin_velocity * dt
            self.spin_velocity *= max(0.0, 1.0 - dt * 1.5)
            if not self.physics_active:
                if self.shot_time <= self.shot_duration:
                    position = self._sample_shot_path(
                        self.shot_time / max(self.shot_duration, 1e-6)
                    )
                else:
                    extra_time = self.shot_time - self.shot_duration
                    tangent = self._shot_path_velocity(1.0)
                    position = (
                        Vec3(self.shot_path[-1][1])
                        + tangent * extra_time
                        + Vec3(
                            0.5 * self.wind_direction * self.wind_strength * extra_time**2,
                            -4.9 * extra_time**2,
                            0,
                        )
                    )
                position.x += self.spin_offset
                position.y = max(0.22, position.y)
                self.ball.position = position
            else:
                self.ball_velocity.y -= 9.8 * dt
                self.ball_velocity.x -= self.ball_velocity.x * dt * 0.12
                self.ball_velocity.z -= self.ball_velocity.z * dt * 0.035
                self.ball_velocity.x += self.wind_direction * self.wind_strength * dt
                self.ball.position += self.ball_velocity * dt

            if len(self.replay_frames) == 0 or self.shot_time - self.replay_frames[-1][0] >= 0.035:
                self.replay_frames.append((self.shot_time, Vec3(self.ball.position), Vec3(self.ball.rotation)))
            self._check_ball_collisions(previous_position)
            if self.shot_active:
                self._check_goal_line_crossing(previous_position, Vec3(self.ball.position))
            if self.shot_time >= self.shot_duration:
                self.shot_elapsed_after_target = self.shot_time - self.shot_duration
            if self.shot_elapsed_after_target >= 1.05 and self.shot_active:
                self._resolve_shot()
                break
        self.ball.rotation_x += time.dt * 640
        self.ball.rotation_z += time.dt * 220

    def _activate_ball_physics(self):
        if not self.physics_active:
            if self.shot_path:
                progress = min(1.0, self.shot_time / max(self.shot_duration, 1e-6))
                self.ball_velocity = self._shot_path_velocity(progress)
                self.ball_velocity.x += (
                    self.spin_velocity
                    + self.wind_direction * self.wind_strength * self.shot_time
                )
                if self.shot_time > self.shot_duration:
                    self.ball_velocity.y -= 9.8 * (
                        self.shot_time - self.shot_duration
                    )
            else:
                t = self.shot_time
                vx = self.velocity.x + self.curve_acceleration * t + self.spin_velocity
                vy = self.velocity.y - 9.8 * t
                vz = self.velocity.z
                self.ball_velocity = Vec3(vx, vy, vz)
            self.physics_active = True

    def _collision_allowed(self, key, seconds=0.18):
        now = python_time.monotonic()
        if now - self.collision_cooldown.get(key, -10.0) < seconds:
            return False
        self.collision_cooldown[key] = now
        return True

    def _show_impact(self, position, color_value=None):
        impact = self.impact_particles[self.impact_particle_index]
        self.impact_particle_index = (self.impact_particle_index + 1) % len(self.impact_particles)
        impact.position = position
        impact.scale = 0.10
        impact.color = color_value or color.rgb32(255, 224, 120)
        impact.enabled = True
        impact.animate_scale(0.38, duration=0.12, curve=curve.out_quad)
        invoke(impact.disable, delay=0.13)

    def _rebound_from_normal(self, normal, restitution, impact_position):
        normal = Vec3(normal)
        if normal.length() < 0.001:
            normal = Vec3(0, 0, -1)
        else:
            normal.normalize()
        dot = self.ball_velocity.dot(normal)
        if dot < 0:
            self.ball_velocity = self.ball_velocity - 2 * dot * normal
        else:
            self.ball_velocity += normal * max(0.0, 0.75 - dot)
        self.ball_velocity *= restitution
        self.ball.position += normal * 0.06
        self._show_impact(impact_position)

    @staticmethod
    def _swept_ellipsoid_contact(start, end, center, radii):
        expanded = Vec3(
            radii[0] + BALL_RADIUS,
            radii[1] + BALL_RADIUS,
            radii[2] + BALL_RADIUS,
        )
        move = end - start
        scaled_start = Vec3(
            (start.x - center.x) / expanded.x,
            (start.y - center.y) / expanded.y,
            (start.z - center.z) / expanded.z,
        )
        scaled_move = Vec3(
            move.x / expanded.x,
            move.y / expanded.y,
            move.z / expanded.z,
        )
        a = scaled_move.dot(scaled_move)
        c = scaled_start.dot(scaled_start) - 1.0
        if c <= 0:
            amount = 0.0
        elif a < 1e-8:
            return None
        else:
            b = 2.0 * scaled_start.dot(scaled_move)
            discriminant = b * b - 4.0 * a * c
            if discriminant < 0:
                return None
            amount = (-b - math.sqrt(discriminant)) / (2.0 * a)
            if not 0 <= amount <= 1:
                return None
        surface = scaled_start + scaled_move * amount
        normal = Vec3(
            surface.x / expanded.x,
            surface.y / expanded.y,
            surface.z / expanded.z,
        )
        if normal.length() < 1e-5:
            normal = Vec3(-move)
        if normal.length() < 1e-5:
            normal = Vec3(0, 0, -1)
        normal.normalize()
        return amount, normal

    @staticmethod
    def _swept_capsule_contact(start, end, axis_start, axis_end, radius):
        move = end - start
        axis = axis_end - axis_start
        move_length_sq = move.dot(move)
        axis_length_sq = axis.dot(axis)
        amount = 0.0
        axis_amount = 0.0
        for _ in range(6):
            point_on_move = start + move * amount
            if axis_length_sq > 1e-8:
                axis_amount = max(
                    0.0,
                    min(1.0, (point_on_move - axis_start).dot(axis) / axis_length_sq),
                )
            point_on_axis = axis_start + axis * axis_amount
            if move_length_sq > 1e-8:
                amount = max(
                    0.0,
                    min(1.0, (point_on_axis - start).dot(move) / move_length_sq),
                )
        point_on_move = start + move * amount
        point_on_axis = axis_start + axis * axis_amount
        normal = point_on_move - point_on_axis
        if normal.length() > radius:
            return None
        if normal.length() < 1e-5:
            normal = Vec3(-move)
        if normal.length() < 1e-5:
            normal = Vec3(0, 0, -1)
        normal.normalize()
        return amount, normal

    def _shake_net(self, hit_x, hit_y, strength):
        self.net_reaction_time = 0.0
        self.net_reaction_strength = max(0.18, min(1.0, strength))
        self.net_reaction_hit = Vec3(hit_x, hit_y, GOAL_Z + 2.1)
        for net in getattr(self.stadium, "net_entities", []):
            if not hasattr(net, "_net_origin"):
                net._net_origin = Vec3(net.position)
        self.audio.play("net.wav", volume=0.55 + 0.45 * strength, cooldown=0.10)

    def _update_net_reaction(self):
        if self.net_reaction_strength <= 0:
            return
        self.net_reaction_time += time.dt
        elapsed = self.net_reaction_time
        strength = self.net_reaction_strength
        decay = math.exp(-elapsed * 1.8)
        wobble = math.sin(elapsed * 22.0) * decay
        for net in getattr(self.stadium, "net_entities", []):
            origin = getattr(net, "_net_origin", Vec3(net.position))
            dx = origin.x - self.net_reaction_hit.x
            dy = origin.y - self.net_reaction_hit.y
            distance = math.sqrt(dx * dx + dy * dy)
            influence = math.exp(-(dx * dx / 6.0 + dy * dy / 3.0))
            phase = origin.x * 1.4 + origin.y * 2.2 - distance * 1.8
            net.position = origin + Vec3(
                math.sin(elapsed * 22.0 + phase) * strength * influence * 0.72,
                math.sin(elapsed * 18.0 + phase * 0.8) * strength * influence * 0.48,
                (abs(wobble) * 0.85 + decay * 0.35)
                * strength * influence * 1.1,
            )
        if elapsed > 2.5:
            self.net_reaction_strength = 0.0
            for net in getattr(self.stadium, "net_entities", []):
                origin = getattr(net, "_net_origin", Vec3(net.position))
                net.position = origin

    def _player_hit(self, start, end, components):
        earliest = None
        for part, center, radii in components:
            contact = self._swept_ellipsoid_contact(start, end, center, radii)
            if contact and (earliest is None or contact[0] < earliest[0]):
                earliest = (contact[0], contact[1], part)
        return earliest

    def _check_ball_collisions(self, previous_position):
        position = Vec3(self.ball.position)
        movement = position - previous_position

        frame_contacts = []
        for post_x in (-GOAL_WIDTH / 2, GOAL_WIDTH / 2):
            contact = self._swept_capsule_contact(
                previous_position,
                position,
                Vec3(post_x, 0, GOAL_Z),
                Vec3(post_x, GOAL_HEIGHT, GOAL_Z),
                BALL_RADIUS + GOAL_POST_RADIUS,
            )
            if contact:
                frame_contacts.append((contact[0], contact[1], "POST", post_x))
        bar_contact = self._swept_capsule_contact(
            previous_position,
            position,
            Vec3(-GOAL_WIDTH / 2, GOAL_HEIGHT, GOAL_Z),
            Vec3(GOAL_WIDTH / 2, GOAL_HEIGHT, GOAL_Z),
            BALL_RADIUS + GOAL_POST_RADIUS,
        )
        if bar_contact:
            frame_contacts.append((bar_contact[0], bar_contact[1], "CROSSBAR", 0))
        if frame_contacts:
            amount, normal, frame_kind, frame_x = min(frame_contacts, key=lambda hit: hit[0])
            collision_key = f"frame_{frame_kind}_{frame_x}"
            if self._collision_allowed(collision_key, 0.16):
                contact_position = previous_position + movement * amount
                self._activate_ball_physics()
                self.ball.position = contact_position + normal * 0.04
                self._rebound_from_normal(normal, 0.72, contact_position)
                self.frame_contact = frame_kind
                sound = "post.wav" if frame_kind == "POST" else "crossbar.wav"
                self.audio.play(sound, volume=0.82, cooldown=0.12)
                return

        if self.wall.root.enabled:
            for index, defender in enumerate(self.wall.players):
                root = defender.root
                world_position = root.world_position
                x = world_position.x
                z = world_position.z
                y_offset = world_position.y + defender.visual.y
                components = (
                    ("body", Vec3(x, y_offset + 1.22, z), (0.32, 0.42, 0.24)),
                    ("head", Vec3(x, y_offset + 1.82, z), (0.17, 0.20, 0.17)),
                    ("arm", Vec3(x - 0.48, y_offset + 1.32, z), (0.20, 0.16, 0.17)),
                    ("arm", Vec3(x + 0.48, y_offset + 1.32, z), (0.20, 0.16, 0.17)),
                    ("leg", Vec3(x - 0.20, y_offset + 0.40, z), (0.15, 0.36, 0.16)),
                    ("leg", Vec3(x + 0.20, y_offset + 0.40, z), (0.15, 0.36, 0.16)),
                )
                contact = self._player_hit(previous_position, position, components)
                key = f"wall_{index}"
                if contact and self._collision_allowed(key, 0.16):
                    amount, normal, part = contact
                    contact_position = previous_position + movement * amount
                    self._activate_ball_physics()
                    self.ball.position = contact_position + normal * 0.04
                    self._rebound_from_normal(normal, 0.62 if part == "leg" else 0.58, contact_position)
                    if self.pending_shot_result is None:
                        self.pending_shot_result = "WALL"
                        self.audio.play("body_impact.wav", volume=0.82, cooldown=0.14)
                    defender.visual.animate_rotation(
                        Vec3(0, defender.visual.rotation_y, 12),
                        duration=0.14,
                        curve=curve.out_back,
                    )
                    return

        if self.keeper.root.enabled:
            keeper = self.keeper
            root = keeper.root
            components = [
                ("body", Vec3(root.x, root.y + 1.22, root.z), (0.34, 0.43, 0.25)),
                ("head", Vec3(root.x, root.y + 1.82, root.z), (0.18, 0.22, 0.18)),
                ("glove", Vec3(root.x - 0.78, root.y + 1.21, root.z), (0.14, 0.13, 0.12)),
                ("glove", Vec3(root.x + 0.78, root.y + 1.21, root.z), (0.14, 0.13, 0.12)),
                ("arm", Vec3(root.x - 0.52, root.y + 1.34, root.z), (0.22, 0.15, 0.16)),
                ("arm", Vec3(root.x + 0.52, root.y + 1.34, root.z), (0.22, 0.15, 0.16)),
                ("leg", Vec3(root.x - 0.20, root.y + 0.43, root.z), (0.15, 0.36, 0.16)),
                ("leg", Vec3(root.x + 0.20, root.y + 0.43, root.z), (0.15, 0.36, 0.16)),
            ]
            contact = self._player_hit(previous_position, position, components)
            if contact:
                amount, normal, part = contact
                side = -1 if position.x < root.x else 1
                key = f"keeper_{part}_{side}"
                if self._collision_allowed(key, 0.16):
                    contact_position = previous_position + movement * amount
                    self._activate_ball_physics()
                    self.ball.position = contact_position + normal * 0.04
                    restitution = 0.62 if part == "glove" else 0.48 if part == "leg" else 0.52
                    self._rebound_from_normal(normal, restitution, contact_position)
                    if part == "leg":
                        self.ball_velocity.y = max(0.3, self.ball_velocity.y * 0.45)
                    elif part == "body":
                        self.ball_velocity.x += self.firework_rng.uniform(-0.7, 0.7)
                    if self.pending_shot_result is None:
                        self.pending_shot_result = "SAVE"
                        sound = "glove_save.wav" if part == "glove" else "body_impact.wav"
                        self.audio.play(sound, volume=0.84, cooldown=0.14)
                        self.audio.play("crowd_save.wav", volume=0.70, cooldown=1.0)
                    keeper.visual.animate_rotation(
                        Vec3(0, 180, 7 if position.x >= root.x else -7),
                        duration=0.13,
                        curve=curve.out_back,
                    )
                    return

        if position.y <= 0.22 and (
            previous_position.y > 0.22 or (self.physics_active and self.ball_velocity.y < 0)
        ):
            if self._collision_allowed("ground", 0.16):
                self._activate_ball_physics()
                self.ball_velocity.y = abs(self.ball_velocity.y) * 0.48
                self.ball_velocity.x *= 0.82
                self.ball_velocity.z *= 0.82
                self.ball.y = 0.22
                self.audio.play("ground.wav", volume=0.65, cooldown=0.12)
                self._show_impact(position, color.rgb32(155, 171, 145))

        net_contact_z = GOAL_Z + 2.1 - BALL_RADIUS
        if (
            previous_position.z < net_contact_z <= position.z
            and position.z > previous_position.z
        ):
            fraction = (net_contact_z - previous_position.z) / (
                position.z - previous_position.z
            )
            hit_x = previous_position.x + movement.x * fraction
            hit_y = previous_position.y + movement.y * fraction
            if (
                abs(hit_x) + BALL_RADIUS <= GOAL_WIDTH / 2
                and BALL_RADIUS <= hit_y <= GOAL_HEIGHT - BALL_RADIUS
                and self._collision_allowed("net", 0.5)
            ):
                self._shake_net(
                    hit_x,
                    hit_y,
                    min(1.0, max(0.35, self.ball_velocity.length() / 16.0)),
                )

    def _goal_line_crossing_result(self, start, end):
        crossing_z = GOAL_Z + BALL_RADIUS
        if start.z >= crossing_z or end.z < crossing_z or end.z <= start.z:
            return None
        fraction = (crossing_z - start.z) / (end.z - start.z)
        x = start.x + (end.x - start.x) * fraction
        y = start.y + (end.y - start.y) * fraction
        crossing_position = Vec3(x, y, crossing_z)
        if self.pending_shot_result:
            return self.pending_shot_result, crossing_position
        fits_width = abs(x) + BALL_RADIUS <= GOAL_WIDTH / 2 - GOAL_POST_RADIUS
        fits_height = (
            y - BALL_RADIUS >= 0
            and y + BALL_RADIUS <= GOAL_HEIGHT - GOAL_POST_RADIUS
        )
        if fits_width and fits_height:
            result = "GOAL"
        elif self.frame_contact:
            result = self.frame_contact
        elif y + BALL_RADIUS > GOAL_HEIGHT - GOAL_POST_RADIUS:
            result = "OVER"
        elif x < 0:
            result = "WIDE_LEFT"
        elif x > 0:
            result = "WIDE_RIGHT"
        else:
            result = "LOW"
        return result, crossing_position

    def _check_goal_line_crossing(self, start, end):
        crossing = self._goal_line_crossing_result(start, end)
        if crossing:
            if crossing[0] == "GOAL":
                self._shake_net(
                    crossing[1].x,
                    crossing[1].y,
                    0.35 + 0.65 * self.power,
                )
            self._resolve_shot(crossing[0], crossing[1])

    def _smoke_test_shot_results_and_collisions(self):
        crossing_z = GOAL_Z + BALL_RADIUS

        def result_at(x, y, pending=None, frame_contact=None):
            self.pending_shot_result = pending
            self.frame_contact = frame_contact
            start = Vec3(x, y, crossing_z - 0.1)
            end = Vec3(x, y, crossing_z + 0.1)
            crossing = self._goal_line_crossing_result(start, end)
            return crossing[0] if crossing else None

        assert result_at(-3.0, 1.9) == "GOAL"
        assert result_at(3.0, 0.55) == "GOAL"
        assert result_at(-4.0, 1.2) == "WIDE_LEFT"
        assert result_at(4.0, 1.2) == "WIDE_RIGHT"
        assert result_at(0.0, GOAL_HEIGHT) == "OVER"
        assert result_at(0.0, 1.2, "SAVE") == "SAVE"
        assert result_at(
            0.0, GOAL_HEIGHT, frame_contact="CROSSBAR"
        ) == "CROSSBAR"
        assert self._goal_line_crossing_result(
            Vec3(0, 1.2, crossing_z - 0.2),
            Vec3(0, 1.2, crossing_z - 0.1),
        ) is None

        saved_statistics = dict(self.save_data)
        saved_score, saved_streak = self.score, self.streak
        saved_returning = self.ball_returning
        original_save_progress = self._save_progress
        self._save_progress = lambda: None
        self.shot_resolved = False
        self.shot_active = True
        self._check_goal_line_crossing(
            Vec3(-3.0, 1.9, crossing_z - 0.1),
            Vec3(-3.0, 1.9, crossing_z + 0.1),
        )
        assert self.net_reaction_strength > 0
        self._update_net_reaction()
        assert any(
            (net.position - net._net_origin).length() > 0.05
            for net in self.stadium.net_entities
        )
        scored_once = self.score
        self._resolve_shot("GOAL", Vec3(3.0, 0.55, crossing_z))
        assert self.score == scored_once
        assert self.save_data["goals"] == saved_statistics["goals"] + 1
        self._save_progress = original_save_progress
        self.save_data.clear()
        self.save_data.update(saved_statistics)
        self.score, self.streak = saved_score, saved_streak
        self.ball_returning = saved_returning
        saved_drag_path = self.drag_path_points
        saved_shot_path = self.shot_path
        test_duration, test_velocity, test_curve = self._shot_trajectory(
            0.65, self._target_position(), 0
        )
        self.drag_path_points = [Vec2(0, 0), Vec2(0.1, 0.12), Vec2(0.2, 0)]
        curved_path = self._build_shot_path(
            test_duration, test_velocity, test_curve
        )
        self.drag_path_points = [Vec2(0, 0), Vec2(0.2, 0)]
        straight_path = self._build_shot_path(
            test_duration, test_velocity, test_curve
        )
        assert abs(curved_path[16][1].y - straight_path[16][1].y) > 0.5
        self.drag_path_points = saved_drag_path
        self.shot_path = saved_shot_path
        self.shot_active = False
        self.shot_resolved = True
        self.result_text.enabled = False
        self.result_detail_text.enabled = False
        self.firework_schedule = []
        self.net_reaction_strength = 0.0
        for net in self.stadium.net_entities:
            if hasattr(net, "_net_origin"):
                net.position = Vec3(net._net_origin)
        for particle in self.firework_particles:
            particle["entity"].enabled = False

        keeper_was_enabled = self.keeper.root.enabled
        original_random = random.random
        self.keeper.root.enabled = True
        try:
            random.random = lambda: 0.25
            dive_target = self._keeper_dive_target(
                Vec3(3.0, 1.9, GOAL_Z), 3.0, 1.9
            )
            assert dive_target == (-3.2, 1.9)
            random.random = lambda: 0.75
            dive_target = self._keeper_dive_target(
                Vec3(-3.0, 1.9, GOAL_Z), -3.0, 1.9
            )
            assert dive_target == (3.2, 1.9)
            self._keeper_dive_target(Vec3(0, 1.9, GOAL_Z), 0, 1.9)
        finally:
            random.random = original_random
            self.keeper.root.enabled = keeper_was_enabled

        keeper_enabled = self.keeper.root.enabled
        wall_enabled = self.wall.root.enabled
        ball_position = Vec3(self.ball.position)
        self.keeper.reset()
        self.keeper.root.enabled = False

        def prepare_contact_probe():
            self.shot_time = 0.4
            self.shot_duration = 1.0
            self.velocity = Vec3(0, 0, 24)
            self.ball_velocity = Vec3(0, 0, 24)
            self.physics_active = False
            self.collision_cooldown = {}
            self.pending_shot_result = None
            self.frame_contact = None

        prepare_contact_probe()
        self.keeper.root.enabled = True
        self.wall.root.enabled = False
        previous = Vec3(0, 1.22, GOAL_Z - 1.0)
        self.ball.position = Vec3(0, 1.22, GOAL_Z - 0.25)
        self._check_ball_collisions(previous)
        assert self.pending_shot_result == "SAVE" and self.ball_velocity.z < 0

        prepare_contact_probe()
        self.keeper.root.enabled = False
        self.wall.root.enabled = True
        wall_z = self.wall.root.world_position.z
        previous = Vec3(0, 1.22, wall_z - 0.8)
        self.ball.position = Vec3(0, 1.22, wall_z + 0.4)
        self._check_ball_collisions(previous)
        assert self.pending_shot_result == "WALL" and self.ball_velocity.z < 0, (
            self.pending_shot_result,
            self.ball_velocity,
            wall_z,
            [tuple(player.root.world_position) for player in self.wall.players],
        )

        self.wall.root.enabled = False
        for frame_kind, y, sound in (
            ("POST", 1.22, "post.wav"),
            ("CROSSBAR", GOAL_HEIGHT, "crossbar.wav"),
        ):
            prepare_contact_probe()
            x = GOAL_WIDTH / 2 if frame_kind == "POST" else 0
            previous = Vec3(x, y, GOAL_Z - 0.6)
            self.ball.position = Vec3(x, y, GOAL_Z + 0.4)
            self._check_ball_collisions(previous)
            assert self.frame_contact == frame_kind
            assert self.ball_velocity.z < 0
            assert self.audio.sound_dir.joinpath(sound).is_file()

        self.keeper.root.enabled = keeper_enabled
        self.wall.root.enabled = wall_enabled
        self.ball.position = ball_position
        self.physics_active = False
        self.shot_resolved = True
        self.pending_shot_result = None
        self.frame_contact = None

    def _keeper_dive_target(self, target, impact_x, impact_y):
        dive_target = (impact_x, impact_y)
        if self.keeper.root.enabled:
            dive_x = -3.2 if random.random() < 0.5 else 3.2
            dive_target = (dive_x, impact_y)
        return dive_target

    def _show_result(self, title, detail, shade):
        self.result_text.text = title
        self.result_detail_text.text = detail
        self.result_rgb = shade
        self.result_text.color = color.rgba32(shade[0], shade[1], shade[2], 255)
        self.result_detail_text.color = color.rgba32(245, 248, 252, 255)
        self.result_text.scale = 3.2
        self.result_text.enabled = True
        self.result_detail_text.enabled = True
        self.result_effect_time = 0.0

    def _update_result_effects(self):
        if not self.result_text.enabled:
            return
        self.result_effect_time += time.dt
        elapsed = self.result_effect_time
        pulse = 1.0 + 0.13 * math.exp(-elapsed * 2.2) * math.sin(elapsed * 11.0)
        alpha = int(255 * min(1.0, max(0.0, (2.5 - elapsed) / 0.6)))
        self.result_text.scale = 3.2 * pulse
        self.result_text.color = color.rgba32(
            self.result_rgb[0],
            self.result_rgb[1],
            self.result_rgb[2],
            alpha,
        )
        self.result_detail_text.color = color.rgba32(245, 248, 252, alpha)
        if elapsed >= 2.5:
            self.result_text.enabled = False
            self.result_detail_text.enabled = False

    def _start_fireworks(self):
        self.firework_clock = 0.0
        self.firework_schedule = [0.0, 0.32, 0.64]

    def _spawn_firework_burst(self):
        palette = (
            (255, 74, 91),
            (255, 206, 75),
            (90, 237, 177),
            (83, 169, 255),
            (213, 112, 255),
        )
        center = Vec3(
            self.firework_rng.uniform(-2.7, 2.7),
            self.firework_rng.uniform(3.2, 4.1),
            GOAL_Z + self.firework_rng.uniform(2.4, 3.0),
        )
        available = [
            particle for particle in self.firework_particles
            if not particle["entity"].enabled
        ]
        for particle in available[:20]:
            theta = self.firework_rng.uniform(0, 2 * math.pi)
            vertical = self.firework_rng.uniform(-0.15, 1.0)
            horizontal = math.sqrt(max(0.0, 1.0 - vertical * vertical))
            speed = self.firework_rng.uniform(2.2, 4.8)
            velocity = Vec3(
                math.cos(theta) * horizontal * speed,
                vertical * speed,
                math.sin(theta) * horizontal * speed,
            )
            shade = self.firework_rng.choice(palette)
            entity = particle["entity"]
            entity.position = center
            entity.scale = self.firework_rng.uniform(0.045, 0.075)
            entity.color = color.rgba32(shade[0], shade[1], shade[2], 255)
            entity.enabled = True
            particle["velocity"] = velocity
            particle["life"] = self.firework_rng.uniform(1.0, 1.45)
            particle["duration"] = particle["life"]
            particle["rgb"] = shade

    def _update_fireworks(self):
        if self.firework_schedule:
            self.firework_clock += time.dt
            while self.firework_schedule and self.firework_schedule[0] <= self.firework_clock:
                self.firework_schedule.pop(0)
                self._spawn_firework_burst()
        for particle in self.firework_particles:
            entity = particle["entity"]
            if not entity.enabled:
                continue
            dt = time.dt
            particle["life"] -= dt
            if particle["life"] <= 0:
                entity.enabled = False
                continue
            velocity = particle["velocity"]
            velocity.y -= 4.8 * dt
            entity.position += velocity * dt
            alpha = int(255 * particle["life"] / particle["duration"])
            red, green, blue = particle["rgb"]
            entity.color = color.rgba32(red, green, blue, alpha)

    def _resolve_shot(self, result=None, impact_position=None):
        if self.shot_resolved:
            return
        self.shot_resolved = True
        self.shot_active = False
        self._set_shot_text_color(False)
        position = Vec3(
            impact_position if impact_position is not None else self.ball.position
        )
        x, y = position.x, position.y
        result = result or self.pending_shot_result or self.frame_contact

        if result == "GOAL":
            points = self._points_for_goal(x, y)
            target_points = self._target_hit_award(x, y)
            if target_points:
                points = target_points
                detail = f"+{points} TARGET POINTS"
            else:
                detail = f"+{points} POINTS"
            self.streak += 1
            bonus = max(0, self.streak - 1) * 25
            self.score += points + bonus
            self.save_data["goals"] += 1
            if abs(x) > 2.45 and y > 1.55:
                self.save_data["top_corner_goals"] += 1
            if not target_points:
                detail = detail if bonus == 0 else f"{detail}  •  STREAK +{bonus}"
            self._award_career(100, 25)
            self.kicker.celebrate()
            self.audio.play("crowd_cheer.wav", volume=0.88, cooldown=1.0)
            self._start_fireworks()
            self.status_text.text = f"GOAL!  {detail}"
            self._show_result("GOAL!", detail, (255, 211, 77))
            self._start_replay(True)
        elif result == "SAVE":
            self.misses_this_run += 1
            self.save_data["saves"] += 1
            self.streak = 0
            self._award_career(25, 5)
            self.status_text.text = "SAVED!  •  REBOUND"
            self._show_result("SAVE!", "THE KEEPER GOT A HAND TO IT", (93, 188, 255))
            self._start_replay(True)
        elif result == "WALL":
            self.misses_this_run += 1
            self.save_data["misses"] += 1
            self.streak = 0
            self.status_text.text = "WALL BLOCK!  0 POINTS"
            self.audio.play("crowd_disappointment.wav", volume=0.58, cooldown=1.0)
            self._show_result("BLOCKED!", "DEFENSIVE WALL", (255, 164, 83))
        elif result in ("POST", "CROSSBAR"):
            self.misses_this_run += 1
            self.save_data["misses"] += 1
            self.streak = 0
            message = "HIT THE POST!" if result == "POST" else "HIT THE CROSSBAR!"
            self.status_text.text = f"{message}  •  NO GOAL"
            self.audio.play("crowd_disappointment.wav", volume=0.64, cooldown=1.0)
            self._show_result(message, "UNLUCKY!", (255, 184, 88))
        else:
            self._award_career(10, 0)
            if result is None:
                if self.frame_contact:
                    result = self.frame_contact
                elif x < -GOAL_WIDTH / 2 + BALL_RADIUS:
                    result = "WIDE_LEFT"
                elif x > GOAL_WIDTH / 2 - BALL_RADIUS:
                    result = "WIDE_RIGHT"
                elif y + BALL_RADIUS > GOAL_HEIGHT - GOAL_POST_RADIUS:
                    result = "OVER"
                else:
                    result = "LOW"
            self.misses_this_run += 1
            self.save_data["misses"] += 1
            self.streak = 0
            miss_details = {
                "WIDE_LEFT": "WIDE LEFT",
                "WIDE_RIGHT": "WIDE RIGHT",
                "OVER": "OVER THE CROSSBAR",
                "LOW": "UNDER THE BAR / SHORT",
            }
            detail = miss_details.get(result, "OFF TARGET")
            self.status_text.text = f"MISS!  {detail}"
            self.audio.play("crowd_disappointment.wav", volume=0.68, cooldown=1.0)
            self._show_result("MISS!", detail, (255, 92, 99))
        self.power = 0
        self.ball_returning = True
        self.return_time = 0
        self.return_start = Vec3(self.ball.position)
        self.physics_active = False
        self.keeper.recover()
        self.save_data["best_score"] = max(self.save_data["best_score"], self.score)
        self._save_progress()
        self._update_hud()
        if self.current_mode == "Target Practice":
            pass
        elif self.current_mode != "Practice" and self.misses_this_run >= 3:
            self._finish_game()
        elif self.current_mode == "Challenge" and self.shots >= 10:
            self._finish_game()

    @staticmethod
    def _points_for_goal(x, y):
        if x < -2.45 and y > 1.55 or x > 2.45 and y > 1.55:
            return 100
        if abs(x) > 2.45 and y < 0.82:
            return 60
        if abs(x) > 2.55:
            return 40
        if abs(x) > 2.0:
            return 40
        return 10

    def _award_career(self, xp, coins):
        self.save_data["xp"] += xp
        self.save_data["coins"] += coins
        level = self.save_data["level"]
        while self.save_data["xp"] >= level * 500:
            self.save_data["xp"] -= level * 500
            level += 1
            unlock = {
                2: "Gold Ball",
                3: "Neon Boots",
                4: "Away Kit",
                5: "Champion Celebration",
            }.get(level)
            if unlock and unlock not in self.save_data["unlocked"]:
                self.save_data["unlocked"].append(unlock)
        self.save_data["level"] = level

    def _finish_game(self):
        self.game_state = "gameover"
        self.charging = False
        if self.current_mode == "Target Practice":
            self.gameover_title.text = "TARGET PRACTICE COMPLETE"
        elif self.misses_this_run >= 3:
            self.gameover_title.text = "THREE STRIKES"
        else:
            self.gameover_title.text = "TIME UP" if self.current_mode == "Time Attack" else "SHOOTOUT COMPLETE"
        if self.current_mode == "Target Practice":
            self.gameover_summary.text = (
                f"{self.target_score} TARGET POINTS     {self.target_hits} HITS     {self.shots} SHOTS\n"
                f"LEVEL {self.save_data['level']}     XP {self.save_data['xp']}     COINS {self.save_data['coins']}"
            )
        else:
            self.gameover_summary.text = (
                f"{self.score} POINTS     {self.shots} SHOTS\n"
                f"{self.misses_this_run} MISSES     CAREER BEST  {self.save_data['best_score']}     "
                f"GOALS  {self.save_data['goals']}     MISSES  {self.save_data['misses']}     SAVES  {self.save_data['saves']}"
            )
        self._set_ui_state()


if __name__ == "__main__":
    PenaltyGame()
