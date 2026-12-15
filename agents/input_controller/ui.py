#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  ui.py
#  InputController
#  Clash of Clicks — Interface Joueur Pygame complète (Polish UX & Gameplay)
#

from __future__ import annotations

import math
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pygame

from audio import EpicMusicPlayer

if TYPE_CHECKING:
    from InputController import InputController

WIDTH = 1280
HEIGHT = 880
FPS = 60

# Palette médiévale épique cohérente (Ardoise sombre / Or royal / Émeraude)
BG = (15, 20, 30)
PANEL = (24, 31, 46)
PANEL_ALT = (30, 38, 56)
CARD = (37, 46, 68)
CARD_HOVER = (51, 63, 92)
BORDER = (72, 86, 118)
BORDER_BRIGHT = (108, 128, 172)
GOLD = (247, 201, 72)
GOLD_DARK = (182, 132, 30)
WOOD = (128, 76, 38)
WOOD_LIGHT = (164, 102, 54)
BLUE_XP = (86, 182, 255)
P1_BLUE = (66, 165, 245)
P2_RED = (239, 83, 80)
GREEN_OK = (67, 191, 135)
AMBER_WAIT = (245, 170, 40)
RED_ERR = (235, 87, 87)
PURPLE_SPELL = (171, 104, 240)
LOCKED = (46, 52, 68)
TEXT = (242, 246, 255)
MUTED = (158, 170, 194)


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


def _detect_local_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def _encode_room_code(ip: str) -> str:
    try:
        h = socket.inet_aton(ip).hex().upper()
        return f"{h[:4]}-{h[4:]}"
    except OSError:
        return ip


class ClickerUI:
    """Interface Pygame complète : Accueil 1J/2J, Mon Village, Mini-map, Clicker & Boutique."""

    def __init__(
        self,
        agent: InputController,
        show_menu: bool = False,
        port: int = 5670,
        device: str = "en0",
        broker: str | None = None,
        enable_audio: bool | None = None,
    ) -> None:
        self._agent = agent
        self._show_menu = bool(show_menu)
        self._port = int(port)
        self._device = str(device)
        self._broker = broker
        self._lan_ip = _detect_local_ip()
        self._room_code = _encode_room_code(self._lan_ip)
        self._selected_mode = "solo" if self._agent.player_id == 1 else "lan"
        self._selected_difficulty = "medium"
        self._lobby_state: str = (
            "joining" if (self._agent.player_id == 2 and self._broker) else "menu"
        )
        self._countdown_timer: float = 0.0
        self._last_countdown_int: int = 0
        self.lobby_cancel_btn_rect = pygame.Rect(WIDTH // 2 - 120, HEIGHT // 2 + 125, 240, 44)

        pygame.init()
        pygame.font.init()

        info = pygame.display.Info()
        win_w, win_h = WIDTH, HEIGHT
        if info.current_w > 0 and info.current_h > 0:
            max_w = max(640, info.current_w - 80)
            max_h = max(480, info.current_h - 110)
            scale = min(1.0, max_w / WIDTH, max_h / HEIGHT)
            win_w = max(640, int(round(WIDTH * scale)))
            win_h = max(480, int(round(HEIGHT * scale)))

        self._window = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
        self.screen = pygame.Surface((WIDTH, HEIGHT))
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
        self._font_countdown = pygame.font.SysFont("sans", 92, bold=True)
        self._font_code = pygame.font.SysFont("sans", 38, bold=True)

        self._music = EpicMusicPlayer(enabled=enable_audio)
        self._music.start()

        self._sprite_cache: dict[str, pygame.Surface] = {}
        self._scaled_sprite_cache: dict[tuple[str, int], pygame.Surface] = {}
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

    def _load_village_sprites(self) -> None:
        sprites_dir = Path(__file__).resolve().parents[2] / "assets" / "sprites"
        if not sprites_dir.is_dir():
            return
        pid = self._agent.player_id
        suffix = f"_p{pid}"
        for png_path in sorted(sprites_dir.glob(f"*{suffix}.png")):
            stem = png_path.stem
            if not (stem.startswith("farm_") or stem.startswith("hdv_") or stem.startswith("turret_")):
                continue
            try:
                surf = pygame.image.load(str(png_path))
                if pygame.display.get_surface() is not None:
                    surf = surf.convert_alpha()
                self._sprite_cache[stem] = surf
            except (pygame.error, OSError):
                continue

    def _get_scaled_sprite(self, key: str, target_h: int) -> pygame.Surface | None:
        base_surf = self._sprite_cache.get(key)
        if base_surf is None or target_h <= 0:
            return None
        cache_key = (key, target_h)
        cached = self._scaled_sprite_cache.get(cache_key)
        if cached is not None:
            return cached
        bw, bh = base_surf.get_size()
        if bw <= 0 or bh <= 0:
            return None
        target_w = max(1, int(round(target_h * (bw / float(bh)))))
        try:
            scaled = pygame.transform.smoothscale(base_surf, (target_w, target_h))
        except pygame.error:
            scaled = pygame.transform.scale(base_surf, (target_w, target_h))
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
        for idx in range(4):
            tab_rect = pygame.Rect(236 + idx * 44, 472, 40, 24)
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
                for u_idx, unit_id in enumerate(units_in_branch[:4]):
                    t_rect = pygame.Rect(458 + u_idx * 200, row_y, 188, 108)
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

        # 3. Tourelles défensives : 3 slots + 4 boutons d'achat
        self.turret_slot_buttons.clear()
        for slot_idx in range(3):
            s_rect = pygame.Rect(col_x + slot_idx * 268, 730, 258, 36)
            self.turret_slot_buttons.append((s_rect, slot_idx))

        self.turret_buy_buttons.clear()
        for idx, cfg in enumerate(self._agent.turrets_config[:4]):
            b_rect = pygame.Rect(col_x + idx * 201, 772, 191, 50)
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
        self.menu_lan_btn_rect = pygame.Rect(
            right_card_x + 28, cards_y + card_h_menu - 72, card_w_menu - 56, 50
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
        troop_h = 64
        troop_gap = 8
        units = self._agent.get_units_for_age(age_level)
        for idx, cfg in enumerate(units[:3]):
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

    def _start_countdown(self) -> None:
        self._lobby_state = "countdown"
        self._countdown_timer = 3.2
        self._last_countdown_int = 4
        self._music.play_sfx("buy")

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        if self.mute_rect.collidepoint(pos):
            self._music.toggle_mute()
            return "toggle_mute"

        if self._show_menu:
            if self._lobby_state == "countdown":
                return "lobby:countdown"
            if self._lobby_state in ("hosting", "joining"):
                if self.lobby_cancel_btn_rect.collidepoint(pos):
                    self._lobby_state = "menu"
                    self._music.play_sfx("click")
                    return "lobby:cancel"
                return f"lobby:{self._lobby_state}"
            for d_rect, diff in self.menu_difficulty_buttons:
                if d_rect.collidepoint(pos):
                    self._selected_difficulty = diff
                    self._music.play_sfx("click")
                    return f"menu:difficulty:{diff}"
            if self.menu_solo_btn_rect.collidepoint(pos):
                self._selected_mode = "solo"
                self._lobby_state = "menu"
                self._show_menu = False
                self._agent.emit_game_paused(False)
                self._music.play_sfx("buy")
                return f"menu:start_solo:{self._selected_difficulty}"
            if self.menu_lan_btn_rect.collidepoint(pos):
                self._selected_mode = "lan"
                self._agent.emit_game_paused(True)
                if self._agent.player_id == 1:
                    if self._agent.p2_connected:
                        self._start_countdown()
                        return "menu:countdown_host"
                    self._lobby_state = "hosting"
                    self._music.play_sfx("click")
                    return "menu:hosting_wait"
                if self._agent.engine_connected:
                    self._start_countdown()
                    return "menu:countdown_join"
                self._lobby_state = "joining"
                self._music.play_sfx("click")
                return "menu:joining_wait"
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
                self._music.play_sfx("spell")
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
            tree_age_req = int(self._agent.troop_upgrades_config.get("age_required", 4))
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

    def _to_logical_pos(self, pos: tuple[int, int]) -> tuple[int, int]:
        """Convert window pixel coordinates to logical (WIDTH, HEIGHT) coordinates."""
        win_w, win_h = self._window.get_size()
        if win_w <= 0 or win_h <= 0:
            return pos
        lx = int(round(pos[0] * WIDTH / win_w))
        ly = int(round(pos[1] * HEIGHT / win_h))
        return (max(0, min(WIDTH - 1, lx)), max(0, min(HEIGHT - 1, ly)))

    def _mouse_pos(self) -> tuple[int, int]:
        """Return the current mouse position in logical coordinates."""
        return self._to_logical_pos(pygame.mouse.get_pos())

    def process_events(self) -> None:
        troop_hotkeys = (pygame.K_1, pygame.K_2, pygame.K_3)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.VIDEORESIZE:
                new_w = max(640, int(event.w))
                new_h = max(480, int(event.h))
                self._window = pygame.display.set_mode((new_w, new_h), pygame.RESIZABLE)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self._dragging_slider = None
            elif event.type == pygame.MOUSEMOTION and self._show_menu and self._dragging_slider:
                lx, _ = self._to_logical_pos(event.pos)
                self._apply_slider_pos(self._dragging_slider, lx)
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
                    if self._agent.emit_cast_spell() and charge >= 1.0 - 1e-6:
                        self._music.play_sfx("spell")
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
                logical_pos = self._to_logical_pos(event.pos)
                self._last_click_pos = logical_pos
                self.handle_click(logical_pos)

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
        own_unit_hps = {
            str(u["id"]): int(u.get("hp", 0))
            for u in units
            if int(u.get("owner", 0)) == pid and "id" in u
        }
        enemy_unit_ids = {
            str(u["id"])
            for u in units
            if int(u.get("owner", 0)) == enemy_id and "id" in u
        }
        enemy_spell_keys = {
            f"{sp.get('owner')}:{sp.get('id')}"
            for sp in world.get("active_spells", [])
            if isinstance(sp, dict) and int(sp.get("owner", 0)) == enemy_id
        }
        attack_ids = {
            str(a["id"])
            for a in world.get("attacks", [])
            if isinstance(a, dict) and "id" in a
        }
        status = str(world.get("match_status", "waiting"))

        if not self._world_sfx_initialized:
            self._world_sfx_initialized = True
            self._prev_own_base_hp = own_base_hp
            self._prev_own_unit_hps = own_unit_hps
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

        if attack_ids - self._prev_attack_ids:
            self._music.play_sfx("attack", cooldown_sec=0.25)

        # 2. Déploiement ennemi (nouvelle unité ou nouveau sort adverse)
        if (enemy_unit_ids - self._prev_enemy_unit_ids) or (
            enemy_spell_keys - self._prev_enemy_spell_keys
        ):
            self._music.play_sfx("enemy_deploy")

        # 3. Fin de partie (victoire / défaite)
        if status in ("p1_win", "p2_win") and self._prev_match_status_sfx != status:
            winner = 1 if status == "p1_win" else 2
            self._music.play_sfx("victory" if winner == pid else "defeat")

        self._prev_own_base_hp = own_base_hp
        self._prev_own_unit_hps = own_unit_hps
        self._prev_enemy_unit_ids = enemy_unit_ids
        self._prev_enemy_spell_keys = enemy_spell_keys
        self._prev_attack_ids = attack_ids
        self._prev_match_status_sfx = status

    def update(self, dt: float) -> None:
        self._anim_time += dt
        if self._show_menu:
            if self._lobby_state == "hosting" and self._agent.p2_connected:
                self._start_countdown()
            elif self._lobby_state == "joining" and self._agent.engine_connected:
                self._start_countdown()
            elif self._lobby_state == "countdown":
                self._countdown_timer -= dt
                cur_int = max(0, int(math.ceil(self._countdown_timer)))
                if cur_int != self._last_countdown_int and cur_int in (3, 2, 1):
                    self._last_countdown_int = cur_int
                    self._music.play_sfx("click")
                if self._countdown_timer <= 0.0:
                    self._lobby_state = "menu"
                    self._show_menu = False
                    if self._agent.player_id == 1:
                        self._agent.emit_reset_game()
                    self._agent.emit_game_paused(False)
                    self._music.play_sfx("age_up")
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
        self._draw_panel(self.screen, header_rect, PANEL, BORDER, radius=12)

        age_num = int(state.get("age", 1))
        age_name = self._agent.get_age_name(age_num)
        badge_rect = pygame.Rect(26, 16, 206, 52)
        pygame.draw.rect(self.screen, CARD, badge_rect, border_radius=9)
        pygame.draw.rect(
            self.screen,
            P1_BLUE if self._agent.player_id == 1 else P2_RED,
            badge_rect,
            width=1,
            border_radius=9,
        )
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

        stats = [
            ("OR", f"{gold_val}", GOLD, 246),
            ("OR / SEC", f"+{gps_val}/s", GREEN_OK, 408),
            ("OR / CLIC", f"+{gpc_val}", AMBER_WAIT, 566),
            ("XP", f"{xp_val}", BLUE_XP, 706),
        ]
        for label, value_str, color, x_pos in stats:
            lbl_s = self._font_tiny.render(label, True, MUTED)
            val_s = self._font_big_stat.render(value_str, True, color)
            self.screen.blit(lbl_s, (x_pos, 17))
            self.screen.blit(val_s, (x_pos, 34))

        # Pill Mode + Statut Économie
        connected = self._agent.economy_connected
        dot_color = GREEN_OK if connected else AMBER_WAIT
        diff_fr = {"easy": "Facile", "medium": "Moyen", "hard": "Difficile"}.get(
            self._selected_difficulty, "Moyen"
        )
        mode_lbl = f"1J ({diff_fr})" if self._selected_mode == "solo" else "2J LAN"
        pill = pygame.Rect(834, 21, 122, 38)
        pygame.draw.rect(self.screen, CARD, pill, border_radius=8)
        pygame.draw.rect(self.screen, BORDER, pill, width=1, border_radius=8)
        pygame.draw.circle(self.screen, dot_color, (847, 33), 5)
        conn_s = self._font_tiny.render("Éco OK" if connected else "Attente", True, MUTED)
        mode_s = self._font_small.render(mode_lbl, True, GOLD)
        self.screen.blit(conn_s, (857, 25))
        self.screen.blit(mode_s, (844, 41))

        mouse_pos = self._mouse_pos()

        # Bouton Mute [M]
        muted = self._music.muted
        hover_mute = self.mute_rect.collidepoint(mouse_pos)
        mute_bg = CARD_HOVER if hover_mute else CARD
        mute_bd = RED_ERR if muted else GREEN_OK
        pygame.draw.rect(self.screen, mute_bg, self.mute_rect, border_radius=8)
        pygame.draw.rect(self.screen, mute_bd, self.mute_rect, width=1, border_radius=8)
        self._draw_speaker_icon(
            self.mute_rect.x + 17, self.mute_rect.centery, muted, TEXT if not muted else MUTED
        )
        mute_txt = self._font_small.render("[M] " + ("Muet" if muted else "Son"), True, TEXT)
        self.screen.blit(mute_txt, (self.mute_rect.x + 33, self.mute_rect.y + 11))

        if self._lobby_state in ("hosting", "joining", "countdown"):
            self._draw_lobby_overlay(mouse_pos)

    def _draw_lobby_overlay(self, mouse_pos: tuple[int, int]) -> None:
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((6, 9, 16, 215))
        self.screen.blit(dim, (0, 0))

        box = pygame.Rect(WIDTH // 2 - 330, HEIGHT // 2 - 190, 660, 380)
        accent = GREEN_OK if self._lobby_state == "countdown" else GOLD
        self._draw_panel(self.screen, box, PANEL, accent, radius=18, border_width=3)

        dots = "." * (int(self._anim_time * 2.5) % 4)
        if self._lobby_state == "hosting":
            t_s = self._font_title.render(f"SALON HÔTE — EN ATTENTE DU JOUEUR 2{dots}", True, GOLD)
            self.screen.blit(t_s, t_s.get_rect(center=(box.centerx, box.y + 46)))

            code_box = pygame.Rect(box.centerx - 210, box.y + 92, 420, 86)
            pygame.draw.rect(self.screen, (14, 20, 32), code_box, border_radius=12)
            pygame.draw.rect(self.screen, GOLD, code_box, width=2, border_radius=12)
            c_lbl = self._font_small.render("CODE À DONNER À TON AMI", True, MUTED)
            c_val = self._font_code.render(self._room_code, True, GOLD)
            self.screen.blit(c_lbl, c_lbl.get_rect(center=(code_box.centerx, code_box.y + 20)))
            self.screen.blit(c_val, c_val.get_rect(center=(code_box.centerx, code_box.y + 56)))

            cmd_s = self._font_body_bold.render(
                f"python3 scripts/play.py join --connect {self._room_code}", True, GREEN_OK
            )
            ip_s = self._font_small.render(
                f"(IP directe : {self._lan_ip} — dès qu'il se connecte, le compte à rebours démarre !)",
                True,
                MUTED,
            )
            self.screen.blit(cmd_s, cmd_s.get_rect(center=(box.centerx, box.y + 216)))
            self.screen.blit(ip_s, ip_s.get_rect(center=(box.centerx, box.y + 246)))

            hov = self.lobby_cancel_btn_rect.collidepoint(mouse_pos)
            pygame.draw.rect(
                self.screen,
                CARD_HOVER if hov else CARD,
                self.lobby_cancel_btn_rect,
                border_radius=10,
            )
            pygame.draw.rect(self.screen, BORDER_BRIGHT, self.lobby_cancel_btn_rect, width=1, border_radius=10)
            btn_s = self._font_body_bold.render("Retour au menu", True, TEXT)
            self.screen.blit(btn_s, btn_s.get_rect(center=self.lobby_cancel_btn_rect.center))

        elif self._lobby_state == "joining":
            t_s = self._font_title.render(f"CONNEXION À L'HÔTE{dots}", True, BLUE_XP)
            self.screen.blit(t_s, t_s.get_rect(center=(box.centerx, box.y + 70)))
            target = self._broker or f"LAN port {self._port}"
            sub_s = self._font_heading.render(f"Hôte ciblé : {target}", True, GOLD)
            hint_s = self._font_body.render(
                "Le compte à rebours démarrera automatiquement dès la connexion !",
                True,
                MUTED,
            )
            self.screen.blit(sub_s, sub_s.get_rect(center=(box.centerx, box.y + 150)))
            self.screen.blit(hint_s, hint_s.get_rect(center=(box.centerx, box.y + 204)))

            hov = self.lobby_cancel_btn_rect.collidepoint(mouse_pos)
            pygame.draw.rect(
                self.screen,
                CARD_HOVER if hov else CARD,
                self.lobby_cancel_btn_rect,
                border_radius=10,
            )
            pygame.draw.rect(self.screen, BORDER_BRIGHT, self.lobby_cancel_btn_rect, width=1, border_radius=10)
            btn_s = self._font_body_bold.render("Retour au menu", True, TEXT)
            self.screen.blit(btn_s, btn_s.get_rect(center=self.lobby_cancel_btn_rect.center))

        elif self._lobby_state == "countdown":
            title_txt = (
                "JOUEUR 2 CONNECTÉ !" if self._agent.player_id == 1 else "CONNECTÉ À L'HÔTE !"
            )
            t_s = self._font_title.render(title_txt, True, GREEN_OK)
            self.screen.blit(t_s, t_s.get_rect(center=(box.centerx, box.y + 56)))

            sec = int(math.ceil(self._countdown_timer))
            num_txt = str(sec) if sec > 0 else "GO !"
            num_col = GOLD if sec > 0 else GREEN_OK
            num_s = self._font_countdown.render(num_txt, True, num_col)
            self.screen.blit(num_s, num_s.get_rect(center=(box.centerx, box.y + 190)))

            sub_s = self._font_heading.render(
                "Préparez vos clics ! La partie commence...", True, TEXT
            )
            self.screen.blit(sub_s, sub_s.get_rect(center=(box.centerx, box.y + 312)))

        # Bouton Menu
        hover_menu = self.menu_btn_rect.collidepoint(mouse_pos)
        pygame.draw.rect(
            self.screen, CARD_HOVER if hover_menu else CARD, self.menu_btn_rect, border_radius=8
        )
        pygame.draw.rect(self.screen, BORDER_BRIGHT, self.menu_btn_rect, width=1, border_radius=8)
        menu_s = self._font_body_bold.render("Menu", True, TEXT)
        self.screen.blit(menu_s, menu_s.get_rect(center=self.menu_btn_rect.center))

        # Bouton Reset
        hover_reset = self.reset_rect.collidepoint(mouse_pos)
        reset_bg = (168, 56, 56) if hover_reset else (130, 44, 44)
        pygame.draw.rect(self.screen, reset_bg, self.reset_rect, border_radius=8)
        pygame.draw.rect(self.screen, RED_ERR, self.reset_rect, width=1, border_radius=8)
        reset_s = self._font_body_bold.render("Reset", True, TEXT)
        self.screen.blit(reset_s, reset_s.get_rect(center=self.reset_rect.center))

    def _draw_minimap_banner(self, world: dict[str, Any]) -> None:
        rect = self.minimap_rect
        self._draw_panel(self.screen, rect, PANEL, BORDER, radius=12)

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
            status_col = AMBER_WAIT
        elif status == "waiting":
            status_txt = "MINI-MAP FRONT 1D — En attente du premier déploiement"
            status_col = MUTED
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

        st_surf = self._font_small.render(status_txt, True, status_col)
        self.screen.blit(
            st_surf, st_surf.get_rect(center=(rect.centerx, rect.y + 14))
        )

        bar_w = 190
        bar_h = 12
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
        pygame.draw.rect(self.screen, (18, 22, 32), p1_bg, border_radius=4)
        p1_fill_w = max(0, int(round(bar_w * min(1.0, p1_hp / p1_max))))
        if p1_fill_w > 0:
            pygame.draw.rect(
                self.screen, P1_BLUE, (p1_bg.x, p1_bg.y, p1_fill_w, bar_h), border_radius=4
            )

        p2_lbl = self._font_small.render(
            f"{p2_tag} Â{p2.get('age', 1)} — {p2_hp}/{p2_max}", True, P2_RED
        )
        self.screen.blit(p2_lbl, (rect.right - p2_lbl.get_width() - 16, rect.y + 24))
        p2_bg = pygame.Rect(rect.right - bar_w - 16, rect.y + 44, bar_w, bar_h)
        pygame.draw.rect(self.screen, (18, 22, 32), p2_bg, border_radius=4)
        p2_fill_w = max(0, int(round(bar_w * min(1.0, p2_hp / p2_max))))
        if p2_fill_w > 0:
            pygame.draw.rect(
                self.screen, P2_RED, (p2_bg.x, p2_bg.y, p2_fill_w, bar_h), border_radius=4
            )

        track_left = p1_bg.right + 28
        track_right = p2_bg.left - 28
        track_w = max(60, track_right - track_left)
        track_y = rect.y + 49
        track_col = PURPLE_SPELL if active_spells else (52, 62, 86)
        track_rect = pygame.Rect(track_left, track_y - 3, track_w, 6)
        pygame.draw.rect(self.screen, track_col, track_rect, border_radius=3)

        pygame.draw.circle(self.screen, P1_BLUE, (track_left, track_y), 5)
        pygame.draw.circle(self.screen, P2_RED, (track_right, track_y), 5)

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
            u_type = str(unit.get("type", "barbare"))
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

    def _draw_unit_badge_icon(self, cx: int, cy: int, unit_id: str, swatch: tuple[int, int, int], cfg: dict[str, Any]) -> None:
        pygame.draw.circle(self.screen, (22, 28, 42), (cx, cy), 15)
        if unit_id in ("geant", "pekka", "golem", "chevalier", "barbare"):
            size = 16 if unit_id in ("geant", "pekka", "golem") else 13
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
        self._draw_panel(self.screen, panel_rect, PANEL, BORDER, radius=12)

        title_s = self._font_heading.render("Récolte Active", True, GOLD)
        self.screen.blit(title_s, (30, 174))
        hint_s = self._font_small.render(
            "Cliquez sur le coffre (ou touche Espace)", True, MUTED
        )
        self.screen.blit(hint_s, (30, 192))

        mouse_pos = self._mouse_pos()
        hovered = self.chest_rect.collidepoint(mouse_pos)
        scale_offset = int(round(self._chest_pulse * 8))
        draw_rect = self.chest_rect.inflate(
            (6 if hovered else 0) - scale_offset,
            (6 if hovered else 0) - scale_offset,
        )

        # Halo doux derrière le coffre
        halo_r = pygame.Rect(draw_rect.x - 10, draw_rect.y - 6, draw_rect.w + 20, draw_rect.h + 12)
        pygame.draw.ellipse(self.screen, (34, 40, 58), halo_r)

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
        pygame.draw.rect(
            self.screen,
            GOLD_DARK,
            pygame.Rect(draw_rect.x + 24, draw_rect.y + 6, 14, draw_rect.h - 8),
            border_radius=4,
        )
        pygame.draw.rect(
            self.screen,
            GOLD_DARK,
            pygame.Rect(draw_rect.right - 38, draw_rect.y + 6, 14, draw_rect.h - 8),
            border_radius=4,
        )
        pygame.draw.rect(
            self.screen,
            GOLD,
            pygame.Rect(draw_rect.x - 4, draw_rect.y + 34, draw_rect.w + 8, 9),
            border_radius=4,
        )
        lock_rect = pygame.Rect(draw_rect.centerx - 12, draw_rect.y + 28, 24, 28)
        pygame.draw.rect(self.screen, GOLD, lock_rect, border_radius=5)
        border_col = GOLD if hovered else GOLD_DARK
        pygame.draw.rect(self.screen, border_col, body_rect, width=2, border_radius=10)
        pygame.draw.rect(self.screen, border_col, lid_rect, width=2, border_radius=12)

        gpc = state.get("gold_per_click", 1)
        chest_lbl = self._font_heading.render(f"+{gpc} Or / clic", True, GOLD)
        self.screen.blit(
            chest_lbl, chest_lbl.get_rect(center=(draw_rect.centerx, draw_rect.bottom + 15))
        )
        clicks_s = self._font_small.render(
            f"Clics session : {self._agent.total_clicks}", True, MUTED
        )
        self.screen.blit(
            clicks_s, clicks_s.get_rect(center=(draw_rect.centerx, draw_rect.bottom + 34))
        )

        # Bouton Passer à l'Âge supérieur
        gold = float(state.get("gold", 0))
        xp = int(state.get("xp", 0))
        current_age = int(state.get("age", 1))
        next_age = self._agent.get_next_age_config(current_age)
        if next_age is None:
            pygame.draw.rect(self.screen, LOCKED, self.age_upgrade_rect, border_radius=9)
            pygame.draw.rect(self.screen, GOLD_DARK, self.age_upgrade_rect, width=1, border_radius=9)
            t1 = self._font_body_bold.render("ÂGE MAXIMUM", True, GOLD)
            t2 = self._font_small.render("Forteresse Légendaire", True, MUTED)
        else:
            req_g = int(next_age["upgrade_cost_gold"])
            req_x = int(next_age["upgrade_cost_xp"])
            can_up = gold >= req_g and xp >= req_x
            bg_age = CARD_HOVER if self.age_upgrade_rect.collidepoint(mouse_pos) else CARD
            bd_age = GREEN_OK if can_up else BORDER
            pygame.draw.rect(self.screen, bg_age, self.age_upgrade_rect, border_radius=9)
            pygame.draw.rect(
                self.screen, bd_age, self.age_upgrade_rect, width=2 if can_up else 1, border_radius=9
            )
            t1 = self._font_body_bold.render(f"[U] Âge {next_age['level']}", True, TEXT)
            t2 = self._font_small.render(
                f"{_fmt_number(req_g)} Or | {req_x} XP",
                True,
                GREEN_OK if can_up else AMBER_WAIT,
            )
        self.screen.blit(t1, (self.age_upgrade_rect.x + 10, self.age_upgrade_rect.y + 10))
        self.screen.blit(t2, (self.age_upgrade_rect.x + 10, self.age_upgrade_rect.y + 34))

        # Bouton Sort Ultime + jauge de cooldown
        spell_cfg = self._agent.get_active_spell(current_age)
        charge = max(0.0, min(1.0, float(state.get("spell_charge", 0.0))))
        ready = charge >= 1.0 - 1e-6 and spell_cfg is not None
        sp_bg = (68, 42, 108) if ready else CARD
        sp_bd = PURPLE_SPELL if ready else BORDER
        pygame.draw.rect(self.screen, sp_bg, self.spell_rect, border_radius=9)
        pygame.draw.rect(self.screen, sp_bd, self.spell_rect, width=2 if ready else 1, border_radius=9)
        sp_name = str(spell_cfg["name"]) if spell_cfg else "Sort"
        sp_lbl = self._font_body_bold.render(f"[S] {sp_name}", True, TEXT)
        self.screen.blit(sp_lbl, (self.spell_rect.x + 10, self.spell_rect.y + 8))

        gauge_bg = pygame.Rect(
            self.spell_rect.x + 10, self.spell_rect.y + 34, self.spell_rect.w - 20, 14
        )
        pygame.draw.rect(self.screen, (18, 22, 34), gauge_bg, border_radius=5)
        fill_w = int(round(gauge_bg.w * charge))
        if fill_w > 0:
            pygame.draw.rect(
                self.screen,
                GREEN_OK if ready else PURPLE_SPELL,
                (gauge_bg.x, gauge_bg.y, fill_w, gauge_bg.h),
                border_radius=5,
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
            t_bg = P1_BLUE if selected_tab else (CARD if unlocked_tab else LOCKED)
            t_col = (16, 20, 28) if selected_tab else (TEXT if unlocked_tab else MUTED)
            pygame.draw.rect(self.screen, t_bg, tab_rect, border_radius=6)
            pygame.draw.rect(self.screen, BORDER, tab_rect, width=1, border_radius=6)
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

            bg = (CARD_HOVER if btn_hover else CARD) if (unlocked and not army_full) else LOCKED
            border = RED_ERR if (unlocked and army_full) else (GREEN_OK if affordable else BORDER)
            pygame.draw.rect(self.screen, bg, rect, border_radius=10)
            pygame.draw.rect(self.screen, border, rect, width=2 if (affordable or army_full) else 1, border_radius=10)

            swatch = _hex_to_rgb(str(cfg.get("shape_color", "#FFB300")), GOLD)
            self._draw_unit_badge_icon(rect.x + 24, rect.centery, unit_id, swatch, cfg)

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
                    f"Armée pleine ({unit_cnt}/{unit_max})", True, RED_ERR
                )
            else:
                cost_s = self._font_body_bold.render(
                    f"{_fmt_number(cost)} Or", True, GOLD if affordable else RED_ERR
                )
            self.screen.blit(name_s, (rect.x + 48, rect.y + 9))
            self.screen.blit(stats_s, (rect.x + 48, rect.y + 34))
            self.screen.blit(cost_s, (rect.right - cost_s.get_width() - 14, rect.y + 20))

        # Encart Chat Arène (messages adversaires sur le Whiteboard)
        chat_rect = pygame.Rect(30, 718, 382, 100)
        pygame.draw.rect(self.screen, PANEL_ALT, chat_rect, border_radius=9)
        pygame.draw.rect(self.screen, BORDER, chat_rect, width=1, border_radius=9)
        chat_hdr = self._font_small.render(
            "Chat Arène ([T] écrire, Entrée envoyer)",
            True,
            GREEN_OK if self._chat_sent_flash > 0.0 else GOLD,
        )
        self.screen.blit(chat_hdr, (chat_rect.x + 10, chat_rect.y + 5))

        pygame.draw.rect(
            self.screen,
            (18, 24, 38) if self._chat_focused else CARD,
            self.chat_input_rect,
            border_radius=6,
        )
        pygame.draw.rect(
            self.screen,
            P1_BLUE if self._chat_focused else BORDER,
            self.chat_input_rect,
            width=2 if self._chat_focused else 1,
            border_radius=6,
        )
        display_txt = self._chat_text
        if self._chat_focused and int(self._anim_time * 2) % 2 == 0:
            display_txt += "|"
        if not self._chat_text and not self._chat_focused:
            txt_surf = self._font_small.render("Message pour le Whiteboard...", True, MUTED)
        else:
            txt_surf = self._font_small.render(display_txt[-34:], True, TEXT)
        self.screen.blit(txt_surf, (self.chat_input_rect.x + 8, self.chat_input_rect.y + 6))

        send_hov = self.chat_send_rect.collidepoint(mouse_pos)
        pygame.draw.rect(
            self.screen,
            (76, 178, 255) if send_hov else P1_BLUE,
            self.chat_send_rect,
            border_radius=6,
        )
        send_s = self._font_small.render("Envoyer", True, (12, 18, 28))
        self.screen.blit(send_s, send_s.get_rect(center=self.chat_send_rect.center))

        for q_rect, q_lbl in self.quick_chat_buttons:
            q_hov = q_rect.collidepoint(mouse_pos)
            pygame.draw.rect(
                self.screen, CARD_HOVER if q_hov else CARD, q_rect, border_radius=6
            )
            pygame.draw.rect(self.screen, BORDER_BRIGHT, q_rect, width=1, border_radius=6)
            q_s = self._font_tiny.render(q_lbl, True, TEXT)
            self.screen.blit(q_s, q_s.get_rect(center=q_rect.center))

        for p in self._particles:
            p_surf = self._font_heading.render(p.text, True, GOLD)
            self.screen.blit(p_surf, p_surf.get_rect(center=(int(p.x), int(p.y))))

    def _draw_village_diorama(self, state: dict[str, Any]) -> None:
        v_rect = self.village_rect
        pygame.draw.rect(self.screen, (16, 24, 38), v_rect, border_radius=11)

        # Ciel nocturne étoilé + montagnes lointaines + prairie 2.5D
        sky_rect = pygame.Rect(v_rect.x + 2, v_rect.y + 2, v_rect.w - 4, 88)
        horizon_rect = pygame.Rect(v_rect.x + 2, v_rect.y + 52, v_rect.w - 4, 38)
        grass_rect = pygame.Rect(v_rect.x + 2, v_rect.y + 88, v_rect.w - 4, v_rect.h - 90)
        pygame.draw.rect(self.screen, (20, 34, 58), sky_rect, border_top_left_radius=10, border_top_right_radius=10)
        pygame.draw.rect(self.screen, (30, 50, 82), horizon_rect)
        # Chaîne de collines en arrière-plan
        hill_pts = [
            (v_rect.x + 4, v_rect.y + 90),
            (v_rect.x + 90, v_rect.y + 62),
            (v_rect.x + 190, v_rect.y + 80),
            (v_rect.x + 310, v_rect.y + 56),
            (v_rect.x + 440, v_rect.y + 78),
            (v_rect.x + 590, v_rect.y + 58),
            (v_rect.x + 710, v_rect.y + 76),
            (v_rect.right - 4, v_rect.y + 64),
            (v_rect.right - 4, v_rect.y + 90),
        ]
        pygame.draw.polygon(self.screen, (26, 46, 70), hill_pts)
        pygame.draw.rect(self.screen, (34, 74, 48), grass_rect, border_bottom_left_radius=10, border_bottom_right_radius=10)
        pygame.draw.rect(self.screen, (42, 88, 56), pygame.Rect(v_rect.x + 4, v_rect.y + 88, v_rect.w - 8, 12))
        # Chemin pavé du village
        pygame.draw.rect(self.screen, (88, 78, 66), pygame.Rect(v_rect.x + 18, v_rect.y + 114, v_rect.w - 36, 12), border_radius=5)
        pygame.draw.rect(self.screen, (112, 100, 84), pygame.Rect(v_rect.x + 18, v_rect.y + 114, v_rect.w - 36, 4), border_radius=3)

        # Titre & niveau village
        age_lvl = max(1, min(4, int(state.get("age", 1))))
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
        self.screen.blit(v_title, (v_rect.x + 12, v_rect.y + 6))
        self.screen.blit(v_sub, (v_rect.right - v_sub.get_width() - 12, v_rect.y + 8))

        # 1. Dessin du HDV HD à gauche du diorama (sprite HD + tourelles ou repli 2.5D)
        hdv_x = v_rect.x + 30
        ground_y = v_rect.y + 118
        age_cfg = next((a for a in self._agent.ages_config if int(a["level"]) == age_lvl), {})
        hdv_col = _hex_to_rgb(str(age_cfg.get("theme_color", "#8D6E63")), WOOD_LIGHT)
        team_col = P1_BLUE if self._agent.player_id == 1 else P2_RED
        pid = self._agent.player_id

        hdv_sprite = self._get_scaled_sprite(f"hdv_age_{age_lvl}_p{pid}", 94)
        if hdv_sprite is not None:
            pygame.draw.ellipse(self.screen, (20, 44, 30), pygame.Rect(hdv_x + 4, ground_y - 6, hdv_sprite.get_width() - 8, 12))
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
                t_spr = self._get_scaled_sprite(f"turret_{t_id}_p{pid}", 30)
                tx = hdv_x + t_idx * 28
                ty = ground_y - 34
                if t_spr is not None:
                    self.screen.blit(t_spr, (tx, ty))
                else:
                    pygame.draw.rect(self.screen, (88, 102, 124), pygame.Rect(tx, ty + 14, 12, 14), border_radius=2)
                    pygame.draw.circle(self.screen, GOLD, (tx + 6, ty + 14), 4)

        hdv_tag = self._font_tiny.render(f"HDV Â{age_lvl}", True, TEXT)
        self.screen.blit(hdv_tag, hdv_tag.get_rect(center=(hdv_center_x, ground_y + 18)))

        # 2. Dessin des 6 parcelles de bâtiments de farm / mines avec sprites HD ombrés
        farm_list = self._agent.farm_buildings_config
        slot_start_x = v_rect.x + 154
        slot_step = 104
        for idx, cfg in enumerate(farm_list[:6]):
            b_id = str(cfg["id"])
            lvl = int(buildings_map.get(b_id, 0))
            bx = slot_start_x + idx * slot_step
            cx = bx + 44

            # Socle parcelle 2.5D
            plot_rect = pygame.Rect(bx + 6, ground_y - 6, 76, 13)
            pygame.draw.ellipse(
                self.screen, (52, 98, 60) if lvl > 0 else (38, 56, 48), plot_rect
            )
            pygame.draw.ellipse(
                self.screen, GOLD_DARK if lvl > 0 else (64, 86, 78), plot_rect, width=1
            )

            if lvl <= 0:
                # Emplacement constructible avec silhouette fantôme du sprite
                ghost = self._get_scaled_sprite(f"farm_{b_id}_p{pid}", 52)
                if ghost is not None:
                    g_copy = ghost.copy()
                    g_copy.set_alpha(58)
                    self.screen.blit(g_copy, (cx - g_copy.get_width() // 2, ground_y - g_copy.get_height() + 4))
                else:
                    empty_r = pygame.Rect(bx + 16, ground_y - 34, 52, 30)
                    pygame.draw.rect(self.screen, (32, 48, 44), empty_r, width=1, border_radius=6)
                short_name = str(cfg["name"]).split()[0][:9]
                s_lbl = self._font_tiny.render(short_name, True, (152, 174, 166))
                self.screen.blit(s_lbl, s_lbl.get_rect(center=(cx, ground_y + 18)))
                continue

            # Tier visuel (1 = niv 1-2, 2 = niv 3-5, 3 = niv 6+)
            tier = 3 if lvl >= 6 else (2 if lvl >= 3 else 1)
            self._draw_farm_building_sprite(b_id, cx, ground_y, tier)

            # Badge de niveau + étoiles de palier
            stars = "★" * tier
            lvl_bg = pygame.Rect(cx - 24, ground_y + 9, 48, 17)
            pygame.draw.rect(self.screen, GOLD if tier >= 2 else CARD, lvl_bg, border_radius=6)
            pygame.draw.rect(self.screen, GOLD_DARK, lvl_bg, width=1, border_radius=6)
            lvl_s = self._font_tiny.render(
                f"x{lvl} {stars}", True, (18, 22, 30) if tier >= 2 else GOLD
            )
            self.screen.blit(lvl_s, lvl_s.get_rect(center=lvl_bg.center))

        pygame.draw.rect(self.screen, BORDER_BRIGHT, v_rect, width=1, border_radius=11)

    def _draw_farm_building_sprite(self, building_id: str, cx: int, ground_y: int, tier: int) -> None:
        pid = self._agent.player_id
        target_h = 58 + (tier - 1) * 7
        spr = self._get_scaled_sprite(f"farm_{building_id}_p{pid}", target_h)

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
            b_units = [str(u) for u in branch.get("units", [])[:4]]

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

                bg = CARD_HOVER if hovered else CARD
                border = GOLD if is_max else (GREEN_OK if affordable else b_col)
                pygame.draw.rect(self.screen, bg, rect, border_radius=9)
                pygame.draw.rect(
                    self.screen,
                    border,
                    rect,
                    width=2 if (affordable or is_max) else 1,
                    border_radius=9,
                )

                swatch = _hex_to_rgb(str(cfg.get("shape_color", "#FFB300")), b_col)
                self._draw_unit_badge_icon(rect.x + 20, rect.y + 22, unit_id, swatch, cfg)

                u_name = self._font_body_bold.render(
                    str(cfg.get("name", unit_id))[:15], True, TEXT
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
                        f"Amél. : {_fmt_number(cost)} Or",
                        True,
                        GREEN_OK if affordable else RED_ERR,
                    )
                self.screen.blit(u_name, (rect.x + 38, rect.y + 10))
                self.screen.blit(lvl_s, (rect.x + 12, rect.y + 38))
                self.screen.blit(stats_s, (rect.x + 12, rect.y + 60))
                self.screen.blit(cost_s, (rect.x + 12, rect.y + 82))

    def _draw_shop_panel(self, state: dict[str, Any]) -> None:
        panel_rect = pygame.Rect(442, 164, WIDTH - 458, 664)
        self._draw_panel(self.screen, panel_rect, PANEL, BORDER, radius=12)

        self._draw_village_diorama(state)

        gold = float(state.get("gold", 0))
        current_age = int(state.get("age", 1))
        mouse_pos = self._mouse_pos()
        tree_age_req = int(self._agent.troop_upgrades_config.get("age_required", 4))
        tree_unlocked = current_age >= tree_age_req
        if not tree_unlocked and self._right_tab == "tree":
            self._right_tab = "shop"

        # Onglets Boutique / Arbre Troupes (Âge 4)
        for t_rect, t_id, t_lbl, enabled in (
            (self.tab_shop_rect, "shop", "Boutique", True),
            (
                self.tab_tree_rect,
                "tree",
                "Arbre Troupes (Âge 4)" if tree_unlocked else "Arbre Troupes (Âge 4 requis)",
                tree_unlocked,
            ),
        ):
            selected = self._right_tab == t_id
            t_bg = GOLD if selected else (CARD if enabled else LOCKED)
            t_col = (16, 20, 28) if selected else (TEXT if enabled else MUTED)
            pygame.draw.rect(self.screen, t_bg, t_rect, border_radius=6)
            pygame.draw.rect(self.screen, BORDER, t_rect, width=1, border_radius=6)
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

        for rect, category, item_id in self.shop_buttons:
            cfg = cfg_map[(category, item_id)]
            age_req = int(cfg["age_required"])
            level = self._agent.get_item_level(category, item_id)
            cost = self._agent.get_item_cost(category, item_id)
            unlocked = current_age >= age_req
            affordable = unlocked and gold >= cost
            hovered = rect.collidepoint(mouse_pos)

            if not unlocked:
                bg = LOCKED
                border = (74, 82, 102)
            elif affordable:
                bg = CARD_HOVER if hovered else CARD
                border = GREEN_OK
            else:
                bg = CARD_HOVER if hovered else CARD
                border = BORDER

            pygame.draw.rect(self.screen, bg, rect, border_radius=8)
            pygame.draw.rect(
                self.screen, border, rect, width=2 if affordable else 1, border_radius=8
            )

            name_color = TEXT if unlocked else MUTED
            name_s = self._font_body_bold.render(str(cfg["name"]), True, name_color)
            lvl_s = self._font_small.render(f"Niv. {level}", True, MUTED)
            self.screen.blit(name_s, (rect.x + 12, rect.y + 7))
            self.screen.blit(lvl_s, (rect.right - lvl_s.get_width() - 12, rect.y + 8))

            if category == "click_upgrade":
                bonus_txt = f"+{cfg['gold_per_click_bonus']} Or/clic"
                bonus_col = GOLD
            else:
                bonus_txt = f"+{cfg['gold_per_sec']:.0f} Or/s"
                bonus_col = GREEN_OK

            bonus_s = self._font_small.render(
                bonus_txt, True, bonus_col if unlocked else MUTED
            )
            sub_y = rect.y + (36 if rect.h >= 60 else 28)
            self.screen.blit(bonus_s, (rect.x + 12, sub_y))

            if not unlocked:
                cost_txt = f"Âge {age_req} requis"
                cost_col = RED_ERR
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
                s_bg = LOCKED
                s_bd = (74, 82, 102)
                lbl = f"Slot {slot_idx + 1} (Verrouillé)"
                col = MUTED
            elif installed_id:
                t_cfg = self._agent.get_turret_config(installed_id) or {}
                refund = self._agent.get_turret_sell_refund(installed_id)
                s_bg = CARD_HOVER if s_rect.collidepoint(mouse_pos) else CARD
                s_bd = AMBER_WAIT
                lbl = f"Slot {slot_idx + 1}: {t_cfg.get('name', installed_id)} (+{refund})"
                col = GOLD
            else:
                s_bg = CARD_HOVER if (is_selected or s_rect.collidepoint(mouse_pos)) else CARD
                s_bd = P1_BLUE if is_selected else GREEN_OK
                lbl = f"Slot {slot_idx + 1}: Libre" + (" [Sélectionné]" if is_selected else "")
                col = TEXT

            pygame.draw.rect(self.screen, s_bg, s_rect, border_radius=8)
            pygame.draw.rect(
                self.screen, s_bd, s_rect, width=2 if is_selected else 1, border_radius=8
            )
            s_txt = self._font_small.render(lbl, True, col)
            self.screen.blit(s_txt, s_txt.get_rect(center=s_rect.center))

        # Cartes d'achat des 4 tourelles
        for b_rect, turret_id in self.turret_buy_buttons:
            cfg = self._agent.get_turret_config(turret_id) or {}
            age_req = int(cfg.get("age_required", 1))
            cost = int(cfg.get("cost", 0))
            unlocked = current_age >= age_req
            has_free_slot = any(t == "" for t in turrets)
            affordable = unlocked and has_free_slot and gold >= cost
            hovered = b_rect.collidepoint(mouse_pos)

            bg = (CARD_HOVER if hovered else CARD) if unlocked else LOCKED
            bd = GREEN_OK if affordable else BORDER
            pygame.draw.rect(self.screen, bg, b_rect, border_radius=8)
            pygame.draw.rect(self.screen, bd, b_rect, width=2 if affordable else 1, border_radius=8)

            t_name = self._font_body_bold.render(
                str(cfg.get("name", turret_id)), True, TEXT if unlocked else MUTED
            )
            self.screen.blit(t_name, (b_rect.x + 10, b_rect.y + 6))

            sub_txt = f"Âge {age_req} requis" if not unlocked else f"{_fmt_number(cost)} Or"
            sub_col = RED_ERR if (not unlocked or gold < cost) else GOLD
            t_cost = self._font_small.render(sub_txt, True, sub_col)
            self.screen.blit(t_cost, (b_rect.x + 10, b_rect.y + 27))

    def _draw_footer(self, state: dict[str, Any]) -> None:
        footer_rect = pygame.Rect(16, 836, WIDTH - 32, 34)
        self._draw_panel(self.screen, footer_rect, PANEL, BORDER, radius=8)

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
        self.screen.blit(msg_s, (30, 846))

    def _draw_welcome_menu(self) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 14, 24, 232))
        self.screen.blit(overlay, (0, 0))

        # En-tête du menu d'accueil
        hero = pygame.Rect(WIDTH // 2 - 490, 32, 980, 116)
        self._draw_panel(self.screen, hero, PANEL, GOLD_DARK, radius=16, border_width=2)

        world_status = str(self._agent.get_world_state().get("match_status", "waiting"))
        pause_tag = " [EN PAUSE]" if world_status == "running" else ""
        title = pygame.font.SysFont("sans", 32, bold=True).render(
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
        self.screen.blit(title, title.get_rect(center=(hero.centerx, hero.y + 32)))
        self.screen.blit(subtitle, subtitle.get_rect(center=(hero.centerx, hero.y + 66)))
        self.screen.blit(hint, hint.get_rect(center=(hero.centerx, hero.y + 94)))

        mouse_pos = self._mouse_pos()

        # Carte 1 : 1 Joueur (vs IA)
        card_w = 486
        card_h = 408
        left_x = WIDTH // 2 - card_w - 22
        right_x = WIDTH // 2 + 22
        cards_y = 166

        c1_rect = pygame.Rect(left_x, cards_y, card_w, card_h)
        self._draw_panel(
            self.screen,
            c1_rect,
            PANEL_ALT if self._selected_mode == "solo" else PANEL,
            P1_BLUE if self._selected_mode == "solo" else BORDER,
            radius=16,
            border_width=2,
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
            d_bg = (52, 82, 128) if is_sel else (CARD_HOVER if hov else CARD)
            d_bd = GOLD if is_sel else BORDER
            pygame.draw.rect(self.screen, d_bg, d_rect, border_radius=10)
            pygame.draw.rect(self.screen, d_bd, d_rect, width=2 if is_sel else 1, border_radius=10)
            prof = profiles.get(diff, {})
            cps = prof.get("clicks_per_sec", "?")
            lbl_s = self._font_body_bold.render(diff_labels[diff], True, GOLD if is_sel else TEXT)
            sub_s = self._font_tiny.render(f"{cps} clics/s", True, MUTED)
            self.screen.blit(lbl_s, lbl_s.get_rect(center=(d_rect.centerx, d_rect.y + 20)))
            self.screen.blit(sub_s, sub_s.get_rect(center=(d_rect.centerx, d_rect.y + 42)))

        solo_cmd = f"python scripts/play.py solo --difficulty {self._selected_difficulty}"
        cmd_box1 = pygame.Rect(left_x + 28, cards_y + 198, card_w - 56, 98)
        pygame.draw.rect(self.screen, (16, 22, 34), cmd_box1, border_radius=10)
        pygame.draw.rect(self.screen, BORDER, cmd_box1, width=1, border_radius=10)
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
        pygame.draw.rect(
            self.screen,
            (84, 180, 255) if hov_solo else P1_BLUE,
            self.menu_solo_btn_rect,
            border_radius=10,
        )
        solo_btn_s = self._font_heading.render(
            f"Jouer en Solo ({diff_labels[self._selected_difficulty]})", True, (12, 18, 28)
        )
        self.screen.blit(solo_btn_s, solo_btn_s.get_rect(center=self.menu_solo_btn_rect.center))

        # Carte 2 : 2 Joueurs — Hôte / Ami (LAN ou TCP direct)
        c2_rect = pygame.Rect(right_x, cards_y, card_w, card_h)
        self._draw_panel(
            self.screen,
            c2_rect,
            PANEL_ALT if self._selected_mode == "lan" else PANEL,
            GOLD if self._selected_mode == "lan" else BORDER,
            radius=16,
            border_width=2,
        )
        is_host = self._agent.player_id == 1
        card2_title = (
            f"2 Joueurs — Hôte / Ami (IP : {self._lan_ip})"
            if is_host
            else "2 Joueurs — Rejoindre un Ami (J2)"
        )
        self.screen.blit(
            self._font_title.render(card2_title, True, GOLD),
            (right_x + 28, cards_y + 24),
        )
        role_sub = (
            "Toi (Hôte PC 1) : Whiteboard + Moteur. Donne ton IP à ton ami :"
            if is_host
            else (
                f"Mode TCP direct vers {self._broker}"
                if self._broker
                else f"Mode LAN (port {self._port}) — connexion à l'Hôte PC 1"
            )
        )
        self.screen.blit(
            self._font_body.render(role_sub, True, MUTED),
            (right_x + 28, cards_y + 62),
        )

        p2_connected = self._agent.p2_connected
        p2_col = GREEN_OK if p2_connected else AMBER_WAIT
        if is_host:
            p2_txt = (
                "Ami (Joueur 2) connecté !"
                if p2_connected
                else "En attente de ton ami (Joueur 2)..."
            )
        else:
            p2_txt = (
                "Connecté à l'Hôte (PC 1) !"
                if self._agent.engine_connected
                else "En attente de connexion à l'Hôte..."
            )
            p2_col = GREEN_OK if self._agent.engine_connected else AMBER_WAIT
        pygame.draw.circle(self.screen, p2_col, (right_x + 36, cards_y + 98), 5)
        self.screen.blit(
            self._font_small.render(p2_txt, True, p2_col),
            (right_x + 48, cards_y + 90),
        )

        tcp_host_cmd = "python scripts/play.py host"
        tcp_join_cmd = f"python3 scripts/play.py join --connect {self._room_code}"
        lan_join_cmd = f"./scripts/launch_p2_remote.sh --connect {self._lan_ip}"
        cmd_box2 = pygame.Rect(right_x + 28, cards_y + 130, card_w - 56, 180)
        pygame.draw.rect(self.screen, (16, 22, 34), cmd_box2, border_radius=10)
        pygame.draw.rect(self.screen, GOLD_DARK, cmd_box2, width=1, border_radius=10)
        lines = [
            (f"CODE DE LA PARTIE : {self._room_code}   (IP : {self._lan_ip})", GOLD),
            ("1. Hôte (PC 1) :", MUTED),
            (tcp_host_cmd, BLUE_XP),
            ("2. Ami (PC 2 — Mac ou Windows) :", MUTED),
            (tcp_join_cmd, GREEN_OK),
            (f"   Ou script Mac/Bash : {lan_join_cmd}", MUTED),
        ]
        ly = cmd_box2.y + 14
        for l_txt, l_col in lines:
            self.screen.blit(self._font_small.render(l_txt, True, l_col), (cmd_box2.x + 14, ly))
            ly += 25

        hov_lan = self.menu_lan_btn_rect.collidepoint(mouse_pos)
        pygame.draw.rect(
            self.screen,
            (255, 214, 96) if hov_lan else GOLD,
            self.menu_lan_btn_rect,
            border_radius=10,
        )
        lan_btn_s = self._font_heading.render(
            "Héberger (Hôte — attendre J2)" if is_host else "Rejoindre l'Ami (Joueur 2)",
            True,
            (14, 18, 26),
        )
        self.screen.blit(lan_btn_s, lan_btn_s.get_rect(center=self.menu_lan_btn_rect.center))

        # Panneau Paramètres Audio complets (Musique & Effets Sonores indépendants + Sliders)
        ap = self.menu_audio_panel_rect
        self._draw_panel(self.screen, ap, PANEL, BORDER_BRIGHT, radius=16, border_width=2)
        audio_title = self._font_heading.render("Paramètres Audio", True, GOLD)
        audio_sub = self._font_small.render(
            "Contrôle en temps réel sur pygame.mixer (raccourci Mute global : [M])",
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
            pygame.draw.rect(
                self.screen,
                CARD_HOVER if tog_r.collidepoint(mouse_pos) else CARD,
                tog_r,
                border_radius=8,
            )
            pygame.draw.rect(self.screen, tog_col, tog_r, width=2, border_radius=8)
            tog_s = self._font_body_bold.render("ON" if is_on else "OFF", True, tog_col)
            self.screen.blit(tog_s, tog_s.get_rect(center=tog_r.center))

            for btn_r, sym in ((dn_r, "-"), (up_r, "+")):
                pygame.draw.rect(
                    self.screen,
                    CARD_HOVER if btn_r.collidepoint(mouse_pos) else CARD,
                    btn_r,
                    border_radius=8,
                )
                pygame.draw.rect(self.screen, BORDER_BRIGHT, btn_r, width=1, border_radius=8)
                sym_s = self._font_heading.render(sym, True, TEXT)
                self.screen.blit(sym_s, sym_s.get_rect(center=btn_r.center))

            pygame.draw.rect(self.screen, (16, 22, 34), sld_r, border_radius=8)
            pygame.draw.rect(self.screen, BORDER, sld_r, width=1, border_radius=8)
            fill_w = max(0, int(round(sld_r.w * vol)))
            if fill_w > 0:
                pygame.draw.rect(
                    self.screen,
                    accent if (is_on and not self._music.muted) else MUTED,
                    (sld_r.x, sld_r.y, fill_w, sld_r.h),
                    border_radius=8,
                )
            knob_x = sld_r.x + fill_w
            pygame.draw.circle(self.screen, TEXT, (knob_x, sld_r.centery), 10)
            pygame.draw.circle(self.screen, accent, (knob_x, sld_r.centery), 10, width=2)

            pct_s = self._font_heading.render(f"{int(round(vol * 100))}%", True, TEXT)
            self.screen.blit(pct_s, (up_r.right + 18, tog_r.y + 6))

        # Bouton Son [M] accessible en haut à droite même depuis le menu
        muted = self._music.muted
        pygame.draw.rect(self.screen, CARD, self.mute_rect, border_radius=8)
        pygame.draw.rect(self.screen, RED_ERR if muted else GREEN_OK, self.mute_rect, width=1, border_radius=8)
        self._draw_speaker_icon(
            self.mute_rect.x + 17, self.mute_rect.centery, muted, TEXT if not muted else MUTED
        )
        mute_txt = self._font_small.render("[M] " + ("Muet" if muted else "Son"), True, TEXT)
        self.screen.blit(mute_txt, (self.mute_rect.x + 33, self.mute_rect.y + 11))

        if self._lobby_state in ("hosting", "joining", "countdown"):
            self._draw_lobby_overlay(mouse_pos)

    def _draw_lobby_overlay(self, mouse_pos: tuple[int, int]) -> None:
        dim = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        dim.fill((6, 9, 16, 215))
        self.screen.blit(dim, (0, 0))

        box = pygame.Rect(WIDTH // 2 - 330, HEIGHT // 2 - 190, 660, 380)
        accent = GREEN_OK if self._lobby_state == "countdown" else GOLD
        self._draw_panel(self.screen, box, PANEL, accent, radius=18, border_width=3)

        dots = "." * (int(self._anim_time * 2.5) % 4)
        if self._lobby_state == "hosting":
            t_s = self._font_title.render(f"SALON HÔTE — EN ATTENTE DU JOUEUR 2{dots}", True, GOLD)
            self.screen.blit(t_s, t_s.get_rect(center=(box.centerx, box.y + 46)))

            code_box = pygame.Rect(box.centerx - 210, box.y + 92, 420, 86)
            pygame.draw.rect(self.screen, (14, 20, 32), code_box, border_radius=12)
            pygame.draw.rect(self.screen, GOLD, code_box, width=2, border_radius=12)
            c_lbl = self._font_small.render("CODE À DONNER À TON AMI", True, MUTED)
            c_val = self._font_code.render(self._room_code, True, GOLD)
            self.screen.blit(c_lbl, c_lbl.get_rect(center=(code_box.centerx, code_box.y + 20)))
            self.screen.blit(c_val, c_val.get_rect(center=(code_box.centerx, code_box.y + 56)))

            cmd_s = self._font_body_bold.render(
                f"python3 scripts/play.py join --connect {self._room_code}", True, GREEN_OK
            )
            ip_s = self._font_small.render(
                f"(IP directe : {self._lan_ip} — dès qu'il se connecte, le compte à rebours démarre !)",
                True,
                MUTED,
            )
            self.screen.blit(cmd_s, cmd_s.get_rect(center=(box.centerx, box.y + 216)))
            self.screen.blit(ip_s, ip_s.get_rect(center=(box.centerx, box.y + 246)))

            hov = self.lobby_cancel_btn_rect.collidepoint(mouse_pos)
            pygame.draw.rect(
                self.screen,
                CARD_HOVER if hov else CARD,
                self.lobby_cancel_btn_rect,
                border_radius=10,
            )
            pygame.draw.rect(self.screen, BORDER_BRIGHT, self.lobby_cancel_btn_rect, width=1, border_radius=10)
            btn_s = self._font_body_bold.render("Retour au menu", True, TEXT)
            self.screen.blit(btn_s, btn_s.get_rect(center=self.lobby_cancel_btn_rect.center))

        elif self._lobby_state == "joining":
            t_s = self._font_title.render(f"CONNEXION À L'HÔTE{dots}", True, BLUE_XP)
            self.screen.blit(t_s, t_s.get_rect(center=(box.centerx, box.y + 70)))
            target = self._broker or f"LAN port {self._port}"
            sub_s = self._font_heading.render(f"Hôte ciblé : {target}", True, GOLD)
            hint_s = self._font_body.render(
                "Le compte à rebours démarrera automatiquement dès la connexion !",
                True,
                MUTED,
            )
            self.screen.blit(sub_s, sub_s.get_rect(center=(box.centerx, box.y + 150)))
            self.screen.blit(hint_s, hint_s.get_rect(center=(box.centerx, box.y + 204)))

            hov = self.lobby_cancel_btn_rect.collidepoint(mouse_pos)
            pygame.draw.rect(
                self.screen,
                CARD_HOVER if hov else CARD,
                self.lobby_cancel_btn_rect,
                border_radius=10,
            )
            pygame.draw.rect(self.screen, BORDER_BRIGHT, self.lobby_cancel_btn_rect, width=1, border_radius=10)
            btn_s = self._font_body_bold.render("Retour au menu", True, TEXT)
            self.screen.blit(btn_s, btn_s.get_rect(center=self.lobby_cancel_btn_rect.center))

        elif self._lobby_state == "countdown":
            title_txt = (
                "JOUEUR 2 CONNECTÉ !" if self._agent.player_id == 1 else "CONNECTÉ À L'HÔTE !"
            )
            t_s = self._font_title.render(title_txt, True, GREEN_OK)
            self.screen.blit(t_s, t_s.get_rect(center=(box.centerx, box.y + 56)))

            sec = int(math.ceil(self._countdown_timer))
            num_txt = str(sec) if sec > 0 else "GO !"
            num_col = GOLD if sec > 0 else GREEN_OK
            num_s = self._font_countdown.render(num_txt, True, num_col)
            self.screen.blit(num_s, num_s.get_rect(center=(box.centerx, box.y + 190)))

            sub_s = self._font_heading.render(
                "Préparez vos clics ! La partie commence...", True, TEXT
            )
            self.screen.blit(sub_s, sub_s.get_rect(center=(box.centerx, box.y + 312)))

    def _draw_match_end_overlay(self, summary: dict[str, Any]) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 14, 22, 195))
        self.screen.blit(overlay, (0, 0))

        card = pygame.Rect(WIDTH // 2 - 265, HEIGHT // 2 - 190, 530, 380)
        is_victory = bool(summary["is_victory"])
        accent = GREEN_OK if is_victory else RED_ERR
        self._draw_panel(self.screen, card, PANEL, accent, radius=16, border_width=3)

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
            pygame.draw.rect(self.screen, CARD, row_rect, border_radius=8)
            lbl_s = self._font_body.render(label, True, MUTED)
            val_s = self._font_heading.render(value, True, TEXT)
            self.screen.blit(lbl_s, (row_rect.x + 14, row_rect.y + 9))
            self.screen.blit(
                val_s, (row_rect.right - val_s.get_width() - 14, row_rect.y + 7)
            )
            y_pos += 44

        hover = self.play_again_rect.collidepoint(self._mouse_pos())
        btn_col = (76, 200, 146) if hover else GREEN_OK
        pygame.draw.rect(self.screen, btn_col, self.play_again_rect, border_radius=10)
        pygame.draw.rect(
            self.screen, TEXT, self.play_again_rect, width=1, border_radius=10
        )
        btn_s = self._font_heading.render("[R] Rejouer (Reset)", True, (14, 18, 26))
        self.screen.blit(
            btn_s, btn_s.get_rect(center=self.play_again_rect.center)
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
        win_size = self._window.get_size()
        if win_size == (WIDTH, HEIGHT):
            self._window.blit(self.screen, (0, 0))
        else:
            pygame.transform.smoothscale(self.screen, win_size, self._window)
        pygame.display.flip()

    def step(self) -> None:
        dt = self.clock.tick(FPS) / 1000.0
        self.process_events()
        self.update(dt)
        self.render()

    def close(self) -> None:
        self._music.stop()
        pygame.quit()
