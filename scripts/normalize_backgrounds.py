#!/usr/bin/env python3
# coding: utf-8
"""Centre et aligne la chaussée (y ≈ 574 px / 70%) sur les 5 fonds d'Âge (1440x820)."""

from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

ROOT_DIR = Path(__file__).resolve().parents[1]
SPRITES_DIR = ROOT_DIR / "assets" / "sprites"
ARTIFACTS_DIR = Path("/Users/imran/.gemini/antigravity/brain/6fc2176a-24bf-4d1f-ab1d-f000c2d3018e")

TARGET_W = 1440
TARGET_H = 820

BG_SOURCES: dict[int, str] = {
    1: "bg_age_1_1797523840208.jpg",
    2: "bg_age_2_1797523837946.jpg",
    3: "bg_age_3_1797523849256.jpg",
    4: "bg_age_4_1797523844908.jpg",
    5: "bg_age_5_1797523843381.jpg",
}

# (shift_x, shift_y, fg_start_y)
# shift_y < 0 : déplace l'image vers le haut (coupe le haut, étend le bas)
# shift_y > 0 : déplace l'image vers le bas (étend le haut, coupe le bas)
# shift_x > 0 : déplace vers la droite (étend la gauche)
# shift_x < 0 : déplace vers la gauche (étend la droite)
BG_TRANSFORMS: dict[int, tuple[int, int, int, str]] = {
    1: (0, -12, 748, "mirror"),
    2: (0, -44, 738, "mirror"),
    3: (0, -104, 774, "earth_fade"),
    4: (32, -108, 782, "clamp_fade"),
    5: (-28, 22, 760, "mirror"),
}


def _seam_blend_v(top_band: np.ndarray, bot_band: np.ndarray, blend_px: int = 16) -> np.ndarray:
    """Raccorde verticalement top_band et bot_band en fondu doux sur blend_px au bord."""
    out_bot = bot_band.copy()
    k = min(blend_px, top_band.shape[0], bot_band.shape[0])
    if k > 0:
        w = np.linspace(1.0, 0.0, k, dtype=np.float32)[:, None, None]
        edge_ref = top_band[-1:, :, :].astype(np.float32)
        out_bot[:k] = np.clip(edge_ref * w + out_bot[:k].astype(np.float32) * (1.0 - w), 0, 255).astype(np.uint8)
    return out_bot


def _reframe_bg(img: Image.Image, shift_x: int, shift_y: int, fg_start_y: int, bot_mode: str) -> Image.Image:
    base = img.convert("RGB").resize((TARGET_W, TARGET_H), Image.Resampling.LANCZOS)
    arr = np.array(base, dtype=np.uint8)

    # 1. Décalage horizontal avec extension miroir douce des bords
    if shift_x > 0:
        ext = arr[:, :shift_x, :][:, ::-1, :]
        ext_img = Image.fromarray(ext).filter(ImageFilter.GaussianBlur(radius=1.2))
        ext_arr = np.array(ext_img, dtype=np.uint8)
        k = min(14, shift_x, TARGET_W)
        w = np.linspace(0.0, 1.0, k, dtype=np.float32)[None, :, None]
        ext_arr[:, -k:] = np.clip(ext_arr[:, -k:] * (1.0 - w) + arr[:, :k] * w, 0, 255).astype(np.uint8)
        arr = np.concatenate([ext_arr, arr[:, : TARGET_W - shift_x, :]], axis=1)
    elif shift_x < 0:
        sx = -shift_x
        ext = arr[:, TARGET_W - sx :, :][:, ::-1, :]
        ext_img = Image.fromarray(ext).filter(ImageFilter.GaussianBlur(radius=1.2))
        ext_arr = np.array(ext_img, dtype=np.uint8)
        k = min(14, sx, TARGET_W)
        w = np.linspace(1.0, 0.0, k, dtype=np.float32)[None, :, None]
        ext_arr[:, :k] = np.clip(ext_arr[:, :k] * (1.0 - w) + arr[:, TARGET_W - k :] * w, 0, 255).astype(np.uint8)
        arr = np.concatenate([arr[:, sx:, :], ext_arr], axis=1)

    # 2. Décalage vertical avec extension ciel / premier-plan sans couture
    if shift_y < 0:
        sy = -shift_y
        top_cropped = arr[sy:, :, :]
        if bot_mode == "earth_fade":
            # Fondu naturel du bord inférieur vers une bande sombre de terre/mousse (sans étirer de rocher)
            bot_edge = top_cropped[-18:, :, :].astype(np.float32)
            med_col = np.median(bot_edge, axis=(0, 1), keepdims=True)
            dark_col = med_col * 0.58
            t = np.linspace(0.0, 1.0, sy, dtype=np.float32)[:, None, None]
            ext_bot_f = np.repeat(np.mean(bot_edge[-6:, :, :], axis=0, keepdims=True), sy, axis=0) * (1.0 - t) + dark_col * t
            # Flou horizontal progressif pour dissoudre tout rocher sur les premiers pixels
            ext_bot = np.clip(ext_bot_f, 0, 255).astype(np.uint8)
            ext_bot = np.array(Image.fromarray(ext_bot).filter(ImageFilter.GaussianBlur(radius=5.0)), dtype=np.uint8)
            ext_bot = _seam_blend_v(top_cropped, ext_bot, blend_px=16)
        elif bot_mode == "clamp_fade":
            # Étirer la dernière bande propre (sans symétrie verticale des joints en diagonale) + léger dégradé trottoir
            bot_edge = top_cropped[-24:, :, :]
            bot_row = np.mean(bot_edge[-6:, :, :], axis=0, keepdims=True)
            ext_bot = np.repeat(bot_row, sy, axis=0).astype(np.float32)
            # Préserver la texture du bord sur les 16 premiers pixels en fondu
            ext_bot[: min(16, sy)] = bot_edge[-min(16, sy) :].astype(np.float32)
            fade = np.linspace(1.0, 0.68, sy, dtype=np.float32)[:, None, None]
            ext_bot = np.clip(ext_bot * fade, 0, 255).astype(np.uint8)
            ext_bot = np.array(Image.fromarray(ext_bot).filter(ImageFilter.GaussianBlur(radius=1.5)), dtype=np.uint8)
            ext_bot = _seam_blend_v(top_cropped, ext_bot, blend_px=14)
        elif bot_mode == "grass_earth":
            # Utiliser uniquement l'herbe et la terre sous les pavés (sans re-refléter la route)
            fg_strip = arr[fg_start_y:, :, :]
            tile = np.concatenate([fg_strip[::-1], fg_strip], axis=0)
            while tile.shape[0] < sy:
                tile = np.concatenate([tile, tile], axis=0)
            ext_bot = tile[:sy, :, :].astype(np.float32)
            fade = np.linspace(0.96, 0.62, sy, dtype=np.float32)[:, None, None]
            ext_bot = np.clip(ext_bot * fade, 0, 255).astype(np.uint8)
            ext_bot = np.array(Image.fromarray(ext_bot).filter(ImageFilter.GaussianBlur(radius=2.2)), dtype=np.uint8)
            ext_bot = _seam_blend_v(top_cropped, ext_bot, blend_px=18)
        else:
            fg_strip = arr[fg_start_y:, :, :]
            mirrored = np.concatenate([fg_strip[::-1], fg_strip], axis=0)
            while mirrored.shape[0] < sy:
                mirrored = np.concatenate([mirrored, mirrored], axis=0)
            ext_bot = mirrored[:sy, :, :].copy()
            fade = np.linspace(1.0, 0.80, sy, dtype=np.float32)[:, None, None]
            ext_bot = np.clip(ext_bot.astype(np.float32) * fade, 0, 255).astype(np.uint8)
            ext_bot = np.array(Image.fromarray(ext_bot).filter(ImageFilter.GaussianBlur(radius=1.2)), dtype=np.uint8)
            ext_bot = _seam_blend_v(top_cropped, ext_bot, blend_px=18)
        arr = np.concatenate([top_cropped, ext_bot], axis=0)
    elif shift_y > 0:
        sy = shift_y
        bot_cropped = arr[: TARGET_H - sy, :, :]
        top_strip = arr[: max(24, sy + 12), :, :]
        ext_top = top_strip[:sy, :, :][::-1].copy()
        ext_top = np.array(Image.fromarray(ext_top).filter(ImageFilter.GaussianBlur(radius=1.0)), dtype=np.uint8)
        k = min(14, sy, bot_cropped.shape[0])
        w = np.linspace(0.0, 1.0, k, dtype=np.float32)[:, None, None]
        ext_top[-k:] = np.clip(ext_top[-k:].astype(np.float32) * (1.0 - w) + bot_cropped[:k].astype(np.float32) * w, 0, 255).astype(np.uint8)
        arr = np.concatenate([ext_top, bot_cropped], axis=0)

    return Image.fromarray(arr, mode="RGB")


def normalize_all_backgrounds() -> list[Path]:
    SPRITES_DIR.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for age, src_name in BG_SOURCES.items():
        src_path = ARTIFACTS_DIR / src_name
        if not src_path.is_file():
            raise FileNotFoundError(f"Missing background artifact: {src_path}")
        sx, sy, fg_y, bot_mode = BG_TRANSFORMS[age]
        with Image.open(src_path) as raw:
            out = _reframe_bg(raw, shift_x=sx, shift_y=sy, fg_start_y=fg_y, bot_mode=bot_mode)
        dst = SPRITES_DIR / f"bg_age_{age}.png"
        out.save(dst, format="PNG", optimize=True)
        written.append(dst)
        if age == 1:
            bf = SPRITES_DIR / "bg_battlefield.png"
            out.save(bf, format="PNG", optimize=True)
            written.append(bf)
    return written


if __name__ == "__main__":
    paths = normalize_all_backgrounds()
    print(f"Normalized {len(paths)} backgrounds -> {[p.name for p in paths]}")
