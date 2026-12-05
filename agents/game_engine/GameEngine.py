#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  GameEngine.py
#  GameEngine
#  Clash of Clicks — Phase 2
#

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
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


@dataclass
class BaseState:
    player_id: int
    hp: float
    max_hp: float
    age: int = 1
    turrets: list[str] = field(default_factory=list)


@dataclass
class UnitState:
    uid: str
    owner: int
    unit_type: str
    name: str
    x: float
    hp: float
    max_hp: float
    damage: float
    attack_speed: float
    attack_cooldown: float
    range: float
    speed: float
    aoe_radius: float
    is_air: bool
    is_healer: bool
    is_explosive: bool
    kill_reward_gold: int
    kill_reward_xp: int
    state: str = "moving"


class GameEngine(metaclass=Singleton):
    """Moteur de simulation temps réel 1D (source de vérité combat & HDV)."""

    def __init__(self, config_path: Path | str | None = None) -> None:
        self._lock = threading.RLock()
        self._config_path: Path = (
            Path(config_path) if config_path is not None else _default_config_path()
        )
        self._config: dict[str, Any] = self._load_config(self._config_path)

        sim = self._config["simulation"]
        self._engine_tick_ms: int = int(sim["engine_tick_ms"])
        self._lane_length: float = float(sim["lane_length"])
        self._max_units_per_player: int = int(sim["max_units_per_player"])

        self._ages_by_level: dict[int, dict[str, Any]] = {
            int(item["level"]): item for item in self._config.get("ages", [])
        }
        self._ages_by_id: dict[str, dict[str, Any]] = {
            str(item["id"]): item for item in self._config.get("ages", [])
        }
        self._units_cfg: dict[str, dict[str, Any]] = {
            str(item["id"]): item for item in self._config.get("units", [])
        }
        self._turrets_cfg: dict[str, dict[str, Any]] = {
            str(item["id"]): item for item in self._config.get("turrets", [])
        }
        self._spells_cfg: dict[str, dict[str, Any]] = {
            str(item["id"]): item for item in self._config.get("spells", [])
        }

        self._world_state_o: str = ""
        self._kill_reward_p1_o: str = ""
        self._kill_reward_p2_o: str = ""

        self._init_state()

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _init_state(self) -> None:
        age1_cfg = self._ages_by_level.get(1, {})
        base_hp = float(age1_cfg.get("hdv_max_hp", 1000))
        self._bases: dict[int, BaseState] = {
            1: BaseState(player_id=1, hp=base_hp, max_hp=base_hp, age=1, turrets=[]),
            2: BaseState(player_id=2, hp=base_hp, max_hp=base_hp, age=1, turrets=[]),
        }
        self._units: list[UnitState] = []
        self._unit_seq: int = 0
        self._elapsed_sec: float = 0.0
        self._match_status: str = "waiting"
        self._pending_events: list[dict[str, Any]] = []

    # --- Properties ---
    @property
    def engine_tick_ms(self) -> int:
        return self._engine_tick_ms

    @property
    def lane_length(self) -> float:
        return self._lane_length

    @property
    def max_units_per_player(self) -> int:
        return self._max_units_per_player

    @property
    def match_status(self) -> str:
        with self._lock:
            return self._match_status

    @property
    def world_state_o(self) -> str:
        return self._world_state_o

    @world_state_o.setter
    def world_state_o(self, value: str) -> None:
        self._world_state_o = value
        if self._world_state_o is not None:
            igs.output_set_string("world_state", self._world_state_o)

    @property
    def kill_reward_p1_o(self) -> str:
        return self._kill_reward_p1_o

    @kill_reward_p1_o.setter
    def kill_reward_p1_o(self, value: str) -> None:
        self._kill_reward_p1_o = value
        if self._kill_reward_p1_o is not None:
            igs.output_set_string("kill_reward_p1", self._kill_reward_p1_o)

    @property
    def kill_reward_p2_o(self) -> str:
        return self._kill_reward_p2_o

    @kill_reward_p2_o.setter
    def kill_reward_p2_o(self, value: str) -> None:
        self._kill_reward_p2_o = value
        if self._kill_reward_p2_o is not None:
            igs.output_set_string("kill_reward_p2", self._kill_reward_p2_o)

    # --- State serialization ---
    def _build_world_state_dict(self, include_events: bool = True) -> dict[str, Any]:
        def _base_dict(base: BaseState) -> dict[str, Any]:
            return {
                "hp": int(round(max(0.0, base.hp))),
                "max_hp": int(round(base.max_hp)),
                "age": base.age,
                "turrets": list(base.turrets),
            }

        units_list = [
            {
                "id": u.uid,
                "owner": u.owner,
                "type": u.unit_type,
                "x": round(max(0.0, min(1.0, u.x / self._lane_length)), 4),
                "hp": int(round(max(0.0, u.hp))),
                "max_hp": int(round(u.max_hp)),
                "state": u.state,
            }
            for u in self._units
        ]

        return {
            "match_status": self._match_status,
            "elapsed_sec": int(self._elapsed_sec),
            "bases": {
                "p1": _base_dict(self._bases[1]),
                "p2": _base_dict(self._bases[2]),
            },
            "units": units_list,
            "events": list(self._pending_events) if include_events else [],
        }

    def get_world_state_dict(self) -> dict[str, Any]:
        with self._lock:
            return self._build_world_state_dict(include_events=False)

    def publish_world_state(self) -> str:
        with self._lock:
            payload = json.dumps(
                self._build_world_state_dict(include_events=True),
                ensure_ascii=False,
            )
            self._pending_events.clear()
            self.world_state_o = payload
            return payload

    def _emit_kill_reward(self, killer_player: int, unit: UnitState) -> None:
        payload = json.dumps(
            {
                "gold_bonus": unit.kill_reward_gold,
                "xp_bonus": unit.kill_reward_xp,
                "unit_killed": unit.unit_type,
            },
            ensure_ascii=False,
        )
        if killer_player == 1:
            self.kill_reward_p1_o = payload
        elif killer_player == 2:
            self.kill_reward_p2_o = payload

    # --- Action & lifecycle handlers ---
    def start_match(self) -> None:
        with self._lock:
            if self._match_status == "waiting":
                self._match_status = "running"
                self._pending_events.append(
                    {
                        "type": "match_start",
                        "player": 0,
                        "label": "Le combat commence !",
                    }
                )
                self.publish_world_state()

    def on_validated_action(self, expected_player: int, payload_str: str) -> bool:
        with self._lock:
            if not isinstance(payload_str, str) or not payload_str.strip():
                return False
            try:
                data = json.loads(payload_str)
            except (json.JSONDecodeError, TypeError):
                igs.warn(f"[GameEngine] validated_action P{expected_player} JSON invalide")
                return False

            if not isinstance(data, dict):
                return False

            payload_player = data.get("player_id")
            if payload_player is not None and int(payload_player) != expected_player:
                igs.warn(
                    f"[GameEngine] player_id ({payload_player}) != canal attendu P{expected_player}"
                )
                return False

            if self._match_status in ("p1_win", "p2_win"):
                igs.info("[GameEngine] Action ignorée : partie terminée")
                return False

            if self._match_status == "waiting":
                self._match_status = "running"
                self._pending_events.append(
                    {
                        "type": "match_start",
                        "player": expected_player,
                        "label": "Le combat commence !",
                    }
                )

            category = str(data.get("category", ""))
            item_id = str(data.get("item_id", ""))

            if category == "troop":
                return self._spawn_unit(expected_player, item_id)
            if category == "age":
                return self._handle_age_up(expected_player, item_id)
            if category == "turret":
                return self._handle_turret(expected_player, item_id, data.get("slot"))
            if category == "spell":
                return self._handle_spell(expected_player, item_id)

            igs.warn(f"[GameEngine] Catégorie non gérée: {category}")
            return False

    def _spawn_unit(self, owner: int, unit_id: str) -> bool:
        cfg = self._units_cfg.get(unit_id)
        if cfg is None:
            igs.warn(f"[GameEngine] Unité inconnue: {unit_id}")
            return False

        owned_count = sum(1 for u in self._units if u.owner == owner)
        if owned_count >= self._max_units_per_player:
            igs.warn(
                f"[GameEngine] Plafond d'unités atteint pour P{owner} ({self._max_units_per_player})"
            )
            return False

        self._unit_seq += 1
        spawn_x = 0.0 if owner == 1 else self._lane_length
        max_hp = float(cfg["hp"])
        unit = UnitState(
            uid=f"u-{self._unit_seq}",
            owner=owner,
            unit_type=unit_id,
            name=str(cfg.get("name", unit_id)),
            x=spawn_x,
            hp=max_hp,
            max_hp=max_hp,
            damage=float(cfg["damage"]),
            attack_speed=float(cfg["attack_speed"]),
            attack_cooldown=0.0,
            range=float(cfg["range"]),
            speed=float(cfg["speed"]),
            aoe_radius=float(cfg.get("aoe_radius", 0.0)),
            is_air=bool(cfg.get("is_air", False)),
            is_healer=bool(cfg.get("is_healer", False)),
            is_explosive=bool(cfg.get("is_explosive", False)),
            kill_reward_gold=int(cfg.get("kill_reward_gold", 0)),
            kill_reward_xp=int(cfg.get("kill_reward_xp", 0)),
            state="moving",
        )
        self._units.append(unit)
        self.publish_world_state()
        return True

    def _handle_age_up(self, player_id: int, item_id: str) -> bool:
        base = self._bases[player_id]
        age_cfg = self._ages_by_id.get(item_id)
        if age_cfg is None and item_id.isdigit():
            age_cfg = self._ages_by_level.get(int(item_id))
        if age_cfg is None:
            age_cfg = self._ages_by_level.get(base.age + 1)
        if age_cfg is None:
            return False

        new_level = int(age_cfg["level"])
        new_max_hp = float(age_cfg["hdv_max_hp"])
        heal = float(age_cfg.get("heal_on_upgrade", 0))
        base.age = new_level
        base.max_hp = new_max_hp
        base.hp = min(new_max_hp, base.hp + heal)
        self._pending_events.append(
            {
                "type": "age_up",
                "player": player_id,
                "label": f"J{player_id} passe à l'Âge {new_level} ({age_cfg['name']}) !",
            }
        )
        self.publish_world_state()
        return True

    def _handle_turret(self, player_id: int, item_id: str, slot: Any) -> bool:
        if item_id not in self._turrets_cfg:
            return False
        base = self._bases[player_id]
        age_cfg = self._ages_by_level.get(base.age, {})
        max_slots = int(age_cfg.get("turret_slots", 1))
        idx = 0 if slot is None else int(slot)
        if idx < 0 or idx >= max_slots:
            return False
        while len(base.turrets) <= idx:
            base.turrets.append("")
        base.turrets[idx] = item_id
        self.publish_world_state()
        return True

    def _handle_spell(self, player_id: int, item_id: str) -> bool:
        cfg = self._spells_cfg.get(item_id)
        if cfg is None:
            return False
        self._pending_events.append(
            {
                "type": "spell",
                "player": player_id,
                "label": f"J{player_id} lance {cfg['name']} !",
            }
        )
        self.publish_world_state()
        return True

    def on_reset_game(self) -> None:
        with self._lock:
            self._init_state()
            self.publish_world_state()

    # --- 1D Real-Time Simulation Step ---
    def timer_timeout(self) -> None:
        self.step(self._engine_tick_ms / 1000.0)

    def _select_target(
        self, unit: UnitState
    ) -> tuple[str, UnitState | None]:
        """Retourne ('unit', cible) ou ('base', None) ou ('none', None)."""
        direction = 1.0 if unit.owner == 1 else -1.0
        enemy_owner = 2 if unit.owner == 1 else 1

        in_range_enemies: list[tuple[float, UnitState]] = []
        for candidate in self._units:
            if candidate.owner != enemy_owner or candidate.hp <= 0.0:
                continue
            signed_dist = direction * (candidate.x - unit.x)
            if -10.0 <= signed_dist <= unit.range:
                in_range_enemies.append((abs(candidate.x - unit.x), candidate))

        if in_range_enemies:
            in_range_enemies.sort(key=lambda pair: pair[0])
            return "unit", in_range_enemies[0][1]

        enemy_base_x = self._lane_length if unit.owner == 1 else 0.0
        base_dist = abs(enemy_base_x - unit.x)
        if base_dist <= unit.range:
            return "base", None

        return "none", None

    def _compute_movement_limit(self, unit: UnitState) -> float | None:
        """Empêche les unités opposées de se traverser sur la ligne 1D."""
        enemy_owner = 2 if unit.owner == 1 else 1
        if unit.owner == 1:
            ahead = [e.x for e in self._units if e.owner == enemy_owner and e.x >= unit.x]
            return min(ahead) if ahead else None
        ahead = [e.x for e in self._units if e.owner == enemy_owner and e.x <= unit.x]
        return max(ahead) if ahead else None

    def step(self, dt_sec: float) -> None:
        with self._lock:
            if self._match_status != "running":
                return

            self._elapsed_sec += dt_sec
            p1_hp_before = self._bases[1].hp
            p2_hp_before = self._bases[2].hp

            for unit in self._units:
                unit.attack_cooldown = max(0.0, unit.attack_cooldown - dt_sec)

            # 1. Acquisition de cibles et déplacement 1D avec anti-traversée
            targets: dict[str, tuple[str, UnitState | None]] = {}
            for unit in self._units:
                target_kind, target_unit = self._select_target(unit)
                targets[unit.uid] = (target_kind, target_unit)

                if target_kind == "none":
                    unit.state = "moving"
                    direction = 1.0 if unit.owner == 1 else -1.0
                    next_x = unit.x + direction * unit.speed * dt_sec
                    limit_x = self._compute_movement_limit(unit)
                    if unit.owner == 1:
                        if limit_x is not None:
                            next_x = min(next_x, limit_x)
                        unit.x = min(self._lane_length, next_x)
                    else:
                        if limit_x is not None:
                            next_x = max(next_x, limit_x)
                        unit.x = max(0.0, next_x)
                else:
                    unit.state = "attacking"

            # 2. Résolution simultanée des dégâts
            unit_damage: dict[str, float] = {}
            base_damage: dict[int, float] = {1: 0.0, 2: 0.0}
            self_destruct_uids: set[str] = set()

            for unit in self._units:
                if unit.state != "attacking" or unit.attack_cooldown > 0.0:
                    continue
                target_kind, target_unit = targets[unit.uid]
                if target_kind == "none":
                    continue

                cooldown = 1.0 / unit.attack_speed if unit.attack_speed > 0.0 else 1.0
                unit.attack_cooldown = cooldown
                enemy_owner = 2 if unit.owner == 1 else 1

                if target_kind == "unit" and target_unit is not None:
                    if unit.aoe_radius > 0.0:
                        for candidate in self._units:
                            if (
                                candidate.owner == enemy_owner
                                and abs(candidate.x - target_unit.x) <= unit.aoe_radius
                            ):
                                unit_damage[candidate.uid] = (
                                    unit_damage.get(candidate.uid, 0.0) + unit.damage
                                )
                    else:
                        unit_damage[target_unit.uid] = (
                            unit_damage.get(target_unit.uid, 0.0) + unit.damage
                        )
                elif target_kind == "base":
                    base_damage[enemy_owner] += unit.damage

                if unit.is_explosive:
                    self_destruct_uids.add(unit.uid)

            for unit in self._units:
                if unit.uid in unit_damage:
                    unit.hp -= unit_damage[unit.uid]
                if unit.uid in self_destruct_uids:
                    unit.hp = 0.0

            self._bases[1].hp = max(0.0, self._bases[1].hp - base_damage[1])
            self._bases[2].hp = max(0.0, self._bases[2].hp - base_damage[2])

            # 3. Traitement des morts et primes kill_reward
            survivors: list[UnitState] = []
            for unit in self._units:
                if unit.hp <= 0.0:
                    if unit.uid not in self_destruct_uids:
                        killer = 2 if unit.owner == 1 else 1
                        self._emit_kill_reward(killer, unit)
                        self._pending_events.append(
                            {
                                "type": "kill",
                                "player": killer,
                                "label": (
                                    f"J{killer} élimine {unit.name} "
                                    f"(+{unit.kill_reward_gold} Or, +{unit.kill_reward_xp} XP)"
                                ),
                            }
                        )
                else:
                    survivors.append(unit)
            self._units = survivors

            # 4. Vérification condition de victoire / défaite
            p1_dead = self._bases[1].hp <= 0.0
            p2_dead = self._bases[2].hp <= 0.0
            if p1_dead and not p2_dead:
                self._match_status = "p2_win"
                self._pending_events.append(
                    {
                        "type": "victory",
                        "player": 2,
                        "label": "Victoire du Joueur 2 ! HDV Joueur 1 détruit.",
                    }
                )
            elif p2_dead and not p1_dead:
                self._match_status = "p1_win"
                self._pending_events.append(
                    {
                        "type": "victory",
                        "player": 1,
                        "label": "Victoire du Joueur 1 ! HDV Joueur 2 détruit.",
                    }
                )
            elif p1_dead and p2_dead:
                winner = 1 if p1_hp_before >= p2_hp_before else 2
                self._match_status = f"p{winner}_win"
                self._pending_events.append(
                    {
                        "type": "victory",
                        "player": winner,
                        "label": f"Victoire du Joueur {winner} !",
                    }
                )

            self.publish_world_state()
