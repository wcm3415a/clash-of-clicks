#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  ui.py
#  InputController
#  Clash of Clicks — Phase 2 (Interface Joueur Pygame + Mini-map + Unités Âge 1)
#

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pygame

if TYPE_CHECKING:
    from InputController import InputController

WIDTH = 1100
HEIGHT = 760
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


def _hex_to_rgb(hex_color: str, fallback: tuple[int, int, int] = GOLD) -> tuple[int, int, int]:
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
    """Interface Pygame du poste joueur (Mini-map, Coffre d'Or, Unités Âge 1, Boutique)."""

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

        self._font_title = pygame.font.SysFont("sans", 24, bold=True)
        self._font_heading = pygame.font.SysFont("sans", 18, bold=True)
        self._font_body = pygame.font.SysFont("sans", 15)
        self._font_small = pygame.font.SysFont("sans", 13)
        self._font_big_stat = pygame.font.SysFont("sans", 25, bold=True)

        self._chest_pulse = 0.0
        self._particles: list[FloatingText] = []
        self._last_click_pos: tuple[int, int] = (205, 300)

        self.minimap_rect = pygame.Rect(0, 0, 0, 0)
        self.chest_rect = pygame.Rect(0, 0, 0, 0)
        self.reset_rect = pygame.Rect(0, 0, 0, 0)
        self.troop_buttons: list[tuple[pygame.Rect, str, str]] = []
        self.shop_buttons: list[tuple[pygame.Rect, str, str]] = []
        self._build_layout()

    def _build_layout(self) -> None:
        # Bouton Reset dans le bandeau supérieur
        self.reset_rect = pygame.Rect(WIDTH - 125, 18, 100, 38)

        # Bandeau Mini-map en haut sous l'en-tête
        self.minimap_rect = pygame.Rect(16, 84, WIDTH - 32, 76)

        # Coffre d'Or dans le haut de la colonne gauche (x: 16..394, y: 170..448)
        self.chest_rect = pygame.Rect(95, 224, 220, 152)

        # Boutons recrutement d'unités Âge 1 en bas de la colonne gauche (y: 456..704)
        self.troop_buttons.clear()
        troop_y_start = 490
        troop_h = 62
        troop_gap = 10
        for idx, cfg in enumerate(self._agent.age1_units_config[:3]):
            rect = pygame.Rect(
                30,
                troop_y_start + idx * (troop_h + troop_gap),
                350,
                troop_h,
            )
            self.troop_buttons.append((rect, "troop", str(cfg["id"])))

        # Grille boutique dans la colonne droite (x: 408..1084, y: 170..704)
        self.shop_buttons.clear()
        col_x = 425
        card_w = 312
        card_h = 84
        gap_x = 16
        gap_y = 12

        # 1. Améliorations de clic (2x2)
        upgrade_y_start = 208
        for idx, cfg in enumerate(self._agent.click_upgrades_config):
            col = idx % 2
            row = idx // 2
            rect = pygame.Rect(
                col_x + col * (card_w + gap_x),
                upgrade_y_start + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            self.shop_buttons.append((rect, "click_upgrade", str(cfg["id"])))

        # 2. Bâtiments de farm passif (2x3)
        building_y_start = 438
        for idx, cfg in enumerate(self._agent.farm_buildings_config):
            col = idx % 2
            row = idx // 2
            rect = pygame.Rect(
                col_x + col * (card_w + gap_x),
                building_y_start + row * (card_h + gap_y),
                card_w,
                card_h,
            )
            self.shop_buttons.append((rect, "building", str(cfg["id"])))

    def _trigger_click_feedback(self, pos: tuple[int, int] | None = None) -> None:
        state = self._agent.get_resources_state()
        gpc = state.get("gold_per_click", 1)
        px, py = pos if pos is not None else self.chest_rect.center
        self._chest_pulse = 1.0
        self._particles.append(
            FloatingText(text=f"+{gpc} Or", x=float(px), y=float(py - 18))
        )

    def handle_click(self, pos: tuple[int, int]) -> str | None:
        if self.chest_rect.collidepoint(pos):
            self._agent.emit_click_farm()
            self._trigger_click_feedback(pos)
            return "click_farm"

        if self.reset_rect.collidepoint(pos):
            self._agent.emit_reset_game()
            self._particles.clear()
            return "reset_game"

        for rect, category, item_id in self.troop_buttons:
            if rect.collidepoint(pos):
                self._agent.emit_action_request(category, item_id)
                return f"{category}:{item_id}"

        for rect, category, item_id in self.shop_buttons:
            if rect.collidepoint(pos):
                self._agent.emit_action_request(category, item_id)
                return f"{category}:{item_id}"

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
                elif event.key in troop_hotkeys:
                    idx = troop_hotkeys.index(event.key)
                    if idx < len(self.troop_buttons):
                        _, category, item_id = self.troop_buttons[idx]
                        self._agent.emit_action_request(category, item_id)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._last_click_pos = event.pos
                self.handle_click(event.pos)

    def update(self, dt: float) -> None:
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
        badge_rect = pygame.Rect(28, 17, 168, 52)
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
            ("OR", f"{gold_val}", GOLD, 230),
            ("OR / SEC", f"+{gps_val}/s", GREEN_OK, 400),
            ("OR / CLIC", f"+{gpc_val}", GOLD_DARK, 570),
            ("XP", f"{xp_val}", BLUE_XP, 730),
        ]
        for label, value_str, color, x_pos in stats:
            lbl_s = self._font_small.render(label, True, MUTED)
            val_s = self._font_big_stat.render(value_str, True, color)
            self.screen.blit(lbl_s, (x_pos, 18))
            self.screen.blit(val_s, (x_pos, 37))

        connected = self._agent.economy_connected
        dot_color = GREEN_OK if connected else AMBER_WAIT
        status_label = "Éco OK" if connected else "Attente..."
        pygame.draw.circle(self.screen, dot_color, (875, 43), 6)
        conn_s = self._font_small.render(status_label, True, MUTED)
        self.screen.blit(conn_s, (888, 35))

        hover_reset = self.reset_rect.collidepoint(pygame.mouse.get_pos())
        reset_bg = (165, 58, 58) if hover_reset else (130, 46, 46)
        pygame.draw.rect(self.screen, reset_bg, self.reset_rect, border_radius=8)
        pygame.draw.rect(self.screen, RED_ERR, self.reset_rect, width=1, border_radius=8)
        reset_s = self._font_body.render("Reset", True, TEXT)
        self.screen.blit(
            reset_s, reset_s.get_rect(center=self.reset_rect.center)
        )

    def _draw_minimap_banner(self, world: dict[str, Any]) -> None:
        rect = self.minimap_rect
        pygame.draw.rect(self.screen, PANEL, rect, border_radius=12)
        pygame.draw.rect(self.screen, BORDER, rect, width=1, border_radius=12)

        bases = world.get("bases", {})
        p1 = bases.get("p1", {"hp": 1000, "max_hp": 1000, "age": 1})
        p2 = bases.get("p2", {"hp": 1000, "max_hp": 1000, "age": 1})
        status = str(world.get("match_status", "waiting"))
        elapsed = int(world.get("elapsed_sec", 0))
        units = world.get("units", [])

        # Titre / Statut match en haut du bandeau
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
            status_txt = (
                f"FRONT 1D — EN COURS {mins:02d}:{secs:02d} | Unités actives : {len(units)}"
            )
            status_col = GOLD

        st_surf = self._font_small.render(status_txt, True, status_col)
        self.screen.blit(
            st_surf, st_surf.get_rect(center=(rect.centerx, rect.y + 14))
        )

        # Bases & barres de PV (gauche P1, droite P2)
        bar_w = 150
        bar_h = 12
        p1_hp = max(0, int(p1.get("hp", 1000)))
        p1_max = max(1, int(p1.get("max_hp", 1000)))
        p2_hp = max(0, int(p2.get("hp", 1000)))
        p2_max = max(1, int(p2.get("max_hp", 1000)))

        p1_tag = "J1 (VOUS)" if self._agent.player_id == 1 else "J1"
        p2_tag = "J2 (VOUS)" if self._agent.player_id == 2 else "J2"

        p1_lbl = self._font_small.render(f"{p1_tag} {p1_hp}/{p1_max}", True, P1_BLUE)
        self.screen.blit(p1_lbl, (rect.x + 16, rect.y + 24))
        p1_bg = pygame.Rect(rect.x + 16, rect.y + 44, bar_w, bar_h)
        pygame.draw.rect(self.screen, (20, 24, 34), p1_bg, border_radius=4)
        p1_fill_w = max(0, int(round(bar_w * min(1.0, p1_hp / p1_max))))
        if p1_fill_w > 0:
            pygame.draw.rect(
                self.screen, P1_BLUE, (p1_bg.x, p1_bg.y, p1_fill_w, bar_h), border_radius=4
            )

        p2_lbl = self._font_small.render(f"{p2_tag} {p2_hp}/{p2_max}", True, P2_RED)
        self.screen.blit(p2_lbl, (rect.right - p2_lbl.get_width() - 16, rect.y + 24))
        p2_bg = pygame.Rect(rect.right - bar_w - 16, rect.y + 44, bar_w, bar_h)
        pygame.draw.rect(self.screen, (20, 24, 34), p2_bg, border_radius=4)
        p2_fill_w = max(0, int(round(bar_w * min(1.0, p2_hp / p2_max))))
        if p2_fill_w > 0:
            pygame.draw.rect(
                self.screen, P2_RED, (p2_bg.x, p2_bg.y, p2_fill_w, bar_h), border_radius=4
            )

        # Piste 1D centrale entre les deux barres de PV
        track_left = p1_bg.right + 22
        track_right = p2_bg.left - 22
        track_w = max(60, track_right - track_left)
        track_y = rect.y + 48
        track_rect = pygame.Rect(track_left, track_y - 3, track_w, 6)
        pygame.draw.rect(self.screen, (52, 60, 80), track_rect, border_radius=3)

        # Repères des deux extrémités
        pygame.draw.circle(self.screen, P1_BLUE, (track_left, track_y), 5)
        pygame.draw.circle(self.screen, P2_RED, (track_right, track_y), 5)

        # Marqueurs d'unités normalisés sur [0.0, 1.0]
        for unit in units:
            if not isinstance(unit, dict):
                continue
            x_norm = max(0.0, min(1.0, float(unit.get("x", 0.0))))
            ux = int(round(track_left + x_norm * track_w))
            owner = int(unit.get("owner", 1))
            u_type = str(unit.get("type", "barbare"))
            u_state = str(unit.get("state", "moving"))
            cfg = self._agent.get_unit_config(u_type) or {}
            fill_col = _hex_to_rgb(str(cfg.get("shape_color", "#FFB300")), GOLD)
            outline_col = P1_BLUE if owner == 1 else P2_RED
            uy = track_y - 9 if owner == 1 else track_y + 9

            if u_state == "attacking":
                pygame.draw.circle(self.screen, GOLD, (ux, uy), 8, width=1)
            pygame.draw.circle(self.screen, fill_col, (ux, uy), 6)
            pygame.draw.circle(self.screen, outline_col, (ux, uy), 6, width=2)

    def _draw_left_panel(self, state: dict[str, Any]) -> None:
        panel_rect = pygame.Rect(16, 170, 378, 534)
        pygame.draw.rect(self.screen, PANEL, panel_rect, border_radius=12)
        pygame.draw.rect(self.screen, BORDER, panel_rect, width=1, border_radius=12)

        title_s = self._font_heading.render("Récolte Active", True, TEXT)
        self.screen.blit(title_s, (32, 182))
        hint_s = self._font_small.render(
            "Cliquez sur le coffre (ou touche Espace)", True, MUTED
        )
        self.screen.blit(hint_s, (32, 204))

        mouse_pos = pygame.mouse.get_pos()
        hovered = self.chest_rect.collidepoint(mouse_pos)
        scale_offset = int(round(self._chest_pulse * 8))
        draw_rect = self.chest_rect.inflate(
            (6 if hovered else 0) - scale_offset,
            (6 if hovered else 0) - scale_offset,
        )

        shadow = draw_rect.move(0, 8)
        pygame.draw.ellipse(
            self.screen,
            (14, 17, 24),
            pygame.Rect(shadow.x + 14, shadow.bottom - 20, shadow.w - 28, 24),
        )

        body_rect = pygame.Rect(
            draw_rect.x, draw_rect.y + 36, draw_rect.w, draw_rect.h - 36
        )
        lid_rect = pygame.Rect(draw_rect.x - 4, draw_rect.y + 6, draw_rect.w + 8, 44)
        pygame.draw.rect(self.screen, WOOD, body_rect, border_radius=12)
        pygame.draw.rect(self.screen, WOOD_LIGHT, lid_rect, border_radius=14)

        strap_w = 16
        pygame.draw.rect(
            self.screen,
            GOLD_DARK,
            pygame.Rect(draw_rect.x + 26, draw_rect.y + 8, strap_w, draw_rect.h - 10),
            border_radius=4,
        )
        pygame.draw.rect(
            self.screen,
            GOLD_DARK,
            pygame.Rect(draw_rect.right - 42, draw_rect.y + 8, strap_w, draw_rect.h - 10),
            border_radius=4,
        )
        pygame.draw.rect(
            self.screen,
            GOLD,
            pygame.Rect(draw_rect.x - 4, draw_rect.y + 40, draw_rect.w + 8, 10),
            border_radius=4,
        )

        lock_rect = pygame.Rect(draw_rect.centerx - 14, draw_rect.y + 34, 28, 32)
        pygame.draw.rect(self.screen, GOLD, lock_rect, border_radius=6)
        pygame.draw.circle(self.screen, (50, 36, 12), lock_rect.center, 4)

        border_col = GOLD if hovered else GOLD_DARK
        pygame.draw.rect(self.screen, border_col, body_rect, width=2, border_radius=12)
        pygame.draw.rect(self.screen, border_col, lid_rect, width=2, border_radius=14)

        gpc = state.get("gold_per_click", 1)
        chest_lbl = self._font_heading.render(f"+{gpc} Or / clic", True, GOLD)
        self.screen.blit(
            chest_lbl, chest_lbl.get_rect(center=(draw_rect.centerx, draw_rect.bottom + 20))
        )

        clicks_s = self._font_small.render(
            f"Clics session : {self._agent.total_clicks}", True, MUTED
        )
        self.screen.blit(
            clicks_s, clicks_s.get_rect(center=(draw_rect.centerx, draw_rect.bottom + 42))
        )

        # Section Recrutement Unités (Âge 1)
        pygame.draw.line(self.screen, BORDER, (30, 446), (380, 446), 1)
        troop_sec = self._font_heading.render("Recrutement Unités (Âge 1)", True, P1_BLUE)
        self.screen.blit(troop_sec, (32, 456))

        gold = float(state.get("gold", 0))
        current_age = int(state.get("age", 1))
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

            name_s = self._font_body.render(
                f"[{idx + 1}] {cfg.get('name', unit_id)}", True, TEXT if unlocked else MUTED
            )
            stats_s = self._font_small.render(
                f"PV {cfg.get('hp', 0)} | Dég {cfg.get('damage', 0)} | Portée {int(cfg.get('range', 0))}",
                True,
                MUTED,
            )
            cost_s = self._font_body.render(
                f"{cost} Or", True, GOLD if affordable else RED_ERR
            )
            self.screen.blit(name_s, (rect.x + 42, rect.y + 10))
            self.screen.blit(stats_s, (rect.x + 42, rect.y + 34))
            self.screen.blit(cost_s, (rect.right - cost_s.get_width() - 12, rect.y + 18))

        for p in self._particles:
            p_surf = self._font_heading.render(p.text, True, GOLD)
            self.screen.blit(p_surf, p_surf.get_rect(center=(int(p.x), int(p.y))))

    def _draw_shop_panel(self, state: dict[str, Any]) -> None:
        panel_rect = pygame.Rect(408, 170, WIDTH - 424, 534)
        pygame.draw.rect(self.screen, PANEL, panel_rect, border_radius=12)
        pygame.draw.rect(self.screen, BORDER, panel_rect, width=1, border_radius=12)

        sec1 = self._font_heading.render("Améliorations de Clic", True, GOLD)
        self.screen.blit(sec1, (425, 180))

        sec2 = self._font_heading.render("Bâtiments de Farm Passif", True, GREEN_OK)
        self.screen.blit(sec2, (425, 408))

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

            pygame.draw.rect(self.screen, bg, rect, border_radius=10)
            pygame.draw.rect(self.screen, border, rect, width=2 if affordable else 1, border_radius=10)

            name_color = TEXT if unlocked else MUTED
            name_s = self._font_body.render(str(cfg["name"]), True, name_color)
            lvl_s = self._font_small.render(f"Niv. {level}", True, MUTED)
            self.screen.blit(name_s, (rect.x + 12, rect.y + 10))
            self.screen.blit(lvl_s, (rect.right - lvl_s.get_width() - 12, rect.y + 12))

            if category == "click_upgrade":
                bonus_txt = f"+{cfg['gold_per_click_bonus']} Or/clic"
                bonus_col = GOLD
            else:
                bonus_txt = f"+{cfg['gold_per_sec']:.0f} Or/s"
                bonus_col = GREEN_OK

            bonus_s = self._font_small.render(bonus_txt, True, bonus_col if unlocked else MUTED)
            self.screen.blit(bonus_s, (rect.x + 12, rect.y + 42))

            if not unlocked:
                cost_txt = f"Âge {age_req} requis"
                cost_col = RED_ERR
            else:
                cost_txt = f"Coût : {_fmt_number(cost)} Or"
                cost_col = GOLD if affordable else RED_ERR

            cost_s = self._font_small.render(cost_txt, True, cost_col)
            self.screen.blit(
                cost_s, (rect.right - cost_s.get_width() - 12, rect.y + 42)
            )

    def _draw_footer(self, state: dict[str, Any]) -> None:
        footer_rect = pygame.Rect(16, 712, WIDTH - 32, 36)
        pygame.draw.rect(self.screen, PANEL, footer_rect, border_radius=8)
        pygame.draw.rect(self.screen, BORDER, footer_rect, width=1, border_radius=8)

        last_err = str(state.get("last_error", "")).strip()
        if last_err:
            msg = f"Erreur économie : {last_err}"
            color = RED_ERR
        else:
            msg = (
                f"Prêt — Bus Ingescape : ClickEconomyAgent_P{self._agent.player_id} | "
                "Espace = Cliquer | 1/2/3 = Recruter unité | Échap = Quitter"
            )
            color = MUTED

        msg_s = self._font_small.render(msg, True, color)
        self.screen.blit(msg_s, (30, 722))

    def render(self) -> None:
        state = self._agent.get_resources_state()
        world = self._agent.get_world_state()
        self.screen.fill(BG)
        self._draw_header(state)
        self._draw_minimap_banner(world)
        self._draw_left_panel(state)
        self._draw_shop_panel(state)
        self._draw_footer(state)
        pygame.display.flip()

    def step(self) -> None:
        dt = self.clock.tick(FPS) / 1000.0
        self.process_events()
        self.update(dt)
        self.render()

    def close(self) -> None:
        pygame.quit()
