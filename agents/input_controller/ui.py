#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  ui.py
#  InputController
#  Clash of Clicks — Interface Joueur Pygame complète (Polish UX & Gameplay)
#

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import pygame

from audio import EpicMusicPlayer

if TYPE_CHECKING:
    from InputController import InputController

WIDTH = 1280
HEIGHT = 880
FPS = 60

# Palette médiévale forgée (Ardoise métallique / Bronze brossé / Or royal / Lueur Émeraude)
BG = (14, 19, 28)
PANEL = (24, 34, 48)
PANEL_BOT = (16, 23, 34)
PANEL_ALT = (30, 41, 58)
CARD = (36, 48, 66)
CARD_BOT = (23, 32, 46)
CARD_HOVER = (48, 63, 88)
CARD_HOVER_BOT = (32, 43, 62)
BORDER = (116, 95, 62)
BORDER_BRIGHT = (194, 156, 92)
BRONZE = (132, 92, 48)
BRONZE_DARK = (74, 52, 32)
GOLD = (247, 201, 72)
GOLD_DARK = (176, 128, 36)
WOOD = (128, 76, 38)
WOOD_LIGHT = (164, 102, 54)
BLUE_XP = (86, 182, 255)
P1_BLUE = (66, 165, 245)
P2_RED = (239, 83, 80)
GREEN_OK = (67, 206, 140)
GREEN_GLOW = (54, 214, 142)
AMBER_WAIT = (245, 170, 40)
RED_ERR = (235, 87, 87)
PURPLE_SPELL = (171, 104, 240)
LOCKED = (45, 36, 30)
LOCKED_BOT = (31, 24, 20)
TEXT = (242, 246, 255)
MUTED = (162, 174, 196)


@dataclass
class FloatingText:
    text: str
    x: float
    y: float
    ttl: float = 0.85
    vy: float = -48.0


def _fmt_number(value: float | int) -> str:
    if isinstance(value, int) or abs(float(value) - round(float(value))) < 1e-6:
        return f"{int(round(float(value))):,}".replace(",", " ")
    return f"{float(value):.1f}"


def _hex_to_rgb(
    hex_color: str, fallback: tuple[int, int, int] = GOLD
) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return (
                int(cleaned[0:2], 16),
                int(cleaned[2:4], 16),
                int(cleaned[4:6], 16),
            )
        except ValueError:
            return fallback
    return fallback


class ClickerUI:
    """Interface Pygame complète : Accueil 1J/2J, Mon Village, Mini-map, Clicker & Boutique."""

    def __init__(
        self,
        agent: InputController,
        show_menu: bool = False,
        port: int = 5670,
        device: str = "en0",
        enable_audio: bool | None = None,
        broker: str | None = None,
        test_mode: bool = False,
    ) -> None:
        self._agent = agent
        self._show_menu = bool(show_menu)
        self._test_mode = bool(test_mode)
        self._selected_test_age: int = 5
        self._port = int(port)
        self._device = str(device)
        self._broker: str | None = (
            broker.strip() if isinstance(broker, str) and broker.strip() else None
        )
        self._selected_mode = "solo" if self._agent.player_id == 1 else "lan"
        self._selected_difficulty = "medium"
        self._lan_role = "host" if self._agent.player_id == 1 else "join"

        pygame.init()
        pygame.font.init()

        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption(
            f"Clash of Clicks — Poste Joueur {self._agent.player_id}"
        )
        self.clock = pygame.time.Clock()
        self.running = True

        self._font_title = pygame.font.SysFont("sans", 24, bold=True)
        self._font_heading = pygame.font.SysFont("sans", 16, bold=True)
        self._font_body = pygame.font.SysFont("sans", 14, bold=False)
        self._font_body_bold = pygame.font.SysFont("sans", 14, bold=True)
        self._font_small = pygame.font.SysFont("sans", 12)
        self._font_tiny = pygame.font.SysFont("sans", 11)
        self._font_big_stat = pygame.font.SysFont("sans", 22, bold=True)

        self._music = EpicMusicPlayer(enabled=enable_audio)
        self._music.start()

        self._sprite_cache: dict[str, pygame.Surface] = {}
        self._scaled_sprite_cache: dict[tuple[str, int], pygame.Surface] = {}
        self._grad_cache: dict[tuple[Any, ...], pygame.Surface] = {}
        self._bg_crop_cache: dict[tuple[int, int, str, int], pygame.Surface] = {}
        self._bg_surfs_by_age: dict[int, pygame.Surface] = {}
        self._bg_raw_surf: pygame.Surface | None = None
        self._load_village_sprites()

        self._anim_time = 0.0
        self._chest_pulse = 0.0
        self._particles: list[FloatingText] = []
        self._last_click_pos: tuple[int, int] = (222, 274)

        self._selected_troop_age: int = 1
        self._last_known_age: int = 1
        self._selected_turret_slot: int | None = None
        self._seen_reset_gen: int = self._agent.reset_generation

        self._prev_own_base_hp: int | None = None
        self._prev_own_unit_hps: dict[str, int] = {}
        self._prev_all_units: dict[str, tuple[int, str]] = {}
        self._prev_enemy_unit_ids: set[str] = set()
        self._prev_enemy_spell_keys: set[str] = set()
        self._prev_attack_ids: set[str] = set()
        self._prev_match_status_sfx: str = "waiting"
        self._prev_age_sfx: int = int(self._agent.get_resources_state().get("age", 1))
        self._world_sfx_initialized: bool = False

        self._chat_text: str = ""
        self._chat_focused: bool = False
        self._chat_sent_flash: float = 0.0
        self._dragging_slider: str | None = None

        self.minimap_rect = pygame.Rect(0, 0, 0, 0)
        self.chest_rect = pygame.Rect(0, 0, 0, 0)
        self.reset_rect = pygame.Rect(0, 0, 0, 0)
        self.mute_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.village_rect = pygame.Rect(0, 0, 0, 0)
        self.play_again_rect = pygame.Rect(WIDTH // 2 - 125, HEIGHT // 2 + 125, 250, 48)
        self.age_upgrade_rect = pygame.Rect(0, 0, 0, 0)
        self.spell_rect = pygame.Rect(0, 0, 0, 0)
        self.troop_age_tabs: list[tuple[pygame.Rect, int]] = []
        self.troop_buttons: list[tuple[pygame.Rect, str, str]] = []
        self._right_tab: str = "shop"
        self.tab_shop_rect = pygame.Rect(0, 0, 0, 0)
        self.tab_tree_rect = pygame.Rect(0, 0, 0, 0)
        self.troop_tree_buttons: list[tuple[pygame.Rect, str]] = []
        self.shop_buttons: list[tuple[pygame.Rect, str, str]] = []
        self.turret_slot_buttons: list[tuple[pygame.Rect, int]] = []
        self.turret_buy_buttons: list[tuple[pygame.Rect, str]] = []

        self.chat_input_rect = pygame.Rect(0, 0, 0, 0)
        self.chat_send_rect = pygame.Rect(0, 0, 0, 0)
        self.quick_chat_buttons: list[tuple[pygame.Rect, str]] = []

        self.menu_difficulty_buttons: list[tuple[pygame.Rect, str]] = []
        self.menu_solo_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_test_age_buttons: list[tuple[pygame.Rect, int]] = []
        self.menu_test_start_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_lan_role_buttons: list[tuple[pygame.Rect, str]] = []
        self.menu_lan_host_tab_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_lan_join_tab_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_lan_btn_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_audio_panel_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_music_toggle_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_music_vol_down_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_music_slider_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_music_vol_up_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_sfx_toggle_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_sfx_vol_down_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_sfx_slider_rect = pygame.Rect(0, 0, 0, 0)
        self.menu_sfx_vol_up_rect = pygame.Rect(0, 0, 0, 0)
        self._build_layout()
        if self._show_menu:
            self._agent.emit_game_paused(True)

    @property
    def show_menu(self) -> bool:
        return self._show_menu

    @property
    def selected_mode(self) -> str:
        return self._selected_mode

    @property
    def selected_difficulty(self) -> str:
        return self._selected_difficulty

    @property
    def lan_role(self) -> str:
        return self._lan_role

    @property
    def broker(self) -> str | None:
        return self._broker

    @property
    def is_muted(self) -> bool:
        return self._music.muted

    @property
    def music_enabled(self) -> bool:
        return self._music.music_enabled

    @property
    def sfx_enabled(self) -> bool:
        return self._music.sfx_enabled

    @property
    def music_volume(self) -> float:
        return self._music.music_volume

    @property
    def sfx_volume(self) -> float:
        return self._music.sfx_volume

    @property
    def chat_text(self) -> str:
        return self._chat_text

    @property
    def chat_focused(self) -> bool:
        return self._chat_focused

    @property
    def sfx_history(self) -> list[str]:
        return self._music.sfx_history

    @property
    def loaded_village_sprites_count(self) -> int:
        return len(self._sprite_cache)

    @property
    def right_tab(self) -> str:
        return self._right_tab

    @staticmethod
    def _render_rig_portrait_surface(
        rig_dir: Path, player_id: int, has_display: bool
    ) -> pygame.Surface | None:
        """Assemble la pose idle (frame 0) d'un rig squelettique en portrait Pygame RGBA."""
        try:
            from PIL import Image
        except ImportError:
            return None
        try:
            data = json.loads((rig_dir / "rig.json").read_text(encoding="utf-8"))
            bones: dict[str, dict[str, Any]] = data["bones"]
            canvas_ref = data.get("meta", {}).get("canvas_reference", {})
            cw = int(canvas_ref.get("width", 420))
            ch = int(canvas_ref.get("height", 320))
            rx = float(canvas_ref.get("root_x", cw * 0.5))
            ry = float(canvas_ref.get("root_y", ch * 0.5))
            kfs = data.get("animations", {}).get("idle", {}).get("keyframes", [])
            pose = kfs[0]["bones"] if kfs else {}

            ordered: list[str] = []
            visited: set[str] = set()

            def _visit(name: str) -> None:
                if name in visited:
                    return
                parent = bones[name]["parent"]
                if parent is not None:
                    _visit(str(parent))
                visited.add(name)
                ordered.append(name)

            for b_name in bones:
                _visit(b_name)

            world: dict[str, tuple[float, float, float]] = {}
            for name in ordered:
                b = bones[name]
                k = pose.get(name, {})
                dx = float(k.get("dx", 0.0))
                dy = float(k.get("dy", 0.0))
                ang = float(k.get("angle", 0.0))
                parent = b["parent"]
                if parent is None:
                    world[name] = (rx + dx, ry + dy, ang)
                else:
                    px, py, pang = world[str(parent)]
                    rad = math.radians(pang)
                    c, s = math.cos(rad), math.sin(rad)
                    lx = float(b["offset_x"]) + dx
                    ly = float(b["offset_y"]) + dy
                    world[name] = (px + lx * c - ly * s, py + lx * s + ly * c, pang + ang)

            canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            for name in sorted(bones.keys(), key=lambda n: int(bones[n]["z_index"])):
                b = bones[name]
                im = Image.open(rig_dir / b["image"]).convert("RGBA")
                wx, wy, wang = world[name]
                px, py = float(b["pivot_x"]), float(b["pivot_y"])
                rad = math.radians(-wang)
                c, s = math.cos(rad), math.sin(rad)
                affine = (c, -s, px - c * wx + s * wy, s, c, py - s * wx - c * wy)
                warped = im.transform((cw, ch), Image.Transform.AFFINE, affine, resample=Image.Resampling.BILINEAR)
                canvas = Image.alpha_composite(canvas, warped)

            bbox = canvas.getbbox()
            if bbox:
                canvas = canvas.crop(bbox)
            if int(player_id) == 2:
                arr = np.array(canvas, dtype=np.float32)
                r, g, b_ch, a = arr[..., 0] / 255.0, arr[..., 1] / 255.0, arr[..., 2] / 255.0, arr[..., 3]
                cmax = np.maximum(np.maximum(r, g), b_ch)
                cmin = np.minimum(np.minimum(r, g), b_ch)
                delta = cmax - cmin + 1e-8
                sat = np.where(cmax > 1e-5, delta / (cmax + 1e-8), 0.0)
                hue = np.zeros_like(cmax)
                m_r = cmax == r
                m_g = (cmax == g) & (~m_r)
                m_b = (~m_r) & (~m_g)
                hue[m_r] = 60.0 * (((g[m_r] - b_ch[m_r]) / delta[m_r]) % 6.0)
                hue[m_g] = 60.0 * (((b_ch[m_g] - r[m_g]) / delta[m_g]) + 2.0)
                hue[m_b] = 60.0 * (((r[m_b] - g[m_b]) / delta[m_b]) + 4.0)
                mask = (a > 0) & (hue >= 195.0) & (hue <= 250.0) & (sat > 0.25)
                if np.any(mask):
                    v = cmax[mask]
                    s_val = np.clip(sat[mask] * 1.04, 0.0, 1.0)
                    c_val = v * s_val
                    x_val = c_val * (1.0 - abs(((2.0 / 60.0) % 2.0) - 1.0))
                    m_val = v - c_val
                    arr[mask, 0] = np.clip((c_val + m_val) * 255.0, 0, 255)
                    arr[mask, 1] = np.clip((x_val + m_val) * 255.0, 0, 255)
                    arr[mask, 2] = np.clip(m_val * 255.0, 0, 255)
                canvas = Image.fromarray(arr.astype(np.uint8), mode="RGBA").transpose(Image.Transpose.FLIP_LEFT_RIGHT)

            surf = pygame.image.fromstring(canvas.tobytes(), canvas.size, "RGBA")
            return surf.convert_alpha() if has_display else surf
        except Exception:
            return None

    def _load_village_sprites(self) -> None:
        sprites_dir = Path(__file__).resolve().parents[2] / "assets" / "sprites"
        if not sprites_dir.is_dir():
            return
        pid = self._agent.player_id
        suffix = f"_p{pid}"
        has_display = pygame.display.get_surface() is not None

        for png_path in sorted(sprites_dir.glob("*.png")):
            stem = png_path.stem
            load_team = stem.endswith(suffix) and stem.startswith(
                ("farm_", "hdv_", "turret_", "unit_", "fx_arrow")
            )
            load_fx = stem in ("fx_heal_aura", "fx_lightning_bolt", "fx_meteor")
            if stem.startswith("bg_age_"):
                try:
                    age_idx = int(stem.rsplit("_", 1)[-1])
                    bg_s = pygame.image.load(str(png_path))
                    self._bg_surfs_by_age[age_idx] = bg_s.convert() if has_display else bg_s
                except (ValueError, pygame.error, OSError):
                    pass
                continue
            if stem == "bg_battlefield":
                try:
                    bg_s = pygame.image.load(str(png_path))
                    self._bg_raw_surf = bg_s.convert() if has_display else bg_s
                except (pygame.error, OSError):
                    pass
                continue
            if not (load_team or load_fx):
                continue
            try:
                surf = pygame.image.load(str(png_path))
                if has_display:
                    surf = surf.convert_alpha()
                self._sprite_cache[stem] = surf
            except (pygame.error, OSError):
                continue

        vader_head = sprites_dir.parent / "vader_rig" / "head.png"
        if vader_head.is_file():
            try:
                v_surf = pygame.image.load(str(vader_head))
                if has_display:
                    v_surf = v_surf.convert_alpha()
                self._sprite_cache["unit_dark_vador_p1"] = v_surf
                self._sprite_cache["unit_dark_vador_p2"] = v_surf
            except (pygame.error, OSError):
                pass

        rig_portrait_dirs = {
            "velociraptor": "raptor_rig",
            "dilophosaure": "dilophosaurus_rig",
            "trex": "trex_rig",
            "asterix": "asterix_rig",
            "panoramix": "panoramix_rig",
            "obelix": "obelix_rig",
            "aragorn": "aragorn_rig",
            "legolas": "legolas_rig",
            "troll": "dwarf_rig",
        }
        for unit_id, folder_name in rig_portrait_dirs.items():
            rig_dir = sprites_dir.parent / folder_name
            if (rig_dir / "rig.json").is_file():
                p_surf = self._render_rig_portrait_surface(rig_dir, pid, has_display)
                if p_surf is not None:
                    self._sprite_cache[f"unit_{unit_id}{suffix}"] = p_surf

        vader_head = sprites_dir.parent / "vader_rig" / "head.png"
        if vader_head.is_file():
            try:
                v_surf = pygame.image.load(str(vader_head))
                if has_display:
                    v_surf = v_surf.convert_alpha()
                self._sprite_cache["unit_dark_vador_p1"] = v_surf
                self._sprite_cache["unit_dark_vador_p2"] = v_surf
            except (pygame.error, OSError):
                pass

        rig_portrait_dirs = {
            "velociraptor": "raptor_rig",
            "dilophosaure": "dilophosaurus_rig",
            "trex": "trex_rig",
            "asterix": "asterix_rig",
            "panoramix": "panoramix_rig",
            "obelix": "obelix_rig",
            "aragorn": "aragorn_rig",
            "legolas": "legolas_rig",
            "troll": "dwarf_rig",
            "dark_vador": "vader_rig",
        }
        for unit_id, folder_name in rig_portrait_dirs.items():
            rig_dir = sprites_dir.parent / folder_name
            if (rig_dir / "rig.json").is_file():
                p_surf = self._render_rig_portrait_surface(rig_dir, pid, has_display)
                if p_surf is not None:
                    self._sprite_cache[f"unit_{unit_id}{suffix}"] = p_surf

        ui_dir = sprites_dir / "ui"
        if ui_dir.is_dir():
            for png_path in sorted(ui_dir.glob("*.png")):
                try:
                    surf = pygame.image.load(str(png_path))
                    if has_display:
                        surf = surf.convert_alpha()
                    self._sprite_cache[f"ui_{png_path.stem}"] = surf
                except (pygame.error, OSError):
                    continue

    def _get_bg_crop(self, w: int, h: int, mode: str, age_lvl: int = 1) -> pygame.Surface | None:
        clamped_age = max(1, min(5, int(age_lvl)))
        src_bg = self._bg_surfs_by_age.get(clamped_age) or self._bg_raw_surf
        if src_bg is None or w <= 0 or h <= 0:
            return None
        ck = (w, h, mode, clamped_age)
        cached = self._bg_crop_cache.get(ck)
        if cached is not None:
            return cached
        bw, bh = src_bg.get_size()
        if mode == "village":
            # Panorama par Âge : collines + horizon haut-centre
            crop_h = max(120, int(bh * 0.56))
            crop_y = max(0, int(bh * 0.24))
            sub = src_bg.subsurface(pygame.Rect(0, crop_y, bw, min(crop_h, bh - crop_y)))
            try:
                out = pygame.transform.smoothscale(sub, (w, h))
            except pygame.error:
                out = pygame.transform.scale(sub, (w, h))
        else:
            # Fond complet assombri pour le menu d'accueil
            try:
                out = pygame.transform.smoothscale(src_bg, (w, h))
            except pygame.error:
                out = pygame.transform.scale(src_bg, (w, h))
            shade = pygame.Surface((w, h), pygame.SRCALPHA)
            shade.fill((10, 15, 24, 178))
            out = out.copy()
            out.blit(shade, (0, 0))
        self._bg_crop_cache[ck] = out
        return out

    def _get_scaled_sprite(
        self, key: str, target_h: int, max_w: int | None = None
    ) -> pygame.Surface | None:
        base_surf = self._sprite_cache.get(key)
        if base_surf is None or target_h <= 0:
            return None
        cache_key = (key, target_h, max_w)
        cached = self._scaled_sprite_cache.get(cache_key)
        if cached is not None:
            return cached
        bw, bh = base_surf.get_size()
        if bw <= 0 or bh <= 0:
            return None
        target_w = max(1, int(round(target_h * (bw / float(bh)))))
        final_h = target_h
        if max_w is not None and target_w > max_w:
            scale_f = max_w / float(target_w)
            target_w = max_w
            final_h = max(8, int(round(target_h * scale_f)))
        try:
            scaled = pygame.transform.smoothscale(base_surf, (target_w, final_h))
        except pygame.error:
            scaled = pygame.transform.scale(base_surf, (target_w, final_h))
        self._scaled_sprite_cache[cache_key] = scaled
        return scaled

    def _build_layout(self) -> None:
        self.mute_rect = pygame.Rect(WIDTH - 314, 21, 96, 38)
        self.menu_btn_rect = pygame.Rect(WIDTH - 210, 21, 88, 38)
        self.reset_rect = pygame.Rect(WIDTH - 114, 21, 92, 38)
        self.minimap_rect = pygame.Rect(16, 82, WIDTH - 32, 74)

        # Colonne gauche (x: 16..428, y: 164..828)
        self.chest_rect = pygame.Rect(122, 208, 200, 126)
        self.age_upgrade_rect = pygame.Rect(30, 394, 184, 62)
        self.spell_rect = pygame.Rect(226, 394, 186, 62)

        self.troop_age_tabs.clear()
        for idx in range(5):
            tab_rect = pygame.Rect(204 + idx * 41, 472, 37, 24)
            self.troop_age_tabs.append((tab_rect, idx + 1))

        self._rebuild_troop_buttons(self._selected_troop_age)

        # Colonne droite (x: 442..1264, y: 164..828)
        self.village_rect = pygame.Rect(456, 174, 794, 152)
        self.tab_shop_rect = pygame.Rect(934, 331, 118, 25)
        self.tab_tree_rect = pygame.Rect(1058, 331, 192, 25)

        self.troop_tree_buttons.clear()
        branches = self._agent.troop_upgrades_config.get("branches", [])
        if isinstance(branches, list):
            for b_idx, branch in enumerate(branches[:3]):
                row_y = 398 + b_idx * 144
                units_in_branch = list(branch.get("units", []))
                for u_idx, unit_id in enumerate(units_in_branch[:5]):
                    t_rect = pygame.Rect(458 + u_idx * 160, row_y, 152, 108)
                    self.troop_tree_buttons.append((t_rect, str(unit_id)))

        self.shop_buttons.clear()
        col_x = 456
        card_w = 390
        gap_x = 14

        # 1. Améliorations de clic (2x2)
        upgrade_y_start = 362
        for idx, cfg in enumerate(self._agent.click_upgrades_config):
            col = idx % 2
            row = idx // 2
            rect = pygame.Rect(
                col_x + col * (card_w + gap_x),
                upgrade_y_start + row * 72,
                card_w,
                64,
            )
            self.shop_buttons.append((rect, "click_upgrade", str(cfg["id"])))

        # 2. Bâtiments de farm passif (2x3)
        building_y_start = 532
        for idx, cfg in enumerate(self._agent.farm_buildings_config):
            col = idx % 2
            row = idx // 2
            rect = pygame.Rect(
                col_x + col * (card_w + gap_x),
                building_y_start + row * 58,
                card_w,
                52,
            )
            self.shop_buttons.append((rect, "building", str(cfg["id"])))

        # 3. Tourelles défensives : 3 slots + 5 boutons d'achat
        self.turret_slot_buttons.clear()
        for slot_idx in range(3):
            s_rect = pygame.Rect(col_x + slot_idx * 268, 730, 258, 36)
            self.turret_slot_buttons.append((s_rect, slot_idx))

        self.turret_buy_buttons.clear()
        for idx, cfg in enumerate(self._agent.turrets_config[:5]):
            b_rect = pygame.Rect(col_x + idx * 160, 772, 152, 50)
            self.turret_buy_buttons.append((b_rect, str(cfg["id"])))

        # Zone Chat Arène (colonne gauche, sous les troupes)
        self.chat_input_rect = pygame.Rect(38, 742, 290, 28)
        self.chat_send_rect = pygame.Rect(334, 742, 70, 28)
        quick_labels = ("GG!", "Bien joué", "À l'attaque !", "Bonne chance")
        self.quick_chat_buttons.clear()
        q_x = 38
        q_widths = (48, 84, 108, 112)
        for q_lbl, q_w in zip(quick_labels, q_widths):
            self.quick_chat_buttons.append((pygame.Rect(q_x, 778, q_w, 28), q_lbl))
            q_x += q_w + 4

        # Menu d'accueil 1J / 2J LAN + Paramètres Audio
        card_w_menu = 486
        card_h_menu = 408
        left_card_x = WIDTH // 2 - card_w_menu - 22
        right_card_x = WIDTH // 2 + 22
        cards_y = 166

        self.menu_difficulty_buttons.clear()
        diff_w = 136
        diff_gap = 12
        for idx, diff in enumerate(("easy", "medium", "hard")):
            d_rect = pygame.Rect(
                left_card_x + 28 + idx * (diff_w + diff_gap),
                cards_y + 124,
                diff_w,
                56,
            )
            self.menu_difficulty_buttons.append((d_rect, diff))

        self.menu_solo_btn_rect = pygame.Rect(
            left_card_x + 28, cards_y + card_h_menu - 72, card_w_menu - 56, 50
        )
        lan_tab_w = (card_w_menu - 56 - 12) // 2
        self.menu_lan_host_tab_rect = pygame.Rect(
            right_card_x + 28, cards_y + 112, lan_tab_w, 38
        )
        self.menu_lan_join_tab_rect = pygame.Rect(
            right_card_x + 28 + lan_tab_w + 12, cards_y + 112, lan_tab_w, 38
        )
        self.menu_lan_role_buttons = [
            (self.menu_lan_host_tab_rect, "host"),
            (self.menu_lan_join_tab_rect, "join"),
        ]
        self.menu_lan_btn_rect = pygame.Rect(
            right_card_x + 28, cards_y + card_h_menu - 72, card_w_menu - 56, 50
        )

        # Layout dédié Mode Test Sandbox (uniquement actif avec --test-mode)
        self.menu_test_age_buttons.clear()
        test_panel_x = WIDTH // 2 - 490
        test_panel_w = 980
        age_gap = 14
        age_btn_w = (test_panel_w - 56 - age_gap * 4) // 5
        for idx, age_lvl in enumerate(range(1, 6)):
            a_rect = pygame.Rect(
                test_panel_x + 28 + idx * (age_btn_w + age_gap),
                cards_y + 122,
                age_btn_w,
                168,
            )
            self.menu_test_age_buttons.append((a_rect, age_lvl))
        self.menu_test_start_btn_rect = pygame.Rect(
            test_panel_x + 220, cards_y + card_h_menu - 78, test_panel_w - 440, 54
        )

        audio_x = WIDTH // 2 - 490
        audio_y = 594
        self.menu_audio_panel_rect = pygame.Rect(audio_x, audio_y, 980, 198)
        self.menu_music_toggle_rect = pygame.Rect(audio_x + 170, audio_y + 62, 92, 34)
        self.menu_music_vol_down_rect = pygame.Rect(audio_x + 284, audio_y + 62, 36, 34)
        self.menu_music_slider_rect = pygame.Rect(audio_x + 332, audio_y + 71, 490, 16)
        self.menu_music_vol_up_rect = pygame.Rect(audio_x + 834, audio_y + 62, 36, 34)

        self.menu_sfx_toggle_rect = pygame.Rect(audio_x + 170, audio_y + 126, 92, 34)
        self.menu_sfx_vol_down_rect = pygame.Rect(audio_x + 284, audio_y + 126, 36, 34)
        self.menu_sfx_slider_rect = pygame.Rect(audio_x + 332, audio_y + 135, 490, 16)
        self.menu_sfx_vol_up_rect = pygame.Rect(audio_x + 834, audio_y + 126, 36, 34)

    def _rebuild_troop_buttons(self, age_level: int) -> None:
        self.troop_buttons.clear()
        troop_y_start = 502
        units = self._agent.get_units_for_age(age_level)
        if len(units) >= 4:
            troop_h = 48
            troop_gap = 5
        else:
            troop_h = 64
            troop_gap = 8
        for idx, cfg in enumerate(units[:4]):
            rect = pygame.Rect(
                30,
                troop_y_start + idx * (troop_h + troop_gap),
                382,
                troop_h,
            )
            self.troop_buttons.append((rect, "troop", str(cfg["id"])))

    def _reset_ui_state(self) -> None:
        self._particles.clear()
        self._selected_troop_age = 1
        self._last_known_age = 1
        self._right_tab = "shop"
        self._selected_turret_slot = None
        self._prev_own_base_hp = None
        self._prev_own_unit_hps.clear()
        self._prev_all_units.clear()
        self._prev_enemy_unit_ids.clear()
        self._prev_enemy_spell_keys.clear()
        self._prev_attack_ids.clear()
        self._prev_match_status_sfx = "waiting"
        self._prev_age_sfx = 1
        self._world_sfx_initialized = False
        self._rebuild_troop_buttons(1)

    def _sync_age_selection(self, state: dict[str, Any]) -> None:
        if self._agent.reset_generation != self._seen_reset_gen:
            self._seen_reset_gen = self._agent.reset_generation
            self._reset_ui_state()
            return
        current_age = int(state.get("age", 1))
        if current_age < self._last_known_age:
            self._reset_ui_state()
        elif current_age > self._last_known_age:
            self._selected_troop_age = current_age
            self._rebuild_troop_buttons(current_age)
        self._last_known_age = current_age

    def select_troop_age(self, age_level: int) -> bool:
        current_age = int(self._agent.get_resources_state().get("age", 1))
        if age_level < 1 or age_level > current_age:
            return False
        self._selected_troop_age = age_level
        self._rebuild_troop_buttons(age_level)
        return True

    def _trigger_click_feedback(self, pos: tuple[int, int] | None = None) -> None:
        state = self._agent.get_resources_state()
        gpc = state.get("gold_per_click", 1)
        px, py = pos if pos is not None else self.chest_rect.center
        self._chest_pulse = 1.0
        self._particles.append(
            FloatingText(text=f"+{gpc} Or", x=float(px), y=float(py - 18))
        )

    def _submit_chat_input(self) -> str | None:
        msg = self._chat_text.strip()
        self._chat_text = ""
        self._chat_focused = False
        if not msg:
            return None
        res = self._agent.emit_chat_message(msg)
        if res:
            self._chat_sent_flash = 0.8
            self._music.play_sfx("click")
            return "chat:send"
        return None

    def _apply_slider_pos(self, which: str, x_pos: int) -> None:
        rect = self.menu_music_slider_rect if which == "music" else self.menu_sfx_slider_rect
        ratio = max(0.0, min(1.0, (x_pos - rect.x) / max(1.0, float(rect.w))))
        if which == "music":
            self._music.set_music_volume(round(ratio, 2))
        else:
            self._music.set_sfx_volume(round(ratio, 2))

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        if self.mute_rect.collidepoint(pos):
            self._music.toggle_mute()
            return "toggle_mute"

        if self._show_menu:
            if self._test_mode:
                for a_rect, age_lvl in self.menu_test_age_buttons:
                    if a_rect.collidepoint(pos):
                        self._selected_test_age = age_lvl
                        self._music.play_sfx("click")
                        return f"menu:test_age:{age_lvl}"
                if self.menu_test_start_btn_rect.collidepoint(pos):
                    self._selected_mode = "solo"
                    self._show_menu = False
                    self._agent.emit_game_paused(False)
                    self._agent.emit_action_request("age", f"age_{self._selected_test_age}")
                    self._music.play_sfx("buy")
                    return f"menu:start_test:age_{self._selected_test_age}"
            else:
                for d_rect, diff in self.menu_difficulty_buttons:
                    if d_rect.collidepoint(pos):
                        self._selected_difficulty = diff
                        self._music.play_sfx("click")
                        return f"menu:difficulty:{diff}"
                if self.menu_solo_btn_rect.collidepoint(pos):
                    self._selected_mode = "solo"
                    self._show_menu = False
                    self._agent.emit_game_paused(False)
                    self._music.play_sfx("buy")
                    return f"menu:start_solo:{self._selected_difficulty}"
                for r_rect, role in self.menu_lan_role_buttons:
                    if r_rect.collidepoint(pos):
                        self._lan_role = role
                        self._selected_mode = "lan"
                        self._music.play_sfx("click")
                        return f"menu:lan_role:{role}"
                if self.menu_lan_btn_rect.collidepoint(pos):
                    self._selected_mode = "lan"
                    self._show_menu = False
                    self._agent.emit_game_paused(False)
                    self._music.play_sfx("buy")
                    return "menu:start_lan"
            if self.menu_music_toggle_rect.collidepoint(pos):
                self._music.toggle_music()
                self._music.play_sfx("click")
                return "menu:audio:music_toggle"
            if self.menu_sfx_toggle_rect.collidepoint(pos):
                self._music.toggle_sfx()
                self._music.play_sfx("click")
                return "menu:audio:sfx_toggle"
            if self.menu_music_vol_down_rect.collidepoint(pos):
                self._music.set_music_volume(round(self._music.music_volume - 0.1, 2))
                self._music.play_sfx("click")
                return "menu:audio:music_vol_down"
            if self.menu_music_vol_up_rect.collidepoint(pos):
                self._music.set_music_volume(round(self._music.music_volume + 0.1, 2))
                self._music.play_sfx("click")
                return "menu:audio:music_vol_up"
            if self.menu_sfx_vol_down_rect.collidepoint(pos):
                self._music.set_sfx_volume(round(self._music.sfx_volume - 0.1, 2))
                self._music.play_sfx("click")
                return "menu:audio:sfx_vol_down"
            if self.menu_sfx_vol_up_rect.collidepoint(pos):
                self._music.set_sfx_volume(round(self._music.sfx_volume + 0.1, 2))
                self._music.play_sfx("click")
                return "menu:audio:sfx_vol_up"
            if self.menu_music_slider_rect.inflate(0, 16).collidepoint(pos):
                self._dragging_slider = "music"
                self._apply_slider_pos("music", pos[0])
                self._music.play_sfx("click")
                return "menu:audio:music_slider"
            if self.menu_sfx_slider_rect.inflate(0, 16).collidepoint(pos):
                self._dragging_slider = "sfx"
                self._apply_slider_pos("sfx", pos[0])
                self._music.play_sfx("click")
                return "menu:audio:sfx_slider"
            return None

        if self.chat_input_rect.collidepoint(pos):
            self._chat_focused = True
            return "chat:focus"

        if self.chat_send_rect.collidepoint(pos):
            return self._submit_chat_input()

        for q_rect, q_msg in self.quick_chat_buttons:
            if q_rect.collidepoint(pos):
                self._chat_focused = False
                self._agent.emit_chat_message(q_msg)
                self._chat_sent_flash = 0.8
                self._music.play_sfx("click")
                return f"chat:quick:{q_msg}"

        self._chat_focused = False

        state = self._agent.get_resources_state()
        self._sync_age_selection(state)
        summary = self._agent.get_match_summary()

        if summary["is_finished"] and self.play_again_rect.collidepoint(pos):
            self._agent.emit_reset_game()
            self._seen_reset_gen = self._agent.reset_generation
            self._reset_ui_state()
            self._music.play_sfx("click")
            return "reset_game"

        if self.menu_btn_rect.collidepoint(pos):
            self._show_menu = True
            self._agent.emit_game_paused(True)
            self._music.play_sfx("click")
            return "open_menu"

        if self.chest_rect.collidepoint(pos):
            self._agent.emit_click_farm()
            self._trigger_click_feedback(pos)
            self._music.play_sfx("click")
            return "click_farm"

        if self.reset_rect.collidepoint(pos):
            self._agent.emit_reset_game()
            self._seen_reset_gen = self._agent.reset_generation
            self._reset_ui_state()
            self._music.play_sfx("click")
            return "reset_game"

        if self.age_upgrade_rect.collidepoint(pos):
            res = self._agent.emit_upgrade_age()
            self._sync_age_selection(self._agent.get_resources_state())
            return f"age:{res['item_id']}" if res else "age:max"

        if self.spell_rect.collidepoint(pos):
            charge = float(state.get("spell_charge", 0.0))
            res = self._agent.emit_cast_spell()
            if res and charge >= 1.0 - 1e-6:
                self._music.play_sfx(self._spell_sfx_name(str(res.get("item_id", ""))))
            return f"spell:{res['item_id']}" if res else None

        for tab_rect, age_lvl in self.troop_age_tabs:
            if tab_rect.collidepoint(pos):
                if self.select_troop_age(age_lvl):
                    self._music.play_sfx("click")
                    return f"tab_age:{age_lvl}"
                return None

        unit_cnt, unit_max = self._agent.get_army_status()
        army_full = unit_cnt >= unit_max
        for rect, category, item_id in self.troop_buttons:
            if rect.collidepoint(pos):
                if army_full:
                    return None
                self._agent.emit_action_request(category, item_id)
                self._music.play_sfx("buy")
                return f"{category}:{item_id}"

        if self.tab_shop_rect.collidepoint(pos):
            self._right_tab = "shop"
            self._music.play_sfx("click")
            return "tab:shop"

        if self.tab_tree_rect.collidepoint(pos):
            tree_age_req = int(self._agent.troop_upgrades_config.get("age_required", 5))
            if int(state.get("age", 1)) >= tree_age_req:
                self._right_tab = "tree"
                self._music.play_sfx("click")
                return "tab:tree"
            return None

        if self._right_tab == "tree":
            for t_rect, unit_id in self.troop_tree_buttons:
                if t_rect.collidepoint(pos):
                    self._agent.emit_upgrade_troop(unit_id)
                    self._music.play_sfx("buy")
                    return f"troop_upgrade:{unit_id}"
        else:
            for rect, category, item_id in self.shop_buttons:
                if rect.collidepoint(pos):
                    self._agent.emit_action_request(category, item_id)
                    self._music.play_sfx("buy")
                    return f"{category}:{item_id}"

            turrets = list(state.get("turrets", [""]))
            for s_rect, slot_idx in self.turret_slot_buttons:
                if s_rect.collidepoint(pos) and slot_idx < len(turrets):
                    if turrets[slot_idx]:
                        self._agent.emit_sell_turret(slot_idx)
                        self._music.play_sfx("buy")
                        return f"turret:sell:{slot_idx}"
                    self._selected_turret_slot = slot_idx
                    self._music.play_sfx("click")
                    return f"turret:select:{slot_idx}"

            for b_rect, turret_id in self.turret_buy_buttons:
                if b_rect.collidepoint(pos):
                    target_slot = self._selected_turret_slot
                    if target_slot is not None and (
                        target_slot >= len(turrets) or bool(turrets[target_slot])
                    ):
                        target_slot = None
                    self._agent.emit_buy_turret(turret_id, slot=target_slot)
                    self._selected_turret_slot = None
                    self._music.play_sfx("buy")
                    return f"turret:{turret_id}"

        return None

    def process_events(self) -> None:
        troop_hotkeys = (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self._dragging_slider = None
            elif event.type == pygame.MOUSEMOTION and self._show_menu and self._dragging_slider:
                self._apply_slider_pos(self._dragging_slider, event.pos[0])
            elif event.type == pygame.KEYDOWN:
                if not self._show_menu and self._chat_focused:
                    if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                        self._submit_chat_input()
                    elif event.key == pygame.K_ESCAPE:
                        self._chat_focused = False
                    elif event.key == pygame.K_BACKSPACE:
                        self._chat_text = self._chat_text[:-1]
                    elif event.unicode and len(event.unicode) == 1 and event.unicode.isprintable():
                        if len(self._chat_text) < 80:
                            self._chat_text += event.unicode
                    continue

                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_m:
                    self._music.toggle_mute()
                elif self._show_menu:
                    if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        self._show_menu = False
                        self._agent.emit_game_paused(False)
                        self._music.play_sfx("buy")
                elif event.key == pygame.K_t:
                    self._chat_focused = True
                elif event.key == pygame.K_SPACE:
                    self._agent.emit_click_farm()
                    self._trigger_click_feedback(self.chest_rect.center)
                    self._music.play_sfx("click")
                elif event.key == pygame.K_s:
                    charge = float(self._agent.get_resources_state().get("spell_charge", 0.0))
                    res = self._agent.emit_cast_spell()
                    if res and charge >= 1.0 - 1e-6:
                        self._music.play_sfx(self._spell_sfx_name(str(res.get("item_id", ""))))
                elif event.key == pygame.K_u:
                    self._agent.emit_upgrade_age()
                elif (
                    event.key == pygame.K_r
                    and self._agent.get_match_summary()["is_finished"]
                ):
                    self._agent.emit_reset_game()
                    self._seen_reset_gen = self._agent.reset_generation
                    self._reset_ui_state()
                    self._music.play_sfx("click")
                elif event.key in troop_hotkeys:
                    unit_cnt, unit_max = self._agent.get_army_status()
                    if unit_cnt < unit_max:
                        idx = troop_hotkeys.index(event.key)
                        if idx < len(self.troop_buttons):
                            _, category, item_id = self.troop_buttons[idx]
                            self._agent.emit_action_request(category, item_id)
                            self._music.play_sfx("buy")
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._last_click_pos = event.pos
                self.handle_click(event.pos)

    @staticmethod
    def _spell_sfx_name(spell_id: str) -> str:
        mapping = {
            "eruption_volcan": "spell_meteor",
            "potion_magique": "spell_heal",
            "foudre_gandalf": "spell_lightning",
            "frappe_thor": "spell_lightning",
            "etoile_mort": "spell_meteor",
        }
        return mapping.get(spell_id, "spell")

    def _poll_audio_events(self, state: dict[str, Any], world: dict[str, Any]) -> None:
        current_age = int(state.get("age", 1))
        if current_age > self._prev_age_sfx:
            self._music.play_sfx("age_up")
        self._prev_age_sfx = current_age

        if not world:
            return

        pid = self._agent.player_id
        pkey = f"p{pid}"
        enemy_id = 2 if pid == 1 else 1
        bases = world.get("bases", {})
        own_base = bases.get(pkey, {}) if isinstance(bases, dict) else {}
        own_base_hp = int(own_base.get("hp", 0)) if isinstance(own_base, dict) else 0

        units = [u for u in world.get("units", []) if isinstance(u, dict)]
        all_units_map = {
            str(u["id"]): (int(u.get("owner", 0)), str(u.get("type", "")))
            for u in units
            if "id" in u
        }
        own_unit_hps = {
            str(u["id"]): int(u.get("hp", 0))
            for u in units
            if int(u.get("owner", 0)) == pid and "id" in u
        }
        enemy_units_by_id = {
            str(u["id"]): str(u.get("type", ""))
            for u in units
            if int(u.get("owner", 0)) == enemy_id and "id" in u
        }
        enemy_unit_ids = set(enemy_units_by_id.keys())
        enemy_spells_by_key = {
            f"{sp.get('owner')}:{sp.get('id')}": str(sp.get("id", ""))
            for sp in world.get("active_spells", [])
            if isinstance(sp, dict) and int(sp.get("owner", 0)) == enemy_id
        }
        enemy_spell_keys = set(enemy_spells_by_key.keys())
        attacks_by_id = {
            str(a["id"]): a
            for a in world.get("attacks", [])
            if isinstance(a, dict) and "id" in a
        }
        attack_ids = set(attacks_by_id.keys())
        status = str(world.get("match_status", "waiting"))

        if not self._world_sfx_initialized:
            self._world_sfx_initialized = True
            self._prev_own_base_hp = own_base_hp
            self._prev_own_unit_hps = own_unit_hps
            self._prev_all_units = all_units_map
            self._prev_enemy_unit_ids = enemy_unit_ids
            self._prev_enemy_spell_keys = enemy_spell_keys
            self._prev_attack_ids = attack_ids
            self._prev_match_status_sfx = status
            return

        # 1. Dégâts subis par notre HDV ou nos unités
        took_damage = False
        if self._prev_own_base_hp is not None and own_base_hp < self._prev_own_base_hp:
            took_damage = True
        else:
            for uid, prev_hp in self._prev_own_unit_hps.items():
                if uid in own_unit_hps and own_unit_hps[uid] < prev_hp:
                    took_damage = True
                    break
        if took_damage:
            self._music.play_sfx("damage_taken")

        # 2. Attaques différenciées (tourelles, distance, T-Rex, énergie/magie, mêlée)
        for aid in sorted(attack_ids - self._prev_attack_ids):
            atk = attacks_by_id[aid]
            atk_type = str(atk.get("type", "melee"))
            style = str(atk.get("style", ""))
            if atk_type in ("turret_canon", "turret_mortier") or style in ("menhir", "mortar_shell"):
                self._music.play_sfx("attack_cannon", cooldown_sec=0.35)
            elif atk_type == "turret_enfer" or style in ("inferno_beam", "electric"):
                self._music.play_sfx("attack_inferno", cooldown_sec=0.75)
            elif atk_type == "turret_archer" or style == "arrow":
                self._music.play_sfx("attack_arrow", cooldown_sec=0.22)
            elif str(atk.get("source_uid", "")).startswith("trex"):
                self._music.play_sfx("attack_dragon", cooldown_sec=2.5)
            elif style in ("fireball", "arcane", "venom", "potion", "repulsor", "laser"):
                self._music.play_sfx("attack_magic", cooldown_sec=0.30)
            else:
                self._music.play_sfx("attack", cooldown_sec=0.22)

        # 3. Morts d'unités sur le champ de bataille
        if status == "running":
            for dead_uid in sorted(self._prev_all_units.keys() - all_units_map.keys()):
                _dead_owner, dead_type = self._prev_all_units[dead_uid]
                if dead_type in ("trex", "troll", "hulk", "at_st"):
                    self._music.play_sfx("unit_death", cooldown_sec=0.30)
                else:
                    self._music.play_sfx("unit_death", cooldown_sec=0.30)

        # 4. Déploiement ennemi (nouvelle unité ou nouveau sort adverse)
        new_enemy_ids = enemy_unit_ids - self._prev_enemy_unit_ids
        new_enemy_spells = enemy_spell_keys - self._prev_enemy_spell_keys
        if new_enemy_ids or new_enemy_spells:
            self._music.play_sfx("enemy_deploy")
            for eid in sorted(new_enemy_ids):
                utype = enemy_units_by_id.get(eid, "")
                if utype in ("trex", "troll", "hulk", "at_st"):
                    self._music.play_sfx("enemy_deploy_heavy", cooldown_sec=2.5)
                elif utype in ("velociraptor", "asterix", "captain_america", "jedi"):
                    self._music.play_sfx("enemy_deploy_cavalry", cooldown_sec=1.2)
            for skey in sorted(new_enemy_spells):
                sp_id = enemy_spells_by_key.get(skey, "")
                if sp_id:
                    self._music.play_sfx(self._spell_sfx_name(sp_id))

        # 5. Fin de partie (victoire / défaite)
        if status in ("p1_win", "p2_win") and self._prev_match_status_sfx != status:
            winner = 1 if status == "p1_win" else 2
            self._music.play_sfx("victory" if winner == pid else "defeat")

        self._prev_own_base_hp = own_base_hp
        self._prev_own_unit_hps = own_unit_hps
        self._prev_all_units = all_units_map
        self._prev_enemy_unit_ids = enemy_unit_ids
        self._prev_enemy_spell_keys = enemy_spell_keys
        self._prev_attack_ids = attack_ids
        self._prev_match_status_sfx = status

    def update(self, dt: float) -> None:
        self._anim_time += dt
        if self._chat_sent_flash > 0.0:
            self._chat_sent_flash = max(0.0, self._chat_sent_flash - dt)
        state = self._agent.get_resources_state()
        world = self._agent.get_world_state()
        self._sync_age_selection(state)
        self._poll_audio_events(state, world)

        if self._chest_pulse > 0.0:
            self._chest_pulse = max(0.0, self._chest_pulse - dt * 5.0)

        alive: list[FloatingText] = []
        for p in self._particles:
            p.y += p.vy * dt
            p.ttl -= dt
            if p.ttl > 0.0:
                alive.append(p)
        self._particles = alive

    def _get_gradient_box(
        self,
        w: int,
        h: int,
        top_col: tuple[int, int, int],
        bot_col: tuple[int, int, int],
        radius: int,
    ) -> pygame.Surface:
        w_i = max(2, int(w))
        h_i = max(2, int(h))
        r_i = max(0, min(int(radius), min(w_i, h_i) // 2))
        ck = (w_i, h_i, top_col, bot_col, r_i)
        cached = self._grad_cache.get(ck)
        if cached is not None:
            return cached
        if len(self._grad_cache) > 256:
            self._grad_cache.clear()

        grad = pygame.Surface((w_i, h_i), pygame.SRCALPHA)
        t_vals = np.linspace(0.0, 1.0, h_i, dtype=np.float32)[:, None]
        col_top = np.array(top_col, dtype=np.float32)
        col_bot = np.array(bot_col, dtype=np.float32)
        rows = np.clip(col_top * (1.0 - t_vals) + col_bot * t_vals, 0.0, 255.0).astype(np.uint8)
        rgb_strip = np.broadcast_to(rows[None, :, :], (w_i, h_i, 3)).copy()
        pygame.surfarray.blit_array(grad, rgb_strip)

        if r_i > 0:
            mask = pygame.Surface((w_i, h_i), pygame.SRCALPHA)
            mask.fill((0, 0, 0, 0))
            pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w_i, h_i), border_radius=r_i)
            grad.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

        self._grad_cache[ck] = grad
        return grad

    def _draw_ornate_panel(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        top_col: tuple[int, int, int] = PANEL,
        bot_col: tuple[int, int, int] = PANEL_BOT,
        border_col: tuple[int, int, int] = BORDER,
        radius: int = 10,
        border_width: int = 1,
        glow_col: tuple[int, int, int] | None = None,
        rivets: bool = False,
    ) -> None:
        if rect.w <= 2 or rect.h <= 2:
            return
        if glow_col is not None:
            glow_s = pygame.Surface((rect.w + 12, rect.h + 12), pygame.SRCALPHA)
            pygame.draw.rect(
                glow_s,
                (*glow_col, 52),
                (0, 0, rect.w + 12, rect.h + 12),
                border_radius=radius + 5,
            )
            pygame.draw.rect(
                glow_s,
                (*glow_col, 110),
                (3, 3, rect.w + 6, rect.h + 6),
                border_radius=radius + 3,
            )
            surface.blit(glow_s, (rect.x - 6, rect.y - 6))

        shadow = rect.move(0, 3)
        pygame.draw.rect(surface, (7, 10, 16), shadow, border_radius=radius)
        grad = self._get_gradient_box(rect.w, rect.h, top_col, bot_col, radius)
        surface.blit(grad, rect.topleft)

        # Reflet métallique subtil sur le bord supérieur
        if rect.w > 16:
            hi_col = (
                min(255, border_col[0] + 45),
                min(255, border_col[1] + 45),
                min(255, border_col[2] + 45),
            )
            pygame.draw.line(
                surface, hi_col, (rect.x + max(6, radius), rect.y + 1), (rect.right - max(6, radius), rect.y + 1), 1
            )

        pygame.draw.rect(surface, border_col, rect, width=border_width, border_radius=radius)
        if rivets and rect.w > 28 and rect.h > 28:
            for rx, ry in (
                (rect.x + 7, rect.y + 7),
                (rect.right - 8, rect.y + 7),
                (rect.x + 7, rect.bottom - 8),
                (rect.right - 8, rect.bottom - 8),
            ):
                pygame.draw.circle(surface, GOLD, (rx, ry), 2)

    def _draw_metallic_button(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        top_col: tuple[int, int, int],
        bot_col: tuple[int, int, int],
        border_col: tuple[int, int, int],
        label: str,
        font: pygame.font.Font,
        text_col: tuple[int, int, int] = TEXT,
        hovered: bool = False,
        radius: int = 7,
        border_width: int = 1,
    ) -> None:
        t_c = tuple(min(255, c + 18) for c in top_col) if hovered else top_col
        b_c = tuple(min(255, c + 14) for c in bot_col) if hovered else bot_col
        self._draw_ornate_panel(surface, rect, t_c, b_c, border_col, radius=radius, border_width=border_width)
        txt_s = font.render(label, True, text_col)
        surface.blit(txt_s, txt_s.get_rect(center=rect.center))

    def _draw_coin_icon(self, cx: int, cy: int, r: int = 12) -> None:
        pygame.draw.circle(self.screen, GOLD_DARK, (cx, cy + 2), r)
        pygame.draw.circle(self.screen, GOLD, (cx, cy), r)
        pygame.draw.circle(self.screen, (255, 236, 156), (cx - 2, cy - 2), max(2, r - 4))
        pygame.draw.circle(self.screen, GOLD, (cx, cy), max(2, r - 5))
        pygame.draw.circle(self.screen, (112, 76, 18), (cx, cy), r, width=1)

    def _draw_hourglass_icon(self, cx: int, cy: int) -> None:
        pygame.draw.polygon(self.screen, (186, 210, 230), [(cx - 7, cy - 9), (cx + 7, cy - 9), (cx, cy)])
        pygame.draw.polygon(self.screen, GOLD, [(cx - 6, cy + 9), (cx + 6, cy + 9), (cx, cy)])
        pygame.draw.rect(self.screen, WOOD_LIGHT, (cx - 9, cy - 11, 18, 3), border_radius=1)
        pygame.draw.rect(self.screen, WOOD_LIGHT, (cx - 9, cy + 9, 18, 3), border_radius=1)

    def _draw_cursor_icon(self, cx: int, cy: int) -> None:
        pts = [(cx - 5, cy - 9), (cx + 7, cy + 1), (cx + 2, cy + 2), (cx + 5, cy + 8), (cx + 1, cy + 9), (cx - 2, cy + 3), (cx - 6, cy + 6)]
        pygame.draw.polygon(self.screen, (242, 246, 255), pts)
        pygame.draw.polygon(self.screen, (40, 48, 64), pts, width=1)
        pygame.draw.circle(self.screen, GOLD, (cx - 6, cy - 8), 3)

    def _draw_xp_star_icon(self, cx: int, cy: int) -> None:
        pts: list[tuple[float, float]] = []
        for i in range(12):
            ang = i * (math.pi / 6.0) - math.pi * 0.5
            rad = 12.0 if i % 2 == 0 else 6.0
            pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        pygame.draw.polygon(self.screen, (42, 134, 224), pts)
        pygame.draw.polygon(self.screen, (150, 222, 255), pts, width=1)
        pygame.draw.circle(self.screen, (214, 244, 255), (cx, cy), 4)

    def _draw_padlock_icon(self, x: int, y: int, col: tuple[int, int, int] = (176, 152, 124)) -> None:
        pygame.draw.arc(self.screen, col, pygame.Rect(x + 2, y, 8, 8), 0.0, math.pi, 2)
        pygame.draw.rect(self.screen, col, pygame.Rect(x + 1, y + 4, 10, 8), border_radius=2)

    @staticmethod
    def _draw_panel(
        surface: pygame.Surface,
        rect: pygame.Rect,
        bg: tuple[int, int, int] = PANEL,
        border: tuple[int, int, int] = BORDER,
        radius: int = 12,
        border_width: int = 1,
    ) -> None:
        shadow = rect.move(0, 3)
        pygame.draw.rect(surface, (8, 11, 18), shadow, border_radius=radius)
        pygame.draw.rect(surface, bg, rect, border_radius=radius)
        pygame.draw.rect(surface, border, rect, width=border_width, border_radius=radius)

    def _draw_speaker_icon(self, cx: int, cy: int, muted: bool, color: tuple[int, int, int]) -> None:
        pts = [(cx - 7, cy - 3), (cx - 3, cy - 3), (cx + 2, cy - 7), (cx + 2, cy + 7), (cx - 3, cy + 3), (cx - 7, cy + 3)]
        pygame.draw.polygon(self.screen, color, pts)
        if muted:
            pygame.draw.line(self.screen, RED_ERR, (cx + 4, cy - 5), (cx + 10, cy + 5), 2)
            pygame.draw.line(self.screen, RED_ERR, (cx + 4, cy + 5), (cx + 10, cy - 5), 2)
        else:
            pygame.draw.arc(self.screen, color, pygame.Rect(cx + 1, cy - 5, 7, 10), -0.9, 0.9, 2)
            pygame.draw.arc(self.screen, color, pygame.Rect(cx + 3, cy - 8, 10, 16), -0.9, 0.9, 2)

    def _draw_header(self, state: dict[str, Any]) -> None:
        header_rect = pygame.Rect(16, 10, WIDTH - 32, 64)
        self._draw_ornate_panel(
            self.screen, header_rect, PANEL, PANEL_BOT, BORDER_BRIGHT, radius=12, border_width=1, rivets=True
        )

        age_num = int(state.get("age", 1))
        age_name = self._agent.get_age_name(age_num)
        team_col = P1_BLUE if self._agent.player_id == 1 else P2_RED

        # Blason JOUEUR pointu à droite (fidèle à la maquette)
        crest_pts = [(24, 16), (212, 16), (228, 42), (212, 68), (24, 68)]
        pygame.draw.polygon(self.screen, (26, 39, 56), crest_pts)
        pygame.draw.polygon(self.screen, BORDER_BRIGHT, crest_pts, width=2)
        pygame.draw.rect(self.screen, team_col, pygame.Rect(27, 20, 4, 44), border_radius=2)
        p_surf = self._font_heading.render(
            f"JOUEUR {self._agent.player_id}", True, GOLD
        )
        age_surf = self._font_small.render(
            f"Âge {age_num} — {age_name}", True, TEXT
        )
        self.screen.blit(p_surf, (38, 21))
        self.screen.blit(age_surf, (38, 44))

        gold_val = _fmt_number(state.get("gold", 0))
        gps_val = _fmt_number(state.get("gold_per_sec", 0.0))
        xp_val = _fmt_number(state.get("xp", 0))
        gpc_val = _fmt_number(state.get("gold_per_click", 1))

        stat_boxes = [
            ("OR", f"{gold_val}", GOLD, 238, 138, "coin"),
            ("OR / SEC", f"+{gps_val}/s", GREEN_OK, 384, 148, "hourglass"),
            ("OR / CLIC", f"+{gpc_val}", GOLD, 540, 134, "cursor"),
            ("XP", f"{xp_val}", BLUE_XP, 682, 134, "xp"),
        ]
        for label, value_str, color, x_pos, bw, kind in stat_boxes:
            box_r = pygame.Rect(x_pos, 17, bw, 50)
            self._draw_ornate_panel(self.screen, box_r, (20, 29, 42), (14, 20, 30), BORDER, radius=8)
            icx, icy = box_r.x + 20, box_r.centery
            if kind == "coin":
                self._draw_coin_icon(icx, icy, 12)
            elif kind == "hourglass":
                self._draw_hourglass_icon(icx, icy)
            elif kind == "cursor":
                self._draw_cursor_icon(icx, icy)
            else:
                self._draw_xp_star_icon(icx, icy)
            lbl_s = self._font_tiny.render(label, True, MUTED)
            val_s = self._font_big_stat.render(value_str, True, color)
            self.screen.blit(lbl_s, (box_r.x + 38, box_r.y + 5))
            self.screen.blit(val_s, (box_r.x + 38, box_r.y + 20))

        # Pill Mode + Statut Économie / Hôte LAN
        eco_ok = self._agent.economy_connected
        if self._selected_mode == "lan" and self._agent.player_id == 2:
            connected = eco_ok and self._agent.engine_connected
            conn_txt = "LAN OK" if connected else ("Hôte ?" if eco_ok else "Attente")
        else:
            connected = eco_ok
            conn_txt = "Éco OK" if connected else "Attente"
        dot_color = GREEN_OK if connected else AMBER_WAIT
        diff_fr = {"easy": "Facile", "medium": "Moyen", "hard": "Difficile"}.get(
            self._selected_difficulty, "Moyen"
        )
        if self._selected_mode == "solo":
            mode_lbl = f"1J ({diff_fr})"
        else:
            mode_lbl = "LAN Host" if self._lan_role == "host" else "LAN Join"
        pill = pygame.Rect(826, 21, 130, 38)
        self._draw_ornate_panel(self.screen, pill, (24, 33, 46), (17, 23, 34), BORDER, radius=8)
        pygame.draw.circle(self.screen, dot_color, (839, 32), 4)
        conn_s = self._font_tiny.render(conn_txt, True, MUTED)
        mode_s = self._font_small.render(mode_lbl, True, GOLD)
        self.screen.blit(conn_s, (848, 24))
        self.screen.blit(mode_s, (836, 40))

        mouse_pos = pygame.mouse.get_pos()

        # Bouton Mute [M] (bronze chaud)
        muted = self._music.muted
        hover_mute = self.mute_rect.collidepoint(mouse_pos)
        self._draw_ornate_panel(
            self.screen,
            self.mute_rect,
            (92, 64, 36) if not muted else (66, 36, 36),
            (58, 40, 24) if not muted else (42, 24, 24),
            RED_ERR if muted else BORDER_BRIGHT,
            radius=8,
            border_width=1,
            glow_col=None if not hover_mute else GOLD,
        )
        self._draw_speaker_icon(
            self.mute_rect.x + 17, self.mute_rect.centery, muted, GOLD if not muted else MUTED
        )
        mute_txt = self._font_small.render("[M] " + ("Muet" if muted else "Son"), True, TEXT)
        self.screen.blit(mute_txt, (self.mute_rect.x + 33, self.mute_rect.y + 11))

        # Bouton Menu (bronze ardoise)
        hover_menu = self.menu_btn_rect.collidepoint(mouse_pos)
        self._draw_metallic_button(
            self.screen,
            self.menu_btn_rect,
            (84, 62, 42),
            (54, 40, 28),
            BORDER_BRIGHT,
            "Menu",
            self._font_body_bold,
            TEXT,
            hovered=hover_menu,
            radius=8,
        )

        # Bouton Reset (rouge forgé)
        hover_reset = self.reset_rect.collidepoint(mouse_pos)
        self._draw_metallic_button(
            self.screen,
            self.reset_rect,
            (164, 52, 52),
            (112, 32, 32),
            RED_ERR,
            "Reset",
            self._font_body_bold,
            TEXT,
            hovered=hover_reset,
            radius=8,
        )

    def _draw_minimap_banner(self, world: dict[str, Any]) -> None:
        rect = self.minimap_rect
        self._draw_ornate_panel(
            self.screen, rect, (20, 28, 41), (14, 20, 30), BORDER_BRIGHT, radius=11, border_width=1
        )

        bases = world.get("bases", {})
        p1 = bases.get("p1", {"hp": 1000, "max_hp": 1000, "age": 1, "turrets": []})
        p2 = bases.get("p2", {"hp": 1000, "max_hp": 1000, "age": 1, "turrets": []})
        status = str(world.get("match_status", "waiting"))
        elapsed = int(world.get("elapsed_sec", 0))
        units = world.get("units", [])
        active_spells = world.get("active_spells", [])

        mins, secs = elapsed // 60, elapsed % 60
        if not world:
            status_txt = "MINI-MAP FRONT 1D — En attente de GameEngineAgent..."
            status_col = GOLD
        elif status == "waiting":
            status_txt = "MINI-MAP FRONT 1D — En attente du premier déploiement"
            status_col = TEXT
        elif status == "p1_win":
            status_txt = f"VICTOIRE JOUEUR 1 ({mins:02d}:{secs:02d})"
            status_col = GREEN_OK
        elif status == "p2_win":
            status_txt = f"VICTOIRE JOUEUR 2 ({mins:02d}:{secs:02d})"
            status_col = RED_ERR
        else:
            spell_note = f" | Sort actif : {active_spells[0]['name']}" if active_spells else ""
            status_txt = (
                f"FRONT 1D — EN COURS {mins:02d}:{secs:02d} | "
                f"Unités : {len(units)}{spell_note}"
            )
            status_col = GOLD

        # Cartouche bronze centré en haut du bandeau Mini-Map
        st_surf = self._font_small.render(status_txt, True, status_col)
        plaque_w = max(280, st_surf.get_width() + 36)
        plaque_r = pygame.Rect(rect.centerx - plaque_w // 2, rect.y + 3, plaque_w, 22)
        self._draw_ornate_panel(self.screen, plaque_r, (68, 52, 34), (42, 32, 22), BORDER_BRIGHT, radius=6)
        self.screen.blit(st_surf, st_surf.get_rect(center=plaque_r.center))

        bar_w = 196
        bar_h = 13
        p1_hp = max(0, int(p1.get("hp", 1000)))
        p1_max = max(1, int(p1.get("max_hp", 1000)))
        p2_hp = max(0, int(p2.get("hp", 1000)))
        p2_max = max(1, int(p2.get("max_hp", 1000)))

        p1_tag = "J1 (VOUS)" if self._agent.player_id == 1 else "J1"
        p2_tag = "J2 (VOUS)" if self._agent.player_id == 2 else "J2"

        p1_lbl = self._font_small.render(
            f"{p1_tag} Â{p1.get('age', 1)} — {p1_hp}/{p1_max}", True, P1_BLUE
        )
        self.screen.blit(p1_lbl, (rect.x + 16, rect.y + 24))
        p1_bg = pygame.Rect(rect.x + 16, rect.y + 44, bar_w, bar_h)
        pygame.draw.rect(self.screen, (14, 18, 28), p1_bg, border_radius=5)
        pygame.draw.rect(self.screen, BORDER, p1_bg, width=1, border_radius=5)
        p1_fill_w = max(0, int(round((bar_w - 2) * min(1.0, p1_hp / p1_max))))
        if p1_fill_w > 0:
            pygame.draw.rect(
                self.screen, P1_BLUE, (p1_bg.x + 1, p1_bg.y + 1, p1_fill_w, bar_h - 2), border_radius=4
            )
            pygame.draw.line(
                self.screen, (148, 212, 255), (p1_bg.x + 3, p1_bg.y + 3), (p1_bg.x + max(3, p1_fill_w - 2), p1_bg.y + 3), 2
            )

        p2_lbl = self._font_small.render(
            f"{p2_tag} Â{p2.get('age', 1)} — {p2_hp}/{p2_max}", True, P2_RED
        )
        self.screen.blit(p2_lbl, (rect.right - p2_lbl.get_width() - 16, rect.y + 24))
        p2_bg = pygame.Rect(rect.right - bar_w - 16, rect.y + 44, bar_w, bar_h)
        pygame.draw.rect(self.screen, (14, 18, 28), p2_bg, border_radius=5)
        pygame.draw.rect(self.screen, BORDER, p2_bg, width=1, border_radius=5)
        p2_fill_w = max(0, int(round((bar_w - 2) * min(1.0, p2_hp / p2_max))))
        if p2_fill_w > 0:
            pygame.draw.rect(
                self.screen, P2_RED, (p2_bg.x + 1, p2_bg.y + 1, p2_fill_w, bar_h - 2), border_radius=4
            )
            pygame.draw.line(
                self.screen, (255, 148, 146), (p2_bg.x + 3, p2_bg.y + 3), (p2_bg.x + max(3, p2_fill_w - 2), p2_bg.y + 3), 2
            )

        track_left = p1_bg.right + 28
        track_right = p2_bg.left - 28
        track_w = max(60, track_right - track_left)
        track_y = rect.y + 50
        track_col = PURPLE_SPELL if active_spells else (74, 84, 106)
        track_rect = pygame.Rect(track_left, track_y - 3, track_w, 6)
        pygame.draw.rect(self.screen, (14, 18, 26), track_rect.inflate(4, 4), border_radius=4)
        pygame.draw.rect(self.screen, track_col, track_rect, border_radius=3)

        pygame.draw.circle(self.screen, P1_BLUE, (track_left, track_y), 5)
        pygame.draw.circle(self.screen, GOLD, (track_left, track_y), 5, width=1)
        pygame.draw.circle(self.screen, P2_RED, (track_right, track_y), 5)
        pygame.draw.circle(self.screen, GOLD, (track_right, track_y), 5, width=1)

        for idx, _ in enumerate(p1.get("turrets", [])):
            pygame.draw.rect(
                self.screen, GOLD, pygame.Rect(track_left - 12, track_y - 16 + idx * 6, 6, 4)
            )
        for idx, _ in enumerate(p2.get("turrets", [])):
            pygame.draw.rect(
                self.screen, GOLD, pygame.Rect(track_right + 6, track_y - 16 + idx * 6, 6, 4)
            )

        for unit in units:
            if not isinstance(unit, dict):
                continue
            x_norm = max(0.0, min(1.0, float(unit.get("x", 0.0))))
            ux = int(round(track_left + x_norm * track_w))
            owner = int(unit.get("owner", 1))
            u_type = str(unit.get("type", "velociraptor"))
            u_state = str(unit.get("state", "moving"))
            cfg = self._agent.get_unit_config(u_type) or {}
            is_air = bool(unit.get("is_air", cfg.get("is_air", False)))
            fill_col = _hex_to_rgb(str(cfg.get("shape_color", "#FFB300")), GOLD)
            outline_col = P1_BLUE if owner == 1 else P2_RED
            uy = (track_y - 16) if is_air else (track_y - 7 if owner == 1 else track_y + 7)

            if u_state == "attacking":
                pygame.draw.circle(self.screen, GOLD, (ux, uy), 8, width=1)
            pygame.draw.circle(self.screen, fill_col, (ux, uy), 5)
            pygame.draw.circle(self.screen, outline_col, (ux, uy), 5, width=2)

    def _draw_unit_badge_icon(
        self, cx: int, cy: int, unit_id: str, swatch: tuple[int, int, int], cfg: dict[str, Any], box_size: int = 42
    ) -> None:
        """Portrait encadré or avec sprite HD réel de l'unité (repli géométrique si absent)."""
        half = box_size // 2
        frame = pygame.Rect(cx - half, cy - half, box_size, box_size)
        self._draw_ornate_panel(self.screen, frame, (34, 46, 64), (20, 28, 40), BORDER_BRIGHT, radius=7)
        pid = self._agent.player_id
        spr_lim = max(24, box_size - 4)
        spr = self._get_scaled_sprite(f"unit_{unit_id}_p{pid}", spr_lim, max_w=spr_lim)
        if spr is not None:
            self.screen.blit(spr, spr.get_rect(center=(cx, cy)))
            return
        if unit_id in ("trex", "obelix", "troll", "hulk", "at_st", "velociraptor", "asterix", "aragorn", "captain_america", "jedi"):
            size = 16 if unit_id in ("trex", "obelix", "troll", "hulk", "at_st") else 13
            r = pygame.Rect(cx - size // 2, cy - size // 2, size, size)
            pygame.draw.rect(self.screen, swatch, r, border_radius=3)
            pygame.draw.rect(self.screen, TEXT, r, width=1, border_radius=3)
        elif cfg.get("is_air"):
            pts = [(cx, cy - 8), (cx + 9, cy + 2), (cx, cy + 6), (cx - 9, cy + 2)]
            pygame.draw.polygon(self.screen, swatch, pts)
            pygame.draw.polygon(self.screen, TEXT, pts, width=1)
        elif float(cfg.get("range", 0.0)) >= 100.0:
            pts = [(cx, cy - 9), (cx + 8, cy + 6), (cx - 8, cy + 6)]
            pygame.draw.polygon(self.screen, swatch, pts)
            pygame.draw.polygon(self.screen, TEXT, pts, width=1)
        else:
            pygame.draw.circle(self.screen, swatch, (cx, cy), 8)
            pygame.draw.circle(self.screen, TEXT, (cx, cy), 8, width=1)

    def _draw_left_panel(self, state: dict[str, Any]) -> None:
        panel_rect = pygame.Rect(16, 164, 412, 664)
        self._draw_ornate_panel(
            self.screen, panel_rect, PANEL, PANEL_BOT, BORDER_BRIGHT, radius=12, border_width=1, rivets=True
        )

        title_s = self._font_heading.render("Récolte Active", True, GOLD)
        self.screen.blit(title_s, (30, 174))
        hint_s = self._font_small.render(
            "Cliquez sur le coffre (ou touche Espace)", True, MUTED
        )
        self.screen.blit(hint_s, (30, 192))

        mouse_pos = pygame.mouse.get_pos()
        hovered = self.chest_rect.collidepoint(mouse_pos)
        scale_offset = int(round(self._chest_pulse * 8))
        draw_rect = self.chest_rect.inflate(
            (6 if hovered else 0) - scale_offset,
            (6 if hovered else 0) - scale_offset,
        )

        # Halo radial chaleureux derrière le coffre
        halo_s = pygame.Surface((draw_rect.w + 76, draw_rect.h + 44), pygame.SRCALPHA)
        hw, hh = halo_s.get_size()
        for r_step, alpha in ((1.0, 22), (0.76, 36), (0.52, 54)):
            rw = int(hw * r_step)
            rh = int(hh * r_step)
            pygame.draw.ellipse(halo_s, (247, 194, 72, alpha), ((hw - rw) // 2, (hh - rh) // 2, rw, rh))
        self.screen.blit(halo_s, (draw_rect.centerx - hw // 2, draw_rect.centery - hh // 2))

        chest_spr = self._get_scaled_sprite("ui_treasure_chest", max(80, draw_rect.h + 18))
        if chest_spr is not None:
            self.screen.blit(chest_spr, chest_spr.get_rect(center=(draw_rect.centerx, draw_rect.centery - 2)))
        else:
            shadow = draw_rect.move(0, 6)
            pygame.draw.ellipse(
                self.screen,
                (11, 14, 22),
                pygame.Rect(shadow.x + 14, shadow.bottom - 18, shadow.w - 28, 22),
            )
            body_rect = pygame.Rect(
                draw_rect.x, draw_rect.y + 32, draw_rect.w, draw_rect.h - 32
            )
            lid_rect = pygame.Rect(draw_rect.x - 4, draw_rect.y + 4, draw_rect.w + 8, 38)
            pygame.draw.rect(self.screen, WOOD, body_rect, border_radius=10)
            pygame.draw.rect(self.screen, WOOD_LIGHT, lid_rect, border_radius=12)
            pygame.draw.rect(self.screen, GOLD_DARK, pygame.Rect(draw_rect.x + 24, draw_rect.y + 6, 14, draw_rect.h - 8), border_radius=4)
            pygame.draw.rect(self.screen, GOLD_DARK, pygame.Rect(draw_rect.right - 38, draw_rect.y + 6, 14, draw_rect.h - 8), border_radius=4)
            pygame.draw.rect(self.screen, GOLD, pygame.Rect(draw_rect.x - 4, draw_rect.y + 34, draw_rect.w + 8, 9), border_radius=4)
            pygame.draw.rect(self.screen, GOLD, pygame.Rect(draw_rect.centerx - 12, draw_rect.y + 28, 24, 28), border_radius=5)
            border_col = GOLD if hovered else GOLD_DARK
            pygame.draw.rect(self.screen, border_col, body_rect, width=2, border_radius=10)
            pygame.draw.rect(self.screen, border_col, lid_rect, width=2, border_radius=12)

        gpc = state.get("gold_per_click", 1)
        chest_lbl = self._font_heading.render(f"+{gpc} Or / clic", True, GOLD)
        self.screen.blit(
            chest_lbl, chest_lbl.get_rect(center=(draw_rect.centerx, self.chest_rect.bottom + 14))
        )
        clicks_s = self._font_small.render(
            f"Clics session : {self._agent.total_clicks}", True, MUTED
        )
        self.screen.blit(
            clicks_s, clicks_s.get_rect(center=(draw_rect.centerx, self.chest_rect.bottom + 33))
        )

        # Bouton Passer à l'Âge supérieur
        gold = float(state.get("gold", 0))
        xp = int(state.get("xp", 0))
        current_age = int(state.get("age", 1))
        next_age = self._agent.get_next_age_config(current_age)
        if next_age is None:
            self._draw_ornate_panel(self.screen, self.age_upgrade_rect, LOCKED, LOCKED_BOT, GOLD_DARK, radius=9)
            t1 = self._font_body_bold.render("ÂGE MAXIMUM", True, GOLD)
            t2 = self._font_small.render("Forteresse Légendaire", True, MUTED)
        else:
            req_g = int(next_age["upgrade_cost_gold"])
            req_x = int(next_age["upgrade_cost_xp"])
            can_up = gold >= req_g and xp >= req_x
            hov_age = self.age_upgrade_rect.collidepoint(mouse_pos)
            self._draw_ornate_panel(
                self.screen,
                self.age_upgrade_rect,
                CARD_HOVER if hov_age else (48, 42, 34),
                CARD_HOVER_BOT if hov_age else (30, 26, 24),
                GREEN_GLOW if can_up else BORDER_BRIGHT,
                radius=9,
                border_width=2 if can_up else 1,
                glow_col=GREEN_GLOW if can_up else None,
            )
            # Icône parchemin + flèche bleue à droite
            scr_x = self.age_upgrade_rect.right - 38
            scr_y = self.age_upgrade_rect.y + 14
            pygame.draw.rect(self.screen, (226, 200, 146), (scr_x, scr_y + 4, 22, 26), border_radius=4)
            pygame.draw.rect(self.screen, BRONZE_DARK, (scr_x, scr_y + 4, 22, 26), width=1, border_radius=4)
            pygame.draw.polygon(
                self.screen,
                P1_BLUE,
                [(scr_x + 22, scr_y + 14), (scr_x + 28, scr_y + 22), (scr_x + 24, scr_y + 22), (scr_x + 24, scr_y + 32), (scr_x + 20, scr_y + 32), (scr_x + 20, scr_y + 22), (scr_x + 16, scr_y + 22)],
            )
            t1 = self._font_body_bold.render(f"[U] Âge {next_age['level']}", True, TEXT)
            t2 = self._font_small.render(
                f"{_fmt_number(req_g)} Or | {req_x} XP",
                True,
                GREEN_OK if can_up else AMBER_WAIT,
            )
        self.screen.blit(t1, (self.age_upgrade_rect.x + 12, self.age_upgrade_rect.y + 10))
        self.screen.blit(t2, (self.age_upgrade_rect.x + 12, self.age_upgrade_rect.y + 35))

        # Bouton Sort Ultime + jauge de cooldown + sprite FX réel du sort
        spell_cfg = self._agent.get_active_spell(current_age)
        charge = max(0.0, min(1.0, float(state.get("spell_charge", 0.0))))
        ready = charge >= 1.0 - 1e-6 and spell_cfg is not None
        self._draw_ornate_panel(
            self.screen,
            self.spell_rect,
            (72, 44, 114) if ready else (42, 48, 64),
            (46, 26, 76) if ready else (26, 32, 44),
            PURPLE_SPELL if ready else BORDER_BRIGHT,
            radius=9,
            border_width=2 if ready else 1,
            glow_col=PURPLE_SPELL if ready else None,
        )
        sp_id = str(spell_cfg.get("id", "")) if spell_cfg else ""
        pid = self._agent.player_id
        sp_fx_key = {
            "eruption_volcan": "fx_meteor",
            "potion_magique": "fx_heal_aura",
            "foudre_gandalf": "fx_lightning_bolt",
            "frappe_thor": "fx_lightning_bolt",
            "etoile_mort": "fx_inferno_beam",
        }.get(sp_id)
        if sp_fx_key:
            fx_spr = self._get_scaled_sprite(sp_fx_key, 20, max_w=36)
            if fx_spr is not None:
                self.screen.blit(fx_spr, fx_spr.get_rect(center=(self.spell_rect.right - 22, self.spell_rect.y + 18)))

        sp_name = str(spell_cfg["name"]) if spell_cfg else "Sort"
        sp_lbl = self._font_body_bold.render(f"[S] {sp_name}", True, TEXT)
        self.screen.blit(sp_lbl, (self.spell_rect.x + 10, self.spell_rect.y + 8))

        gauge_bg = pygame.Rect(
            self.spell_rect.x + 10, self.spell_rect.y + 35, self.spell_rect.w - 20, 15
        )
        pygame.draw.rect(self.screen, (14, 18, 28), gauge_bg, border_radius=5)
        pygame.draw.rect(self.screen, BORDER, gauge_bg, width=1, border_radius=5)
        fill_w = int(round((gauge_bg.w - 2) * charge))
        if fill_w > 0:
            pygame.draw.rect(
                self.screen,
                GREEN_OK if ready else PURPLE_SPELL,
                (gauge_bg.x + 1, gauge_bg.y + 1, fill_w, gauge_bg.h - 2),
                border_radius=4,
            )
        pct_txt = "PRÊT !" if ready else f"{int(charge * 100)}%"
        pct_s = self._font_small.render(pct_txt, True, TEXT)
        self.screen.blit(pct_s, pct_s.get_rect(center=gauge_bg.center))

        # Section Recrutement Unités + onglets d'âge
        pygame.draw.line(self.screen, BORDER, (28, 464), (414, 464), 1)
        unit_cnt, unit_max = self._agent.get_army_status()
        army_full = unit_cnt >= unit_max
        troop_sec = self._font_heading.render(
            f"Troupes ({unit_cnt}/{unit_max})",
            True,
            RED_ERR if army_full else P1_BLUE,
        )
        self.screen.blit(troop_sec, (30, 474))

        for tab_rect, age_lvl in self.troop_age_tabs:
            unlocked_tab = age_lvl <= current_age
            selected_tab = age_lvl == self._selected_troop_age
            if selected_tab:
                self._draw_ornate_panel(self.screen, tab_rect, (76, 154, 232), (42, 102, 178), P1_BLUE, radius=6)
                t_col = (14, 20, 30)
            elif unlocked_tab:
                self._draw_ornate_panel(self.screen, tab_rect, CARD, CARD_BOT, BORDER_BRIGHT, radius=6)
                t_col = TEXT
            else:
                self._draw_ornate_panel(self.screen, tab_rect, LOCKED, LOCKED_BOT, BRONZE_DARK, radius=6)
                t_col = MUTED
            tab_s = self._font_small.render(f"Â{age_lvl}", True, t_col)
            self.screen.blit(tab_s, tab_s.get_rect(center=tab_rect.center))

        for idx, (rect, _cat, unit_id) in enumerate(self.troop_buttons):
            cfg = self._agent.get_unit_config(unit_id) or {}
            age_req = int(cfg.get("age_required", 1))
            cost = int(cfg.get("cost", 0))
            eff_hp, eff_dmg, u_lvl = self._agent.get_troop_effective_stats(unit_id)
            unlocked = current_age >= age_req
            affordable = unlocked and (not army_full) and gold >= cost
            btn_hover = rect.collidepoint(mouse_pos) and not army_full

            if unlocked and not army_full:
                top_c = CARD_HOVER if btn_hover else CARD
                bot_c = CARD_HOVER_BOT if btn_hover else CARD_BOT
            else:
                top_c, bot_c = LOCKED, LOCKED_BOT
            bd_c = RED_ERR if (unlocked and army_full) else (GREEN_GLOW if affordable else BORDER_BRIGHT)
            self._draw_ornate_panel(
                self.screen,
                rect,
                top_c,
                bot_c,
                bd_c,
                radius=9,
                border_width=2 if (affordable or army_full) else 1,
                glow_col=GREEN_GLOW if affordable else None,
            )

            swatch = _hex_to_rgb(str(cfg.get("shape_color", "#FFB300")), GOLD)
            compact_card = rect.height <= 52
            badge_sz = 36 if compact_card else 42
            self._draw_unit_badge_icon(rect.x + 28, rect.centery, unit_id, swatch, cfg, box_size=badge_sz)

            tags: list[str] = []
            if cfg.get("is_air"):
                tags.append("Air")
            elif float(cfg.get("range", 0.0)) >= 100.0:
                tags.append("Dist.")
            elif int(cfg.get("hp", 0)) >= 700:
                tags.append("Tank")
            elif float(cfg.get("speed", 0.0)) >= 50.0:
                tags.append("Rapide")
            else:
                tags.append("Mêlée")
            if float(cfg.get("aoe_radius", 0.0)) > 0.0:
                tags.append("AoE")
            tag_str = f" ({', '.join(tags)})"
            lvl_badge = f" N{u_lvl}" if u_lvl > 1 else ""

            name_s = self._font_body_bold.render(
                f"[{idx + 1}] {cfg.get('name', unit_id)}{lvl_badge}{tag_str}",
                True,
                TEXT if (unlocked and not army_full) else MUTED,
            )
            stats_s = self._font_small.render(
                f"PV {eff_hp} | Dég {eff_dmg} | Portée {int(cfg.get('range', 0))}",
                True,
                MUTED,
            )
            if unlocked and army_full:
                cost_s = self._font_small.render(
                    f"Armée ({unit_cnt}/{unit_max})", True, RED_ERR
                )
            else:
                cost_s = self._font_body_bold.render(
                    f"{_fmt_number(cost)} Or", True, GOLD if affordable else RED_ERR
                )
            tx_off = rect.x + (54 if compact_card else 60)
            name_y = rect.y + (6 if compact_card else 10)
            stats_y = rect.y + (26 if compact_card else 35)
            cost_y = rect.y + (15 if compact_card else 22)
            self.screen.blit(name_s, (tx_off, name_y))
            self.screen.blit(stats_s, (tx_off, stats_y))
            self.screen.blit(cost_s, (rect.right - cost_s.get_width() - 12, cost_y))

        # Encart Chat Arène (bulles parchemin sur le Whiteboard)
        chat_rect = pygame.Rect(30, 718, 382, 100)
        self._draw_ornate_panel(self.screen, chat_rect, (34, 28, 24), (20, 17, 15), (146, 114, 62), radius=9)
        hdr_msg = "Message envoyé sur l'arène !" if self._chat_sent_flash > 0.0 else "Cri de Guerre / Chat ([T] écrire, Entrée)"
        chat_hdr = self._font_small.render(
            hdr_msg,
            True,
            GREEN_OK if self._chat_sent_flash > 0.0 else GOLD,
        )
        self.screen.blit(chat_hdr, (chat_rect.x + 10, chat_rect.y + 5))

        pygame.draw.rect(
            self.screen,
            (28, 23, 19) if self._chat_focused else (22, 19, 17),
            self.chat_input_rect,
            border_radius=6,
        )
        pygame.draw.rect(
            self.screen,
            GOLD if self._chat_focused else (112, 90, 56),
            self.chat_input_rect,
            width=2 if self._chat_focused else 1,
            border_radius=6,
        )
        display_txt = self._chat_text
        if self._chat_focused and int(self._anim_time * 2) % 2 == 0:
            display_txt += "|"
        if not self._chat_text and not self._chat_focused:
            txt_surf = self._font_small.render("Parler à l'arène...", True, MUTED)
        else:
            txt_surf = self._font_small.render(display_txt[-34:], True, TEXT)
        self.screen.blit(txt_surf, (self.chat_input_rect.x + 8, self.chat_input_rect.y + 6))

        send_hov = self.chat_send_rect.collidepoint(mouse_pos)
        self._draw_metallic_button(
            self.screen,
            self.chat_send_rect,
            (178, 134, 54),
            (118, 84, 30),
            GOLD,
            "Envoyer",
            self._font_small,
            (255, 248, 224),
            hovered=send_hov,
            radius=6,
        )

        for q_rect, q_lbl in self.quick_chat_buttons:
            q_hov = q_rect.collidepoint(mouse_pos)
            self._draw_metallic_button(
                self.screen,
                q_rect,
                (52, 42, 32),
                (34, 28, 22),
                GOLD if q_hov else (128, 102, 62),
                q_lbl,
                self._font_tiny,
                (246, 234, 204),
                hovered=q_hov,
                radius=6,
            )

        for p in self._particles:
            p_surf = self._font_heading.render(p.text, True, GOLD)
            self.screen.blit(p_surf, p_surf.get_rect(center=(int(p.x), int(p.y))))

    def _draw_village_diorama(self, state: dict[str, Any]) -> None:
        v_rect = self.village_rect
        self._draw_ornate_panel(self.screen, v_rect, (18, 28, 42), (14, 22, 32), BORDER_BRIGHT, radius=11)

        age_lvl = max(1, min(5, int(state.get("age", 1))))
        world = self._agent.get_world_state()
        bases_w = world.get("bases", {}) if isinstance(world, dict) else {}
        p1_w_age = int((bases_w.get("p1") or {}).get("age", 1)) if isinstance(bases_w, dict) else 1
        p2_w_age = int((bases_w.get("p2") or {}).get("age", 1)) if isinstance(bases_w, dict) else 1
        bg_age = max(age_lvl, p1_w_age, p2_w_age)

        inner_r = pygame.Rect(v_rect.x + 2, v_rect.y + 2, v_rect.w - 4, v_rect.h - 4)
        bg_crop = self._get_bg_crop(inner_r.w, inner_r.h, "village", age_lvl=bg_age)
        if bg_crop is not None:
            self.screen.blit(bg_crop, inner_r.topleft)
        else:
            sky_rect = pygame.Rect(inner_r.x, inner_r.y, inner_r.w, 84)
            grass_rect = pygame.Rect(inner_r.x, inner_r.y + 84, inner_r.w, inner_r.h - 84)
            pygame.draw.rect(self.screen, (42, 86, 128), sky_rect)
            pygame.draw.rect(self.screen, (52, 108, 56), grass_rect)

        # Bandeau titre translucide en haut du panorama Mon Village
        top_bar = pygame.Surface((inner_r.w, 24), pygame.SRCALPHA)
        top_bar.fill((12, 18, 28, 178))
        self.screen.blit(top_bar, inner_r.topleft)
        pygame.draw.line(self.screen, BORDER, (inner_r.x, inner_r.y + 24), (inner_r.right, inner_r.y + 24), 1)

        # Titre & niveau village
        age_name = self._agent.get_age_name(age_lvl)
        buildings_map = state.get("buildings", {}) if isinstance(state.get("buildings"), dict) else {}
        total_bld = sum(int(v) for v in buildings_map.values())

        v_title = self._font_heading.render(
            f"Mon Village — {age_name} (Âge {age_lvl})", True, GOLD
        )
        v_sub = self._font_small.render(
            f"Bâtiments : {total_bld} | Production : +{_fmt_number(state.get('gold_per_sec', 0.0))} Or/s",
            True,
            TEXT,
        )
        self.screen.blit(v_title, (v_rect.x + 12, v_rect.y + 4))
        self.screen.blit(v_sub, (v_rect.right - v_sub.get_width() - 12, v_rect.y + 6))

        # 1. Dessin du HDV HD à gauche du diorama (sprite HD + tourelles ou repli 2.5D)
        hdv_x = v_rect.x + 28
        ground_y = v_rect.y + 122
        age_cfg = next((a for a in self._agent.ages_config if int(a["level"]) == age_lvl), {})
        hdv_col = _hex_to_rgb(str(age_cfg.get("theme_color", "#8D6E63")), WOOD_LIGHT)
        team_col = P1_BLUE if self._agent.player_id == 1 else P2_RED
        pid = self._agent.player_id

        hdv_sprite = self._get_scaled_sprite(f"hdv_age_{age_lvl}_p{pid}", 88)
        if hdv_sprite is not None:
            pygame.draw.ellipse(self.screen, (26, 48, 28), pygame.Rect(hdv_x + 6, ground_y - 6, hdv_sprite.get_width() - 12, 10))
            self.screen.blit(hdv_sprite, (hdv_x + 6, ground_y - hdv_sprite.get_height() + 4))
            hdv_center_x = hdv_x + 6 + hdv_sprite.get_width() // 2
        else:
            hdv_center_x = hdv_x + 38
            if age_lvl == 1:
                pygame.draw.polygon(
                    self.screen,
                    hdv_col,
                    [(hdv_x, ground_y), (hdv_x + 38, ground_y - 46), (hdv_x + 76, ground_y)],
                )
                pygame.draw.rect(self.screen, (36, 24, 16), pygame.Rect(hdv_x + 28, ground_y - 22, 20, 22), border_radius=4)
            else:
                keep_h = 36 + age_lvl * 8
                keep_w = 56 + age_lvl * 6
                pygame.draw.rect(self.screen, hdv_col, pygame.Rect(hdv_x, ground_y - keep_h, keep_w, keep_h), border_radius=4)
                pygame.draw.rect(self.screen, team_col, pygame.Rect(hdv_x, ground_y - keep_h, keep_w, keep_h), width=2, border_radius=4)

        # Tourelles installées sur les créneaux
        turrets = list(state.get("turrets", []))
        for t_idx, t_id in enumerate(turrets):
            if t_id:
                t_spr = self._get_scaled_sprite(f"turret_{t_id}_p{pid}", 28)
                tx = hdv_x + t_idx * 26
                ty = ground_y - 32
                if t_spr is not None:
                    self.screen.blit(t_spr, (tx, ty))
                else:
                    pygame.draw.rect(self.screen, (88, 102, 124), pygame.Rect(tx, ty + 14, 12, 14), border_radius=2)
                    pygame.draw.circle(self.screen, GOLD, (tx + 6, ty + 14), 4)

        hdv_tag = self._font_tiny.render(f"HDV Â{age_lvl}", True, TEXT)
        tag_bg = pygame.Rect(hdv_center_x - 26, ground_y + 8, 52, 16)
        pygame.draw.rect(self.screen, (16, 22, 32), tag_bg, border_radius=5)
        self.screen.blit(hdv_tag, hdv_tag.get_rect(center=tag_bg.center))

        # 2. Dessin des 6 parcelles de bâtiments de farm / mines avec sprites HD ancrés sur la prairie
        farm_list = self._agent.farm_buildings_config
        slot_start_x = v_rect.x + 150
        slot_step = 104
        for idx, cfg in enumerate(farm_list[:6]):
            b_id = str(cfg["id"])
            lvl = int(buildings_map.get(b_id, 0))
            bx = slot_start_x + idx * slot_step
            cx = bx + 44

            # Ombre de contact douce sur l'herbe
            plot_rect = pygame.Rect(bx + 10, ground_y - 5, 68, 10)
            pygame.draw.ellipse(self.screen, (28, 56, 30), plot_rect)

            if lvl <= 0:
                # Aperçu constructible discret sur la colline
                ghost = (
                    self._get_scaled_sprite(f"farm_{b_id}_age_{age_lvl}_p{pid}", 54)
                    or self._get_scaled_sprite(f"farm_{b_id}_p{pid}", 54)
                )
                if ghost is not None:
                    g_copy = ghost.copy()
                    g_copy.set_alpha(128)
                    self.screen.blit(g_copy, (cx - g_copy.get_width() // 2, ground_y - g_copy.get_height() + 4))
                else:
                    empty_r = pygame.Rect(bx + 16, ground_y - 34, 52, 30)
                    pygame.draw.rect(self.screen, (32, 48, 44), empty_r, width=1, border_radius=6)
                short_name = str(cfg["name"]).split()[0][:10]
                s_lbl = self._font_tiny.render(short_name, True, (220, 232, 224))
                lbl_bg = pygame.Rect(cx - 31, ground_y + 8, 62, 16)
                pygame.draw.rect(self.screen, (16, 24, 20), lbl_bg, border_radius=5)
                self.screen.blit(s_lbl, s_lbl.get_rect(center=lbl_bg.center))
                continue

            # Tier visuel (1 = niv 1-2, 2 = niv 3-5, 3 = niv 6+)
            tier = 3 if lvl >= 6 else (2 if lvl >= 3 else 1)
            self._draw_farm_building_sprite(b_id, cx, ground_y, tier, age_lvl)

            # Badge de niveau + étoiles de palier
            stars = "★" * tier
            lvl_bg = pygame.Rect(cx - 24, ground_y + 8, 48, 16)
            pygame.draw.rect(self.screen, GOLD if tier >= 2 else (20, 28, 38), lvl_bg, border_radius=5)
            pygame.draw.rect(self.screen, GOLD_DARK, lvl_bg, width=1, border_radius=5)
            lvl_s = self._font_tiny.render(
                f"x{lvl} {stars}", True, (18, 22, 30) if tier >= 2 else GOLD
            )
            self.screen.blit(lvl_s, lvl_s.get_rect(center=lvl_bg.center))

        pygame.draw.rect(self.screen, BORDER_BRIGHT, v_rect, width=1, border_radius=11)

    def _draw_farm_building_sprite(self, building_id: str, cx: int, ground_y: int, tier: int, age_lvl: int = 1) -> None:
        pid = self._agent.player_id
        target_h = 58 + (tier - 1) * 7
        spr = (
            self._get_scaled_sprite(f"farm_{building_id}_age_{age_lvl}_p{pid}", target_h)
            or self._get_scaled_sprite(f"farm_{building_id}_p{pid}", target_h)
        )

        # Halo doux proportionnel au niveau d'amélioration
        if tier >= 2:
            glow_r = 26 + tier * 5
            glow_s = pygame.Surface((glow_r * 2, glow_r * 2), pygame.SRCALPHA)
            glow_col = (247, 201, 72, 42 if tier == 2 else 72)
            pygame.draw.circle(glow_s, glow_col, (glow_r, glow_r), glow_r)
            self.screen.blit(glow_s, (cx - glow_r, ground_y - target_h // 2 - glow_r + 2))

        if spr is not None:
            sx = cx - spr.get_width() // 2
            sy = ground_y - spr.get_height() + 5
            self.screen.blit(spr, (sx, sy))
            if building_id == "cabane_ouvrier":
                puff_y = sy + 4 - int((self._anim_time * 16) % 12)
                pygame.draw.circle(self.screen, (218, 226, 238), (cx + 10, puff_y), 3 + tier)
        else:
            # Secours 2.5D riche si les sprites ne sont pas présents
            w = 46 + tier * 5
            h = 32 + tier * 4
            pygame.draw.rect(self.screen, WOOD_LIGHT, pygame.Rect(cx - w // 2, ground_y - h, w, h), border_radius=5)
            pygame.draw.rect(self.screen, GOLD, pygame.Rect(cx - w // 2, ground_y - h, w, h), width=2, border_radius=5)

        if tier >= 2:
            spark_x = cx + int(math.sin(self._anim_time * 3.0 + cx * 0.1) * 18)
            spark_y = ground_y - target_h + 6 - abs(int(math.cos(self._anim_time * 2.5) * 6))
            pygame.draw.circle(self.screen, GOLD, (spark_x, spark_y), 2)

    def _draw_troop_upgrade_tree(
        self,
        gold: float,
        mouse_pos: tuple[int, int],
    ) -> None:
        tree_cfg = self._agent.troop_upgrades_config
        max_lvl = int(tree_cfg.get("max_level", 5))
        hp_pct = int(round(float(tree_cfg.get("hp_bonus_per_level", 0.15)) * 100))
        dmg_pct = int(round(float(tree_cfg.get("damage_bonus_per_level", 0.15)) * 100))
        branches = list(tree_cfg.get("branches", []))

        hdr = self._font_heading.render(
            f"Arbre d'Amélioration des Troupes (+{hp_pct}% PV / +{dmg_pct}% Dég par niv.)",
            True,
            GOLD,
        )
        self.screen.blit(hdr, (456, 336))

        btn_map: dict[str, pygame.Rect] = {u_id: rect for rect, u_id in self.troop_tree_buttons}
        for b_idx, branch in enumerate(branches[:3]):
            row_y = 398 + b_idx * 144
            b_name = str(branch.get("name", f"Branche {b_idx + 1}"))
            b_col = _hex_to_rgb(str(branch.get("color", "#FFB300")), GOLD)
            b_units = [str(u) for u in branch.get("units", [])[:5]]

            b_title = self._font_body_bold.render(b_name, True, b_col)
            self.screen.blit(b_title, (460, row_y - 24))

            # Liens de progression entre les nœuds de la branche
            for u_idx in range(len(b_units) - 1):
                r1 = btn_map.get(b_units[u_idx])
                r2 = btn_map.get(b_units[u_idx + 1])
                if r1 is not None and r2 is not None:
                    pygame.draw.line(
                        self.screen,
                        b_col,
                        (r1.right, r1.centery),
                        (r2.left, r2.centery),
                        4,
                    )

            for unit_id in b_units:
                rect = btn_map.get(unit_id)
                if rect is None:
                    continue
                cfg = self._agent.get_unit_config(unit_id) or {}
                eff_hp, eff_dmg, cur_lvl = self._agent.get_troop_effective_stats(unit_id)
                is_max = cur_lvl >= max_lvl
                cost = 0 if is_max else self._agent.get_troop_upgrade_cost(unit_id)
                affordable = (not is_max) and gold >= cost
                hovered = rect.collidepoint(mouse_pos) and not is_max

                bg_t = CARD_HOVER if hovered else CARD
                bg_b = CARD_HOVER_BOT if hovered else CARD_BOT
                border = GOLD if is_max else (GREEN_GLOW if affordable else BORDER_BRIGHT)
                self._draw_ornate_panel(
                    self.screen,
                    rect,
                    bg_t,
                    bg_b,
                    border,
                    radius=9,
                    border_width=2 if (affordable or is_max) else 1,
                    glow_col=GREEN_GLOW if affordable else (GOLD if is_max else None),
                )

                swatch = _hex_to_rgb(str(cfg.get("shape_color", "#FFB300")), b_col)
                self._draw_unit_badge_icon(rect.x + 26, rect.y + 26, unit_id, swatch, cfg)

                u_name = self._font_body_bold.render(
                    str(cfg.get("name", unit_id))[:10], True, TEXT
                )
                lvl_col = GOLD if is_max else (GREEN_OK if cur_lvl > 1 else MUTED)
                lvl_s = self._font_small.render(f"Niv. {cur_lvl}/{max_lvl}", True, lvl_col)
                stats_s = self._font_small.render(
                    f"PV {eff_hp} | Dég {eff_dmg}", True, TEXT
                )
                if is_max:
                    cost_s = self._font_small.render("NIVEAU MAX", True, GOLD)
                else:
                    cost_s = self._font_small.render(
                        f"Amél: {_fmt_number(cost)} Or",
                        True,
                        GREEN_OK if affordable else RED_ERR,
                    )
                self.screen.blit(u_name, (rect.x + 54, rect.y + 8))
                self.screen.blit(lvl_s, (rect.x + 54, rect.y + 29))
                self.screen.blit(stats_s, (rect.x + 12, rect.y + 56))
                self.screen.blit(cost_s, (rect.x + 12, rect.y + 80))

    def _draw_shop_panel(self, state: dict[str, Any]) -> None:
        panel_rect = pygame.Rect(442, 164, WIDTH - 458, 664)
        self._draw_ornate_panel(
            self.screen, panel_rect, PANEL, PANEL_BOT, BORDER_BRIGHT, radius=12, border_width=1, rivets=True
        )

        self._draw_village_diorama(state)

        gold = float(state.get("gold", 0))
        current_age = int(state.get("age", 1))
        mouse_pos = pygame.mouse.get_pos()
        tree_age_req = int(self._agent.troop_upgrades_config.get("age_required", 5))
        tree_unlocked = current_age >= tree_age_req
        if not tree_unlocked and self._right_tab == "tree":
            self._right_tab = "shop"

        # Onglets Boutique / Arbre Troupes (Âge 5)
        for t_rect, t_id, t_lbl, enabled in (
            (self.tab_shop_rect, "shop", "Boutique", True),
            (
                self.tab_tree_rect,
                "tree",
                f"Arbre Troupes (Âge {tree_age_req})" if tree_unlocked else f"Arbre Troupes (Âge {tree_age_req} requis)",
                tree_unlocked,
            ),
        ):
            selected = self._right_tab == t_id
            if selected:
                self._draw_ornate_panel(self.screen, t_rect, (226, 180, 74), (168, 122, 38), GOLD, radius=6)
                t_col = (18, 20, 28)
            elif enabled:
                self._draw_ornate_panel(self.screen, t_rect, CARD, CARD_BOT, BORDER_BRIGHT, radius=6)
                t_col = TEXT
            else:
                self._draw_ornate_panel(self.screen, t_rect, (32, 38, 48), (22, 26, 34), BORDER, radius=6)
                t_col = MUTED
            lbl_s = self._font_tiny.render(t_lbl, True, t_col)
            self.screen.blit(lbl_s, lbl_s.get_rect(center=t_rect.center))

        if self._right_tab == "tree":
            self._draw_troop_upgrade_tree(gold, mouse_pos)
            return

        sec1 = self._font_heading.render("Améliorations de Clic", True, GOLD)
        self.screen.blit(sec1, (456, 336))

        sec2 = self._font_heading.render("Bâtiments de Farm Passif", True, GREEN_OK)
        self.screen.blit(sec2, (456, 506))

        sec3 = self._font_heading.render(
            "Tourelles Défensives (Cliquer slot occupé = Revendre 50%)", True, P1_BLUE
        )
        self.screen.blit(sec3, (456, 706))

        cfg_map: dict[tuple[str, str], dict[str, Any]] = {
            ("click_upgrade", str(c["id"])): c
            for c in self._agent.click_upgrades_config
        }
        for c in self._agent.farm_buildings_config:
            cfg_map[("building", str(c["id"]))] = c

        pid = self._agent.player_id
        for rect, category, item_id in self.shop_buttons:
            cfg = cfg_map[(category, item_id)]
            age_req = int(cfg["age_required"])
            level = self._agent.get_item_level(category, item_id)
            cost = self._agent.get_item_cost(category, item_id)
            unlocked = current_age >= age_req
            affordable = unlocked and gold >= cost
            hovered = rect.collidepoint(mouse_pos)

            if not unlocked:
                top_c, bot_c, border, glow = LOCKED, LOCKED_BOT, BRONZE_DARK, None
            elif affordable:
                top_c = CARD_HOVER if hovered else (40, 56, 74)
                bot_c = CARD_HOVER_BOT if hovered else (26, 38, 52)
                border, glow = GREEN_GLOW, GREEN_GLOW
            else:
                top_c = CARD_HOVER if hovered else CARD
                bot_c = CARD_HOVER_BOT if hovered else CARD_BOT
                border, glow = BORDER, None

            self._draw_ornate_panel(
                self.screen,
                rect,
                top_c,
                bot_c,
                border,
                radius=8,
                border_width=2 if affordable else 1,
                glow_col=glow,
            )

            # Icône HD (améliorations de clic ou bâtiment de farm réel)
            icon_key = f"ui_click_{item_id}" if category == "click_upgrade" else f"farm_{item_id}_p{pid}"
            icon_h = max(36, rect.h - 12)
            spr = self._get_scaled_sprite(icon_key, icon_h)
            if spr is not None:
                if spr.get_width() > icon_h + 12:
                    fit_w = icon_h + 12
                    spr = pygame.transform.smoothscale(
                        spr, (fit_w, max(12, int(round(spr.get_height() * (fit_w / float(spr.get_width()))))))
                    )
                if not unlocked:
                    spr = spr.copy()
                    spr.set_alpha(185)
                self.screen.blit(spr, spr.get_rect(center=(rect.right - 134, rect.centery)))

            name_color = TEXT if unlocked else (224, 212, 198)
            name_s = self._font_body_bold.render(str(cfg["name"]), True, name_color)
            lvl_s = self._font_small.render(f"Niv. {level}", True, MUTED if unlocked else (178, 166, 152))
            self.screen.blit(name_s, (rect.x + 12, rect.y + 7))
            self.screen.blit(lvl_s, (rect.right - lvl_s.get_width() - 12, rect.y + 8))

            if category == "click_upgrade":
                bonus_txt = f"+{cfg['gold_per_click_bonus']} Or/clic"
                bonus_col = GOLD
            else:
                bonus_txt = f"+{cfg['gold_per_sec']:.0f} Or/s"
                bonus_col = GREEN_OK

            bonus_s = self._font_small.render(
                bonus_txt, True, bonus_col if unlocked else (176, 164, 150)
            )
            sub_y = rect.y + (36 if rect.h >= 60 else 28)
            self.screen.blit(bonus_s, (rect.x + 12, sub_y))

            if not unlocked:
                cost_txt = f"Âge {age_req} requis"
                cost_col = (224, 134, 128)
                cost_s = self._font_small.render(cost_txt, True, cost_col)
                self._draw_padlock_icon(rect.right - cost_s.get_width() - 26, sub_y + 1, (196, 156, 118))
            else:
                cost_txt = f"{_fmt_number(cost)} Or"
                cost_col = GOLD if affordable else RED_ERR
                cost_s = self._font_small.render(cost_txt, True, cost_col)

            self.screen.blit(
                cost_s, (rect.right - cost_s.get_width() - 12, sub_y)
            )

        # Slots de tourelles (1..3)
        turrets = list(state.get("turrets", [""]))
        for s_rect, slot_idx in self.turret_slot_buttons:
            slot_unlocked = slot_idx < len(turrets)
            installed_id = turrets[slot_idx] if slot_unlocked else ""
            is_selected = self._selected_turret_slot == slot_idx
            if not slot_unlocked:
                self._draw_ornate_panel(self.screen, s_rect, (30, 34, 42), (20, 24, 30), (88, 76, 62), radius=8)
                # Motif grille métallique verrouillée façon herse
                for gx in range(s_rect.x + 14, s_rect.right - 14, 18):
                    pygame.draw.line(self.screen, (48, 54, 66), (gx, s_rect.y + 5), (gx, s_rect.bottom - 5), 2)
                lbl = f"Slot {slot_idx + 1} (Verrouillé)"
                s_txt = self._font_small.render(lbl, True, (186, 188, 198))
                txt_r = s_txt.get_rect(center=(s_rect.centerx - 8, s_rect.centery))
                self.screen.blit(s_txt, txt_r)
                self._draw_padlock_icon(txt_r.right + 8, s_rect.centery - 6, (186, 166, 138))
                continue
            if installed_id:
                t_cfg = self._agent.get_turret_config(installed_id) or {}
                refund = self._agent.get_turret_sell_refund(installed_id)
                hov = s_rect.collidepoint(mouse_pos)
                self._draw_ornate_panel(
                    self.screen, s_rect, CARD_HOVER if hov else (54, 46, 34), CARD_HOVER_BOT if hov else (36, 30, 22), AMBER_WAIT, radius=8
                )
                t_mini = self._get_scaled_sprite(f"turret_{installed_id}_p{pid}", 26)
                if t_mini is not None:
                    self.screen.blit(t_mini, t_mini.get_rect(center=(s_rect.x + 20, s_rect.centery)))
                lbl = f"Slot {slot_idx + 1}: {t_cfg.get('name', installed_id)} (+{refund})"
                col = GOLD
            else:
                hov = s_rect.collidepoint(mouse_pos)
                self._draw_ornate_panel(
                    self.screen,
                    s_rect,
                    CARD_HOVER if (is_selected or hov) else (34, 46, 62),
                    CARD_HOVER_BOT if (is_selected or hov) else (22, 30, 42),
                    P1_BLUE if is_selected else BORDER_BRIGHT,
                    radius=8,
                    border_width=2 if is_selected else 1,
                )
                lbl = f"Slot {slot_idx + 1}: Libre" + (" [Sélectionné]" if is_selected else "")
                col = TEXT

            s_txt = self._font_small.render(lbl, True, col)
            self.screen.blit(s_txt, s_txt.get_rect(center=s_rect.center))

        # Cartes d'achat des 4 tourelles avec leurs vrais sprites HD
        for b_rect, turret_id in self.turret_buy_buttons:
            cfg = self._agent.get_turret_config(turret_id) or {}
            age_req = int(cfg.get("age_required", 1))
            cost = int(cfg.get("cost", 0))
            unlocked = current_age >= age_req
            has_free_slot = any(t == "" for t in turrets)
            affordable = unlocked and has_free_slot and gold >= cost
            hovered = b_rect.collidepoint(mouse_pos)

            if not unlocked:
                top_c, bot_c, bd, glow = LOCKED, LOCKED_BOT, BRONZE_DARK, None
            elif affordable:
                top_c = CARD_HOVER if hovered else CARD
                bot_c = CARD_HOVER_BOT if hovered else CARD_BOT
                bd, glow = GREEN_GLOW, GREEN_GLOW
            else:
                top_c = CARD_HOVER if hovered else CARD
                bot_c = CARD_HOVER_BOT if hovered else CARD_BOT
                bd, glow = BORDER, None

            self._draw_ornate_panel(
                self.screen, b_rect, top_c, bot_c, bd, radius=8, border_width=2 if affordable else 1, glow_col=glow
            )

            t_spr = self._get_scaled_sprite(f"turret_{turret_id}_p{pid}", 38)
            if t_spr is not None:
                if not unlocked:
                    t_spr = t_spr.copy()
                    t_spr.set_alpha(185)
                self.screen.blit(t_spr, t_spr.get_rect(center=(b_rect.right - 26, b_rect.centery)))

            t_name = self._font_body_bold.render(
                str(cfg.get("name", turret_id))[:12], True, TEXT if unlocked else (222, 210, 196)
            )
            self.screen.blit(t_name, (b_rect.x + 10, b_rect.y + 6))

            if not unlocked:
                sub_txt = f"Âge {age_req} requis"
                sub_col = (224, 134, 128)
                t_cost = self._font_small.render(sub_txt, True, sub_col)
                self._draw_padlock_icon(b_rect.x + 10, b_rect.y + 28, (196, 156, 118))
                self.screen.blit(t_cost, (b_rect.x + 26, b_rect.y + 27))
            else:
                sub_txt = f"{_fmt_number(cost)} Or"
                sub_col = GOLD if affordable else RED_ERR
                t_cost = self._font_small.render(sub_txt, True, sub_col)
                self.screen.blit(t_cost, (b_rect.x + 10, b_rect.y + 27))

    def _draw_footer(self, state: dict[str, Any]) -> None:
        footer_rect = pygame.Rect(16, 836, WIDTH - 32, 34)
        self._draw_ornate_panel(self.screen, footer_rect, PANEL, PANEL_BOT, BORDER, radius=8)

        last_err = str(state.get("last_error", "")).strip()
        if last_err:
            msg = f"Erreur économie : {last_err}"
            color = RED_ERR
        else:
            msg = (
                f"Bus Ingescape (port {self._port}) : ClickEconomyAgent_P{self._agent.player_id} | "
                "Espace = Cliquer | 1/2/3 = Recruter | S = Sort | U = Âge+ | M = Son | Échap = Quitter"
            )
            color = MUTED

        msg_s = self._font_small.render(msg, True, color)
        self.screen.blit(msg_s, (30, 845))

    def _draw_welcome_menu(self) -> None:
        bg_menu = self._get_bg_crop(WIDTH, HEIGHT, "menu")
        if bg_menu is not None:
            self.screen.blit(bg_menu, (0, 0))
        else:
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((10, 14, 24, 236))
            self.screen.blit(overlay, (0, 0))

        # En-tête du menu d'accueil façon bannière royale
        hero = pygame.Rect(WIDTH // 2 - 490, 14, 980, 134)
        self._draw_ornate_panel(
            self.screen, hero, (28, 39, 56), (17, 24, 36), BORDER_BRIGHT, radius=14, border_width=2, rivets=True
        )
        # Blasons HDV décoratifs aux deux extrémités du bandeau d'accueil
        hdv_l = self._get_scaled_sprite(f"hdv_age_3_p{self._agent.player_id}", 84)
        if hdv_l is not None:
            self.screen.blit(hdv_l, hdv_l.get_rect(center=(hero.x + 68, hero.centery)))
            hdv_r = pygame.transform.flip(hdv_l, True, False)
            self.screen.blit(hdv_r, hdv_r.get_rect(center=(hero.right - 52, hero.centery + 12)))

        world_status = str(self._agent.get_world_state().get("match_status", "waiting"))
        pause_tag = " [EN PAUSE]" if world_status == "running" else ""
        title = pygame.font.SysFont("sans", 30, bold=True).render(
            f"CLASH OF CLICKS — ARÈNE MULTI-ÉCRANS{pause_tag}", True, GOLD
        )
        subtitle = self._font_heading.render(
            f"Poste Joueur {self._agent.player_id} | Architecture Ingescape (port {self._port}, interface {self._device})",
            True,
            TEXT,
        )
        hint = self._font_body.render(
            "Choisissez votre mode ci-dessous ou réglez Musique & Effets Sonores (mute global [M]).",
            True,
            MUTED,
        )
        text_cx = hero.centerx - 24
        self.screen.blit(title, title.get_rect(center=(text_cx, hero.y + 42)))
        self.screen.blit(subtitle, subtitle.get_rect(center=(text_cx, hero.y + 78)))
        self.screen.blit(hint, hint.get_rect(center=(text_cx, hero.y + 108)))

        mouse_pos = pygame.mouse.get_pos()

        if self._test_mode:
            self._draw_menu_test_panel(mouse_pos)
            self._draw_menu_audio_panel(mouse_pos)
            return

        # Carte 1 : 1 Joueur (vs IA)
        card_w = 486
        card_h = 408
        left_x = WIDTH // 2 - card_w - 22
        right_x = WIDTH // 2 + 22
        cards_y = 166

        c1_rect = pygame.Rect(left_x, cards_y, card_w, card_h)
        self._draw_ornate_panel(
            self.screen,
            c1_rect,
            PANEL_ALT if self._selected_mode == "solo" else PANEL,
            PANEL_BOT,
            P1_BLUE if self._selected_mode == "solo" else BORDER_BRIGHT,
            radius=14,
            border_width=2,
            rivets=True,
        )
        self.screen.blit(
            self._font_title.render("1 Joueur (vs IA)", True, P1_BLUE),
            (left_x + 28, cards_y + 24),
        )
        self.screen.blit(
            self._font_body.render(
                "Affrontez EnemyAIAgent sur votre poste avec 3 profils :", True, MUTED
            ),
            (left_x + 28, cards_y + 62),
        )

        ai_connected = self._agent.ai_connected
        ai_badge_col = GREEN_OK if ai_connected else AMBER_WAIT
        ai_badge_txt = (
            "EnemyAIAgent détecté sur le bus"
            if ai_connected
            else "Lancement solo : ./scripts/launch_solo.sh"
        )
        pygame.draw.circle(self.screen, ai_badge_col, (left_x + 36, cards_y + 98), 5)
        self.screen.blit(
            self._font_small.render(ai_badge_txt, True, ai_badge_col),
            (left_x + 48, cards_y + 90),
        )

        # Boutons de difficulté
        profiles = self._agent.ai_profiles_config
        diff_labels = {"easy": "Facile", "medium": "Moyen", "hard": "Difficile"}
        for d_rect, diff in self.menu_difficulty_buttons:
            is_sel = self._selected_difficulty == diff
            hov = d_rect.collidepoint(mouse_pos)
            self._draw_ornate_panel(
                self.screen,
                d_rect,
                (58, 92, 142) if is_sel else (CARD_HOVER if hov else CARD),
                (34, 58, 96) if is_sel else (CARD_HOVER_BOT if hov else CARD_BOT),
                GOLD if is_sel else BORDER_BRIGHT,
                radius=9,
                border_width=2 if is_sel else 1,
                glow_col=P1_BLUE if is_sel else None,
            )
            prof = profiles.get(diff, {})
            cps = prof.get("clicks_per_sec", "?")
            lbl_s = self._font_body_bold.render(diff_labels[diff], True, GOLD if is_sel else TEXT)
            sub_s = self._font_tiny.render(f"{cps} clics/s", True, MUTED)
            self.screen.blit(lbl_s, lbl_s.get_rect(center=(d_rect.centerx, d_rect.y + 20)))
            self.screen.blit(sub_s, sub_s.get_rect(center=(d_rect.centerx, d_rect.y + 42)))

        solo_cmd = (
            f"./scripts/launch_solo.sh --device {self._device} --port {self._port} "
            f"--difficulty {self._selected_difficulty}"
        )
        cmd_box1 = pygame.Rect(left_x + 28, cards_y + 198, card_w - 56, 98)
        self._draw_ornate_panel(self.screen, cmd_box1, (18, 24, 34), (12, 16, 24), BORDER, radius=9)
        self.screen.blit(
            self._font_small.render("Commande Solo complète (PC principal) :", True, MUTED),
            (cmd_box1.x + 14, cmd_box1.y + 12),
        )
        self.screen.blit(
            self._font_small.render(solo_cmd, True, GOLD),
            (cmd_box1.x + 14, cmd_box1.y + 38),
        )
        self.screen.blit(
            self._font_tiny.render(
                "Note : si l'IA tourne déjà, sélectionnez la difficulté et cliquez ci-dessous.",
                True,
                MUTED,
            ),
            (cmd_box1.x + 14, cmd_box1.y + 68),
        )

        hov_solo = self.menu_solo_btn_rect.collidepoint(mouse_pos)
        self._draw_metallic_button(
            self.screen,
            self.menu_solo_btn_rect,
            (84, 178, 248),
            (46, 122, 198),
            (156, 218, 255),
            f"Jouer en Solo ({diff_labels[self._selected_difficulty]})",
            self._font_heading,
            (12, 18, 28),
            hovered=hov_solo,
            radius=9,
            border_width=2,
        )

        # Carte 2 : 2 Joueurs (Réseau LAN - Host / Join)
        c2_rect = pygame.Rect(right_x, cards_y, card_w, card_h)
        self._draw_ornate_panel(
            self.screen,
            c2_rect,
            PANEL_ALT if self._selected_mode == "lan" else PANEL,
            PANEL_BOT,
            GOLD if self._selected_mode == "lan" else BORDER_BRIGHT,
            radius=14,
            border_width=2,
            rivets=True,
        )
        self.screen.blit(
            self._font_title.render(f"2 Joueurs (Réseau LAN — port {self._port})", True, GOLD),
            (right_x + 28, cards_y + 24),
        )
        self.screen.blit(
            self._font_body.render(
                "Choisissez votre rôle (PC 1 Hébergeur ou PC 2 Rejoindre) :",
                True,
                MUTED,
            ),
            (right_x + 28, cards_y + 58),
        )

        p2_connected = self._agent.p2_connected
        host_connected = self._agent.engine_connected
        if self._lan_role == "host":
            if p2_connected:
                lan_status_col = GREEN_OK
                lan_status_txt = "Joueur 2 (PC 2) connecté — prêt à lancer !"
            elif self._agent.ai_connected:
                lan_status_col = AMBER_WAIT
                lan_status_txt = "EnemyAIAgent actif : utilisez launch_p1_host.sh pour 2J LAN"
            else:
                lan_status_col = AMBER_WAIT
                lan_status_txt = "En attente du Joueur 2 sur le réseau local..."
        else:
            if host_connected:
                lan_status_col = GREEN_OK
                lan_status_txt = "Hôte PC 1 (GameEngineAgent) trouvé — prêt à rejoindre !"
            else:
                lan_status_col = AMBER_WAIT
                lan_status_txt = f"Recherche de l'hôte PC 1 (GameEngineAgent) sur port {self._port}..."

        pygame.draw.circle(self.screen, lan_status_col, (right_x + 36, cards_y + 92), 5)
        self.screen.blit(
            self._font_small.render(lan_status_txt, True, lan_status_col),
            (right_x + 48, cards_y + 84),
        )

        # Boutons sélecteurs Host (PC 1) / Rejoindre (PC 2)
        role_labels = {"host": "Héberger (PC 1)", "join": "Rejoindre (PC 2)"}
        for r_rect, role in self.menu_lan_role_buttons:
            is_sel = self._lan_role == role
            hov = r_rect.collidepoint(mouse_pos)
            self._draw_metallic_button(
                self.screen,
                r_rect,
                (118, 92, 42) if is_sel else CARD,
                (76, 58, 26) if is_sel else CARD_BOT,
                GOLD if is_sel else BORDER_BRIGHT,
                role_labels[role],
                self._font_body_bold,
                GOLD if is_sel else TEXT,
                hovered=hov,
                radius=9,
                border_width=2 if is_sel else 1,
            )

        if self._broker:
            host_cmd = (
                f"./scripts/launch_p1_host.sh --broker {self._broker} "
                f"--device {self._device} --port {self._port}"
            )
            join_cmd = f"./scripts/launch_p2_remote.sh --broker {self._broker} --port {self._port}"
        else:
            host_cmd = f"./scripts/launch_p1_host.sh --device {self._device} --port {self._port}"
            join_cmd = f"./scripts/launch_p2_remote.sh --device {self._device} --port {self._port}"
        cmd_box2 = pygame.Rect(right_x + 28, cards_y + 160, card_w - 56, 162)
        self._draw_ornate_panel(self.screen, cmd_box2, (18, 24, 34), (12, 16, 24), BORDER, radius=9)
        if self._lan_role == "host":
            if self._broker:
                lines = [
                    ("1. Sur PC 1 (Broker TCP + Whiteboard local) :", MUTED),
                    (host_cmd, GOLD),
                    ("2. Sur PC 2 (Joueur 2 — connexion TCP directe) :", MUTED),
                    (join_cmd, BLUE_XP),
                    ("• Mode Broker TCP actif (aucun broadcast UDP requis)", GREEN_OK),
                ]
            else:
                lines = [
                    ("1. Sur PC 1 (Hôte sans IA ni P2 local) + Whiteboard :", MUTED),
                    (host_cmd, GOLD),
                    ("2. Sur PC 2 (Joueur 2) sur le même réseau IPv4 :", MUTED),
                    (f"./scripts/launch_p2_remote.sh --device <iface> --port {self._port}", BLUE_XP),
                    ("• UDP bloqué ? Utilisez --broker <IP_PC1> sur les deux PC", TEXT),
                ]
        else:
            warn_col = AMBER_WAIT if self._agent.player_id == 1 else GREEN_OK
            if self._agent.player_id == 1:
                warn_txt = "• Ce poste est en J1 : lancez launch_p2_remote.sh pour être J2"
            elif self._broker:
                warn_txt = f"• Connexion TCP directe au broker {self._broker}"
            else:
                warn_txt = "• UDP bloqué ? Passez --broker <IP_PC1> à launch_p2_remote.sh"
            lines = [
                ("Commande PC 2 (Rejoindre l'hôte en Joueur 2) :", MUTED),
                (join_cmd, GOLD),
                ("Agents lancés sur PC 2 uniquement :", TEXT),
                ("• ClickEconomyAgent_P2 & InputControllerAgent_P2", BLUE_XP),
                (warn_txt, warn_col),
            ]
        ly = cmd_box2.y + 14
        for l_txt, l_col in lines:
            self.screen.blit(self._font_small.render(l_txt, True, l_col), (cmd_box2.x + 14, ly))
            ly += 27

        hov_lan = self.menu_lan_btn_rect.collidepoint(mouse_pos)
        lan_ready = p2_connected if self._lan_role == "host" else host_connected
        cta_label = (
            "Héberger & Lancer (PC 1)"
            if self._lan_role == "host"
            else "Rejoindre la partie (PC 2)"
        )
        self._draw_metallic_button(
            self.screen,
            self.menu_lan_btn_rect,
            (86, 208, 146) if lan_ready else (238, 190, 74),
            (46, 152, 98) if lan_ready else (178, 132, 40),
            GREEN_GLOW if lan_ready else GOLD,
            cta_label,
            self._font_heading,
            (14, 18, 26),
            hovered=hov_lan,
            radius=9,
            border_width=2,
        )

        # Panneau Paramètres Audio complets (Musique & Effets Sonores indépendants + Sliders)
        self._draw_menu_audio_panel(mouse_pos)

    def _draw_menu_test_panel(self, mouse_pos: tuple[int, int]) -> None:
        """Panneau dédié au Mode Test Sandbox (sélection d'Âge + argent illimité + bot miroir)."""
        panel_x = WIDTH // 2 - 490
        panel_y = 166
        panel_w = 980
        panel_h = 408
        panel_rect = pygame.Rect(panel_x, panel_y, panel_w, panel_h)
        self._draw_ornate_panel(
            self.screen, panel_rect, PANEL_ALT, PANEL_BOT, GOLD, radius=14, border_width=2, rivets=True
        )
        self.screen.blit(
            self._font_title.render("MODE TEST SANDBOX — SÉLECTION D'ÂGE", True, GOLD),
            (panel_x + 28, panel_y + 22),
        )
        self.screen.blit(
            self._font_body.render(
                "Or & XP illimités · Sort chargé en permanence · Bot Miroir (J2 reproduit toutes les actions de J1)",
                True,
                TEXT,
            ),
            (panel_x + 28, panel_y + 58),
        )
        ai_connected = self._agent.ai_connected
        ai_col = GREEN_OK if ai_connected else AMBER_WAIT
        ai_txt = (
            "Bot Miroir (EnemyAIAgent --mirror) connecté sur le bus"
            if ai_connected
            else "En attente du Bot Miroir (EnemyAIAgent --mirror)..."
        )
        pygame.draw.circle(self.screen, ai_col, (panel_x + 36, panel_y + 96), 5)
        self.screen.blit(self._font_small.render(ai_txt, True, ai_col), (panel_x + 48, panel_y + 88))

        ages_by_level = {
            int(a["level"]): a for a in self._agent.ages_config
        }
        for a_rect, age_lvl in self.menu_test_age_buttons:
            is_sel = self._selected_test_age == age_lvl
            hov = a_rect.collidepoint(mouse_pos)
            self._draw_ornate_panel(
                self.screen,
                a_rect,
                (58, 92, 142) if is_sel else (CARD_HOVER if hov else CARD),
                (34, 58, 96) if is_sel else (CARD_HOVER_BOT if hov else CARD_BOT),
                GOLD if is_sel else BORDER_BRIGHT,
                radius=10,
                border_width=2 if is_sel else 1,
                glow_col=P1_BLUE if is_sel else None,
            )
            age_cfg = ages_by_level.get(age_lvl, {})
            age_name = str(age_cfg.get("name", f"Âge {age_lvl}"))
            hdv_sp = self._get_scaled_sprite(f"hdv_age_{age_lvl}_p{self._agent.player_id}", 82)
            if hdv_sp is not None:
                self.screen.blit(hdv_sp, hdv_sp.get_rect(center=(a_rect.centerx, a_rect.y + 62)))
            lbl_lvl = self._font_body_bold.render(f"ÂGE {age_lvl}", True, GOLD if is_sel else TEXT)
            self.screen.blit(lbl_lvl, lbl_lvl.get_rect(center=(a_rect.centerx, a_rect.y + 122)))
            lbl_name = self._font_small.render(age_name[:20], True, TEXT if is_sel else MUTED)
            self.screen.blit(lbl_name, lbl_name.get_rect(center=(a_rect.centerx, a_rect.y + 146)))

        sel_name = str(ages_by_level.get(self._selected_test_age, {}).get("name", f"Âge {self._selected_test_age}"))
        hov_start = self.menu_test_start_btn_rect.collidepoint(mouse_pos)
        self._draw_metallic_button(
            self.screen,
            self.menu_test_start_btn_rect,
            (86, 208, 146),
            (46, 152, 98),
            GREEN_GLOW,
            f"Lancer en Âge {self._selected_test_age} — {sel_name}",
            self._font_heading,
            (12, 18, 26),
            hovered=hov_start,
            radius=10,
            border_width=2,
        )

    def _draw_menu_audio_panel(self, mouse_pos: tuple[int, int]) -> None:
        ap = self.menu_audio_panel_rect
        self._draw_ornate_panel(
            self.screen, ap, PANEL, PANEL_BOT, BORDER_BRIGHT, radius=14, border_width=2, rivets=True
        )
        audio_title = self._font_heading.render("Paramètres Audio", True, GOLD)
        audio_sub = self._font_small.render(
            "Bande-son Age of War & effets de combat MP3 (raccourci Mute : [M])",
            True,
            MUTED,
        )
        self.screen.blit(audio_title, (ap.x + 28, ap.y + 16))
        self.screen.blit(audio_sub, (ap.x + 210, ap.y + 19))

        audio_rows = [
            (
                "Musique",
                self._music.music_enabled,
                self._music.music_volume,
                self.menu_music_toggle_rect,
                self.menu_music_vol_down_rect,
                self.menu_music_slider_rect,
                self.menu_music_vol_up_rect,
                P1_BLUE,
            ),
            (
                "Effets Sonores",
                self._music.sfx_enabled,
                self._music.sfx_volume,
                self.menu_sfx_toggle_rect,
                self.menu_sfx_vol_down_rect,
                self.menu_sfx_slider_rect,
                self.menu_sfx_vol_up_rect,
                GOLD,
            ),
        ]
        for label, is_on, vol, tog_r, dn_r, sld_r, up_r, accent in audio_rows:
            lbl_s = self._font_body_bold.render(label, True, TEXT)
            self.screen.blit(lbl_s, (ap.x + 28, tog_r.y + 8))

            tog_col = GREEN_OK if is_on else RED_ERR
            self._draw_metallic_button(
                self.screen,
                tog_r,
                CARD,
                CARD_BOT,
                tog_col,
                "ON" if is_on else "OFF",
                self._font_body_bold,
                tog_col,
                hovered=tog_r.collidepoint(mouse_pos),
                radius=8,
                border_width=2,
            )

            for btn_r, sym in ((dn_r, "-"), (up_r, "+")):
                self._draw_metallic_button(
                    self.screen,
                    btn_r,
                    CARD,
                    CARD_BOT,
                    BORDER_BRIGHT,
                    sym,
                    self._font_heading,
                    TEXT,
                    hovered=btn_r.collidepoint(mouse_pos),
                    radius=8,
                )

            pygame.draw.rect(self.screen, (14, 20, 30), sld_r, border_radius=8)
            pygame.draw.rect(self.screen, BORDER, sld_r, width=1, border_radius=8)
            fill_w = max(0, int(round(sld_r.w * vol)))
            if fill_w > 0:
                pygame.draw.rect(
                    self.screen,
                    accent if (is_on and not self._music.muted) else MUTED,
                    (sld_r.x + 1, sld_r.y + 1, max(2, fill_w - 2), sld_r.h - 2),
                    border_radius=7,
                )
            knob_x = sld_r.x + fill_w
            pygame.draw.circle(self.screen, GOLD, (knob_x, sld_r.centery), 10)
            pygame.draw.circle(self.screen, accent, (knob_x, sld_r.centery), 10, width=2)

            pct_s = self._font_heading.render(f"{int(round(vol * 100))}%", True, TEXT)
            self.screen.blit(pct_s, (up_r.right + 18, tog_r.y + 6))

        # Bouton Son [M] accessible en haut à droite même depuis le menu
        muted = self._music.muted
        self._draw_ornate_panel(
            self.screen,
            self.mute_rect,
            (92, 64, 36) if not muted else (66, 36, 36),
            (58, 40, 24) if not muted else (42, 24, 24),
            RED_ERR if muted else BORDER_BRIGHT,
            radius=8,
        )
        self._draw_speaker_icon(
            self.mute_rect.x + 17, self.mute_rect.centery, muted, GOLD if not muted else MUTED
        )
        mute_txt = self._font_small.render("[M] " + ("Muet" if muted else "Son"), True, TEXT)
        self.screen.blit(mute_txt, (self.mute_rect.x + 33, self.mute_rect.y + 11))

    def _draw_match_end_overlay(self, summary: dict[str, Any]) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 14, 22, 200))
        self.screen.blit(overlay, (0, 0))

        card = pygame.Rect(WIDTH // 2 - 265, HEIGHT // 2 - 190, 530, 380)
        is_victory = bool(summary["is_victory"])
        accent = GREEN_GLOW if is_victory else RED_ERR
        self._draw_ornate_panel(
            self.screen, card, PANEL, PANEL_BOT, accent, radius=14, border_width=3, glow_col=accent, rivets=True
        )

        title_txt = "VICTOIRE !" if is_victory else "DÉFAITE"
        title_s = self._font_big_stat.render(title_txt, True, accent)
        self.screen.blit(
            title_s, title_s.get_rect(center=(card.centerx, card.y + 42))
        )

        elapsed = int(summary["elapsed_sec"])
        mins, secs = elapsed // 60, elapsed % 60
        sub_s = self._font_heading.render(
            f"Vainqueur : Joueur {summary['winner']} | Durée : {mins:02d}:{secs:02d}",
            True,
            GOLD,
        )
        self.screen.blit(sub_s, sub_s.get_rect(center=(card.centerx, card.y + 82)))

        rows = [
            ("Temps écoulé", f"{mins:02d}:{secs:02d}"),
            ("Clics effectués", f"{_fmt_number(summary['total_clicks'])}"),
            ("Troupes déployées", f"{_fmt_number(summary['troops_deployed'])}"),
            ("Âge atteint", f"Âge {summary['age_reached']} — {summary['age_name']}"),
        ]
        y_pos = card.y + 124
        for label, value in rows:
            row_rect = pygame.Rect(card.x + 28, y_pos, card.w - 56, 36)
            self._draw_ornate_panel(self.screen, row_rect, CARD, CARD_BOT, BORDER, radius=8)
            lbl_s = self._font_body.render(label, True, MUTED)
            val_s = self._font_heading.render(value, True, TEXT)
            self.screen.blit(lbl_s, (row_rect.x + 14, row_rect.y + 9))
            self.screen.blit(
                val_s, (row_rect.right - val_s.get_width() - 14, row_rect.y + 7)
            )
            y_pos += 44

        hover = self.play_again_rect.collidepoint(pygame.mouse.get_pos())
        self._draw_metallic_button(
            self.screen,
            self.play_again_rect,
            (86, 212, 150),
            (46, 154, 100),
            GREEN_GLOW,
            "[R] Rejouer (Reset)",
            self._font_heading,
            (14, 18, 26),
            hovered=hover,
            radius=9,
            border_width=2,
        )

    def render(self) -> None:
        state = self._agent.get_resources_state()
        world = self._agent.get_world_state()
        self.screen.fill(BG)
        self._draw_header(state)
        self._draw_minimap_banner(world)
        self._draw_left_panel(state)
        self._draw_shop_panel(state)
        self._draw_footer(state)
        summary = self._agent.get_match_summary()
        if summary["is_finished"] and not self._show_menu:
            self._draw_match_end_overlay(summary)
        if self._show_menu:
            self._draw_welcome_menu()
        pygame.display.flip()

    def step(self) -> None:
        dt = self.clock.tick(FPS) / 1000.0
        self.process_events()
        self.update(dt)
        self.render()

    def close(self) -> None:
        self._music.stop()
        pygame.quit()
