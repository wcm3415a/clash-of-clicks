#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  CentralDisplay.py
#  CentralDisplay
#  Clash of Clicks — Phase 3
#

from __future__ import annotations

import base64
import json
import math
import struct
import threading
from pathlib import Path
from typing import Any

import ingescape as igs

try:
    from scene_renderer import BattlefieldRenderer
except ImportError:  # pragma: no cover
    BattlefieldRenderer = None  # type: ignore[misc, assignment]


class Singleton(type):
    _instances: dict[type, Any] = {}

    def __call__(cls, *args: Any, **kwargs: Any) -> Any:
        if cls not in cls._instances:
            cls._instances[cls] = super(Singleton, cls).__call__(*args, **kwargs)
        return cls._instances[cls]


def _default_config_path() -> Path:
    return Path(__file__).resolve().parents[2] / "config" / "config.json"


def _default_sprites_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "assets" / "sprites"


REF_WB_WIDTH = 1440.0
REF_WB_HEIGHT = 820.0
MIN_WB_WIDTH = 320
MIN_WB_HEIGHT = 240
MAX_INFLIGHT_FRAMES = 2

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

DECOR_TOKENS = (
    "BG_SCENE",
    "HUD_P1_CARD",
    "HUD_P2_CARD",
    "HUD_BAR",
    "HUD_RADAR_BG",
    "SKY",
    "HORIZON",
    "GROUND",
    "MIDLINE",
    "P1_TOWER_L",
    "P1_TOWER_R",
    "P1_GATE",
    "P1_FLAG",
    "P2_TOWER_L",
    "P2_TOWER_R",
    "P2_GATE",
    "P2_FLAG",
)

# Cadence (rad/tick) et amplitude (px @ 820p) du cycle de marche/vol façon Age of War
UNIT_GAIT_SPECS: dict[str, tuple[float, float]] = {
    "velociraptor": (0.64, 5.0),
    "dilophosaure": (0.52, 4.0),
    "trex": (0.26, 3.0),
    "asterix": (0.56, 4.5),
    "panoramix": (0.44, 3.5),
    "obelix": (0.28, 3.0),
    "aragorn": (0.48, 4.5),
    "legolas": (0.52, 4.0),
    "troll": (0.26, 3.0),
    "captain_america": (0.50, 4.5),
    "iron_man": (0.36, 6.0),
    "hulk": (0.25, 3.0),
    "jedi": (0.50, 4.5),
    "mandalorien": (0.38, 5.5),
    "at_st": (0.24, 2.5),
    "dark_vador": (0.28, 3.0),
}

# (shape_type, width, height, stroke_width, air_offset)
UNIT_VISUAL_SPECS: dict[str, tuple[str, float, float, float, float]] = {
    "velociraptor": ("rectangle", 38.0, 42.0, 3.5, 0.0),
    "dilophosaure": ("ellipse", 34.0, 44.0, 3.5, 0.0),
    "trex": ("rectangle", 62.0, 72.0, 4.5, 0.0),
    "asterix": ("rectangle", 34.0, 40.0, 3.5, 0.0),
    "panoramix": ("ellipse", 34.0, 46.0, 3.5, 0.0),
    "obelix": ("ellipse", 58.0, 68.0, 4.5, 0.0),
    "aragorn": ("rectangle", 38.0, 48.0, 3.5, 0.0),
    "legolas": ("ellipse", 32.0, 46.0, 3.0, 0.0),
    "troll": ("rectangle", 62.0, 72.0, 4.5, 0.0),
    "captain_america": ("rectangle", 40.0, 48.0, 3.5, 0.0),
    "iron_man": ("ellipse", 42.0, 50.0, 4.0, 108.0),
    "hulk": ("rectangle", 66.0, 76.0, 4.5, 0.0),
    "jedi": ("rectangle", 38.0, 48.0, 3.5, 0.0),
    "mandalorien": ("ellipse", 40.0, 48.0, 4.0, 108.0),
    "at_st": ("rectangle", 58.0, 78.0, 4.5, 0.0),
    "dark_vador": ("rectangle", 58.0, 74.0, 4.5, 0.0),
}

UNIT_SPRITE_HEIGHTS: dict[str, float] = {
    "velociraptor": 72.0,
    "dilophosaure": 74.0,
    "trex": 112.0,
    "asterix": 70.0,
    "panoramix": 74.0,
    "obelix": 104.0,
    "aragorn": 76.0,
    "legolas": 74.0,
    "troll": 112.0,
    "captain_america": 76.0,
    "iron_man": 84.0,
    "hulk": 116.0,
    "jedi": 76.0,
    "mandalorien": 82.0,
    "at_st": 118.0,
    "dark_vador": 110.0,
}

FARM_FALLBACK_COLORS: dict[str, str] = {
    "mine_or_1": "#FFB300",
    "ferme_clics": "#8BC34A",
    "cabane_ouvrier": "#A1887F",
    "mine_or_avancee": "#29B6F6",
    "tresorerie_imperiale": "#FFD54F",
    "banque_clan": "#AB47BC",
}

TURRET_COLORS: dict[str, tuple[str, str]] = {
    "tour_jurassic": ("rectangle", "#26C6DA"),
    "catapulte_gauloise": ("ellipse", "#8D6E63"),
    "trebuchet_lotr": ("ellipse", "#FF7043"),
    "tourelle_stark": ("rectangle", "#29B6F6"),
    "turbolaser_sw": ("rectangle", "#43A047"),
}

SPELL_COLORS: dict[str, str] = {
    "eruption_volcan": "#FF7043",
    "potion_magique": "#66BB6A",
    "foudre_gandalf": "#29B6F6",
    "frappe_thor": "#40C4FF",
    "etoile_mort": "#00E676",
}


class CentralDisplay(metaclass=Singleton):
    """Pilote du Whiteboard natif Ingescape (Moniteur 3) avec dirty checking à 15 FPS."""

    def __init__(
        self,
        config_path: Path | str | None = None,
        hybrid_canvas: bool | None = None,
        auto_map: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self._auto_map: bool = bool(auto_map)
        self._chat_mapped_externally: bool = False
        self._sent_via_chat_service: bool = False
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
        self._farm_order: list[str] = [
            str(item["id"])
            for item in self._config.get("farm_buildings", [])
            if isinstance(item, dict) and item.get("id")
        ]

        self._wb_width: int = 1440
        self._wb_height: int = 820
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
        self._world_seq: int = 0

        self._sprites_b64: dict[str, bytes] = {}
        self._sprite_sizes: dict[str, tuple[int, int]] = {}
        self._load_sprites(_default_sprites_dir())
        self._use_sprites: bool = bool(self._sprites_b64)
        self._renderer = (
            BattlefieldRenderer(_default_sprites_dir())
            if BattlefieldRenderer is not None
            else None
        )
        renderer_ok = bool(self._renderer is not None and self._renderer.available)
        self._hybrid_canvas: bool = (
            renderer_ok if hybrid_canvas is None else (bool(hybrid_canvas) and renderer_ok)
        )
        self._frame_seq: int = 0

        self._title_o: str = ""
        self._background_color_o: str = ""
        self._chat_message_o: str = ""
        self._labels_visible_o: bool = False

        self.clean_ids()

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _load_sprites(self, sprites_dir: Path) -> dict[str, bytes]:
        loaded: dict[str, bytes] = {}
        sizes: dict[str, tuple[int, int]] = {}
        if not sprites_dir.is_dir():
            self._sprites_b64 = loaded
            self._sprite_sizes = sizes
            return loaded
        for png_path in sorted(sprites_dir.glob("*.png")):
            try:
                raw = png_path.read_bytes()
                loaded[png_path.stem] = base64.b64encode(raw)
                if len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR":
                    nat_w, nat_h = struct.unpack(">II", raw[16:24])
                    if nat_w > 0 and nat_h > 0:
                        sizes[png_path.stem] = (nat_w, nat_h)
            except OSError:
                continue
        self._sprites_b64 = loaded
        self._sprite_sizes = sizes
        return loaded

    def _sprite_aspect_size(self, sprite_key: str, target_h: float) -> tuple[float, float]:
        nat_w, nat_h = self._sprite_sizes.get(sprite_key, (1, 1))
        if nat_h <= 0:
            return round(target_h, 1), round(target_h, 1)
        return round(target_h * (nat_w / float(nat_h)), 1), round(target_h, 1)

    @property
    def sprite_sizes(self) -> dict[str, tuple[int, int]]:
        return dict(self._sprite_sizes)

    @property
    def using_sprites(self) -> bool:
        with self._lock:
            return self._use_sprites

    @property
    def using_illustrated_bg(self) -> bool:
        with self._lock:
            return self._use_sprites and ("bg_battlefield" in self._sprites_b64)

    @property
    def hybrid_canvas(self) -> bool:
        with self._lock:
            return self._hybrid_canvas

    def set_hybrid_canvas(self, enabled: bool) -> None:
        with self._lock:
            renderer_ok = bool(self._renderer is not None and self._renderer.available)
            new_val = bool(enabled) and renderer_ok
            if new_val != self._hybrid_canvas:
                self._hybrid_canvas = new_val
                if self._whiteboard_connected and self._has_scene_elements():
                    igs.service_call("Whiteboard", "clear", None, None)
                    self.clean_ids()

    @property
    def loaded_sprite_count(self) -> int:
        return len(self._sprites_b64)

    def clean_ids(self) -> None:
        with self._lock:
            self._scene_gen: int = getattr(self, "_scene_gen", 0) + 1
            self._decor_ids: dict[str, int] = {}
            self._pending_decor: set[str] = set()
            self._static_ids: dict[str, int] = {}
            self._pending_static: set[str] = set()
            self._age_badge_ids: dict[str, int] = {}
            self._pending_age_badges: set[str] = set()
            self._turret_ids: dict[str, int] = {}
            self._pending_turrets: set[str] = set()
            self._orphaned_turret_keys: set[str] = set()
            self._farm_ids: dict[str, int] = {}
            self._pending_farms: set[str] = set()
            self._orphaned_farm_keys: set[str] = set()
            self._farm_qty_ids: dict[str, int] = {}
            self._pending_farm_qtys: set[str] = set()
            self._orphaned_farm_qty_keys: set[str] = set()
            self._spell_ids: dict[str, int] = {}
            self._pending_spells: set[str] = set()
            self._orphaned_spell_keys: set[str] = set()
            self._spell_fx_ids: dict[str, int] = {}
            self._pending_spell_fx: set[str] = set()
            self._orphaned_spell_fx_keys: set[str] = set()
            self._attack_ids: dict[str, int] = {}
            self._pending_attacks: set[str] = set()
            self._orphaned_attack_keys: set[str] = set()
            self._unit_ids: dict[str, int] = {}
            self._pending_units: set[str] = set()
            self._orphaned_unit_uids: set[str] = set()
            self._unit_hp_ids: dict[str, int] = {}
            self._pending_unit_hp: set[str] = set()
            self._orphaned_unit_hp_uids: set[str] = set()
            self._summary_ids: dict[str, int] = {}
            self._pending_summary: set[str] = set()
            self._orphaned_summary_keys: set[str] = set()
            self._last_rendered: dict[str, dict[str, Any]] = {}
            self._active_frame_id: int | None = None
            self._active_frame_token: str | None = None
            self._pending_frame_tokens: list[str] = []
            self._last_frame_sig: tuple[Any, ...] | None = None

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
    def decor_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._decor_ids)

    @property
    def static_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._static_ids)

    @property
    def unit_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._unit_ids)

    @property
    def unit_hp_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._unit_hp_ids)

    @property
    def turret_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._turret_ids)

    @property
    def farm_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._farm_ids)

    @property
    def farm_qty_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._farm_qty_ids)

    @property
    def spell_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._spell_ids)

    @property
    def spell_fx_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._spell_fx_ids)

    @property
    def attack_element_ids(self) -> dict[str, int]:
        with self._lock:
            return dict(self._attack_ids)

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
                len(self._decor_ids)
                + len(self._static_ids)
                + len(self._age_badge_ids)
                + len(self._turret_ids)
                + len(self._farm_ids)
                + len(self._farm_qty_ids)
                + len(self._spell_ids)
                + len(self._spell_fx_ids)
                + len(self._attack_ids)
                + len(self._unit_ids)
                + len(self._unit_hp_ids)
                + len(self._summary_ids)
                + (1 if self._active_frame_id is not None else 0)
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
                self._chat_mapped_externally = False
                self._sent_via_chat_service = False
                igs.service_call("Whiteboard", "clear", None, None)
                igs.service_call("Whiteboard", "hideLabels", None, None)
                igs.service_call("Whiteboard", "setTitle", ("Clash of Clicks",), None)
                bg_init = self._bg_color_for_status(self._world_state.get("match_status", "waiting"))
                igs.service_call("Whiteboard", "setBackgroundColor", (bg_init,), None)
                igs.service_call("Whiteboard", "getWhiteboardSize", None, None)
                self._set_native_defaults()
                self.chat_message_o = "Arène Clash of Clicks connectée !"
            elif event == igs.AGENT_EXITED:
                self._whiteboard_connected = False
                self.clean_ids()

    def _set_native_defaults(self) -> None:
        title = "Clash of Clicks"
        if self._last_title != title:
            self.title_o = title
            self._last_title = title
            if self._whiteboard_connected:
                igs.service_call("Whiteboard", "setTitle", (title,), None)
        if self._last_labels_visible is not False:
            self.labels_visible_o = False
            self._last_labels_visible = False
        bg = self._bg_color_for_status(self._world_state.get("match_status", "waiting"))
        if self._last_bg_color != bg:
            self.background_color_o = bg
            self._last_bg_color = bg
            if self._whiteboard_connected:
                igs.service_call("Whiteboard", "setBackgroundColor", (bg,), None)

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

    def _active_attack_ids(self) -> set[str]:
        ids: set[str] = set()
        for atk in self._world_state.get("attacks", []):
            if isinstance(atk, dict) and atk.get("id"):
                ids.add(str(atk["id"]))
        return ids

    def _active_farm_keys(self) -> set[str]:
        keys: set[str] = set()
        bases = self._world_state.get("bases", {})
        for pkey in ("p1", "p2"):
            bdata = bases.get(pkey, {})
            blds = bdata.get("buildings", {})
            if isinstance(blds, dict):
                for bid, lvl in blds.items():
                    try:
                        if int(lvl) > 0:
                            keys.add(f"{pkey}:{bid}")
                    except (TypeError, ValueError):
                        continue
        return keys

    def element_created(self, element_id: int, token: str) -> None:
        with self._lock:
            if not token:
                return
            if token.startswith("FRAME:"):
                if token in self._pending_frame_tokens:
                    idx = self._pending_frame_tokens.index(token)
                    # Retire ce token et toute frame plus ancienne encore en attente
                    del self._pending_frame_tokens[: idx + 1]
                    old_id = self._active_frame_id
                    self._active_frame_id = int(element_id)
                    self._active_frame_token = token
                    if old_id is not None and old_id != int(element_id):
                        igs.service_call("Whiteboard", "remove", (old_id,), None)
                else:
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token in STATIC_TOKENS:
                if token in self._pending_static:
                    self._pending_static.discard(token)
                    self._static_ids[token] = int(element_id)
                else:
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("DECOR:"):
                d_key = token.split(":", 1)[1]
                if d_key in self._pending_decor:
                    self._pending_decor.discard(d_key)
                    self._decor_ids[d_key] = int(element_id)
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

            if token.startswith("FARM:"):
                key = token.split(":", 1)[1]
                is_pending = key in self._pending_farms
                self._pending_farms.discard(key)
                if (
                    is_pending
                    and key in self._active_farm_keys()
                    and key not in self._orphaned_farm_keys
                ):
                    self._farm_ids[key] = int(element_id)
                else:
                    self._orphaned_farm_keys.discard(key)
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("FARM_QTY:"):
                key = token.split(":", 1)[1]
                is_pending = key in self._pending_farm_qtys
                self._pending_farm_qtys.discard(key)
                if (
                    is_pending
                    and key in self._active_farm_keys()
                    and key not in self._orphaned_farm_qty_keys
                ):
                    self._farm_qty_ids[key] = int(element_id)
                else:
                    self._orphaned_farm_qty_keys.discard(key)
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

            if token.startswith("SPELL_FX:"):
                key = token.split(":", 1)[1]
                spell_key = key.rsplit(":", 1)[0]
                is_pending = key in self._pending_spell_fx
                self._pending_spell_fx.discard(key)
                if (
                    is_pending
                    and spell_key in self._active_spell_keys()
                    and key not in self._orphaned_spell_fx_keys
                ):
                    self._spell_fx_ids[key] = int(element_id)
                else:
                    self._orphaned_spell_fx_keys.discard(key)
                    igs.service_call("Whiteboard", "remove", (int(element_id),), None)
                return

            if token.startswith("ATK:"):
                key = token.split(":", 1)[1]
                base_id = key.split(":", 1)[0]
                is_pending = key in self._pending_attacks
                self._pending_attacks.discard(key)
                if (
                    is_pending
                    and base_id in self._active_attack_ids()
                    and key not in self._orphaned_attack_keys
                ):
                    self._attack_ids[key] = int(element_id)
                else:
                    self._orphaned_attack_keys.discard(key)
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

            if token.startswith("UNIT_HP:"):
                uid = token.split(":", 1)[1]
                is_pending = uid in self._pending_unit_hp
                self._pending_unit_hp.discard(uid)
                alive_uids = {
                    str(u.get("id", ""))
                    for u in self._world_state.get("units", [])
                    if isinstance(u, dict)
                }
                if (
                    is_pending
                    and uid in alive_uids
                    and uid not in self._orphaned_unit_hp_uids
                ):
                    self._unit_hp_ids[uid] = int(element_id)
                else:
                    self._orphaned_unit_hp_uids.discard(uid)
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

    def _has_scene_elements(self) -> bool:
        return bool(
            self._decor_ids
            or self._static_ids
            or self._unit_ids
            or self._unit_hp_ids
            or self._turret_ids
            or self._farm_ids
            or self._farm_qty_ids
            or self._spell_ids
            or self._spell_fx_ids
            or self._attack_ids
            or self._age_badge_ids
            or self._summary_ids
            or self._pending_decor
            or self._pending_static
            or self._pending_age_badges
            or self._pending_turrets
            or self._pending_farms
            or self._pending_farm_qtys
            or self._pending_spells
            or self._pending_spell_fx
            or self._pending_attacks
            or self._pending_units
            or self._pending_unit_hp
            or self._pending_summary
            or self._active_frame_id is not None
            or bool(self._pending_frame_tokens)
        )

    def on_action_result(self, succeeded: bool, token: str | None = None) -> None:
        del token
        if succeeded:
            return
        with self._lock:
            igs.error("Erreur lors de la mise à jour d'un élément sur le Whiteboard")
            if self._has_scene_elements():
                igs.service_call("Whiteboard", "clear", None, None)
                self.clean_ids()

    def on_whiteboard_width(self, width: Any) -> None:
        try:
            w = int(width)
        except (TypeError, ValueError):
            return
        if w <= 0:
            return
        w = max(MIN_WB_WIDTH, w)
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
        h = max(MIN_WB_HEIGHT, h)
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
        w = max(MIN_WB_WIDTH, w)
        h = max(MIN_WB_HEIGHT, h)
        with self._lock:
            if w != self._wb_width or h != self._wb_height:
                self._wb_width = w
                self._wb_height = h
                self._reset_scene_for_resize()

    def _reset_scene_for_resize(self) -> None:
        if self._whiteboard_connected and self._has_scene_elements():
            igs.service_call("Whiteboard", "clear", None, None)
            self.clean_ids()
            bg = self._bg_color_for_status(self._world_state.get("match_status", "waiting"))
            igs.service_call("Whiteboard", "setTitle", ("Clash of Clicks",), None)
            igs.service_call("Whiteboard", "setBackgroundColor", (bg,), None)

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
            low = msg.lower()
            if any(tok in low for tok in ("image", "addimage", "base64", "png", "webp")):
                self._hybrid_canvas = False
                self._use_sprites = False
            if self._whiteboard_connected and self._has_scene_elements():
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
            if str(data.get("match_status", "")) == "running":
                self._world_seq += 1
            for ev in data.get("events", []):
                if isinstance(ev, dict):
                    if str(ev.get("type", "")).strip().lower() == "kill":
                        continue
                    label = str(ev.get("label", "")).strip()
                    if label:
                        self._pending_chat_events.append(label)
        return True

    def on_last_chat_message(self, value: Any) -> None:
        msg = "" if value is None else str(value).strip()
        if not msg:
            return
        with self._lock:
            if not self._sent_via_chat_service:
                self._chat_mapped_externally = True

    def on_player_chat(self, payload_str: str) -> bool:
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        formatted = ""
        pid_int: int | None = None
        clean_msg = ""
        try:
            data = json.loads(payload_str)
            if isinstance(data, dict):
                msg = str(data.get("message", "")).strip()
                if not msg:
                    return False
                clean_msg = msg
                pid = data.get("player_id")
                if pid in (1, 2, "1", "2"):
                    pid_int = int(pid)
                    formatted = f"[J{pid_int}] {msg}"
                else:
                    formatted = msg
        except (json.JSONDecodeError, TypeError, ValueError):
            clean_msg = payload_str.strip()
            formatted = clean_msg
        if not formatted:
            return False
        with self._lock:
            if self._whiteboard_connected:
                self.chat_message_o = formatted
                if self._auto_map and not self._chat_mapped_externally:
                    self._sent_via_chat_service = True
                    sender = f"Joueur {pid_int}" if pid_int in (1, 2) else "Arène"
                    igs.service_call("Whiteboard", "chatAs", (sender, clean_msg), None)
            else:
                self._pending_chat_events.append(formatted)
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
                bg = self._bg_color_for_status("waiting")
                igs.service_call("Whiteboard", "setTitle", ("Clash of Clicks",), None)
                igs.service_call("Whiteboard", "setBackgroundColor", (bg,), None)
                self.title_o = "Clash of Clicks"
                self._last_title = "Clash of Clicks"
                self.background_color_o = bg
                self._last_bg_color = bg
                self.chat_message_o = "Partie réinitialisée !"

    # --- Rendering & Dirty Checking ---
    @staticmethod
    def _bg_color_for_status(status: str) -> str:
        if status == "p1_win":
            return "#D9EFE0"
        if status == "p2_win":
            return "#F6D8D8"
        return "#F3E6C8"

    @staticmethod
    def _hp_bar_color(ratio: float) -> str:
        if ratio > 0.5:
            return "#43B581"
        if ratio > 0.25:
            return "#F5A623"
        return "#EB5757"

    @staticmethod
    def _banner_for_status(
        status: str, elapsed_sec: int, paused: bool = False
    ) -> tuple[str, str]:
        mins = elapsed_sec // 60
        secs = elapsed_sec % 60
        if paused and status not in ("p1_win", "p2_win"):
            return "PAUSE", "#90CAF9"
        if status == "waiting":
            return "00:00", "#E0E6F0"
        if status == "p1_win":
            return "VICTOIRE J1", "#43B581"
        if status == "p2_win":
            return "VICTOIRE J2", "#EF5350"
        return f"{mins:02d}:{secs:02d}", "#FFD54F"

    def _add_image(
        self,
        token: str,
        sprite_key: str,
        x: float,
        y: float,
        w: float,
        h: float,
        initial_state: dict[str, Any],
    ) -> bool:
        b64_data = self._sprites_b64.get(sprite_key)
        if not self._use_sprites or b64_data is None:
            return False
        try:
            igs.service_call(
                "Whiteboard",
                "addImage",
                (
                    b64_data,
                    float(round(x, 1)),
                    float(round(y, 1)),
                    float(round(w, 1)),
                    float(round(h, 1)),
                ),
                token,
            )
        except Exception as exc:
            igs.warn(f"[CentralDisplay] addImage indisponible, repli géométrique : {exc}")
            self._use_sprites = False
            return False
        self._last_rendered[token] = initial_state
        self._rpc_updates_sent += 1
        return True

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

    @staticmethod
    def _clamp_box(
        x: float,
        y: float,
        w: float,
        h: float,
        wb_w: float,
        wb_h: float,
        pad: float = 2.0,
    ) -> tuple[float, float, float, float]:
        cw = max(2.0, min(float(w), max(2.0, wb_w - 2.0 * pad)))
        ch = max(2.0, min(float(h), max(2.0, wb_h - 2.0 * pad)))
        cx = max(pad, min(wb_w - cw - pad, float(x)))
        cy = max(pad, min(wb_h - ch - pad, float(y)))
        return round(cx, 1), round(cy, 1), round(cw, 1), round(ch, 1)

    def _sync_dynamic_visual(
        self,
        ids_map: dict[str, int],
        pending_set: set[str],
        tok_prefix: str,
        key: str,
        shape_type: str,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str,
        stroke: str,
        stroke_width: float,
        gen_start: int,
        sprite_key: str = "",
        wb_w: float = REF_WB_WIDTH,
        wb_h: float = REF_WB_HEIGHT,
    ) -> int:
        tok = f"{tok_prefix}:{key}"
        use_img = bool(
            sprite_key
            and self._use_sprites
            and sprite_key in self._sprites_b64
        )
        if use_img:
            img_w, img_h = self._sprite_aspect_size(sprite_key, max(8.0, float(h)))
            rx, ry, img_w, img_h = self._clamp_box(
                x + (w - img_w) * 0.5,
                y + (h - img_h) * 0.5,
                img_w,
                img_h,
                wb_w,
                wb_h,
            )
            if key not in ids_map and key not in pending_set:
                pending_set.add(key)
                if not self._add_image(
                    tok,
                    sprite_key,
                    rx,
                    ry,
                    img_w,
                    img_h,
                    {"x": rx, "y": ry, "sprite": sprite_key, "is_image": True},
                ):
                    sx, sy_c, sw, sh = self._clamp_box(x, y, max(2.0, w), max(2.0, h), wb_w, wb_h)
                    self._add_shape(
                        tok,
                        shape_type,
                        sx,
                        sy_c,
                        sw,
                        sh,
                        fill,
                        stroke,
                        stroke_width,
                        {
                            "x": sx,
                            "y": sy_c,
                            "width": sw,
                            "height": sh,
                            "fill": fill,
                            "stroke": stroke,
                            "is_image": False,
                        },
                    )
                return 1
            if key in ids_map:
                eid = ids_map[key]
                prev = self._last_rendered.setdefault(tok, {})
                if not prev.get("is_image") or prev.get("sprite") != sprite_key:
                    ids_map.pop(key, None)
                    self._last_rendered.pop(tok, None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    if self._scene_gen != gen_start:
                        return 1
                    pending_set.add(key)
                    if not self._add_image(
                        tok,
                        sprite_key,
                        rx,
                        ry,
                        img_w,
                        img_h,
                        {"x": rx, "y": ry, "sprite": sprite_key, "is_image": True},
                    ):
                        sx, sy_c, sw, sh = self._clamp_box(x, y, max(2.0, w), max(2.0, h), wb_w, wb_h)
                        self._add_shape(
                            tok,
                            shape_type,
                            sx,
                            sy_c,
                            sw,
                            sh,
                            fill,
                            stroke,
                            stroke_width,
                            {"x": sx, "y": sy_c, "is_image": False},
                        )
                    return 2
                if (
                    abs(rx - float(prev.get("x", -9999.0))) >= 1.0
                    or abs(ry - float(prev.get("y", -9999.0))) >= 1.0
                ):
                    igs.service_call("Whiteboard", "moveTo", (eid, rx, ry), None)
                    if self._scene_gen != gen_start:
                        return 1
                    prev["x"] = rx
                    prev["y"] = ry
                    self._rpc_updates_sent += 1
                    return 1
                return 0
            return 0

        rx, ry, rw, rh = self._clamp_box(x, y, max(2.0, w), max(2.0, h), wb_w, wb_h)
        if key not in ids_map and key not in pending_set:
            pending_set.add(key)
            self._add_shape(
                tok,
                shape_type,
                rx,
                ry,
                rw,
                rh,
                fill,
                stroke,
                stroke_width,
                {"x": rx, "y": ry, "width": rw, "height": rh, "fill": fill, "stroke": stroke, "is_image": False},
            )
            return 1
        if key in ids_map:
            eid = ids_map[key]
            prev = self._last_rendered.setdefault(tok, {})
            if prev.get("is_image"):
                ids_map.pop(key, None)
                self._last_rendered.pop(tok, None)
                igs.service_call("Whiteboard", "remove", (eid,), None)
                self._rpc_updates_sent += 1
                if self._scene_gen != gen_start:
                    return 1
                pending_set.add(key)
                self._add_shape(
                    tok,
                    shape_type,
                    rx,
                    ry,
                    rw,
                    rh,
                    fill,
                    stroke,
                    stroke_width,
                    {"x": rx, "y": ry, "width": rw, "height": rh, "fill": fill, "stroke": stroke, "is_image": False},
                )
                return 2
            ops = 0
            if (
                abs(rx - float(prev.get("x", -9999.0))) >= 1.0
                or abs(ry - float(prev.get("y", -9999.0))) >= 1.0
            ):
                igs.service_call("Whiteboard", "moveTo", (eid, rx, ry), None)
                if self._scene_gen != gen_start:
                    return ops
                prev["x"] = rx
                prev["y"] = ry
                self._rpc_updates_sent += 1
                ops += 1
            if key in ids_map and abs(rw - float(prev.get("width", -9999.0))) >= 1.0:
                igs.service_call("Whiteboard", "setDoubleProperty", (eid, "width", rw), None)
                if self._scene_gen != gen_start:
                    return ops
                prev["width"] = rw
                self._rpc_updates_sent += 1
                ops += 1
            if key in ids_map and abs(rh - float(prev.get("height", -9999.0))) >= 1.0:
                igs.service_call("Whiteboard", "setDoubleProperty", (eid, "height", rh), None)
                if self._scene_gen != gen_start:
                    return ops
                prev["height"] = rh
                self._rpc_updates_sent += 1
                ops += 1
            if key in ids_map and prev.get("fill") != fill:
                igs.service_call("Whiteboard", "setStringProperty", (eid, "fill", fill), None)
                if self._scene_gen != gen_start:
                    return ops
                prev["fill"] = fill
                self._rpc_updates_sent += 1
                ops += 1
            if key in ids_map and prev.get("stroke") != stroke:
                igs.service_call("Whiteboard", "setStringProperty", (eid, "stroke", stroke), None)
                if self._scene_gen != gen_start:
                    return ops
                prev["stroke"] = stroke
                self._rpc_updates_sent += 1
                ops += 1
            return ops
        return 0

    def _sync_dynamic_shape(
        self,
        ids_map: dict[str, int],
        pending_set: set[str],
        tok_prefix: str,
        key: str,
        shape_type: str,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str,
        stroke: str,
        stroke_width: float,
        gen_start: int,
        wb_w: float = REF_WB_WIDTH,
        wb_h: float = REF_WB_HEIGHT,
    ) -> int:
        return self._sync_dynamic_visual(
            ids_map,
            pending_set,
            tok_prefix,
            key,
            shape_type,
            x,
            y,
            w,
            h,
            fill,
            stroke,
            stroke_width,
            gen_start,
            sprite_key="",
            wb_w=wb_w,
            wb_h=wb_h,
        )

    @staticmethod
    def _explosion_sprite_for_progress(t: float) -> str:
        if t < 0.34:
            return "fx_explosion_1"
        if t < 0.68:
            return "fx_explosion_2"
        return "fx_explosion_3"

    def _compute_spell_visuals(
        self,
        sp: dict[str, Any],
        lane_left: float,
        lane_w: float,
        lane_y: float,
        scale: float = 1.0,
        sy: float = 1.0,
        wb_w: float = REF_WB_WIDTH,
        wb_h: float = REF_WB_HEIGHT,
    ) -> tuple[
        tuple[str, float, float, float, float, str, str, float],
        list[tuple[str, str, float, float, float, float, str, str, float, str]],
    ]:
        sp_id = str(sp.get("id", ""))
        owner = int(sp.get("owner", 1))
        progress = max(0.0, min(1.0, float(sp.get("progress", 0.0))))
        raw_xs = sp.get("target_xs", [])
        target_xs = [max(0.0, min(1.0, float(v))) for v in raw_xs] if isinstance(raw_xs, list) else []
        owner_stroke = "#42A5F5" if owner == 1 else "#EF5350"
        sp_col = SPELL_COLORS.get(sp_id, "#FFD54F")
        sw_sm = round(max(1.0, 2.0 * scale), 1)
        sw_md = round(max(1.2, 3.0 * scale), 1)
        sw_lg = round(max(1.5, 3.5 * scale), 1)
        fx_list: list[tuple[str, str, float, float, float, float, str, str, float, str]] = []

        if sp_id == "potion_magique":
            center_norm = sum(target_xs) / len(target_xs) if target_xs else (0.15 if owner == 1 else 0.85)
            pulse = 0.5 + 0.5 * math.sin(progress * 4.0 * math.pi)
            aura_w = max(80.0 * scale, lane_w * (0.32 + 0.08 * pulse))
            aura_h = (56.0 + 18.0 * pulse) * scale
            cx = lane_left + center_norm * lane_w
            mx, my, mw, mh = self._clamp_box(
                cx - aura_w * 0.5,
                lane_y - aura_h + 12.0 * sy,
                aura_w,
                aura_h,
                wb_w,
                wb_h,
            )
            main_shape = (
                "ellipse",
                mx,
                my,
                mw,
                mh,
                "#66BB6A" if pulse > 0.4 else "#43B581",
                "#E8F5E9",
                sw_lg,
            )
            aw, ah = 190.0 * scale, 112.0 * scale
            ax, ay, aw, ah = self._clamp_box(
                cx - aw * 0.5, lane_y - 104.0 * sy, aw, ah, wb_w, wb_h
            )
            fx_list.append(("aura_sprite", "ellipse", ax, ay, aw, ah, "#66BB6A", "#E8F5E9", sw_sm, "fx_heal_aura"))
            for idx in range(4):
                phase = (progress * 2.2 + idx * 0.24) % 1.0
                px = cx + (idx - 1.5) * (aura_w * 0.24)
                py = lane_y - 30.0 * sy - phase * 125.0 * sy
                sz = max(6.0, (20.0 - 7.0 * phase) * scale)
                fx_x, fx_y, fx_w, fx_h = self._clamp_box(px - sz * 0.5, py, sz, sz, wb_w, wb_h)
                fx_list.append((str(idx), "ellipse", fx_x, fx_y, fx_w, fx_h, "#B9F6CA", "#43B581", sw_sm, ""))
            return main_shape, fx_list

        if sp_id in ("foudre_gandalf", "frappe_thor"):
            xs = target_xs[:3] if target_xs else ([0.65] if owner == 1 else [0.35])
            bolt_w = max(10.0, (48.0 * (1.0 - 0.35 * progress)) * scale)
            drop = min(1.0, progress * 2.4)
            first_x = lane_left + xs[0] * lane_w
            cloud_w = 148.0 * scale
            cloud_h = 42.0 * scale
            cloud_y = max(4.0, lane_y - 265.0 * sy)
            mx, my, mw, mh = self._clamp_box(
                first_x - cloud_w * 0.5, cloud_y, cloud_w, cloud_h, wb_w, wb_h
            )
            main_shape = (
                "ellipse",
                mx,
                my,
                mw,
                mh,
                "#29B6F6",
                "#E1F5FE",
                sw_md,
            )
            for idx, x_norm in enumerate(xs):
                bx = lane_left + x_norm * lane_w
                bolt_top = my + mh * 0.5
                bolt_h = max(24.0 * sy, (lane_y - bolt_top) * drop)
                fx_x, fx_y, fx_w, fx_h = self._clamp_box(
                    bx - bolt_w * 0.5, bolt_top, bolt_w, bolt_h, wb_w, wb_h
                )
                fx_list.append(
                    (
                        str(idx),
                        "rectangle",
                        fx_x,
                        fx_y,
                        fx_w,
                        fx_h,
                        "#E1F5FE" if progress < 0.45 else "#29B6F6",
                        "#81D4FA",
                        sw_sm,
                        "fx_lightning_bolt",
                    )
                )
                ring_w = (56.0 + 40.0 * min(1.0, progress * 1.6)) * scale
                ring_h = 56.0 * scale
                exp_spr = self._explosion_sprite_for_progress(progress)
                rx, ry, rw, rh = self._clamp_box(
                    bx - ring_w * 0.5, lane_y - 44.0 * sy, ring_w, ring_h, wb_w, wb_h
                )
                fx_list.append(
                    (
                        f"imp_{idx}",
                        "ellipse",
                        rx,
                        ry,
                        rw,
                        rh,
                        "#81D4FA",
                        "#FFFFFF",
                        sw_sm,
                        exp_spr,
                    )
                )
            return main_shape, fx_list

        if sp_id in ("eruption_volcan", "etoile_mort"):
            wave_x = lane_left + lane_w * progress if owner == 1 else lane_left + lane_w * (1.0 - progress)
            wave_w = max(80.0 * scale, lane_w * 0.34)
            wave_h = max(8.0, 24.0 * sy)
            mx, my, mw, mh = self._clamp_box(
                max(lane_left, min(lane_left + lane_w - wave_w, wave_x - wave_w * 0.5)),
                max(4.0, lane_y - 235.0 * sy),
                wave_w,
                wave_h,
                wb_w,
                wb_h,
            )
            main_shape = (
                "rectangle",
                mx,
                my,
                mw,
                mh,
                "#E53935",
                "#FFAB40",
                sw_md,
            )
            fall_xs = (target_xs[:4] if target_xs else []) or ([0.25, 0.45, 0.65, 0.85] if owner == 1 else [0.75, 0.55, 0.35, 0.15])
            while len(fall_xs) < 4:
                fall_xs.append(fall_xs[-1])
            top_y = max(4.0, lane_y - 255.0 * sy)
            for idx, x_norm in enumerate(fall_xs[:4]):
                phase = (progress * 1.6 + idx * 0.22) % 1.0
                mx_i = lane_left + x_norm * lane_w
                if phase < 0.72:
                    t = phase / 0.72
                    mw_i, mh_i = 60.0 * scale, 68.0 * scale
                    my_i = top_y + t * max(20.0, lane_y - 40.0 * sy - top_y)
                    fx_x, fx_y, fx_w, fx_h = self._clamp_box(
                        mx_i - mw_i * 0.5, my_i, mw_i, mh_i, wb_w, wb_h
                    )
                    fx_list.append((str(idx), "ellipse", fx_x, fx_y, fx_w, fx_h, "#FF7043", "#FFD54F", sw_md, "fx_meteor"))
                else:
                    t = (phase - 0.72) / 0.28
                    rad = (64.0 + 48.0 * t) * scale
                    fx_x, fx_y, fx_w, fx_h = self._clamp_box(
                        mx_i - rad * 0.5, lane_y - 68.0 * sy, rad, 74.0 * scale, wb_w, wb_h
                    )
                    fx_list.append(
                        (
                            str(idx),
                            "ellipse",
                            fx_x,
                            fx_y,
                            fx_w,
                            fx_h,
                            "#E53935",
                            "#FFAB40",
                            sw_md,
                            self._explosion_sprite_for_progress(t),
                        )
                    )
            return main_shape, fx_list

        sweep_w = max(60.0 * scale, lane_w * (0.24 + 0.76 * min(1.0, progress * 1.4)))
        sweep_x = lane_left if owner == 1 else lane_left + lane_w - sweep_w
        mx, my, mw, mh = self._clamp_box(
            sweep_x, max(4.0, lane_y - 215.0 * sy), sweep_w, max(6.0, 18.0 * sy), wb_w, wb_h
        )
        main_shape = (
            "rectangle",
            mx,
            my,
            mw,
            mh,
            sp_col,
            owner_stroke,
            sw_md,
        )
        arrow_spr = f"fx_arrow_p{owner}"
        salve_xs = (target_xs[:6] if target_xs else []) or ([0.15, 0.3, 0.45, 0.6, 0.75, 0.9] if owner == 1 else [0.85, 0.7, 0.55, 0.4, 0.25, 0.1])
        while len(salve_xs) < 6:
            salve_xs.append(salve_xs[-1])
        top_y = max(4.0, lane_y - 215.0 * sy)
        for idx, x_norm in enumerate(salve_xs[:6]):
            phase = (progress * 2.2 + idx * 0.17) % 1.0
            ax = lane_left + x_norm * lane_w
            ay = top_y + phase * max(20.0, lane_y - 20.0 * sy - top_y)
            aw_i, ah_i = 32.0 * scale, 26.0 * scale
            fx_x, fx_y, fx_w, fx_h = self._clamp_box(ax - aw_i * 0.5, ay, aw_i, ah_i, wb_w, wb_h)
            fx_list.append((str(idx), "rectangle", fx_x, fx_y, fx_w, fx_h, "#FFD54F", "#FFF8E1", sw_sm, arrow_spr))
        return main_shape, fx_list

    def _compute_attack_visuals(
        self,
        atk: dict[str, Any],
        lane_left: float,
        lane_w: float,
        lane_y: float,
        turret_positions: dict[str, tuple[str, float, float]],
        scale: float = 1.0,
        sy: float = 1.0,
        wb_w: float = REF_WB_WIDTH,
        wb_h: float = REF_WB_HEIGHT,
    ) -> list[tuple[str, str, float, float, float, float, str, str, float, str]]:
        atk_id = str(atk.get("id", ""))
        atk_type = str(atk.get("type", "melee"))
        owner = int(atk.get("owner", 1))
        src_norm = max(0.0, min(1.0, float(atk.get("source_x", 0.0))))
        dst_norm = max(0.0, min(1.0, float(atk.get("target_x", 0.0))))
        src_air = bool(atk.get("source_air", False))
        dst_air = bool(atk.get("target_air", False))
        style = str(atk.get("style", "slash"))
        progress = max(0.0, min(1.0, float(atk.get("progress", 0.0))))
        aoe_norm = max(0.0, float(atk.get("aoe_radius", 0.0)))
        slot = atk.get("turret_slot")
        sw_sm = round(max(1.0, 2.0 * scale), 1)
        sw_md = round(max(1.2, 3.0 * scale), 1)
        sw_lg = round(max(1.5, 3.5 * scale), 1)

        src_x = lane_left + src_norm * lane_w
        src_y = max(4.0, lane_y - (145.0 if src_air else 42.0) * sy)
        if atk_type.startswith("turret_") and slot is not None:
            t_key = f"p{owner}:{int(slot)}"
            if t_key in turret_positions:
                _, tx, ty = turret_positions[t_key]
                src_x = tx
                src_y = ty
            else:
                src_y = max(4.0, lane_y - 140.0 * sy)

        dst_x = lane_left + dst_norm * lane_w
        dst_y = max(4.0, lane_y - (145.0 if dst_air else 38.0) * sy)

        if atk_type == "melee":
            pulse = math.sin(progress * math.pi)
            slash_spr = f"fx_slash_p{owner}"
            if style == "aoe_cleave":
                diam = max(24.0 * scale, min(145.0 * scale, max(62.0 * scale, aoe_norm * lane_w * 2.0)) * (0.62 + 0.45 * pulse))
                ax, ay, aw, ah = self._clamp_box(dst_x - diam * 0.5, dst_y - diam * 0.5, diam, diam, wb_w, wb_h)
                return [(atk_id, "ellipse", ax, ay, aw, ah, "#FFAB40", "#FFF3E0", sw_lg, slash_spr)]
            diam = (40.0 + 26.0 * pulse) * scale
            ax, ay, aw, ah = self._clamp_box(dst_x - diam * 0.5, dst_y - diam * 0.5, diam, diam, wb_w, wb_h)
            return [(atk_id, "ellipse", ax, ay, aw, ah, "#FFD54F", "#FFFFFF", sw_md, slash_spr)]

        if atk_type == "turret_enfer":
            pulse = 0.5 + 0.5 * math.sin(progress * 4.0 * math.pi)
            thick = (18.0 + 8.0 * pulse) * scale
            segs: list[tuple[str, str, float, float, float, float, str, str, float, str]] = []
            for seg_i, frac in enumerate((0.20, 0.42, 0.64, 0.84, 1.0)):
                px = src_x + (dst_x - src_x) * frac
                py = src_y + (dst_y - src_y) * frac
                is_tip = seg_i == 4
                sz = (46.0 * scale) if is_tip else (thick + 10.0 * scale)
                col = "#FFF59D" if is_tip else ("#FF9800" if seg_i % 2 == 0 else "#FF5722")
                spr = "fx_explosion_1" if is_tip else "fx_inferno_beam"
                ax, ay, aw, ah = self._clamp_box(px - sz * 0.5, py - sz * 0.5, sz, sz, wb_w, wb_h)
                segs.append((f"{atk_id}:{seg_i}", "ellipse", ax, ay, aw, ah, col, "#FFEB3B", sw_sm, spr))
            return segs

        if atk_type == "turret_mortier":
            if progress < 0.78:
                t = progress / 0.78
                px = src_x + (dst_x - src_x) * t
                py = src_y + (dst_y - src_y) * t - (165.0 * sy) * math.sin(math.pi * t)
                sz = 36.0 * scale
                ax, ay, aw, ah = self._clamp_box(px - sz * 0.5, py - sz * 0.5, sz, sz, wb_w, wb_h)
                return [(atk_id, "ellipse", ax, ay, aw, ah, "#FF7043", "#FFD54F", sw_md, "fx_mortar_shell")]
            t = (progress - 0.78) / 0.22
            blast_d = max(32.0 * scale, min(175.0 * scale, max(92.0 * scale, aoe_norm * lane_w * 2.6)) * (0.52 + 0.55 * t))
            ax, ay, aw, ah = self._clamp_box(
                dst_x - blast_d * 0.5,
                dst_y - blast_d * 0.45,
                blast_d,
                max(24.0 * scale, blast_d * 0.72),
                wb_w,
                wb_h,
            )
            return [(atk_id, "ellipse", ax, ay, aw, ah, "#E53935", "#FFD54F", sw_lg, self._explosion_sprite_for_progress(t))]

        if atk_type == "turret_canon":
            if progress >= 0.85:
                t = (progress - 0.85) / 0.15
                sz = 60.0 * scale
                ax, ay, aw, ah = self._clamp_box(dst_x - sz * 0.5, dst_y - sz * 0.5, sz, sz, wb_w, wb_h)
                return [(atk_id, "ellipse", ax, ay, aw, ah, "#FF9800", "#FFF3E0", sw_lg, self._explosion_sprite_for_progress(t))]
            t = progress / 0.85
            px = src_x + (dst_x - src_x) * t
            py = src_y + (dst_y - src_y) * t - (42.0 * sy) * math.sin(math.pi * t)
            sz = 32.0 * scale
            ax, ay, aw, ah = self._clamp_box(px - sz * 0.5, py - sz * 0.5, sz, sz, wb_w, wb_h)
            return [(atk_id, "ellipse", ax, ay, aw, ah, "#37474F", "#CFD8DC", sw_md, "fx_cannonball")]

        px = src_x + (dst_x - src_x) * progress
        py = src_y + (dst_y - src_y) * progress - (24.0 * sy) * math.sin(math.pi * progress)
        if style in ("fireball", "dragon_fire", "venom", "potion"):
            if progress >= 0.85:
                t = (progress - 0.85) / 0.15
                sz = 64.0 * scale
                ax, ay, aw, ah = self._clamp_box(dst_x - sz * 0.5, dst_y - sz * 0.5, sz, sz, wb_w, wb_h)
                fill_c = "#8BC34A" if style in ("venom", "potion") else "#FF7043"
                return [(atk_id, "ellipse", ax, ay, aw, ah, fill_c, "#FFD54F", sw_lg, self._explosion_sprite_for_progress(t))]
            fw, fh = 32.0 * scale, 26.0 * scale
            ax, ay, aw, ah = self._clamp_box(px - fw * 0.5, py - fh * 0.5, fw, fh, wb_w, wb_h)
            fill_c = "#9CCC65" if style in ("venom", "potion") else "#FF8F00"
            spr_k = "fx_arcane_orb" if style in ("venom", "potion") else f"fx_fireball_p{owner}"
            return [(atk_id, "ellipse", ax, ay, aw, ah, fill_c, "#FFF176", sw_md, spr_k)]
        if style in ("arcane", "repulsor", "laser", "electric"):
            if progress >= 0.85:
                sz = 56.0 * scale
                ax, ay, aw, ah = self._clamp_box(dst_x - sz * 0.5, dst_y - sz * 0.5, sz, sz, wb_w, wb_h)
                return [(atk_id, "ellipse", ax, ay, aw, ah, "#40C4FF", "#E1F5FE", sw_lg, "fx_explosion_2")]
            sz = 28.0 * scale
            ax, ay, aw, ah = self._clamp_box(px - sz * 0.5, py - sz * 0.5, sz, sz, wb_w, wb_h)
            fill_c = "#00E676" if style == "laser" else "#40C4FF"
            return [(atk_id, "ellipse", ax, ay, aw, ah, fill_c, "#E1F5FE", sw_md, "fx_arcane_orb")]

        aw_i, ah_i = 36.0 * scale, 16.0 * scale
        ax, ay, aw, ah = self._clamp_box(px - aw_i * 0.5, py - ah_i * 0.5, aw_i, ah_i, wb_w, wb_h)
        return [(atk_id, "rectangle", ax, ay, aw, ah, "#FFD54F", "#FFF8E1", sw_sm, f"fx_arrow_p{owner}")]

    def _ensure_decor_shape(
        self,
        key: str,
        shape_type: str,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str,
        stroke: str,
        stroke_width: float,
        track_fill: bool = False,
    ) -> int:
        tok = f"DECOR:{key}"
        if key not in self._decor_ids and key not in self._pending_decor:
            self._pending_decor.add(key)
            self._add_shape(
                tok,
                shape_type,
                x,
                y,
                w,
                h,
                fill,
                stroke,
                stroke_width,
                {"fill": fill} if track_fill else {},
            )
            return 1
        if track_fill and key in self._decor_ids:
            eid = self._decor_ids[key]
            prev = self._last_rendered.setdefault(tok, {})
            if prev.get("fill") != fill:
                igs.service_call(
                    "Whiteboard", "setStringProperty", (eid, "fill", fill), None
                )
                prev["fill"] = fill
                self._rpc_updates_sent += 1
                return 1
        return 0

    def timer_timeout(self) -> None:
        with self._lock:
            if not self._whiteboard_connected:
                return

            ops_this_tick = 0
            gen_start = self._scene_gen

            while self._pending_chat_events:
                msg = self._pending_chat_events.pop(0)
                self.chat_message_o = msg
                if self._auto_map and not self._chat_mapped_externally:
                    self._sent_via_chat_service = True
                    igs.service_call("Whiteboard", "chat", (msg,), None)
                ops_this_tick += 1

            wb_w = float(self._wb_width)
            wb_h = float(self._wb_height)
            sx = wb_w / REF_WB_WIDTH
            sy = wb_h / REF_WB_HEIGHT
            scale = max(0.25, min(sx, sy))

            lane_left = round(wb_w * 0.145, 1)
            lane_right = round(wb_w * 0.855, 1)
            lane_w = max(40.0, lane_right - lane_left)
            lane_y = round(wb_h * 0.70, 1)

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
                igs.service_call("Whiteboard", "setBackgroundColor", (bg,), None)
                ops_this_tick += 1

            if self._hybrid_canvas and self._renderer is not None and self._renderer.available:
                ops_this_tick += self._render_hybrid_frame(
                    wb_w, wb_h, sx, sy, scale, status, elapsed_sec, p1, p2, default_hp, gen_start
                )
                if self._scene_gen != gen_start:
                    return
                if ops_this_tick == 0:
                    self._noop_ticks += 1
                return

            # 1. Décor structuré : scène illustrée par âge (max J1/J2) ou repli géométrique
            highest_age = max(1, min(5, max(int(p1.get("age", 1)), int(p2.get("age", 1)))))
            bg_key = f"bg_age_{highest_age}" if f"bg_age_{highest_age}" in self._sprites_b64 else "bg_battlefield"
            use_bg = self._use_sprites and (bg_key in self._sprites_b64)
            bar_pad = round(max(6.0, 12.0 * sx), 1)
            sw_2 = round(max(1.0, 2.0 * scale), 1)
            sw_3 = round(max(1.2, 3.0 * scale), 1)
            hud_y = round(max(4.0, 8.0 * sy), 1)
            hud_h = round(max(44.0, 68.0 * sy), 1)
            hud_card_w = round(max(120.0, min(wb_w * 0.30, 340.0 * sx)), 1)
            hud_center_w = round(max(110.0, min(wb_w * 0.28, 320.0 * sx)), 1)
            hud_center_h = round(max(26.0, 42.0 * sy), 1)

            if use_bg:
                prev_bg = self._last_rendered.get("DECOR:BG_SCENE", {}).get("bg_key")
                if "BG_SCENE" in self._decor_ids and prev_bg != bg_key:
                    old_eid = self._decor_ids.pop("BG_SCENE")
                    self._last_rendered.pop("DECOR:BG_SCENE", None)
                    igs.service_call("Whiteboard", "remove", (old_eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1
                if "BG_SCENE" not in self._decor_ids and "BG_SCENE" not in self._pending_decor:
                    self._pending_decor.add("BG_SCENE")
                    if self._add_image(
                        "DECOR:BG_SCENE",
                        bg_key,
                        0.0,
                        0.0,
                        wb_w,
                        wb_h,
                        {"is_image": True, "bg_key": bg_key},
                    ):
                        ops_this_tick += 1
                    else:
                        self._pending_decor.discard("BG_SCENE")
                        use_bg = False

            if use_bg:
                ops_this_tick += self._ensure_decor_shape(
                    "HUD_P1_CARD",
                    "rectangle",
                    bar_pad,
                    hud_y,
                    hud_card_w,
                    hud_h,
                    "#0E1726",
                    "#42A5F5",
                    sw_2,
                )
                ops_this_tick += self._ensure_decor_shape(
                    "HUD_P2_CARD",
                    "rectangle",
                    round(wb_w - bar_pad - hud_card_w, 1),
                    hud_y,
                    hud_card_w,
                    hud_h,
                    "#0E1726",
                    "#EF5350",
                    sw_2,
                )
                ops_this_tick += self._ensure_decor_shape(
                    "HUD_BAR",
                    "rectangle",
                    round((wb_w - hud_center_w) * 0.5, 1),
                    hud_y,
                    hud_center_w,
                    hud_center_h,
                    "#0E1726",
                    "#FFD54F",
                    sw_2,
                )
                mid_w = round(max(2.0, 4.0 * sx), 1)
                mid_h = round(max(6.0, 14.0 * sy), 1)
                if "LANE" not in self._static_ids and "LANE" not in self._pending_static:
                    self._pending_static.add("LANE")
                    self._add_shape(
                        "LANE",
                        "rectangle",
                        round(wb_w * 0.5 - mid_w * 0.5, 1),
                        round(max(0.0, lane_y - 2.0 * sy), 1),
                        mid_w,
                        mid_h,
                        "#FFD54F",
                        "transparent",
                        0.0,
                        {},
                    )
                    ops_this_tick += 1
            else:
                horizon_h = round(max(12.0, 46.0 * sy), 1)
                sky_h = round(max(20.0, lane_y - horizon_h + 4.0 * sy), 1)
                horizon_y = round(max(12.0, lane_y - horizon_h), 1)
                ops_this_tick += self._ensure_decor_shape(
                    "SKY", "rectangle", 0.0, 0.0, wb_w, sky_h,
                    "#152238", "transparent", 0.0,
                )
                ops_this_tick += self._ensure_decor_shape(
                    "HORIZON", "rectangle", 0.0, horizon_y, wb_w, min(horizon_h, max(1.0, wb_h - horizon_y)),
                    "#233754", "transparent", 0.0,
                )
                ops_this_tick += self._ensure_decor_shape(
                    "GROUND", "rectangle", 0.0, lane_y, wb_w, max(1.0, wb_h - lane_y),
                    "#1E3529", "transparent", 0.0,
                )

                lane_pad = round(max(4.0, 16.0 * sx), 1)
                lane_h = round(max(8.0, 22.0 * sy), 1)
                lane_x = round(max(0.0, lane_left - lane_pad), 1)
                lane_rect_w = round(min(wb_w - lane_x, lane_w + 2.0 * lane_pad), 1)
                lane_rect_y = round(max(0.0, lane_y - max(1.5, 3.0 * sy)), 1)
                if "LANE" not in self._static_ids and "LANE" not in self._pending_static:
                    self._pending_static.add("LANE")
                    self._add_shape(
                        "LANE",
                        "rectangle",
                        lane_x,
                        lane_rect_y,
                        lane_rect_w,
                        lane_h,
                        "#4A5563",
                        "#78909C",
                        round(max(1.0, 2.0 * scale), 1),
                        {},
                    )
                    ops_this_tick += 1

                mid_w = round(max(2.0, 4.0 * sx), 1)
                mid_h = round(max(6.0, 16.0 * sy), 1)
                ops_this_tick += self._ensure_decor_shape(
                    "MIDLINE", "rectangle", round(wb_w * 0.5 - mid_w * 0.5, 1), lane_y, mid_w, mid_h,
                    "#90A4AE", "transparent", 0.0,
                )

            # 2. Châteaux, badges d'Âge & Barres de PV nettes
            base_w = round(max(28.0, wb_w * 0.075), 1)
            base_h = round(max(44.0, wb_h * 0.22), 1)
            tower_w = round(base_w * 0.34, 1)
            tower_h = round(base_h * 1.12, 1)
            bar_w = (
                round(max(70.0, hud_card_w - 24.0 * sx), 1)
                if use_bg
                else round(max(70.0, min(wb_w * 0.22, wb_w * 0.18)), 1)
            )
            bar_h = round(max(10.0, (16.0 if use_bg else 20.0) * scale), 1)

            p1_age = int(p1.get("age", 1))
            p2_age = int(p2.get("age", 1))
            p1_age_cfg = self._ages_by_level.get(p1_age, {})
            p2_age_cfg = self._ages_by_level.get(p2_age, {})
            p1_fill = str(p1_age_cfg.get("theme_color", "#8D6E63"))
            p2_fill = str(p2_age_cfg.get("theme_color", "#8D6E63"))

            margin_x = round(wb_w * 0.055, 1)
            base_specs = [
                ("p1", "P1", "BASE_P1", "HP_BG_P1", "HP_FILL_P1", "HP_TXT_P1", 1, p1, p1_age_cfg, p1_fill, "#42A5F5", margin_x),
                ("p2", "P2", "BASE_P2", "HP_BG_P2", "HP_FILL_P2", "HP_TXT_P2", 2, p2, p2_age_cfg, p2_fill, "#EF5350", round(wb_w - margin_x - base_w, 1)),
            ]
            active_turrets: dict[str, tuple[str, float, float]] = {}
            active_farms: dict[str, tuple[str, int, int, int]] = {}
            player_ages: dict[int, int] = {1: 1, 2: 1}

            for pkey, p_tag, base_tok, hp_bg_tok, hp_fill_tok, hp_txt_tok, pid, bdata, age_cfg, bfill, bstroke, bx in base_specs:
                by = round(max(4.0, lane_y - base_h), 1)
                tower_y = round(max(2.0, lane_y - tower_h), 1)
                age_lvl = int(bdata.get("age", 1))
                player_ages[pid] = max(1, min(5, age_lvl))
                age_name = str(age_cfg.get("name", f"Âge {age_lvl}"))

                if not use_bg:
                    # Tours latérales & porte/bannière uniquement en mode repli géométrique
                    tl_x = round(max(2.0, min(wb_w - tower_w - 2.0, bx - tower_w * 0.45)), 1)
                    tr_x = round(max(2.0, min(wb_w - tower_w - 2.0, bx + base_w - tower_w * 0.55)), 1)
                    ops_this_tick += self._ensure_decor_shape(
                        f"{p_tag}_TOWER_L", "rectangle", tl_x, tower_y, tower_w, tower_h,
                        bfill, bstroke, sw_2, track_fill=True,
                    )
                    ops_this_tick += self._ensure_decor_shape(
                        f"{p_tag}_TOWER_R", "rectangle", tr_x, tower_y, tower_w, tower_h,
                        bfill, bstroke, sw_2, track_fill=True,
                    )

                    gate_w = round(base_w * 0.36, 1)
                    gate_h = round(base_h * 0.34, 1)
                    ops_this_tick += self._ensure_decor_shape(
                        f"{p_tag}_GATE",
                        "ellipse",
                        round(bx + (base_w - gate_w) * 0.5, 1),
                        round(max(2.0, lane_y - gate_h + 2.0 * sy), 1),
                        gate_w,
                        gate_h,
                        "#1B2432",
                        "#CFD8DC",
                        sw_2,
                    )

                if use_bg:
                    badge_h = round(max(5.0, 8.0 * scale), 1)
                    badge_w = round(min(bar_w, bar_w * (0.35 + 0.16 * age_lvl)), 1)
                    badge_x = round(
                        (bar_pad + 12.0 * sx)
                        if pid == 1
                        else (wb_w - bar_pad - hud_card_w + 12.0 * sx),
                        1,
                    )
                    badge_y = round(hud_y + hud_h - badge_h - 4.0 * sy, 1)
                else:
                    badge_w = round(min(base_w, base_w * (0.48 + 0.13 * age_lvl)), 1)
                    badge_h = round(max(5.0, 12.0 * scale), 1)
                    badge_x = round(max(2.0, min(wb_w - badge_w - 2.0, bx + (base_w - badge_w) / 2.0)), 1)
                    badge_y = round(max(2.0, by - 14.0 * sy), 1)

                    flag_w = round(max(10.0, 22.0 * scale), 1)
                    flag_h = round(max(6.0, 12.0 * scale), 1)
                    flag_x = round(max(2.0, min(wb_w - flag_w - 2.0, bx + base_w * 0.5 - flag_w * 0.5)), 1)
                    flag_y = round(max(2.0, badge_y - 16.0 * sy), 1)
                    ops_this_tick += self._ensure_decor_shape(
                        f"{p_tag}_FLAG",
                        "rectangle",
                        flag_x,
                        flag_y,
                        flag_w,
                        flag_h,
                        bstroke,
                        "#FFD54F",
                        round(max(1.0, 1.5 * scale), 1),
                    )

                # Donjon central (BASE_P1 / BASE_P2 : sprite 2.5D addImage agrandi au ratio exact ou repli géométrique)
                hdv_sprite = f"hdv_age_{max(1, min(5, age_lvl))}_p{pid}"
                hdv_target_h = round(base_h * (1.65 if use_bg else 1.48), 1)
                hdv_img_w, hdv_img_h = self._sprite_aspect_size(hdv_sprite, hdv_target_h)
                max_hdv_w = round(wb_w * (0.175 if use_bg else 0.16), 1)
                if hdv_img_w > max_hdv_w and hdv_img_w > 0:
                    fit = max_hdv_w / hdv_img_w
                    hdv_img_w = round(hdv_img_w * fit, 1)
                    hdv_img_h = round(hdv_img_h * fit, 1)
                hdv_img_x, hdv_img_y, hdv_img_w, hdv_img_h = self._clamp_box(
                    bx + base_w * 0.5 - hdv_img_w * 0.5,
                    lane_y + (14.0 if use_bg else 6.0) * sy - hdv_img_h,
                    hdv_img_w,
                    hdv_img_h,
                    wb_w,
                    wb_h,
                )
                if base_tok not in self._static_ids and base_tok not in self._pending_static:
                    self._pending_static.add(base_tok)
                    if not self._add_image(
                        base_tok,
                        hdv_sprite,
                        hdv_img_x,
                        hdv_img_y,
                        hdv_img_w,
                        hdv_img_h,
                        {"fill": bfill, "age": age_lvl, "is_image": True},
                    ):
                        self._add_shape(
                            base_tok,
                            "rectangle",
                            bx,
                            by,
                            base_w,
                            base_h,
                            bfill,
                            bstroke,
                            sw_3,
                            {"fill": bfill, "age": age_lvl, "is_image": False},
                        )
                    ops_this_tick += 1
                elif base_tok in self._static_ids:
                    prev = self._last_rendered.get(base_tok, {})
                    if prev.get("is_image"):
                        if prev.get("age") != age_lvl:
                            eid = self._static_ids.pop(base_tok)
                            self._last_rendered.pop(base_tok, None)
                            igs.service_call("Whiteboard", "remove", (eid,), None)
                            self._rpc_updates_sent += 1
                            ops_this_tick += 1
                            self._pending_static.add(base_tok)
                            if not self._add_image(
                                base_tok,
                                hdv_sprite,
                                hdv_img_x,
                                hdv_img_y,
                                hdv_img_w,
                                hdv_img_h,
                                {"fill": bfill, "age": age_lvl, "is_image": True},
                            ):
                                self._add_shape(
                                    base_tok,
                                    "rectangle",
                                    bx,
                                    by,
                                    base_w,
                                    base_h,
                                    bfill,
                                    bstroke,
                                    sw_3,
                                    {"fill": bfill, "age": age_lvl, "is_image": False},
                                )
                            ops_this_tick += 1
                    elif prev.get("fill") != bfill:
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
                badge_tok = f"AGE_BADGE:{pkey}"
                if pkey not in self._age_badge_ids and pkey not in self._pending_age_badges:
                    self._pending_age_badges.add(pkey)
                    self._add_shape(
                        badge_tok,
                        "rectangle",
                        badge_x,
                        badge_y,
                        badge_w,
                        badge_h,
                        bfill,
                        "#FFD54F",
                        sw_2,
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
                    if prev.get("width") != badge_w and pkey in self._age_badge_ids:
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
                t_step = round(max(16.0, 44.0 * scale), 1)
                for s_idx, t_id in enumerate(slot_list):
                    if t_id:
                        t_key = f"{pkey}:{s_idx}"
                        if use_bg:
                            if pid == 1:
                                tx = round(bx + base_w * 0.25 + s_idx * t_step, 1)
                            else:
                                tx = round(bx + base_w * 0.55 - s_idx * t_step, 1)
                            ty = round(max(hud_y + hud_h + 6.0, hdv_img_y + hdv_img_h * 0.34), 1)
                        else:
                            tx = round(bx - 12.0 * scale + s_idx * t_step, 1)
                            ty = round(max(2.0, hdv_img_y + 14.0 * sy), 1)
                        active_turrets[t_key] = (str(t_id), tx, ty)

                # Collecte des bâtiments de ressources actifs pour ce joueur
                raw_blds = bdata.get("buildings", {})
                if isinstance(raw_blds, dict):
                    ordered_ids = [b for b in self._farm_order if int(raw_blds.get(b, 0) or 0) > 0]
                    for extra_b in sorted(raw_blds.keys()):
                        if extra_b not in ordered_ids and int(raw_blds.get(extra_b, 0) or 0) > 0:
                            ordered_ids.append(str(extra_b))
                    for slot_i, b_id in enumerate(ordered_ids[:6]):
                        active_farms[f"{pkey}:{b_id}"] = (
                            str(b_id),
                            pid,
                            int(raw_blds[b_id]),
                            slot_i,
                        )

                if use_bg:
                    bar_x = round(
                        (bar_pad + 12.0 * sx)
                        if pid == 1
                        else (wb_w - bar_pad - hud_card_w + 12.0 * sx),
                        1,
                    )
                    hp_txt_y = round(hud_y + 4.0 * sy, 1)
                    bar_y = round(hud_y + 26.0 * sy, 1)
                else:
                    bar_x = bar_pad if pid == 1 else round(max(bar_pad, wb_w - bar_pad - bar_w), 1)
                    hp_txt_gap = round(max(14.0, 26.0 * sy), 1)
                    bar_y = round(max(hp_txt_gap + 4.0, hdv_img_y - 34.0 * sy), 1)
                    hp_txt_y = round(max(2.0, bar_y - hp_txt_gap), 1)
                if hp_bg_tok not in self._static_ids and hp_bg_tok not in self._pending_static:
                    self._pending_static.add(hp_bg_tok)
                    self._add_shape(
                        hp_bg_tok,
                        "rectangle",
                        bar_x,
                        bar_y,
                        bar_w,
                        bar_h,
                        "#17202B",
                        "#90A4AE",
                        sw_2,
                        {},
                    )
                    ops_this_tick += 1

                hp_val = max(0, int(bdata.get("hp", 0)))
                max_hp = max(1, int(bdata.get("max_hp", default_hp)))
                ratio = max(0.0, min(1.0, hp_val / max_hp))
                cur_bar_w = round(max(1.0, (bar_w - 4.0) * ratio), 1)
                cur_bar_col = self._hp_bar_color(ratio)

                if hp_fill_tok not in self._static_ids and hp_fill_tok not in self._pending_static:
                    self._pending_static.add(hp_fill_tok)
                    self._add_shape(
                        hp_fill_tok,
                        "rectangle",
                        bar_x + 2.0,
                        bar_y + 2.0,
                        cur_bar_w,
                        max(4.0, bar_h - 4.0),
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
                    if prev.get("fill") != cur_bar_col and hp_fill_tok in self._static_ids:
                        igs.service_call(
                            "Whiteboard",
                            "setStringProperty",
                            (eid, "fill", cur_bar_col),
                            None,
                        )
                        prev["fill"] = cur_bar_col
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

                hp_label = f"J{pid}  {hp_val}/{max_hp}"
                if hp_txt_tok not in self._static_ids and hp_txt_tok not in self._pending_static:
                    self._pending_static.add(hp_txt_tok)
                    self._add_text(
                        hp_txt_tok,
                        hp_label,
                        bar_x,
                        hp_txt_y,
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

            t_target_h = round(max(20.0, min(wb_h * 0.105, 86.0 * scale)), 1)
            t_fallback_sz = round(max(10.0, 20.0 * scale), 1)
            turret_centers: dict[str, tuple[str, float, float]] = {}
            for t_key, (t_id, tx, ty) in active_turrets.items():
                shape_type, t_fill = TURRET_COLORS.get(t_id, ("rectangle", "#90A4AE"))
                t_stroke = "#42A5F5" if t_key.startswith("p1:") else "#EF5350"
                t_pid = 1 if t_key.startswith("p1:") else 2
                t_sprite = f"turret_{t_id}_p{t_pid}"
                t_img_w, t_img_h = self._sprite_aspect_size(t_sprite, t_target_h)
                t_img_x, t_img_y, t_img_w, t_img_h = self._clamp_box(
                    tx + 24.0 * scale - t_img_w * 0.5,
                    ty + 20.0 * scale - t_img_h * 0.5,
                    t_img_w,
                    t_img_h,
                    wb_w,
                    wb_h,
                )
                t_fb_x, t_fb_y, t_fb_w, t_fb_h = self._clamp_box(
                    tx, ty, t_fallback_sz, t_fallback_sz, wb_w, wb_h
                )
                if self._use_sprites and t_sprite in self._sprites_b64:
                    turret_centers[t_key] = (
                        t_id,
                        round(t_img_x + t_img_w * 0.5, 1),
                        round(t_img_y + t_img_h * 0.5, 1),
                    )
                else:
                    turret_centers[t_key] = (
                        t_id,
                        round(t_fb_x + t_fb_w * 0.5, 1),
                        round(t_fb_y + t_fb_h * 0.5, 1),
                    )
                tok = f"TURRET:{t_key}"
                if t_key not in self._turret_ids and t_key not in self._pending_turrets:
                    self._pending_turrets.add(t_key)
                    if not self._add_image(
                        tok,
                        t_sprite,
                        t_img_x,
                        t_img_y,
                        t_img_w,
                        t_img_h,
                        {"fill": t_fill, "id": t_id, "is_image": True},
                    ):
                        self._add_shape(
                            tok,
                            shape_type,
                            t_fb_x,
                            t_fb_y,
                            t_fb_w,
                            t_fb_h,
                            t_fill,
                            t_stroke,
                            sw_2,
                            {"fill": t_fill, "id": t_id, "is_image": False},
                        )
                    ops_this_tick += 1
                elif t_key in self._turret_ids:
                    eid = self._turret_ids[t_key]
                    prev = self._last_rendered.setdefault(tok, {})
                    if prev.get("is_image"):
                        if prev.get("id") != t_id:
                            self._turret_ids.pop(t_key)
                            self._last_rendered.pop(tok, None)
                            igs.service_call("Whiteboard", "remove", (eid,), None)
                            self._rpc_updates_sent += 1
                            ops_this_tick += 1
                            self._pending_turrets.add(t_key)
                            if not self._add_image(
                                tok,
                                t_sprite,
                                t_img_x,
                                t_img_y,
                                t_img_w,
                                t_img_h,
                                {"fill": t_fill, "id": t_id, "is_image": True},
                            ):
                                self._add_shape(
                                    tok,
                                    shape_type,
                                    t_fb_x,
                                    t_fb_y,
                                    t_fb_w,
                                    t_fb_h,
                                    t_fill,
                                    t_stroke,
                                    sw_2,
                                    {"fill": t_fill, "id": t_id, "is_image": False},
                                )
                            ops_this_tick += 1
                    elif prev.get("fill") != t_fill:
                        igs.service_call(
                            "Whiteboard", "setStringProperty", (eid, "fill", t_fill), None
                        )
                        prev["fill"] = t_fill
                        prev["id"] = t_id
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

            # 2b-bis. Bâtiments de ressources visibles sur le Whiteboard + compteur "xN"
            for f_key in list(self._farm_qty_ids.keys()):
                if f_key not in active_farms:
                    eid = self._farm_qty_ids.pop(f_key)
                    self._last_rendered.pop(f"FARM_QTY:{f_key}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for f_key in list(self._pending_farm_qtys):
                if f_key not in active_farms:
                    self._orphaned_farm_qty_keys.add(f_key)

            for f_key in list(self._farm_ids.keys()):
                if f_key not in active_farms:
                    eid = self._farm_ids.pop(f_key)
                    self._last_rendered.pop(f"FARM:{f_key}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for f_key in list(self._pending_farms):
                if f_key not in active_farms:
                    self._orphaned_farm_keys.add(f_key)

            ground_top = round(lane_y + max(6.0, (24.0 if use_bg else 16.0) * sy), 1)
            bottom_pad = round(max(10.0, 16.0 * sy), 1)
            row_gap = round(max(6.0, 14.0 * sy), 1)
            avail_h = max(32.0, wb_h - ground_top - bottom_pad)
            max_row_h = max(14.0, (avail_h - row_gap) / 2.0)
            farm_target_h = round(max(14.0, min(72.0 * scale, max_row_h)), 1)
            side_pad = round(max(6.0, 12.0 * sx), 1)
            step_x = round(min(max(22.0, wb_w * 0.048), max(22.0, (wb_w * 0.42 - side_pad) / 3.0)), 1)
            farm_fb_w = round(max(14.0, 36.0 * scale), 1)
            farm_fb_h = round(max(12.0, 32.0 * scale), 1)
            for f_key, (b_id, f_pid, f_lvl, slot_i) in active_farms.items():
                f_age = player_ages.get(f_pid, 1)
                age_sprite = f"farm_{b_id}_age_{f_age}_p{f_pid}"
                f_sprite = age_sprite if age_sprite in self._sprites_b64 else f"farm_{b_id}_p{f_pid}"
                f_img_w, f_img_h = self._sprite_aspect_size(f_sprite, farm_target_h)
                col = slot_i % 3
                row = slot_i // 3
                if f_pid == 1:
                    raw_fx = side_pad + col * step_x
                else:
                    raw_fx = wb_w - side_pad - col * step_x - f_img_w
                raw_fy = ground_top + row * (farm_target_h + row_gap)
                fx = round(max(2.0, min(wb_w - f_img_w - 2.0, raw_fx)), 1)
                fy = round(max(ground_top, min(max(ground_top, wb_h - f_img_h - bottom_pad), raw_fy)), 1)
                f_fb_x, f_fb_y, f_fb_w_c, f_fb_h_c = self._clamp_box(
                    raw_fx, raw_fy, farm_fb_w, farm_fb_h, wb_w, wb_h
                )
                tok = f"FARM:{f_key}"
                f_fill = FARM_FALLBACK_COLORS.get(b_id, "#FFB300")
                f_stroke = "#42A5F5" if f_pid == 1 else "#EF5350"
                if f_key not in self._farm_ids and f_key not in self._pending_farms:
                    self._pending_farms.add(f_key)
                    if not self._add_image(
                        tok,
                        f_sprite,
                        fx,
                        fy,
                        f_img_w,
                        f_img_h,
                        {"x": fx, "y": fy, "id": b_id, "age": f_age, "is_image": True},
                    ):
                        self._add_shape(
                            tok,
                            "rectangle",
                            f_fb_x,
                            f_fb_y,
                            f_fb_w_c,
                            f_fb_h_c,
                            f_fill,
                            f_stroke,
                            sw_2,
                            {"x": f_fb_x, "y": f_fb_y, "id": b_id, "age": f_age, "is_image": False},
                        )
                    ops_this_tick += 1
                elif f_key in self._farm_ids:
                    eid = self._farm_ids[f_key]
                    prev = self._last_rendered.setdefault(tok, {})
                    if prev.get("is_image") and prev.get("age") != f_age:
                        self._farm_ids.pop(f_key)
                        self._last_rendered.pop(tok, None)
                        igs.service_call("Whiteboard", "remove", (eid,), None)
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                        self._pending_farms.add(f_key)
                        if not self._add_image(
                            tok,
                            f_sprite,
                            fx,
                            fy,
                            f_img_w,
                            f_img_h,
                            {"x": fx, "y": fy, "id": b_id, "age": f_age, "is_image": True},
                        ):
                            self._add_shape(
                                tok,
                                "rectangle",
                                f_fb_x,
                                f_fb_y,
                                f_fb_w_c,
                                f_fb_h_c,
                                f_fill,
                                f_stroke,
                                sw_2,
                                {"x": f_fb_x, "y": f_fb_y, "id": b_id, "age": f_age, "is_image": False},
                            )
                        ops_this_tick += 1
                    else:
                        target_fx = fx if prev.get("is_image") else f_fb_x
                        target_fy = fy if prev.get("is_image") else f_fb_y
                        if abs(target_fx - float(prev.get("x", -9999.0))) >= 1.0 or abs(target_fy - float(prev.get("y", -9999.0))) >= 1.0:
                            igs.service_call("Whiteboard", "moveTo", (eid, float(target_fx), float(target_fy)), None)
                            prev["x"] = target_fx
                            prev["y"] = target_fy
                            self._rpc_updates_sent += 1
                            ops_this_tick += 1

                qty_text = f"x{max(1, int(f_lvl))}"
                qx = round(max(2.0, min(wb_w - 28.0, fx + f_img_w * 0.56)), 1)
                qy = round(max(2.0, min(wb_h - 16.0, fy + f_img_h - max(4.0, 6.0 * scale))), 1)
                qty_tok = f"FARM_QTY:{f_key}"
                if f_key not in self._farm_qty_ids and f_key not in self._pending_farm_qtys:
                    self._pending_farm_qtys.add(f_key)
                    self._add_text(
                        qty_tok,
                        qty_text,
                        qx,
                        qy,
                        "#FFD54F",
                        {"text": qty_text, "x": qx, "y": qy},
                    )
                    ops_this_tick += 1
                elif f_key in self._farm_qty_ids:
                    qeid = self._farm_qty_ids[f_key]
                    prev_q = self._last_rendered.setdefault(qty_tok, {})
                    if (
                        abs(qx - float(prev_q.get("x", -9999.0))) >= 1.0
                        or abs(qy - float(prev_q.get("y", -9999.0))) >= 1.0
                    ):
                        igs.service_call("Whiteboard", "moveTo", (qeid, float(qx), float(qy)), None)
                        prev_q["x"] = qx
                        prev_q["y"] = qy
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                    if prev_q.get("text") != qty_text and f_key in self._farm_qty_ids:
                        igs.service_call("Whiteboard", "setStringProperty", (qeid, "text", qty_text), None)
                        prev_q["text"] = qty_text
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

            # 2c. Sorts ultimes actifs sur la ligne (animation progressive + FX)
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

            desired_spell_fx: dict[str, tuple[str, float, float, float, float, str, str, float, str]] = {}
            for s_key, sp in active_spells_map.items():
                main_shape, fx_items = self._compute_spell_visuals(
                    sp, lane_left, lane_w, lane_y, scale=scale, sy=sy, wb_w=wb_w, wb_h=wb_h
                )
                m_shape, mx, my, mw, mh, m_fill, m_stroke, m_sw = main_shape
                ops_this_tick += self._sync_dynamic_shape(
                    self._spell_ids,
                    self._pending_spells,
                    "SPELL",
                    s_key,
                    m_shape,
                    mx,
                    my,
                    mw,
                    mh,
                    m_fill,
                    m_stroke,
                    m_sw,
                    gen_start,
                    wb_w=wb_w,
                    wb_h=wb_h,
                )
                if self._scene_gen != gen_start:
                    return
                for fx_idx, f_shape, fx, fy, fw, fh, f_fill, f_stroke, f_sw, f_spr in fx_items:
                    desired_spell_fx[f"{s_key}:{fx_idx}"] = (
                        f_shape,
                        fx,
                        fy,
                        fw,
                        fh,
                        f_fill,
                        f_stroke,
                        f_sw,
                        f_spr,
                    )

            for fx_key in list(self._spell_fx_ids.keys()):
                if fx_key not in desired_spell_fx:
                    eid = self._spell_fx_ids.pop(fx_key)
                    self._last_rendered.pop(f"SPELL_FX:{fx_key}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for fx_key in list(self._pending_spell_fx):
                if fx_key not in desired_spell_fx:
                    self._orphaned_spell_fx_keys.add(fx_key)

            for fx_key, (f_shape, fx, fy, fw, fh, f_fill, f_stroke, f_sw, f_spr) in desired_spell_fx.items():
                ops_this_tick += self._sync_dynamic_visual(
                    self._spell_fx_ids,
                    self._pending_spell_fx,
                    "SPELL_FX",
                    fx_key,
                    f_shape,
                    fx,
                    fy,
                    fw,
                    fh,
                    f_fill,
                    f_stroke,
                    f_sw,
                    gen_start,
                    sprite_key=f_spr,
                    wb_w=wb_w,
                    wb_h=wb_h,
                )
                if self._scene_gen != gen_start:
                    return

            # 3. Bandeau statut central
            paused = bool(self._world_state.get("paused", False))
            banner_txt, banner_col = self._banner_for_status(status, elapsed_sec, paused=paused)
            if "BANNER" not in self._static_ids and "BANNER" not in self._pending_static:
                self._pending_static.add("BANNER")
                banner_x = round(wb_w * 0.5 - min(wb_w * 0.11, 118.0 * sx), 1) if use_bg else round(wb_w * 0.46, 1)
                banner_y = round(hud_y + max(5.0, 9.0 * sy), 1) if use_bg else round(max(4.0, wb_h * 0.03), 1)
                self._add_text(
                    "BANNER",
                    banner_txt,
                    banner_x,
                    banner_y,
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
                if prev.get("color") != banner_col and "BANNER" in self._static_ids:
                    igs.service_call(
                        "Whiteboard", "setStringProperty", (eid, "color", banner_col), None
                    )
                    prev["color"] = banner_col
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            # 4. Unités sur la ligne 1D (formes/tailles par rôle + élan mêlée + mini barre PV dirty-checked)
            melee_lunge_by_uid: dict[str, float] = {}
            desired_attacks: dict[str, tuple[str, float, float, float, float, str, str, float, str]] = {}
            for atk in self._world_state.get("attacks", []):
                if not isinstance(atk, dict) or not atk.get("id"):
                    continue
                if str(atk.get("type", "")) == "melee" and atk.get("source_uid"):
                    atk_prog = max(0.0, min(1.0, float(atk.get("progress", 0.0))))
                    dir_sign = 1.0 if int(atk.get("owner", 1)) == 1 else -1.0
                    melee_lunge_by_uid[str(atk["source_uid"])] = round(
                        dir_sign * math.sin(atk_prog * math.pi) * (12.0 * sx), 1
                    )
                for a_key, a_shape, ax, ay, aw, ah, a_fill, a_stroke, a_sw, a_spr in self._compute_attack_visuals(
                    atk, lane_left, lane_w, lane_y, turret_centers, scale=scale, sy=sy, wb_w=wb_w, wb_h=wb_h
                ):
                    desired_attacks[a_key] = (a_shape, ax, ay, aw, ah, a_fill, a_stroke, a_sw, a_spr)

            units = [
                u for u in self._world_state.get("units", []) if isinstance(u, dict)
            ]
            alive_by_uid = {str(u["id"]): u for u in units if "id" in u}

            for uid in list(self._unit_hp_ids.keys()):
                if uid not in alive_by_uid:
                    eid = self._unit_hp_ids.pop(uid)
                    self._last_rendered.pop(f"UNIT_HP:{uid}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for uid in list(self._pending_unit_hp):
                if uid not in alive_by_uid:
                    self._orphaned_unit_hp_uids.add(uid)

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

            hp_bar_h = round(max(3.0, 6.0 * scale), 1)
            unit_top_pad = round(max(10.0, hp_bar_h + 6.0), 1)
            for uid, unit in alive_by_uid.items():
                if self._scene_gen != gen_start:
                    return
                x_norm = max(0.0, min(1.0, float(unit.get("x", 0.0))))
                u_type = str(unit.get("type", "velociraptor"))
                owner = int(unit.get("owner", 1))
                u_state = str(unit.get("state", "moving"))
                cfg = self._units_cfg.get(u_type, {})
                is_air = bool(unit.get("is_air", cfg.get("is_air", False)))

                shape_type, raw_uw, raw_uh, raw_sw, raw_air_off = UNIT_VISUAL_SPECS.get(
                    u_type, ("rectangle", 38.0, 46.0, 3.5, 108.0 if is_air else 0.0)
                )
                unit_w = round(max(12.0, raw_uw * scale), 1)
                unit_h = round(max(14.0, raw_uh * scale), 1)
                stroke_w = round(max(1.0, raw_sw * scale), 1)
                vertical_offset = (raw_air_off * sy) if is_air else (4.0 * sy)
                lunge_dx = melee_lunge_by_uid.get(uid, 0.0)
                uid_hash = sum((idx + 1) * ord(ch) for idx, ch in enumerate(uid))
                depth_y = ((uid_hash % 17) - 8) * (0.9 * sy) if use_bg else 0.0
                gait_dy = 0.0
                if status == "running":
                    if u_state == "moving":
                        freq, amp = UNIT_GAIT_SPECS.get(u_type, (0.45, 4.0))
                        phase = (
                            (self._world_seq * freq + (uid_hash % 13) * 0.45)
                            if is_air
                            else (x_norm * 140.0 + (uid_hash % 13) * 0.45)
                        )
                        gait_dy = (
                            (math.sin(phase) * amp * sy)
                            if is_air
                            else (-abs(math.sin(phase)) * amp * sy)
                        )
                    elif u_state == "attacking":
                        gait_dy = -abs(lunge_dx) * 0.35

                center_x = lane_left + x_norm * lane_w + lunge_dx
                ux = round(max(2.0, min(wb_w - unit_w - 2.0, center_x - unit_w / 2.0)), 1)
                uy = round(
                    max(unit_top_pad, min(max(unit_top_pad, wb_h - unit_h - 2.0), lane_y - unit_h - vertical_offset + depth_y + gait_dy)),
                    1,
                )
                fill = str(cfg.get("shape_color", "#FFB300"))
                stroke = (
                    "#FFD54F"
                    if u_state == "attacking"
                    else ("#42A5F5" if owner == 1 else "#EF5350")
                )
                token = f"UNIT:{uid}"
                unit_sprite = f"unit_{u_type}_p{owner}"
                base_sprite_h = UNIT_SPRITE_HEIGHTS.get(u_type, round(raw_uh * 1.65, 1))
                target_sprite_h = round(max(22.0, base_sprite_h * scale), 1)
                img_w, img_h = self._sprite_aspect_size(unit_sprite, target_sprite_h)
                img_x = round(max(2.0, min(wb_w - img_w - 2.0, center_x - img_w * 0.5)), 1)
                img_y = round(
                    max(unit_top_pad, min(max(unit_top_pad, wb_h - img_h - 2.0), lane_y - vertical_offset + 6.0 * sy + depth_y + gait_dy - img_h)),
                    1,
                )

                if uid not in self._unit_ids and uid not in self._pending_units:
                    self._pending_units.add(uid)
                    if not self._add_image(
                        token,
                        unit_sprite,
                        img_x,
                        img_y,
                        img_w,
                        img_h,
                        {
                            "x": ux,
                            "y": uy,
                            "img_x": img_x,
                            "img_y": img_y,
                            "img_w": img_w,
                            "img_h": img_h,
                            "stroke": stroke,
                            "is_image": True,
                        },
                    ):
                        self._add_shape(
                            token,
                            shape_type,
                            ux,
                            uy,
                            unit_w,
                            unit_h,
                            fill,
                            stroke,
                            stroke_w,
                            {"x": ux, "y": uy, "stroke": stroke, "is_image": False},
                        )
                    ops_this_tick += 1
                elif uid in self._unit_ids:
                    eid = self._unit_ids[uid]
                    prev = self._last_rendered.setdefault(token, {})
                    is_img = bool(prev.get("is_image", False))
                    target_x = img_x if is_img else ux
                    target_y = img_y if is_img else uy
                    prev_tx = float(prev.get("img_x", prev.get("x", -9999.0))) if is_img else float(prev.get("x", -9999.0))
                    prev_ty = float(prev.get("img_y", prev.get("y", -9999.0))) if is_img else float(prev.get("y", -9999.0))
                    if (
                        abs(target_x - prev_tx) >= 1.0
                        or abs(target_y - prev_ty) >= 1.0
                    ):
                        igs.service_call(
                            "Whiteboard", "moveTo", (eid, float(target_x), float(target_y)), None
                        )
                        if self._scene_gen != gen_start:
                            return
                        prev["x"] = ux
                        prev["y"] = uy
                        if is_img:
                            prev["img_x"] = img_x
                            prev["img_y"] = img_y
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                    if not is_img and prev.get("stroke") != stroke and uid in self._unit_ids:
                        igs.service_call(
                            "Whiteboard", "setStringProperty", (eid, "stroke", stroke), None
                        )
                        if self._scene_gen != gen_start:
                            return
                        prev["stroke"] = stroke
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

                # Mini barre de PV au-dessus de l'unité
                u_hp = max(0, int(unit.get("hp", 1)))
                u_max_hp = max(1, int(unit.get("max_hp", 1)))
                u_ratio = max(0.0, min(1.0, u_hp / u_max_hp))
                hp_bar_max = max(round(max(16.0, 34.0 * scale), 1), round(img_w * 0.65, 1)) if self._use_sprites else unit_w
                hp_w = round(max(2.0, hp_bar_max * u_ratio), 1)
                hp_col = self._hp_bar_color(u_ratio)
                raw_hp_x = (center_x - hp_bar_max * 0.5) if self._use_sprites else ux
                raw_hp_y = (img_y if self._use_sprites else uy) - max(5.0, 9.0 * sy)
                hp_x = round(max(2.0, min(wb_w - hp_w - 2.0, raw_hp_x)), 1)
                hp_y = round(max(2.0, min(wb_h - hp_bar_h - 2.0, raw_hp_y)), 1)
                hp_tok = f"UNIT_HP:{uid}"

                if uid not in self._unit_hp_ids and uid not in self._pending_unit_hp:
                    self._pending_unit_hp.add(uid)
                    self._add_shape(
                        hp_tok,
                        "rectangle",
                        hp_x,
                        hp_y,
                        hp_w,
                        hp_bar_h,
                        hp_col,
                        "#0F1520",
                        1.0,
                        {"x": hp_x, "y": hp_y, "width": hp_w, "fill": hp_col},
                    )
                    ops_this_tick += 1
                elif uid in self._unit_hp_ids:
                    hp_eid = self._unit_hp_ids[uid]
                    prev_hp = self._last_rendered.setdefault(hp_tok, {})
                    if (
                        abs(hp_x - float(prev_hp.get("x", -9999.0))) >= 1.0
                        or abs(hp_y - float(prev_hp.get("y", -9999.0))) >= 1.0
                    ):
                        igs.service_call(
                            "Whiteboard", "moveTo", (hp_eid, float(hp_x), float(hp_y)), None
                        )
                        if self._scene_gen != gen_start:
                            return
                        prev_hp["x"] = hp_x
                        prev_hp["y"] = hp_y
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                    if prev_hp.get("width") != hp_w and uid in self._unit_hp_ids:
                        igs.service_call(
                            "Whiteboard", "setDoubleProperty", (hp_eid, "width", float(hp_w)), None
                        )
                        if self._scene_gen != gen_start:
                            return
                        prev_hp["width"] = hp_w
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1
                    if prev_hp.get("fill") != hp_col and uid in self._unit_hp_ids:
                        igs.service_call(
                            "Whiteboard", "setStringProperty", (hp_eid, "fill", hp_col), None
                        )
                        if self._scene_gen != gen_start:
                            return
                        prev_hp["fill"] = hp_col
                        self._rpc_updates_sent += 1
                        ops_this_tick += 1

            # 4b. Attaques & projectiles actifs (troupes & tourelles)
            for a_key in list(self._attack_ids.keys()):
                if a_key not in desired_attacks:
                    eid = self._attack_ids.pop(a_key)
                    self._last_rendered.pop(f"ATK:{a_key}", None)
                    igs.service_call("Whiteboard", "remove", (eid,), None)
                    self._rpc_updates_sent += 1
                    ops_this_tick += 1

            for a_key in list(self._pending_attacks):
                if a_key not in desired_attacks:
                    self._orphaned_attack_keys.add(a_key)

            for a_key, (a_shape, ax, ay, aw, ah, a_fill, a_stroke, a_sw, a_spr) in desired_attacks.items():
                ops_this_tick += self._sync_dynamic_visual(
                    self._attack_ids,
                    self._pending_attacks,
                    "ATK",
                    a_key,
                    a_shape,
                    ax,
                    ay,
                    aw,
                    ah,
                    a_fill,
                    a_stroke,
                    a_sw,
                    gen_start,
                    sprite_key=a_spr,
                    wb_w=wb_w,
                    wb_h=wb_h,
                )
                if self._scene_gen != gen_start:
                    return

            # 5. Panneau statistiques de fin de partie (SUMMARY:*)
            ops_this_tick += self._sync_summary_overlay(
                wb_w, wb_h, sx, sy, sw_2, status, elapsed_sec, p1_age, p2_age
            )

            if ops_this_tick == 0:
                self._noop_ticks += 1

    def _sync_summary_overlay(
        self,
        wb_w: float,
        wb_h: float,
        sx: float,
        sy: float,
        sw_2: float,
        status: str,
        elapsed_sec: int,
        p1_age: int,
        p2_age: int,
        top_offset: float = 0.0,
    ) -> int:
        ops = 0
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
            p1_age_n = str(self._ages_by_level.get(p1_age_r, {}).get("name", f"Âge {p1_age_r}"))
            p2_age_n = str(self._ages_by_level.get(p2_age_r, {}).get("name", f"Âge {p2_age_r}"))
            p1_clicks = int(p1_st.get("clicks", 0))
            p2_clicks = int(p2_st.get("clicks", 0))
            p1_troops = int(p1_st.get("troops_deployed", 0))
            p2_troops = int(p2_st.get("troops_deployed", 0))

            winner_num = 1 if status == "p1_win" else 2
            sum_title = f"FIN DE MATCH — VICTOIRE J{winner_num} | Durée {mins:02d}:{secs:02d}"
            sum_p1 = f"J1 : {p1_clicks} clics | {p1_troops} troupes | Âge {p1_age_r} ({p1_age_n})"
            sum_p2 = f"J2 : {p2_clicks} clics | {p2_troops} troupes | Âge {p2_age_r} ({p2_age_n})"

            if not self._victory_stats_announced:
                self.chat_message_o = f"{sum_title} — {sum_p1} — {sum_p2}"
                self._victory_stats_announced = True
                ops += 1

            box_w = round(min(wb_w * 0.86, max(240.0, 760.0 * sx)), 1)
            box_h = round(max(72.0, min(wb_h * 0.30, 112.0 * sy)), 1)
            box_x = round(max(4.0, (wb_w - box_w) / 2.0), 1)
            box_y = round(max(top_offset + 8.0, min(wb_h - box_h - 4.0, wb_h * 0.18)), 1)
            txt_x = round(box_x + max(8.0, 20.0 * sx), 1)

            summary_items = [
                ("BG", "shape", box_x, box_y, box_w, box_h, "#141A26", "#FFD54F", {}),
                ("TITLE", "text", txt_x, round(box_y + box_h * 0.10, 1), 0.0, 0.0, "#FFD54F", sum_title, {"text": sum_title}),
                ("P1", "text", txt_x, round(box_y + box_h * 0.40, 1), 0.0, 0.0, "#42A5F5", sum_p1, {"text": sum_p1}),
                ("P2", "text", txt_x, round(box_y + box_h * 0.68, 1), 0.0, 0.0, "#EF5350", sum_p2, {"text": sum_p2}),
            ]
            for s_key, kind, s_x, s_y, sw, sh, col, extra, init_st in summary_items:
                tok = f"SUMMARY:{s_key}"
                if s_key not in self._summary_ids and s_key not in self._pending_summary:
                    self._pending_summary.add(s_key)
                    if kind == "shape":
                        self._add_shape(tok, "rectangle", s_x, s_y, sw, sh, col, str(extra), sw_2, init_st)
                    else:
                        self._add_text(tok, str(extra), s_x, s_y, col, init_st)
                    ops += 1
                elif s_key in self._summary_ids and kind == "text":
                    eid = self._summary_ids[s_key]
                    prev = self._last_rendered.setdefault(tok, {})
                    if prev.get("text") != str(extra):
                        igs.service_call("Whiteboard", "setStringProperty", (eid, "text", str(extra)), None)
                        prev["text"] = str(extra)
                        self._rpc_updates_sent += 1
                        ops += 1
        else:
            self._victory_stats_announced = False
            for s_key in list(self._summary_ids.keys()):
                eid = self._summary_ids.pop(s_key)
                self._last_rendered.pop(f"SUMMARY:{s_key}", None)
                igs.service_call("Whiteboard", "remove", (eid,), None)
                self._rpc_updates_sent += 1
                ops += 1
            for s_key in list(self._pending_summary):
                self._orphaned_summary_keys.add(s_key)
        return ops

    def _hybrid_frame_signature(
        self,
        wb_w: float,
        wb_h: float,
        status: str,
        elapsed_sec: int,
        paused: bool,
        p1: dict[str, Any],
        p2: dict[str, Any],
        alive_by_uid: dict[str, dict[str, Any]],
    ) -> tuple[Any, ...]:
        units_sig = tuple(
            (
                uid,
                round(float(u.get("x", 0.0)), 4),
                int(u.get("hp", 0)),
                str(u.get("state", "")),
                str(u.get("anim_state", "")),
                round(float(u.get("anim_frame", 0.0)), 1),
            )
            for uid, u in sorted(alive_by_uid.items())
        )
        attacks_sig = tuple(
            (
                str(a.get("id", "")),
                round(float(a.get("progress", 0.0)), 3),
            )
            for a in self._world_state.get("attacks", [])
            if isinstance(a, dict)
        )
        spells_sig = tuple(
            (
                str(sp.get("id", "")),
                int(sp.get("owner", 1)),
                round(float(sp.get("progress", 0.0)), 3),
            )
            for sp in self._world_state.get("active_spells", [])
            if isinstance(sp, dict)
        )
        p1_b = p1.get("buildings", {}) if isinstance(p1.get("buildings"), dict) else {}
        p2_b = p2.get("buildings", {}) if isinstance(p2.get("buildings"), dict) else {}
        return (
            int(wb_w),
            int(wb_h),
            self._world_seq,
            status,
            int(elapsed_sec),
            bool(paused),
            int(p1.get("hp", 0)),
            int(p1.get("age", 1)),
            tuple(p1.get("turret_slots") or p1.get("turrets") or []),
            tuple(sorted((str(k), int(v or 0)) for k, v in p1_b.items())),
            int(p2.get("hp", 0)),
            int(p2.get("age", 1)),
            tuple(p2.get("turret_slots") or p2.get("turrets") or []),
            tuple(sorted((str(k), int(v or 0)) for k, v in p2_b.items())),
            units_sig,
            attacks_sig,
            spells_sig,
        )

    @staticmethod
    def _compute_frame_rect(wb_w: float, wb_h: float) -> tuple[float, float, float, float]:
        """Occupe 100 % de la surface du Whiteboard sans bandes noires."""
        return (0.0, 0.0, float(wb_w), float(wb_h))

    def _render_hybrid_frame(
        self,
        wb_w: float,
        wb_h: float,
        sx: float,
        sy: float,
        scale: float,
        status: str,
        elapsed_sec: int,
        p1: dict[str, Any],
        p2: dict[str, Any],
        default_hp: int,
        gen_start: int,
    ) -> int:
        assert self._renderer is not None
        ops = 0
        bar_pad = round(max(6.0, 12.0 * sx), 1)
        sw_2 = round(max(1.0, 2.0 * scale), 1)
        hud_y = round(max(4.0, 5.0 * sy), 1)
        hud_h = round(max(42.0, 54.0 * sy), 1)
        summary_top = round(hud_y + hud_h + max(4.0, 6.0 * sy), 1)

        hud_card_w = round(max(130.0, min(wb_w * 0.28, 340.0 * sx)), 1)
        hud_center_w = round(max(120.0, min(wb_w * 0.34, 420.0 * sx)), 1)
        center_x = round((wb_w - hud_center_w) * 0.5, 1)
        banner_h = round(hud_h * 0.64, 1)
        radar_y = round(hud_y + banner_h + 2.0 * sy, 1)
        radar_h = round(max(10.0, hud_h - banner_h - 2.0 * sy), 1)

        # 1. Cartouches HUD haut + Mini-radar tactique natif Whiteboard
        ops += self._ensure_decor_shape(
            "HUD_P1_CARD", "rectangle", bar_pad, hud_y, hud_card_w, hud_h, "#0E1726", "#42A5F5", sw_2
        )
        ops += self._ensure_decor_shape(
            "HUD_P2_CARD", "rectangle", round(wb_w - bar_pad - hud_card_w, 1), hud_y, hud_card_w, hud_h, "#0E1726", "#EF5350", sw_2
        )
        ops += self._ensure_decor_shape(
            "HUD_BAR", "rectangle", center_x, hud_y, hud_center_w, banner_h, "#0E1726", "#FFD54F", sw_2
        )
        ops += self._ensure_decor_shape(
            "HUD_RADAR_BG", "rectangle", center_x, radar_y, hud_center_w, radar_h, "#0B111C", "#3B4D6B", round(max(1.0, 1.5 * scale), 1)
        )

        radar_base_w = round(max(6.0, 8.0 * sx), 1)
        radar_base_h = round(max(6.0, radar_h - 3.0 * sy), 1)
        radar_lane_x = round(center_x + radar_base_w + 8.0 * sx, 1)
        radar_lane_w = round(max(24.0, hud_center_w - 2.0 * (radar_base_w + 8.0 * sx)), 1)
        radar_mid_y = round(radar_y + radar_h * 0.55, 1)

        if "LANE" not in self._static_ids and "LANE" not in self._pending_static:
            self._pending_static.add("LANE")
            self._add_shape("LANE", "rectangle", radar_lane_x, radar_mid_y, radar_lane_w, round(max(2.0, 3.0 * sy), 1), "#4A5563", "transparent", 0.0, {})
            ops += 1

        p1_age = int(p1.get("age", 1))
        p2_age = int(p2.get("age", 1))
        bar_w = round(max(70.0, hud_card_w - 24.0 * sx), 1)
        bar_h = round(max(10.0, 15.0 * scale), 1)
        active_turrets: dict[str, tuple[str, float, float]] = {}

        for pkey, base_tok, hp_bg_tok, hp_fill_tok, hp_txt_tok, pid, bdata, bstroke, card_x, rbx in (
            ("p1", "BASE_P1", "HP_BG_P1", "HP_FILL_P1", "HP_TXT_P1", 1, p1, "#42A5F5", bar_pad, round(center_x + 4.0 * sx, 1)),
            ("p2", "BASE_P2", "HP_BG_P2", "HP_FILL_P2", "HP_TXT_P2", 2, p2, "#EF5350", round(wb_w - bar_pad - hud_card_w, 1), round(center_x + hud_center_w - 4.0 * sx - radar_base_w, 1)),
        ):
            age_lvl = int(bdata.get("age", 1))
            bfill = str(self._ages_by_level.get(age_lvl, {}).get("theme_color", "#8D6E63"))
            if base_tok not in self._static_ids and base_tok not in self._pending_static:
                self._pending_static.add(base_tok)
                self._add_shape(base_tok, "rectangle", rbx, round(radar_y + 3.0 * sy, 1), radar_base_w, radar_base_h, bfill, bstroke, round(max(1.0, 1.5 * scale), 1), {"fill": bfill})
                ops += 1
            elif base_tok in self._static_ids:
                prev = self._last_rendered.setdefault(base_tok, {})
                if prev.get("fill") != bfill:
                    igs.service_call("Whiteboard", "setStringProperty", (self._static_ids[base_tok], "fill", bfill), None)
                    prev["fill"] = bfill
                    self._rpc_updates_sent += 1
                    ops += 1

            badge_h = round(max(4.0, 6.0 * scale), 1)
            badge_w = round(min(bar_w, bar_w * (0.35 + 0.16 * age_lvl)), 1)
            badge_x = round(card_x + 12.0 * sx, 1)
            badge_y = round(hud_y + hud_h - badge_h - 3.0 * sy, 1)
            badge_tok = f"AGE_BADGE:{pkey}"
            if pkey not in self._age_badge_ids and pkey not in self._pending_age_badges:
                self._pending_age_badges.add(pkey)
                self._add_shape(badge_tok, "rectangle", badge_x, badge_y, badge_w, badge_h, bfill, "#FFD54F", round(max(1.0, 1.2 * scale), 1), {"fill": bfill, "width": badge_w})
                ops += 1
            elif pkey in self._age_badge_ids:
                eid = self._age_badge_ids[pkey]
                prev = self._last_rendered.setdefault(badge_tok, {})
                if prev.get("fill") != bfill:
                    igs.service_call("Whiteboard", "setStringProperty", (eid, "fill", bfill), None)
                    prev["fill"] = bfill
                    self._rpc_updates_sent += 1
                    ops += 1
                if prev.get("width") != badge_w:
                    igs.service_call("Whiteboard", "setDoubleProperty", (eid, "width", float(badge_w)), None)
                    prev["width"] = badge_w
                    self._rpc_updates_sent += 1
                    ops += 1

            raw_slots = bdata.get("turret_slots")
            slot_list = list(raw_slots) if isinstance(raw_slots, list) else list(bdata.get("turrets", []))
            for s_idx, t_id in enumerate(slot_list):
                if t_id:
                    tx = round(radar_lane_x + (s_idx * 8.0 * sx if pid == 1 else radar_lane_w - s_idx * 8.0 * sx - 5.0 * sx), 1)
                    active_turrets[f"{pkey}:{s_idx}"] = (str(t_id), tx, round(radar_y + 3.0 * sy, 1))

            bar_x = round(card_x + 12.0 * sx, 1)
            hp_txt_y = round(hud_y + 3.0 * sy, 1)
            bar_y = round(hud_y + 22.0 * sy, 1)
            if hp_bg_tok not in self._static_ids and hp_bg_tok not in self._pending_static:
                self._pending_static.add(hp_bg_tok)
                self._add_shape(hp_bg_tok, "rectangle", bar_x, bar_y, bar_w, bar_h, "#17202B", "#90A4AE", round(max(1.0, 1.5 * scale), 1), {})
                ops += 1

            hp_val = max(0, int(bdata.get("hp", 0)))
            max_hp = max(1, int(bdata.get("max_hp", default_hp)))
            ratio = max(0.0, min(1.0, hp_val / max_hp))
            cur_bar_w = round(max(1.0, (bar_w - 4.0) * ratio), 1)
            cur_bar_col = self._hp_bar_color(ratio)
            if hp_fill_tok not in self._static_ids and hp_fill_tok not in self._pending_static:
                self._pending_static.add(hp_fill_tok)
                self._add_shape(hp_fill_tok, "rectangle", bar_x + 2.0, bar_y + 2.0, cur_bar_w, max(4.0, bar_h - 4.0), cur_bar_col, "transparent", 0.0, {"width": cur_bar_w, "fill": cur_bar_col})
                ops += 1
            elif hp_fill_tok in self._static_ids:
                eid = self._static_ids[hp_fill_tok]
                prev = self._last_rendered.setdefault(hp_fill_tok, {})
                if prev.get("width") != cur_bar_w:
                    igs.service_call("Whiteboard", "setDoubleProperty", (eid, "width", float(cur_bar_w)), None)
                    prev["width"] = cur_bar_w
                    self._rpc_updates_sent += 1
                    ops += 1
                if prev.get("fill") != cur_bar_col:
                    igs.service_call("Whiteboard", "setStringProperty", (eid, "fill", cur_bar_col), None)
                    prev["fill"] = cur_bar_col
                    self._rpc_updates_sent += 1
                    ops += 1

            hp_label = f"J{pid}  {hp_val}/{max_hp}"
            if hp_txt_tok not in self._static_ids and hp_txt_tok not in self._pending_static:
                self._pending_static.add(hp_txt_tok)
                self._add_text(hp_txt_tok, hp_label, bar_x, hp_txt_y, bstroke, {"text": hp_label})
                ops += 1
            elif hp_txt_tok in self._static_ids:
                prev = self._last_rendered.setdefault(hp_txt_tok, {})
                if prev.get("text") != hp_label:
                    igs.service_call("Whiteboard", "setStringProperty", (self._static_ids[hp_txt_tok], "text", hp_label), None)
                    prev["text"] = hp_label
                    self._rpc_updates_sent += 1
                    ops += 1

        # Tourelles sur le mini-radar
        for t_key in list(self._turret_ids.keys()):
            if t_key not in active_turrets:
                eid = self._turret_ids.pop(t_key)
                self._last_rendered.pop(f"TURRET:{t_key}", None)
                igs.service_call("Whiteboard", "remove", (eid,), None)
                self._rpc_updates_sent += 1
                ops += 1
        for t_key in list(self._pending_turrets):
            if t_key not in active_turrets:
                self._orphaned_turret_keys.add(t_key)
        for t_key, (t_id, tx, ty) in active_turrets.items():
            shape_type, t_fill = TURRET_COLORS.get(t_id, ("rectangle", "#90A4AE"))
            t_stroke = "#42A5F5" if t_key.startswith("p1:") else "#EF5350"
            ops += self._sync_dynamic_shape(
                self._turret_ids, self._pending_turrets, "TURRET", t_key,
                shape_type, tx, ty, round(max(5.0, 7.0 * scale), 1), round(max(5.0, 7.0 * scale), 1),
                t_fill, t_stroke, 1.0, gen_start, wb_w=wb_w, wb_h=wb_h,
            )
            if self._scene_gen != gen_start:
                return ops

        # Sorts sur le mini-radar
        active_spells_map: dict[str, dict[str, Any]] = {
            f"{sp.get('owner', 1)}:{sp['id']}": sp
            for sp in self._world_state.get("active_spells", [])
            if isinstance(sp, dict) and sp.get("id")
        }
        for s_key in list(self._spell_ids.keys()):
            if s_key not in active_spells_map:
                eid = self._spell_ids.pop(s_key)
                self._last_rendered.pop(f"SPELL:{s_key}", None)
                igs.service_call("Whiteboard", "remove", (eid,), None)
                self._rpc_updates_sent += 1
                ops += 1
        for s_key in list(self._pending_spells):
            if s_key not in active_spells_map:
                self._orphaned_spell_keys.add(s_key)
        for s_key, sp in active_spells_map.items():
            sp_id = str(sp.get("id", ""))
            owner = int(sp.get("owner", 1))
            sp_col = SPELL_COLORS.get(sp_id, "#FFD54F")
            raw_xs = sp.get("target_xs", [])
            x_n = max(0.0, min(1.0, float(raw_xs[0]))) if isinstance(raw_xs, list) and raw_xs else 0.5
            sx_r = round(radar_lane_x + x_n * radar_lane_w - 8.0 * sx, 1)
            ops += self._sync_dynamic_shape(
                self._spell_ids, self._pending_spells, "SPELL", s_key,
                "rectangle", sx_r, round(radar_y + 2.0 * sy, 1), round(max(12.0, 16.0 * sx), 1), round(max(4.0, 6.0 * sy), 1),
                sp_col, "#42A5F5" if owner == 1 else "#EF5350", 1.0, gen_start, wb_w=wb_w, wb_h=wb_h,
            )
            if self._scene_gen != gen_start:
                return ops

        # Bannière statut dans HUD_BAR
        paused = bool(self._world_state.get("paused", False))
        banner_txt, banner_col = self._banner_for_status(status, elapsed_sec, paused=paused)
        if "BANNER" not in self._static_ids and "BANNER" not in self._pending_static:
            self._pending_static.add("BANNER")
            self._add_text("BANNER", banner_txt, round(center_x + 18.0 * sx, 1), round(hud_y + 4.0 * sy, 1), banner_col, {"text": banner_txt, "color": banner_col})
            ops += 1
        elif "BANNER" in self._static_ids:
            eid = self._static_ids["BANNER"]
            prev = self._last_rendered.setdefault("BANNER", {})
            if prev.get("text") != banner_txt:
                igs.service_call("Whiteboard", "setStringProperty", (eid, "text", banner_txt), None)
                prev["text"] = banner_txt
                self._rpc_updates_sent += 1
                ops += 1
            if prev.get("color") != banner_col:
                igs.service_call("Whiteboard", "setStringProperty", (eid, "color", banner_col), None)
                prev["color"] = banner_col
                self._rpc_updates_sent += 1
                ops += 1

        # Blips unités sur le mini-radar (moveTo + setDoubleProperty + setStringProperty)
        units = [u for u in self._world_state.get("units", []) if isinstance(u, dict) and "id" in u]
        alive_by_uid = {str(u["id"]): u for u in units}
        for uid in list(self._unit_hp_ids.keys()):
            if uid not in alive_by_uid:
                eid = self._unit_hp_ids.pop(uid)
                self._last_rendered.pop(f"UNIT_HP:{uid}", None)
                igs.service_call("Whiteboard", "remove", (eid,), None)
                self._rpc_updates_sent += 1
                ops += 1
        for uid in list(self._pending_unit_hp):
            if uid not in alive_by_uid:
                self._orphaned_unit_hp_uids.add(uid)
        for uid in list(self._unit_ids.keys()):
            if uid not in alive_by_uid:
                eid = self._unit_ids.pop(uid)
                self._last_rendered.pop(f"UNIT:{uid}", None)
                igs.service_call("Whiteboard", "remove", (eid,), None)
                self._rpc_updates_sent += 1
                ops += 1
        for uid in list(self._pending_units):
            if uid not in alive_by_uid:
                self._orphaned_unit_uids.add(uid)

        blip_sz = round(max(5.0, 7.0 * scale), 1)
        for uid, unit in alive_by_uid.items():
            x_norm = max(0.0, min(1.0, float(unit.get("x", 0.0))))
            owner = int(unit.get("owner", 1))
            u_state = str(unit.get("state", "moving"))
            bx_r = round((radar_lane_x + x_norm * radar_lane_w - blip_sz * 0.5) / 4.0) * 4.0
            by_r = round(radar_mid_y - blip_sz * 0.6, 1)
            b_fill = "#42A5F5" if owner == 1 else "#EF5350"
            b_stroke = "#FFD54F" if u_state == "attacking" else "#0F1520"
            ops += self._sync_dynamic_shape(
                self._unit_ids, self._pending_units, "UNIT", uid,
                "ellipse", bx_r, by_r, blip_sz, blip_sz,
                b_fill, b_stroke, 1.0, gen_start, wb_w=wb_w, wb_h=wb_h,
            )
            if self._scene_gen != gen_start:
                return ops
            u_hp = max(0, int(unit.get("hp", 1)))
            u_max = max(1, int(unit.get("max_hp", 1)))
            u_ratio = max(0.0, min(1.0, u_hp / u_max))
            hp_w = round(max(2.0, blip_sz * u_ratio), 1)
            hp_col = self._hp_bar_color(u_ratio)
            ops += self._sync_dynamic_shape(
                self._unit_hp_ids, self._pending_unit_hp, "UNIT_HP", uid,
                "rectangle", bx_r, round(by_r - 3.5, 1), hp_w, 2.0,
                hp_col, "transparent", 0.0, gen_start, wb_w=wb_w, wb_h=wb_h,
            )
            if self._scene_gen != gen_start:
                return ops

        # 2. Canvas principal WebP Triple-Buffer ordonné plein écran (y = 0..wb_h, 0 RPC au repos)
        sig = self._hybrid_frame_signature(
            wb_w, wb_h, status, elapsed_sec, paused, p1, p2, alive_by_uid
        )
        if sig != self._last_frame_sig and len(self._pending_frame_tokens) < MAX_INFLIGHT_FRAMES:
            b64_webp = self._renderer.render_webp_b64(
                self._world_state,
                self._world_seq,
                self._farm_order,
                self._units_cfg,
                ages_by_level=self._ages_by_level,
                target_w=wb_w,
                target_h=wb_h,
            )
            if b64_webp:
                self._frame_seq += 1
                tok = f"FRAME:{self._frame_seq}"
                self._pending_frame_tokens.append(tok)
                fx, fy, fw, fh = self._compute_frame_rect(wb_w, wb_h)
                try:
                    igs.service_call(
                        "Whiteboard",
                        "addImage",
                        (b64_webp, fx, fy, fw, fh),
                        tok,
                    )
                except Exception as exc:
                    if tok in self._pending_frame_tokens:
                        self._pending_frame_tokens.remove(tok)
                    self._hybrid_canvas = False
                    igs.warn(f"[CentralDisplay] WebP addImage indisponible, repli natif : {exc}")
                    return ops
                self._last_frame_sig = sig
                self._rpc_updates_sent += 1
                ops += 1

        # 3. Overlay de fin de partie par-dessus le canvas
        ops += self._sync_summary_overlay(
            wb_w, wb_h, sx, sy, sw_2, status, elapsed_sec, p1_age, p2_age, top_offset=summary_top
        )
        return ops
