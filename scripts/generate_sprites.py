#!/usr/bin/env python3
# coding: utf-8

"""Génère les sprites PNG 2.5D/isométriques (HDV 4 âges, tourelles, 12 troupes) dans assets/sprites/."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFilter

ROOT_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT_DIR / "assets" / "sprites"

SCALE = 2  # Supersampling 2x pour des bords lisses

P1_ACCENT = (66, 165, 245, 255)
P1_DARK = (32, 98, 168, 255)
P2_ACCENT = (239, 83, 80, 255)
P2_DARK = (162, 42, 42, 255)
GOLD = (247, 201, 72, 255)
GOLD_DARK = (176, 126, 26, 255)
DARK_OUTLINE = (18, 24, 36, 255)
IRON_LIGHT = (185, 198, 214, 255)
IRON_MID = (124, 138, 158, 255)
IRON_DARK = (68, 78, 96, 255)


def _shade(color: tuple[int, int, int, int], factor: float) -> tuple[int, int, int, int]:
    r, g, b, a = color
    return (
        max(0, min(255, int(r * factor))),
        max(0, min(255, int(g * factor))),
        max(0, min(255, int(b * factor))),
        a,
    )


def _new_canvas(w: int, h: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", (w * SCALE, h * SCALE), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def _finalize(img: Image.Image, target_w: int, target_h: int, flip_x: bool = False) -> Image.Image:
    out = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
    if flip_x:
        out = out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return out


def _draw_shadow(img: Image.Image, bbox: tuple[int, int, int, int], alpha: int = 105) -> None:
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse([c * SCALE for c in bbox], fill=(8, 12, 20, alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=3))
    img.alpha_composite(sh)


def _iso_box(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    w: int,
    h: int,
    depth: int,
    front_col: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
) -> None:
    """Dessine un bloc 2.5D avec face avant, flanc droit ombré et toit éclairé."""
    sx, sy, sw, sh, sd = x * SCALE, y * SCALE, w * SCALE, h * SCALE, depth * SCALE
    top_col = _shade(front_col, 1.24)
    side_col = _shade(front_col, 0.72)

    # Face avant
    draw.rectangle([sx, sy, sx + sw, sy + sh], fill=front_col, outline=outline, width=2)
    # Reflet vertical subtil sur face avant
    draw.rectangle([sx + 3, sy + 3, sx + max(6, sw // 4), sy + sh - 3], fill=_shade(front_col, 1.12))
    # Toit incliné 2.5D
    top_pts = [(sx, sy), (sx + sd, sy - sd // 2), (sx + sw + sd, sy - sd // 2), (sx + sw, sy)]
    draw.polygon(top_pts, fill=top_col, outline=outline)
    # Flanc droit 2.5D
    side_pts = [(sx + sw, sy), (sx + sw + sd, sy - sd // 2), (sx + sw + sd, sy + sh - sd // 2), (sx + sw, sy + sh)]
    draw.polygon(side_pts, fill=side_col, outline=outline)


def _draw_circle(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    r: int,
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
    highlight: bool = True,
) -> None:
    draw.ellipse(
        [(cx - r) * SCALE, (cy - r) * SCALE, (cx + r) * SCALE, (cy + r) * SCALE],
        fill=fill,
        outline=outline,
        width=2,
    )
    if highlight and r >= 6:
        hr = max(2, r // 3)
        hx = cx - r // 3
        hy = cy - r // 3
        draw.ellipse(
            [(hx - hr) * SCALE, (hy - hr) * SCALE, (hx + hr) * SCALE, (hy + hr) * SCALE],
            fill=_shade(fill, 1.32),
        )


def _draw_poly(
    draw: ImageDraw.ImageDraw,
    pts: Iterable[tuple[int, int]],
    fill: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] = DARK_OUTLINE,
) -> None:
    scaled = [(px * SCALE, py * SCALE) for px, py in pts]
    draw.polygon(scaled, fill=fill, outline=outline)


def render_hdv_sprite(age: int, player_id: int) -> Image.Image:
    w, h = 96, 112
    img, d = _new_canvas(w, h)
    _draw_shadow(img, (8, 92, 88, 108), alpha=120)
    d = ImageDraw.Draw(img)

    team_col = P1_ACCENT if player_id == 1 else P2_ACCENT
    team_dark = P1_DARK if player_id == 1 else P2_DARK

    palettes = {
        1: (148, 104, 72, 255),
        2: (102, 122, 142, 255),
        3: (64, 126, 198, 255),
        4: (132, 64, 172, 255),
    }
    wall_col = palettes[age]

    if age == 1:
        # Campement Primitif : palissade 2.5D + grande tente tribale conique
        _iso_box(d, 16, 62, 58, 36, 10, (124, 82, 52, 255))
        _draw_poly(d, [(12, 66), (48, 22), (82, 66)], wall_col)
        _draw_poly(d, [(48, 22), (82, 66), (62, 66)], _shade(wall_col, 0.78))
        _draw_poly(d, [(36, 98), (36, 74), (48, 66), (56, 74), (56, 98)], (34, 24, 18, 255))
    else:
        # Âges 2 à 4 : donjon 2.5D + tours latérales + créneaux + porte fortifiée
        keep_h = 44 + age * 6
        keep_y = 98 - keep_h
        # Tour arrière gauche & droite
        _iso_box(d, 10, keep_y + 10, 18, keep_h - 10, 7, _shade(wall_col, 0.9))
        _iso_box(d, 64, keep_y + 10, 18, keep_h - 10, 7, _shade(wall_col, 0.85))
        # Donjon central
        _iso_box(d, 24, keep_y, 44, keep_h, 10, wall_col)
        # Toit pyramidal / couronne d'âge
        roof_col = team_col if age == 2 else (GOLD if age >= 3 else team_col)
        _draw_poly(d, [(22, keep_y), (48, keep_y - 22), (72, keep_y)], roof_col)
        _draw_poly(d, [(48, keep_y - 22), (72, keep_y), (78, keep_y - 6)], _shade(roof_col, 0.75))
        # Créneaux dorés Âge 3-4
        if age >= 3:
            for cx in (26, 39, 52):
                _iso_box(d, cx, keep_y - 6, 8, 6, 3, GOLD)
        # Porte arquée
        d.rounded_rectangle([37 * SCALE, 74 * SCALE, 55 * SCALE, 98 * SCALE], radius=8 * SCALE, fill=(24, 30, 42, 255), outline=IRON_LIGHT, width=2)
        if age == 4:
            # Gemme légendaire sur le fronton
            _draw_circle(d, 46, keep_y + 16, 6, (86, 212, 255, 255))

    # Étendard d'équipe au sommet
    pole_x = 48
    pole_top = 12 if age >= 2 else 14
    d.line([(pole_x * SCALE, (pole_top + 18) * SCALE), (pole_x * SCALE, pole_top * SCALE)], fill=IRON_LIGHT, width=3)
    _draw_poly(d, [(pole_x, pole_top), (pole_x + 20, pole_top + 6), (pole_x, pole_top + 13)], team_col, outline=team_dark)

    return _finalize(img, w, h, flip_x=(player_id == 2))


def render_turret_sprite(turret_id: str, player_id: int) -> Image.Image:
    w, h = 48, 48
    img, d = _new_canvas(w, h)
    _draw_shadow(img, (8, 37, 40, 46), alpha=95)
    d = ImageDraw.Draw(img)

    team_col = P1_ACCENT if player_id == 1 else P2_ACCENT
    if turret_id == "tour_archers":
        _iso_box(d, 11, 20, 22, 20, 6, (142, 94, 58, 255))
        _iso_box(d, 9, 14, 26, 7, 6, (176, 120, 76, 255))
        _draw_circle(d, 22, 11, 6, team_col)
    elif turret_id == "canon":
        _iso_box(d, 10, 28, 24, 12, 5, (120, 82, 52, 255))
        d.rounded_rectangle([14 * SCALE, 15 * SCALE, 40 * SCALE, 29 * SCALE], radius=6 * SCALE, fill=IRON_MID, outline=DARK_OUTLINE, width=2)
        _draw_circle(d, 38, 22, 5, IRON_DARK)
        _draw_circle(d, 16, 36, 6, team_col)
    elif turret_id == "mortier":
        _iso_box(d, 10, 28, 24, 12, 6, IRON_DARK)
        _draw_poly(d, [(14, 30), (22, 10), (34, 14), (26, 32)], (224, 112, 64, 255))
        _draw_circle(d, 28, 12, 5, GOLD)
        _draw_circle(d, 15, 34, 4, team_col)
    else:  # tour_enfer
        _iso_box(d, 12, 22, 20, 18, 6, (62, 66, 82, 255))
        _draw_poly(d, [(15, 22), (22, 8), (29, 22)], (218, 56, 48, 255))
        _draw_circle(d, 22, 11, 7, (255, 198, 64, 255))
        _draw_circle(d, 22, 11, 3, (255, 245, 210, 255))

    return _finalize(img, w, h, flip_x=(player_id == 2))


def render_unit_sprite(unit_id: str, player_id: int) -> Image.Image:
    w, h = 56, 64
    img, d = _new_canvas(w, h)
    shadow_y = 54 if unit_id == "dragon" else 50
    _draw_shadow(img, (12, shadow_y, 44, shadow_y + 10), alpha=85 if unit_id == "dragon" else 110)
    d = ImageDraw.Draw(img)

    team_col = P1_ACCENT if player_id == 1 else P2_ACCENT

    if unit_id == "barbare":
        _iso_box(d, 18, 24, 18, 24, 5, (235, 168, 72, 255))
        _draw_circle(d, 27, 16, 9, (246, 206, 154, 255))
        _draw_poly(d, [(19, 12), (28, 4), (35, 12)], GOLD)  # crinière blonde
        d.rectangle([14 * SCALE, 28 * SCALE, 22 * SCALE, 38 * SCALE], fill=team_col, outline=DARK_OUTLINE, width=2)
        _draw_poly(d, [(36, 16), (44, 12), (42, 34), (36, 34)], IRON_LIGHT)  # épée
    elif unit_id == "archer":
        _iso_box(d, 20, 26, 15, 22, 4, (224, 72, 128, 255))
        _draw_circle(d, 27, 18, 8, (248, 210, 170, 255))
        _draw_poly(d, [(18, 18), (27, 8), (36, 18)], (68, 178, 108, 255))  # capuche
        d.arc([28 * SCALE, 16 * SCALE, 44 * SCALE, 40 * SCALE], -85, 85, fill=GOLD_DARK, width=3)
        _draw_circle(d, 20, 32, 4, team_col)
    elif unit_id == "gobelin":
        _iso_box(d, 20, 32, 14, 18, 4, (84, 178, 92, 255))
        _draw_circle(d, 27, 24, 8, (108, 206, 114, 255))
        _draw_poly(d, [(13, 21), (20, 23), (19, 27)], (108, 206, 114, 255))
        _draw_poly(d, [(35, 23), (42, 21), (36, 27)], (108, 206, 114, 255))
        _draw_circle(d, 38, 38, 6, GOLD)  # sac d'or
        _draw_circle(d, 22, 37, 3, team_col)
    elif unit_id == "geant":
        _iso_box(d, 13, 18, 26, 32, 7, (206, 98, 54, 255))
        _draw_circle(d, 26, 13, 10, (240, 188, 146, 255))
        _iso_box(d, 14, 24, 24, 7, 7, team_col)  # épaulière équipe
    elif unit_id == "chevalier":
        _iso_box(d, 16, 22, 22, 26, 6, IRON_MID)
        _draw_circle(d, 27, 15, 9, IRON_LIGHT)
        _draw_poly(d, [(23, 6), (31, 4), (30, 12)], team_col)  # panache
        _draw_poly(d, [(10, 24), (20, 24), (20, 42), (15, 46), (10, 42)], team_col)  # bouclier
        d.line([(39 * SCALE, 40 * SCALE), (44 * SCALE, 12 * SCALE)], fill=IRON_LIGHT, width=3)  # lance
    elif unit_id == "sorcier":
        _iso_box(d, 18, 24, 18, 24, 5, (38, 136, 218, 255))
        _draw_circle(d, 27, 17, 8, (242, 202, 168, 255))
        _draw_poly(d, [(16, 17), (27, 5), (38, 17)], team_col)  # capuche
        _draw_circle(d, 40, 24, 6, (255, 142, 42, 255))  # boule de feu
        _draw_circle(d, 40, 24, 3, GOLD)
    elif unit_id == "valkyrie":
        _iso_box(d, 17, 23, 20, 25, 5, (238, 112, 68, 255))
        _draw_circle(d, 27, 15, 9, (246, 202, 168, 255))
        _draw_poly(d, [(17, 11), (27, 6), (37, 11)], (216, 76, 38, 255))
        _draw_poly(d, [(32, 18), (48, 14), (48, 28), (32, 24)], IRON_LIGHT)  # hache
        _draw_circle(d, 21, 32, 4, team_col)
    elif unit_id == "chevaucheur_cochon":
        _iso_box(d, 14, 30, 26, 18, 6, (158, 116, 102, 255))  # sanglier
        _iso_box(d, 20, 17, 15, 16, 4, (116, 78, 56, 255))  # cavalier
        _draw_circle(d, 27, 12, 7, (116, 78, 56, 255))
        _iso_box(d, 35, 14, 10, 8, 3, IRON_MID)  # marteau
        _draw_circle(d, 18, 36, 4, team_col)
    elif unit_id == "archimage":
        _iso_box(d, 17, 23, 20, 26, 5, (146, 62, 186, 255))
        _draw_circle(d, 27, 15, 8, (246, 214, 184, 255))
        _draw_poly(d, [(15, 14), (27, 2), (39, 14)], (118, 42, 156, 255))  # chapeau pointu
        d.line([(40 * SCALE, 46 * SCALE), (40 * SCALE, 14 * SCALE)], fill=GOLD_DARK, width=3)
        _draw_circle(d, 40, 12, 6, (112, 224, 255, 255))  # cristal arcanique
        _draw_circle(d, 21, 32, 4, team_col)
    elif unit_id == "pekka":
        _iso_box(d, 12, 16, 28, 34, 7, (72, 84, 148, 255))
        _iso_box(d, 16, 8, 20, 13, 5, (56, 66, 122, 255))
        _draw_poly(d, [(13, 11), (18, 3), (21, 10)], (220, 84, 236, 255))
        _draw_poly(d, [(35, 10), (38, 3), (43, 11)], (220, 84, 236, 255))
        _draw_circle(d, 26, 15, 3, (255, 92, 220, 255))
        _draw_poly(d, [(39, 12), (48, 8), (46, 40), (39, 40)], IRON_LIGHT)
        _draw_circle(d, 18, 30, 5, team_col)
    elif unit_id == "dragon":
        # Ailes + corps flottant en hauteur
        _draw_poly(d, [(10, 18), (24, 6), (30, 22)], (182, 44, 44, 255))
        _iso_box(d, 16, 18, 22, 18, 6, (222, 58, 52, 255))
        _draw_circle(d, 38, 22, 8, (235, 76, 62, 255))
        _draw_poly(d, [(42, 22), (52, 18), (50, 28)], (255, 178, 54, 255))  # flamme
        _draw_circle(d, 22, 26, 4, team_col)
    else:  # golem
        _iso_box(d, 10, 14, 32, 36, 8, (112, 132, 144, 255))
        _iso_box(d, 16, 8, 20, 12, 6, (132, 152, 166, 255))
        _draw_circle(d, 21, 26, 5, (148, 82, 220, 255))  # cristaux violets
        _draw_circle(d, 33, 32, 4, (148, 82, 220, 255))
        _draw_circle(d, 26, 15, 3, team_col)

    return _finalize(img, w, h, flip_x=(player_id == 2))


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
    print(f"Generated {len(paths)} 2.5D PNG sprites in {OUT_DIR} ({total_kb:.1f} KB)")
