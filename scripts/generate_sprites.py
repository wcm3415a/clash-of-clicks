#!/usr/bin/env python3
# coding: utf-8

"""Génère les sprites PNG RGBA HD (détourage chroma-key de assets/sprites_raw/ + peintres 2.5D) dans assets/sprites/."""

from __future__ import annotations

from collections import deque
import json
import math
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from svg_art import build_farm_svg, build_turret_svg, build_unit_svg, render_svg_to_image

ROOT_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT_DIR / "assets" / "sprites_raw"
OUT_DIR = ROOT_DIR / "assets" / "sprites"

SCALE = 3  # Supersampling 3x pour le repli procédural

P1_ACCENT = (66, 165, 245, 255)
P1_DARK = (26, 84, 152, 255)
P2_ACCENT = (239, 83, 80, 255)
P2_DARK = (148, 34, 34, 255)

GOLD = (247, 201, 72, 255)
GOLD_LIGHT = (255, 232, 148, 255)
GOLD_DARK = (164, 114, 22, 255)
DARK_OUTLINE = (16, 20, 30, 255)

IRON_LIGHT = (206, 218, 232, 255)
IRON_MID = (132, 146, 168, 255)
IRON_DARK = (66, 76, 94, 255)

WOOD_LIGHT = (166, 114, 72, 255)
WOOD_MID = (128, 84, 50, 255)
WOOD_DARK = (84, 52, 30, 255)

SKIN_LIGHT = (248, 212, 176, 255)
SKIN_TAN = (232, 184, 142, 255)
SKIN_DARK = (122, 82, 58, 255)

TARGET_SIZES: dict[str, tuple[int, int]] = {
    "hdv": (256, 304),
    "turret": (160, 160),
    "unit": (192, 224),
    "farm": (144, 144),
}

TEAM_BLUE = (34, 102, 232, 255)
TEAM_BLUE_LIGHT = (74, 134, 248, 255)
TEAM_BLUE_DARK = (22, 62, 162, 255)


# ---------------------------------------------------------------------------
# Pipeline HD : détourage chroma-key flood-fill, despill, P1/P2 HSV & cadrage
# ---------------------------------------------------------------------------

def _detect_bg_rgb(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    patch = max(4, min(12, h // 20, w // 20))
    corners = np.concatenate(
        [
            rgb[:patch, :patch].reshape(-1, 3),
            rgb[:patch, -patch:].reshape(-1, 3),
            rgb[-patch:, :patch].reshape(-1, 3),
            rgb[-patch:, -patch:].reshape(-1, 3),
        ],
        axis=0,
    )
    return np.median(corners, axis=0)


def _extract_subject_rgba(raw_img: Image.Image) -> Image.Image:
    rgba = np.array(raw_img.convert("RGBA"), dtype=np.float32)
    rgb = rgba[:, :, :3]
    h, w, _ = rgb.shape

    bg_rgb = _detect_bg_rgb(rgb)
    bg_r, bg_g, bg_b = float(bg_rgb[0]), float(bg_rgb[1]), float(bg_rgb[2])
    is_green_bg = (bg_g - max(bg_r, bg_b)) > 35.0
    is_magenta_bg = (min(bg_r, bg_b) - bg_g) > 35.0

    diff = rgb - bg_rgb.reshape(1, 1, 3)
    dist = np.sqrt(np.sum(diff * diff, axis=2))

    r_ch, g_ch, b_ch = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    if is_green_bg:
        excess = g_ch - np.maximum(r_ch, b_ch)
        candidate = (dist < 105.0) | ((excess > 38.0) & (g_ch > 105.0))
    elif is_magenta_bg:
        excess = np.minimum(r_ch, b_ch) - g_ch
        candidate = (dist < 105.0) | ((excess > 38.0) & (r_ch > 105.0) & (b_ch > 105.0))
    else:
        excess = np.zeros((h, w), dtype=np.float32)
        candidate = dist < 75.0

    # Flood-fill 4-connexe depuis les bords uniquement (préserve l'intérieur du sujet)
    bg_mask = np.zeros((h, w), dtype=bool)
    queue: deque[tuple[int, int]] = deque()
    for x in range(w):
        if candidate[0, x] and not bg_mask[0, x]:
            bg_mask[0, x] = True
            queue.append((0, x))
        if candidate[h - 1, x] and not bg_mask[h - 1, x]:
            bg_mask[h - 1, x] = True
            queue.append((h - 1, x))
    for y in range(1, h - 1):
        if candidate[y, 0] and not bg_mask[y, 0]:
            bg_mask[y, 0] = True
            queue.append((y, 0))
        if candidate[y, w - 1] and not bg_mask[y, w - 1]:
            bg_mask[y, w - 1] = True
            queue.append((y, w - 1))

    while queue:
        cy, cx = queue.popleft()
        if cy > 0 and candidate[cy - 1, cx] and not bg_mask[cy - 1, cx]:
            bg_mask[cy - 1, cx] = True
            queue.append((cy - 1, cx))
        if cy + 1 < h and candidate[cy + 1, cx] and not bg_mask[cy + 1, cx]:
            bg_mask[cy + 1, cx] = True
            queue.append((cy + 1, cx))
        if cx > 0 and candidate[cy, cx - 1] and not bg_mask[cy, cx - 1]:
            bg_mask[cy, cx - 1] = True
            queue.append((cy, cx - 1))
        if cx + 1 < w and candidate[cy, cx + 1] and not bg_mask[cy, cx + 1]:
            bg_mask[cy, cx + 1] = True
            queue.append((cy, cx + 1))

    # Éliminer aussi les poches chroma-key enfermées (ex. entre corde d'arc, rondins, bouclier)
    if is_green_bg:
        strict_chroma = (dist < 82.0) | ((excess > 55.0) & (g_ch > 150.0))
        bg_mask |= strict_chroma
    elif is_magenta_bg:
        strict_chroma = (dist < 82.0) | ((excess > 55.0) & (r_ch > 150.0) & (b_ch > 150.0))
        bg_mask |= strict_chroma

    # Anneau de bordure 2px autour du fond pour despill et adoucissement alpha
    dil1 = bg_mask.copy()
    dil1[1:, :] |= bg_mask[:-1, :]
    dil1[:-1, :] |= bg_mask[1:, :]
    dil1[:, 1:] |= bg_mask[:, :-1]
    dil1[:, :-1] |= bg_mask[:, 1:]

    dil2 = dil1.copy()
    dil2[1:, :] |= dil1[:-1, :]
    dil2[:-1, :] |= dil1[1:, :]
    dil2[:, 1:] |= dil1[:, :-1]
    dil2[:, :-1] |= dil1[:, 1:]
    dil2[1:, 1:] |= dil1[:-1, :-1]
    dil2[:-1, :-1] |= dil1[1:, 1:]
    dil2[1:, :-1] |= dil1[:-1, 1:]
    dil2[:-1, 1:] |= dil1[1:, :-1]

    border = dil2 & (~bg_mask)

    alpha = np.where(bg_mask, 0.0, 255.0)
    if is_green_bg:
        max_rb = np.maximum(r_ch, b_ch)
        spill = np.maximum(0.0, g_ch - max_rb)
        edge_fade = np.clip(1.0 - np.maximum(0.0, spill - 8.0) / 55.0, 0.12, 1.0)
        alpha[border] *= edge_fade[border]
        # Despill sur la bordure extérieure
        mask_despill = border & (g_ch > max_rb)
        rgb[:, :, 1][mask_despill] = max_rb[mask_despill]
    elif is_magenta_bg:
        min_rb = np.minimum(r_ch, b_ch)
        spill = np.maximum(0.0, min_rb - g_ch)
        edge_fade = np.clip(1.0 - np.maximum(0.0, spill - 8.0) / 55.0, 0.12, 1.0)
        alpha[border] *= edge_fade[border]
        mask_despill = border & (min_rb > g_ch)
        limit = g_ch[mask_despill] + 10.0
        rgb[:, :, 0][mask_despill] = np.minimum(rgb[:, :, 0][mask_despill], limit)
        rgb[:, :, 2][mask_despill] = np.minimum(rgb[:, :, 2][mask_despill], limit)

    out_arr = np.zeros((h, w, 4), dtype=np.uint8)
    out_arr[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out_arr[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    out_img = Image.fromarray(out_arr, mode="RGBA")

    # Adoucir légèrement la frange alpha sans flouter l'intérieur
    a_chan = out_img.split()[3]
    a_blur = a_chan.filter(ImageFilter.GaussianBlur(radius=0.6))
    a_np = np.array(a_chan, dtype=np.uint8)
    a_blur_np = np.array(a_blur, dtype=np.uint8)
    a_np[border] = a_blur_np[border]
    out_img.putalpha(Image.fromarray(a_np, mode="L"))
    return out_img


def _recolor_blue_to_red_hsv(img: Image.Image) -> Image.Image:
    """Convertit sélectivement les accents bleu royal (H 195°-252°) vers rouge équipe P2 en préservant le cyan."""
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    rgb = arr[:, :, :3] / 255.0
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]

    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    hue = np.zeros_like(cmax)
    nonzero = delta > 1e-5
    r_dom = nonzero & (cmax == r)
    g_dom = nonzero & (cmax == g)
    b_dom = nonzero & (cmax == b)

    hue[r_dom] = ((g[r_dom] - b[r_dom]) / delta[r_dom]) % 6.0
    hue[g_dom] = ((b[g_dom] - r[g_dom]) / delta[g_dom]) + 2.0
    hue[b_dom] = ((r[b_dom] - g[b_dom]) / delta[b_dom]) + 4.0
    hue_deg = (hue * 60.0) % 360.0

    sat = np.where(cmax > 1e-5, delta / np.maximum(cmax, 1e-5), 0.0)
    val = cmax

    # Bleu royal / cobalt : 207°..255°, saturation > 0.28, luminosité > 0.16 (préserve le cyan < 207°)
    mask = (arr[:, :, 3] > 10) & (hue_deg >= 207.0) & (hue_deg <= 255.0) & (sat > 0.28) & (val > 0.16)
    if np.any(mask):
        new_h = 3.0 / 60.0  # rouge équipe vif (3°)
        new_s = np.clip(sat[mask] * 1.06, 0.0, 1.0)
        new_v = val[mask]
        c = new_v * new_s
        x = c * (1.0 - abs((new_h % 2.0) - 1.0))
        m = new_v - c
        r[mask] = c + m
        g[mask] = x + m
        b[mask] = m

    out = arr.copy()
    out[:, :, 0] = np.clip(r * 255.0, 0, 255)
    out[:, :, 1] = np.clip(g * 255.0, 0, 255)
    out[:, :, 2] = np.clip(b * 255.0, 0, 255)
    return Image.fromarray(out.astype(np.uint8), mode="RGBA")


def _compose_final_sprite(
    subject_rgba: Image.Image,
    target_w: int,
    target_h: int,
    player_id: int,
    is_air: bool = False,
) -> Image.Image:
    # 1. Recadrage serré sur la bbox alpha > 16
    arr = np.array(subject_rgba)
    ys, xs = np.where(arr[:, :, 3] > 16)
    if len(xs) > 0 and len(ys) > 0:
        cropped = subject_rgba.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    else:
        cropped = subject_rgba

    if player_id == 2:
        cropped = cropped.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        cropped = _recolor_blue_to_red_hsv(cropped)

    # 2. Mise à l'échelle HD sans déformation
    margin_x = max(8, int(target_w * 0.05))
    margin_top = max(8, int(target_h * 0.04))
    shadow_zone = int(target_h * (0.20 if is_air else 0.10))
    avail_w = target_w - 2 * margin_x
    avail_h = target_h - margin_top - shadow_zone

    cw, ch = cropped.size
    ratio = min(avail_w / max(1, cw), avail_h / max(1, ch))
    new_w = max(1, int(round(cw * ratio)))
    new_h = max(1, int(round(ch * ratio)))
    resized = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)

    # 3. Ombre de contact douce + discret anneau d'équipe au sol
    canvas = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    sh_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh_layer)
    sh_w = int(target_w * (0.58 if is_air else 0.72))
    sh_h = max(12, int(target_h * 0.09))
    sh_x0 = (target_w - sh_w) // 2
    sh_y0 = target_h - sh_h - 4
    ring_col = (56, 152, 238, 95) if player_id == 1 else (235, 76, 72, 95)
    sd.ellipse([sh_x0 - 3, sh_y0 - 2, sh_x0 + sh_w + 3, sh_y0 + sh_h + 2], fill=ring_col)
    sd.ellipse([sh_x0 + 4, sh_y0 + 2, sh_x0 + sh_w - 4, sh_y0 + sh_h - 1], fill=(8, 12, 20, 130))
    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=3.5))
    canvas.alpha_composite(sh_layer)

    paste_x = (target_w - new_w) // 2
    paste_y = (target_h - shadow_zone - new_h) + (margin_top // 2)
    paste_y = max(2, min(target_h - new_h - 4, paste_y))
    canvas.alpha_composite(resized, (paste_x, paste_y))
    return canvas


# ---------------------------------------------------------------------------
# Repli procédural 2.5D si assets/sprites_raw/<nom>.png est absent
# ---------------------------------------------------------------------------

def _shade(color: tuple[int, int, int, int], factor: float) -> tuple[int, int, int, int]:
    r, g, b, a = color
    return (
        max(0, min(255, int(r * factor))),
        max(0, min(255, int(g * factor))),
        max(0, min(255, int(b * factor))),
        a,
    )


def _with_alpha(color: tuple[int, int, int, int], alpha: int) -> tuple[int, int, int, int]:
    return (color[0], color[1], color[2], max(0, min(255, alpha)))


def _new_canvas(w: int, h: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (w * SCALE, h * SCALE), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _finalize_proc(img: Image.Image, target_w: int, target_h: int, flip_x: bool = False) -> Image.Image:
    out = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    if flip_x:
        out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return out


def _draw_shadow(img: Image.Image, bbox: tuple[int, int, int, int], alpha: int = 120) -> None:
    x0, y0, x1, y1 = bbox
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse([c * SCALE for c in (x0 - 2, y0 - 1, x1 + 2, y1 + 2)], fill=(6, 10, 18, int(alpha * 0.6)))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=4.5))
    img.alpha_composite(sh)


def _draw_glow(
    img: Image.Image,
    cx: float,
    cy: float,
    radius: float,
    color: tuple[int, int, int, int],
    alpha: int = 160,
    blur_radius: float = 5.0,
) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.ellipse(
        [(cx - radius) * SCALE, (cy - radius) * SCALE, (cx + radius) * SCALE, (cy + radius) * SCALE],
        fill=_with_alpha(color, alpha),
    )
    layer = layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    img.alpha_composite(layer)


def _draw_poly(
    draw: ImageDraw.ImageDraw,
    pts: Iterable[tuple[float, float]],
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    width: int = 2,
) -> None:
    scaled = [(px * SCALE, py * SCALE) for px, py in pts]
    draw.polygon(scaled, fill=fill)
    if outline != (0, 0, 0, 0) and width > 0:
        closed = scaled + [scaled[0]]
        draw.line(closed, fill=outline, width=width, joint="curve")


def _draw_line(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    fill: tuple[int, int, int, int],
    width: int = 2,
) -> None:
    draw.line([(p0[0] * SCALE, p0[1] * SCALE), (p1[0] * SCALE, p1[1] * SCALE)], fill=fill, width=width)


def _draw_circle(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    highlight: bool = True,
    width: int = 2,
) -> None:
    draw.ellipse(
        [(cx - r) * SCALE, (cy - r) * SCALE, (cx + r) * SCALE, (cy + r) * SCALE],
        fill=fill,
        outline=outline,
        width=width,
    )
    if highlight and r >= 4:
        draw.arc(
            [(cx - r + 1.5) * SCALE, (cy - r + 1.5) * SCALE, (cx + r - 1.5) * SCALE, (cy + r - 1.5) * SCALE],
            15,
            115,
            fill=_shade(fill, 0.72),
            width=max(2, SCALE),
        )
        hr = max(1.5, r * 0.32)
        hx = cx - r * 0.34
        hy = cy - r * 0.34
        draw.ellipse(
            [(hx - hr) * SCALE, (hy - hr) * SCALE, (hx + hr) * SCALE, (hy + hr) * SCALE],
            fill=_shade(fill, 1.32),
        )


def _draw_capsule(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    radius: float = 5.0,
    width: int = 2,
) -> None:
    sx, sy, sw, sh = x * SCALE, y * SCALE, w * SCALE, h * SCALE
    rad = min(radius * SCALE, sw * 0.45, sh * 0.45)
    draw.rounded_rectangle([sx, sy, sx + sw, sy + sh], radius=rad, fill=fill, outline=outline, width=width)
    if sw >= 12 and sh >= 12:
        draw.rounded_rectangle(
            [sx + 3, sy + 3, sx + sw * 0.45, sy + sh * 0.55],
            radius=max(2, rad * 0.5),
            fill=_shade(fill, 1.18),
        )


def _iso_box(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    depth: float,
    front_col: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    texture: str | None = None,
) -> None:
    sx, sy, sw, sh, sd = x * SCALE, y * SCALE, w * SCALE, h * SCALE, depth * SCALE
    draw.rectangle([sx, sy, sx + sw, sy + sh], fill=front_col)
    draw.rectangle([sx + 2, sy + 2, sx + max(6, sw * 0.28), sy + sh - 2], fill=_shade(front_col, 1.14))
    draw.rectangle([sx + sw * 0.72, sy + 2, sx + sw - 2, sy + sh - 2], fill=_shade(front_col, 0.85))
    if texture == "stone" and w >= 14 and h >= 14:
        mortar = _shade(front_col, 0.62)
        brick_h = max(6, int(h // 4))
        for row_i, ry in enumerate(range(int(y) + brick_h, int(y + h - 2), brick_h)):
            _draw_line(draw, (x + 1, ry), (x + w - 1, ry), mortar, width=1)
            offset = (row_i % 2) * (brick_h // 2) + 4
            for rx in range(int(x) + offset, int(x + w - 3), max(8, brick_h + 2)):
                _draw_line(draw, (rx, ry - brick_h + 1), (rx, ry), mortar, width=1)
    elif texture == "metal" and w >= 12 and h >= 12:
        rivet_col = _shade(front_col, 1.35)
        for rx in (x + 3, x + w - 3):
            for ry in (y + 3, y + h - 3):
                draw.ellipse(
                    [(rx - 1.2) * SCALE, (ry - 1.2) * SCALE, (rx + 1.2) * SCALE, (ry + 1.2) * SCALE],
                    fill=rivet_col,
                )
    draw.rectangle([sx, sy, sx + sw, sy + sh], outline=outline, width=2)
    top_pts = [(x, y), (x + depth, y - depth * 0.5), (x + w + depth, y - depth * 0.5), (x + w, y)]
    _draw_poly(draw, top_pts, _shade(front_col, 1.24), outline=outline, width=2)
    side_pts = [(x + w, y), (x + w + depth, y - depth * 0.5), (x + w + depth, y + h - depth * 0.5), (x + w, y + h)]
    _draw_poly(draw, side_pts, _shade(front_col, 0.72), outline=outline, width=2)


def _proc_hdv(age: int, player_id: int) -> Image.Image:
    w, h = TARGET_SIZES["hdv"]
    img, d = _new_canvas(128, 152)
    _draw_shadow(img, (10, 128, 118, 146))
    d = ImageDraw.Draw(img)
    team_col = P1_ACCENT if player_id == 1 else P2_ACCENT
    wall_col = {
        1: WOOD_MID,
        2: (162, 118, 72, 255),
        3: (116, 124, 138, 255),
        4: (82, 118, 168, 255),
        5: (64, 72, 88, 255),
    }.get(age, IRON_MID)
    _iso_box(d, 22, 48, 76, 86, 12, wall_col)
    _draw_poly(d, [(20, 48), (60, 16), (100, 48)], team_col)
    return _finalize_proc(img, w, h, flip_x=(player_id == 2))


def _paint_turbolaser_sw(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    hull = (76, 84, 98, 255)
    hull_dark = (48, 54, 66, 255)
    hull_light = (134, 146, 164, 255)
    laser_green = (78, 248, 124, 255)
    # Lueur énergie verte aux bouches des canons
    _draw_glow(canvas, 446 / SCALE, 198 / SCALE, 44 / SCALE, laser_green, alpha=170, blur_radius=10.0)
    d = ImageDraw.Draw(canvas)
    # Socle octogonal impérial blindé + bande d'équipe bleu royal
    d.polygon([(112, 424), (146, 330), (358, 330), (394, 424)], fill=hull_dark, outline=DARK_OUTLINE, width=4)
    _draw_shaded_round_rect(d, 102, 404, 302, 46, hull, radius=12, width=4)
    d.rectangle([132, 368, 372, 390], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=3)
    # Évents lumineux verts
    for vx in (176, 238, 300):
        d.rounded_rectangle([vx, 342, vx + 30, 358], radius=4, fill=laser_green, outline=hull_dark, width=2)
    # Corps principal pivotant (tourelle anguleuse Star Wars)
    d.polygon([(134, 330), (154, 174), (318, 166), (346, 330)], fill=hull, outline=DARK_OUTLINE, width=4)
    d.polygon([(164, 186), (308, 180), (324, 250), (154, 250)], fill=hull_light, outline=DARK_OUTLINE, width=3)
    # Plaque d'équipe latérale
    d.polygon([(182, 260), (294, 260), (282, 314), (194, 314)], fill=TEAM_BLUE, outline=hull_light, width=3)
    # Canons jumelés turbolaser pointés vers la droite
    for cy in (184, 224):
        _draw_shaded_round_rect(d, 308, cy, 134, 24, hull_dark, radius=6, width=3)
        _draw_shaded_round_rect(d, 420, cy + 3, 28, 18, hull_light, radius=4, width=3)
        d.ellipse([438, cy + 4, 456, cy + 20], fill=laser_green)
    # Antenne radar supérieure
    d.line([(208, 172), (186, 98)], fill=hull_light, width=8)
    _draw_shaded_ellipse(d, 186, 92, 14, 14, TEAM_BLUE_LIGHT, outline=DARK_OUTLINE, width=3)


def _proc_turret(turret_id: str, player_id: int) -> Image.Image:
    w, h = TARGET_SIZES["turret"]
    if turret_id == "turbolaser_sw":
        master = render_svg_to_image(build_turret_svg(turret_id), size=1024)
        return _compose_final_sprite(master, w, h, player_id, is_air=False)
    img, d = _new_canvas(80, 80)
    _draw_shadow(img, (12, 62, 68, 75))
    d = ImageDraw.Draw(img)
    team_col = P1_ACCENT if player_id == 1 else P2_ACCENT
    _iso_box(d, 18, 36, 38, 34, 8, IRON_MID)
    _draw_circle(d, 38, 24, 12, team_col)
    return _finalize_proc(img, w, h, flip_x=(player_id == 2))


def _apply_cel_outline(
    img: Image.Image,
    thickness: int = 5,
    outline_col: tuple[int, int, int, int] = (18, 20, 30, 255),
) -> Image.Image:
    """Ajoute un contour cel-shaded net et homogène autour de la silhouette solide (sans cerner les halos doux)."""
    arr = np.array(img.convert("RGBA"), dtype=np.uint8)
    alpha = arr[:, :, 3] > 140
    dil = alpha.copy()
    for _ in range(max(1, thickness)):
        nxt = dil.copy()
        nxt[1:, :] |= dil[:-1, :]
        nxt[:-1, :] |= dil[1:, :]
        nxt[:, 1:] |= dil[:, :-1]
        nxt[:, :-1] |= dil[:, 1:]
        nxt[1:, 1:] |= dil[:-1, :-1]
        nxt[:-1, :-1] |= dil[1:, 1:]
        nxt[1:, :-1] |= dil[:-1, 1:]
        nxt[:-1, 1:] |= dil[1:, :-1]
        dil = nxt
    ring = dil & (~alpha)
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out_arr = np.array(out, dtype=np.uint8)
    out_arr[ring] = outline_col
    outline_layer = Image.fromarray(out_arr, mode="RGBA")
    outline_layer.alpha_composite(img)
    return outline_layer


def _apply_directional_shading(img: Image.Image, strength: float = 0.22) -> Image.Image:
    """Ajoute un modelé pictural 2.5D (lumière chaude haut-gauche, ombre bas-droite)."""
    arr = np.array(img.convert("RGBA"), dtype=np.float32)
    h, w, _ = arr.shape
    ys = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xs = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    light = 1.0 - strength * (0.62 * xs + 0.78 * ys)
    # Légère lueur de bord supérieur
    alpha = arr[:, :, 3]
    opaque = alpha > 16
    for ch_i, tint in enumerate((1.03, 1.01, 0.97)):
        arr[:, :, ch_i] = np.where(opaque, np.clip(arr[:, :, ch_i] * light * tint, 0.0, 255.0), arr[:, :, ch_i])
    return Image.fromarray(arr.astype(np.uint8), mode="RGBA")


def _draw_shaded_ellipse(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    width: int = 3,
    spec: bool = True,
) -> None:
    box = [cx - rx, cy - ry, cx + rx, cy + ry]
    draw.ellipse(box, fill=fill)
    # Ombre inférieure droite en croissant
    draw.arc([cx - rx + 2, cy - ry + 2, cx + rx - 2, cy + ry - 2], 12, 130, fill=_shade(fill, 0.68), width=max(3, int(min(rx, ry) * 0.28)))
    # Volume haut-gauche
    if rx >= 8 and ry >= 8:
        draw.ellipse(
            [cx - rx * 0.72, cy - ry * 0.72, cx + rx * 0.38, cy + ry * 0.35],
            fill=_shade(fill, 1.13),
        )
    if spec and rx >= 10 and ry >= 10:
        draw.ellipse(
            [cx - rx * 0.52, cy - ry * 0.56, cx - rx * 0.08, cy - ry * 0.16],
            fill=_shade(fill, 1.28),
        )
    if width > 0 and outline[3] > 0:
        draw.ellipse(box, outline=outline, width=width)


def _draw_shaded_limb(
    draw: ImageDraw.ImageDraw,
    p0: tuple[float, float],
    p1: tuple[float, float],
    thickness: float,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    width: int = 3,
) -> None:
    r = thickness * 0.5
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = max(1e-4, float(np.hypot(dx, dy)))
    nx, ny = -dy / length, dx / length
    # Contour extérieur
    if width > 0 and outline[3] > 0:
        ro = r + width
        poly_o = [
            (p0[0] + nx * ro, p0[1] + ny * ro),
            (p1[0] + nx * ro, p1[1] + ny * ro),
            (p1[0] - nx * ro, p1[1] - ny * ro),
            (p0[0] - nx * ro, p0[1] - ny * ro),
        ]
        draw.ellipse([p0[0] - ro, p0[1] - ro, p0[0] + ro, p0[1] + ro], fill=outline)
        draw.ellipse([p1[0] - ro, p1[1] - ro, p1[0] + ro, p1[1] + ro], fill=outline)
        draw.polygon(poly_o, fill=outline)
    # Corps principal
    poly = [
        (p0[0] + nx * r, p0[1] + ny * r),
        (p1[0] + nx * r, p1[1] + ny * r),
        (p1[0] - nx * r, p1[1] - ny * r),
        (p0[0] - nx * r, p0[1] - ny * r),
    ]
    draw.ellipse([p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r], fill=fill)
    draw.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=fill)
    draw.polygon(poly, fill=fill)
    # Reflet côté lumière
    rl = r * 0.45
    off = r * 0.25
    poly_h = [
        (p0[0] + nx * (off + rl), p0[1] + ny * (off + rl)),
        (p1[0] + nx * (off + rl), p1[1] + ny * (off + rl)),
        (p1[0] + nx * (off - rl), p1[1] + ny * (off - rl)),
        (p0[0] + nx * (off - rl), p0[1] + ny * (off - rl)),
    ]
    draw.polygon(poly_h, fill=_shade(fill, 1.16))


def _draw_shaded_round_rect(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    fill: tuple[int, int, int, int],
    radius: float = 12.0,
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    width: int = 3,
) -> None:
    rad = min(radius, w * 0.45, h * 0.45)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=rad, fill=fill)
    draw.rounded_rectangle([x + 3, y + 3, x + w * 0.58, y + h * 0.48], radius=max(2.0, rad * 0.55), fill=_shade(fill, 1.16))
    draw.rounded_rectangle([x + w * 0.25, y + h * 0.70, x + w - 3, y + h - 3], radius=max(2.0, rad * 0.45), fill=_shade(fill, 0.78))
    if width > 0 and outline[3] > 0:
        draw.rounded_rectangle([x, y, x + w, y + h], radius=rad, outline=outline, width=width)


def _draw_belt_and_buckle(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    belt_col: tuple[int, int, int, int] = TEAM_BLUE,
    buckle_x_frac: float = 0.62,
) -> None:
    _draw_shaded_round_rect(draw, x, y, w, h, belt_col, radius=h * 0.38, width=3)
    bx = x + w * buckle_x_frac - h * 0.62
    by = y - 3
    bw = h * 1.24
    bh = h + 6
    _draw_shaded_round_rect(draw, bx, by, bw, bh, GOLD, radius=5, width=3)
    draw.rounded_rectangle([bx + 5, by + 5, bx + bw - 5, by + bh - 5], radius=2, fill=_shade(belt_col, 0.72), outline=GOLD_DARK, width=2)


def _draw_cartoon_eye(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    iris_col: tuple[int, int, int, int],
    brow_col: tuple[int, int, int, int] | None = None,
    brow_tilt: float = -3.0,
) -> None:
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(248, 250, 252, 255), outline=DARK_OUTLINE, width=2)
    ir = min(rx, ry) * 0.72
    draw.ellipse([cx - ir + 1, cy - ir, cx + ir + 1, cy + ir], fill=iris_col)
    pr = ir * 0.52
    draw.ellipse([cx - pr + 1, cy - pr, cx + pr + 1, cy + pr], fill=(16, 18, 24, 255))
    sr = max(1.8, ir * 0.28)
    draw.ellipse([cx - ir * 0.35, cy - ir * 0.45, cx - ir * 0.35 + sr * 2, cy - ir * 0.45 + sr * 2], fill=(255, 255, 255, 255))
    if brow_col is not None:
        draw.line(
            [(cx - rx - 3, cy - ry - 3 + brow_tilt), (cx + rx + 3, cy - ry - 3 - brow_tilt)],
            fill=brow_col,
            width=max(4, int(ry * 0.65)),
        )


def _draw_boots(
    draw: ImageDraw.ImageDraw,
    feet: list[tuple[float, float]],
    boot_col: tuple[int, int, int, int] = WOOD_DARK,
    cuff_col: tuple[int, int, int, int] = WOOD_MID,
    scale_x: float = 1.0,
) -> None:
    for fx, fy in feet:
        bw, bh = 54 * scale_x, 30
        _draw_shaded_round_rect(draw, fx - bw * 0.35, fy - bh * 0.45, bw, bh, boot_col, radius=12, width=3)
        _draw_shaded_round_rect(draw, fx - bw * 0.38, fy - bh * 0.75, bw * 0.78, 16, cuff_col, radius=6, width=3)
        draw.line([(fx - bw * 0.32, fy + bh * 0.48), (fx + bw * 0.60, fy + bh * 0.48)], fill=(38, 24, 16, 255), width=4)


# --- Âge 1 : Jurassic Park ---


def _paint_velociraptor(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    skin = (92, 168, 74, 255)
    skin_dark = (58, 114, 48, 255)
    belly = (206, 214, 138, 255)
    stripe = (42, 72, 34, 255)
    # Queue tendue à l'arrière avec rayures
    d.polygon([(224, 276), (62, 214), (78, 246), (218, 308)], fill=skin_dark, outline=DARK_OUTLINE, width=3)
    for sx in (110, 146, 182):
        d.polygon([(sx, 232), (sx + 14, 238), (sx + 8, 266), (sx - 6, 258)], fill=stripe)
    # Pattes arrières puissantes + griffe en faucille
    _draw_shaded_limb(d, (218, 318), (194, 424), 28, skin_dark)
    _draw_shaded_limb(d, (268, 318), (294, 424), 30, skin)
    for fx in (194, 294):
        d.polygon([(fx - 12, 424), (fx + 44, 442), (fx + 10, 446)], fill=skin_dark, outline=DARK_OUTLINE, width=3)
        d.polygon([(fx + 16, 424), (fx + 42, 398), (fx + 26, 428)], fill=(246, 242, 224, 255), outline=DARK_OUTLINE, width=2)
    # Corps agile incliné + ventre clair + harnais équipe
    _draw_shaded_ellipse(d, 248, 278, 72, 50, skin, width=3)
    _draw_shaded_ellipse(d, 256, 300, 52, 26, belly, width=2)
    d.polygon([(218, 232), (244, 230), (266, 316), (238, 320)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=3)
    # Patte avant griffue (arm_front / arm_back)
    _draw_shaded_limb(d, (214, 266), (176, 324), 18, skin_dark)
    _draw_shaded_limb(d, (292, 264), (350, 294), 20, skin)
    d.polygon([(350, 286), (378, 298), (352, 308)], fill=(246, 242, 224, 255), outline=DARK_OUTLINE, width=2)
    # Cou + tête effilée + mâchoire entrouverte avec dents
    d.polygon([(274, 252), (318, 168), (354, 186), (310, 276)], fill=skin, outline=DARK_OUTLINE, width=3)
    d.polygon([(322, 164), (438, 182), (424, 206), (332, 202)], fill=skin, outline=DARK_OUTLINE, width=3)
    d.polygon([(334, 206), (422, 228), (410, 242), (326, 222)], fill=skin_dark, outline=DARK_OUTLINE, width=3)
    for tx in range(348, 420, 16):
        d.polygon([(tx, 200), (tx + 6, 214), (tx + 12, 202)], fill=(252, 250, 240, 255))
    _draw_cartoon_eye(d, 356, 178, 10, 9, (250, 184, 34, 255), stripe, brow_tilt=-4.0)


def _paint_dilophosaure(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    skin = (46, 164, 144, 255)
    skin_dark = (28, 108, 96, 255)
    venom = (148, 252, 56, 255)
    # Queue + halo venin
    _draw_glow(canvas, 428 / SCALE, 198 / SCALE, 38 / SCALE, venom, alpha=170, blur_radius=10.0)
    d = ImageDraw.Draw(canvas)
    d.polygon([(216, 290), (68, 260), (88, 296), (222, 326)], fill=skin_dark, outline=DARK_OUTLINE, width=3)
    # Pattes
    _draw_shaded_limb(d, (214, 324), (192, 426), 26, skin_dark)
    _draw_shaded_limb(d, (272, 324), (300, 426), 28, skin)
    _draw_boots(d, [(188, 438), (298, 438)], boot_col=skin_dark, cuff_col=skin, scale_x=0.88)
    # Corps + collier d'équipe
    _draw_shaded_ellipse(d, 246, 288, 66, 54, skin, width=3)
    _draw_shaded_round_rect(d, 214, 244, 72, 24, TEAM_BLUE, radius=10, width=3)
    # Patte avant droite levée
    _draw_shaded_limb(d, (286, 266), (344, 298), 18, skin)
    _draw_shaded_limb(d, (206, 270), (168, 320), 18, skin_dark)
    # Grande collerette déployée derrière la tête (bandes équipe & or)
    d.polygon([(242, 134), (274, 82), (330, 102), (344, 178), (302, 232), (242, 210)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=3)
    for ang_y in (112, 146, 180):
        d.line([(264, 158), (332, ang_y)], fill=GOLD, width=6)
    # Tête + double crête + jet de venin acide
    _draw_shaded_ellipse(d, 330, 182, 48, 32, skin, width=3)
    d.polygon([(304, 154), (328, 120), (356, 154)], fill=GOLD, outline=DARK_OUTLINE, width=3)
    d.polygon([(364, 182), (454, 166), (446, 214), (360, 202)], fill=venom, outline=(68, 158, 22, 255), width=2)
    _draw_cartoon_eye(d, 340, 172, 9, 9, (255, 220, 48, 255), skin_dark, brow_tilt=-3.5)


def _paint_trex(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    skin = (146, 86, 54, 255)
    skin_dark = (96, 54, 34, 255)
    belly = (214, 174, 124, 255)
    # Lourde queue
    d.polygon([(192, 266), (44, 202), (56, 256), (188, 334)], fill=skin_dark, outline=DARK_OUTLINE, width=4)
    # Pattes massives
    _draw_shaded_limb(d, (206, 316), (182, 424), 48, skin_dark)
    _draw_shaded_limb(d, (278, 316), (308, 424), 50, skin)
    for fx in (176, 304):
        _draw_shaded_round_rect(d, fx - 18, 412, 68, 34, skin_dark, radius=10, width=3)
    # Corps colossale + ventre + selle/plastron de guerre équipe bleu royal
    _draw_shaded_ellipse(d, 238, 264, 96, 82, skin, width=4)
    _draw_shaded_ellipse(d, 254, 294, 72, 42, belly, width=2)
    d.polygon([(176, 206), (254, 198), (272, 286), (192, 298)], fill=TEAM_BLUE, outline=GOLD, width=3)
    # Minuscules pattes avant emblématiques
    _draw_shaded_limb(d, (194, 258), (168, 298), 20, skin_dark)
    _draw_shaded_limb(d, (316, 252), (366, 276), 22, skin)
    # Énorme tête de T-Rex + mâchoire ouverte armée de crocs
    d.polygon([(274, 114), (446, 122), (434, 184), (294, 186)], fill=skin, outline=DARK_OUTLINE, width=4)
    d.polygon([(304, 192), (424, 224), (402, 254), (288, 220)], fill=skin_dark, outline=DARK_OUTLINE, width=4)
    for tx in range(324, 426, 22):
        d.polygon([(tx, 180), (tx + 9, 206), (tx + 18, 182)], fill=(252, 248, 232, 255), outline=DARK_OUTLINE, width=2)
        d.polygon([(tx + 6, 222), (tx + 13, 202), (tx + 20, 224)], fill=(252, 248, 232, 255), outline=DARK_OUTLINE, width=2)
    _draw_cartoon_eye(d, 344, 146, 12, 11, (255, 196, 36, 255), skin_dark, brow_tilt=-4.5)


# --- Âge 2 : Astérix & Obélix ---


def _paint_asterix(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    skin = SKIN_LIGHT
    vest = (38, 42, 54, 255)
    wing_col = (244, 248, 255, 255)
    # Cape flottante bleu royal
    d.polygon([(208, 222), (126, 348), (222, 356), (254, 236)], fill=TEAM_BLUE_DARK, outline=DARK_OUTLINE, width=3)
    # Jambes & braies équipe bleu royal + sandales
    _draw_shaded_limb(d, (224, 342), (200, 428), 28, TEAM_BLUE)
    _draw_shaded_limb(d, (278, 342), (304, 428), 28, TEAM_BLUE_LIGHT)
    _draw_boots(d, [(194, 442), (300, 442)], boot_col=WOOD_MID, cuff_col=WOOD_LIGHT, scale_x=0.95)
    # Gourde dorée à la ceinture + glaive
    _draw_shaded_ellipse(d, 196, 336, 20, 22, GOLD, outline=WOOD_DARK, width=3)
    d.polygon([(344, 272), (434, 186), (446, 200), (358, 286)], fill=IRON_LIGHT, outline=DARK_OUTLINE, width=3)
    _draw_shaded_round_rect(d, 330, 266, 36, 14, GOLD, radius=5, width=3)
    # Torse gilet noir + ceinture jaune/or
    _draw_shaded_ellipse(d, 250, 282, 52, 62, vest, width=3)
    _draw_belt_and_buckle(d, 200, 314, 102, 20, GOLD_DARK, 0.62)
    # Bras
    _draw_shaded_limb(d, (206, 244), (170, 310), 22, skin)
    _draw_shaded_limb(d, (292, 244), (344, 284), 24, skin)
    _draw_shaded_ellipse(d, 348, 286, 16, 15, skin, width=3)
    # Tête expressive + gros nez gaulois + épaisse moustache blonde
    _draw_shaded_ellipse(d, 254, 184, 52, 50, skin, width=3)
    _draw_cartoon_eye(d, 242, 174, 10, 10, (78, 156, 224, 255), GOLD_DARK, brow_tilt=-3.5)
    _draw_cartoon_eye(d, 280, 174, 10, 10, (78, 156, 224, 255), GOLD_DARK, brow_tilt=3.5)
    _draw_shaded_ellipse(d, 264, 190, 18, 14, (242, 182, 148, 255), width=2)
    d.polygon([(206, 210), (242, 198), (264, 208), (288, 198), (324, 210), (296, 232), (264, 220), (232, 232)], fill=GOLD_LIGHT, outline=DARK_OUTLINE, width=3)
    # Casque gaulois à grandes ailes blanches
    _draw_shaded_ellipse(d, 252, 144, 54, 34, IRON_MID, width=3)
    d.polygon([(204, 142), (144, 88), (170, 148), (208, 158)], fill=wing_col, outline=DARK_OUTLINE, width=3)
    d.polygon([(296, 142), (358, 86), (330, 148), (294, 158)], fill=wing_col, outline=DARK_OUTLINE, width=3)


def _paint_panoramix(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    robe = (238, 240, 248, 255)
    beard = (248, 250, 255, 255)
    potion_green = (96, 246, 128, 255)
    _draw_glow(canvas, 374 / SCALE, 236 / SCALE, 44 / SCALE, potion_green, alpha=180, blur_radius=10.0)
    d = ImageDraw.Draw(canvas)
    # Longue cape rouge/bleu équipe
    d.polygon([(192, 212), (138, 424), (248, 424), (272, 224)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=3)
    # Longue robe blanche de druide
    d.polygon([(192, 214), (296, 214), (324, 434), (168, 434)], fill=robe, outline=DARK_OUTLINE, width=3)
    _draw_boots(d, [(204, 444), (278, 444)], boot_col=WOOD_MID, cuff_col=WOOD_LIGHT)
    _draw_belt_and_buckle(d, 196, 300, 98, 18, TEAM_BLUE_DARK, 0.58)
    # Bras gauche tenant serpe d'or + bras droit levant fiole explosive
    _draw_shaded_limb(d, (200, 236), (162, 310), 24, robe)
    d.arc([124, 266, 178, 322], 120, 320, fill=GOLD, width=10)
    _draw_shaded_limb(d, (288, 234), (354, 264), 24, robe)
    # Fiole lumineuse
    _draw_shaded_ellipse(d, 376, 246, 26, 28, potion_green, outline=DARK_OUTLINE, width=3)
    _draw_shaded_round_rect(d, 368, 206, 16, 20, (216, 246, 255, 255), radius=4, width=3)
    # Tête + immense barbe blanche + capuche druide
    _draw_shaded_ellipse(d, 254, 164, 44, 46, SKIN_LIGHT, width=3)
    d.polygon([(208, 178), (218, 312), (254, 344), (290, 310), (298, 178)], fill=beard, outline=DARK_OUTLINE, width=3)
    _draw_cartoon_eye(d, 244, 152, 8, 8, (76, 148, 212, 255), beard, brow_tilt=-2.0)
    _draw_cartoon_eye(d, 276, 152, 8, 8, (76, 148, 212, 255), beard, brow_tilt=2.0)
    _draw_shaded_ellipse(d, 252, 126, 48, 22, TEAM_BLUE, width=3)


def _paint_obelix(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    skin = SKIN_LIGHT
    braid = (214, 92, 34, 255)
    # Jambes & gros pantalon à rayures équipe / blanches
    _draw_shaded_limb(d, (206, 352), (186, 434), 46, TEAM_BLUE)
    _draw_shaded_limb(d, (292, 352), (314, 434), 46, TEAM_BLUE)
    _draw_boots(d, [(182, 444), (314, 444)], boot_col=WOOD_MID, cuff_col=WOOD_LIGHT, scale_x=1.2)
    # Énorme menhir porté sur le dos / épaule droite
    d.polygon([(112, 142), (184, 86), (256, 144), (232, 342), (118, 330)], fill=(142, 148, 162, 255), outline=DARK_OUTLINE, width=4)
    d.line([(152, 140), (144, 294)], fill=(108, 114, 128, 255), width=5)
    # Ventre énorme à rayures blanches et TEAM_BLUE + ceinture verte
    _draw_shaded_ellipse(d, 260, 296, 102, 92, (244, 246, 252, 255), width=4)
    for sx in (188, 224, 260, 296, 332):
        d.rectangle([sx - 10, 224, sx + 10, 366], fill=TEAM_BLUE)
    _draw_shaded_ellipse(d, 260, 296, 102, 92, (0, 0, 0, 0), outline=DARK_OUTLINE, width=4)
    _draw_belt_and_buckle(d, 168, 256, 184, 24, (64, 148, 68, 255), 0.62)
    # Torse nu & gros bras
    _draw_shaded_ellipse(d, 258, 206, 62, 48, skin, width=3)
    _draw_shaded_limb(d, (194, 204), (154, 276), 40, skin)
    _draw_shaded_limb(d, (324, 206), (374, 286), 42, skin)
    _draw_shaded_ellipse(d, 382, 296, 25, 24, skin, width=3)
    # Tête + tresses rousses + petit casque
    _draw_shaded_ellipse(d, 262, 134, 46, 46, skin, width=3)
    _draw_shaded_ellipse(d, 212, 152, 14, 26, braid, width=3)
    _draw_shaded_ellipse(d, 312, 152, 14, 26, braid, width=3)
    _draw_cartoon_eye(d, 250, 126, 8, 8, (76, 148, 212, 255), braid, brow_tilt=-2.0)
    _draw_cartoon_eye(d, 284, 126, 8, 8, (76, 148, 212, 255), braid, brow_tilt=2.0)
    _draw_shaded_ellipse(d, 262, 96, 36, 18, IRON_MID, width=3)


# --- Âge 3 : Le Seigneur des Anneaux ---


def _paint_aragorn(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    cloak = (48, 62, 54, 255)
    hair = (58, 42, 34, 255)
    # Cape de rôdeur derrière
    d.polygon([(204, 202), (118, 412), (242, 418), (274, 218)], fill=cloak, outline=DARK_OUTLINE, width=3)
    # Jambes
    _draw_shaded_limb(d, (224, 342), (204, 434), 28, IRON_DARK)
    _draw_shaded_limb(d, (278, 342), (302, 434), 28, WOOD_DARK)
    _draw_boots(d, [(198, 444), (298, 444)], boot_col=WOOD_DARK, cuff_col=WOOD_MID)
    # Grande épée Andúril brillante vers l'avant
    d.polygon([(344, 282), (452, 114), (464, 126), (362, 294)], fill=IRON_LIGHT, outline=DARK_OUTLINE, width=3)
    d.line([(356, 280), (454, 122)], fill=(255, 255, 255, 255), width=4)
    _draw_shaded_round_rect(d, 326, 272, 46, 12, IRON_LIGHT, radius=4, width=3)
    # Tunique sombre + tabard Gondor/équipe bleu royal
    _draw_shaded_round_rect(d, 204, 210, 96, 134, (44, 48, 58, 255), radius=20, width=3)
    d.polygon([(224, 218), (282, 218), (290, 344), (218, 344)], fill=TEAM_BLUE, outline=GOLD_LIGHT, width=2)
    _draw_belt_and_buckle(d, 202, 304, 100, 18, WOOD_DARK, 0.58)
    # Bras
    _draw_shaded_limb(d, (200, 236), (170, 308), 24, cloak)
    _draw_shaded_limb(d, (296, 236), (344, 282), 24, cloak)
    # Tête barbue + cheveux longs bruns
    d.polygon([(204, 152), (186, 224), (222, 220)], fill=hair, outline=DARK_OUTLINE, width=3)
    _draw_shaded_ellipse(d, 254, 162, 44, 46, SKIN_TAN, width=3)
    d.polygon([(214, 140), (254, 110), (296, 140), (282, 152), (224, 152)], fill=hair, outline=DARK_OUTLINE, width=3)
    d.polygon([(222, 182), (254, 214), (288, 182)], fill=hair, outline=DARK_OUTLINE, width=2)
    _draw_cartoon_eye(d, 244, 156, 8, 8, (76, 116, 148, 255), hair, brow_tilt=-3.0)
    _draw_cartoon_eye(d, 278, 156, 8, 8, (76, 116, 148, 255), hair, brow_tilt=3.0)


def _paint_legolas(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    tunic = (58, 108, 66, 255)
    hair = GOLD_LIGHT
    # Carquois sur le dos + flèches
    d.polygon([(176, 194), (218, 178), (236, 294), (194, 304)], fill=WOOD_MID, outline=DARK_OUTLINE, width=3)
    # Jambes agiles
    _draw_shaded_limb(d, (226, 336), (196, 434), 24, WOOD_DARK)
    _draw_shaded_limb(d, (274, 336), (304, 434), 24, WOOD_MID)
    _draw_boots(d, [(190, 444), (300, 444)], boot_col=(68, 92, 54, 255), cuff_col=GOLD_DARK, scale_x=0.92)
    # Tunique elfique + écharpe équipe bleu royal
    _draw_shaded_round_rect(d, 212, 208, 80, 128, tunic, radius=18, width=3)
    d.polygon([(216, 210), (242, 210), (288, 332), (260, 336)], fill=TEAM_BLUE, outline=GOLD, width=2)
    # Grand arc elfique doré bandé vers la droite
    d.arc([284, 124, 384, 344], -75, 75, fill=GOLD, width=10)
    d.line([(336, 134), (336, 334)], fill=(236, 244, 255, 255), width=3)
    d.line([(304, 236), (424, 236)], fill=WOOD_LIGHT, width=6)
    d.polygon([(414, 224), (448, 236), (414, 248)], fill=IRON_LIGHT, outline=DARK_OUTLINE, width=2)
    # Bras
    _draw_shaded_limb(d, (216, 232), (298, 236), 20, tunic)
    _draw_shaded_limb(d, (284, 232), (356, 236), 20, tunic)
    # Tête elfe + longs cheveux blonds
    d.polygon([(210, 136), (186, 244), (222, 242), (246, 152)], fill=hair, outline=DARK_OUTLINE, width=3)
    _draw_shaded_ellipse(d, 254, 158, 40, 44, SKIN_LIGHT, width=3)
    d.polygon([(214, 136), (254, 108), (294, 136), (280, 148), (224, 148)], fill=hair, outline=DARK_OUTLINE, width=3)
    _draw_cartoon_eye(d, 248, 154, 8, 8, (64, 168, 224, 255), GOLD_DARK, brow_tilt=-2.5)
    _draw_cartoon_eye(d, 278, 154, 8, 8, (64, 168, 224, 255), GOLD_DARK, brow_tilt=2.5)


def _paint_troll(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    skin = (108, 114, 126, 255)
    skin_dark = (72, 78, 90, 255)
    # Jambes massives
    _draw_shaded_limb(d, (200, 342), (178, 434), 52, skin_dark)
    _draw_shaded_limb(d, (300, 342), (324, 434), 52, skin)
    _draw_shaded_round_rect(d, 150, 418, 66, 32, skin_dark, radius=10, width=3)
    _draw_shaded_round_rect(d, 294, 418, 66, 32, skin_dark, radius=10, width=3)
    # Corps bossu colossale + pagne équipe bleu royal
    _draw_shaded_ellipse(d, 248, 258, 106, 102, skin, width=4)
    d.polygon([(176, 304), (324, 304), (308, 364), (192, 364)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=3)
    # Bras gauche massif + bras droit armé d'une énorme massue cloutée
    _draw_shaded_limb(d, (166, 220), (130, 322), 46, skin_dark)
    _draw_shaded_limb(d, (324, 220), (376, 296), 48, skin)
    d.polygon([(364, 308), (434, 124), (464, 138), (394, 320)], fill=WOOD_MID, outline=DARK_OUTLINE, width=4)
    for sx, sy in [(420, 156), (446, 174), (402, 206)]:
        _draw_shaded_ellipse(d, sx, sy, 10, 10, IRON_LIGHT, width=2)
    # Tête trapue encastrée + défenses
    _draw_shaded_ellipse(d, 256, 152, 54, 48, skin, width=4)
    d.polygon([(224, 176), (234, 154), (244, 178)], fill=(246, 242, 224, 255), outline=DARK_OUTLINE, width=2)
    d.polygon([(276, 176), (286, 154), (296, 178)], fill=(246, 242, 224, 255), outline=DARK_OUTLINE, width=2)
    _draw_cartoon_eye(d, 242, 144, 9, 8, (255, 168, 36, 255), skin_dark, brow_tilt=-4.5)
    _draw_cartoon_eye(d, 280, 144, 9, 8, (255, 168, 36, 255), skin_dark, brow_tilt=4.5)


# --- Âge 4 : Marvel ---


def _paint_captain_america(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    suit = TEAM_BLUE
    # Jambes & bottes rouges/équipe
    _draw_shaded_limb(d, (226, 336), (202, 434), 30, suit)
    _draw_shaded_limb(d, (278, 336), (304, 434), 30, suit)
    _draw_boots(d, [(196, 444), (300, 444)], boot_col=(186, 42, 42, 255), cuff_col=(224, 62, 62, 255))
    # Torse tactique bleu + bande blanche/rouge + étoile blanche poitrail
    _draw_shaded_round_rect(d, 202, 208, 100, 130, suit, radius=22, width=3)
    d.rectangle([206, 284, 298, 316], fill=(244, 248, 255, 255))
    for rx in (224, 252, 280):
        d.rectangle([rx - 7, 284, rx + 7, 316], fill=(208, 46, 46, 255))
    _draw_shaded_ellipse(d, 252, 248, 16, 16, (248, 250, 255, 255), outline=DARK_OUTLINE, width=2)
    # Bras gauche & casque
    _draw_shaded_limb(d, (198, 232), (166, 304), 24, suit)
    _draw_shaded_ellipse(d, 254, 154, 44, 46, suit, width=3)
    d.ellipse([226, 158, 288, 198], fill=SKIN_LIGHT)
    _draw_cartoon_eye(d, 244, 158, 8, 8, (76, 148, 212, 255), suit, brow_tilt=-3.0)
    _draw_cartoon_eye(d, 276, 158, 8, 8, (76, 148, 212, 255), suit, brow_tilt=3.0)
    # Grand bouclier vibranium en avant-plan droit
    _draw_shaded_limb(d, (296, 234), (344, 266), 24, suit)
    cx, cy = 354, 268
    _draw_shaded_ellipse(d, cx, cy, 62, 66, (206, 44, 44, 255), outline=DARK_OUTLINE, width=3)
    _draw_shaded_ellipse(d, cx, cy, 46, 50, (246, 248, 255, 255), outline=DARK_OUTLINE, width=2)
    _draw_shaded_ellipse(d, cx, cy, 30, 32, (206, 44, 44, 255), outline=DARK_OUTLINE, width=2)
    _draw_shaded_ellipse(d, cx, cy, 18, 20, TEAM_BLUE, outline=DARK_OUTLINE, width=2)


def _paint_iron_man(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    crimson = (196, 38, 38, 255)
    reactor_cyan = (82, 240, 255, 255)
    # Lueur répulseurs + réacteur arc
    _draw_glow(canvas, 390 / SCALE, 236 / SCALE, 40 / SCALE, reactor_cyan, alpha=190, blur_radius=10.0)
    _draw_glow(canvas, 254 / SCALE, 244 / SCALE, 26 / SCALE, reactor_cyan, alpha=170, blur_radius=8.0)
    d = ImageDraw.Draw(canvas)
    # Flammes propulseurs sous les bottes (hover)
    d.polygon([(204, 412), (184, 476), (228, 424)], fill=(255, 182, 54, 245))
    d.polygon([(296, 412), (316, 476), (272, 424)], fill=(255, 182, 54, 245))
    # Jambes blindées rouge & or
    _draw_shaded_limb(d, (226, 326), (210, 410), 28, crimson)
    _draw_shaded_limb(d, (278, 326), (294, 410), 28, crimson)
    _draw_shaded_round_rect(d, 194, 388, 36, 28, GOLD, radius=8, width=3)
    _draw_shaded_round_rect(d, 276, 388, 36, 28, GOLD, radius=8, width=3)
    # Armure poitrail rouge + épaulières TEAM_BLUE pour contraste P1/P2 + réacteur arc cyan
    _draw_shaded_round_rect(d, 200, 198, 108, 132, crimson, radius=24, width=3)
    _draw_shaded_ellipse(d, 200, 214, 26, 22, TEAM_BLUE, outline=GOLD, width=3)
    _draw_shaded_ellipse(d, 304, 214, 26, 22, TEAM_BLUE, outline=GOLD, width=3)
    _draw_shaded_ellipse(d, 254, 248, 22, 22, reactor_cyan, outline=GOLD_LIGHT, width=3)
    # Bras tendu tirant au répulseur
    _draw_shaded_limb(d, (194, 224), (154, 294), 26, crimson)
    _draw_shaded_limb(d, (308, 224), (376, 238), 26, GOLD)
    _draw_shaded_ellipse(d, 388, 238, 18, 18, reactor_cyan, outline=GOLD, width=3)
    # Casque rouge et masque doré + yeux cyan
    _draw_shaded_round_rect(d, 214, 106, 80, 92, crimson, radius=28, width=3)
    _draw_shaded_round_rect(d, 226, 122, 58, 66, GOLD, radius=18, width=2)
    d.rounded_rectangle([232, 144, 254, 154], radius=3, fill=reactor_cyan)
    d.rounded_rectangle([262, 144, 284, 154], radius=3, fill=reactor_cyan)


def _paint_hulk(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    skin = (74, 184, 72, 255)
    skin_dark = (46, 126, 48, 255)
    hair = (28, 34, 30, 255)
    # Jambes énormes + short déchiré équipe bleu royal
    _draw_shaded_limb(d, (198, 344), (176, 434), 56, skin_dark)
    _draw_shaded_limb(d, (304, 344), (326, 434), 56, skin)
    _draw_shaded_round_rect(d, 156, 302, 196, 68, TEAM_BLUE, radius=14, width=3)
    # Torse massif ultra musclé
    _draw_shaded_ellipse(d, 254, 236, 114, 98, skin, width=4)
    # Bras arrières & avant colossaux avec poings serrés
    _draw_shaded_limb(d, (162, 198), (118, 308), 54, skin_dark)
    _draw_shaded_ellipse(d, 116, 326, 34, 32, skin_dark, width=3)
    _draw_shaded_limb(d, (344, 198), (394, 294), 56, skin)
    _draw_shaded_ellipse(d, 398, 314, 38, 36, skin, width=3)
    # Tête carrée enragée + cheveux noirs
    _draw_shaded_round_rect(d, 206, 98, 98, 94, skin, radius=22, width=4)
    d.polygon([(204, 124), (222, 82), (254, 92), (288, 82), (304, 124), (254, 114)], fill=hair, outline=DARK_OUTLINE, width=3)
    _draw_cartoon_eye(d, 240, 140, 9, 8, (48, 138, 64, 255), hair, brow_tilt=-5.0)
    _draw_cartoon_eye(d, 276, 140, 9, 8, (48, 138, 64, 255), hair, brow_tilt=5.0)
    d.rounded_rectangle([232, 162, 286, 178], radius=4, fill=(248, 248, 242, 255), outline=DARK_OUTLINE, width=2)


# --- Âge 5 : Star Wars ---


def _paint_jedi(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    tunic = (212, 196, 168, 255)
    # Halo sabre laser équipe bleu royal (deviendra rouge Sith pour P2 !)
    _draw_glow(canvas, 396 / SCALE, 196 / SCALE, 56 / SCALE, TEAM_BLUE_LIGHT, alpha=170, blur_radius=12.0)
    d = ImageDraw.Draw(canvas)
    # Cape / robe à capuche équipe bleu royal
    d.polygon([(194, 196), (132, 424), (254, 424), (274, 212)], fill=TEAM_BLUE_DARK, outline=DARK_OUTLINE, width=3)
    # Tunique Jedi + tabard bleu royal
    d.polygon([(202, 212), (296, 212), (322, 434), (176, 434)], fill=tunic, outline=DARK_OUTLINE, width=3)
    d.polygon([(224, 214), (278, 214), (290, 420), (214, 420)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=2)
    _draw_boots(d, [(204, 444), (278, 444)], boot_col=WOOD_DARK, cuff_col=WOOD_MID)
    _draw_belt_and_buckle(d, 200, 304, 98, 18, WOOD_DARK, 0.56)
    # Bras + sabre laser allumé vers l'avant
    _draw_shaded_limb(d, (202, 236), (172, 306), 24, tunic)
    _draw_shaded_limb(d, (292, 236), (344, 280), 24, tunic)
    _draw_shaded_round_rect(d, 336, 268, 20, 32, IRON_LIGHT, radius=4, width=3)
    d.line([(350, 270), (446, 114)], fill=TEAM_BLUE, width=18)
    d.line([(350, 270), (446, 114)], fill=(238, 248, 255, 255), width=7)
    # Tête + capuche Jedi
    d.polygon([(198, 182), (246, 86), (308, 168), (288, 212), (202, 210)], fill=TEAM_BLUE_DARK, outline=DARK_OUTLINE, width=3)
    _draw_shaded_ellipse(d, 256, 162, 38, 40, SKIN_LIGHT, width=3)
    _draw_cartoon_eye(d, 248, 156, 8, 8, (72, 162, 236, 255), WOOD_DARK, brow_tilt=-3.0)
    _draw_cartoon_eye(d, 278, 156, 8, 8, (72, 162, 236, 255), WOOD_DARK, brow_tilt=3.0)


def _paint_mandalorien(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    beskar = (146, 156, 170, 255)
    beskar_dark = (86, 94, 108, 255)
    # Jetpack + flamme de vol
    _draw_shaded_round_rect(d, 154, 194, 46, 92, beskar_dark, radius=10, width=3)
    d.polygon([(164, 286), (144, 374), (190, 288)], fill=(255, 164, 42, 245))
    # Jambes blindées
    _draw_shaded_limb(d, (226, 326), (208, 412), 28, beskar_dark)
    _draw_shaded_limb(d, (278, 326), (296, 412), 28, beskar)
    _draw_boots(d, [(204, 422), (292, 422)], boot_col=WOOD_DARK, cuff_col=beskar_dark)
    # Cuirasse Beskar + épaulière TEAM_BLUE + cape
    _draw_shaded_round_rect(d, 204, 202, 98, 128, beskar, radius=20, width=3)
    _draw_shaded_ellipse(d, 204, 214, 26, 22, TEAM_BLUE, width=3)
    _draw_shaded_ellipse(d, 302, 214, 26, 22, TEAM_BLUE, width=3)
    # Bras + fusil blaster pointé vers la droite
    _draw_shaded_limb(d, (200, 230), (266, 268), 24, beskar_dark)
    _draw_shaded_limb(d, (298, 230), (350, 260), 24, beskar)
    _draw_shaded_round_rect(d, 332, 242, 114, 22, (42, 46, 56, 255), radius=5, width=3)
    d.ellipse([438, 244, 456, 262], fill=(255, 92, 56, 255))
    # Casque Beskar + visière en T iconique
    _draw_shaded_round_rect(d, 212, 108, 84, 90, beskar, radius=32, width=3)
    d.rectangle([228, 140, 286, 156], fill=(16, 18, 26, 255))
    d.rectangle([250, 144, 264, 192], fill=(16, 18, 26, 255))


def _paint_at_st(canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    armor = (132, 140, 154, 255)
    armor_dark = (76, 82, 96, 255)
    # Longues pattes articulées à articulation inversée
    # Patte arrière (gauche)
    _draw_shaded_limb(d, (220, 240), (176, 330), 24, armor_dark)
    _draw_shaded_limb(d, (176, 330), (218, 424), 22, armor_dark)
    _draw_shaded_round_rect(d, 194, 418, 60, 26, armor_dark, radius=6, width=3)
    # Patte avant (droite)
    _draw_shaded_limb(d, (278, 240), (236, 330), 26, armor)
    _draw_shaded_limb(d, (236, 330), (294, 424), 24, armor)
    _draw_shaded_round_rect(d, 274, 418, 64, 26, armor, radius=6, width=3)
    # Bloc hanche & suspension
    _draw_shaded_round_rect(d, 206, 224, 96, 42, armor_dark, radius=10, width=3)
    # Cabine blindée anguleuse de l'AT-ST + bande d'équipe TEAM_BLUE
    d.polygon([(176, 226), (192, 96), (344, 108), (354, 226)], fill=armor, outline=DARK_OUTLINE, width=4)
    d.polygon([(192, 96), (344, 108), (350, 146), (186, 142)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=3)
    # Visières cockpit sombres
    d.rounded_rectangle([264, 154, 302, 174], radius=4, fill=(24, 28, 36, 255), outline=DARK_OUTLINE, width=2)
    d.rounded_rectangle([310, 154, 342, 174], radius=4, fill=(24, 28, 36, 255), outline=DARK_OUTLINE, width=2)
    # Canons lasers jumelés au menton + lance-grenades latéral
    _draw_shaded_round_rect(d, 344, 198, 92, 16, armor_dark, radius=4, width=3)
    d.ellipse([430, 198, 446, 214], fill=(92, 246, 118, 255))
    _draw_shaded_round_rect(d, 152, 158, 44, 32, armor_dark, radius=6, width=3)


_UNIT_PAINTERS = {
    "velociraptor": _paint_velociraptor,
    "dilophosaure": _paint_dilophosaure,
    "trex": _paint_trex,
    "asterix": _paint_asterix,
    "panoramix": _paint_panoramix,
    "obelix": _paint_obelix,
    "aragorn": _paint_aragorn,
    "legolas": _paint_legolas,
    "troll": _paint_troll,
    "captain_america": _paint_captain_america,
    "iron_man": _paint_iron_man,
    "hulk": _paint_hulk,
    "jedi": _paint_jedi,
    "mandalorien": _paint_mandalorien,
    "at_st": _paint_at_st,
}


_AIR_UNITS = {"iron_man", "mandalorien"}


def _proc_unit(unit_id: str, player_id: int) -> Image.Image:
    w, h = TARGET_SIZES["unit"]
    if unit_id in _UNIT_PAINTERS:
        master = render_svg_to_image(build_unit_svg(unit_id), size=1024)
        return _compose_final_sprite(master, w, h, player_id, is_air=(unit_id in _AIR_UNITS))

    # Secours minimal si ID inconnu
    img, d = _new_canvas(96, 112)
    _draw_shadow(img, (20, 88, 76, 103))
    d = ImageDraw.Draw(img)
    _draw_circle(d, 48, 56, 22, TEAM_BLUE)
    return _compose_final_sprite(img, w, h, player_id, is_air=False)


def _paint_farm_building(building_id: str, canvas: Image.Image) -> None:
    d = ImageDraw.Draw(canvas)
    stone = (128, 134, 146, 255)
    stone_dark = (88, 94, 106, 255)
    if building_id == "mine_or_1":
        # Rocher sculpté + galerie charpentée + pierres taillées + wagonnet d'or + lanterne + bannière
        d.polygon([(56, 366), (98, 186), (178, 126), (256, 122), (344, 178), (378, 366)], fill=stone, outline=DARK_OUTLINE, width=4)
        d.polygon([(98, 186), (178, 126), (222, 168), (138, 232)], fill=_shade(stone, 1.16))
        d.polygon([(256, 122), (344, 178), (378, 366), (294, 366), (288, 206)], fill=stone_dark)
        _draw_shaded_round_rect(d, 134, 208, 162, 158, (28, 26, 36, 255), radius=46, width=4)
        d.rectangle([124, 204, 306, 226], fill=WOOD_MID, outline=DARK_OUTLINE, width=3)
        d.rectangle([132, 226, 152, 366], fill=WOOD_DARK, outline=DARK_OUTLINE, width=3)
        d.rectangle([278, 226, 298, 366], fill=WOOD_DARK, outline=DARK_OUTLINE, width=3)
        # Lanterne chaude suspendue
        _draw_shaded_ellipse(d, 164, 246, 12, 14, GOLD_LIGHT, outline=GOLD_DARK, width=2)
        # Rails + wagonnet rempli d'or
        d.line([(164, 372), (348, 386)], fill=IRON_MID, width=6)
        _draw_shaded_round_rect(d, 202, 294, 114, 70, IRON_DARK, radius=10, width=3)
        for gx, gy in [(226, 292), (252, 284), (278, 292), (240, 296), (266, 296)]:
            _draw_shaded_ellipse(d, gx, gy, 15, 11, GOLD, outline=GOLD_DARK, width=2)
        d.polygon([(318, 128), (318, 224), (372, 162), (318, 182)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=3)
    elif building_id == "ferme_clics":
        # Moulin médiéval + toit bardeaux + 4 grandes ailes + gerbes de blé
        d.polygon([(136, 366), (158, 186), (274, 186), (296, 366)], fill=WOOD_LIGHT, outline=DARK_OUTLINE, width=4)
        d.polygon([(132, 194), (216, 108), (300, 194)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=4)
        _draw_shaded_round_rect(d, 188, 286, 56, 80, WOOD_DARK, radius=18, width=3)
        hub = (216, 202)
        for angle_deg in (32, 122, 212, 302):
            ang = np.deg2rad(angle_deg)
            ex, ey = hub[0] + float(np.cos(ang)) * 124, hub[1] + float(np.sin(ang)) * 124
            nx, ny = -float(np.sin(ang)) * 18, float(np.cos(ang)) * 18
            d.line([hub, (ex, ey)], fill=WOOD_DARK, width=8)
            d.polygon([(hub[0] + float(np.cos(ang)) * 28, hub[1] + float(np.sin(ang)) * 28), (ex, ey), (ex + nx, ey + ny), (hub[0] + float(np.cos(ang)) * 28 + nx, hub[1] + float(np.sin(ang)) * 28 + ny)], fill=(242, 232, 206, 255), outline=DARK_OUTLINE, width=3)
        _draw_shaded_ellipse(d, hub[0], hub[1], 14, 14, GOLD, width=3)
        _draw_shaded_ellipse(d, 114, 344, 34, 24, GOLD, outline=GOLD_DARK, width=3)
    elif building_id == "cabane_ouvrier":
        # Atelier en rondins + cheminée fumante + toit tuilé bleu + enclume
        _draw_shaded_round_rect(d, 102, 224, 224, 142, WOOD_MID, radius=10, width=4)
        d.rectangle([264, 112, 302, 204], fill=stone_dark, outline=DARK_OUTLINE, width=3)
        for py, pr in [(92, 16), (70, 22)]:
            _draw_shaded_ellipse(d, 284, py, pr, pr * 0.75, (218, 226, 236, 210), outline=stone, width=2)
        d.polygon([(82, 230), (214, 128), (348, 230)], fill=TEAM_BLUE, outline=DARK_OUTLINE, width=4)
        _draw_shaded_round_rect(d, 154, 278, 66, 88, WOOD_DARK, radius=12, width=3)
        _draw_shaded_round_rect(d, 238, 272, 54, 42, GOLD_LIGHT, radius=6, width=3)
        _draw_shaded_round_rect(d, 296, 326, 62, 34, IRON_MID, radius=6, width=3)
    elif building_id == "mine_or_avancee":
        # Carrière fortifiée + grue derrick métallique & creuset d'or en fusion
        _draw_shaded_round_rect(d, 88, 232, 256, 134, stone_dark, radius=14, width=4)
        d.polygon([(114, 234), (216, 108), (318, 234)], fill=(0, 0, 0, 0))
        d.line([(134, 248), (216, 98), (298, 248)], fill=GOLD_DARK, width=12)
        d.line([(216, 98), (336, 128)], fill=GOLD, width=10)
        d.line([(332, 128), (332, 244)], fill=IRON_LIGHT, width=4)
        _draw_shaded_round_rect(d, 298, 242, 68, 52, IRON_MID, radius=8, width=3)
        _draw_shaded_ellipse(d, 332, 242, 28, 12, GOLD_LIGHT, width=2)
        _draw_shaded_round_rect(d, 158, 286, 114, 80, TEAM_BLUE, radius=12, width=3)
        _draw_shaded_ellipse(d, 216, 104, 16, 16, TEAM_BLUE_LIGHT, outline=GOLD, width=3)
    elif building_id == "tresorerie_imperiale":
        # Palais à colonnade en marbre + grand dôme d'or + étendard royal
        _draw_shaded_round_rect(d, 74, 344, 284, 28, stone, radius=6, width=3)
        _draw_shaded_round_rect(d, 96, 214, 240, 132, (232, 236, 244, 255), radius=8, width=4)
        _draw_shaded_ellipse(d, 216, 198, 92, 74, GOLD, outline=GOLD_DARK, width=4)
        d.line([(216, 78), (216, 130)], fill=GOLD, width=8)
        for cx in (122, 162, 270, 310):
            _draw_shaded_round_rect(d, cx - 10, 224, 20, 118, (244, 246, 252, 255), radius=4, width=2)
        d.polygon([(188, 344), (244, 344), (264, 376), (168, 376)], fill=TEAM_BLUE, outline=GOLD, width=3)
        _draw_shaded_round_rect(d, 190, 266, 52, 78, TEAM_BLUE_DARK, radius=14, width=3)
    else:  # banque_clan
        # Coffre-fort forteresse en améthyste & pierre sombre + immense porte blindée dorée
        _draw_shaded_round_rect(d, 86, 152, 260, 214, (74, 54, 112, 255), radius=24, width=4)
        _draw_shaded_round_rect(d, 106, 170, 220, 192, (46, 38, 72, 255), radius=18, width=3)
        _draw_shaded_ellipse(d, 216, 266, 72, 72, GOLD, outline=GOLD_DARK, width=4)
        _draw_shaded_ellipse(d, 216, 266, 46, 46, TEAM_BLUE, outline=GOLD_LIGHT, width=3)
        for ang_d in range(0, 360, 45):
            a = np.deg2rad(ang_d)
            d.line([(216, 266), (216 + float(np.cos(a)) * 42, 266 + float(np.sin(a)) * 42)], fill=GOLD_LIGHT, width=5)
        d.polygon([(176, 152), (216, 86), (256, 152)], fill=TEAM_BLUE, outline=GOLD, width=3)


def _proc_farm_building(building_id: str, player_id: int) -> Image.Image:
    w, h = TARGET_SIZES["farm"]
    master = Image.new("RGBA", (432, 432), (0, 0, 0, 0))
    _paint_farm_building(building_id, master)
    master = _apply_directional_shading(master, strength=0.16)
    master = _apply_cel_outline(master, thickness=4)
    return _compose_final_sprite(master, w, h, player_id, is_air=False)


def render_hdv_sprite(age: int, player_id: int) -> Image.Image:
    raw_path = RAW_DIR / f"hdv_age_{age}.png"
    tw, th = TARGET_SIZES["hdv"]
    if raw_path.exists():
        with Image.open(raw_path) as raw:
            subj = _extract_subject_rgba(raw)
        return _compose_final_sprite(subj, tw, th, player_id, is_air=False)
    return _proc_hdv(age, player_id)


def render_turret_sprite(turret_id: str, player_id: int) -> Image.Image:
    raw_path = RAW_DIR / f"turret_{turret_id}.png"
    tw, th = TARGET_SIZES["turret"]
    if raw_path.exists():
        with Image.open(raw_path) as raw:
            subj = _extract_subject_rgba(raw)
        return _compose_final_sprite(subj, tw, th, player_id, is_air=False)
    return _proc_turret(turret_id, player_id)


def render_unit_sprite(unit_id: str, player_id: int) -> Image.Image:
    raw_path = RAW_DIR / f"unit_{unit_id}.png"
    tw, th = TARGET_SIZES["unit"]
    if raw_path.exists():
        with Image.open(raw_path) as raw:
            subj = _extract_subject_rgba(raw)
        return _compose_final_sprite(subj, tw, th, player_id, is_air=(unit_id in _AIR_UNITS))
    return _proc_unit(unit_id, player_id)


def render_farm_sprite(building_id: str, player_id: int, age: int | None = None) -> Image.Image:
    tw, th = TARGET_SIZES["farm"]
    target_age = 1 if age is None else max(1, min(5, int(age)))
    raw_age_path = RAW_DIR / f"farm_{building_id}_age_{target_age}.png"
    raw_default_path = RAW_DIR / f"farm_{building_id}.png"
    chosen_raw = raw_age_path if raw_age_path.exists() else (raw_default_path if target_age == 1 and raw_default_path.exists() else None)
    if chosen_raw is not None:
        with Image.open(chosen_raw) as raw:
            subj = _extract_subject_rgba(raw)
        return _compose_final_sprite(subj, tw, th, player_id, is_air=False)
    master = render_svg_to_image(build_farm_svg(building_id, target_age), size=864)
    return _compose_final_sprite(master, tw, th, player_id, is_air=False)


def _fx_blur_glow(
    size: tuple[int, int],
    draw_fn,
    blur_radius: float = 10.0,
) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    return layer.filter(ImageFilter.GaussianBlur(radius=blur_radius))


def _render_fx_arrow(player_id: int) -> Image.Image:
    cw, ch = 384, 144
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    feather_col = TEAM_BLUE_LIGHT if player_id == 1 else (239, 83, 80, 255)
    feather_dark = TEAM_BLUE_DARK if player_id == 1 else (148, 34, 34, 255)
    # Traînée lumineuse dorée
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.polygon([(20, 64), (320, 56), (320, 88), (20, 80)], fill=(255, 224, 112, 170)),
            gd.ellipse([260, 36, 360, 108], fill=(255, 240, 160, 150)),
        ),
        blur_radius=10.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    # Hampe bois ombrée
    d.rounded_rectangle([46, 65, 312, 79], radius=6, fill=WOOD_LIGHT, outline=DARK_OUTLINE, width=4)
    d.line([(54, 69), (306, 69)], fill=(214, 158, 102, 255), width=3)
    # Empennage plumes d'équipe
    d.polygon([(36, 72), (18, 36), (78, 36), (104, 65)], fill=feather_col, outline=DARK_OUTLINE, width=4)
    d.polygon([(36, 72), (18, 108), (78, 108), (104, 79)], fill=feather_dark, outline=DARK_OUTLINE, width=4)
    d.line([(48, 46), (82, 62)], fill=(255, 255, 255, 190), width=3)
    # Pointe acier affûtée
    d.polygon([(298, 42), (368, 72), (298, 102), (312, 72)], fill=IRON_LIGHT, outline=DARK_OUTLINE, width=4)
    d.polygon([(308, 52), (356, 72), (314, 72)], fill=(246, 250, 255, 255))
    out = canvas.resize((128, 48), Image.Resampling.LANCZOS)
    if player_id == 2:
        out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return out


def _render_fx_cannonball() -> Image.Image:
    cw, ch = 288, 288
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    # Halo fumée et étincelle de mèche
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.ellipse([26, 52, 134, 156], fill=(176, 186, 200, 145)),
            gd.ellipse([160, 24, 252, 116], fill=(255, 168, 42, 210)),
        ),
        blur_radius=12.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    # Boulet sphérique métal sombre avec fort spéculaire
    _draw_shaded_ellipse(d, 134, 164, 76, 76, (68, 76, 90, 255), outline=DARK_OUTLINE, width=5)
    d.ellipse([86, 114, 128, 152], fill=(208, 220, 236, 220))
    # Collet & mèche allumée
    _draw_shaded_round_rect(d, 164, 86, 26, 22, GOLD_DARK, radius=6, width=4)
    d.line([(178, 88), (206, 60)], fill=WOOD_MID, width=9)
    # Étoile d'étincelle
    d.polygon([(208, 26), (220, 52), (248, 56), (222, 68), (228, 96), (206, 74), (178, 82), (196, 58), (180, 36), (204, 48)], fill=(255, 236, 122, 255), outline=(255, 118, 24, 255), width=3)
    return canvas.resize((96, 96), Image.Resampling.LANCZOS)


def _render_fx_fireball(player_id: int) -> Image.Image:
    cw, ch = 384, 240
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.ellipse([18, 52, 344, 188], fill=(255, 86, 18, 175)),
            gd.ellipse([178, 34, 362, 206], fill=(255, 198, 48, 210)),
        ),
        blur_radius=15.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    # Langues de flamme cométaires
    d.polygon([(24, 120), (146, 54), (274, 42), (350, 120), (274, 198), (146, 186)], fill=(238, 66, 22, 245))
    d.polygon([(78, 120), (186, 70), (288, 62), (344, 120), (288, 178), (186, 170)], fill=(255, 152, 32, 255))
    d.ellipse([204, 62, 336, 178], fill=(255, 226, 86, 255))
    d.ellipse([236, 82, 322, 158], fill=(255, 252, 226, 255))
    # Braises
    for bx, by, br in [(64, 66, 10), (108, 178, 9), (44, 146, 7), (142, 46, 8)]:
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=(255, 206, 72, 235))
    out = canvas.resize((128, 80), Image.Resampling.LANCZOS)
    if player_id == 2:
        out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return out


def _render_fx_arcane_orb() -> Image.Image:
    cw, ch = 336, 336
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.ellipse([28, 28, 308, 308], fill=(156, 48, 236, 175)),
            gd.ellipse([76, 76, 260, 260], fill=(56, 228, 248, 210)),
        ),
        blur_radius=16.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    d.ellipse([74, 74, 262, 262], fill=(138, 46, 218, 240), outline=(88, 236, 252, 255), width=6)
    d.arc([44, 108, 292, 228], 0, 360, fill=(132, 244, 255, 220), width=7)
    d.arc([108, 44, 228, 292], 0, 360, fill=(224, 148, 255, 210), width=6)
    d.ellipse([108, 108, 228, 228], fill=(82, 236, 252, 255))
    d.ellipse([134, 134, 202, 202], fill=(240, 252, 255, 255))
    return canvas.resize((112, 112), Image.Resampling.LANCZOS)


def _render_fx_mortar_shell() -> Image.Image:
    cw, ch = 336, 336
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.ellipse([40, 40, 296, 296], fill=(255, 92, 24, 185)),
            gd.ellipse([86, 86, 250, 250], fill=(255, 204, 56, 200)),
        ),
        blur_radius=15.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    _draw_shaded_ellipse(d, 168, 168, 86, 86, (58, 62, 74, 255), outline=DARK_OUTLINE, width=6)
    d.arc([88, 134, 248, 202], 12, 168, fill=(255, 116, 28, 255), width=12)
    d.ellipse([142, 128, 194, 180], fill=(255, 196, 48, 245))
    d.ellipse([156, 142, 180, 166], fill=(255, 252, 212, 255))
    return canvas.resize((112, 112), Image.Resampling.LANCZOS)


def _render_fx_slash(player_id: int) -> Image.Image:
    cw, ch = 384, 384
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: gd.pieslice([48, 28, 356, 356], -62, 62, fill=(255, 206, 56, 210)),
        blur_radius=14.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    d.polygon([(120, 48), (274, 96), (344, 192), (274, 288), (120, 336), (222, 256), (254, 192), (222, 128)], fill=(255, 224, 92, 255))
    d.polygon([(164, 72), (266, 114), (322, 192), (266, 270), (164, 312), (242, 244), (272, 192), (242, 140)], fill=(255, 252, 224, 255))
    for sx, sy in [(312, 92), (340, 192), (312, 292)]:
        d.ellipse([sx - 12, sy - 12, sx + 12, sy + 12], fill=(255, 255, 255, 235))
    out = canvas.resize((128, 128), Image.Resampling.LANCZOS)
    if player_id == 2:
        out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return out


def _render_fx_explosion(frame: int) -> Image.Image:
    cw, ch = 480, 480
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if frame == 1:
        glow = _fx_blur_glow(
            (cw, ch),
            lambda gd: (
                gd.ellipse([96, 96, 384, 384], fill=(255, 138, 24, 220)),
                gd.ellipse([148, 148, 332, 332], fill=(255, 248, 186, 245)),
            ),
            blur_radius=18.0,
        )
        canvas.alpha_composite(glow)
        d = ImageDraw.Draw(canvas)
        pts = []
        for k in range(16):
            ang = k * (2.0 * math.pi / 16.0)
            rad = 175.0 if k % 2 == 0 else 95.0
            pts.append((240 + math.cos(ang) * rad, 240 + math.sin(ang) * rad))
        d.polygon(pts, fill=(255, 212, 64, 255))
        d.ellipse([162, 162, 318, 318], fill=(255, 252, 226, 255))
    elif frame == 2:
        glow = _fx_blur_glow(
            (cw, ch),
            lambda gd: (
                gd.ellipse([36, 36, 444, 444], fill=(235, 58, 18, 195)),
                gd.ellipse([86, 86, 394, 394], fill=(255, 152, 32, 225)),
            ),
            blur_radius=20.0,
        )
        canvas.alpha_composite(glow)
        d = ImageDraw.Draw(canvas)
        # Onde de choc extérieure
        d.ellipse([34, 34, 446, 446], outline=(255, 224, 112, 220), width=14)
        for ox, oy, rr, col in [
            (240, 240, 142, (242, 74, 24, 255)),
            (168, 186, 82, (255, 138, 32, 255)),
            (312, 186, 82, (255, 138, 32, 255)),
            (188, 294, 78, (255, 158, 38, 255)),
            (296, 286, 78, (255, 158, 38, 255)),
            (240, 240, 88, (255, 232, 118, 255)),
            (240, 240, 48, (255, 252, 230, 255)),
        ]:
            d.ellipse([ox - rr, oy - rr, ox + rr, oy + rr], fill=col)
    else:
        glow = _fx_blur_glow(
            (cw, ch),
            lambda gd: (
                gd.ellipse([34, 34, 446, 446], fill=(96, 84, 88, 175)),
                gd.ellipse([112, 112, 368, 368], fill=(224, 84, 28, 165)),
            ),
            blur_radius=22.0,
        )
        canvas.alpha_composite(glow)
        d = ImageDraw.Draw(canvas)
        for ox, oy, rr, col in [
            (172, 166, 88, (92, 96, 108, 200)),
            (306, 172, 84, (84, 88, 100, 200)),
            (240, 142, 92, (112, 114, 126, 205)),
            (188, 286, 86, (98, 96, 106, 195)),
            (296, 280, 84, (90, 92, 104, 195)),
            (240, 240, 74, (242, 112, 32, 215)),
            (240, 240, 38, (255, 206, 76, 230)),
        ]:
            d.ellipse([ox - rr, oy - rr, ox + rr, oy + rr], fill=col)
        # Débris & étincelles
        for dx, dy in [(72, 126), (402, 116), (92, 366), (392, 348), (242, 54)]:
            d.ellipse([dx - 11, dy - 11, dx + 11, dy + 11], fill=(255, 196, 62, 235))
    return canvas.resize((160, 160), Image.Resampling.LANCZOS)


def _render_fx_lightning_bolt() -> Image.Image:
    cw, ch = 384, 768
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    bolt_pts = [(222, 16), (118, 244), (218, 266), (98, 514), (206, 534), (168, 748), (296, 482), (204, 462), (308, 216), (206, 198)]
    branch1 = [(148, 250), (48, 376), (124, 340)]
    branch2 = [(266, 468), (344, 588), (254, 520)]
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.polygon(bolt_pts, fill=(41, 182, 246, 225)),
            gd.line(branch1, fill=(41, 182, 246, 210), width=22),
            gd.line(branch2, fill=(41, 182, 246, 210), width=22),
        ),
        blur_radius=20.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    d.polygon(bolt_pts, fill=(116, 228, 255, 255), outline=(41, 182, 246, 255), width=6)
    d.line([(216, 44), (146, 238), (242, 260), (132, 496), (232, 518), (182, 718)], fill=(244, 252, 255, 255), width=22)
    d.line(branch1[:2], fill=(214, 248, 255, 235), width=10)
    d.line(branch2[:2], fill=(214, 248, 255, 235), width=10)
    return canvas.resize((128, 256), Image.Resampling.LANCZOS)


def _render_fx_meteor() -> Image.Image:
    cw, ch = 432, 480
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.polygon([(52, 28), (222, 168), (376, 336), (218, 434), (92, 312)], fill=(255, 92, 24, 195)),
            gd.ellipse([142, 218, 356, 432], fill=(255, 196, 52, 225)),
        ),
        blur_radius=18.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    # Panache flammes arrière
    d.polygon([(38, 24), (248, 226), (344, 344), (168, 408), (112, 278)], fill=(242, 76, 22, 240))
    d.polygon([(82, 74), (242, 244), (324, 340), (184, 386), (142, 276)], fill=(255, 168, 36, 250))
    # Rocher volcanique fendu de magma
    rock_pts = [(164, 248), (244, 224), (324, 266), (342, 346), (294, 412), (204, 418), (146, 354)]
    d.polygon(rock_pts, fill=(84, 52, 48, 255), outline=DARK_OUTLINE, width=5)
    d.line([(178, 268), (254, 326), (228, 406)], fill=(255, 152, 32, 255), width=12)
    d.line([(298, 262), (254, 326), (324, 356)], fill=(255, 232, 118, 255), width=8)
    return canvas.resize((144, 160), Image.Resampling.LANCZOS)


def _render_fx_heal_aura() -> Image.Image:
    cw, ch = 672, 384
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.ellipse([48, 176, 624, 354], fill=(67, 218, 132, 165)),
            gd.ellipse([128, 112, 544, 322], fill=(166, 252, 198, 150)),
        ),
        blur_radius=20.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    d.ellipse([66, 212, 606, 344], outline=(185, 246, 202, 230), width=8)
    d.ellipse([126, 236, 546, 326], outline=(232, 255, 238, 220), width=5)
    # Particules + petites croix/étoiles dorées et menthe
    for px, py, sz in [(168, 154, 18), (264, 96, 22), (344, 138, 24), (436, 86, 18), (512, 162, 16)]:
        d.rectangle([px - sz * 0.28, py - sz, px + sz * 0.28, py + sz], fill=(224, 255, 232, 235))
        d.rectangle([px - sz, py - sz * 0.28, px + sz, py + sz * 0.28], fill=(224, 255, 232, 235))
    return canvas.resize((224, 128), Image.Resampling.LANCZOS)


def _render_fx_inferno_beam() -> Image.Image:
    cw, ch = 384, 192
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    glow = _fx_blur_glow(
        (cw, ch),
        lambda gd: (
            gd.rounded_rectangle([24, 32, 360, 160], radius=54, fill=(255, 76, 20, 210)),
            gd.rounded_rectangle([42, 56, 342, 136], radius=36, fill=(255, 212, 62, 240)),
        ),
        blur_radius=16.0,
    )
    canvas.alpha_composite(glow)
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([34, 64, 350, 128], radius=30, fill=(255, 168, 38, 255))
    d.rounded_rectangle([44, 78, 340, 114], radius=16, fill=(255, 250, 214, 255))
    return canvas.resize((128, 64), Image.Resampling.LANCZOS)


def generate_all_sprites() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cfg_path = ROOT_DIR / "config" / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    written: list[Path] = []

    age_levels = [int(a["level"]) for a in cfg.get("ages", [])] or [1, 2, 3, 4, 5]
    turret_ids = [str(t["id"]) for t in cfg.get("turrets", [])]
    unit_ids = [str(u["id"]) for u in cfg.get("units", [])]
    farm_ids = [str(f["id"]) for f in cfg.get("farm_buildings", [])]

    # Nettoyage des anciens sprites unités/tourelles obsolètes
    expected_units = {f"unit_{uid}_p{pid}.png" for uid in unit_ids for pid in (1, 2)}
    expected_turrets = {f"turret_{tid}_p{pid}.png" for tid in turret_ids for pid in (1, 2)}
    for old_png in OUT_DIR.glob("*.png"):
        if old_png.name.startswith("unit_") and old_png.name not in expected_units:
            old_png.unlink()
        elif old_png.name.startswith("turret_") and old_png.name not in expected_turrets:
            old_png.unlink()

    for age in age_levels:
        for pid in (1, 2):
            path = OUT_DIR / f"hdv_age_{age}_p{pid}.png"
            render_hdv_sprite(age, pid).save(path, format="PNG", optimize=True)
            written.append(path)

    for tid in turret_ids:
        for pid in (1, 2):
            path = OUT_DIR / f"turret_{tid}_p{pid}.png"
            render_turret_sprite(tid, pid).save(path, format="PNG", optimize=True)
            written.append(path)

    for uid in unit_ids:
        for pid in (1, 2):
            path = OUT_DIR / f"unit_{uid}_p{pid}.png"
            render_unit_sprite(uid, pid).save(path, format="PNG", optimize=True)
            written.append(path)

    for bid in farm_ids:
        for pid in (1, 2):
            path_default = OUT_DIR / f"farm_{bid}_p{pid}.png"
            render_farm_sprite(bid, pid, age=1).save(path_default, format="PNG", optimize=True)
            written.append(path_default)
            for age in age_levels:
                path_age = OUT_DIR / f"farm_{bid}_age_{age}_p{pid}.png"
                render_farm_sprite(bid, pid, age=age).save(path_age, format="PNG", optimize=True)
                written.append(path_age)

    fx_sprites: dict[str, Image.Image] = {
        "fx_arrow_p1": _render_fx_arrow(1),
        "fx_arrow_p2": _render_fx_arrow(2),
        "fx_cannonball": _render_fx_cannonball(),
        "fx_fireball_p1": _render_fx_fireball(1),
        "fx_fireball_p2": _render_fx_fireball(2),
        "fx_arcane_orb": _render_fx_arcane_orb(),
        "fx_mortar_shell": _render_fx_mortar_shell(),
        "fx_slash_p1": _render_fx_slash(1),
        "fx_slash_p2": _render_fx_slash(2),
        "fx_explosion_1": _render_fx_explosion(1),
        "fx_explosion_2": _render_fx_explosion(2),
        "fx_explosion_3": _render_fx_explosion(3),
        "fx_lightning_bolt": _render_fx_lightning_bolt(),
        "fx_meteor": _render_fx_meteor(),
        "fx_heal_aura": _render_fx_heal_aura(),
        "fx_inferno_beam": _render_fx_inferno_beam(),
    }
    for fx_name, fx_img in fx_sprites.items():
        path = OUT_DIR / f"{fx_name}.png"
        fx_img.save(path, format="PNG", optimize=True)
        written.append(path)

    return written


if __name__ == "__main__":
    paths = generate_all_sprites()
    total_kb = sum(p.stat().st_size for p in paths) / 1024.0
    print(f"Generated {len(paths)} HD PNG sprites in {OUT_DIR} ({total_kb:.1f} KB)")
