#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  ui.py
#  InputController
#  Clash of Clicks — Phase 3 (Interface Joueur Pygame complète)
#

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pygame

if TYPE_CHECKING:
    from InputController import InputController

WIDTH = 1220
HEIGHT = 820
FPS = 60

# Palette sombre thème Clash / Or
BG = (22, 26, 36)
PANEL = (32, 38, 52)
CARD = (42, 49, 68)
CARD_HOVER = (54, 63, 86)
BORDER = (72, 82, 108)
GOLD = (245, 196, 66)
GOLD_DARK = (176, 126, 28)
WOOD = (128, 76, 38)
WOOD_LIGHT = (158, 98, 52)
BLUE_XP = (79, 172, 254)
P1_BLUE = (66, 165, 245)
P2_RED = (239, 83, 80)
GREEN_OK = (67, 181, 129)
AMBER_WAIT = (245, 166, 35)
RED_ERR = (235, 87, 87)
PURPLE_SPELL = (165, 94, 234)
LOCKED = (62, 68, 84)
TEXT = (240, 244, 252)
MUTED = (160, 170, 190)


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
    """Interface Pygame complète : Mini-map, Clicker, 4 Âges, Sorts, Tourelles, 12 Unités."""

    def __init__(self, agent: InputController) -> None:
        self._agent = agent
        pygame.init()
        pygame.font.init()

        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption(
            f"Clash of Clicks — Poste Joueur {self._agent.player_id}"
        )
        self.clock = pygame.time.Clock()
        self.running = True

        self._font_title = pygame.font.SysFont("sans", 22, bold=True)
        self._font_heading = pygame.font.SysFont("sans", 17, bold=True)
        self._font_body = pygame.font.SysFont("sans", 14)
        self._font_small = pygame.font.SysFont("sans", 12)
        self._font_big_stat = pygame.font.SysFont("sans", 24, bold=True)

        self._chest_pulse = 0.0
        self._particles: list[FloatingText] = []
        self._last_click_pos: tuple[int, int] = (220, 290)

        self._selected_troop_age: int = 1
        self._last_known_age: int = 1
        self._selected_turret_slot: int | None = None
        self._seen_reset_gen: int = self._agent.reset_generation

        self.minimap_rect = pygame.Rect(0, 0, 0, 0)
        self.chest_rect = pygame.Rect(0, 0, 0, 0)
        self.reset_rect = pygame.Rect(0, 0, 0, 0)
        self.play_again_rect = pygame.Rect(WIDTH // 2 - 120, HEIGHT // 2 + 115, 240, 48)
        self.age_upgrade_rect = pygame.Rect(0, 0, 0, 0)
        self.spell_rect = pygame.Rect(0, 0, 0, 0)
        self.troop_age_tabs: list[tuple[pygame.Rect, int]] = []
        self.troop_buttons: list[tuple[pygame.Rect, str, str]] = []
        self.shop_buttons: list[tuple[pygame.Rect, str, str]] = []
        self.turret_slot_buttons: list[tuple[pygame.Rect, int]] = []
        self.turret_buy_buttons: list[tuple[pygame.Rect, str]] = []
        self._build_layout()

    def _build_layout(self) -> None:
        self.reset_rect = pygame.Rect(WIDTH - 116, 18, 92, 38)
        self.minimap_rect = pygame.Rect(16, 84, WIDTH - 32, 76)

        # Colonne gauche (x: 16..426, y: 168..766)
        self.chest_rect = pygame.Rect(120, 212, 200, 130)
        self.age_upgrade_rect = pygame.Rect(30, 402, 184, 62)
        self.spell_rect = pygame.Rect(226, 402, 186, 62)

        # Onglets d'âges pour les unités (1..4)
        self.troop_age_tabs.clear()
        for idx in range(4):
            tab_rect = pygame.Rect(236 + idx * 44, 478, 40, 24)
            self.troop_age_tabs.append((tab_rect, idx + 1))

        self._rebuild_troop_buttons(self._selected_troop_age)

        # Colonne droite (x: 438..1204, y: 168..766)
        self.shop_buttons.clear()
        col_x = 454
        card_w = 362
        gap_x = 14
        gap_y = 8

        # 1. Améliorations de clic (2x2)
        upgrade_y_start = 204
        for idx, cfg in enumerate(self._agent.click_upgrades_config):
            col = idx % 2
            row = idx // 2
            rect = pygame.Rect(
                col_x + col * (card_w + gap_x),
                upgrade_y_start + row * (76 + gap_y),
                card_w,
                76,
            )
            self.shop_buttons.append((rect, "click_upgrade", str(cfg["id"])))

        # 2. Bâtiments de farm passif (2x3)
        building_y_start = 400
        for idx, cfg in enumerate(self._agent.farm_buildings_config):
            col = idx % 2
            row = idx // 2
            rect = pygame.Rect(
                col_x + col * (card_w + gap_x),
                building_y_start + row * (64 + gap_y),
                card_w,
                64,
            )
            self.shop_buttons.append((rect, "building", str(cfg["id"])))

        # 3. Tourelles défensives : 3 slots + 4 boutons d'achat
        self.turret_slot_buttons.clear()
        for slot_idx in range(3):
            s_rect = pygame.Rect(col_x + slot_idx * 248, 640, 240, 42)
            self.turret_slot_buttons.append((s_rect, slot_idx))

        self.turret_buy_buttons.clear()
        for idx, cfg in enumerate(self._agent.turrets_config[:4]):
            b_rect = pygame.Rect(col_x + idx * 186, 690, 178, 64)
            self.turret_buy_buttons.append((b_rect, str(cfg["id"])))

    def _rebuild_troop_buttons(self, age_level: int) -> None:
        self.troop_buttons.clear()
        troop_y_start = 514
        troop_h = 68
        troop_gap = 10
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
        self._selected_turret_slot = None
        self._rebuild_troop_buttons(1)

    def _sync_age_selection(self, state: dict[str, Any]) -> None:
        if self._agent.reset_generation != self._seen_reset_gen:
            self._seen_reset_gen = self._agent.reset_generation
            self._reset_ui_state()
            return
        current_age = int(state.get("age", 1))
        if current_age < self._last_known_age:
            # Reset détecté
            self._reset_ui_state()
        elif current_age > self._last_known_age:
            # Passage à l'âge supérieur : bascule sur les nouvelles troupes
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

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        state = self._agent.get_resources_state()
        self._sync_age_selection(state)
        summary = self._agent.get_match_summary()

        if summary["is_finished"] and self.play_again_rect.collidepoint(pos):
            self._agent.emit_reset_game()
            self._seen_reset_gen = self._agent.reset_generation
            self._reset_ui_state()
            return "reset_game"

        if self.chest_rect.collidepoint(pos):
            self._agent.emit_click_farm()
            self._trigger_click_feedback(pos)
            return "click_farm"

        if self.reset_rect.collidepoint(pos):
            self._agent.emit_reset_game()
            self._seen_reset_gen = self._agent.reset_generation
            self._reset_ui_state()
            return "reset_game"

        if self.age_upgrade_rect.collidepoint(pos):
            res = self._agent.emit_upgrade_age()
            self._sync_age_selection(self._agent.get_resources_state())
            return f"age:{res['item_id']}" if res else "age:max"

        if self.spell_rect.collidepoint(pos):
            res = self._agent.emit_cast_spell()
            return f"spell:{res['item_id']}" if res else None

        for tab_rect, age_lvl in self.troop_age_tabs:
            if tab_rect.collidepoint(pos):
                if self.select_troop_age(age_lvl):
                    return f"tab_age:{age_lvl}"
                return None

        for rect, category, item_id in self.troop_buttons:
            if rect.collidepoint(pos):
                self._agent.emit_action_request(category, item_id)
                return f"{category}:{item_id}"

        for rect, category, item_id in self.shop_buttons:
            if rect.collidepoint(pos):
                self._agent.emit_action_request(category, item_id)
                return f"{category}:{item_id}"

        turrets = list(state.get("turrets", [""]))
        for s_rect, slot_idx in self.turret_slot_buttons:
            if s_rect.collidepoint(pos) and slot_idx < len(turrets):
                if turrets[slot_idx]:
                    self._agent.emit_sell_turret(slot_idx)
                    return f"turret:sell:{slot_idx}"
                self._selected_turret_slot = slot_idx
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
                return f"turret:{turret_id}"

        return None

    def process_events(self) -> None:
        troop_hotkeys = (pygame.K_1, pygame.K_2, pygame.K_3)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_SPACE:
                    self._agent.emit_click_farm()
                    self._trigger_click_feedback(self.chest_rect.center)
                elif event.key == pygame.K_s:
                    self._agent.emit_cast_spell()
                elif event.key == pygame.K_u:
                    self._agent.emit_upgrade_age()
                elif (
                    event.key == pygame.K_r
                    and self._agent.get_match_summary()["is_finished"]
                ):
                    self._agent.emit_reset_game()
                    self._seen_reset_gen = self._agent.reset_generation
                    self._reset_ui_state()
                elif event.key in troop_hotkeys:
                    idx = troop_hotkeys.index(event.key)
                    if idx < len(self.troop_buttons):
                        _, category, item_id = self.troop_buttons[idx]
                        self._agent.emit_action_request(category, item_id)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._last_click_pos = event.pos
                self.handle_click(event.pos)

    def update(self, dt: float) -> None:
        state = self._agent.get_resources_state()
        self._sync_age_selection(state)

        if self._chest_pulse > 0.0:
            self._chest_pulse = max(0.0, self._chest_pulse - dt * 5.0)

        alive: list[FloatingText] = []
        for p in self._particles:
            p.y += p.vy * dt
            p.ttl -= dt
            if p.ttl > 0.0:
                alive.append(p)
        self._particles = alive

    def _draw_header(self, state: dict[str, Any]) -> None:
        header_rect = pygame.Rect(16, 10, WIDTH - 32, 66)
        pygame.draw.rect(self.screen, PANEL, header_rect, border_radius=12)
        pygame.draw.rect(self.screen, BORDER, header_rect, width=1, border_radius=12)

        age_num = int(state.get("age", 1))
        age_name = self._agent.get_age_name(age_num)
        badge_rect = pygame.Rect(28, 17, 194, 52)
        pygame.draw.rect(self.screen, CARD, badge_rect, border_radius=8)
        p_surf = self._font_heading.render(
            f"JOUEUR {self._agent.player_id}", True, GOLD
        )
        age_surf = self._font_small.render(
            f"Âge {age_num} — {age_name}", True, TEXT
        )
        self.screen.blit(p_surf, (40, 22))
        self.screen.blit(age_surf, (40, 45))

        gold_val = _fmt_number(state.get("gold", 0))
        gps_val = _fmt_number(state.get("gold_per_sec", 0.0))
        xp_val = _fmt_number(state.get("xp", 0))
        gpc_val = _fmt_number(state.get("gold_per_click", 1))

        stats = [
            ("OR", f"{gold_val}", GOLD, 250),
            ("OR / SEC", f"+{gps_val}/s", GREEN_OK, 440),
            ("OR / CLIC", f"+{gpc_val}", GOLD_DARK, 630),
            ("XP", f"{xp_val}", BLUE_XP, 810),
        ]
        for label, value_str, color, x_pos in stats:
            lbl_s = self._font_small.render(label, True, MUTED)
            val_s = self._font_big_stat.render(value_str, True, color)
            self.screen.blit(lbl_s, (x_pos, 18))
            self.screen.blit(val_s, (x_pos, 37))

        connected = self._agent.economy_connected
        dot_color = GREEN_OK if connected else AMBER_WAIT
        status_label = "Éco OK" if connected else "Attente..."
        pygame.draw.circle(self.screen, dot_color, (985, 43), 6)
        conn_s = self._font_small.render(status_label, True, MUTED)
        self.screen.blit(conn_s, (998, 35))

        hover_reset = self.reset_rect.collidepoint(pygame.mouse.get_pos())
        reset_bg = (165, 58, 58) if hover_reset else (130, 46, 46)
        pygame.draw.rect(self.screen, reset_bg, self.reset_rect, border_radius=8)
        pygame.draw.rect(self.screen, RED_ERR, self.reset_rect, width=1, border_radius=8)
        reset_s = self._font_body.render("Reset", True, TEXT)
        self.screen.blit(reset_s, reset_s.get_rect(center=self.reset_rect.center))

    def _draw_minimap_banner(self, world: dict[str, Any]) -> None:
        rect = self.minimap_rect
        pygame.draw.rect(self.screen, PANEL, rect, border_radius=12)
        pygame.draw.rect(self.screen, BORDER, rect, width=1, border_radius=12)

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

        bar_w = 175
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
        pygame.draw.rect(self.screen, (20, 24, 34), p1_bg, border_radius=4)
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
        pygame.draw.rect(self.screen, (20, 24, 34), p2_bg, border_radius=4)
        p2_fill_w = max(0, int(round(bar_w * min(1.0, p2_hp / p2_max))))
        if p2_fill_w > 0:
            pygame.draw.rect(
                self.screen, P2_RED, (p2_bg.x, p2_bg.y, p2_fill_w, bar_h), border_radius=4
            )

        track_left = p1_bg.right + 26
        track_right = p2_bg.left - 26
        track_w = max(60, track_right - track_left)
        track_y = rect.y + 49
        track_col = PURPLE_SPELL if active_spells else (52, 60, 80)
        track_rect = pygame.Rect(track_left, track_y - 3, track_w, 6)
        pygame.draw.rect(self.screen, track_col, track_rect, border_radius=3)

        pygame.draw.circle(self.screen, P1_BLUE, (track_left, track_y), 5)
        pygame.draw.circle(self.screen, P2_RED, (track_right, track_y), 5)

        # Pastilles tourelles près de chaque extrémité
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

    def _draw_left_panel(self, state: dict[str, Any]) -> None:
        panel_rect = pygame.Rect(16, 168, 410, 598)
        pygame.draw.rect(self.screen, PANEL, panel_rect, border_radius=12)
        pygame.draw.rect(self.screen, BORDER, panel_rect, width=1, border_radius=12)

        title_s = self._font_heading.render("Récolte Active", True, TEXT)
        self.screen.blit(title_s, (30, 178))
        hint_s = self._font_small.render(
            "Cliquez sur le coffre (ou touche Espace)", True, MUTED
        )
        self.screen.blit(hint_s, (30, 196))

        mouse_pos = pygame.mouse.get_pos()
        hovered = self.chest_rect.collidepoint(mouse_pos)
        scale_offset = int(round(self._chest_pulse * 8))
        draw_rect = self.chest_rect.inflate(
            (6 if hovered else 0) - scale_offset,
            (6 if hovered else 0) - scale_offset,
        )

        shadow = draw_rect.move(0, 6)
        pygame.draw.ellipse(
            self.screen,
            (14, 17, 24),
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
            chest_lbl, chest_lbl.get_rect(center=(draw_rect.centerx, draw_rect.bottom + 16))
        )
        clicks_s = self._font_small.render(
            f"Clics session : {self._agent.total_clicks}", True, MUTED
        )
        self.screen.blit(
            clicks_s, clicks_s.get_rect(center=(draw_rect.centerx, draw_rect.bottom + 36))
        )

        # Bouton Passer à l'Âge supérieur
        gold = float(state.get("gold", 0))
        xp = int(state.get("xp", 0))
        current_age = int(state.get("age", 1))
        next_age = self._agent.get_next_age_config(current_age)
        if next_age is None:
            pygame.draw.rect(self.screen, LOCKED, self.age_upgrade_rect, border_radius=8)
            pygame.draw.rect(self.screen, GOLD_DARK, self.age_upgrade_rect, width=1, border_radius=8)
            t1 = self._font_body.render("ÂGE MAXIMUM", True, GOLD)
            t2 = self._font_small.render("Forteresse Légendaire", True, MUTED)
        else:
            req_g = int(next_age["upgrade_cost_gold"])
            req_x = int(next_age["upgrade_cost_xp"])
            can_up = gold >= req_g and xp >= req_x
            bg_age = (CARD_HOVER if self.age_upgrade_rect.collidepoint(mouse_pos) else CARD)
            bd_age = GREEN_OK if can_up else BORDER
            pygame.draw.rect(self.screen, bg_age, self.age_upgrade_rect, border_radius=8)
            pygame.draw.rect(self.screen, bd_age, self.age_upgrade_rect, width=2 if can_up else 1, border_radius=8)
            t1 = self._font_body.render(f"[U] Âge {next_age['level']}", True, TEXT)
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
        sp_bg = (68, 42, 102) if ready else CARD
        sp_bd = PURPLE_SPELL if ready else BORDER
        pygame.draw.rect(self.screen, sp_bg, self.spell_rect, border_radius=8)
        pygame.draw.rect(self.screen, sp_bd, self.spell_rect, width=2 if ready else 1, border_radius=8)
        sp_name = str(spell_cfg["name"]) if spell_cfg else "Sort"
        sp_lbl = self._font_body.render(f"[S] {sp_name}", True, TEXT)
        self.screen.blit(sp_lbl, (self.spell_rect.x + 10, self.spell_rect.y + 8))

        gauge_bg = pygame.Rect(self.spell_rect.x + 10, self.spell_rect.y + 34, self.spell_rect.w - 20, 14)
        pygame.draw.rect(self.screen, (20, 24, 34), gauge_bg, border_radius=5)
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
        pygame.draw.line(self.screen, BORDER, (28, 472), (414, 472), 1)
        troop_sec = self._font_heading.render("Recrutement Unités", True, P1_BLUE)
        self.screen.blit(troop_sec, (30, 480))

        for tab_rect, age_lvl in self.troop_age_tabs:
            unlocked_tab = age_lvl <= current_age
            selected_tab = age_lvl == self._selected_troop_age
            t_bg = P1_BLUE if selected_tab else (CARD if unlocked_tab else LOCKED)
            t_col = (18, 22, 30) if selected_tab else (TEXT if unlocked_tab else MUTED)
            pygame.draw.rect(self.screen, t_bg, tab_rect, border_radius=6)
            pygame.draw.rect(self.screen, BORDER, tab_rect, width=1, border_radius=6)
            tab_s = self._font_small.render(f"Â{age_lvl}", True, t_col)
            self.screen.blit(tab_s, tab_s.get_rect(center=tab_rect.center))

        for idx, (rect, _cat, unit_id) in enumerate(self.troop_buttons):
            cfg = self._agent.get_unit_config(unit_id) or {}
            age_req = int(cfg.get("age_required", 1))
            cost = int(cfg.get("cost", 0))
            unlocked = current_age >= age_req
            affordable = unlocked and gold >= cost
            btn_hover = rect.collidepoint(mouse_pos)

            bg = (CARD_HOVER if btn_hover else CARD) if unlocked else LOCKED
            border = GREEN_OK if affordable else BORDER
            pygame.draw.rect(self.screen, bg, rect, border_radius=10)
            pygame.draw.rect(self.screen, border, rect, width=2 if affordable else 1, border_radius=10)

            swatch = _hex_to_rgb(str(cfg.get("shape_color", "#FFB300")), GOLD)
            pygame.draw.circle(self.screen, swatch, (rect.x + 22, rect.centery), 10)
            pygame.draw.circle(self.screen, TEXT, (rect.x + 22, rect.centery), 10, width=1)

            tags: list[str] = []
            if cfg.get("is_air"):
                tags.append("Air")
            if cfg.get("is_healer"):
                tags.append("Soin")
            if cfg.get("is_explosive"):
                tags.append("Expl.")
            elif float(cfg.get("aoe_radius", 0.0)) > 0.0:
                tags.append("AoE")
            tag_str = f" ({', '.join(tags)})" if tags else ""

            name_s = self._font_body.render(
                f"[{idx + 1}] {cfg.get('name', unit_id)}{tag_str}",
                True,
                TEXT if unlocked else MUTED,
            )
            stats_s = self._font_small.render(
                f"PV {cfg.get('hp', 0)} | Dég {cfg.get('damage', 0)} | Portée {int(cfg.get('range', 0))}",
                True,
                MUTED,
            )
            cost_s = self._font_body.render(
                f"{_fmt_number(cost)} Or", True, GOLD if affordable else RED_ERR
            )
            self.screen.blit(name_s, (rect.x + 42, rect.y + 11))
            self.screen.blit(stats_s, (rect.x + 42, rect.y + 38))
            self.screen.blit(cost_s, (rect.right - cost_s.get_width() - 12, rect.y + 22))

        for p in self._particles:
            p_surf = self._font_heading.render(p.text, True, GOLD)
            self.screen.blit(p_surf, p_surf.get_rect(center=(int(p.x), int(p.y))))

    def _draw_shop_panel(self, state: dict[str, Any]) -> None:
        panel_rect = pygame.Rect(438, 168, WIDTH - 454, 598)
        pygame.draw.rect(self.screen, PANEL, panel_rect, border_radius=12)
        pygame.draw.rect(self.screen, BORDER, panel_rect, width=1, border_radius=12)

        sec1 = self._font_heading.render("Améliorations de Clic", True, GOLD)
        self.screen.blit(sec1, (454, 178))

        sec2 = self._font_heading.render("Bâtiments de Farm Passif", True, GREEN_OK)
        self.screen.blit(sec2, (454, 374))

        sec3 = self._font_heading.render("Tourelles Défensives (Cliquer slot occupé = Revendre 50%)", True, P1_BLUE)
        self.screen.blit(sec3, (454, 616))

        gold = float(state.get("gold", 0))
        current_age = int(state.get("age", 1))
        mouse_pos = pygame.mouse.get_pos()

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
                border = (85, 92, 110)
            elif affordable:
                bg = CARD_HOVER if hovered else CARD
                border = GREEN_OK
            else:
                bg = CARD_HOVER if hovered else CARD
                border = BORDER

            pygame.draw.rect(self.screen, bg, rect, border_radius=8)
            pygame.draw.rect(self.screen, border, rect, width=2 if affordable else 1, border_radius=8)

            name_color = TEXT if unlocked else MUTED
            name_s = self._font_body.render(str(cfg["name"]), True, name_color)
            lvl_s = self._font_small.render(f"Niv. {level}", True, MUTED)
            self.screen.blit(name_s, (rect.x + 12, rect.y + 8))
            self.screen.blit(lvl_s, (rect.right - lvl_s.get_width() - 12, rect.y + 10))

            if category == "click_upgrade":
                bonus_txt = f"+{cfg['gold_per_click_bonus']} Or/clic"
                bonus_col = GOLD
            else:
                bonus_txt = f"+{cfg['gold_per_sec']:.0f} Or/s"
                bonus_col = GREEN_OK

            bonus_s = self._font_small.render(bonus_txt, True, bonus_col if unlocked else MUTED)
            self.screen.blit(bonus_s, (rect.x + 12, rect.y + 36))

            if not unlocked:
                cost_txt = f"Âge {age_req} requis"
                cost_col = RED_ERR
            else:
                cost_txt = f"{_fmt_number(cost)} Or"
                cost_col = GOLD if affordable else RED_ERR

            cost_s = self._font_small.render(cost_txt, True, cost_col)
            self.screen.blit(
                cost_s, (rect.right - cost_s.get_width() - 12, rect.y + 36)
            )

        # Slots de tourelles (1..3)
        turrets = list(state.get("turrets", [""]))
        for s_rect, slot_idx in self.turret_slot_buttons:
            slot_unlocked = slot_idx < len(turrets)
            installed_id = turrets[slot_idx] if slot_unlocked else ""
            is_selected = self._selected_turret_slot == slot_idx
            if not slot_unlocked:
                s_bg = LOCKED
                s_bd = (85, 92, 110)
                lbl = f"Slot {slot_idx + 1} (Verrouillé)"
                col = MUTED
            elif installed_id:
                t_cfg = self._agent.get_turret_config(installed_id) or {}
                refund = self._agent.get_turret_sell_refund(installed_id)
                s_bg = CARD_HOVER if s_rect.collidepoint(mouse_pos) else CARD
                s_bd = AMBER_WAIT
                lbl = f"Slot {slot_idx + 1}: {t_cfg.get('name', installed_id)} (Vendre +{refund})"
                col = GOLD
            else:
                s_bg = CARD_HOVER if (is_selected or s_rect.collidepoint(mouse_pos)) else CARD
                s_bd = P1_BLUE if is_selected else GREEN_OK
                lbl = f"Slot {slot_idx + 1}: Libre" + (" [Sélectionné]" if is_selected else "")
                col = TEXT

            pygame.draw.rect(self.screen, s_bg, s_rect, border_radius=8)
            pygame.draw.rect(self.screen, s_bd, s_rect, width=2 if is_selected else 1, border_radius=8)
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

            t_name = self._font_body.render(str(cfg.get("name", turret_id)), True, TEXT if unlocked else MUTED)
            self.screen.blit(t_name, (b_rect.x + 8, b_rect.y + 8))

            sub_txt = f"Âge {age_req} requis" if not unlocked else f"{_fmt_number(cost)} Or"
            sub_col = RED_ERR if (not unlocked or gold < cost) else GOLD
            t_cost = self._font_small.render(sub_txt, True, sub_col)
            self.screen.blit(t_cost, (b_rect.x + 8, b_rect.y + 36))

    def _draw_footer(self, state: dict[str, Any]) -> None:
        footer_rect = pygame.Rect(16, 774, WIDTH - 32, 36)
        pygame.draw.rect(self.screen, PANEL, footer_rect, border_radius=8)
        pygame.draw.rect(self.screen, BORDER, footer_rect, width=1, border_radius=8)

        last_err = str(state.get("last_error", "")).strip()
        if last_err:
            msg = f"Erreur économie : {last_err}"
            color = RED_ERR
        else:
            msg = (
                f"Prêt — Bus Ingescape : ClickEconomyAgent_P{self._agent.player_id} | "
                "Espace = Cliquer | 1/2/3 = Recruter | S = Sort | U = Âge+ | Échap = Quitter"
            )
            color = MUTED

        msg_s = self._font_small.render(msg, True, color)
        self.screen.blit(msg_s, (30, 784))

    def _draw_match_end_overlay(self, summary: dict[str, Any]) -> None:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((10, 14, 22, 185))
        self.screen.blit(overlay, (0, 0))

        card = pygame.Rect(WIDTH // 2 - 260, HEIGHT // 2 - 185, 520, 370)
        is_victory = bool(summary["is_victory"])
        accent = GREEN_OK if is_victory else RED_ERR
        pygame.draw.rect(self.screen, PANEL, card, border_radius=16)
        pygame.draw.rect(self.screen, accent, card, width=3, border_radius=16)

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

        hover = self.play_again_rect.collidepoint(pygame.mouse.get_pos())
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
        if summary["is_finished"]:
            self._draw_match_end_overlay(summary)
        pygame.display.flip()

    def step(self) -> None:
        dt = self.clock.tick(FPS) / 1000.0
        self.process_events()
        self.update(dt)
        self.render()

    def close(self) -> None:
        pygame.quit()
