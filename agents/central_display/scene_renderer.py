#!/usr/bin/env python3
# coding: utf-8
"""Moteur de compositing 2D temps réel (Pillow -> WebP base64) pour le Whiteboard."""

from __future__ import annotations

import base64
import io
import math
from pathlib import Path
from typing import Any

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

try:
    from PIL import Image, ImageDraw, ImageFont

    PIL_AVAILABLE = True
except ImportError:  # pragma: no cover - géré par repli natif dans CentralDisplay
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    ImageFont = None  # type: ignore[assignment]
    PIL_AVAILABLE = False

try:
    from trex_rig_renderer import SkeletalCutoutRig, TRexSkeletalRig
except ImportError:  # pragma: no cover
    SkeletalCutoutRig = None  # type: ignore[misc, assignment]
    TRexSkeletalRig = None  # type: ignore[misc, assignment]

SKELETAL_RIG_DIRS: dict[str, str] = {
    "trex": "trex_rig",
    "velociraptor": "raptor_rig",
    "dilophosaure": "dilophosaurus_rig",
    "asterix": "asterix_rig",
    "panoramix": "panoramix_rig",
    "obelix": "obelix_rig",
    "aragorn": "aragorn_rig",
    "legolas": "legolas_rig",
    "troll": "dwarf_rig",
    "dark_vador": "vader_rig",
}
SKELETAL_RIG_REF_HEIGHTS: dict[str, float] = {
    "trex": 195.0,
    "velociraptor": 185.0,
    "dilophosaure": 195.0,
    "asterix": 200.0,
    "panoramix": 250.0,
    "obelix": 260.0,
    "aragorn": 430.0,
    "legolas": 420.0,
    "troll": 230.0,
    "dark_vador": 250.0,
}
BASE_RIG_DIRS: dict[int, str] = {
    1: "jurassic_base_rig",
    2: "gaul_base_rig",
}
BASE_RIG_SCALE: float = 0.44

RIG_PARTS = ("torso", "arm_front", "arm_back", "leg_front", "leg_back")

CANVAS_W = 864
CANVAS_H = 492
SCENE_SCALE = CANVAS_W / 960.0

UNIT_SPRITE_HEIGHTS: dict[str, float] = {
    "velociraptor": 42.0,
    "dilophosaure": 48.0,
    "trex": 58.0,
    "asterix": 44.0,
    "panoramix": 50.0,
    "obelix": 60.0,
    "aragorn": 50.0,
    "legolas": 48.0,
    "troll": 52.0,
    "captain_america": 46.0,
    "iron_man": 50.0,
    "hulk": 70.0,
    "jedi": 46.0,
    "mandalorien": 48.0,
    "at_st": 72.0,
    "dark_vador": 62.0,
}

# (cadence rad/pas, amplitude rebond px, amplitude rotation degrés, squash max)
UNIT_ANIM_SPECS: dict[str, tuple[float, float, float, float]] = {
    "velociraptor": (0.64, 4.5, 5.5, 0.05),
    "dilophosaure": (0.52, 3.5, 4.0, 0.04),
    "trex": (0.26, 2.5, 3.0, 0.04),
    "asterix": (0.56, 4.2, 4.8, 0.045),
    "panoramix": (0.44, 3.0, 3.5, 0.035),
    "obelix": (0.28, 2.5, 3.0, 0.04),
    "aragorn": (0.48, 4.0, 4.5, 0.045),
    "legolas": (0.52, 3.5, 4.0, 0.04),
    "troll": (0.26, 2.5, 3.0, 0.04),
    "captain_america": (0.50, 4.0, 4.5, 0.045),
    "iron_man": (0.36, 5.5, 4.0, 0.03),
    "hulk": (0.25, 2.5, 3.0, 0.04),
    "jedi": (0.50, 4.0, 4.5, 0.045),
    "mandalorien": (0.38, 5.0, 4.0, 0.03),
    "at_st": (0.24, 2.2, 2.5, 0.035),
}

# 3 sockets de défense dédiés par Âge (1..5) en coords normalisées HDV P1 (miroir auto pour P2)
HDV_TURRET_SOCKETS: dict[int, tuple[dict[str, Any], ...]] = {
    1: (
        {"is_high": True, "rx": 0.74, "ry": 0.56, "target_h": 40.0, "fg_box": (0.56, 0.49, 0.92, 0.62)},
        {"is_high": True, "rx": 0.22, "ry": 0.60, "target_h": 40.0},
        {"is_high": True, "rx": 0.45, "ry": 0.42, "target_h": 36.0, "fg_box": (0.28, 0.36, 0.64, 0.47)},
    ),
    2: (
        {"is_high": True, "rx": 0.82, "ry": 0.57, "target_h": 44.0},
        {"is_high": True, "rx": 0.52, "ry": 0.51, "target_h": 44.0},
        {"is_high": True, "rx": 0.52, "ry": 0.19, "target_h": 42.0},
    ),
    3: (
        {"is_high": True, "rx": 0.82, "ry": 0.62, "target_h": 44.0},
        {"is_high": True, "rx": 0.50, "ry": 0.44, "target_h": 44.0},
        {"is_high": True, "rx": 0.27, "ry": 0.14, "target_h": 42.0},
    ),
    4: (
        {"is_high": True, "rx": 0.78, "ry": 0.82, "target_h": 44.0},
        {"is_high": True, "rx": 0.74, "ry": 0.60, "target_h": 44.0},
        {"is_high": True, "rx": 0.72, "ry": 0.37, "target_h": 42.0},
    ),
    5: (
        {"is_high": True, "rx": 0.76, "ry": 0.68, "target_h": 44.0},
        {"is_high": True, "rx": 0.52, "ry": 0.46, "target_h": 44.0},
        {"is_high": True, "rx": 0.52, "ry": 0.24, "target_h": 42.0},
    ),
}


FARM_SLOTS_BY_AGE: dict[int, dict[str, tuple[float, float, float]]] = {
    1: {
        "mine_or_1": (262.0, 276.0, 74.0),
    },
    2: {
        "ferme_clics": (281.0, 226.0, 74.0),
        "mine_or_1": (212.0, 261.0, 66.0),
        "cabane_ouvrier": (339.0, 276.0, 64.0),
    },
}


def _hp_rgb(ratio: float) -> tuple[int, int, int, int]:
    if ratio > 0.5:
        return (67, 191, 135, 240)
    if ratio > 0.25:
        return (255, 193, 7, 240)
    return (239, 83, 80, 245)


class BattlefieldRenderer:
    """Compose une scène 2D fluide (ombres, rotations, squash & stretch, FX) en WebP base64."""

    def __init__(self, sprites_dir: Path) -> None:
        self._sprites_dir = Path(sprites_dir)
        self._available = False
        self._bg_srcs_492: dict[int, Any] = {}
        self._current_bg_age: int = 1
        self._bg_src_492: Any = None
        self._bg_base: Any = None
        self._canvas_h: int = CANVAS_H
        self._bg_offset_y: int = 0
        self._sprites: dict[str, Any] = {}
        self._rigs: dict[str, dict[str, Any]] = {}
        self._skeletal_rigs: dict[str, Any] = {}
        self._base_rigs: dict[int, Any] = {}
        self._base_anim_state: dict[int, dict[str, Any]] = {
            1: {"anim": "idle", "frame": 0.0, "last_hp": None, "last_uids": set()},
            2: {"anim": "idle", "frame": 0.0, "last_hp": None, "last_uids": set()},
        }
        self._base_last_seq: int = -1
        self._trex_rig: Any = None
        self._raptor_rig: Any = None
        self._dilophosaure_rig: Any = None
        self._scaled_cache: dict[tuple[str, int, int], Any] = {}
        self._rig_cache: dict[tuple[str, int, int], dict[str, Any]] = {}
        self._rot_limb_cache: dict[tuple[int, int, float, float], tuple[Any, float, float]] = {}
        self._terrain_with_farms: Any = None
        self._drawn_farms: set[tuple[int, str, int]] = set()
        self._terrain_with_structures: Any = None
        self._structures_base_key: tuple[Any, ...] | None = None
        self._drawn_turrets: dict[str, str] = {}
        self._cached_hdv_boxes: dict[int, tuple[float, float, int, int]] = {}
        self._cached_hdv_imgs: dict[int, Any] = {}
        self._hdv_fg_cache: dict[tuple[int, int, int, int, int], tuple[Any, int, int]] = {}
        self._back_sig: tuple[Any, ...] | None = None
        self._hud_sig: tuple[Any, ...] | None = None
        self._static_back_rgba: Any = None
        self._static_hud_strip: Any = None
        self._static_fg_strip: Any = None
        self._static_fg_y: int = 0
        self._static_turret_centers: dict[str, tuple[str, float, float]] = {}
        self._static_turret_boxes: dict[str, tuple[float, float, int, int]] = {}
        self._static_hdv_smoke: list[tuple[float, float, int, int]] = []
        self._font_badge: Any = None
        self._font_hud: Any = None
        self._font_hud_sm: Any = None
        if not PIL_AVAILABLE:
            return
        self._preload()

    @classmethod
    def is_available(cls) -> bool:
        return PIL_AVAILABLE

    @property
    def available(self) -> bool:
        return self._available

    @staticmethod
    def _strip_baked_shadow(img: Any) -> Any:
        """Supprime l'ombre elliptique basse intégrée aux sprites HDV/tourelles."""
        if np is None:
            return img
        arr = np.array(img, dtype=np.uint8)
        alpha = arr[:, :, 3]
        solid_rows = np.where((alpha > 200).any(axis=1))[0]
        if len(solid_rows) == 0:
            return img
        bottom_y = int(solid_rows[-1])
        if bottom_y + 2 < arr.shape[0]:
            arr[bottom_y + 2 :, :, 3] = 0
        if bottom_y + 1 < arr.shape[0]:
            low = arr[bottom_y:, :, 3] < 150
            arr[bottom_y:, :, 3] = np.where(low, 0, arr[bottom_y:, :, 3])
        clean = Image.fromarray(arr, mode="RGBA")
        bbox = clean.getbbox()
        return clean.crop(bbox) if bbox else clean

    def _preload(self) -> None:
        fallback_bg_path = self._sprites_dir / "bg_battlefield.png"
        try:
            fallback_bg: Any = None
            if fallback_bg_path.is_file():
                fallback_bg = Image.open(fallback_bg_path).convert("RGB").resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
            self._bg_srcs_492.clear()
            for age_lvl in range(1, 6):
                age_bg_path = self._sprites_dir / f"bg_age_{age_lvl}.png"
                if age_bg_path.is_file():
                    self._bg_srcs_492[age_lvl] = (
                        Image.open(age_bg_path).convert("RGB").resize((CANVAS_W, CANVAS_H), Image.Resampling.LANCZOS)
                    )
                elif fallback_bg is not None:
                    self._bg_srcs_492[age_lvl] = fallback_bg
            if not self._bg_srcs_492:
                return
            self._current_bg_age = 1
            self._bg_src_492 = self._bg_srcs_492.get(1) or next(iter(self._bg_srcs_492.values()))
            self._bg_base = self._bg_src_492.copy()
            self._canvas_h = CANVAS_H
            self._bg_offset_y = 0
            self._terrain_with_farms = None
            self._drawn_farms.clear()
            self._terrain_with_structures = None
            self._structures_base_key = None
            self._drawn_turrets.clear()
            self._cached_hdv_boxes.clear()
            self._cached_hdv_imgs.clear()
            self._hdv_fg_cache.clear()
        except Exception:
            self._bg_base = None
            return

        for png_path in sorted(self._sprites_dir.glob("*.png")):
            if png_path.stem == "bg_battlefield" or png_path.stem.startswith("bg_age_"):
                continue
            try:
                im = Image.open(png_path).convert("RGBA")
                if png_path.stem.startswith(("hdv_", "turret_", "farm_", "unit_iron_man", "unit_mandalorien", "unit_velociraptor", "unit_dilophosaure", "unit_trex")):
                    im = self._strip_baked_shadow(im)
                self._sprites[png_path.stem] = im
            except Exception:
                continue

        rig_root = self._sprites_dir / "rig"
        if rig_root.is_dir():
            for unit_dir in sorted(rig_root.iterdir()):
                if not unit_dir.is_dir():
                    continue
                parts: dict[str, Any] = {}
                for pname in RIG_PARTS:
                    ppath = unit_dir / f"{pname}.png"
                    if ppath.is_file():
                        try:
                            parts[pname] = Image.open(ppath).convert("RGBA")
                        except Exception:
                            break
                if len(parts) == len(RIG_PARTS):
                    self._rigs[unit_dir.name] = parts

        self._skeletal_rigs.clear()
        self._base_rigs.clear()
        if SkeletalCutoutRig is not None:
            for unit_id, folder_name in SKELETAL_RIG_DIRS.items():
                rig_dir = self._sprites_dir.parent / folder_name
                if (rig_dir / "rig.json").is_file():
                    try:
                        self._skeletal_rigs[unit_id] = SkeletalCutoutRig(rig_dir)
                    except Exception:
                        continue
            for age_lvl, folder_name in BASE_RIG_DIRS.items():
                rig_dir = self._sprites_dir.parent / folder_name
                if (rig_dir / "rig.json").is_file():
                    try:
                        self._base_rigs[age_lvl] = SkeletalCutoutRig(
                            rig_dir, sat_threshold=0.25
                        )
                    except Exception:
                        continue
        self._trex_rig = self._skeletal_rigs.get("trex")
        self._raptor_rig = self._skeletal_rigs.get("velociraptor")
        self._dilophosaure_rig = self._skeletal_rigs.get("dilophosaure")

        try:
            self._font_badge = ImageFont.truetype("arialbd.ttf", 11)
            self._font_hud = ImageFont.truetype("arialbd.ttf", 13)
            self._font_hud_sm = ImageFont.truetype("arialbd.ttf", 10)
        except Exception:
            try:
                d_font = ImageFont.load_default()
                self._font_badge = d_font
                self._font_hud = d_font
                self._font_hud_sm = d_font
            except Exception:
                self._font_badge = None
                self._font_hud = None
                self._font_hud_sm = None

        self._available = True

    def _get_scaled(self, key: str, target_h: float, max_w: float | None = None) -> Any | None:
        spr = self._sprites.get(key)
        if spr is None:
            return None
        nw, nh = spr.size
        if nh <= 0 or nw <= 0:
            return None
        th = max(8, int(round(target_h)))
        tw = max(8, int(round(th * (nw / float(nh)))))
        if max_w is not None and tw > max_w:
            fit = max_w / float(tw)
            tw = max(8, int(round(tw * fit)))
            th = max(8, int(round(th * fit)))
        ck = (key, tw, th)
        cached = self._scaled_cache.get(ck)
        if cached is None:
            cached = spr.resize((tw, th), Image.Resampling.BILINEAR)
            self._scaled_cache[ck] = cached
        return cached

    @staticmethod
    def _harmonize_team(img: Any, is_p2: bool) -> Any:
        """Recolore le bleu d'équipe en rouge pour J2 et harmonise la lumière solaire chaude."""
        if np is None:
            return img
        arr = np.array(img, dtype=np.float32)
        rgb = arr[:, :, :3]
        alpha = arr[:, :, 3]
        if is_p2:
            r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
            blue_mask = (b > r + 16.0) & (b > g + 8.0) & (b > 55.0) & (alpha > 20.0)
            if np.any(blue_mask):
                new_r = np.clip(b * 0.96 + 22.0, 0.0, 255.0)
                new_g = np.clip(g * 0.58 + r * 0.14, 0.0, 255.0)
                new_b = np.clip(r * 0.85 + 18.0, 0.0, 255.0)
                rgb[:, :, 0] = np.where(blue_mask, new_r, r)
                rgb[:, :, 1] = np.where(blue_mask, new_g, g)
                rgb[:, :, 2] = np.where(blue_mask, new_b, b)
        # Légère harmonisation ambiante chaude (+6% lumière dorée) sur les pixels opaques
        vis = alpha > 20.0
        if np.any(vis):
            warm = np.array([255.0, 240.0, 206.0], dtype=np.float32)
            rgb[vis] = rgb[vis] * 0.94 + warm * 0.06
        arr[:, :, :3] = np.clip(rgb, 0.0, 255.0)
        return Image.fromarray(arr.astype(np.uint8), mode="RGBA")

    def _get_rig_parts(self, unit_id: str, owner: int, target_h: float) -> dict[str, Any] | None:
        raw_parts = self._rigs.get(unit_id)
        if raw_parts is None:
            return None
        th_key = max(12, int(round(target_h)))
        ck = (unit_id, owner, th_key)
        cached = self._rig_cache.get(ck)
        if cached is not None:
            return cached

        # Facteur d'échelle basé sur le sprite complet 224 px (zone solide ~190 px)
        scale = th_key / 190.0
        scaled: dict[str, Any] = {}
        is_p2 = owner == 2
        for pname, part_img in raw_parts.items():
            pw = max(6, int(round(part_img.width * scale)))
            ph = max(6, int(round(part_img.height * scale)))
            p_resized = part_img.resize((pw, ph), Image.Resampling.BILINEAR)
            if is_p2:
                p_resized = p_resized.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            scaled[pname] = self._harmonize_team(p_resized, is_p2=is_p2)
        self._rig_cache[ck] = scaled
        return scaled

    def _paste_rotated_limb(
        self,
        canvas: Any,
        limb_img: Any,
        anchor_x: float,
        anchor_y: float,
        pivot_rel_x: float,
        pivot_rel_y: float,
        angle_deg: float,
    ) -> None:
        """Fait pivoter un membre autour de son articulation (angles quantifiés à 4° en cache)."""
        lw, lh = limb_img.size
        q_ang = int(round(angle_deg / 4.0)) * 4
        if q_ang == 0:
            self._paste_rgba(canvas, limb_img, anchor_x - pivot_rel_x * lw, anchor_y - pivot_rel_y * lh)
            return
        ck = (id(limb_img), q_ang, round(pivot_rel_x, 2), round(pivot_rel_y, 2))
        cached = self._rot_limb_cache.get(ck)
        if cached is None:
            px_local = pivot_rel_x * lw - lw * 0.5
            py_local = pivot_rel_y * lh - lh * 0.5
            rot_img = limb_img.rotate(float(q_ang), resample=Image.Resampling.BILINEAR, expand=True)
            rad = math.radians(-float(q_ang))
            cos_a, sin_a = math.cos(rad), math.sin(rad)
            rx = px_local * cos_a - py_local * sin_a
            ry = px_local * sin_a + py_local * cos_a
            off_x = rot_img.width * 0.5 + rx
            off_y = rot_img.height * 0.5 + ry
            if len(self._rot_limb_cache) >= 512:
                self._rot_limb_cache.clear()
            cached = (rot_img, off_x, off_y)
            self._rot_limb_cache[ck] = cached
        rot_img, off_x, off_y = cached
        self._paste_rgba(canvas, rot_img, anchor_x - off_x, anchor_y - off_y)

    def _draw_articulated_unit(
        self,
        canvas: Any,
        unit_id: str,
        owner: int,
        cx: float,
        ground_y: float,
        air_off: float,
        gait_dy: float,
        phase: float,
        u_state: str,
        status: str,
        attack_prog: float | None,
        base_h: float,
    ) -> tuple[float, float] | None:
        """Rend une unité articulée (5 membres) et retourne (top_y, bar_max_w), ou None si pas de rig."""
        parts = self._get_rig_parts(unit_id, owner, base_h)
        if parts is None:
            return None

        torso = parts["torso"]
        arm_front = parts["arm_front"]
        arm_back = parts["arm_back"]
        leg_front = parts["leg_front"]
        leg_back = parts["leg_back"]
        tw, th = torso.size
        is_p2 = owner == 2
        dir_sign = -1.0 if is_p2 else 1.0

        # Calcul des angles articulaires selon l'état
        leg_f_ang = 0.0
        leg_b_ang = 0.0
        arm_f_ang = 0.0
        arm_b_ang = 0.0
        torso_ang = 0.0
        if status == "running":
            if unit_id in ("iron_man", "mandalorien"):
                s = math.sin(phase)
                arm_f_ang = s * 10.0 * dir_sign
                arm_b_ang = -s * 12.0 * dir_sign
                torso_ang = dir_sign * (4.0 + math.cos(phase) * 2.5)
                leg_f_ang = -dir_sign * (8.0 + s * 5.0)
                leg_b_ang = -dir_sign * (6.0 - s * 5.0)
            elif u_state == "moving":
                s = math.sin(phase)
                leg_f_ang = s * 25.0
                leg_b_ang = -s * 25.0
                arm_f_ang = -s * 18.0
                arm_b_ang = s * 16.0
                torso_ang = s * 3.0 * dir_sign
            elif u_state == "attacking":
                prog = 0.5 if attack_prog is None else max(0.0, min(1.0, attack_prog))
                swing = math.sin(prog * math.pi)
                arm_f_ang = dir_sign * (28.0 - 76.0 * swing)
                arm_b_ang = dir_sign * (12.0 * swing)
                torso_ang = -dir_sign * (8.0 * swing)
                leg_f_ang = 10.0 * dir_sign
                leg_b_ang = -10.0 * dir_sign

        leg_h = max(leg_front.height, leg_back.height)
        total_h = th + leg_h * 0.62
        tx = cx - tw * 0.5
        ty = max(4.0, ground_y - air_off + gait_dy - total_h)

        # Points d'attache sur le torse (miroir auto pour J2)
        def _ax(rel_x: float) -> float:
            rx = (1.0 - rel_x) if is_p2 else rel_x
            return tx + tw * rx

        ab_anc = (_ax(0.20), ty + th * 0.36)
        af_anc = (_ax(0.80), ty + th * 0.34)
        lb_anc = (_ax(0.38), ty + th * 0.84)
        lf_anc = (_ax(0.62), ty + th * 0.84)
        ab_piv = (0.25 if is_p2 else 0.75, 0.16)
        af_piv = (0.75 if is_p2 else 0.25, 0.16)

        leg_piv = (0.5, 0.14)

        # Ordre de dessin 2D : arrière -> torse -> avant
        self._paste_rotated_limb(canvas, arm_back, ab_anc[0], ab_anc[1], ab_piv[0], ab_piv[1], arm_b_ang)
        self._paste_rotated_limb(canvas, leg_back, lb_anc[0], lb_anc[1], leg_piv[0], leg_piv[1], leg_b_ang)
        self._paste_rotated_limb(canvas, torso, tx + tw * 0.5, ty + th * 0.5, 0.5, 0.5, torso_ang)
        self._paste_rotated_limb(canvas, leg_front, lf_anc[0], lf_anc[1], leg_piv[0], leg_piv[1], leg_f_ang)
        self._paste_rotated_limb(canvas, arm_front, af_anc[0], af_anc[1], af_piv[0], af_piv[1], arm_f_ang)

        return ty, max(20.0, min(42.0, tw * 0.72))

    def _paste_rgba(self, canvas: Any, img: Any, x: float, y: float) -> None:
        ix = int(round(x))
        iy = int(round(y))
        if ix >= CANVAS_W or iy >= self._canvas_h or ix + img.width <= 0 or iy + img.height <= 0:
            return
        canvas.paste(img, (ix, iy), img)

    def _ensure_canvas_height(self, target_w: float, target_h: float, bg_age: int = 1) -> tuple[int, int]:
        """Adapte la hauteur et le fond d'âge (max J1/J2) du canvas pour un plein écran dynamique."""
        clamped_age = max(1, min(5, int(bg_age)))
        if clamped_age != self._current_bg_age and clamped_age in self._bg_srcs_492:
            self._current_bg_age = clamped_age
            self._bg_src_492 = self._bg_srcs_492[clamped_age]
            self._bg_base = None
        if self._bg_src_492 is None:
            return (CANVAS_H, 0)
        if target_w <= 0 or target_h <= 0:
            desired_h = CANVAS_H
        else:
            desired_h = int(round(CANVAS_W * (float(target_h) / float(target_w))))
            desired_h = max(420, min(640, desired_h))
            desired_h += desired_h % 2
        if desired_h == self._canvas_h and self._bg_base is not None:
            return (self._canvas_h, self._bg_offset_y)

        if desired_h == CANVAS_H:
            self._bg_base = self._bg_src_492.copy()
            top_ext = 0
        elif desired_h > CANVAS_H:
            extra = desired_h - CANVAS_H
            top_ext = int(round(extra * 0.56))
            bot_ext = extra - top_ext
            out = Image.new("RGB", (CANVAS_W, desired_h))
            sky_band = self._bg_src_492.crop((0, 0, CANVAS_W, 90)).resize(
                (CANVAS_W, 90 + top_ext), Image.Resampling.BILINEAR
            )
            mid_band = self._bg_src_492.crop((0, 90, CANVAS_W, 422))
            bot_band = self._bg_src_492.crop((0, 422, CANVAS_W, CANVAS_H)).resize(
                (CANVAS_W, 70 + bot_ext), Image.Resampling.BILINEAR
            )
            out.paste(sky_band, (0, 0))
            out.paste(mid_band, (0, 90 + top_ext))
            out.paste(bot_band, (0, 422 + top_ext))
            self._bg_base = out
        else:
            trim = CANVAS_H - desired_h
            top_trim = int(round(trim * 0.65))
            self._bg_base = self._bg_src_492.crop((0, top_trim, CANVAS_W, top_trim + desired_h))
            top_ext = -top_trim

        self._canvas_h = desired_h
        self._bg_offset_y = top_ext
        self._terrain_with_farms = None
        self._drawn_farms.clear()
        self._terrain_with_structures = None
        self._structures_base_key = None
        self._drawn_turrets.clear()
        self._back_sig = None
        return (self._canvas_h, self._bg_offset_y)

    def _compute_back_sig(
        self,
        p1: dict[str, Any],
        p2: dict[str, Any],
        status: str,
        active_spells: list[dict[str, Any]],
    ) -> tuple[Any, ...]:
        p1_b = p1.get("buildings", {}) if isinstance(p1.get("buildings"), dict) else {}
        p2_b = p2.get("buildings", {}) if isinstance(p2.get("buildings"), dict) else {}
        p1_built = tuple(sorted(str(k) for k, v in p1_b.items() if int(v or 0) > 0))
        p2_built = tuple(sorted(str(k) for k, v in p2_b.items() if int(v or 0) > 0))
        ambient_spells = tuple(
            sorted(
                str(sp.get("id", ""))
                for sp in active_spells
                if str(sp.get("id", ""))
                in ("eruption_volcan", "potion_magique", "foudre_gandalf", "frappe_thor", "etoile_mort")
            )
        )
        p1_age = max(1, min(5, int(p1.get("age", 1))))
        p2_age = max(1, min(5, int(p2.get("age", 1))))
        highest_age = max(p1_age, p2_age)
        p1_low = int(p1.get("hp", 1000)) < max(1, int(p1.get("max_hp", 1000))) * 0.5
        p2_low = int(p2.get("hp", 1000)) < max(1, int(p2.get("max_hp", 1000))) * 0.5
        return (
            self._canvas_h,
            highest_age,
            status in ("p1_win", "p2_win"),
            ambient_spells,
            p1_low,
            p2_low,
            p1_age,
            tuple(p1.get("turret_slots") or p1.get("turrets") or []),
            p1_built,
            p2_age,
            tuple(p2.get("turret_slots") or p2.get("turrets") or []),
            p2_built,
        )

    @staticmethod
    def _compute_hud_sig(
        p1: dict[str, Any],
        p2: dict[str, Any],
        status: str,
        elapsed_sec: int,
        paused: bool,
    ) -> tuple[Any, ...]:
        return (
            status,
            int(elapsed_sec),
            bool(paused),
            int(p1.get("hp", 1000)),
            int(p1.get("max_hp", 1000)),
            int(p1.get("age", 1)),
            int(p2.get("hp", 1000)),
            int(p2.get("max_hp", 1000)),
            int(p2.get("age", 1)),
        )

    def _get_terrain_with_farms(
        self,
        p1: dict[str, Any],
        p2: dict[str, Any],
        farm_order: list[str],
        lane_y: float,
    ) -> Any:
        """Incruste chaque bâtiment économique une seule fois dans le décor de colline en cache."""
        # Emplacements calibrés sur les collines vertes (hors emprise HDV et route)
        if self._current_bg_age == 5:
            # 6 plateformes métalliques dédiées (2 niveaux x 3 slots) sur le fond Star Wars
            fixed_slots: dict[str, tuple[float, float, float]] = {
                "ferme_clics": (236.0, 221.0, 56.0),
                "mine_or_avancee": (292.0, 221.0, 50.0),
                "banque_clan": (349.0, 221.0, 50.0),
                "cabane_ouvrier": (238.0, 283.0, 48.0),
                "mine_or_1": (298.0, 283.0, 48.0),
                "tresorerie_imperiale": (360.0, 283.0, 46.0),
            }
        else:
            fixed_slots = {
                "ferme_clics": (228.0, 238.0, 56.0),
                "banque_clan": (278.0, 252.0, 44.0),
                "cabane_ouvrier": (218.0, 294.0, 44.0),
                "mine_or_1": (276.0, 308.0, 44.0),
                "mine_or_avancee": (336.0, 286.0, 46.0),
                "tresorerie_imperiale": (382.0, 304.0, 44.0),
            }
        fallback_slots = tuple(fixed_slots.values())

        desired_list: list[tuple[int, str, int]] = []
        for pid, bdata in ((1, p1), (2, p2)):
            age_lvl = max(1, min(5, int(bdata.get("age", 1))))
            raw_blds = bdata.get("buildings", {})
            if not isinstance(raw_blds, dict):
                continue
            ordered = [b for b in farm_order if int(raw_blds.get(b, 0) or 0) > 0]
            for extra_b in sorted(raw_blds.keys()):
                if extra_b not in ordered and int(raw_blds.get(extra_b, 0) or 0) > 0:
                    ordered.append(str(extra_b))
            for b_id in ordered:
                desired_list.append((pid, b_id, age_lvl))

        desired_set = set(desired_list)
        if self._terrain_with_farms is None or not self._drawn_farms.issubset(desired_set):
            self._terrain_with_farms = self._bg_base.copy()
            self._drawn_farms.clear()

        missing = [item for item in desired_list if item not in self._drawn_farms]
        if not missing:
            return self._terrain_with_farms

        terrain = self._terrain_with_farms
        t_draw = ImageDraw.Draw(terrain, "RGBA")
        # Dessiner d'abord les rangées du haut (base_y plus petit) pour le recouvrement naturel
        slot_by_order = {b: idx for idx, b in enumerate(farm_order)}
        placed: list[tuple[float, int, str, int, float, float, float]] = []
        for pid, b_id, age_lvl in missing:
            age_slots = FARM_SLOTS_BY_AGE.get(age_lvl, fixed_slots)
            if b_id in age_slots:
                cx_p1, base_y, target_h = age_slots[b_id]
            elif b_id in fixed_slots:
                cx_p1, base_y, target_h = fixed_slots[b_id]
            else:
                idx = slot_by_order.get(b_id, 0) % len(fallback_slots)
                cx_p1, base_y, target_h = fallback_slots[idx]
            base_y = base_y + self._bg_offset_y
            placed.append((base_y, pid, b_id, age_lvl, cx_p1, base_y, target_h))
        placed.sort(key=lambda it: it[0])

        for _by, pid, b_id, age_lvl, cx_p1, base_y, target_h in placed:
            age_key = f"farm_{b_id}_age_{age_lvl}_p{pid}"
            f_img = self._get_scaled(age_key, target_h)
            if f_img is None:
                f_img = self._get_scaled(f"farm_{b_id}_p{pid}", target_h)
            if f_img is None:
                self._drawn_farms.add((pid, b_id, age_lvl))
                continue
            f_img = self._harmonize_team(f_img, is_p2=False)
            cx = cx_p1 if pid == 1 else (CANVAS_W - cx_p1)
            fx = cx - f_img.width * 0.5
            fy = min(lane_y - 12.0, base_y) - f_img.height
            # Ombre de contact douce fondue dans le sol selon l'ère
            shadow_col = (14, 18, 28, 120) if age_lvl >= 4 else (24, 38, 18, 95)
            t_draw.ellipse(
                (fx + f_img.width * 0.12, base_y - 5.0, fx + f_img.width * 0.88, base_y + 3.0),
                fill=shadow_col,
            )
            self._paste_rgba(terrain, f_img, fx, fy)
            # Détails d'ancrage au pied du bâtiment adaptés à l'âge du joueur
            self._draw_ground_anchors(t_draw, fx, f_img.width, base_y, age_lvl)
            self._drawn_farms.add((pid, b_id, age_lvl))

        return terrain

    def _get_hdv_parapet_cutout(
        self,
        hdv_img: Any,
        age_lvl: int,
        pid: int,
        s_idx: int,
        fg_box: tuple[float, float, float, float],
    ) -> tuple[Any, int, int] | None:
        """Extrait et met en cache la découpe avant-plan de rempart/créneau depuis le sprite HDV."""
        if hdv_img is None:
            return None
        hw, hh = hdv_img.size
        ck = (age_lvl, pid, s_idx, hw, hh)
        cached = self._hdv_fg_cache.get(ck)
        if cached is not None:
            return cached

        nx0, ny0, nx1, ny1 = fg_box
        if pid == 2:
            nx0, nx1 = 1.0 - nx1, 1.0 - nx0

        px0 = max(0, min(hw - 2, int(round(nx0 * hw))))
        py0 = max(0, min(hh - 2, int(round(ny0 * hh))))
        px1 = max(px0 + 2, min(hw, int(round(nx1 * hw))))
        py1 = max(py0 + 2, min(hh, int(round(ny1 * hh))))

        cut = hdv_img.crop((px0, py0, px1, py1)).convert("RGBA")
        if np is not None:
            arr = np.array(cut, dtype=np.float32)
            ch, cw, _ = arr.shape
            alpha = arr[:, :, 3]
            feather_top = min(4, ch // 3)
            if feather_top > 0:
                alpha[:feather_top, :] *= np.linspace(0.15, 1.0, feather_top, dtype=np.float32)[:, None]
            feather_side = min(4, cw // 5)
            if feather_side > 0:
                ramp_l = np.linspace(0.25, 1.0, feather_side, dtype=np.float32)[None, :]
                alpha[:, :feather_side] *= ramp_l
                alpha[:, -feather_side:] *= ramp_l[:, ::-1]
            arr[:, :, 3] = np.clip(alpha, 0.0, 255.0)
            cut = Image.fromarray(arr.astype(np.uint8), mode="RGBA")

        res = (cut, px0, py0)
        self._hdv_fg_cache[ck] = res
        return res

    def _bake_turret_onto_terrain(
        self,
        terrain: Any,
        t_draw: Any,
        pid: int,
        pkey: str,
        age_lvl: int,
        hdv_img: Any,
        s_idx: int,
        t_id: str,
        hx: float,
        hy: float,
        h_w: float,
        h_h: float,
        lane_y: float,
    ) -> tuple[float, float, int, int, bool] | None:
        """Incruste une tourelle sur son socket d'Âge (sol ou derrière le créneau/rempart réel)."""
        t_key = f"{pkey}:{s_idx}"
        age_sockets = HDV_TURRET_SOCKETS.get(age_lvl, HDV_TURRET_SOCKETS[2])
        if s_idx < len(age_sockets):
            spec = age_sockets[s_idx]
            is_high = bool(spec.get("is_high", False))
            target_h = float(spec.get("target_h", 50.0))
            if is_high:
                rx = float(spec["rx"])
                ry = float(spec["ry"])
                cx_t = hx + ((1.0 - rx) if pid == 2 else rx) * h_w
                base_y_t = hy + ry * h_h
                fg_box = spec.get("fg_box")
            else:
                off_x = float(spec.get("offset_x", 14.0))
                cx_t = (hx + h_w + off_x) if pid == 1 else (hx - off_x)
                base_y_t = lane_y + 5.0
                fg_box = None
        else:
            is_high = False
            target_h = 56.0
            off_x = 14.0 + s_idx * 26.0
            cx_t = (hx + h_w + off_x) if pid == 1 else (hx - off_x)
            base_y_t = lane_y + 6.0
            fg_box = None

        t_img = self._get_scaled(f"turret_{t_id}_p{pid}", target_h)
        if t_img is None:
            return None
        t_img = self._harmonize_team(t_img, is_p2=False)

        ix = max(2.0, min(CANVAS_W - t_img.width - 2.0, cx_t - t_img.width * 0.5))
        iy = max(4.0, min(self._canvas_h - t_img.height - 2.0, base_y_t - t_img.height))
        tw_px, th_px = t_img.width, t_img.height

        if is_high:
            # 1. Ombre portée douce à l'intérieur de l'encastrement de tour/rempart
            t_draw.ellipse(
                (ix + tw_px * 0.14, base_y_t - 7.0, ix + tw_px * 0.86, base_y_t + 3.0),
                fill=(12, 14, 20, 145),
            )
            # 2. Tourelle positionnée dans l'encastrement
            self._paste_rgba(terrain, t_img, ix, iy)
            # 3. Masque avant-plan réel du créneau/rempart extrait du sprite HDV (effet pré-assemblé)
            if fg_box is not None and hdv_img is not None:
                cut_res = self._get_hdv_parapet_cutout(hdv_img, age_lvl, pid, s_idx, fg_box)
                if cut_res is not None:
                    cut_img, off_x, off_y = cut_res
                    self._paste_rgba(terrain, cut_img, hx + off_x, hy + off_y)
        else:
            # Défense au sol : ombre de contact douce + cailloux et brins d'herbe au pied
            t_draw.ellipse(
                (ix + 6.0, base_y_t - 5.0, ix + tw_px - 6.0, base_y_t + 4.0),
                fill=(18, 22, 14, 125),
            )
            self._paste_rgba(terrain, t_img, ix, iy)
            for k, rel in enumerate((0.20, 0.48, 0.78)):
                gx = ix + tw_px * rel
                gy = base_y_t + (k % 2) * 1.5
                t_draw.ellipse((gx - 4.0, gy - 1.0, gx + 2.0, gy + 2.5), fill=(116, 112, 100, 210))
                t_draw.polygon([(gx - 2, gy + 2), (gx + 1, gy - 4), (gx + 4, gy + 2)], fill=(72, 128, 48, 225))

        self._static_turret_centers[t_key] = (t_id, ix + tw_px * 0.5, iy + th_px * 0.48)
        self._static_turret_boxes[t_key] = (ix, iy, tw_px, th_px)
        return (ix, iy, tw_px, th_px, is_high)

    def _refresh_fg_strip_from_structures(self, lane_y: float) -> None:
        """Met à jour la bande de premier plan (herbes/cailloux aux pieds des HDV et tourelles au sol)."""
        fg_y0 = max(0, int(lane_y + 4))
        fg_h = max(24, min(self._canvas_h - fg_y0, 28))
        fg_strip = Image.new("RGBA", (CANVAS_W, fg_h), (0, 0, 0, 0))
        hdv_items: list[tuple[Any, float, float, int, float]] = []
        for pid, (hx, hy, hw, _hh) in self._cached_hdv_boxes.items():
            # Seule la largeur hw est utilisée par _draw_foreground_tufts
            hdv_items.append((hw, hx, hy, pid, 1.0))
        self._draw_foreground_tufts(fg_strip, hdv_items, lane_y - fg_y0)
        self._static_fg_strip = fg_strip
        self._static_fg_y = fg_y0

    def _get_terrain_with_structures(
        self,
        p1: dict[str, Any],
        p2: dict[str, Any],
        farm_order: list[str],
        lane_y: float,
    ) -> Any:
        """Incruste HDV et tourelles dans le décor une seule fois (incrémental si ajout de tourelle)."""
        terrain_farms = self._get_terrain_with_farms(p1, p2, farm_order, lane_y)
        p1_age = max(1, min(5, int(p1.get("age", 1))))
        p2_age = max(1, min(5, int(p2.get("age", 1))))

        desired_turrets: dict[str, tuple[int, int, str]] = {}
        for pid, pkey, bdata in ((1, "p1", p1), (2, "p2", p2)):
            raw_slots = bdata.get("turret_slots")
            slot_list = list(raw_slots) if isinstance(raw_slots, list) else list(bdata.get("turrets", []))
            for s_idx, t_id in enumerate(slot_list):
                if t_id:
                    desired_turrets[f"{pkey}:{s_idx}"] = (pid, s_idx, str(t_id))

        base_key = (id(terrain_farms), tuple(sorted(self._drawn_farms)), p1_age, p2_age)
        all_kept = all(
            k in desired_turrets and desired_turrets[k][2] == tid
            for k, tid in self._drawn_turrets.items()
        )

        # Cas 1 : terrain, fermes et âges inchangés, aucune tourelle supprimée/remplacée
        if (
            self._terrain_with_structures is not None
            and self._structures_base_key == base_key
            and all_kept
        ):
            missing_turrets = [
                (t_key, info)
                for t_key, info in desired_turrets.items()
                if t_key not in self._drawn_turrets
            ]
            if not missing_turrets:
                return self._terrain_with_structures

            terrain = self._terrain_with_structures
            t_draw = ImageDraw.Draw(terrain, "RGBA")
            need_fg = False
            for t_key, (pid, s_idx, t_id) in missing_turrets:
                age_lvl = p1_age if pid == 1 else p2_age
                if age_lvl in self._base_rigs:
                    self._drawn_turrets[t_key] = t_id
                    continue
                hx, hy, h_w_i, h_h_i = self._cached_hdv_boxes.get(pid, (7.0, lane_y - 110.0, 108, 126))
                pkey = f"p{pid}"
                hdv_img = self._cached_hdv_imgs.get(pid)
                res = self._bake_turret_onto_terrain(
                    terrain, t_draw, pid, pkey, age_lvl, hdv_img, s_idx, t_id, hx, hy, float(h_w_i), float(h_h_i), lane_y
                )
                self._drawn_turrets[t_key] = t_id
                if res is not None and not res[4]:
                    need_fg = True
            if need_fg:
                self._refresh_fg_strip_from_structures(lane_y)
            return terrain

        # Cas 2 : reconstruction propre depuis terrain_farms (init, nouvelle ferme, passage d'Âge ou reset)
        terrain = terrain_farms.copy()
        t_draw = ImageDraw.Draw(terrain, "RGBA")
        self._drawn_turrets.clear()
        self._cached_hdv_boxes.clear()
        self._cached_hdv_imgs.clear()
        self._static_turret_centers = {}
        self._static_turret_boxes = {}

        for pid, pkey, age_lvl in ((1, "p1", p1_age), (2, "p2", p2_age)):
            if age_lvl in self._base_rigs:
                b_w = int(round(self._base_rigs[age_lvl].ref_width * BASE_RIG_SCALE))
                b_h = int(round(self._base_rigs[age_lvl].ref_height * BASE_RIG_SCALE))
                base_line_y = lane_y + 14.0
                root_x = 96.0 if pid == 1 else (CANVAS_W - 96.0)
                hx = root_x - b_w * 0.5
                hy = base_line_y - self._base_rigs[age_lvl].ref_ground_y * BASE_RIG_SCALE
                self._cached_hdv_boxes[pid] = (hx, hy, b_w, b_h)
                self._cached_hdv_imgs[pid] = None
                for t_key, (t_pid, _s_idx, t_id) in desired_turrets.items():
                    if t_pid == pid:
                        self._drawn_turrets[t_key] = t_id
                continue

            hdv_img = self._get_scaled(f"hdv_age_{age_lvl}_p{pid}", 206.0, max_w=186.0)
            if hdv_img is not None:
                hdv_img = self._harmonize_team(hdv_img, is_p2=False)
                hx = 6.0 if pid == 1 else (CANVAS_W - hdv_img.width - 6.0)
                base_line_y = lane_y + 14.0
                hy = max(4.0, base_line_y - hdv_img.height)
                h_w = float(hdv_img.width)
                h_h = float(hdv_img.height)
                self._cached_hdv_boxes[pid] = (hx, hy, hdv_img.width, hdv_img.height)
                self._cached_hdv_imgs[pid] = hdv_img
                # Ombre de contact linéaire et plate le long de la fondation horizontale (zéro flottement)
                t_draw.rounded_rectangle(
                    (hx + 2.0, base_line_y - 3.0, hx + h_w - 2.0, base_line_y + 3.5),
                    radius=3,
                    fill=(24, 22, 16, 130),
                )
                self._paste_rgba(terrain, hdv_img, hx, hy)
            else:
                h_w, h_h = 108.0, 126.0
                hx = 6.0 if pid == 1 else (CANVAS_W - h_w - 6.0)
                hy = lane_y + 14.0 - h_h
                self._cached_hdv_boxes[pid] = (hx, hy, int(h_w), int(h_h))
                self._cached_hdv_imgs[pid] = None

            for t_key, (t_pid, s_idx, t_id) in desired_turrets.items():
                if t_pid != pid:
                    continue
                self._bake_turret_onto_terrain(
                    terrain, t_draw, pid, pkey, age_lvl, hdv_img, s_idx, t_id, hx, hy, h_w, h_h, lane_y
                )
                self._drawn_turrets[t_key] = t_id

        self._terrain_with_structures = terrain
        self._structures_base_key = base_key
        self._refresh_fg_strip_from_structures(lane_y)
        return terrain

    def _rebuild_back_layer(
        self,
        p1: dict[str, Any],
        p2: dict[str, Any],
        status: str,
        active_spells: list[dict[str, Any]],
        farm_order: list[str],
        lane_y: float,
    ) -> None:
        """Construit et met en cache le décor statique + structures sans recréer le HUD chaque seconde."""
        back = self._get_terrain_with_structures(p1, p2, farm_order, lane_y).copy()
        back_draw = ImageDraw.Draw(back, "RGBA")

        ch = self._canvas_h
        for sp in active_spells:
            sp_id = str(sp.get("id", ""))
            if sp_id in ("foudre_gandalf", "frappe_thor"):
                back_draw.rectangle((0, 0, CANVAS_W, ch), fill=(30, 80, 145, 44))
            elif sp_id == "eruption_volcan":
                back_draw.rectangle((0, 0, CANVAS_W, ch), fill=(120, 28, 18, 48))
            elif sp_id == "potion_magique":
                back_draw.rectangle((0, 0, CANVAS_W, ch), fill=(30, 110, 60, 32))
            elif sp_id == "etoile_mort":
                back_draw.rectangle((0, 0, CANVAS_W, ch), fill=(10, 46, 22, 56))
        if status in ("p1_win", "p2_win"):
            back_draw.rectangle((0, 0, CANVAS_W, ch), fill=(10, 14, 22, 62))

        hdv_smoke: list[tuple[float, float, int, int]] = []
        for pid, bdata in ((1, p1), (2, p2)):
            hp_val = max(0, int(bdata.get("hp", 1000)))
            max_hp = max(1, int(bdata.get("max_hp", 1000)))
            if hp_val / float(max_hp) < 0.5 and pid in self._cached_hdv_boxes:
                hdv_smoke.append(self._cached_hdv_boxes[pid])

        self._static_back_rgba = back.convert("RGB")
        self._static_hdv_smoke = hdv_smoke

    def _draw_animated_bases(
        self,
        canvas: Any,
        dyn_draw: Any,
        p1: dict[str, Any],
        p2: dict[str, Any],
        units: list[dict[str, Any]],
        firing_turrets: set[str],
        status: str,
        paused: bool,
        world_seq: int,
        lane_y: float,
    ) -> None:
        """Rend les bases squelettiques HD CGI (Âge 1 Jurassic & Âge 2 Gaulois) et leurs tourelles."""
        if not self._base_rigs:
            return
        advance = (world_seq != self._base_last_seq) and (not paused)
        self._base_last_seq = world_seq
        base_line_y = lane_y + 14.0

        for pid, pkey, bdata in ((1, "p1", p1), (2, "p2", p2)):
            age_lvl = max(1, min(5, int(bdata.get("age", 1))))
            base_rig = self._base_rigs.get(age_lvl)
            if base_rig is None:
                continue

            st = self._base_anim_state[pid]
            cur_hp = int(bdata.get("hp", 1000))
            cur_uids = {str(u["id"]) for u in units if int(u.get("owner", 0)) == pid}
            prev_hp = st["last_hp"]
            prev_uids: set[str] = st["last_uids"]
            hp_dropped = (prev_hp is not None) and (cur_hp < prev_hp)
            unit_spawned = bool(prev_uids) and bool(cur_uids - prev_uids)
            if (not prev_uids) and bool(cur_uids) and status == "running":
                unit_spawned = True
            turret_fired = any(tk.startswith(f"{pkey}:") for tk in firing_turrets)

            st["last_hp"] = cur_hp
            st["last_uids"] = cur_uids

            override_anim = bdata.get("anim_state")
            if isinstance(override_anim, str) and override_anim in base_rig.animations:
                anim_name = override_anim
                frame_val = float(bdata.get("anim_frame", 0.0))
            else:
                if hp_dropped:
                    st["anim"] = "damaged"
                    st["frame"] = 0.0
                elif unit_spawned and st["anim"] != "damaged":
                    st["anim"] = "spawning"
                    st["frame"] = 0.0
                elif turret_fired and st["anim"] == "idle":
                    st["anim"] = "attacking"
                    st["frame"] = 0.0
                elif advance:
                    st["frame"] += 1.0
                    cur_anim = str(st["anim"])
                    f_cnt = len(base_rig.animations.get(cur_anim, base_rig.animations["idle"])["keyframes"])
                    if cur_anim == "idle":
                        st["frame"] = st["frame"] % f_cnt
                    elif st["frame"] >= f_cnt:
                        st["anim"] = "idle"
                        st["frame"] = 0.0
                anim_name = str(st["anim"])
                frame_val = float(st["frame"])

            b_img, lrx, lgy, _ = base_rig.render_sprite(
                anim_name, frame_val, scale=BASE_RIG_SCALE, owner=pid
            )
            root_x = 96.0 if pid == 1 else (CANVAS_W - 96.0)
            ix = root_x - lrx
            iy = base_line_y - lgy
            self._paste_rgba(canvas, b_img, ix, iy)

            # Tourelles achetées par le joueur superposées proprement sur la base animée
            raw_slots = bdata.get("turret_slots")
            slot_list = list(raw_slots) if isinstance(raw_slots, list) else list(bdata.get("turrets", []))
            hx, hy, h_w, h_h = ix, iy, float(b_img.width), float(b_img.height)
            age_sockets = HDV_TURRET_SOCKETS.get(age_lvl, HDV_TURRET_SOCKETS[2])
            for s_idx, t_id in enumerate(slot_list):
                if not t_id:
                    continue
                t_key = f"{pkey}:{s_idx}"
                spec = age_sockets[s_idx] if s_idx < len(age_sockets) else {"is_high": True, "rx": 0.5, "ry": 0.45, "target_h": 38.0}
                target_h = float(spec.get("target_h", 38.0))
                t_img = self._get_scaled(f"turret_{t_id}_p{pid}", target_h)
                if t_img is None:
                    continue
                rx = float(spec.get("rx", 0.5))
                ry = float(spec.get("ry", 0.5))
                cx_t = hx + ((1.0 - rx) if pid == 2 else rx) * h_w
                base_y_t = hy + ry * h_h
                tx = max(2.0, min(CANVAS_W - t_img.width - 2.0, cx_t - t_img.width * 0.5))
                ty = max(4.0, min(self._canvas_h - t_img.height - 2.0, base_y_t - t_img.height))
                self._paste_rgba(canvas, t_img, tx, ty)
                self._static_turret_centers[t_key] = (str(t_id), tx + t_img.width * 0.5, ty + t_img.height * 0.48)
                self._static_turret_boxes[t_key] = (tx, ty, t_img.width, t_img.height)

    def _rebuild_hud_strip(
        self,
        p1: dict[str, Any],
        p2: dict[str, Any],
        status: str,
        elapsed_sec: int,
        paused: bool,
        ages_by_level: dict[int, dict[str, Any]],
    ) -> None:
        hud_strip = Image.new("RGBA", (CANVAS_W, 60), (0, 0, 0, 0))
        self._draw_medieval_hud(hud_strip, p1, p2, status, elapsed_sec, paused, ages_by_level)
        self._static_hud_strip = hud_strip

    def render_webp_b64(
        self,
        world_state: dict[str, Any],
        world_seq: int,
        farm_order: list[str],
        units_cfg: dict[str, dict[str, Any]],
        ages_by_level: dict[int, dict[str, Any]] | None = None,
        target_w: float = 0.0,
        target_h: float = 0.0,
    ) -> bytes:
        """Rend la scène 2D en 6 couches (cache séparé fond/HUD + plein écran sans bandes noires) en WebP base64."""
        if not self._available or self._bg_base is None:
            return b""

        bases = world_state.get("bases", {})
        p1 = bases.get("p1", {"hp": 1000, "max_hp": 1000, "age": 1})
        p2 = bases.get("p2", {"hp": 1000, "max_hp": 1000, "age": 1})
        highest_age = max(1, min(5, max(int(p1.get("age", 1)), int(p2.get("age", 1)))))
        self._ensure_canvas_height(target_w, target_h, bg_age=highest_age)
        lane_left = CANVAS_W * 0.145
        lane_right = CANVAS_W * 0.855
        lane_w = lane_right - lane_left
        lane_y = CANVAS_H * 0.70 + self._bg_offset_y

        status = str(world_state.get("match_status", "waiting"))
        elapsed_sec = int(world_state.get("elapsed_sec", 0))
        paused = bool(world_state.get("paused", False))
        active_spells = [sp for sp in world_state.get("active_spells", []) if isinstance(sp, dict)]

        back_sig = self._compute_back_sig(p1, p2, status, active_spells)
        if back_sig != self._back_sig or self._static_back_rgba is None:
            self._rebuild_back_layer(p1, p2, status, active_spells, farm_order, lane_y)
            self._back_sig = back_sig

        hud_sig = self._compute_hud_sig(p1, p2, status, elapsed_sec, paused)
        if hud_sig != self._hud_sig or self._static_hud_strip is None:
            self._rebuild_hud_strip(p1, p2, status, elapsed_sec, paused, ages_by_level or {})
            self._hud_sig = hud_sig

        canvas = self._static_back_rgba.copy()
        dyn_draw = ImageDraw.Draw(canvas, "RGBA")
        turret_centers = self._static_turret_centers

        # Attaques, élans de mêlée & flashs de tir
        attacks = [a for a in world_state.get("attacks", []) if isinstance(a, dict) and a.get("id")]
        melee_lunge: dict[str, float] = {}
        attack_prog_by_uid: dict[str, float] = {}
        firing_turrets: set[str] = set()
        for atk in attacks:
            a_type = str(atk.get("type", ""))
            prog = max(0.0, min(1.0, float(atk.get("progress", 0.0))))
            if a_type in ("melee", "ranged") and atk.get("source_uid"):
                suid = str(atk["source_uid"])
                attack_prog_by_uid[suid] = prog
                if a_type == "melee":
                    sign = 1.0 if int(atk.get("owner", 1)) == 1 else -1.0
                    melee_lunge[suid] = sign * math.sin(prog * math.pi) * 9.0
            elif a_type.startswith("turret"):
                if prog < 0.25:
                    raw_slot = atk.get("turret_slot")
                    slot = int(raw_slot if raw_slot is not None else atk.get("slot", 0))
                    firing_turrets.add(f"p{int(atk.get('owner', 1))}:{slot}")

        # Couche 3b : Bases animées HD CGI (Âge 1 Jurassic Park & Âge 2 Village Gaulois)
        units = [u for u in world_state.get("units", []) if isinstance(u, dict) and "id" in u]
        self._draw_animated_bases(
            canvas, dyn_draw, p1, p2, units, firing_turrets, status, paused, world_seq, lane_y
        )

        # Couche 4 : Unités triées par profondeur Y + ombres de contact + poussière (direct sur canvas)
        unit_render_list: list[tuple[float, dict[str, Any], float, float, float, float, float, float]] = []
        for u in units:
            uid = str(u["id"])
            u_type = str(u.get("type", "velociraptor"))
            u_state = str(u.get("state", "moving"))
            x_norm = max(0.0, min(1.0, float(u.get("x", 0.0))))
            cfg = units_cfg.get(u_type, {})
            is_air = bool(u.get("is_air", cfg.get("is_air", False)))

            uid_hash = sum((i + 1) * ord(ch) for i, ch in enumerate(uid))
            depth_y = ((uid_hash % 17) - 8) * 0.85
            is_skeletal = u_type in self._skeletal_rigs
            lunge_dx = 0.0 if is_skeletal else melee_lunge.get(uid, 0.0)

            freq, amp, max_rot, max_sq = UNIT_ANIM_SPECS.get(u_type, (0.45, 3.5, 4.0, 0.04))
            gait_dy = 0.0
            rot_deg = 0.0
            squash = 0.0
            phase = (world_seq * freq + (uid_hash % 13) * 0.45) if is_air else (x_norm * 135.0 + (uid_hash % 13) * 0.45)
            if status == "running" and not is_skeletal:
                if u_state == "moving":
                    sin_p = math.sin(phase)
                    gait_dy = (sin_p * amp) if is_air else (-abs(sin_p) * amp)
                    rot_deg = sin_p * max_rot
                    squash = (1.0 - abs(sin_p)) * max_sq
                elif u_state == "attacking":
                    gait_dy = -abs(lunge_dx) * 0.35
                    sign = 1.0 if int(u.get("owner", 1)) == 1 else -1.0
                    rot_deg = -sign * (abs(lunge_dx) * 0.9)
                    squash = 0.04 if abs(lunge_dx) > 2.0 else 0.0

            cx = lane_left + x_norm * lane_w + lunge_dx
            ground_y = lane_y + 4.0 + depth_y
            sort_key = (ground_y + 200.0) if is_air else ground_y
            unit_render_list.append((sort_key, u, cx, ground_y, gait_dy, rot_deg, squash, phase))

            owner = int(u.get("owner", 1))
            base_h = UNIT_SPRITE_HEIGHTS.get(u_type, 44.0)
            air_off = 54.0 if is_air else 0.0
            lift = (air_off - gait_dy) / 70.0
            base_sh_rx = max(10.0, base_h * 0.27)
            base_sh_ry = max(3.5, base_h * 0.08)
            sh_rx = max(9.0, base_sh_rx * (1.0 - 0.28 * min(1.0, max(0.0, lift))))
            sh_ry = max(3.0, base_sh_ry * (1.0 - 0.25 * min(1.0, max(0.0, lift))))
            sh_alpha = int(round(105 * (1.0 - 0.45 * min(1.0, max(0.0, lift)))))
            ring_col = (66, 165, 245, 165) if owner == 1 else (239, 83, 80, 165)
            dyn_draw.ellipse(
                (cx - sh_rx, ground_y - sh_ry, cx + sh_rx, ground_y + sh_ry),
                fill=(10, 16, 12, sh_alpha),
                outline=ring_col if not is_air else None,
                width=2,
            )
            if status == "running" and not is_air and u_state == "moving" and abs(math.sin(phase)) < 0.32:
                trail_dir = -1.0 if owner == 1 else 1.0
                for d_i in range(3):
                    dx = cx + trail_dir * (10.0 + d_i * 7.5 + (uid_hash % 5))
                    dy = ground_y + (d_i - 1) * 2.5
                    dr = 5.0 - d_i * 1.1
                    dyn_draw.ellipse((dx - dr, dy - dr * 0.65, dx + dr, dy + dr * 0.65), fill=(204, 174, 130, 115 - d_i * 25))

        unit_render_list.sort(key=lambda item: item[0])

        for _sk, u, cx, ground_y, gait_dy, rot_deg, squash, phase in unit_render_list:
            uid = str(u["id"])
            u_type = str(u.get("type", "velociraptor"))
            u_state = str(u.get("state", "moving"))
            owner = int(u.get("owner", 1))
            cfg = units_cfg.get(u_type, {})
            is_air = bool(u.get("is_air", cfg.get("is_air", False)))
            air_off = 54.0 if is_air else 0.0

            base_h = UNIT_SPRITE_HEIGHTS.get(u_type, 44.0)
            skel_rig = self._skeletal_rigs.get(u_type)
            if skel_rig is not None:
                raw_anim = (
                    "idle"
                    if (status != "running" or paused)
                    else str(u.get("anim_state", u_state))
                )
                anim_name = (
                    raw_anim
                    if raw_anim in ("idle", "moving", "attacking")
                    else "moving"
                )
                if "anim_frame" in u and u["anim_frame"] is not None:
                    frame_float = float(u["anim_frame"])
                elif anim_name == "attacking" and uid in attack_prog_by_uid:
                    atk_len = len(skel_rig.animations["attacking"]["keyframes"])
                    frame_float = float(attack_prog_by_uid[uid]) * max(1.0, atk_len - 1.0)
                else:
                    frame_float = float(world_seq) + (uid_hash % 7) * 0.7
                ref_h = SKELETAL_RIG_REF_HEIGHTS.get(u_type, 175.0)
                scale = base_h / ref_h
                skel_img, lrx, lgy, _ltop = skel_rig.render_sprite(
                    anim_name, frame_float, scale=scale, owner=owner
                )
                ix = cx - lrx
                iy = ground_y - lgy
                self._paste_rgba(canvas, skel_img, ix, iy)
                top_y = ground_y - base_h
                bar_max_w = max(24.0, min(56.0, skel_img.width * 0.42))
            else:
                rig_res = (
                    None
                    if u_type in ("velociraptor", "dilophosaure", "trex")
                    else self._draw_articulated_unit(
                        canvas,
                        u_type,
                        owner,
                        cx,
                        ground_y,
                        air_off,
                        gait_dy,
                        phase,
                        u_state,
                        status,
                        attack_prog_by_uid.get(uid),
                        base_h,
                    )
                )
                if rig_res is not None:
                    top_y, bar_max_w = rig_res
                else:
                    spr = self._get_scaled(f"unit_{u_type}_p{owner}", base_h)
                    if spr is not None:
                        sw_px = max(8, int(round(spr.width * (1.0 + squash))))
                        sh_px = max(8, int(round(spr.height * (1.0 - squash))))
                        anim_spr = spr if (sw_px == spr.width and sh_px == spr.height) else spr.resize((sw_px, sh_px), Image.Resampling.BILINEAR)
                        if abs(rot_deg) >= 0.6:
                            anim_spr = anim_spr.rotate(rot_deg, resample=Image.Resampling.BILINEAR, expand=True)
                        ix = cx - anim_spr.width * 0.5
                        iy = max(4.0, ground_y - air_off + gait_dy - anim_spr.height)
                        self._paste_rgba(canvas, anim_spr, ix, iy)
                        top_y = iy
                        bar_max_w = max(24.0, min(46.0, spr.width * 0.62))
                    else:
                        col = (66, 165, 245, 255) if owner == 1 else (239, 83, 80, 255)
                        ix, iy = cx - 14.0, ground_y - air_off + gait_dy - 32.0
                        dyn_draw.rounded_rectangle((ix, iy, ix + 28, iy + 32), radius=6, fill=col, outline=(255, 213, 79, 255), width=2)
                        top_y = iy
                        bar_max_w = 28.0

            u_hp = max(0, int(u.get("hp", 1)))
            u_max = max(1, int(u.get("max_hp", 1)))
            ratio = max(0.0, min(1.0, u_hp / float(u_max)))
            bx1 = cx - bar_max_w * 0.5
            by1 = max(2.0, top_y - 8.0)
            dyn_draw.rectangle((bx1 - 1, by1 - 1, bx1 + bar_max_w + 1, by1 + 5), fill=(12, 16, 24, 225))
            fill_w = max(2.0, bar_max_w * ratio)
            dyn_draw.rectangle((bx1, by1, bx1 + fill_w, by1 + 4), fill=_hp_rgb(ratio))

        # FX dynamiques dessinés directement sur canvas (zéro allocation plein écran)
        if self._static_hdv_smoke or firing_turrets or attacks or active_spells:
            for hx, hy, hw, hh in self._static_hdv_smoke:
                smoke_r = 9.0 + (world_seq % 5) * 2.0
                sx = hx + hw * 0.5 + math.sin(world_seq * 0.5) * 5.0
                sy = hy + hh * 0.2 - (world_seq % 6) * 2.2
                dyn_draw.ellipse((sx - smoke_r, sy - smoke_r * 0.6, sx + smoke_r, sy + smoke_r * 0.6), fill=(60, 64, 72, 110))
            for t_key in firing_turrets:
                if t_key in self._static_turret_boxes:
                    ix, iy, tw, th = self._static_turret_boxes[t_key]
                    fcx = ix + tw * 0.5
                    fcy = iy + th * 0.35
                    dyn_draw.ellipse((fcx - 18, fcy - 18, fcx + 18, fcy + 18), fill=(255, 196, 60, 175))
                    dyn_draw.ellipse((fcx - 8, fcy - 8, fcx + 8, fcy + 8), fill=(255, 248, 200, 235))
            if attacks:
                self._draw_attacks_fx(dyn_draw, canvas, attacks, lane_left, lane_w, lane_y, turret_centers)
            if active_spells:
                self._draw_spells_fx(dyn_draw, canvas, active_spells, lane_left, lane_w, lane_y, world_seq)

        # Couches 5 & 6 pré-rendues par bandes compactes (herbes devant fondations + HUD médiéval)
        canvas.paste(self._static_fg_strip, (0, self._static_fg_y), self._static_fg_strip)
        canvas.paste(self._static_hud_strip, (0, 0), self._static_hud_strip)

        buf = io.BytesIO()
        canvas.save(buf, format="WEBP", quality=50, method=0)
        return base64.b64encode(buf.getvalue())

    def _draw_ground_anchors(
        self,
        draw: Any,
        fx: float,
        width: float,
        base_y: float,
        age_lvl: int,
    ) -> None:
        """Dessine des détails d'ancrage au sol adaptés à l'ère (herbe, pierre, trottoir ou métal)."""
        if age_lvl <= 2:
            c_dark = (58, 114, 42, 235)
            c_light = (96, 152, 56, 240)
            for g_i, rel in enumerate((0.14, 0.34, 0.56, 0.78)):
                gx = fx + width * rel
                gy = base_y + (g_i % 2) * 1.5
                draw.polygon([(gx - 4, gy + 2), (gx - 1, gy - 5), (gx + 2, gy + 2)], fill=c_dark)
                draw.polygon([(gx, gy + 2), (gx + 3, gy - 6), (gx + 6, gy + 2)], fill=c_light)
                if g_i % 2 == 0:
                    draw.ellipse((gx - 4, gy, gx + 2, gy + 3), fill=(116, 114, 102, 215))
        elif age_lvl == 3:
            for g_i, rel in enumerate((0.14, 0.34, 0.56, 0.78)):
                gx = fx + width * rel
                gy = base_y + (g_i % 2) * 1.5
                draw.ellipse((gx - 5, gy - 1, gx + 3, gy + 3), fill=(104, 108, 114, 225))
                if g_i % 2 == 1:
                    draw.polygon([(gx - 2, gy + 2), (gx + 1, gy - 4), (gx + 4, gy + 2)], fill=(72, 96, 54, 220))
        elif age_lvl == 4:
            draw.rounded_rectangle(
                (fx + width * 0.08, base_y - 2, fx + width * 0.92, base_y + 3),
                radius=2,
                fill=(96, 106, 124, 200),
            )
            for rel in (0.16, 0.82):
                gx = fx + width * rel
                draw.ellipse((gx - 5, base_y - 4, gx + 5, base_y + 2), fill=(52, 108, 62, 220))
        else:
            draw.rounded_rectangle(
                (fx + width * 0.08, base_y - 2, fx + width * 0.92, base_y + 3),
                radius=2,
                fill=(58, 68, 84, 220),
            )
            for rel in (0.18, 0.50, 0.82):
                gx = fx + width * rel
                draw.ellipse((gx - 2, base_y - 1, gx + 2, base_y + 2), fill=(96, 212, 248, 190))

    def _draw_foreground_tufts(
        self,
        canvas: Any,
        hdv_items: list[tuple[Any, float, float, int, float]],
        lane_y: float,
    ) -> None:
        """Dessine des détails de sol discrets devant la fondation des HDV selon l'âge affiché."""
        fg_draw = ImageDraw.Draw(canvas)
        base_y = lane_y + 14.0
        age_lvl = max(1, min(5, int(self._current_bg_age)))
        for hdv_ref, hx, _hy, _pid, _hp_r in hdv_items:
            h_w = float(hdv_ref if isinstance(hdv_ref, (int, float)) else hdv_ref.width)
            for idx, (rel, sc) in enumerate(((0.06, 0.9), (0.24, 1.0), (0.45, 0.8), (0.68, 1.0), (0.90, 0.9))):
                gx = hx + h_w * rel
                gy = base_y + (idx % 2) * 1.5
                if age_lvl <= 2:
                    fg_draw.polygon(
                        [(gx - 4 * sc, gy + 2), (gx - 1.5 * sc, gy - 4.5 * sc), (gx + 1 * sc, gy + 2)],
                        fill=(54, 106, 42, 235),
                    )
                    fg_draw.polygon(
                        [(gx - 1 * sc, gy + 2), (gx + 2 * sc, gy - 5.5 * sc), (gx + 5 * sc, gy + 2)],
                        fill=(84, 144, 54, 240),
                    )
                elif age_lvl == 3:
                    fg_draw.ellipse(
                        (gx - 4 * sc, gy - 1, gx + 4 * sc, gy + 3),
                        fill=(96, 102, 110, 220),
                    )
                elif age_lvl == 4:
                    fg_draw.rectangle(
                        (gx - 4 * sc, gy - 1, gx + 4 * sc, gy + 3),
                        fill=(88, 98, 116, 200),
                    )
                else:
                    fg_draw.ellipse(
                        (gx - 2.5 * sc, gy - 1, gx + 2.5 * sc, gy + 2.5),
                        fill=(86, 198, 240, 175),
                    )
                if idx % 2 == 0 and age_lvl <= 3:
                    fg_draw.ellipse(
                        (gx - 5 * sc, gy - 0.5, gx + 1.5 * sc, gy + 3.0),
                        fill=(116, 112, 102, 220),
                        outline=(56, 56, 52, 190),
                        width=1,
                    )

    def _draw_medieval_hud(
        self,
        canvas: Any,
        p1: dict[str, Any],
        p2: dict[str, Any],
        status: str,
        elapsed_sec: int,
        paused: bool,
        ages_by_level: dict[int, dict[str, Any]],
    ) -> None:
        """Dessine les cadres médiévaux bois/pierre/or, jauges de vie et blason central."""
        d = ImageDraw.Draw(canvas)
        romans = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V"}
        card_w, card_h = 274, 48
        top_y = 6

        for pid, bdata, x0, accent, dark_acc in (
            (1, p1, 10, (66, 165, 245, 255), (26, 74, 136, 255)),
            (2, p2, CANVAS_W - 10 - card_w, (239, 83, 80, 255), (138, 34, 34, 255)),
        ):
            age_lvl = max(1, min(5, int(bdata.get("age", 1))))
            age_name = str(ages_by_level.get(age_lvl, {}).get("name", f"Âge {age_lvl}"))
            hp_val = max(0, int(bdata.get("hp", 1000)))
            max_hp = max(1, int(bdata.get("max_hp", 1000)))
            ratio = max(0.0, min(1.0, hp_val / float(max_hp)))

            # Cadre bois sculpté + double bordure or forgé + rivets d'angle
            d.rounded_rectangle((x0 + 2, top_y + 3, x0 + card_w + 2, top_y + card_h + 3), radius=7, fill=(8, 10, 14, 165))
            d.rounded_rectangle((x0, top_y, x0 + card_w, top_y + card_h), radius=7, fill=(40, 28, 18, 240), outline=(224, 176, 70, 255), width=2)
            d.rounded_rectangle((x0 + 3, top_y + 3, x0 + card_w - 3, top_y + card_h - 3), radius=5, outline=(102, 74, 42, 230), width=1)
            for rx, ry in ((x0 + 6, top_y + 6), (x0 + card_w - 8, top_y + 6), (x0 + 6, top_y + card_h - 8), (x0 + card_w - 8, top_y + card_h - 8)):
                d.ellipse((rx, ry, rx + 3, ry + 3), fill=(255, 224, 130, 255))

            # Écusson de faction (avec chiffre romain de l'Âge)
            crest_x = (x0 + 9) if pid == 1 else (x0 + card_w - 41)
            crest_y = top_y + 7
            d.polygon(
                [(crest_x, crest_y), (crest_x + 32, crest_y), (crest_x + 32, crest_y + 20), (crest_x + 16, crest_y + 33), (crest_x, crest_y + 20)],
                fill=dark_acc,
                outline=(236, 188, 82, 255),
                width=2,
            )
            r_txt = romans.get(age_lvl, str(age_lvl))
            d.text((crest_x + 12 if len(r_txt) == 1 else crest_x + 9, crest_y + 7), r_txt, fill=(255, 240, 180, 255), font=self._font_hud)

            # Libellé joueur + Jauge de PV biseautée
            bx = (x0 + 48) if pid == 1 else (x0 + 12)
            bw = card_w - 60
            d.text((bx, top_y + 5), f"J{pid} • {hp_val}/{max_hp}", fill=accent, font=self._font_hud)
            d.text((bx + bw - 82, top_y + 7), age_name[:14], fill=(235, 214, 168, 245), font=self._font_hud_sm)

            bar_y = top_y + 25
            bar_h = 14
            d.rounded_rectangle((bx, bar_y, bx + bw, bar_y + bar_h), radius=4, fill=(16, 18, 24, 245), outline=(146, 118, 64, 240), width=1)
            fill_w = max(4, int(round((bw - 4) * ratio)))
            hp_col = _hp_rgb(ratio)
            d.rounded_rectangle((bx + 2, bar_y + 2, bx + 2 + fill_w, bar_y + bar_h - 2), radius=3, fill=hp_col)
            d.line((bx + 4, bar_y + 4, bx + fill_w, bar_y + 4), fill=(255, 255, 255, 95), width=2)

        # Blason central (épées croisées + chrono/statut)
        cw, ch = 206, 40
        cx0 = (CANVAS_W - cw) // 2
        d.rounded_rectangle((cx0 + 2, top_y + 3, cx0 + cw + 2, top_y + ch + 3), radius=9, fill=(8, 10, 14, 170))
        d.rounded_rectangle((cx0, top_y, cx0 + cw, top_y + ch), radius=9, fill=(32, 24, 18, 242), outline=(224, 176, 70, 255), width=2)
        ex, ey = cx0 + 20, top_y + ch // 2
        d.line((ex - 8, ey + 8, ex + 8, ey - 8), fill=(210, 222, 236, 255), width=2)
        d.line((ex - 8, ey - 8, ex + 8, ey + 8), fill=(210, 222, 236, 255), width=2)
        d.ellipse((ex - 3, ey - 3, ex + 3, ey + 3), fill=(247, 201, 72, 255))

        mins, secs = max(0, elapsed_sec) // 60, max(0, elapsed_sec) % 60
        if status == "p1_win":
            st_txt, st_col = "VICTOIRE J1", (100, 190, 255, 255)
        elif status == "p2_win":
            st_txt, st_col = "VICTOIRE J2", (255, 110, 106, 255)
        elif paused:
            st_txt, st_col = f"PAUSE  {mins:02d}:{secs:02d}", (255, 193, 7, 255)
        elif status == "running":
            st_txt, st_col = f"COMBAT  {mins:02d}:{secs:02d}", (255, 226, 138, 255)
        else:
            st_txt, st_col = "EN ATTENTE", (214, 222, 236, 255)
        d.text((cx0 + 38, top_y + 11), st_txt, fill=st_col, font=self._font_hud)

    @staticmethod
    def _draw_arrow_fx(
        fx_draw: Any,
        px: float,
        py: float,
        vx: float,
        vy: float,
        owner: int,
        length: float = 20.0,
    ) -> None:
        """Dessine une flèche vectorielle nette orientée exactement selon sa trajectoire (vx, vy)."""
        mag = math.hypot(vx, vy)
        if mag < 1e-4:
            ux, uy = (1.0 if owner == 1 else -1.0), 0.0
        else:
            ux, uy = vx / mag, vy / mag
        nx, ny = -uy, ux

        bx = px - ux * (length * 0.55)
        by = py - uy * (length * 0.55)
        fx = px + ux * (length * 0.45)
        fy = py + uy * (length * 0.45)

        # Traînée d'air discrète derrière l'empennage
        trail_col = (195, 228, 255, 110) if owner == 1 else (255, 200, 175, 110)
        fx_draw.line((bx - ux * 11.0, by - uy * 11.0, bx, by), fill=trail_col, width=2)

        # Fût en bois + ombre
        shaft_end_x = fx - ux * 4.5
        shaft_end_y = fy - uy * 4.5
        fx_draw.line((bx, by, shaft_end_x, shaft_end_y), fill=(44, 26, 12, 240), width=4)
        fx_draw.line((bx, by, shaft_end_x, shaft_end_y), fill=(186, 132, 72, 255), width=2)

        # Empennage bicolore orienté vers l'arrière
        vane_col = (54, 138, 240, 250) if owner == 1 else (224, 62, 62, 250)
        vane_hi = (170, 218, 255, 240) if owner == 1 else (255, 185, 175, 240)
        f1x, f1y = bx + ux * 5.0, by + uy * 5.0
        for side in (-1.0, 1.0):
            poly = [
                (bx + ux * 0.6, by + uy * 0.6),
                (bx - ux * 2.2 + side * nx * 3.6, by - uy * 2.2 + side * ny * 3.6),
                (f1x - ux * 1.4 + side * nx * 3.0, f1y - uy * 1.4 + side * ny * 3.0),
                (f1x, f1y),
            ]
            fx_draw.polygon(poly, fill=vane_col, outline=(28, 34, 44, 235))
        fx_draw.line((bx, by, f1x, f1y), fill=vane_hi, width=1)

        # Pointe barbelée en acier poli pointant vers (fx, fy)
        tip_back_x, tip_back_y = fx - ux * 7.2, fy - uy * 7.2
        tip_notch_x, tip_notch_y = fx - ux * 4.8, fy - uy * 4.8
        head_poly = [
            (fx, fy),
            (tip_back_x + nx * 3.7, tip_back_y + ny * 3.7),
            (tip_notch_x, tip_notch_y),
            (tip_back_x - nx * 3.7, tip_back_y - ny * 3.7),
        ]
        fx_draw.polygon(head_poly, fill=(238, 244, 250, 255), outline=(28, 34, 44, 255))

    def _draw_attacks_fx(
        self,
        fx_draw: Any,
        fx_layer: Any,
        attacks: list[dict[str, Any]],
        lane_left: float,
        lane_w: float,
        lane_y: float,
        turret_centers: dict[str, tuple[str, float, float]],
    ) -> None:
        air_y = lane_y - 58.0
        ground_y = lane_y - 20.0
        for atk in attacks:
            a_type = str(atk.get("type", ""))
            style = str(atk.get("style", "arrow"))
            owner = int(atk.get("owner", 1))
            prog = max(0.0, min(1.0, float(atk.get("progress", 0.0))))
            src_x = lane_left + max(0.0, min(1.0, float(atk.get("source_x", 0.0)))) * lane_w
            dst_x = lane_left + max(0.0, min(1.0, float(atk.get("target_x", 0.0)))) * lane_w
            src_y = air_y if atk.get("source_air") else ground_y
            dst_y = air_y if atk.get("target_air") else ground_y

            if a_type == "melee":
                if prog > 0.72:
                    continue
                sx = src_x + (dst_x - src_x) * 0.45
                sy = (src_y + dst_y) * 0.5
                if style == "lightsaber":
                    saber_outer = (56, 186, 255, 220) if owner == 1 else (255, 72, 72, 220)
                    fx_draw.arc((sx - 20, sy - 24, sx + 20, sy + 20), -60, 75, fill=saber_outer, width=6)
                    fx_draw.arc((sx - 18, sy - 22, sx + 18, sy + 18), -55, 70, fill=(242, 252, 255, 245), width=2)
                    continue
                if style == "aoe_cleave":
                    wave_r = 14.0 + prog * 30.0
                    alpha_w = int(round(210 * (1.0 - prog / 0.75)))
                    fx_draw.ellipse(
                        (sx - wave_r, sy - wave_r * 0.55, sx + wave_r, sy + wave_r * 0.55),
                        outline=(118, 242, 92, max(40, alpha_w)),
                        width=4,
                    )
                spr = self._get_scaled(f"fx_slash_p{owner}", 34.0)
                if spr is not None:
                    self._paste_rgba(fx_layer, spr, sx - spr.width * 0.5, sy - spr.height * 0.5)
                else:
                    fx_draw.ellipse((sx - 12, sy - 12, sx + 12, sy + 12), fill=(255, 224, 130, 200))
                continue

            if a_type.startswith("turret"):
                raw_slot = atk.get("turret_slot")
                t_slot = int(raw_slot if raw_slot is not None else atk.get("slot", 0))
                t_key = f"p{owner}:{t_slot}"
                if t_key in turret_centers:
                    _, src_x, src_y = turret_centers[t_key]

            if style == "electric":
                mx1 = src_x + (dst_x - src_x) * 0.35
                my1 = src_y + (dst_y - src_y) * 0.30 - 12.0 * math.sin(prog * 14.0)
                mx2 = src_x + (dst_x - src_x) * 0.70
                my2 = src_y + (dst_y - src_y) * 0.72 + 10.0 * math.cos(prog * 14.0)
                fx_draw.line((src_x, src_y, mx1, my1, mx2, my2, dst_x, dst_y), fill=(64, 214, 255, 215), width=5)
                fx_draw.line((src_x, src_y, mx1, my1, mx2, my2, dst_x, dst_y), fill=(232, 252, 255, 245), width=2)
                fx_draw.ellipse((dst_x - 10, dst_y - 10, dst_x + 10, dst_y + 10), fill=(116, 232, 255, 190))
                continue

            if style in ("inferno", "inferno_beam"):
                outer_col = (62, 232, 92, 165)
                mid_col = (142, 255, 148, 230)
                fx_draw.line((src_x, src_y, dst_x, dst_y), fill=outer_col, width=8)
                fx_draw.line((src_x, src_y, dst_x, dst_y), fill=mid_col, width=4)
                fx_draw.line((src_x, src_y, dst_x, dst_y), fill=(242, 255, 244, 250), width=2)
                fx_draw.ellipse((dst_x - 14, dst_y - 14, dst_x + 14, dst_y + 14), fill=(72, 238, 108, 155))
                fx_draw.ellipse((dst_x - 7, dst_y - 7, dst_x + 7, dst_y + 7), fill=(232, 255, 236, 235))
                continue

            if style in ("repulsor", "laser"):
                px = src_x + (dst_x - src_x) * prog
                py = src_y + (dst_y - src_y) * prog
                prev_p = max(0.0, prog - 0.14)
                tx_b = src_x + (dst_x - src_x) * prev_p
                ty_b = src_y + (dst_y - src_y) * prev_p
                if style == "repulsor":
                    b_col, b_core = (62, 214, 255, 230), (236, 252, 255, 255)
                else:
                    b_col = (72, 242, 106, 235) if owner == 1 else (255, 76, 72, 235)
                    b_core = (242, 255, 244, 255)
                fx_draw.line((tx_b, ty_b, px, py), fill=b_col, width=6)
                fx_draw.line((tx_b, ty_b, px, py), fill=b_core, width=2)
                fx_draw.ellipse((px - 5, py - 5, px + 5, py + 5), fill=b_core)
                continue

            is_mortar = style in ("mortar", "mortar_shell", "menhir")
            arc = 64.0 if style in ("mortar", "mortar_shell") else (48.0 if style == "menhir" else (26.0 if style in ("arrow", "cannonball", "venom", "potion") else 18.0))
            px = src_x + (dst_x - src_x) * prog
            py = src_y + (dst_y - src_y) * prog - math.sin(prog * math.pi) * arc
            prev_p = max(0.0, prog - 0.08)
            tx = src_x + (dst_x - src_x) * prev_p
            ty = src_y + (dst_y - src_y) * prev_p - math.sin(prev_p * math.pi) * arc

            if style == "menhir":
                if prog >= 0.85:
                    fx_draw.ellipse((dst_x - 16, dst_y - 10, dst_x + 16, dst_y + 10), fill=(168, 162, 148, 185))
                else:
                    fx_draw.line((tx, ty, px, py), fill=(182, 188, 198, 130), width=3)
                    fx_draw.polygon([(px - 5, py - 9), (px + 5, py - 9), (px + 8, py + 8), (px - 8, py + 8)], fill=(138, 144, 158, 255), outline=(28, 32, 42, 240))
                continue
            if is_mortar:
                if prog >= 0.82:
                    exp_idx = 1 if prog < 0.88 else (2 if prog < 0.94 else 3)
                    spr = self._get_scaled(f"fx_explosion_{exp_idx}", 64.0)
                    if spr is not None:
                        self._paste_rgba(fx_layer, spr, dst_x - spr.width * 0.5, dst_y - spr.height * 0.5)
                    continue
                fx_draw.line((tx, ty, px, py), fill=(255, 140, 40, 175), width=4)
                fx_draw.ellipse((px - 15, py - 15, px + 15, py + 15), fill=(255, 130, 30, 85))
                spr = self._get_scaled("fx_mortar_shell", 28.0)
            elif style == "venom":
                fx_draw.line((tx, ty, px, py), fill=(124, 244, 54, 185), width=4)
                fx_draw.ellipse((px - 7, py - 7, px + 7, py + 7), fill=(148, 252, 64, 245))
                fx_draw.ellipse((px - 3, py - 3, px + 3, py + 3), fill=(238, 255, 196, 255))
                continue
            elif style == "potion":
                fx_draw.line((tx, ty, px, py), fill=(96, 246, 138, 180), width=4)
                fx_draw.ellipse((px - 7, py - 7, px + 7, py + 7), fill=(72, 232, 118, 245), outline=(255, 214, 72, 235))
                continue
            elif style == "cannonball":
                fx_draw.line((tx, ty, px, py), fill=(180, 195, 210, 165), width=3)
                fx_draw.ellipse((px - 12, py - 12, px + 12, py + 12), fill=(255, 200, 110, 80))
                spr = self._get_scaled("fx_cannonball", 24.0)
            elif style == "fireball":
                fx_draw.line((tx, ty, px, py), fill=(255, 120, 20, 185), width=4)
                fx_draw.ellipse((px - 16, py - 16, px + 16, py + 16), fill=(255, 160, 40, 100))
                spr = self._get_scaled(f"fx_fireball_p{owner}", 30.0)
            elif style == "arcane":
                fx_draw.line((tx, ty, px, py), fill=(186, 104, 200, 185), width=3)
                fx_draw.ellipse((px - 15, py - 15, px + 15, py + 15), fill=(128, 222, 234, 100))
                spr = self._get_scaled("fx_arcane_orb", 26.0)
            else:
                vx = dst_x - src_x
                vy = (dst_y - src_y) - math.cos(prog * math.pi) * math.pi * arc
                self._draw_arrow_fx(fx_draw, px, py, vx, vy, owner, length=21.0)
                continue

            if spr is not None:
                self._paste_rgba(fx_layer, spr, px - spr.width * 0.5, py - spr.height * 0.5)
            else:
                fx_draw.ellipse((px - 6, py - 6, px + 6, py + 6), fill=(255, 213, 79, 230))

    def _draw_spells_fx(
        self,
        fx_draw: Any,
        fx_layer: Any,
        active_spells: list[dict[str, Any]],
        lane_left: float,
        lane_w: float,
        lane_y: float,
        world_seq: int,
    ) -> None:
        for sp in active_spells:
            sp_id = str(sp.get("id", ""))
            prog = max(0.0, min(1.0, float(sp.get("progress", 0.0))))
            raw_xs = sp.get("target_xs", [])
            xs = [max(0.0, min(1.0, float(v))) for v in raw_xs] if isinstance(raw_xs, list) else []

            if sp_id == "eruption_volcan":
                for idx, x_n in enumerate(xs[:4]):
                    fall = max(0.0, min(1.0, (prog * 1.4) - idx * 0.12))
                    mx = lane_left + x_n * lane_w - (1.0 - fall) * 70.0
                    my = 10.0 + fall * (lane_y - 10.0)
                    if fall >= 0.85:
                        exp_idx = 2 if fall < 0.93 else 3
                        spr = self._get_scaled(f"fx_explosion_{exp_idx}", 72.0)
                        if spr is not None:
                            self._paste_rgba(fx_layer, spr, lane_left + x_n * lane_w - spr.width * 0.5, lane_y - spr.height * 0.7)
                    else:
                        spr = self._get_scaled("fx_meteor", 56.0)
                        if spr is not None:
                            self._paste_rgba(fx_layer, spr, mx - spr.width * 0.5, my - spr.height * 0.5)
                        else:
                            fx_draw.ellipse((mx - 18, my - 18, mx + 18, my + 18), fill=(255, 87, 34, 230))
            elif sp_id == "potion_magique":
                center_x = lane_left + (xs[0] if xs else 0.5) * lane_w
                rad = 54.0 + math.sin(world_seq * 0.4) * 6.0
                fx_draw.ellipse((center_x - rad, lane_y - rad * 0.7, center_x + rad, lane_y + 16), fill=(67, 191, 135, 75), outline=(165, 214, 167, 220), width=3)
                spr = self._get_scaled("fx_heal_aura", 66.0)
                if spr is not None:
                    self._paste_rgba(fx_layer, spr, center_x - spr.width * 0.5, lane_y - spr.height * 0.7)
            elif sp_id in ("foudre_gandalf", "frappe_thor"):
                for x_n in xs[:4]:
                    bx = lane_left + x_n * lane_w
                    bolt_col = (128, 222, 234, 240) if sp_id == "foudre_gandalf" else (112, 236, 255, 245)
                    fx_draw.line((bx - 12, 0, bx + 10, lane_y * 0.45, bx - 8, lane_y * 0.72, bx + 4, lane_y), fill=bolt_col, width=5)
                    if sp_id == "frappe_thor":
                        fx_draw.ellipse((bx - 26, lane_y - 14, bx + 26, lane_y + 10), outline=(180, 242, 255, 220), width=3)
                    spr = self._get_scaled("fx_lightning_bolt", 160.0)
                    if spr is not None:
                        self._paste_rgba(fx_layer, spr, bx - spr.width * 0.5, max(0.0, lane_y - spr.height))
            elif sp_id == "etoile_mort":
                beam_x = lane_left + (xs[0] if xs else 0.78) * lane_w
                beam_w = 42.0 + math.sin(prog * math.pi) * 26.0
                fx_draw.rectangle((beam_x - beam_w * 0.5, 0.0, beam_x + beam_w * 0.5, lane_y + 10.0), fill=(56, 236, 98, 130))
                fx_draw.rectangle((beam_x - beam_w * 0.24, 0.0, beam_x + beam_w * 0.24, lane_y + 8.0), fill=(168, 255, 184, 215))
                fx_draw.rectangle((beam_x - beam_w * 0.08, 0.0, beam_x + beam_w * 0.08, lane_y + 6.0), fill=(246, 255, 246, 245))
                shock_r = 34.0 + prog * 68.0
                fx_draw.ellipse((beam_x - shock_r, lane_y - shock_r * 0.35, beam_x + shock_r, lane_y + shock_r * 0.35), outline=(134, 255, 158, 220), width=4)
                spr = self._get_scaled("fx_explosion_2", 96.0)
                if spr is not None:
                    self._paste_rgba(fx_layer, spr, beam_x - spr.width * 0.5, lane_y - spr.height * 0.7)
