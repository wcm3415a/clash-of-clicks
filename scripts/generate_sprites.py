#!/usr/bin/env python3
# coding: utf-8

"""Génère les 40 sprites PNG RGBA HD (détourage chroma-key de assets/sprites_raw/ + repli 2.5D) dans assets/sprites/."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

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
}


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
    wall_col = {1: WOOD_MID, 2: (108, 128, 148, 255), 3: (68, 122, 188, 255), 4: (106, 56, 148, 255)}[age]
    _iso_box(d, 22, 48, 76, 86, 12, wall_col)
    _draw_poly(d, [(20, 48), (60, 16), (100, 48)], team_col)
    return _finalize_proc(img, w, h, flip_x=(player_id == 2))


def _proc_turret(turret_id: str, player_id: int) -> Image.Image:
    w, h = TARGET_SIZES["turret"]
    img, d = _new_canvas(80, 80)
    _draw_shadow(img, (12, 62, 68, 75))
    d = ImageDraw.Draw(img)
    team_col = P1_ACCENT if player_id == 1 else P2_ACCENT
    _iso_box(d, 18, 36, 38, 34, 8, IRON_MID if turret_id != "tour_archers" else WOOD_MID)
    _draw_circle(d, 38, 24, 12, team_col)
    return _finalize_proc(img, w, h, flip_x=(player_id == 2))


def _proc_unit(unit_id: str, player_id: int) -> Image.Image:
    w, h = TARGET_SIZES["unit"]
    img, d = _new_canvas(96, 112)
    shadow_y = 95 if unit_id == "dragon" else 88
    _draw_shadow(img, (20, shadow_y, 76, shadow_y + 15), alpha=95 if unit_id == "dragon" else 125)
    d = ImageDraw.Draw(img)

    team_col = P1_ACCENT if player_id == 1 else P2_ACCENT
    team_dark = P1_DARK if player_id == 1 else P2_DARK

    if unit_id == "gobelin":
        _draw_capsule(d, 35, 74, 9, 16, (72, 148, 78, 255), radius=4)
        _draw_capsule(d, 49, 74, 9, 16, (72, 148, 78, 255), radius=4)
        _draw_capsule(d, 33, 49, 26, 28, WOOD_MID, radius=7)
        _draw_capsule(d, 33, 64, 26, 7, team_col, radius=3)
        _draw_circle(d, 46, 36, 13, (108, 206, 114, 255))
        _draw_poly(d, [(18, 29), (34, 33), (32, 41)], (96, 194, 102, 255))
        _draw_poly(d, [(72, 29), (58, 33), (60, 41)], (96, 194, 102, 255))
        _draw_poly(d, [(34, 28), (46, 20), (58, 28), (55, 32), (37, 32)], team_col, outline=team_dark)
        _draw_circle(d, 51, 36, 3.2, GOLD_LIGHT, highlight=False, width=1)
        _draw_circle(d, 25, 62, 12, GOLD, outline=GOLD_DARK, width=2)
        _draw_circle(d, 25, 51, 4.5, GOLD_LIGHT, outline=GOLD_DARK, width=1)
        _draw_poly(d, [(60, 56), (78, 46), (66, 63)], IRON_LIGHT)
    elif unit_id == "geant":
        _draw_capsule(d, 24, 70, 16, 22, WOOD_DARK, radius=6)
        _draw_capsule(d, 50, 70, 16, 22, WOOD_DARK, radius=6)
        _draw_capsule(d, 22, 32, 46, 44, (196, 98, 56, 255), radius=10)
        _draw_capsule(d, 19, 32, 52, 12, team_col, radius=6)
        _draw_capsule(d, 22, 64, 46, 8, WOOD_DARK, radius=4)
        _draw_circle(d, 46, 22, 14, SKIN_TAN)
        _draw_poly(d, [(33, 25), (46, 45), (59, 25), (54, 22), (38, 22)], (216, 104, 42, 255))
        _draw_circle(d, 51, 18, 2.5, DARK_OUTLINE, highlight=False, width=0)
        _draw_circle(d, 18, 56, 9, SKIN_TAN)
        _draw_circle(d, 74, 56, 9, SKIN_TAN)
    elif unit_id == "chevalier":
        _draw_capsule(d, 34, 70, 10, 22, IRON_DARK, radius=4)
        _draw_capsule(d, 48, 70, 10, 22, IRON_DARK, radius=4)
        _iso_box(d, 30, 38, 32, 36, 7, IRON_MID, texture="metal")
        _draw_capsule(d, 33, 15, 26, 23, IRON_LIGHT, radius=8)
        d.rectangle([42 * SCALE, 23 * SCALE, 58 * SCALE, 27 * SCALE], fill=DARK_OUTLINE)
        _draw_poly(d, [(36, 16), (48, 4), (58, 10), (48, 16)], team_col, outline=team_dark)
        _draw_poly(d, [(15, 40), (34, 40), (34, 68), (24, 77), (15, 68)], team_col, outline=GOLD, width=3)
        _draw_line(d, (24, 44), (24, 70), GOLD_LIGHT, width=2)
        _draw_line(d, (66, 74), (78, 14), IRON_LIGHT, width=5)
        _draw_poly(d, [(74, 16), (80, 6), (82, 18)], GOLD)
    elif unit_id == "sorcier":
        _draw_poly(d, [(26, 88), (33, 42), (59, 42), (65, 88)], (34, 122, 206, 255))
        _draw_capsule(d, 32, 62, 28, 7, GOLD_DARK, radius=3)
        _draw_circle(d, 46, 28, 13, (26, 32, 48, 255), highlight=False)
        _draw_poly(d, [(27, 33), (46, 8), (64, 33)], team_col, outline=team_dark)
        _draw_circle(d, 50, 28, 2.5, (124, 232, 255, 255), highlight=False, width=0)
        _draw_glow(img, 72, 44, 16, (255, 110, 32, 255), alpha=190, blur_radius=5.0)
        d = ImageDraw.Draw(img)
        _draw_circle(d, 72, 44, 10, (255, 132, 38, 255))
        _draw_circle(d, 72, 44, 5.5, GOLD_LIGHT, highlight=False, width=0)
    elif unit_id == "valkyrie":
        _draw_capsule(d, 34, 70, 9, 20, WOOD_DARK, radius=4)
        _draw_capsule(d, 49, 70, 9, 20, WOOD_DARK, radius=4)
        _draw_capsule(d, 31, 40, 30, 34, (218, 92, 54, 255), radius=7)
        _draw_capsule(d, 31, 58, 30, 6, team_col, radius=3)
        _draw_circle(d, 46, 27, 12, SKIN_LIGHT)
        _draw_poly(d, [(32, 24), (46, 11), (60, 24)], (218, 72, 34, 255))
        _draw_poly(d, [(30, 24), (24, 48), (34, 48)], (218, 72, 34, 255))
        _draw_line(d, (62, 74), (72, 20), WOOD_MID, width=4)
        _draw_poly(d, [(58, 22), (84, 14), (86, 36), (60, 30)], IRON_LIGHT, width=2)
    elif unit_id == "chevaucheur_cochon":
        _draw_capsule(d, 20, 50, 48, 28, (148, 106, 94, 255), radius=10)
        _draw_capsule(d, 26, 74, 8, 16, WOOD_DARK, radius=3)
        _draw_capsule(d, 56, 74, 8, 16, WOOD_DARK, radius=3)
        _draw_circle(d, 70, 62, 7, (176, 128, 116, 255))
        _draw_poly(d, [(66, 66), (78, 58), (72, 70)], (248, 242, 224, 255))
        _draw_capsule(d, 34, 28, 24, 26, SKIN_DARK, radius=7)
        _draw_circle(d, 46, 20, 10, SKIN_DARK)
        _draw_poly(d, [(38, 14), (46, 4), (54, 14)], (34, 34, 42, 255))
        _draw_circle(d, 34, 58, 6, team_col, outline=GOLD)
        _draw_line(d, (58, 44), (72, 24), WOOD_MID, width=4)
        _iso_box(d, 64, 14, 18, 14, 5, IRON_MID, texture="metal")
    elif unit_id == "archimage":
        _draw_poly(d, [(24, 88), (31, 40), (61, 40), (67, 88)], (124, 46, 168, 255))
        _draw_poly(d, [(34, 50), (56, 50), (50, 82), (40, 82)], team_col, outline=GOLD)
        _draw_circle(d, 45, 27, 12, SKIN_LIGHT)
        _draw_poly(d, [(35, 31), (45, 50), (55, 31)], (238, 242, 250, 255))
        _draw_poly(d, [(25, 24), (65, 24), (45, 4)], (98, 32, 138, 255), outline=GOLD)
        _draw_line(d, (72, 86), (72, 26), GOLD_DARK, width=4)
        _draw_glow(img, 72, 20, 14, (108, 228, 255, 255), alpha=185, blur_radius=4.5)
        d = ImageDraw.Draw(img)
        _draw_poly(d, [(72, 8), (80, 20), (72, 32), (64, 20)], (112, 232, 255, 255), outline=GOLD)
    elif unit_id == "pekka":
        _draw_capsule(d, 28, 70, 14, 22, (44, 50, 88, 255), radius=5)
        _draw_capsule(d, 50, 70, 14, 22, (44, 50, 88, 255), radius=5)
        _iso_box(d, 22, 32, 46, 44, 10, (66, 78, 138, 255), texture="metal")
        _draw_capsule(d, 17, 33, 14, 18, team_col, radius=5)
        _iso_box(d, 28, 14, 34, 20, 7, (54, 64, 118, 255), texture="metal")
        _draw_poly(d, [(22, 18), (28, 3), (36, 14)], (218, 86, 238, 255))
        _draw_poly(d, [(54, 14), (62, 3), (68, 18)], (218, 86, 238, 255))
        _draw_glow(img, 46, 24, 9, (255, 92, 220, 255), alpha=155, blur_radius=3.0)
        d = ImageDraw.Draw(img)
        d.rectangle([36 * SCALE, 22 * SCALE, 56 * SCALE, 27 * SCALE], fill=(255, 112, 232, 255))
        _draw_poly(d, [(70, 68), (80, 14), (88, 16), (78, 70)], IRON_LIGHT, width=2)
        _draw_line(d, (64, 66), (82, 68), GOLD, width=5)
    elif unit_id == "dragon":
        _draw_poly(d, [(12, 34), (36, 10), (48, 38), (26, 44)], (168, 36, 36, 255))
        _draw_line(d, (36, 10), (24, 40), (220, 72, 64, 255), width=2)
        _draw_line(d, (36, 10), (38, 40), (220, 72, 64, 255), width=2)
        _draw_poly(d, [(8, 52), (28, 44), (30, 52), (14, 58)], (192, 44, 40, 255))
        _draw_capsule(d, 24, 34, 38, 26, (218, 52, 46, 255), radius=10)
        _draw_circle(d, 38, 48, 6, team_col, outline=GOLD)
        _draw_circle(d, 64, 40, 12, (232, 68, 56, 255))
        _draw_poly(d, [(54, 30), (48, 18), (60, 28)], GOLD_DARK)
        _draw_circle(d, 68, 37, 2.5, GOLD_LIGHT, highlight=False, width=1)
        _draw_glow(img, 82, 44, 13, (255, 142, 38, 255), alpha=170, blur_radius=4.5)
        d = ImageDraw.Draw(img)
        _draw_poly(d, [(72, 40), (92, 34), (88, 52)], (255, 138, 38, 255))
        _draw_poly(d, [(74, 42), (87, 39), (84, 48)], GOLD_LIGHT, outline=(0, 0, 0, 0), width=0)
    else:  # golem
        rock_mid = (106, 124, 136, 255)
        rock_dark = (74, 88, 98, 255)
        _iso_box(d, 20, 72, 18, 20, 6, rock_dark, texture="stone")
        _iso_box(d, 52, 72, 18, 20, 6, rock_dark, texture="stone")
        _iso_box(d, 16, 28, 56, 48, 12, rock_mid, texture="stone")
        _iso_box(d, 28, 14, 32, 18, 8, _shade(rock_mid, 1.12), texture="stone")
        _iso_box(d, 6, 38, 12, 32, 4, rock_dark, texture="stone")
        _iso_box(d, 74, 38, 12, 32, 4, rock_dark, texture="stone")
        _draw_glow(img, 44, 52, 14, (176, 92, 245, 255), alpha=165, blur_radius=4.5)
        d = ImageDraw.Draw(img)
        _draw_poly(d, [(28, 42), (34, 24), (40, 42)], (168, 88, 240, 255), width=2)
        _draw_poly(d, [(54, 48), (62, 30), (66, 50)], (168, 88, 240, 255), width=2)
        _draw_circle(d, 44, 52, 7, (196, 122, 255, 255), outline=GOLD)
        _draw_circle(d, 44, 23, 4.5, team_col, outline=GOLD)

    return _finalize_proc(img, w, h, flip_x=(player_id == 2))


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
        return _compose_final_sprite(subj, tw, th, player_id, is_air=(unit_id == "dragon"))
    return _proc_unit(unit_id, player_id)


def generate_all_sprites() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for age in range(1, 5):
        for pid in (1, 2):
            path = OUT_DIR / f"hdv_age_{age}_p{pid}.png"
            render_hdv_sprite(age, pid).save(path, format="PNG", optimize=True)
            written.append(path)

    for tid in ("tour_archers", "canon", "mortier", "tour_enfer"):
        for pid in (1, 2):
            path = OUT_DIR / f"turret_{tid}_p{pid}.png"
            render_turret_sprite(tid, pid).save(path, format="PNG", optimize=True)
            written.append(path)

    unit_ids = (
        "barbare",
        "archer",
        "gobelin",
        "geant",
        "chevalier",
        "sorcier",
        "valkyrie",
        "chevaucheur_cochon",
        "archimage",
        "pekka",
        "dragon",
        "golem",
    )
    for uid in unit_ids:
        for pid in (1, 2):
            path = OUT_DIR / f"unit_{uid}_p{pid}.png"
            render_unit_sprite(uid, pid).save(path, format="PNG", optimize=True)
            written.append(path)

    return written


if __name__ == "__main__":
    paths = generate_all_sprites()
    total_kb = sum(p.stat().st_size for p in paths) / 1024.0
    print(f"Generated {len(paths)} HD PNG sprites in {OUT_DIR} ({total_kb:.1f} KB)")
