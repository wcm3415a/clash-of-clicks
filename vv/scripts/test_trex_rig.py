#!/usr/bin/env python3
# coding: utf-8
"""Tests V&V dédiés au rig squelettique 2D du T-Rex (cut-out, 60 FPS, impact_frame=8, J1/J2)."""

from __future__ import annotations

import base64
import io
import json
import math
import sys
import types
import unittest
from pathlib import Path

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[2]
CENTRAL_DISPLAY_DIR = ROOT_DIR / "agents" / "central_display"
GAME_ENGINE_DIR = ROOT_DIR / "agents" / "game_engine"
ENEMY_AI_DIR = ROOT_DIR / "agents" / "enemy_ai"
ASSETS_TREX_DIR = ROOT_DIR / "assets" / "trex_rig"
ASSETS_RAPTOR_DIR = ROOT_DIR / "assets" / "raptor_rig"
ASSETS_DILOPHO_DIR = ROOT_DIR / "assets" / "dilophosaurus_rig"
SPRITES_DIR = ROOT_DIR / "assets" / "sprites"

if str(CENTRAL_DISPLAY_DIR) not in sys.path:
    sys.path.insert(0, str(CENTRAL_DISPLAY_DIR))

from trex_rig_renderer import TRexSkeletalRig, recolor_j1_blue_to_j2_red  # noqa: E402
from scene_renderer import BattlefieldRenderer, UNIT_SPRITE_HEIGHTS  # noqa: E402


def _ensure_stub_ingescape() -> None:
    if "ingescape" in sys.modules:
        return
    stub = types.ModuleType("ingescape")
    stub.output_set_string = lambda *a, **k: None
    stub.output_set_impulsion = lambda *a, **k: None
    stub.output_set_bool = lambda *a, **k: None
    stub.output_set_int = lambda *a, **k: None
    stub.info = lambda *a, **k: None
    stub.warn = lambda *a, **k: None
    stub.error = lambda *a, **k: None
    stub.debug = lambda *a, **k: None
    sys.modules["ingescape"] = stub


class TestTRexSkeletalRig(unittest.TestCase):
    def test_load_11_bones_topology_and_z_index(self) -> None:
        self.assertTrue((ASSETS_TREX_DIR / "rig.json").is_file())
        rig = TRexSkeletalRig(ASSETS_TREX_DIR)
        self.assertEqual(len(rig.bones), 11)
        self.assertEqual(len(rig.sprites_j1), 11)
        self.assertEqual(len(rig.sprites_j2), 11)
        self.assertEqual(rig.fps, 15)
        self.assertEqual(rig.impact_frame, 8)
        self.assertAlmostEqual(rig.ground_offset_px, 122.0, places=3)

        # Vérification ordre topologique (parent avant enfant)
        seen: set[str] = set()
        for name in rig.topo_order:
            parent = rig.bones[name]["parent"]
            if parent is not None:
                self.assertIn(parent, seen)
            seen.add(name)

        # Vérification tri croissant par z_index (1..11)
        z_vals = [int(rig.bones[n]["z_index"]) for n in rig.draw_order]
        self.assertEqual(z_vals, list(range(1, 12)))

    def test_60fps_linear_interpolation_all_states(self) -> None:
        rig = TRexSkeletalRig(ASSETS_TREX_DIR)
        for anim in ("idle", "moving", "attacking"):
            kfs = rig.animations[anim]["keyframes"]
            for frac in (0.25, 0.5, 7.75):
                pose = rig.get_pose(anim, frac)
                n = len(kfs)
                i0 = int(math.floor(frac)) % n
                i1 = (i0 + 1) % n
                t = frac - math.floor(frac)
                for bone_name in rig.bones:
                    b0 = kfs[i0]["bones"][bone_name]
                    b1 = kfs[i1]["bones"][bone_name]
                    exp_ang = b0["angle"] + (b1["angle"] - b0["angle"]) * t
                    exp_dx = b0["dx"] + (b1["dx"] - b0["dx"]) * t
                    exp_dy = b0["dy"] + (b1["dy"] - b0["dy"]) * t
                    self.assertAlmostEqual(pose[bone_name]["angle"], exp_ang, places=5)
                    self.assertAlmostEqual(pose[bone_name]["dx"], exp_dx, places=5)
                    self.assertAlmostEqual(pose[bone_name]["dy"], exp_dy, places=5)

    def test_ground_alignment_and_j1_blue_vs_j2_red_flip(self) -> None:
        rig = TRexSkeletalRig(ASSETS_TREX_DIR)
        scale = 0.5
        img_j1, lrx1, lgy1, ltop1 = rig.render_sprite("attacking", 8.0, scale=scale, owner=1)
        img_j2, lrx2, lgy2, ltop2 = rig.render_sprite("attacking", 8.0, scale=scale, owner=2)

        self.assertEqual(img_j1.size, img_j2.size)
        self.assertIsNotNone(img_j1.getbbox())
        self.assertIsNotNone(img_j2.getbbox())
        self.assertAlmostEqual(lrx1, lrx2, places=3)
        self.assertAlmostEqual(lgy1, lgy2, places=3)
        self.assertAlmostEqual(lgy1 - rig.ground_offset_px * scale, lgy1 - 61.0, places=3)

        # La silhouette alpha de J2 doit être le miroir exact de J1 autour de lrx
        alpha_j1 = img_j1.getchannel("A").tobytes()
        alpha_j2_unflipped = img_j2.transpose(Image.Transpose.FLIP_LEFT_RIGHT).getchannel("A").tobytes()
        diff_alpha = sum(abs(a - b) for a, b in zip(alpha_j1, alpha_j2_unflipped))
        self.assertEqual(diff_alpha, 0)

        # La recoloration transforme le bleu #1E64E8 en rouge vif
        blue_swatch = Image.new("RGBA", (4, 4), (30, 100, 232, 255))
        red_swatch = recolor_j1_blue_to_j2_red(blue_swatch)
        rr, rg, rb, ra = red_swatch.getpixel((0, 0))
        self.assertEqual(ra, 255)
        self.assertGreater(rr, 180)
        self.assertLess(rb, 60)

        # Intégration complète dans BattlefieldRenderer
        cfg = json.loads((ROOT_DIR / "config" / "config.json").read_text(encoding="utf-8"))
        farm_order = [b["id"] for b in cfg["farm_buildings"]]
        units_cfg = {u["id"]: u for u in cfg["units"]}
        ages_by_level = {int(a["level"]): a for a in cfg["ages"]}

        renderer = BattlefieldRenderer(SPRITES_DIR)
        self.assertIsNotNone(renderer._trex_rig)
        b64 = renderer.render_webp_b64(
            {
                "match_status": "running",
                "paused": False,
                "elapsed_sec": 12,
                "bases": {
                    "p1": {"hp": 1000, "max_hp": 1000, "age": 1, "buildings": {"mine_or_1": 1}, "turrets": []},
                    "p2": {"hp": 1000, "max_hp": 1000, "age": 1, "buildings": {"mine_or_1": 1}, "turrets": []},
                },
                "units": [
                    {"id": "u1", "owner": 1, "type": "trex", "x": 0.44, "hp": 360, "max_hp": 360, "state": "attacking", "anim_state": "attacking", "anim_frame": 8.0},
                    {"id": "u2", "owner": 2, "type": "trex", "x": 0.56, "hp": 360, "max_hp": 360, "state": "moving", "anim_state": "moving", "anim_frame": 4.25},
                ],
                "attacks": [],
                "active_spells": [],
            },
            world_seq=12,
            farm_order=farm_order,
            units_cfg=units_cfg,
            ages_by_level=ages_by_level,
            target_w=864,
            target_h=492,
        )
        raw = base64.b64decode(b64)
        out = Image.open(io.BytesIO(raw))
        self.assertEqual(out.size[0], 864)

    def test_game_engine_trex_bite_triggers_at_impact_frame_8(self) -> None:
        _ensure_stub_ingescape()
        if str(GAME_ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(GAME_ENGINE_DIR))
        from GameEngine import GameEngine  # noqa: E402

        engine = GameEngine(ROOT_DIR / "config" / "config.json")
        engine.on_reset_game()
        engine._match_status = "running"

        # Placement direct d'un T-Rex P1 face à un Velociraptor P2 à portée
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "trex"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        self.assertEqual(len(engine._units), 2)
        trex = engine._units[0]
        raptor = engine._units[1]
        trex.x = 400.0
        raptor.x = 420.0
        raptor_hp_init = raptor.hp

        # Ticks de 1/60s : aux frames < 8 (frames 0..7.75, soit 31 pas à 60 FPS), 0 dégât
        dt = 1.0 / 60.0
        for _ in range(31):
            engine.step(dt)
            self.assertLess(trex.anim_frame, 8.0)
            self.assertEqual(raptor.hp, raptor_hp_init, "Aucun dégât ne doit être infligé avant impact_frame=8")

        # Au passage exact à frame >= 8 (32e pas à 60 FPS : 32 * 15 / 60 = 8.0), la morsure inflige les dégâts
        engine.step(dt)
        self.assertGreaterEqual(trex.anim_frame, 8.0)
        self.assertLess(raptor.hp, raptor_hp_init)
        hp_after_bite = raptor.hp

        # Pendant la fin de l'animation (frames 8..14.75), pas de double morsure sur le même coup
        for _ in range(10):
            engine.step(dt)
        self.assertEqual(raptor.hp, hp_after_bite)

    def test_trex_scale_and_no_idle_flicker_during_combat(self) -> None:
        self.assertGreaterEqual(UNIT_SPRITE_HEIGHTS["trex"], 56.0)
        self.assertLessEqual(UNIT_SPRITE_HEIGHTS["trex"], 60.0)

        _ensure_stub_ingescape()
        if str(GAME_ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(GAME_ENGINE_DIR))
        from GameEngine import GameEngine  # noqa: E402

        engine = GameEngine(ROOT_DIR / "config" / "config.json")
        engine.on_reset_game()
        engine._match_status = "running"
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "trex"}))
        trex = engine._units[0]
        trex.x = engine.lane_length - 10.0

        # Simuler 3 secondes complètes de combat (>= 2 cycles d'attaque) : jamais de bascule vers 'idle'
        for _ in range(90):
            engine.step(1.0 / 30.0)
            ws = engine.get_world_state_dict()
            u_entry = ws["units"][0]
            self.assertEqual(u_entry["state"], "attacking")
            self.assertEqual(u_entry["anim_state"], "attacking")

    def test_enemy_ai_prevents_trex_spam(self) -> None:
        _ensure_stub_ingescape()
        if str(ENEMY_AI_DIR) not in sys.path:
            sys.path.insert(0, str(ENEMY_AI_DIR))
        from EnemyAI import EnemyAI  # noqa: E402

        EnemyAI._instances.clear()
        ai = EnemyAI(difficulty="medium", config_path=ROOT_DIR / "config" / "config.json")
        ai.on_reset_game()
        ai.on_world_state(json.dumps({"match_status": "running", "bases": {"p1": {"age": 1}, "p2": {"age": 1}}, "units": []}))

        # 1. Avant 15s (même avec beaucoup d'or) : aucun T-Rex recruté, mix velociraptor/dilophosaure
        ai._gold = 5000.0
        early_recruits: list[str] = []
        for _ in range(10):
            ai.step(1.0)
            if ai._try_recruit_unit([]):
                early_recruits.append(json.loads(ai.validated_action_o)["item_id"])
        self.assertNotIn("trex", early_recruits)
        self.assertIn("velociraptor", early_recruits)
        self.assertIn("dilophosaure", early_recruits)

        # 2. Après 15s : un T-Rex maximum à la fois + cooldown de 14s
        ai.step(6.0)  # _elapsed_sec >= 16.0
        ai._gold = 5000.0
        while ai._troops_deployed % 3 != 2:
            self.assertTrue(ai._try_recruit_unit([]))
        self.assertTrue(ai._try_recruit_unit([]))
        first_heavy = json.loads(ai.validated_action_o)["item_id"]
        self.assertEqual(first_heavy, "trex")

        # Si un T-Rex est déjà sur le terrain OU pendant le cooldown 14s -> pas de second T-Rex
        after_recruits: list[str] = []
        for _ in range(4):
            ai._gold = 5000.0
            if ai._try_recruit_unit([{"owner": 2, "type": "trex"}]):
                after_recruits.append(json.loads(ai.validated_action_o)["item_id"])
        self.assertNotIn("trex", after_recruits)

        # Une fois le T-Rex disparu et le cooldown écoulé (14s), un nouveau T-Rex est autorisé au créneau %3==2
        ai.step(14.5)
        ai._gold = 5000.0
        post_cd: list[str] = []
        for _ in range(3):
            if ai._try_recruit_unit([]):
                post_cd.append(json.loads(ai.validated_action_o)["item_id"])
        self.assertEqual(post_cd.count("trex"), 1)


class TestRaptorSkeletalRig(unittest.TestCase):
    def test_load_11_bones_topology_z_index_and_ground_offset(self) -> None:
        self.assertTrue((ASSETS_RAPTOR_DIR / "rig.json").is_file())
        rig = TRexSkeletalRig(ASSETS_RAPTOR_DIR)
        self.assertEqual(len(rig.bones), 11)
        self.assertEqual(len(rig.sprites_j1), 11)
        self.assertEqual(len(rig.sprites_j2), 11)
        self.assertEqual(rig.fps, 15)
        self.assertEqual(rig.impact_frame, 7)
        self.assertAlmostEqual(rig.ground_offset_px, 118.0, places=3)

        seen: set[str] = set()
        for name in rig.topo_order:
            parent = rig.bones[name]["parent"]
            if parent is not None:
                self.assertIn(parent, seen)
            seen.add(name)

        z_vals = [int(rig.bones[n]["z_index"]) for n in rig.draw_order]
        self.assertEqual(z_vals, list(range(1, 12)))

    def test_raptor_60fps_linear_interpolation_and_j1_j2_flip(self) -> None:
        rig = TRexSkeletalRig(ASSETS_RAPTOR_DIR)
        for anim in ("idle", "moving", "attacking"):
            kfs = rig.animations[anim]["keyframes"]
            for frac in (0.25, 0.5, 6.75):
                pose = rig.get_pose(anim, frac)
                n = len(kfs)
                i0 = int(math.floor(frac)) % n
                i1 = (i0 + 1) % n
                t = frac - math.floor(frac)
                for bone_name in rig.bones:
                    b0 = kfs[i0]["bones"][bone_name]
                    b1 = kfs[i1]["bones"][bone_name]
                    self.assertAlmostEqual(
                        pose[bone_name]["angle"],
                        b0["angle"] + (b1["angle"] - b0["angle"]) * t,
                        places=5,
                    )

        scale = 0.25
        img_j1, lrx1, lgy1, _ = rig.render_sprite("attacking", 7.0, scale=scale, owner=1)
        img_j2, lrx2, lgy2, _ = rig.render_sprite("attacking", 7.0, scale=scale, owner=2)
        self.assertEqual(img_j1.size, img_j2.size)
        self.assertIsNotNone(img_j1.getbbox())
        self.assertAlmostEqual(lrx1, lrx2, places=3)
        self.assertAlmostEqual(lgy1 - rig.ground_offset_px * scale, lgy1 - 29.5, places=3)

        alpha_j1 = img_j1.getchannel("A").tobytes()
        alpha_j2 = img_j2.transpose(Image.Transpose.FLIP_LEFT_RIGHT).getchannel("A").tobytes()
        self.assertEqual(sum(abs(a - b) for a, b in zip(alpha_j1, alpha_j2)), 0)

        renderer = BattlefieldRenderer(SPRITES_DIR)
        self.assertIsNotNone(renderer._raptor_rig)
        self.assertIn("velociraptor", renderer._skeletal_rigs)

    def test_game_engine_raptor_strike_triggers_at_impact_frame_7(self) -> None:
        _ensure_stub_ingescape()
        if str(GAME_ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(GAME_ENGINE_DIR))
        from GameEngine import GameEngine  # noqa: E402

        engine = GameEngine(ROOT_DIR / "config" / "config.json")
        engine.on_reset_game()
        engine._match_status = "running"

        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "trex"}))
        raptor = engine._units[0]
        target_trex = engine._units[1]
        raptor.x = 400.0
        target_trex.x = 415.0
        hp_init = target_trex.hp

        # 60 FPS : 27 pas -> frame = 27 * 15 / 60 = 6.75 < 7.0 => 0 dégât
        dt = 1.0 / 60.0
        for _ in range(27):
            engine.step(dt)
            self.assertLess(raptor.anim_frame, 7.0)
            self.assertEqual(target_trex.hp, hp_init)

        # 28e pas -> frame = 7.0 >= 7.0 => morsure + coup de griffe appliqués
        engine.step(dt)
        self.assertGreaterEqual(raptor.anim_frame, 7.0)
        self.assertLess(target_trex.hp, hp_init)
        hp_after = target_trex.hp

        # Pas de double coup ni de bascule 'idle'
        for _ in range(10):
            engine.step(dt)
            ws = engine.get_world_state_dict()
            self.assertEqual(ws["units"][0]["anim_state"], "attacking")
        self.assertEqual(target_trex.hp, hp_after)


class TestDilophosaurusSkeletalRig(unittest.TestCase):
    def test_load_11_bones_topology_z_index_and_ground_offset(self) -> None:
        self.assertTrue((ASSETS_DILOPHO_DIR / "rig.json").is_file())
        rig = TRexSkeletalRig(ASSETS_DILOPHO_DIR)
        self.assertEqual(len(rig.bones), 11)
        self.assertEqual(len(rig.sprites_j1), 11)
        self.assertEqual(len(rig.sprites_j2), 11)
        self.assertEqual(rig.fps, 15)
        self.assertEqual(rig.impact_frame, 7)
        self.assertAlmostEqual(rig.ground_offset_px, 124.0, places=3)

        seen: set[str] = set()
        for name in rig.topo_order:
            parent = rig.bones[name]["parent"]
            if parent is not None:
                self.assertIn(parent, seen)
            seen.add(name)

        z_vals = [int(rig.bones[n]["z_index"]) for n in rig.draw_order]
        self.assertEqual(z_vals, list(range(1, 12)))

    def test_dilophosaurus_60fps_linear_interpolation_and_j1_j2_flip(self) -> None:
        rig = TRexSkeletalRig(ASSETS_DILOPHO_DIR)
        for anim in ("idle", "moving", "attacking"):
            kfs = rig.animations[anim]["keyframes"]
            for frac in (0.25, 0.5, 6.75):
                pose = rig.get_pose(anim, frac)
                n = len(kfs)
                i0 = int(math.floor(frac)) % n
                i1 = (i0 + 1) % n
                t = frac - math.floor(frac)
                for bone_name in rig.bones:
                    b0 = kfs[i0]["bones"][bone_name]
                    b1 = kfs[i1]["bones"][bone_name]
                    self.assertAlmostEqual(
                        pose[bone_name]["angle"],
                        b0["angle"] + (b1["angle"] - b0["angle"]) * t,
                        places=5,
                    )

        scale = 0.25
        img_j1, lrx1, lgy1, _ = rig.render_sprite("attacking", 7.0, scale=scale, owner=1)
        img_j2, lrx2, lgy2, _ = rig.render_sprite("attacking", 7.0, scale=scale, owner=2)
        self.assertEqual(img_j1.size, img_j2.size)
        self.assertIsNotNone(img_j1.getbbox())
        self.assertAlmostEqual(lrx1, lrx2, places=3)
        self.assertAlmostEqual(lgy1 - rig.ground_offset_px * scale, lgy1 - 31.0, places=3)

        alpha_j1 = img_j1.getchannel("A").tobytes()
        alpha_j2 = img_j2.transpose(Image.Transpose.FLIP_LEFT_RIGHT).getchannel("A").tobytes()
        self.assertEqual(sum(abs(a - b) for a, b in zip(alpha_j1, alpha_j2)), 0)

        renderer = BattlefieldRenderer(SPRITES_DIR)
        self.assertIsNotNone(renderer._dilophosaure_rig)
        self.assertIn("dilophosaure", renderer._skeletal_rigs)

    def test_game_engine_dilophosaurus_strike_triggers_at_impact_frame_7(self) -> None:
        _ensure_stub_ingescape()
        if str(GAME_ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(GAME_ENGINE_DIR))
        from GameEngine import GameEngine  # noqa: E402

        engine = GameEngine(ROOT_DIR / "config" / "config.json")
        engine.on_reset_game()
        engine._match_status = "running"

        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "dilophosaure"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "trex"}))
        dilo = engine._units[0]
        target_trex = engine._units[1]
        dilo.x = 400.0
        target_trex.x = 500.0  # portée du dilophosaure = 145
        hp_init = target_trex.hp

        dt = 1.0 / 60.0
        for _ in range(27):
            engine.step(dt)
            self.assertLess(dilo.anim_frame, 7.0)
            self.assertEqual(target_trex.hp, hp_init)

        engine.step(dt)
        self.assertGreaterEqual(dilo.anim_frame, 7.0)
        self.assertLess(target_trex.hp, hp_init)
        hp_after = target_trex.hp

        for _ in range(10):
            engine.step(dt)
            ws = engine.get_world_state_dict()
            self.assertEqual(ws["units"][0]["anim_state"], "attacking")
        self.assertEqual(target_trex.hp, hp_after)


class TestAge2GaulishSkeletalRigs(unittest.TestCase):
    GAUL_SPECS = (
        ("asterix", "asterix_rig", 86.0, 6),
        ("panoramix", "panoramix_rig", 112.0, 7),
        ("obelix", "obelix_rig", 100.0, 8),
    )

    def test_load_all_3_age2_rigs_topology_z_index_and_offsets(self) -> None:
        renderer = BattlefieldRenderer(SPRITES_DIR)
        for unit_id, folder, exp_offset, exp_impact in self.GAUL_SPECS:
            rig_dir = ROOT_DIR / "assets" / folder
            self.assertTrue((rig_dir / "rig.json").is_file(), folder)
            rig = TRexSkeletalRig(rig_dir)
            self.assertEqual(len(rig.bones), 11, unit_id)
            self.assertEqual(len(rig.sprites_j1), 11, unit_id)
            self.assertEqual(len(rig.sprites_j2), 11, unit_id)
            self.assertEqual(rig.fps, 15, unit_id)
            self.assertEqual(rig.impact_frame, exp_impact, unit_id)
            self.assertAlmostEqual(rig.ground_offset_px, exp_offset, places=3, msg=unit_id)

            seen: set[str] = set()
            for name in rig.topo_order:
                parent = rig.bones[name]["parent"]
                if parent is not None:
                    self.assertIn(parent, seen)
                seen.add(name)
            self.assertEqual(
                [int(rig.bones[n]["z_index"]) for n in rig.draw_order],
                list(range(1, 12)),
            )

            img_j1, lrx1, lgy1, _ = rig.render_sprite("attacking", float(exp_impact), scale=0.25, owner=1)
            img_j2, lrx2, lgy2, _ = rig.render_sprite("attacking", float(exp_impact), scale=0.25, owner=2)
            self.assertEqual(img_j1.size, img_j2.size)
            self.assertIsNotNone(img_j1.getbbox())
            self.assertAlmostEqual(lrx1, lrx2, places=3)
            self.assertAlmostEqual(lgy1, lgy2, places=3)
            a1 = img_j1.getchannel("A").tobytes()
            a2 = img_j2.transpose(Image.Transpose.FLIP_LEFT_RIGHT).getchannel("A").tobytes()
            self.assertEqual(sum(abs(x - y) for x, y in zip(a1, a2)), 0)
            self.assertIn(unit_id, renderer._skeletal_rigs)

    def test_game_engine_age2_impact_frames(self) -> None:
        _ensure_stub_ingescape()
        if str(GAME_ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(GAME_ENGINE_DIR))
        from GameEngine import GameEngine  # noqa: E402

        engine = GameEngine(ROOT_DIR / "config" / "config.json")
        dt = 1.0 / 60.0
        for unit_id, _folder, _offset, exp_impact in self.GAUL_SPECS:
            engine.on_reset_game()
            engine._match_status = "running"
            engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": unit_id}))
            engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "obelix"}))
            attacker = engine._units[0]
            target = engine._units[1]
            attacker.x = 400.0
            target.x = 415.0
            hp_init = target.hp

            steps_before = exp_impact * 4 - 1
            for _ in range(steps_before):
                engine.step(dt)
                self.assertLess(attacker.anim_frame, float(exp_impact))
                self.assertEqual(target.hp, hp_init, f"{unit_id} hit too early")

            engine.step(dt)
            self.assertGreaterEqual(attacker.anim_frame, float(exp_impact))
            self.assertLess(target.hp, hp_init, f"{unit_id} did not hit at impact_frame={exp_impact}")


class TestAnimatedBasesRigs(unittest.TestCase):
    BASE_SPECS = (
        (1, "jurassic_base_rig"),
        (2, "gaul_base_rig"),
    )

    def test_load_both_hd_bases_4_anims_ground_offset_and_recolor_s025(self) -> None:
        renderer = BattlefieldRenderer(SPRITES_DIR)
        for age_lvl, folder in self.BASE_SPECS:
            rig_dir = ROOT_DIR / "assets" / folder
            self.assertTrue((rig_dir / "rig.json").is_file(), folder)
            rig = TRexSkeletalRig(rig_dir)
            self.assertEqual(len(rig.bones), 11, folder)
            self.assertEqual(len(rig.sprites_j1), 11, folder)
            self.assertEqual(len(rig.sprites_j2), 11, folder)
            self.assertEqual(rig.fps, 15, folder)
            self.assertAlmostEqual(rig.ground_offset_px, 10.0, places=3, msg=folder)
            self.assertAlmostEqual(rig.sat_threshold, 0.25, places=3, msg=folder)
            for anim in ("idle", "attacking", "damaged", "spawning"):
                self.assertIn(anim, rig.animations, f"{folder}:{anim}")

            seen: set[str] = set()
            for name in rig.topo_order:
                parent = rig.bones[name]["parent"]
                if parent is not None:
                    self.assertIn(parent, seen)
                seen.add(name)
            self.assertEqual(
                [int(rig.bones[n]["z_index"]) for n in rig.draw_order],
                list(range(1, 12)),
            )

            img_j1, lrx1, lgy1, _ = rig.render_sprite("spawning", 8.0, scale=0.44, owner=1)
            img_j2, lrx2, lgy2, _ = rig.render_sprite("spawning", 8.0, scale=0.44, owner=2)
            self.assertEqual(img_j1.size, img_j2.size)
            self.assertIsNotNone(img_j1.getbbox())
            self.assertAlmostEqual(lrx1, lrx2, places=3)
            self.assertAlmostEqual(lgy1, lgy2, places=3)
            a1 = img_j1.getchannel("A").tobytes()
            a2 = img_j2.transpose(Image.Transpose.FLIP_LEFT_RIGHT).getchannel("A").tobytes()
            self.assertEqual(sum(abs(x - y) for x, y in zip(a1, a2)), 0)
            self.assertIn(age_lvl, renderer._base_rigs)

        # Vérification seuil S > 0.25 (un bleu ombré S ≈ 0.28 est bien recoloré en rouge)
        muted_blue = Image.new("RGBA", (4, 4), (105, 118, 146, 255))
        recolored = recolor_j1_blue_to_j2_red(muted_blue, sat_threshold=0.25)
        rr, _rg, rb, ra = recolored.getpixel((0, 0))
        self.assertEqual(ra, 255)
        self.assertGreater(rr, rb + 20)


class TestAge3LotrSkeletalRigs(unittest.TestCase):
    LOTR_SPECS = (
        ("aragorn", "aragorn_rig", 12, 267.0, 7, 0.25),
        ("legolas", "legolas_rig", 12, 248.0, 7, 0.25),
        ("troll", "dwarf_rig", 11, 94.0, 8, 0.30),
    )

    def test_load_all_3_age3_rigs_topology_z_index_and_offsets(self) -> None:
        renderer = BattlefieldRenderer(SPRITES_DIR)
        for unit_id, folder, exp_bones, exp_offset, exp_impact, exp_sat in self.LOTR_SPECS:
            rig_dir = ROOT_DIR / "assets" / folder
            self.assertTrue((rig_dir / "rig.json").is_file(), folder)
            rig = TRexSkeletalRig(rig_dir)
            self.assertEqual(len(rig.bones), exp_bones, unit_id)
            self.assertEqual(len(rig.sprites_j1), exp_bones, unit_id)
            self.assertEqual(len(rig.sprites_j2), exp_bones, unit_id)
            self.assertEqual(rig.fps, 15, unit_id)
            self.assertEqual(rig.impact_frame, exp_impact, unit_id)
            self.assertAlmostEqual(rig.ground_offset_px, exp_offset, places=3, msg=unit_id)
            self.assertAlmostEqual(rig.sat_threshold, exp_sat, places=3, msg=unit_id)

            seen: set[str] = set()
            for name in rig.topo_order:
                parent = rig.bones[name]["parent"]
                if parent is not None:
                    self.assertIn(parent, seen)
                seen.add(name)
            self.assertEqual(
                [int(rig.bones[n]["z_index"]) for n in rig.draw_order],
                list(range(1, exp_bones + 1)),
            )

            img_j1, lrx1, lgy1, _ = rig.render_sprite("attacking", float(exp_impact), scale=0.20, owner=1)
            img_j2, lrx2, lgy2, _ = rig.render_sprite("attacking", float(exp_impact), scale=0.20, owner=2)
            self.assertEqual(img_j1.size, img_j2.size)
            self.assertIsNotNone(img_j1.getbbox())
            self.assertAlmostEqual(lrx1, lrx2, places=3)
            self.assertAlmostEqual(lgy1, lgy2, places=3)
            a1 = img_j1.getchannel("A").tobytes()
            a2 = img_j2.transpose(Image.Transpose.FLIP_LEFT_RIGHT).getchannel("A").tobytes()
            self.assertEqual(sum(abs(x - y) for x, y in zip(a1, a2)), 0)
            self.assertIn(unit_id, renderer._skeletal_rigs)

    def test_game_engine_age3_impact_frames(self) -> None:
        _ensure_stub_ingescape()
        if str(GAME_ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(GAME_ENGINE_DIR))
        from GameEngine import GameEngine  # noqa: E402

        engine = GameEngine(ROOT_DIR / "config" / "config.json")
        dt = 1.0 / 60.0
        for unit_id, _folder, _bones, _offset, exp_impact, _sat in self.LOTR_SPECS:
            engine.on_reset_game()
            engine._match_status = "running"
            engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": unit_id}))
            engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "troll"}))
            attacker = engine._units[0]
            target = engine._units[1]
            attacker.x = 400.0
            target.x = 420.0
            hp_init = target.hp

            steps_before = exp_impact * 4 - 1
            for _ in range(steps_before):
                engine.step(dt)
                self.assertLess(attacker.anim_frame, float(exp_impact))
                self.assertEqual(target.hp, hp_init, f"{unit_id} hit too early")

            engine.step(dt)
            self.assertGreaterEqual(attacker.anim_frame, float(exp_impact))
            self.assertLess(target.hp, hp_init, f"{unit_id} did not hit at impact_frame={exp_impact}")


class TestDarkVadorAge5(unittest.TestCase):
    def test_vader_rig_and_game_engine_lightsaber_impact(self) -> None:
        rig_dir = ROOT_DIR / "assets" / "vader_rig"
        self.assertTrue((rig_dir / "rig.json").is_file())
        rig = TRexSkeletalRig(rig_dir)
        self.assertEqual(len(rig.bones), 11)
        self.assertEqual(rig.impact_frame, 8)
        self.assertAlmostEqual(rig.ground_offset_px, 100.0, places=3)
        self.assertEqual([int(rig.bones[n]["z_index"]) for n in rig.draw_order], list(range(1, 12)))

        img_j1, lrx1, lgy1, _ = rig.render_sprite("attacking", 8.0, scale=0.25, owner=1)
        img_j2, lrx2, lgy2, _ = rig.render_sprite("attacking", 8.0, scale=0.25, owner=2)
        self.assertEqual(img_j1.size, img_j2.size)
        self.assertAlmostEqual(lrx1, lrx2, places=3)
        self.assertAlmostEqual(lgy1, lgy2, places=3)
        a1 = img_j1.getchannel("A").tobytes()
        a2 = img_j2.transpose(Image.Transpose.FLIP_LEFT_RIGHT).getchannel("A").tobytes()
        self.assertEqual(sum(abs(x - y) for x, y in zip(a1, a2)), 0)

        renderer = BattlefieldRenderer(SPRITES_DIR)
        self.assertIn("dark_vador", renderer._skeletal_rigs)

        _ensure_stub_ingescape()
        if str(GAME_ENGINE_DIR) not in sys.path:
            sys.path.insert(0, str(GAME_ENGINE_DIR))
        from GameEngine import GameEngine  # noqa: E402

        engine = GameEngine(ROOT_DIR / "config" / "config.json")
        engine.on_reset_game()
        engine._match_status = "running"
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "dark_vador"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "at_st"}))
        vader, target = engine._units[0], engine._units[1]
        vader.x = 400.0
        target.x = 420.0
        hp_init = target.hp

        dt = 1.0 / 60.0
        for _ in range(31):
            engine.step(dt)
            self.assertLess(vader.anim_frame, 8.0)
            self.assertEqual(target.hp, hp_init)

        engine.step(dt)
        self.assertGreaterEqual(vader.anim_frame, 8.0)
        self.assertLess(target.hp, hp_init)
        ws = engine.get_world_state_dict()
        self.assertTrue(any(a["style"] == "lightsaber" for a in ws["attacks"]))

    def test_ui_displays_4_troop_buttons_for_age_5(self) -> None:
        cfg = json.loads((ROOT_DIR / "config" / "config.json").read_text(encoding="utf-8"))
        age5_units = [u for u in cfg["units"] if int(u["age_required"]) == 5]
        self.assertEqual(len(age5_units), 4)
        self.assertEqual(age5_units[-1]["id"], "dark_vador")
        self.assertEqual(age5_units[-1]["cost"], 5500)


if __name__ == "__main__":
    unittest.main()
