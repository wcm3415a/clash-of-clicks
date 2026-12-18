#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  InputController.py
#  InputController
#  Clash of Clicks — Phase 1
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


class InputController(metaclass=Singleton):
    """Contrôleur du poste joueur P1/P2 (Clicker, Boutique, émission Ingescape)."""

    def __init__(
        self,
        player_id: int = 1,
        config_path: Path | str | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._player_id: int = int(player_id)
        self._config_path: Path = (
            Path(config_path) if config_path is not None else _default_config_path()
        )
        self._config: dict[str, Any] = self._load_config(self._config_path)

        sim = self._config["simulation"]
        self._building_growth_factor: float = float(sim["building_cost_growth_factor"])
        self._click_upgrade_growth_factor: float = float(
            sim["click_upgrade_cost_growth_factor"]
        )
        self._starting_gold: float = float(sim["starting_gold"])
        self._base_gold_per_click: int = int(sim["base_gold_per_click"])
        self._turret_sell_refund_ratio: float = float(
            sim.get("turret_sell_refund_ratio", 0.5)
        )
        self._max_units_per_player: int = int(sim.get("max_units_per_player", 25))
        self._troop_upgrades_cfg: dict[str, Any] = dict(
            self._config.get("troop_upgrades", {})
        )
        self._troop_upgrade_age_req: int = int(
            self._troop_upgrades_cfg.get("age_required", 5)
        )
        self._troop_upgrade_max_level: int = int(
            self._troop_upgrades_cfg.get("max_level", 5)
        )
        self._troop_hp_bonus_per_level: float = float(
            self._troop_upgrades_cfg.get("hp_bonus_per_level", 0.15)
        )
        self._troop_dmg_bonus_per_level: float = float(
            self._troop_upgrades_cfg.get("damage_bonus_per_level", 0.15)
        )
        self._troop_upgrade_cost_mult: float = float(
            self._troop_upgrades_cfg.get("base_cost_multiplier", 6.0)
        )
        self._troop_upgrade_min_cost: int = int(
            self._troop_upgrades_cfg.get("min_base_cost", 400)
        )
        self._troop_upgrade_growth: float = float(
            self._troop_upgrades_cfg.get("cost_growth_factor", 1.65)
        )

        self._ages_list: list[dict[str, Any]] = list(self._config.get("ages", []))
        self._ages_by_level: dict[int, dict[str, Any]] = {
            int(item["level"]): item for item in self._ages_list
        }
        self._click_upgrades_list: list[dict[str, Any]] = list(
            self._config.get("click_upgrades", [])
        )
        self._click_upgrades_by_id: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._click_upgrades_list
        }
        self._farm_buildings_list: list[dict[str, Any]] = list(
            self._config.get("farm_buildings", [])
        )
        self._farm_buildings_by_id: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._farm_buildings_list
        }
        self._units_list: list[dict[str, Any]] = list(self._config.get("units", []))
        self._units_by_id: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._units_list
        }
        self._turrets_list: list[dict[str, Any]] = list(self._config.get("turrets", []))
        self._turrets_by_id: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._turrets_list
        }
        self._spells_list: list[dict[str, Any]] = list(self._config.get("spells", []))
        self._spells_by_id: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._spells_list
        }

        self._request_seq: int = 0
        self._total_clicks: int = 0
        self._troops_deployed: int = 0
        self._reset_generation: int = 0
        self._last_match_status: str = "waiting"
        self._economy_connected: bool = False
        self._engine_connected: bool = False
        self._ai_connected: bool = False
        self._p1_connected: bool = False
        self._p2_connected: bool = False
        self._p1_peers: set[str] = set()
        self._p2_peers: set[str] = set()
        self._has_synced: bool = False
        self._is_paused: bool = False
        self._sent_chat_messages: list[str] = []

        self._resources_state: dict[str, Any] = {
            "player_id": self._player_id,
            "gold": int(self._starting_gold),
            "gold_per_sec": 0.0,
            "gold_per_click": self._base_gold_per_click,
            "xp": 0,
            "age": 1,
            "buildings": {item["id"]: 0 for item in self._farm_buildings_list},
            "click_upgrades": {item["id"]: 0 for item in self._click_upgrades_list},
            "troop_levels": {item["id"]: 1 for item in self._units_list},
            "active_units": 0,
            "max_units": self._max_units_per_player,
            "turrets": [""],
            "active_spell": str(self._spells_list[0]["id"]) if self._spells_list else "",
            "spell_charge": 0.0,
            "last_error": "",
        }
        self._world_state: dict[str, Any] = {}

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    # --- Read-only properties ---
    @property
    def player_id(self) -> int:
        return self._player_id

    @property
    def total_clicks(self) -> int:
        with self._lock:
            return self._total_clicks

    @property
    def troops_deployed(self) -> int:
        with self._lock:
            return self._troops_deployed

    @property
    def reset_generation(self) -> int:
        with self._lock:
            return self._reset_generation

    @property
    def economy_connected(self) -> bool:
        with self._lock:
            return self._economy_connected

    @property
    def engine_connected(self) -> bool:
        with self._lock:
            return self._engine_connected

    @property
    def ai_connected(self) -> bool:
        with self._lock:
            return self._ai_connected

    @property
    def p1_connected(self) -> bool:
        with self._lock:
            return self._p1_connected

    @property
    def p2_connected(self) -> bool:
        with self._lock:
            return self._p2_connected

    @property
    def host_connected(self) -> bool:
        with self._lock:
            return self._engine_connected

    @property
    def ai_profiles_config(self) -> dict[str, dict[str, Any]]:
        return dict(self._config.get("ai_profiles", {}))

    @property
    def has_synced(self) -> bool:
        with self._lock:
            return self._has_synced

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._is_paused

    @property
    def sent_chat_messages(self) -> list[str]:
        with self._lock:
            return list(self._sent_chat_messages)

    @property
    def click_upgrades_config(self) -> list[dict[str, Any]]:
        return list(self._click_upgrades_list)

    @property
    def farm_buildings_config(self) -> list[dict[str, Any]]:
        return list(self._farm_buildings_list)

    @property
    def units_config(self) -> list[dict[str, Any]]:
        return list(self._units_list)

    @property
    def age1_units_config(self) -> list[dict[str, Any]]:
        return [u for u in self._units_list if int(u.get("age_required", 1)) == 1]

    @property
    def ages_config(self) -> list[dict[str, Any]]:
        return list(self._ages_list)

    @property
    def turrets_config(self) -> list[dict[str, Any]]:
        return list(self._turrets_list)

    @property
    def spells_config(self) -> list[dict[str, Any]]:
        return list(self._spells_list)

    @property
    def troop_upgrades_config(self) -> dict[str, Any]:
        return dict(self._troop_upgrades_cfg)

    def get_army_status(self) -> tuple[int, int]:
        with self._lock:
            pkey = f"p{self._player_id}"
            bases = self._world_state.get("bases", {})
            if isinstance(bases, dict) and isinstance(bases.get(pkey), dict):
                bdata = bases[pkey]
                if "unit_count" in bdata:
                    cnt = int(bdata.get("unit_count", 0))
                    max_u = int(bdata.get("max_units", self._max_units_per_player))
                    return max(0, cnt), max(1, max_u)
            cnt = int(self._resources_state.get("active_units", 0))
            max_u = int(self._resources_state.get("max_units", self._max_units_per_player))
            return max(0, cnt), max(1, max_u)

    def get_troop_level(self, unit_id: str) -> int:
        with self._lock:
            lvls = self._resources_state.get("troop_levels", {})
            if isinstance(lvls, dict) and unit_id in lvls:
                return max(1, int(lvls[unit_id]))
            pkey = f"p{self._player_id}"
            bases = self._world_state.get("bases", {})
            if isinstance(bases, dict) and isinstance(bases.get(pkey), dict):
                ws_lvls = bases[pkey].get("troop_levels", {})
                if isinstance(ws_lvls, dict) and unit_id in ws_lvls:
                    return max(1, int(ws_lvls[unit_id]))
            return 1

    def get_troop_upgrade_cost(self, unit_id: str) -> int:
        cfg = self._units_by_id[unit_id]
        level = self.get_troop_level(unit_id)
        base_cost = max(
            self._troop_upgrade_min_cost,
            int(round(float(cfg["cost"]) * self._troop_upgrade_cost_mult)),
        )
        return int(round(base_cost * (self._troop_upgrade_growth ** (level - 1))))

    def get_troop_effective_stats(self, unit_id: str) -> tuple[int, int, int]:
        cfg = self._units_by_id[unit_id]
        level = self.get_troop_level(unit_id)
        hp_mult = 1.0 + (level - 1) * self._troop_hp_bonus_per_level
        dmg_mult = 1.0 + (level - 1) * self._troop_dmg_bonus_per_level
        eff_hp = int(round(float(cfg["hp"]) * hp_mult))
        eff_dmg = int(round(float(cfg["damage"]) * dmg_mult))
        return eff_hp, eff_dmg, level

    def get_unit_config(self, unit_id: str) -> dict[str, Any] | None:
        return self._units_by_id.get(unit_id)

    def get_units_for_age(self, age_level: int) -> list[dict[str, Any]]:
        return [
            u for u in self._units_list if int(u.get("age_required", 1)) == int(age_level)
        ]

    def get_turret_config(self, turret_id: str) -> dict[str, Any] | None:
        return self._turrets_by_id.get(turret_id)

    def get_turret_sell_refund(self, turret_id: str) -> int:
        cfg = self._turrets_by_id.get(turret_id)
        if cfg is None:
            return 0
        return int(round(int(cfg["cost"]) * self._turret_sell_refund_ratio))

    def get_spell_config(self, spell_id: str) -> dict[str, Any] | None:
        return self._spells_by_id.get(spell_id)

    def get_active_spell(self, age_level: int | None = None) -> dict[str, Any] | None:
        if age_level is None:
            with self._lock:
                age_level = int(self._resources_state.get("age", 1))
        unlocked = [
            s for s in self._spells_list if int(s.get("age_required", 1)) <= int(age_level)
        ]
        if not unlocked:
            return None
        unlocked.sort(key=lambda s: int(s.get("age_required", 1)))
        return unlocked[-1]

    def get_next_age_config(self, age_level: int | None = None) -> dict[str, Any] | None:
        if age_level is None:
            with self._lock:
                age_level = int(self._resources_state.get("age", 1))
        return self._ages_by_level.get(int(age_level) + 1)

    # --- Output emitters ---
    def emit_click_farm(self) -> None:
        with self._lock:
            self._total_clicks += 1
        igs.output_set_impulsion("click_farm")

    def emit_action_request(
        self, category: str, item_id: str, slot: int | None = None
    ) -> dict[str, Any]:
        with self._lock:
            self._request_seq += 1
            payload: dict[str, Any] = {
                "request_id": f"req-{self._request_seq:04d}",
                "category": category,
                "item_id": item_id,
            }
            if slot is not None:
                payload["slot"] = slot
            encoded = json.dumps(payload, ensure_ascii=False)
        igs.output_set_string("action_request", encoded)
        return payload

    def emit_reset_game(self) -> None:
        with self._lock:
            self._total_clicks = 0
            self._troops_deployed = 0
            self._reset_generation += 1
            self._last_match_status = "waiting"
        igs.output_set_impulsion("reset_game")

    def emit_game_paused(self, paused: bool) -> None:
        val = bool(paused)
        with self._lock:
            self._is_paused = val
        igs.output_set_bool("game_paused", val)

    def emit_buy_turret(
        self, turret_id: str, slot: int | None = None
    ) -> dict[str, Any]:
        return self.emit_action_request("turret", turret_id, slot=slot)

    def emit_sell_turret(self, slot: int) -> dict[str, Any]:
        return self.emit_action_request("turret", "sell", slot=int(slot))

    def emit_upgrade_age(self) -> dict[str, Any] | None:
        next_age = self.get_next_age_config()
        if next_age is None:
            return None
        return self.emit_action_request("age", str(next_age["id"]))

    def emit_cast_spell(self, spell_id: str | None = None) -> dict[str, Any] | None:
        resolved = spell_id
        if not resolved:
            cfg = self.get_active_spell()
            if cfg is None:
                return None
            resolved = str(cfg["id"])
        return self.emit_action_request("spell", resolved)

    def emit_upgrade_troop(self, unit_id: str) -> dict[str, Any]:
        return self.emit_action_request("troop_upgrade", unit_id)

    def emit_chat_message(self, message: str) -> dict[str, Any] | None:
        clean = " ".join(str(message).strip().split())[:120]
        if not clean:
            return None
        with self._lock:
            payload = {"player_id": self._player_id, "message": clean}
            self._sent_chat_messages.append(clean)
            encoded = json.dumps(payload, ensure_ascii=False)
        igs.output_set_string("player_chat", encoded)
        return payload

    # --- Input & event handlers ---
    def on_resources_state(self, payload_str: str) -> bool:
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        try:
            data = json.loads(payload_str)
        except (json.JSONDecodeError, TypeError):
            igs.warn(f"[P{self._player_id}] resources_state JSON invalide")
            return False

        if not isinstance(data, dict):
            return False

        with self._lock:
            self._resources_state = data
            self._has_synced = True
            self._economy_connected = True
            if "total_clicks" in data:
                try:
                    self._total_clicks = int(data["total_clicks"])
                except (TypeError, ValueError):
                    pass
            if "troops_deployed" in data:
                try:
                    self._troops_deployed = int(data["troops_deployed"])
                except (TypeError, ValueError):
                    pass
        return True

    def on_world_state(self, payload_str: str) -> bool:
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        try:
            data = json.loads(payload_str)
        except (json.JSONDecodeError, TypeError):
            igs.warn(f"[P{self._player_id}] world_state JSON invalide")
            return False

        if not isinstance(data, dict):
            return False

        with self._lock:
            self._world_state = data
            self._engine_connected = True
            new_status = str(data.get("match_status", "waiting"))
            if (
                self._last_match_status in ("running", "p1_win", "p2_win")
                and new_status == "waiting"
            ):
                self._reset_generation += 1
            self._last_match_status = new_status
        return True

    def on_agent_event(self, event: int, name: str) -> None:
        expected_economy = f"ClickEconomyAgent_P{self._player_id}"
        should_sync_pause = False
        if name == expected_economy:
            with self._lock:
                if event == igs.AGENT_KNOWS_US:
                    self._economy_connected = True
                    should_sync_pause = self._is_paused
                elif event == igs.AGENT_EXITED:
                    self._economy_connected = False
        elif name == "GameEngineAgent":
            with self._lock:
                if event == igs.AGENT_KNOWS_US:
                    self._engine_connected = True
                    should_sync_pause = self._is_paused
                elif event == igs.AGENT_EXITED:
                    self._engine_connected = False
        elif name == "EnemyAIAgent":
            with self._lock:
                if event == igs.AGENT_KNOWS_US:
                    self._ai_connected = True
                    should_sync_pause = self._is_paused
                elif event == igs.AGENT_EXITED:
                    self._ai_connected = False

        if name in ("ClickEconomyAgent_P1", "InputControllerAgent_P1"):
            with self._lock:
                if event == igs.AGENT_KNOWS_US:
                    self._p1_peers.add(name)
                elif event == igs.AGENT_EXITED:
                    self._p1_peers.discard(name)
                self._p1_connected = bool(self._p1_peers)
        elif name in ("ClickEconomyAgent_P2", "InputControllerAgent_P2"):
            with self._lock:
                if event == igs.AGENT_KNOWS_US:
                    self._p2_peers.add(name)
                elif event == igs.AGENT_EXITED:
                    self._p2_peers.discard(name)
                self._p2_connected = bool(self._p2_peers)
        if should_sync_pause:
            igs.output_set_bool("game_paused", True)

    def timer_timeout(self) -> None:
        # Heartbeat interne léger pour maintenance future
        pass

    # --- Thread-safe UI helpers ---
    def get_resources_state(self) -> dict[str, Any]:
        with self._lock:
            copy = dict(self._resources_state)
            copy["buildings"] = dict(self._resources_state.get("buildings", {}))
            copy["click_upgrades"] = dict(
                self._resources_state.get("click_upgrades", {})
            )
            copy["troop_levels"] = dict(
                self._resources_state.get("troop_levels", {})
            )
            copy.setdefault("active_units", 0)
            copy.setdefault("max_units", self._max_units_per_player)
            copy["turrets"] = list(self._resources_state.get("turrets", [""]))
            return copy

    def get_world_state(self) -> dict[str, Any]:
        with self._lock:
            ws = dict(self._world_state)
            if "bases" in self._world_state and isinstance(
                self._world_state["bases"], dict
            ):
                ws["bases"] = {
                    k: dict(v) if isinstance(v, dict) else v
                    for k, v in self._world_state["bases"].items()
                }
            if "units" in self._world_state and isinstance(
                self._world_state["units"], list
            ):
                ws["units"] = [
                    dict(u) if isinstance(u, dict) else u
                    for u in self._world_state["units"]
                ]
            return ws

    def get_item_level(self, category: str, item_id: str) -> int:
        with self._lock:
            if category == "click_upgrade":
                return int(
                    self._resources_state.get("click_upgrades", {}).get(item_id, 0)
                )
            if category == "building":
                return int(self._resources_state.get("buildings", {}).get(item_id, 0))
            if category == "troop_upgrade":
                return self.get_troop_level(item_id)
            return 0

    def get_item_cost(self, category: str, item_id: str) -> int:
        with self._lock:
            level = self.get_item_level(category, item_id)
            if category == "click_upgrade":
                cfg = self._click_upgrades_by_id[item_id]
                return int(
                    round(
                        float(cfg["base_cost"])
                        * (self._click_upgrade_growth_factor**level)
                    )
                )
            if category == "building":
                cfg = self._farm_buildings_by_id[item_id]
                return int(
                    round(
                        float(cfg["base_cost"])
                        * (self._building_growth_factor**level)
                    )
                )
            if category == "troop":
                cfg = self._units_by_id[item_id]
                return int(cfg["cost"])
            if category == "troop_upgrade":
                return self.get_troop_upgrade_cost(item_id)
            if category == "turret":
                cfg = self._turrets_by_id[item_id]
                return int(cfg["cost"])
            if category == "age":
                next_age = self.get_next_age_config()
                if next_age is not None:
                    return int(next_age["upgrade_cost_gold"])
                return 0
            raise KeyError(f"Unknown category: {category}")

    def get_age_name(self, age_level: int) -> str:
        cfg = self._ages_by_level.get(int(age_level))
        if cfg is None:
            return f"Âge {age_level}"
        return str(cfg["name"])

    def get_match_summary(self) -> dict[str, Any]:
        with self._lock:
            status = str(self._world_state.get("match_status", "waiting"))
            is_finished = status in ("p1_win", "p2_win")
            winner = 1 if status == "p1_win" else (2 if status == "p2_win" else 0)
            stats = self._world_state.get("match_stats", {})
            if not isinstance(stats, dict):
                stats = {}
            elapsed_sec = int(
                stats.get("elapsed_sec", self._world_state.get("elapsed_sec", 0))
            )
            p1_st = stats.get("p1", {}) if isinstance(stats.get("p1"), dict) else {}
            p2_st = stats.get("p2", {}) if isinstance(stats.get("p2"), dict) else {}
            bases = self._world_state.get("bases", {})
            if not isinstance(bases, dict):
                bases = {}
            pkey = f"p{self._player_id}"
            own_st = p1_st if self._player_id == 1 else p2_st
            own_base = bases.get(pkey, {}) if isinstance(bases.get(pkey), dict) else {}
            age_reached = int(
                own_st.get(
                    "age_reached",
                    own_base.get("age", self._resources_state.get("age", 1)),
                )
            )
            clicks = max(self._total_clicks, int(own_st.get("clicks", 0)))
            troops = max(self._troops_deployed, int(own_st.get("troops_deployed", 0)))
            return {
                "match_status": status,
                "is_finished": is_finished,
                "winner": winner,
                "is_victory": is_finished and winner == self._player_id,
                "elapsed_sec": elapsed_sec,
                "total_clicks": clicks,
                "troops_deployed": troops,
                "age_reached": age_reached,
                "age_name": self.get_age_name(age_reached),
                "p1_stats": dict(p1_st),
                "p2_stats": dict(p2_st),
            }
