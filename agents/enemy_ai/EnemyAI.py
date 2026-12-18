#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  EnemyAI.py
#  EnemyAI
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


def _clean_number(value: float) -> int | float:
    rounded = round(value)
    if abs(value - rounded) < 1e-9:
        return int(rounded)
    return round(value, 2)


class EnemyAI(metaclass=Singleton):
    """Agent IA autonome remplaçant le binôme _P2 (profils easy, medium, hard)."""

    def __init__(
        self,
        difficulty: str = "medium",
        config_path: Path | str | None = None,
        mirror_mode: bool = False,
    ) -> None:
        self._lock = threading.RLock()
        self._player_id: int = 2
        self._mirror_mode: bool = bool(mirror_mode)
        self._config_path: Path = (
            Path(config_path) if config_path is not None else _default_config_path()
        )
        self._config: dict[str, Any] = self._load_config(self._config_path)

        profiles = self._config.get("ai_profiles", {})
        if difficulty not in profiles:
            raise ValueError(
                f"Profil IA inconnu '{difficulty}'. Profils valides : {list(profiles.keys())}"
            )
        self._difficulty: str = difficulty
        profile = profiles[difficulty]
        self._clicks_per_sec: float = float(profile["clicks_per_sec"])
        self._decision_interval_sec: float = float(profile["decision_interval_sec"])
        self._economy_weight: float = float(profile["economy_weight"])
        self._military_weight: float = float(profile["military_weight"])
        self._heavy_unit_cooldown_sec: float = float(
            profile.get("heavy_unit_cooldown_sec", 14.0)
        )
        self._heavy_unit_min_elapsed_sec: float = float(
            profile.get("heavy_unit_min_elapsed_sec", 15.0)
        )
        self._max_simultaneous_heavy: int = int(
            profile.get("max_simultaneous_heavy", 1)
        )

        sim = self._config["simulation"]
        self._ai_tick_ms: int = 500
        self._building_growth_factor: float = float(sim["building_cost_growth_factor"])
        self._click_upgrade_growth_factor: float = float(
            sim["click_upgrade_cost_growth_factor"]
        )
        self._starting_gold: float = float(sim["starting_gold"])
        self._base_gold_per_click: int = int(sim["base_gold_per_click"])
        self._max_units_per_player: int = int(sim["max_units_per_player"])

        self._ages_by_level: dict[int, dict[str, Any]] = {
            int(item["level"]): item for item in self._config.get("ages", [])
        }
        self._click_upgrades_list: list[dict[str, Any]] = list(
            self._config.get("click_upgrades", [])
        )
        self._click_upgrades_cfg: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._click_upgrades_list
        }
        self._buildings_list: list[dict[str, Any]] = list(
            self._config.get("farm_buildings", [])
        )
        self._buildings_cfg: dict[str, dict[str, Any]] = {
            item["id"]: item for item in self._buildings_list
        }
        self._units_list: list[dict[str, Any]] = list(self._config.get("units", []))
        units_by_age: dict[int, list[dict[str, Any]]] = {}
        for unit_cfg in self._units_list:
            units_by_age.setdefault(int(unit_cfg.get("age_required", 1)), []).append(
                unit_cfg
            )
        self._heavy_unit_ids: set[str] = {
            str(max(age_units, key=lambda u: int(u["cost"]))["id"])
            for age_units in units_by_age.values()
            if len(age_units) >= 2
        }
        self._turrets_list: list[dict[str, Any]] = list(self._config.get("turrets", []))
        self._spells_list: list[dict[str, Any]] = list(self._config.get("spells", []))

        self._validated_action_o: str = ""
        self._resources_state_o: str = ""
        self._paused: bool = False
        self._init_state()

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _init_state(self) -> None:
        self._gold: float = self._starting_gold
        self._gold_per_sec: float = 0.0
        self._gold_per_click: int = self._base_gold_per_click
        self._xp: int = 0
        self._age: int = 1
        self._buildings: dict[str, int] = {
            item["id"]: 0 for item in self._buildings_list
        }
        self._click_upgrades: dict[str, int] = {
            item["id"]: 0 for item in self._click_upgrades_list
        }
        age1_slots = int(self._ages_by_level.get(1, {}).get("turret_slots", 1))
        self._turrets: list[str | None] = [None] * age1_slots
        self._spell_charge: float = 0.0
        self._world_state: dict[str, Any] = {}
        self._decision_accum_sec: float = 0.0
        self._econ_priority_score: float = self._economy_weight
        self._actions_emitted: int = 0
        self._total_clicks: float = 0.0
        self._troops_deployed: int = 0
        self._elapsed_sec: float = 0.0
        self._heavy_unit_cooldowns: dict[str, float] = {}

    # --- Properties ---
    @property
    def player_id(self) -> int:
        return self._player_id

    @property
    def difficulty(self) -> str:
        return self._difficulty

    @property
    def mirror_mode(self) -> bool:
        return self._mirror_mode

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused

    @property
    def ai_tick_ms(self) -> int:
        return self._ai_tick_ms

    @property
    def clicks_per_sec(self) -> float:
        return self._clicks_per_sec

    @property
    def decision_interval_sec(self) -> float:
        return self._decision_interval_sec

    @property
    def economy_weight(self) -> float:
        return self._economy_weight

    @property
    def military_weight(self) -> float:
        return self._military_weight

    @property
    def actions_emitted(self) -> int:
        with self._lock:
            return self._actions_emitted

    @property
    def validated_action_o(self) -> str:
        return self._validated_action_o

    @validated_action_o.setter
    def validated_action_o(self, value: str) -> None:
        self._validated_action_o = value
        if self._validated_action_o is not None:
            igs.output_set_string("validated_action", self._validated_action_o)

    @property
    def resources_state_o(self) -> str:
        return self._resources_state_o

    @resources_state_o.setter
    def resources_state_o(self, value: str) -> None:
        self._resources_state_o = value
        if self._resources_state_o is not None:
            igs.output_set_string("resources_state", self._resources_state_o)

    # --- Economy helpers ---
    def _get_building_cost(self, item_id: str) -> int:
        cfg = self._buildings_cfg[item_id]
        level = self._buildings.get(item_id, 0)
        return int(round(float(cfg["base_cost"]) * (self._building_growth_factor**level)))

    def _get_click_upgrade_cost(self, item_id: str) -> int:
        cfg = self._click_upgrades_cfg[item_id]
        level = self._click_upgrades.get(item_id, 0)
        return int(
            round(float(cfg["base_cost"]) * (self._click_upgrade_growth_factor**level))
        )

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
            s for s in self._spells_list if int(s.get("age_required", 1)) <= self._age
        ]
        if not unlocked:
            return None
        unlocked.sort(key=lambda s: int(s.get("age_required", 1)))
        return unlocked[-1]

    def get_state_dict(self) -> dict[str, Any]:
        with self._lock:
            active_spell = self._get_active_spell_cfg()
            return {
                "player_id": self._player_id,
                "difficulty": self._difficulty,
                "gold": _clean_number(self._gold),
                "gold_per_sec": round(self._gold_per_sec, 2),
                "gold_per_click": self._gold_per_click,
                "xp": self._xp,
                "age": self._age,
                "buildings": dict(self._buildings),
                "click_upgrades": dict(self._click_upgrades),
                "turrets": [t if t is not None else "" for t in self._turrets],
                "active_spell": str(active_spell["id"]) if active_spell else "",
                "spell_charge": round(self._spell_charge, 3),
                "total_clicks": int(self._total_clicks),
                "troops_deployed": self._troops_deployed,
                "last_error": "",
            }

    def publish_resources_state(self) -> str:
        with self._lock:
            payload = json.dumps(self.get_state_dict(), ensure_ascii=False)
            self.resources_state_o = payload
            return payload

    def _emit_validated_action(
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
        clicks_int = int(self._total_clicks)
        if clicks_int > 0:
            payload_dict["clicks"] = clicks_int
        payload = json.dumps(payload_dict, ensure_ascii=False)
        self._actions_emitted += 1
        self.publish_resources_state()
        self.validated_action_o = payload
        return payload

    # --- Ingescape inputs ---
    def on_world_state(self, payload_str: str) -> bool:
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        try:
            data = json.loads(payload_str)
        except (json.JSONDecodeError, TypeError):
            igs.warn("[EnemyAI] world_state JSON invalide")
            return False
        if not isinstance(data, dict):
            return False
        with self._lock:
            self._world_state = data
            if str(data.get("match_status", "waiting")) == "running":
                bases = data.get("bases")
                if isinstance(bases, dict) and isinstance(bases.get("p2"), dict):
                    p2_base = bases["p2"]
                    remote_age = int(p2_base.get("age", 1))
                    if remote_age > self._age:
                        self._age = remote_age
                        age_cfg = self._ages_by_level.get(self._age, {})
                        req_slots = int(age_cfg.get("turret_slots", len(self._turrets)))
                        while len(self._turrets) < req_slots:
                            self._turrets.append(None)
                    remote_slots = p2_base.get("turret_slots")
                    if isinstance(remote_slots, list) and len(remote_slots) >= len(self._turrets):
                        self._turrets = [str(t) if t else None for t in remote_slots]
        return True

    def on_kill_reward(self, payload_str: str) -> bool:
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        try:
            data = json.loads(payload_str)
        except (json.JSONDecodeError, TypeError):
            igs.warn("[EnemyAI] kill_reward JSON invalide")
            return False
        if not isinstance(data, dict):
            return False
        with self._lock:
            self._gold += max(0.0, float(data.get("gold_bonus", 0)))
            self._xp += max(0, int(data.get("xp_bonus", 0)))
            self.publish_resources_state()
        return True

    def on_game_paused(self, paused: Any) -> None:
        with self._lock:
            self._paused = bool(paused)

    def on_reset_game(self) -> None:
        with self._lock:
            self._init_state()
            self.publish_resources_state()

    def on_mirror_action(self, payload_str: str) -> bool:
        """Rejoue à l'identique chaque action validée du Joueur 1 pour le bot (mode test)."""
        if not self._mirror_mode:
            return False
        if not isinstance(payload_str, str) or not payload_str.strip():
            return False
        try:
            data = json.loads(payload_str)
        except (json.JSONDecodeError, TypeError):
            igs.warn("[EnemyAI] mirror_action JSON invalide")
            return False
        if not isinstance(data, dict):
            return False

        category = str(data.get("category", ""))
        item_id = str(data.get("item_id", ""))
        if not category:
            return False

        raw_slot = data.get("slot")
        slot = int(raw_slot) if isinstance(raw_slot, int) and not isinstance(raw_slot, bool) else None
        raw_level = data.get("level")
        level = int(raw_level) if isinstance(raw_level, int) and not isinstance(raw_level, bool) else None

        with self._lock:
            if category == "age":
                for lvl, cfg in self._ages_by_level.items():
                    if item_id in (cfg["id"], str(lvl)):
                        self._age = int(lvl)
                        req_slots = int(cfg.get("turret_slots", len(self._turrets)))
                        while len(self._turrets) < req_slots:
                            self._turrets.append(None)
                        break
            elif category == "building" and item_id in self._buildings:
                self._buildings[item_id] = level if level is not None else (self._buildings[item_id] + 1)
                self._recalculate_income()
            elif category == "click_upgrade" and item_id in self._click_upgrades:
                self._click_upgrades[item_id] = level if level is not None else (self._click_upgrades[item_id] + 1)
                self._recalculate_income()
            elif category == "troop":
                self._troops_deployed += 1
            elif category == "turret" and slot is not None:
                while len(self._turrets) <= slot:
                    self._turrets.append(None)
                self._turrets[slot] = None if item_id == "sell" else item_id

            self._emit_validated_action(category, item_id, slot=slot, level=level)
            return True

    # --- Autonomous simulation & decision loop ---
    def timer_timeout(self) -> None:
        self.step(self._ai_tick_ms / 1000.0)

    def step(self, dt_sec: float) -> None:
        with self._lock:
            if self._mirror_mode or self._paused:
                return
            status = str(self._world_state.get("match_status", "waiting"))
            if status in ("p1_win", "p2_win"):
                return

            # 1. Revenus (clics simulés + bâtiments passifs), horloge & recharge du sort
            self._elapsed_sec += dt_sec
            for u_id in list(self._heavy_unit_cooldowns):
                rem = self._heavy_unit_cooldowns[u_id] - dt_sec
                if rem <= 0.0:
                    del self._heavy_unit_cooldowns[u_id]
                else:
                    self._heavy_unit_cooldowns[u_id] = rem
            self._total_clicks += self._clicks_per_sec * dt_sec
            self._gold += (
                self._clicks_per_sec * self._gold_per_click + self._gold_per_sec
            ) * dt_sec

            spell_cfg = self._get_active_spell_cfg()
            if spell_cfg is not None and self._spell_charge < 1.0:
                cooldown = max(1.0, float(spell_cfg.get("cooldown_sec", 30.0)))
                self._spell_charge = min(1.0, self._spell_charge + dt_sec / cooldown)

            # 2. Décision périodique selon decision_interval_sec
            self._decision_accum_sec += dt_sec
            acted = False
            if self._decision_accum_sec >= self._decision_interval_sec:
                self._decision_accum_sec -= self._decision_interval_sec
                acted = self._make_decision()

            if not acted:
                self.publish_resources_state()

    def _make_decision(self) -> bool:
        units = [
            u for u in self._world_state.get("units", []) if isinstance(u, dict)
        ]
        enemy_units = [u for u in units if int(u.get("owner", 0)) == 1]
        ally_units = [u for u in units if int(u.get("owner", 0)) == 2]

        # 1. Sort ultime si prêt et pertinent
        spell_cfg = self._get_active_spell_cfg()
        if spell_cfg is not None and self._spell_charge >= 1.0 - 1e-6:
            eff = str(spell_cfg.get("effect_type", ""))
            should_cast = False
            if eff == "ally_heal":
                should_cast = any(
                    float(a.get("hp", 0)) < float(a.get("max_hp", 1))
                    for a in ally_units
                )
            elif enemy_units:
                should_cast = True
            if should_cast:
                self._spell_charge = 0.0
                self._emit_validated_action("spell", str(spell_cfg["id"]))
                return True

        # 2. Passage à l'âge supérieur dès que possible
        next_age_cfg = self._ages_by_level.get(self._age + 1)
        if next_age_cfg is not None:
            req_g = int(next_age_cfg["upgrade_cost_gold"])
            req_x = int(next_age_cfg["upgrade_cost_xp"])
            if self._gold >= req_g and self._xp >= req_x:
                self._gold -= req_g
                self._xp -= req_x
                self._age = int(next_age_cfg["level"])
                new_slots = int(next_age_cfg.get("turret_slots", len(self._turrets)))
                while len(self._turrets) < new_slots:
                    self._turrets.append(None)
                self._emit_validated_action("age", str(next_age_cfg["id"]))
                return True

        # 3. Tourelle défensive si slot libre et menace / trésorerie confortable
        free_slot = next(
            (idx for idx, val in enumerate(self._turrets) if val is None),
            None,
        )
        if free_slot is not None:
            unlocked_turrets = [
                t
                for t in self._turrets_list
                if int(t.get("age_required", 1)) <= self._age
                and self._gold >= int(t["cost"])
            ]
            if unlocked_turrets:
                best_turret = max(unlocked_turrets, key=lambda t: int(t["cost"]))
                threat_near_base = any(float(e.get("x", 0.0)) >= 0.45 for e in enemy_units)
                if threat_near_base or self._gold >= int(best_turret["cost"]) * 1.25:
                    self._gold -= int(best_turret["cost"])
                    self._turrets[free_slot] = str(best_turret["id"])
                    self._emit_validated_action(
                        "turret", str(best_turret["id"]), slot=free_slot
                    )
                    return True

        # 4. Arbitrage Économie vs Militaire selon le profil IA
        urgent_threat = any(float(e.get("x", 0.0)) >= 0.55 for e in enemy_units)
        prefer_economy = (not urgent_threat) and (
            self._econ_priority_score >= self._military_weight
        )

        if prefer_economy and self._try_buy_economy():
            self._econ_priority_score -= self._military_weight
            return True

        if len(ally_units) < self._max_units_per_player and self._try_recruit_unit(
            ally_units
        ):
            self._econ_priority_score += self._economy_weight
            return True

        if self._try_buy_economy():
            return True

        return False

    def _try_buy_economy(self) -> bool:
        candidates: list[tuple[float, str, str, int]] = []
        for cfg in self._buildings_list:
            if int(cfg.get("age_required", 1)) > self._age:
                continue
            cost = self._get_building_cost(str(cfg["id"]))
            if self._gold >= cost:
                gain = float(cfg["gold_per_sec"])
                candidates.append((gain / max(1, cost), "building", str(cfg["id"]), cost))

        for cfg in self._click_upgrades_list:
            if int(cfg.get("age_required", 1)) > self._age:
                continue
            cost = self._get_click_upgrade_cost(str(cfg["id"]))
            if self._gold >= cost:
                gain = float(cfg["gold_per_click_bonus"]) * self._clicks_per_sec
                candidates.append(
                    (gain / max(1, cost), "click_upgrade", str(cfg["id"]), cost)
                )

        if not candidates:
            return False

        candidates.sort(key=lambda item: item[0], reverse=True)
        _, category, item_id, cost = candidates[0]
        self._gold -= cost
        if category == "building":
            new_level = self._buildings.get(item_id, 0) + 1
            self._buildings[item_id] = new_level
        else:
            new_level = self._click_upgrades.get(item_id, 0) + 1
            self._click_upgrades[item_id] = new_level
        self._recalculate_income()
        self._emit_validated_action(category, item_id, level=new_level)
        return True

    def _try_recruit_unit(
        self, ally_units: list[dict[str, Any]] | None = None
    ) -> bool:
        unlocked = [
            u
            for u in self._units_list
            if int(u.get("age_required", 1)) <= self._age
            and self._gold >= int(u["cost"])
        ]
        if not unlocked:
            return False

        on_field = (
            ally_units
            if ally_units is not None
            else [
                u
                for u in self._world_state.get("units", [])
                if isinstance(u, dict) and int(u.get("owner", 0)) == self._player_id
            ]
        )
        heavy_candidates = [
            u
            for u in unlocked
            if str(u["id"]) in self._heavy_unit_ids
            and self._elapsed_sec >= self._heavy_unit_min_elapsed_sec
            and self._troops_deployed >= 2
            and self._troops_deployed % 3 == 2
            and self._heavy_unit_cooldowns.get(str(u["id"]), 0.0) <= 0.0
            and sum(
                1 for au in on_field if str(au.get("type", "")) == str(u["id"])
            )
            < self._max_simultaneous_heavy
        ]
        if heavy_candidates:
            chosen = max(
                heavy_candidates,
                key=lambda u: (int(u["age_required"]), int(u["cost"])),
            )
            self._heavy_unit_cooldowns[str(chosen["id"])] = (
                self._heavy_unit_cooldown_sec
            )
        else:
            non_heavy = [
                u for u in unlocked if str(u["id"]) not in self._heavy_unit_ids
            ]
            if not non_heavy:
                return False
            max_age = max(int(u.get("age_required", 1)) for u in non_heavy)
            tier_pool = sorted(
                [u for u in non_heavy if int(u.get("age_required", 1)) == max_age],
                key=lambda u: int(u["cost"]),
            )
            chosen = tier_pool[self._troops_deployed % len(tier_pool)]

        self._gold -= int(chosen["cost"])
        self._troops_deployed += 1
        self._emit_validated_action("troop", str(chosen["id"]))
        return True
