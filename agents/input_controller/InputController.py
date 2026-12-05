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

        self._request_seq: int = 0
        self._total_clicks: int = 0
        self._economy_connected: bool = False
        self._engine_connected: bool = False
        self._has_synced: bool = False

        self._resources_state: dict[str, Any] = {
            "player_id": self._player_id,
            "gold": int(self._starting_gold),
            "gold_per_sec": 0.0,
            "gold_per_click": self._base_gold_per_click,
            "xp": 0,
            "age": 1,
            "buildings": {item["id"]: 0 for item in self._farm_buildings_list},
            "click_upgrades": {item["id"]: 0 for item in self._click_upgrades_list},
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
    def economy_connected(self) -> bool:
        with self._lock:
            return self._economy_connected

    @property
    def engine_connected(self) -> bool:
        with self._lock:
            return self._engine_connected

    @property
    def has_synced(self) -> bool:
        with self._lock:
            return self._has_synced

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

    def get_unit_config(self, unit_id: str) -> dict[str, Any] | None:
        return self._units_by_id.get(unit_id)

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
        igs.output_set_impulsion("reset_game")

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
        return True

    def on_agent_event(self, event: int, name: str) -> None:
        expected_economy = f"ClickEconomyAgent_P{self._player_id}"
        if name == expected_economy:
            with self._lock:
                if event == igs.AGENT_KNOWS_US:
                    self._economy_connected = True
                elif event == igs.AGENT_EXITED:
                    self._economy_connected = False
        elif name == "GameEngineAgent":
            with self._lock:
                if event == igs.AGENT_KNOWS_US:
                    self._engine_connected = True
                elif event == igs.AGENT_EXITED:
                    self._engine_connected = False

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
            raise KeyError(f"Unknown category: {category}")

    def get_age_name(self, age_level: int) -> str:
        cfg = self._ages_by_level.get(int(age_level))
        if cfg is None:
            return f"Âge {age_level}"
        return str(cfg["name"])
