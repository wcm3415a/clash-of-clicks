#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  CentralDisplay.py
#  CentralDisplay
#  Clash of Clicks — Phase 3
#

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import ingescape as igs


class Singleton(type):
    _instances: dict[type, Any] = {}

    def __call__(cls, *args: Any, **kwargs: Any) -> Any:
        if cls not in cls._instances:
            cls._instances[cls] = super(Singleton, cls).__call__(*args, **kwargs)
        return cls._instances[cls]


def _default_config_path() -> Path:
    return Path(__file__).resolve().parents[2] / "config" / "config.json"


STATIC_TOKENS = (
    "LANE",
    "BASE_P1",
    "BASE_P2",
    "HP_BG_P1",
    "HP_FILL_P1",
    "HP_TXT_P1",
    "HP_BG_P2",
    "HP_FILL_P2",
    "HP_TXT_P2",
    "BANNER",
)

TURRET_COLORS: dict[str, tuple[str, str]] = {
    "tour_archers": ("rectangle", "#8D6E63"),
    "canon": ("ellipse", "#78909C"),
    "mortier": ("ellipse", "#FF7043"),
    "tour_enfer": ("rectangle", "#E53935"),
}

SPELL_COLORS: dict[str, str] = {
    "pluie_fleches": "#FFB300",
    "sort_guerison": "#66BB6A",
    "sort_foudre": "#29B6F6",
    "pluie_meteores": "#E53935",
}


class CentralDisplay(metaclass=Singleton):
    """Pilote du Whiteboard natif Ingescape (Moniteur 3) avec dirty checking à 15 FPS."""

    def __init__(self, config_path: Path | str | None = None) -> None:
        self._lock = threading.RLock()
        self._config_path: Path = (
            Path(config_path) if config_path is not None else _default_config_path()
        )
        self._config: dict[str, Any] = self._load_config(self._config_path)

        sim = self._config["simulation"]
        self._whiteboard_fps: int = max(1, int(sim.get("whiteboard_fps", 15)))
        self._render_tick_ms: int = max(1, int(round(1000.0 / self._whiteboard_fps)))

        self._ages_by_level: dict[int, dict[str, Any]] = {
            int(item["level"]): item for item in self._config.get("ages", [])
        }
        self._units_cfg: dict[str, dict[str, Any]] = {
            str(item["id"]): item for item in self._config.get("units", [])
        }

        self._wb_width: int = 1200
        self._wb_height: int = 600
        self._whiteboard_connected: bool = False
        self._world_state: dict[str, Any] = {}
        self._pending_chat_events: list[str] = []

        self._last_action: str = ""
        self._last_ui_error: str = ""
        self._last_match_status: str | None = None
        self._last_bg_color: str | None = None
        self._last_title: str | None = None
        self._last_labels_visible: bool | None = None
        self._victory_stats_announced: bool = False

        self._rpc_updates_sent: int = 0
        self._noop_ticks: int = 0

        self._title_o: str = ""
        self._background_color_o: str = ""
        self._chat_message_o: str = ""
        self._labels_visible_o: bool = False

        self.clean_ids()

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def clean_ids(self) -> None:
        with self._lock:
            self._static_ids: dict[str, int] = {}
            self._pending_static: set[str] = set()
            self._age_badge_ids: dict[str, int] = {}
            self._pending_age_badges: set[str] = set()
            self._turret_ids: dict[str, int] = {}
            self._pending_turrets: set[str] = set()
            self._orphaned_turret_keys: set[str] = set()
            self._spell_ids: dict[str, int] = {}
            self._pending_spells: set[str] = set()
            self._orphaned_spell_keys: set[str] = set()
            self._unit_ids: dict[str, int] = {}
            self._pending_units: set[str] = set()
            self._orphaned_unit_uids: set[str] = set()
            self._summary_ids: dict[str, int] = {}
            self._pending_summary: set[str] = set()
            self._orphaned_summary_keys: set[str] = set()
            self._last_rendered: dict[str, dict[str, Any]] = {}

    # --- Properties ---
    @property
    def render_tick_ms(self) -> int:
        return self._render_tick_ms

    @property
    def whiteboard_fps(self) -> int:
        return self._whiteboard_fps

    @property
    def whiteboard_connected(self) -> bool:
        with self._lock:
            return self._whiteboard_connected

    @property
    def whiteboard_width(self) -> int:
        with self._lock:
            return self._wb_width

    @property
    def whiteboard_height(self) -> int:
        with self._lock:
            return self._wb_height

    @property
    def last_action(self) -> str:
        with self._lock:
            return self._last_action

    @property
    def last_ui_error(self) -> str:
        with self._lock:
            return self._last_ui_error

    @property
    def rpc_updates_sent(self) -> int:
        with self._lock:
            return self._rpc_updates_sent

    @property
    def noop_ticks(self) -> int:
        with self._lock:
            return self._noop_ticks

    @property
    def static_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._static_ids)

    @property
    def unit_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._unit_ids)

    @property
    def turret_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._turret_ids)

    @property
    def spell_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._spell_ids)

    @property
    def age_badge_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._age_badge_ids)

    @property
    def summary_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._summary_ids)

    @property
    def total_tracked_elements(self) -> int:
        with self._lock:
            return (
                len(self._static_ids)
                + len(self._age_badge_ids)
                + len(self._turret_ids)
                + len(self._spell_ids)
                + len(self._unit_ids)
                + len(self._summary_ids)
            )

    @property
    def title_o(self) -> str:
        return self._title_o

    @title_o.setter
    def title_o(self, value: str) -> None:
        self._title_o = value
        if self._title_o is not None:
            igs.output_set_string("title", self._title_o)

    @property
    def background_color_o(self) -> str:
        return self._background_color_o

    @background_color_o.setter
    def background_color_o(self, value: str) -> None:
        self._background_color_o = value
        if self._background_color_o is not None:
            igs.output_set_string("backgroundColor", self._background_color_o)

    @property
    def chat_message_o(self) -> str:
        return self._chat_message_o

    @chat_message_o.setter
    def chat_message_o(self, value: str) -> None:
        self._chat_message_o = value
        if self._chat_message_o is not None:
            igs.output_set_string("chatMessage", self._chat_message_o)

    @property
    def labels_visible_o(self) -> bool:
        return self._labels_visible_o

    @labels_visible_o.setter
    def labels_visible_o(self, value: bool) -> None:
        self._labels_visible_o = bool(value)
        igs.output_set_bool("labelsVisible", self._labels_visible_o)

    # --- Ingescape lifecycle & Whiteboard callbacks ---
    def on_agent_event(self, event: int, name: str) -> None:
        if name != "Whiteboard":
            return
        with self._lock:
            if event == igs.AGENT_KNOWS_US:
                self._whiteboard_connected = True
                self.clean_ids()
                self._last_bg_color = None
                self._last_title = None
                self._last_labels_visible = None
                self._victory_stats_announced = False
                igs.service_call("Whiteboard", "clear", None, None)
                igs.service_call("Whiteboard", "hideLabels", None, None)
                igs.service_call("Whiteboard", "getWhiteboardSize", None, None)
                self._set_native_defaults()
                self.chat_message_o = "Arène Clash of Clicks connectée !"
            elif event == igs.AGENT_EXITED:
                self._whiteboard_connected = False
                self.clean_ids()

    def _set_native_defaults(self) -> None:
        title = "Clash of Clicks — 1v1 Arena"
        if self._last_title != title:
            self.title_o = title
            self._last_title = title
        if self._last_labels_visible is not False:
            self.labels_visible_o = False
            self._last_labels_visible = False
        bg = self._bg_color_for_status(self._world_state.get("match_status", "waiting"))
        if self._last_bg_color != bg:
            self.background_color_o = bg
            self._last_bg_color = bg

    def _active_turret_keys(self) -> set[str]:
        keys: set[str] = set()
        bases = self._world_state.get("bases", {})
        for pkey in ("p1", "p2"):
            bdata = bases.get(pkey, {})
            slots = bdata.get("turret_slots")
            if isinstance(slots, list):
                for idx, tid in enumerate(slots):
                    if tid:
                        keys.add(f"{pkey}:{idx}")
            else:
                for idx, tid in enumerate(bdata.get("turrets", [])):
                    if tid:
                        keys.add(f"{pkey}:{idx}")
        return keys

    def _active_spell_keys(self) -> set[str]:
        keys: set[str] = set()
        for sp in self._world_state.get("active_spells", []):
            if isinstance(sp, dict) and sp.get("id"):
                keys.add(f"{sp.get('owner', 1)}:{sp['id']}")
        return keys

    def element_created(self, element_id: int, token: str) -> None:
        with self._lock:
            if not token:
                return
            if token in STATIC_TOKENS:
                if token in self._pending_static:
                    self._pending_static.discard(token)
                    self._static_ids[token] = int(element_id)
                else:
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("AGE_BADGE:"):
                key = token.split(":", 1)[1]
                if key in self._pending_age_badges:
                    self._pending_age_badges.discard(key)
                    self._age_badge_ids[key] = int(element_id)
                else:
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("TURRET:"):
                key = token.split(":", 1)[1]
                is_pending = key in self._pending_turrets
                self._pending_turrets.discard(key)
                if (
                    is_pending
                    and key in self._active_turret_keys()
                    and key not in self._orphaned_turret_keys
                ):
                    self._turret_ids[key] = int(element_id)
                else:
                    self._orphaned_turret_keys.discard(key)
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("SPELL:"):
                key = token.split(":", 1)[1]
                is_pending = key in self._pending_spells
                self._pending_spells.discard(key)
                if (
                    is_pending
                    and key in self._active_spell_keys()
                    and key not in self._orphaned_spell_keys
                ):
                    self._spell_ids[key] = int(element_id)
                else:
                    self._orphaned_spell_keys.discard(key)
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("SUMMARY:"):
                key = token.split(":", 1)[1]
                is_pending = key in self._pending_summary
                self._pending_summary.discard(key)
                finished = str(self._world_state.get("match_status", "")) in (
                    "p1_win",
                    "p2_win",
                )
                if (
                    is_pending
                    and finished
                    and key not in self._orphaned_summary_keys
                ):
                    self._summary_ids[key] = int(element_id)
                else:
                    self._orphaned_summary_keys.discard(key)
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("UNIT:"):
                uid = token.split(":", 1)[1]
                is_pending = uid in self._pending_units
                self._pending_units.discard(uid)
                alive_uids = {
                    str(u.get("id", ""))
                    for u in self._world_state.get("units", [])
                    if isinstance(u, dict)
                }
                if (
                    is_pending
                    and uid in alive_uids
                    and uid not in self._orphaned_unit_uids
                ):
                    self._unit_ids[uid] = int(element_id)
                else:
                    self._orphaned_unit_uids.discard(uid)
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)

    def on_action_result(self, succeeded: bool, token: str | None = None) -> None:
        del token
        if succeeded:
            return
        with self._lock:
            igs.error("Erreur lors de la mise à jour d'un élément sur le Whiteboard")
            has_elements = bool(
                self._static_ids
                or self._unit_ids
                or self._turret_ids
                or self._spell_ids
                or self._age_badge_ids
                or self._summary_ids
                or self._pending_static
                or self._pending_age_badges
                or self._pending_turrets
                or self._pending_spells
                or self._pending_units
                or self._pending_summary
            )
            if has_elements:
                igs.service_call("Whiteboard", "clear", None, None)
                self.clean_ids()

    def on_whiteboard_width(self, width: Any) -> None:
        try:
            w = int(width)
        except (TypeError, ValueError):
            return
        if w <= 0:
            return
        with self._lock:
            if w != self._wb_width:
                self._wb_width = w
                self._reset_scene_for_resize()

    def on_whiteboard_height(self, height: Any) -> None:
        try:
            h = int(height)
        except (TypeError, ValueError):
            return
        if h <= 0:
            return
        with self._lock:
            if h != self._wb_height:
                self._wb_height = h
                self._reset_scene_for_resize()

    def on_whiteboard_size_result(self, width: Any, height: Any) -> None:
        try:
            w = int(width)
            h = int(height)
        except (TypeError, ValueError):
            return
        if w <= 0 or h <= 0:
            return
        with self._lock:
            if w != self._wb_width or h != self._wb_height:
                self._wb_width = w
                self._wb_height = h
                self._reset_scene_for_resize()

    def _reset_scene_for_resize(self) -> None:
        if self._whiteboard_connected and (
            self._static_ids or self._unit_ids or self._pending_static or self._pending_units
        ):
            igs.service_call("Whiteboard", "clear", None, None)
            self.clean_ids()

    def on_last_action(self, value: Any) -> None:
        with self._lock:
            self._last_action = "" if value is None else str(value)
            igs.debug(f"[Whiteboard] lastAction={self._last_action}")

    def on_ui_error(self, value: Any) -> None:
        msg = "" if value is None else str(value).strip()
        with self._lock:
            self._last_ui_error = msg
            if not msg:
                return
            igs.error(f"[Whiteboard] ui_error: {msg}")
            if self._whiteboard_connected and (
                self._static_ids
                or self._unit_ids
                or self._turret_ids
                or self._spell_ids
                or self._age_badge_ids
                or self._summary_ids
            ):
                igs.service_call("Whiteboard", "clear", None, None)
                self.clean_ids()

    # --- Game inputs ---
    def on_world_state(self, payload_str: str) -> bool:
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        try:
            data = json.loads(payload_str)
        except (json.JSONDecodeError, TypeError):
            igs.warn("[CentralDisplay] world_state JSON invalide")
            return False

        if not isinstance(data, dict):
            return False

        with self._lock:
            self._world_state = data
            for ev in data.get("events", []):
                if isinstance(ev, dict):
                    label = str(ev.get("label", "")).strip()
                    if label:
                        self._pending_chat_events.append(label)
        return True

    def on_reset_game(self) -> None:
        with self._lock:
            self._world_state = {}
            self._pending_chat_events.clear()
            self._last_match_status = None
            self._victory_stats_announced = False
            self.clean_ids()
            igs.output_set_impulsion("clear")
            if self._whiteboard_connected:
                igs.service_call("Whiteboard", "clear", None, None)
                self.background_color_o = "#1A2230"
                self._last_bg_color = "#1A2230"
                self.chat_message_o = "Partie réinitialisée !"

    # --- Rendering & Dirty Checking ---
    @staticmethod
    def _bg_color_for_status(status: str) -> str:
        if status == "p1_win":
            return "#1B3B2B"
        if status == "p2_win":
            return "#3B1B24"
        return "#1A2230"

    @staticmethod
    def _hp_bar_color(ratio: float) -> str:
        if ratio > 0.5:
            return "#43B581"
        if ratio > 0.25:
            return "#F5A623"
        return "#EB5757"

    @staticmethod
    def _banner_for_status(status: str, elapsed_sec: int) -> tuple[str, str]:
        mins = elapsed_sec // 60
        secs = elapsed_sec % 60
        if status == "waiting":
            return "CLASH OF CLICKS — EN ATTENTE", "#E0E6F0"
        if status == "p1_win":
            return "VICTOIRE JOUEUR 1 !", "#43B581"
        if status == "p2_win":
            return "VICTOIRE JOUEUR 2 !", "#EF5350"
        return f"COMBAT EN COURS | {mins:02d}:{secs:02d}", "#FFD54F"

    def _add_shape(
        self,
        token: str,
        shape_type: str,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str,
        stroke: str,
        stroke_width: float,
        initial_state: dict[str, Any],
    ) -> None:
        igs.service_call(
            "Whiteboard",
            "addShape",
            (
                shape_type,
                float(round(x, 1)),
                float(round(y, 1)),
                float(round(w, 1)),
                float(round(h, 1)),
                fill,
                stroke,
                float(stroke_width),
            ),
            token,
        )
        self._last_rendered[token] = initial_state
        self._rpc_updates_sent += 1

    def _add_text(
        self,
        token: str,
        text: str,
        x: float,
        y: float,
        color: str,
        initial_state: dict[str, Any],
    ) -> None:
        igs.service_call(
            "Whiteboard",
            "addText",
            (text, float(round(x, 1)), float(round(y, 1)), color),
            token,
        )
        self._last_rendered[token] = initial_state
        self._rpc_updates_sent += 1

    def timer_timeout(self) -> None:
        with self._lock:
            if not self._whiteboard_connected:
                return

            ops_this_tick = 0

            while self._pending_chat_events:
                msg = self._pending_chat_events.pop(0)
                self.chat_message_o = msg
                ops_this_tick += 1

            wb_w = float(self._wb_width)
            wb_h = float(self._wb_height)
            lane_left = wb_w * 0.12
            lane_right = wb_w * 0.88
            lane_w = max(100.0, lane_right - lane_left)
            lane_y = wb_h * 0.65

            default_hp = int(self._ages_by_level.get(1, {}).get("hdv_max_hp", 1000))
            bases = self._world_state.get("bases", {})
            p1 = bases.get("p1", {"hp": default_hp, "max_hp": default_hp, "age": 1})
            p2 = bases.get("p2", {"hp": default_hp, "max_hp": default_hp, "age": 1})
            status = str(self._world_state.get("match_status", "waiting"))
            elapsed_sec = int(self._world_state.get("elapsed_sec", 0))

            bg = self._bg_color_for_status(status)
            if self._last_bg_color != bg:
                self.background_color_o = bg
                self._last_bg_color = bg
                ops_this_tick += 1

            # 1. Sol de la ligne 1D
            if "LANE" not in self._static_ids and "LANE" not in self._pending_static:
                self._pending_static.add("LANE")
                self._add_shape(
                    "LANE",
                    "rectangle",
                    lane_left,
                    lane_y,
                    lane_w,
                    12.0,
                    "#37474F",
                    "#607D8B",
                    2.0,
                    {},
                )
                ops_this_tick += 1

            # 2. Bases HDV, badges d'Âge & Barres de PV
            base_w = max(48.0, wb_w * 0.07)
            base_h = max(72.0, wb_h * 0.18)
            bar_w = max(110.0, wb_w * 0.15)
            bar_h = 16.0

            p1_age = int(p1.get("age", 1))
            p2_age = int(p2.get("age", 1))
            p1_age_cfg = self._ages_by_level.get(p1_age, {})
            p2_age_cfg = self._ages_by_level.get(p2_age, {})
            p1_fill = str(p1_age_cfg.get("theme_color", "#8D6E63"))
            p2_fill = str(p2_age_cfg.get("theme_color", "#8D6E63"))

            base_specs = [
                ("p1", "BASE_P1", "HP_BG_P1", "HP_FILL_P1", "HP_TXT_P1", 1, p1, p1_age_cfg, p1_fill, "#42A5F5", wb_w * 0.03),
                ("p2", "BASE_P2", "HP_BG_P2", "HP_FILL_P2", "HP_TXT_P2", 2, p2, p2_age_cfg, p2_fill, "#EF5350", wb_w - wb_w * 0.03 - base_w),
            ]
            active_turrets: dict[str, tuple[str, float, float]] = {}

            for pkey, base_tok, hp_bg_tok, hp_fill_tok, hp_txt_tok, pid, bdata, age_cfg, bfill, bstroke, bx in base_specs:
                by = lane_y - base_h
                age_lvl = int(bdata.get("age", 1))
                age_name = str(age_cfg.get("name", f"Âge {age_lvl}"))

                if base_tok not in self._static_ids and base_tok not in self._pending_static:
                    self._pending_static.add(base_tok)
                    self._add_shape(
                        base_tok,
                        "rectangle",
                        bx,
                        by,
                        base_w,
                        base_h,
                        bfill,
                        bstroke,
                        4.0,
                        {"fill": bfill},
                    )
                    ops_this_tick += 1
                elif base_tok in self._static_ids:
                    prev = self._last_rendered.get(base_tok, {})
                    if prev.get("fill") != bfill:
                        igs.service_call(
                            "Whiteboard",
                            "setStringProperty",
                            (self._static_ids[base_tok], "fill", bfill),
                            None,
                        )
                        prev["fill"] = bfill
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

                # Badge/toit d'âge sur l'HDV (évolue en couleur et largeur avec l'âge)
                badge_w = round(min(base_w, base_w * (0.45 + 0.14 * age_lvl)), 1)
                badge_x = round(bx + (base_w - badge_w) / 2.0, 1)
                badge_y = round(by - 14.0, 1)
                badge_tok = f"AGE_BADGE:{pkey}"
                if pkey not in self._age_badge_ids and pkey not in self._pending_age_badges:
                    self._pending_age_badges.add(pkey)
                    self._add_shape(
                        badge_tok,
                        "rectangle",
                        badge_x,
                        badge_y,
                        badge_w,
                        12.0,
                        bfill,
                        "#FFD54F",
                        2.0,
                        {"fill": bfill, "width": badge_w},
                    )
                    ops_this_tick += 1
                elif pkey in self._age_badge_ids:
                    eid = self._age_badge_ids[pkey]
                    prev = self._last_rendered.setdefault(badge_tok, {})
                    if prev.get("fill") != bfill:
                        igs.service_call(
                            "Whiteboard",
                            "setStringProperty",
                            (eid, "fill", bfill),
                            None,
                        )
                        prev["fill"] = bfill
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                    if prev.get("width") != badge_w:
                        igs.service_call(
                            "Whiteboard",
                            "setDoubleProperty",
                            (eid, "width", float(badge_w)),
                            None,
                        )
                        prev["width"] = badge_w
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

                # Collecte des tourelles actives pour ce joueur
                raw_slots = bdata.get("turret_slots")
                slot_list = (
                    list(raw_slots)
                    if isinstance(raw_slots, list)
                    else list(bdata.get("turrets", []))
                )
                for s_idx, t_id in enumerate(slot_list):
                    if t_id:
                        t_key = f"{pkey}:{s_idx}"
                        tx = round(bx + 6.0 + s_idx * 24.0, 1)
                        ty = round(by - 32.0, 1)
                        active_turrets[t_key] = (str(t_id), tx, ty)

                bar_x = bx if pid == 1 else max(10.0, wb_w - wb_w * 0.03 - bar_w)
                bar_y = by - 58.0
                if hp_bg_tok not in self._static_ids and hp_bg_tok not in self._pending_static:
                    self._pending_static.add(hp_bg_tok)
                    self._add_shape(
                        hp_bg_tok,
                        "rectangle",
                        bar_x,
                        bar_y,
                        bar_w,
                        bar_h,
                        "#263238",
                        "#546E7A",
                        2.0,
                        {},
                    )
                    ops_this_tick += 1

                hp_val = max(0, int(bdata.get("hp", 0)))
                max_hp = max(1, int(bdata.get("max_hp", default_hp)))
                ratio = max(0.0, min(1.0, hp_val / max_hp))
                cur_bar_w = round(max(1.0, bar_w * ratio), 1)
                cur_bar_col = self._hp_bar_color(ratio)

                if hp_fill_tok not in self._static_ids and hp_fill_tok not in self._pending_static:
                    self._pending_static.add(hp_fill_tok)
                    self._add_shape(
                        hp_fill_tok,
                        "rectangle",
                        bar_x,
                        bar_y,
                        cur_bar_w,
                        bar_h,
                        cur_bar_col,
                        "transparent",
                        0.0,
                        {"width": cur_bar_w, "fill": cur_bar_col},
                    )
                    ops_this_tick += 1
                elif hp_fill_tok in self._static_ids:
                    eid = self._static_ids[hp_fill_tok]
                    prev = self._last_rendered.setdefault(hp_fill_tok, {})
                    if prev.get("width") != cur_bar_w:
                        igs.service_call(
                            "Whiteboard",
                            "setDoubleProperty",
                            (eid, "width", float(cur_bar_w)),
                            None,
                        )
                        prev["width"] = cur_bar_w
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                    if prev.get("fill") != cur_bar_col:
                        igs.service_call(
                            "Whiteboard",
                            "setStringProperty",
                            (eid, "fill", cur_bar_col),
                            None,
                        )
                        prev["fill"] = cur_bar_col
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

                hp_label = f"J{pid} HDV: {hp_val}/{max_hp} (Âge {age_lvl} — {age_name})"
                if hp_txt_tok not in self._static_ids and hp_txt_tok not in self._pending_static:
                    self._pending_static.add(hp_txt_tok)
                    self._add_text(
                        hp_txt_tok,
                        hp_label,
                        bar_x,
                        bar_y - 26.0,
                        bstroke,
                        {"text": hp_label},
                    )
                    ops_this_tick += 1
                elif hp_txt_tok in self._static_ids:
                    prev = self._last_rendered.setdefault(hp_txt_tok, {})
                    if prev.get("text") != hp_label:
                        igs.service_call(
                            "Whiteboard",
                            "setStringProperty",
                            (self._static_ids[hp_txt_tok], "text", hp_label),
                            None,
                        )
                        prev["text"] = hp_label
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

            # 2b. Tourelles actives
            for t_key in list(self._turret_ids.keys()):
                if t_key not in active_turrets:
                    eid = self._turret_ids.pop(t_key)
                    self._last_rendered.pop(f"TURRET:{t_key}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for t_key in list(self._pending_turrets):
                if t_key not in active_turrets:
                    self._orphaned_turret_keys.add(t_key)

            for t_key, (t_id, tx, ty) in active_turrets.items():
                shape_type, t_fill = TURRET_COLORS.get(t_id, ("rectangle", "#90A4AE"))
                t_stroke = "#42A5F5" if t_key.startswith("p1:") else "#EF5350"
                tok = f"TURRET:{t_key}"
                if t_key not in self._turret_ids and t_key not in self._pending_turrets:
                    self._pending_turrets.add(t_key)
                    self._add_shape(
                        tok,
                        shape_type,
                        tx,
                        ty,
                        20.0,
                        20.0,
                        t_fill,
                        t_stroke,
                        2.0,
                        {"fill": t_fill, "id": t_id},
                    )
                    ops_this_tick += 1
                elif t_key in self._turret_ids:
                    eid = self._turret_ids[t_key]
                    prev = self._last_rendered.setdefault(tok, {})
                    if prev.get("fill") != t_fill:
                        igs.service_call(
                            "Whiteboard", "setStringProperty", (eid, "fill", t_fill), None
                        )
                        prev["fill"] = t_fill
                        prev["id"] = t_id
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

            # 2c. Sorts ultimes actifs sur la ligne
            active_spells_map: dict[str, dict[str, Any]] = {}
            for sp in self._world_state.get("active_spells", []):
                if isinstance(sp, dict) and sp.get("id"):
                    s_key = f"{sp.get('owner', 1)}:{sp['id']}"
                    active_spells_map[s_key] = sp

            for s_key in list(self._spell_ids.keys()):
                if s_key not in active_spells_map:
                    eid = self._spell_ids.pop(s_key)
                    self._last_rendered.pop(f"SPELL:{s_key}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for s_key in list(self._pending_spells):
                if s_key not in active_spells_map:
                    self._orphaned_spell_keys.add(s_key)

            for s_key, sp in active_spells_map.items():
                if s_key not in self._spell_ids and s_key not in self._pending_spells:
                    self._pending_spells.add(s_key)
                    sp_col = SPELL_COLORS.get(str(sp.get("id", "")), "#FFD54F")
                    owner_stroke = "#42A5F5" if int(sp.get("owner", 1)) == 1 else "#EF5350"
                    self._add_shape(
                        f"SPELL:{s_key}",
                        "rectangle",
                        lane_left,
                        round(lane_y - 115.0, 1),
                        lane_w,
                        10.0,
                        sp_col,
                        owner_stroke,
                        2.0,
                        {"fill": sp_col},
                    )
                    ops_this_tick += 1

            # 3. Bandeau statut central
            banner_txt, banner_col = self._banner_for_status(status, elapsed_sec)
            if "BANNER" not in self._static_ids and "BANNER" not in self._pending_static:
                self._pending_static.add("BANNER")
                self._add_text(
                    "BANNER",
                    banner_txt,
                    wb_w * 0.34,
                    wb_h * 0.08,
                    banner_col,
                    {"text": banner_txt, "color": banner_col},
                )
                ops_this_tick += 1
            elif "BANNER" in self._static_ids:
                eid = self._static_ids["BANNER"]
                prev = self._last_rendered.setdefault("BANNER", {})
                if prev.get("text") != banner_txt:
                    igs.service_call(
                        "Whiteboard", "setStringProperty", (eid, "text", banner_txt), None
                    )
                    prev["text"] = banner_txt
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1
                if prev.get("color") != banner_col:
                    igs.service_call(
                        "Whiteboard", "setStringProperty", (eid, "color", banner_col), None
                    )
                    prev["color"] = banner_col
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            # 4. Unités sur la ligne 1D (sol + aériennes, création, déplacement dirty-checked, suppression)
            units = [
                u for u in self._world_state.get("units", []) if isinstance(u, dict)
            ]
            alive_by_uid = {str(u["id"]): u for u in units if "id" in u}

            for uid in list(self._unit_ids.keys()):
                if uid not in alive_by_uid:
                    eid = self._unit_ids.pop(uid)
                    self._last_rendered.pop(f"UNIT:{uid}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for uid in list(self._pending_units):
                if uid not in alive_by_uid:
                    self._orphaned_unit_uids.add(uid)

            unit_w = 24.0
            unit_h = 28.0
            for uid, unit in alive_by_uid.items():
                x_norm = max(0.0, min(1.0, float(unit.get("x", 0.0))))
                u_type = str(unit.get("type", "barbare"))
                owner = int(unit.get("owner", 1))
                u_state = str(unit.get("state", "moving"))
                cfg = self._units_cfg.get(u_type, {})
                is_air = bool(unit.get("is_air", cfg.get("is_air", False)))

                ux = round(lane_left + x_norm * lane_w - unit_w / 2.0, 1)
                uy = round(lane_y - unit_h - (64.0 if is_air else 4.0), 1)
                fill = str(cfg.get("shape_color", "#FFB300"))
                stroke = (
                    "#FFD54F"
                    if u_state == "attacking"
                    else ("#42A5F5" if owner == 1 else "#EF5350")
                )
                shape_type = "rectangle" if u_type in ("barbare", "pekka", "golem") else "ellipse"
                token = f"UNIT:{uid}"

                if uid not in self._unit_ids and uid not in self._pending_units:
                    self._pending_units.add(uid)
                    self._add_shape(
                        token,
                        shape_type,
                        ux,
                        uy,
                        unit_w,
                        unit_h,
                        fill,
                        stroke,
                        3.0,
                        {"x": ux, "y": uy, "stroke": stroke},
                    )
                    ops_this_tick += 1
                elif uid in self._unit_ids:
                    eid = self._unit_ids[uid]
                    prev = self._last_rendered.setdefault(token, {})
                    if (
                        abs(ux - float(prev.get("x", -9999.0))) >= 1.0
                        or abs(uy - float(prev.get("y", -9999.0))) >= 1.0
                    ):
                        igs.service_call(
                            "Whiteboard", "moveTo", (eid, float(ux), float(uy)), None
                        )
                        prev["x"] = ux
                        prev["y"] = uy
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                    if prev.get("stroke") != stroke:
                        igs.service_call(
                            "Whiteboard", "setStringProperty", (eid, "stroke", stroke), None
                        )
                        prev["stroke"] = stroke
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

            # 5. Panneau statistiques de fin de partie (SUMMARY:*)
            if status in ("p1_win", "p2_win"):
                stats = self._world_state.get("match_stats", {})
                if not isinstance(stats, dict):
                    stats = {}
                s_elapsed = int(stats.get("elapsed_sec", elapsed_sec))
                mins, secs = s_elapsed // 60, s_elapsed % 60
                p1_st = stats.get("p1", {}) if isinstance(stats.get("p1"), dict) else {}
                p2_st = stats.get("p2", {}) if isinstance(stats.get("p2"), dict) else {}

                p1_age_r = int(p1_st.get("age_reached", p1_age))
                p2_age_r = int(p2_st.get("age_reached", p2_age))
                p1_age_n = str(
                    self._ages_by_level.get(p1_age_r, {}).get("name", f"Âge {p1_age_r}")
                )
                p2_age_n = str(
                    self._ages_by_level.get(p2_age_r, {}).get("name", f"Âge {p2_age_r}")
                )
                p1_clicks = int(p1_st.get("clicks", 0))
                p2_clicks = int(p2_st.get("clicks", 0))
                p1_troops = int(p1_st.get("troops_deployed", 0))
                p2_troops = int(p2_st.get("troops_deployed", 0))

                winner_num = 1 if status == "p1_win" else 2
                sum_title = (
                    f"FIN DE MATCH — VICTOIRE J{winner_num} | Durée {mins:02d}:{secs:02d}"
                )
                sum_p1 = (
                    f"J1 : {p1_clicks} clics | {p1_troops} troupes | Âge {p1_age_r} ({p1_age_n})"
                )
                sum_p2 = (
                    f"J2 : {p2_clicks} clics | {p2_troops} troupes | Âge {p2_age_r} ({p2_age_n})"
                )

                if not self._victory_stats_announced:
                    self.chat_message_o = f"{sum_title} — {sum_p1} — {sum_p2}"
                    self._victory_stats_announced = True
                    ops_this_tick += 1

                box_w = min(wb_w * 0.72, 760.0)
                box_h = 112.0
                box_x = round((wb_w - box_w) / 2.0, 1)
                box_y = round(wb_h * 0.16, 1)

                summary_items = [
                    ("BG", "shape", box_x, box_y, box_w, box_h, "#141A26", "#FFD54F", {}),
                    ("TITLE", "text", box_x + 20.0, box_y + 12.0, 0.0, 0.0, "#FFD54F", sum_title, {"text": sum_title}),
                    ("P1", "text", box_x + 20.0, box_y + 46.0, 0.0, 0.0, "#42A5F5", sum_p1, {"text": sum_p1}),
                    ("P2", "text", box_x + 20.0, box_y + 76.0, 0.0, 0.0, "#EF5350", sum_p2, {"text": sum_p2}),
                ]
                for s_key, kind, sx, sy, sw, sh, col, extra, init_st in summary_items:
                    tok = f"SUMMARY:{s_key}"
                    if s_key not in self._summary_ids and s_key not in self._pending_summary:
                        self._pending_summary.add(s_key)
                        if kind == "shape":
                            self._add_shape(
                                tok, "rectangle", sx, sy, sw, sh, col, str(extra), 2.0, init_st
                            )
                        else:
                            self._add_text(tok, str(extra), sx, sy, col, init_st)
                        ops_this_tick += 1
                    elif s_key in self._summary_ids and kind == "text":
                        eid = self._summary_ids[s_key]
                        prev = self._last_rendered.setdefault(tok, {})
                        if prev.get("text") != str(extra):
                            igs.service_call(
                                "Whiteboard",
                                "setStringProperty",
                                (eid, "text", str(extra)),
                                None,
                            )
                            prev["text"] = str(extra)
                            self._rpc_updates_sent += 1
                            ops_this_tick += 1
            else:
                self._victory_stats_announced = False
                for s_key in list(self._summary_ids.keys()):
                    eid = self._summary_ids.pop(s_key)
                    self._last_rendered.pop(f"SUMMARY:{s_key}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1
                for s_key in list(self._pending_summary):
                    self._orphaned_summary_keys.add(s_key)

            if ops_this_tick == 0:
                self._noop_ticks += 1
