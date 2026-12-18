#!/usr/bin/env python3
# coding: utf-8
"""Génère les rigs articulés cut-out (5 PNG RGBA par unité) dans assets/sprites/rig/<unit_id>/."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT_DIR / "config" / "config.json"
SPRITES_DIR = ROOT_DIR / "assets" / "sprites"
RIG_ROOT = SPRITES_DIR / "rig"

PARTS = ("torso", "arm_front", "arm_back", "leg_front", "leg_back")


def _strip_baked_shadow(rgba: np.ndarray) -> np.ndarray:
    """Supprime l'ombre elliptique basse intégrée au PNG source."""
    out = rgba.copy()
    alpha = out[:, :, 3]
    solid_rows = np.where((alpha > 200).any(axis=1))[0]
    if len(solid_rows) == 0:
        return out
    bottom_y = int(solid_rows[-1])
    if bottom_y + 2 < out.shape[0]:
        out[bottom_y + 2 :, :, 3] = 0
    # Atténue les résidus semi-transparents sous la ligne des bottes
    if bottom_y + 1 < out.shape[0]:
        low_alpha = out[bottom_y:, :, 3] < 140
        out[bottom_y:, :, 3] = np.where(low_alpha, 0, out[bottom_y:, :, 3])
    return out


def _save_masked_part(rgba: np.ndarray, mask: np.ndarray, out_path: Path) -> tuple[int, int]:
    """Applique un masque booléen, recadre serré avec 2 px de marge et sauvegarde le PNG."""
    part = rgba.copy()
    part[:, :, 3] = np.where(mask, part[:, :, 3], 0)
    img = Image.fromarray(part, mode="RGBA")
    bbox = img.getbbox()
    if bbox is None:
        # Secours garanti non vide si le masque ciblé est vide
        part = rgba.copy()
        img = Image.fromarray(part, mode="RGBA")
        bbox = img.getbbox()
        if bbox is None:
            raise ValueError(f"Empty mask produced for {out_path}")
    x0 = max(0, bbox[0] - 2)
    y0 = max(0, bbox[1] - 2)
    x1 = min(img.width, bbox[2] + 2)
    y1 = min(img.height, bbox[3] + 2)
    cropped = img.crop((x0, y0, x1, y1))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(out_path, format="PNG", optimize=True)
    return cropped.size


def _build_part_masks(unit_id: str, h: int, w: int, alpha: np.ndarray) -> dict[str, np.ndarray]:
    """Calcule les 5 masques booléens (torso, arm_front, arm_back, leg_front, leg_back)."""
    solid_rows = np.where((alpha > 160).any(axis=1))[0]
    solid_cols = np.where((alpha > 160).any(axis=0))[0]
    y0, y1 = int(solid_rows[0]), int(solid_rows[-1])
    x0, x1 = int(solid_cols[0]), int(solid_cols[-1])
    span_y = max(1.0, float(y1 - y0))
    span_x = max(1.0, float(x1 - x0))

    yy, xx = np.mgrid[0:h, 0:w]
    ny = (yy - y0) / span_y
    nx = (xx - x0) / span_x
    opaque = alpha > 24

    if unit_id in ("velociraptor", "dilophosaure", "trex"):
        masks = {
            "torso": opaque & (ny <= 0.72) & (nx >= 0.22) & (nx <= 0.90),
            "arm_back": opaque & (ny >= 0.26) & (ny <= 0.74) & (nx <= 0.42),
            "arm_front": opaque & (ny >= 0.22) & (ny <= 0.76) & (nx >= 0.56),
            "leg_back": opaque & (ny >= 0.54) & (nx <= 0.55),
            "leg_front": opaque & (ny >= 0.54) & (nx >= 0.44),
        }
    elif unit_id == "at_st":
        masks = {
            "torso": opaque & (ny <= 0.52) & (nx >= 0.14) & (nx <= 0.88),
            "arm_back": opaque & (ny >= 0.16) & (ny <= 0.52) & (nx <= 0.36),
            "arm_front": opaque & (ny >= 0.20) & (ny <= 0.54) & (nx >= 0.68),
            "leg_back": opaque & (ny >= 0.44) & (nx <= 0.52),
            "leg_front": opaque & (ny >= 0.44) & (nx >= 0.44),
        }
    elif unit_id in ("iron_man", "mandalorien"):
        masks = {
            "torso": opaque & (ny <= 0.74) & (nx >= 0.22) & (nx <= 0.78),
            "arm_back": opaque & (ny >= 0.20) & (ny <= 0.74) & (nx <= 0.36),
            "arm_front": opaque & (ny >= 0.18) & (ny <= 0.76) & (nx >= 0.62),
            "leg_back": opaque & (ny >= 0.62) & (nx <= 0.52),
            "leg_front": opaque & (ny >= 0.62) & (nx >= 0.46),
        }
    else:
        # Humanoïdes & colosses : tête + buste au centre, bras à gauche/droite, jambes en bas
        arm_left_x = 0.36 if unit_id in ("panoramix", "legolas", "obelix") else 0.34
        arm_right_x = 0.62 if unit_id in ("panoramix", "legolas", "jedi", "aragorn") else 0.64
        head_band = (ny <= 0.36) & (nx >= 0.12) & (nx <= 0.88)
        chest_band = (ny > 0.36) & (ny <= 0.74) & (nx >= 0.22) & (nx <= 0.78)
        masks = {
            "torso": opaque & (head_band | chest_band),
            "arm_back": opaque & (ny >= 0.22) & (ny <= 0.76) & (nx <= arm_left_x),
            "arm_front": opaque & (ny >= 0.18) & (ny <= 0.78) & (nx >= arm_right_x),
            "leg_back": opaque & (ny >= 0.60) & (nx <= 0.52),
            "leg_front": opaque & (ny >= 0.60) & (nx >= 0.46),
        }

    # Garantir qu'aucun masque n'est vide
    for pname, m in list(masks.items()):
        if not np.any(m):
            if pname in ("leg_front", "leg_back"):
                masks[pname] = opaque & (ny >= 0.55)
            elif pname in ("arm_front", "arm_back"):
                masks[pname] = opaque & (ny >= 0.20) & (ny <= 0.75)
            else:
                masks[pname] = opaque
    return masks


def generate_all_rigs() -> dict[str, dict[str, tuple[int, int]]]:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    summary: dict[str, dict[str, tuple[int, int]]] = {}
    valid_uids = {str(item["id"]) for item in cfg.get("units", [])}
    if RIG_ROOT.is_dir():
        for existing_dir in RIG_ROOT.iterdir():
            if existing_dir.is_dir() and existing_dir.name not in valid_uids:
                shutil.rmtree(existing_dir)
    for item in cfg.get("units", []):
        uid = str(item["id"])
        src_path = SPRITES_DIR / f"unit_{uid}_p1.png"
        if not src_path.is_file():
            raise FileNotFoundError(f"Missing unit sprite: {src_path}")
        raw = np.array(Image.open(src_path).convert("RGBA"))
        clean = _strip_baked_shadow(raw)
        masks = _build_part_masks(uid, clean.shape[0], clean.shape[1], clean[:, :, 3])
        unit_dir = RIG_ROOT / uid
        unit_sizes: dict[str, tuple[int, int]] = {}
        for part_name in PARTS:
            unit_sizes[part_name] = _save_masked_part(clean, masks[part_name], unit_dir / f"{part_name}.png")
        summary[uid] = unit_sizes
    return summary


if __name__ == "__main__":
    res = generate_all_rigs()
    for uid, sizes in res.items():
        print(f"{uid:20s} -> {sizes}")
    print(f"Generated {len(res)} rigs ({len(res) * len(PARTS)} PNG files) in {RIG_ROOT}")
