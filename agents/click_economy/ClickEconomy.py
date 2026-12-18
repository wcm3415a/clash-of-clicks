#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  ClickEconomy.py
#  ClickEconomy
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


def _clean_number(value: float) -> int | float:
    rounded = round(value)
    if abs(value - rounded) < 1e-9:
        return int(rounded)
    return round(value, 2)


class ClickEconomy(metaclass=Singleton):
    """Source de vérité privée de l'économie d'un joueur (Or, Or/s, XP, solvabilité)."""

    def __init__(
        self,
        player_id: int = 1,
        config_path: Path | str | None = None,
        test_mode: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self._player_id: int = int(player_id)
        self._test_mode: bool = bool(test_mode)
        self._config_path: Path = (
            Path(config_path) if config_path is not None else _default_config_path()
        )
        self._config: dict[str, Any] = self._load_config(self._config_path)

        sim = self._config["simulation"]
        self._economy_tick_ms: int = int(sim["economy_tick_ms"])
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

        tu_cfg = self._config.get("troop_upgrades", {})
        self._troop_upgrade_age_req: int = int(tu_cfg.get("age_required", 5))
        self._troop_upgrade_max_level: int = int(tu_cfg.get("max_level", 5))
        self._troop_upgrade_cost_mult: float = float(tu_cfg.get("base_cost_multiplier", 6.0))
        self._troop_upgrade_min_cost: int = int(tu_cfg.get("min_base_cost", 400))
        self._troop_upgrade_growth: float = float(tu_cfg.get("cost_growth_factor", 1.65))

        self._ages_by_level: dict[int, dict[str, Any]] = {
            int(item["level"]): item for item in self._config.get("ages", [])
        }
        self._click_upgrades_cfg: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._config.get("click_upgrades", [])
        }
        self._buildings_cfg: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._config.get("farm_buildings", [])
        }
        self._units_cfg: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._config.get("units", [])
        }
        self._turrets_cfg: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._config.get("turrets", [])
        }
        self._spells_list: list[dict[str, Any]] = list(self._config.get("spells", []))
        self._spells_cfg: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._spells_list
        }

        self._resync_pending: bool = False
        self._init_state()

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _init_state(self) -> None:
        self._gold: float = 999_999_999.0 if self._test_mode else self._starting_gold
        self._gold_per_sec: float = 0.0
        self._gold_per_click: int = self._base_gold_per_click
        self._xp: int = 999_999 if self._test_mode else 0
        self._age: int = 1
        self._buildings: dict[str, int] = {
            item_id: 0 for item_id in self._buildings_cfg
        }
        self._click_upgrades: dict[str, int] = {
            item_id: 0 for item_id in self._click_upgrades_cfg
        }
        age1_slots = int(self._ages_by_level.get(1, {}).get("turret_slots", 1))
        self._turrets: list[str | None] = [None] * age1_slots
        self._spell_charge: float = 1.0 if self._test_mode else 0.0
        self._total_clicks: int = 0
        self._troops_deployed: int = 0
        self._active_unit_count: int = 0
        self._troop_levels: dict[str, int] = {item_id: 1 for item_id in self._units_cfg}
        self._last_error: str = ""
        self._resources_state_o: str = ""
        self._validated_action_o: str = ""
        self._paused: bool = False

    # --- Properties ---
    @property
    def economy_tick_ms(self) -> int:
        return self._economy_tick_ms

    @property
    def player_id(self) -> int:
        return self._player_id

    @property
    def test_mode(self) -> bool:
        return self._test_mode

    def _refill_test_resources(self) -> None:
        """Maintient l'or, l'XP et la charge de sort au maximum en mode test."""
        if not self._test_mode:
            return
        if self._gold < 999_999_999.0:
            self._gold = 999_999_999.0
        if self._xp < 999_999:
            self._xp = 999_999
        self._spell_charge = 1.0

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused

    @property
    def resources_state_o(self) -> str:
        return self._resources_state_o

    @resources_state_o.setter
    def resources_state_o(self, value: str) -> None:
        self._resources_state_o = value
        if self._resources_state_o is not None:
            igs.output_set_string("resources_state", self._resources_state_o)

    @property
    def validated_action_o(self) -> str:
        return self._validated_action_o

    @validated_action_o.setter
    def validated_action_o(self, value: str) -> None:
        self._validated_action_o = value
        if self._validated_action_o is not None:
            igs.output_set_string("validated_action", self._validated_action_o)

    # --- Cost & recalculation helpers ---
    def get_building_cost(self, item_id: str) -> int:
        with self._lock:
            item = self._buildings_cfg[item_id]
            level = self._buildings.get(item_id, 0)
            return int(
                round(float(item["base_cost"]) * (self._building_growth_factor**level))
            )

    def get_click_upgrade_cost(self, item_id: str) -> int:
        with self._lock:
            item = self._click_upgrades_cfg[item_id]
            level = self._click_upgrades.get(item_id, 0)
            return int(
                round(
                    float(item["base_cost"])
                    * (self._click_upgrade_growth_factor**level)
                )
            )

    def get_troop_upgrade_cost(self, unit_id: str) -> int:
        with self._lock:
            cfg = self._units_cfg[unit_id]
            level = max(1, int(self._troop_levels.get(unit_id, 1)))
            base_cost = max(
                self._troop_upgrade_min_cost,
                int(round(float(cfg["cost"]) * self._troop_upgrade_cost_mult)),
            )
            return int(round(base_cost * (self._troop_upgrade_growth ** (level - 1))))

    def _recalculate_income(self) -> None:
        click_bonus = sum(
            self._click_upgrades[item_id] * int(cfg["gold_per_click_bonus"])
            for item_id, cfg in self._click_upgrades_cfg.items()
        )
        self._gold_per_click = self._base_gold_per_click + click_bonus
        self._gold_per_sec = sum(
            self._buildings[item_id] * float(cfg["gold_per_sec"])
            for item_id, cfg in self._buildings_cfg.items()
        )

    def _get_active_spell_cfg(self) -> dict[str, Any] | None:
        unlocked = [
            cfg
            for cfg in self._spells_list
            if int(cfg.get("age_required", 1)) <= self._age
        ]
        if not unlocked:
            return None
        unlocked.sort(key=lambda cfg: int(cfg.get("age_required", 1)))
        return unlocked[-1]

    def get_state_dict(self) -> dict[str, Any]:
        with self._lock:
            active_spell = self._get_active_spell_cfg()
            return {
                "player_id": self._player_id,
                "gold": _clean_number(self._gold),
                "gold_per_sec": round(self._gold_per_sec, 2),
                "gold_per_click": self._gold_per_click,
                "xp": self._xp,
                "age": self._age,
                "buildings": dict(self._buildings),
                "click_upgrades": dict(self._click_upgrades),
                "troop_levels": dict(self._troop_levels),
                "active_units": self._active_unit_count,
                "max_units": self._max_units_per_player,
                "turrets": [t if t is not None else "" for t in self._turrets],
                "active_spell": str(active_spell["id"]) if active_spell else "",
                "spell_charge": round(self._spell_charge, 3),
                "total_clicks": self._total_clicks,
                "troops_deployed": self._troops_deployed,
                "last_error": self._last_error,
            }

    def publish_resources_state(self) -> str:
        with self._lock:
            self._refill_test_resources()
            payload = json.dumps(self.get_state_dict(), ensure_ascii=False)
            self.resources_state_o = payload
            return payload

    def _publish_validated_action(
        self,
        category: str,
        item_id: str,
        slot: int | None = None,
        level: int | None = None,
    ) -> str:
        payload_dict: dict[str, Any] = {
            "player_id": self._player_id,
            "category": category,
            "item_id": item_id,
        }
        if slot is not None:
            payload_dict["slot"] = slot
        if level is not None:
            payload_dict["level"] = int(level)
        if self._total_clicks > 0:
            payload_dict["clicks"] = self._total_clicks
        payload = json.dumps(payload_dict, ensure_ascii=False)
        self.validated_action_o = payload
        return payload

    def _reject(self, message: str) -> bool:
        self._last_error = message
        igs.warn(f"[P{self._player_id}] {message}")
        self.publish_resources_state()
        return False

    # --- Ingescape event & timer handlers ---
    def on_click_farm(self) -> None:
        with self._lock:
            self._total_clicks += 1
            self._gold += self._gold_per_click
            self._last_error = ""
            self.publish_resources_state()

    def schedule_resync(self) -> None:
        with self._lock:
            self._resync_pending = True

    def timer_timeout(self) -> None:
        with self._lock:
            changed = False
            if self._resync_pending:
                self._resync_pending = False
                changed = True
            if not self._paused:
                dt_sec = self._economy_tick_ms / 1000.0

                if self._gold_per_sec > 0.0:
                    self._gold += self._gold_per_sec * dt_sec
                    changed = True

                spell_cfg = self._get_active_spell_cfg()
                if spell_cfg is not None and self._spell_charge < 1.0:
                    cooldown = max(1.0, float(spell_cfg.get("cooldown_sec", 30.0)))
                    self._spell_charge = min(1.0, self._spell_charge + dt_sec / cooldown)
                    changed = True

            if changed:
                self.publish_resources_state()

    def on_action_request(self, payload_str: str) -> bool:
        with self._lock:
            if not isinstance(payload_str, str) or not payload_str.strip():
                return self._reject("Requête JSON vide")
            try:
                data = json.loads(payload_str)
            except (json.JSONDecodeError, TypeError):
                return self._reject("Requête JSON invalide")

            if not isinstance(data, dict):
                return self._reject("Requête JSON invalide")

            category = data.get("category", "")
            item_id = data.get("item_id", "")
            slot = data.get("slot")

            if category == "click_upgrade":
                return self._handle_click_upgrade(item_id)
            if category == "building":
                return self._handle_building(item_id)
            if category == "troop":
                return self._handle_troop(item_id)
            if category == "turret":
                return self._handle_turret(item_id, slot)
            if category == "age":
                return self._handle_age(item_id)
            if category == "spell":
                return self._handle_spell(item_id)
            if category == "troop_upgrade":
                return self._handle_troop_upgrade(item_id)

            return self._reject(f"Catégorie inconnue: {category}")

    def _handle_click_upgrade(self, item_id: str) -> bool:
        cfg = self._click_upgrades_cfg.get(item_id)
        if cfg is None:
            return self._reject(f"Amélioration de clic inconnue: {item_id}")

        age_req = int(cfg["age_required"])
        if self._age < age_req:
            return self._reject(f"{cfg['name']} requiert l'Âge {age_req}")

        cost = self.get_click_upgrade_cost(item_id)
        if self._gold < cost:
            return self._reject(
                f"Or insuffisant pour {cfg['name']} ({cost} Or requis)"
            )

        self._gold -= cost
        new_level = self._click_upgrades.get(item_id, 0) + 1
        self._click_upgrades[item_id] = new_level
        self._recalculate_income()
        self._last_error = ""
        self.publish_resources_state()
        self._publish_validated_action("click_upgrade", item_id, level=new_level)
        return True

    def _handle_building(self, item_id: str) -> bool:
        cfg = self._buildings_cfg.get(item_id)
        if cfg is None:
            return self._reject(f"Bâtiment inconnu: {item_id}")

        age_req = int(cfg["age_required"])
        if self._age < age_req:
            return self._reject(f"{cfg['name']} requiert l'Âge {age_req}")

        cost = self.get_building_cost(item_id)
        if self._gold < cost:
            return self._reject(
                f"Or insuffisant pour {cfg['name']} ({cost} Or requis)"
            )

        self._gold -= cost
        new_level = self._buildings.get(item_id, 0) + 1
        self._buildings[item_id] = new_level
        self._recalculate_income()
        self._last_error = ""
        self.publish_resources_state()
        self._publish_validated_action("building", item_id, level=new_level)
        return True

    def _handle_troop(self, item_id: str) -> bool:
        cfg = self._units_cfg.get(item_id)
        if cfg is None:
            return self._reject(f"Unité inconnue: {item_id}")

        age_req = int(cfg["age_required"])
        if self._age < age_req:
            return self._reject(f"{cfg['name']} requiert l'Âge {age_req}")

        if self._active_unit_count >= self._max_units_per_player:
            return self._reject(
                f"Armée pleine ({self._active_unit_count}/{self._max_units_per_player})"
            )

        cost = int(cfg["cost"])
        if self._gold < cost:
            return self._reject(
                f"Or insuffisant pour {cfg['name']} ({cost} Or requis)"
            )

        self._gold -= cost
        self._troops_deployed += 1
        self._active_unit_count += 1
        self._last_error = ""
        self.publish_resources_state()
        self._publish_validated_action("troop", item_id)
        return True

    def _handle_troop_upgrade(self, unit_id: str) -> bool:
        cfg = self._units_cfg.get(unit_id)
        if cfg is None:
            return self._reject(f"Unité inconnue: {unit_id}")

        if self._age < self._troop_upgrade_age_req:
            return self._reject(
                f"L'arbre des troupes requiert l'Âge {self._troop_upgrade_age_req}"
            )

        cur_lvl = max(1, int(self._troop_levels.get(unit_id, 1)))
        if cur_lvl >= self._troop_upgrade_max_level:
            return self._reject(
                f"{cfg['name']} déjà au niveau maximum ({self._troop_upgrade_max_level})"
            )

        cost = self.get_troop_upgrade_cost(unit_id)
        if self._gold < cost:
            return self._reject(
                f"Or insuffisant pour améliorer {cfg['name']} ({cost} Or requis)"
            )

        self._gold -= cost
        new_lvl = cur_lvl + 1
        self._troop_levels[unit_id] = new_lvl
        self._last_error = ""
        self.publish_resources_state()
        self._publish_validated_action("troop_upgrade", unit_id, level=new_lvl)
        return True

    def _handle_turret(self, item_id: str, slot: Any) -> bool:
        if item_id == "sell":
            if (
                not isinstance(slot, int)
                or isinstance(slot, bool)
                or slot < 0
                or slot >= len(self._turrets)
            ):
                return self._reject(f"Emplacement de tourelle invalide: {slot}")

            installed_id = self._turrets[slot]
            if not installed_id:
                return self._reject(f"Aucune tourelle à vendre sur le slot {slot + 1}")

            installed_cfg = self._turrets_cfg[installed_id]
            refund = int(
                round(int(installed_cfg["cost"]) * self._turret_sell_refund_ratio)
            )
            self._gold += refund
            self._turrets[slot] = None
            self._last_error = ""
            self.publish_resources_state()
            self._publish_validated_action("turret", "sell", slot=slot)
            return True

        cfg = self._turrets_cfg.get(item_id)
        if cfg is None:
            return self._reject(f"Tourelle inconnue: {item_id}")

        age_req = int(cfg["age_required"])
        if self._age < age_req:
            return self._reject(f"{cfg['name']} requiert l'Âge {age_req}")

        max_slots = len(self._turrets)
        if slot is None:
            resolved_slot = next(
                (idx for idx, val in enumerate(self._turrets) if val is None),
                None,
            )
            if resolved_slot is None:
                return self._reject("Aucun emplacement de tourelle libre")
        else:
            if (
                not isinstance(slot, int)
                or isinstance(slot, bool)
                or slot < 0
                or slot >= max_slots
            ):
                return self._reject(f"Emplacement de tourelle invalide: {slot}")
            resolved_slot = slot

        if self._turrets[resolved_slot] is not None:
            return self._reject(f"Emplacement {resolved_slot + 1} déjà occupé")

        cost = int(cfg["cost"])
        if self._gold < cost:
            return self._reject(
                f"Or insuffisant pour {cfg['name']} ({cost} Or requis)"
            )

        self._gold -= cost
        self._turrets[resolved_slot] = item_id
        self._last_error = ""
        self.publish_resources_state()
        self._publish_validated_action("turret", item_id, slot=resolved_slot)
        return True

    def _handle_age(self, item_id: str) -> bool:
        if self._test_mode and item_id:
            target_cfg: dict[str, Any] | None = None
            for lvl, cfg in self._ages_by_level.items():
                if item_id in (cfg["id"], str(lvl)):
                    target_cfg = cfg
                    break
            if target_cfg is None:
                return self._reject(f"Âge cible invalide: {item_id}")
            target_level = int(target_cfg["level"])
            self._age = target_level
            new_slots = int(target_cfg.get("turret_slots", len(self._turrets)))
            while len(self._turrets) < new_slots:
                self._turrets.append(None)
            self._last_error = ""
            self.publish_resources_state()
            self._publish_validated_action("age", target_cfg["id"])
            return True

        next_level = self._age + 1
        next_age_cfg = self._ages_by_level.get(next_level)
        if next_age_cfg is None:
            return self._reject("Âge maximum déjà atteint")

        if item_id and item_id not in (next_age_cfg["id"], str(next_level)):
            return self._reject(f"Âge cible invalide: {item_id}")

        gold_cost = int(next_age_cfg["upgrade_cost_gold"])
        xp_cost = int(next_age_cfg["upgrade_cost_xp"])
        if self._gold < gold_cost:
            return self._reject(
                f"Or insuffisant pour {next_age_cfg['name']} ({gold_cost} Or requis)"
            )
        if self._xp < xp_cost:
            return self._reject(
                f"XP insuffisant pour {next_age_cfg['name']} ({xp_cost} XP requis)"
            )

        self._gold -= gold_cost
        self._xp -= xp_cost
        self._age = next_level
        new_slots = int(next_age_cfg.get("turret_slots", len(self._turrets)))
        while len(self._turrets) < new_slots:
            self._turrets.append(None)
        self._last_error = ""
        self.publish_resources_state()
        self._publish_validated_action("age", next_age_cfg["id"])
        return True

    def _handle_spell(self, item_id: str) -> bool:
        resolved_id = item_id
        if not resolved_id:
            active_cfg = self._get_active_spell_cfg()
            if active_cfg is None:
                return self._reject("Aucun sort disponible")
            resolved_id = str(active_cfg["id"])

        cfg = self._spells_cfg.get(resolved_id)
        if cfg is None:
            return self._reject(f"Sort inconnu: {resolved_id}")

        age_req = int(cfg["age_required"])
        if self._age < age_req:
            return self._reject(f"{cfg['name']} requiert l'Âge {age_req}")

        if self._spell_charge < 1.0 - 1e-6:
            return self._reject(f"{cfg['name']} n'est pas encore chargé")

        self._spell_charge = 0.0
        self._last_error = ""
        self.publish_resources_state()
        self._publish_validated_action("spell", resolved_id)
        return True

    def on_kill_reward(self, payload_str: str) -> bool:
        with self._lock:
            if not isinstance(payload_str, str) or not payload_str.strip():
                return False
            try:
                data = json.loads(payload_str)
            except (json.JSONDecodeError, TypeError):
                igs.warn(f"[P{self._player_id}] kill_reward JSON invalide")
                return False

            if not isinstance(data, dict):
                return False

            gold_bonus = max(0.0, float(data.get("gold_bonus", 0)))
            xp_bonus = max(0, int(data.get("xp_bonus", 0)))
            refund_reason = str(data.get("refund_reason", ""))
            if refund_reason == "unit_cap_reached":
                self._gold += gold_bonus
                self._troops_deployed = max(0, self._troops_deployed - 1)
                self._active_unit_count = self._max_units_per_player
                self._last_error = (
                    f"Armée pleine ({self._max_units_per_player}/{self._max_units_per_player}) — or remboursé"
                )
                self.publish_resources_state()
                return True
            self._gold += gold_bonus
            self._xp += xp_bonus
            self.publish_resources_state()
            return True

    def on_world_state(self, payload_str: str) -> bool:
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        try:
            data = json.loads(payload_str)
        except (json.JSONDecodeError, TypeError):
            return False
        if not isinstance(data, dict):
            return False
        with self._lock:
            pkey = f"p{self._player_id}"
            bases = data.get("bases", {})
            own_base = bases.get(pkey, {}) if isinstance(bases, dict) else {}
            if isinstance(own_base, dict) and "unit_count" in own_base:
                new_count = max(0, int(own_base["unit_count"]))
            else:
                units = data.get("units", [])
                new_count = sum(
                    1
                    for u in units
                    if isinstance(u, dict) and int(u.get("owner", 0)) == self._player_id
                )
            new_max = int(
                (own_base.get("max_units") if isinstance(own_base, dict) else None)
                or data.get("max_units_per_player")
                or self._max_units_per_player
            )
            changed = (
                new_count != self._active_unit_count
                or new_max != self._max_units_per_player
            )
            self._active_unit_count = new_count
            self._max_units_per_player = max(1, new_max)
            if changed:
                self.publish_resources_state()
            return True

    def on_game_paused(self, paused: Any) -> None:
        with self._lock:
            self._paused = bool(paused)

    def on_reset_game(self) -> None:
        with self._lock:
            self._resync_pending = False
            self._init_state()
            self.publish_resources_state()
