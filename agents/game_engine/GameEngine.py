#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  GameEngine.py
#  GameEngine
#  Clash of Clicks — Phase 3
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


# unit_type -> (fps, moving_frames, attacking_frames, impact_frame)
SKELETAL_UNIT_ANIM_SPECS: dict[str, tuple[float, float, float, float]] = {
    "trex": (15.0, 16.0, 15.0, 8.0),
    "velociraptor": (15.0, 12.0, 14.0, 7.0),
    "dilophosaure": (15.0, 14.0, 14.0, 7.0),
    "asterix": (15.0, 10.0, 12.0, 6.0),
    "panoramix": (15.0, 14.0, 14.0, 7.0),
    "obelix": (15.0, 14.0, 15.0, 8.0),
    "aragorn": (15.0, 12.0, 14.0, 7.0),
    "legolas": (15.0, 12.0, 14.0, 7.0),
    "troll": (15.0, 14.0, 15.0, 8.0),
    "dark_vador": (15.0, 14.0, 15.0, 8.0),
}


@dataclass
class TurretState:
    slot: int
    turret_id: str
    name: str
    damage: float
    attack_speed: float
    range: float
    aoe_radius: float
    targets_air: bool
    ramp_up_multiplier: float
    attack_cooldown: float = 0.0
    current_target_uid: str | None = None
    consecutive_hits: int = 0


@dataclass
class ActiveSpell:
    uid: str
    spell_id: str
    name: str
    owner: int
    effect_type: str
    total_value: float
    duration_sec: float
    remaining_sec: float
    max_targets: int
    elapsed_sec: float = 0.0
    target_xs: list[float] = field(default_factory=list)
    affected_count: int = 0
    applied_instant: bool = False


@dataclass
class ActiveAttack:
    attack_id: str
    attack_type: str  # melee | ranged | turret_canon | turret_archer | turret_mortier | turret_enfer
    owner: int
    source_x: float
    target_x: float
    source_air: bool = False
    target_air: bool = False
    source_uid: str = ""
    turret_slot: int | None = None
    unit_type: str = ""
    style: str = "slash"
    aoe_radius: float = 0.0
    elapsed_sec: float = 0.0
    duration_sec: float = 0.35


@dataclass
class BaseState:
    player_id: int
    hp: float
    max_hp: float
    age: int = 1
    turrets: list[TurretState | None] = field(default_factory=list)
    buildings: dict[str, int] = field(default_factory=dict)
    troop_levels: dict[str, int] = field(default_factory=dict)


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
    kill_reward_gold: int
    kill_reward_xp: int
    state: str = "moving"
    level: int = 1
    anim_frame: float = 0.0
    attack_windup_active: bool = False
    attack_impact_done: bool = False


class GameEngine(metaclass=Singleton):
    """Moteur de simulation temps réel 1D (4 âges, tourelles, 12 unités, 4 sorts)."""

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
        self._buildings_cfg: dict[str, dict[str, Any]] = {
            str(item["id"]): item for item in self._config.get("farm_buildings", [])
        }
        self._click_upgrades_cfg: dict[str, dict[str, Any]] = {
            str(item["id"]): item for item in self._config.get("click_upgrades", [])
        }
        tu_cfg = self._config.get("troop_upgrades", {})
        self._troop_upgrade_max_level: int = int(tu_cfg.get("max_level", 5))
        self._troop_hp_bonus_per_level: float = float(tu_cfg.get("hp_bonus_per_level", 0.15))
        self._troop_dmg_bonus_per_level: float = float(tu_cfg.get("damage_bonus_per_level", 0.15))

        self._world_state_o: str = ""
        self._kill_reward_p1_o: str = ""
        self._kill_reward_p2_o: str = ""
        self._paused: bool = False
        self._resync_ticks: int = 0

        self._init_state()

    @staticmethod
    def _load_config(path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _init_state(self) -> None:
        age1_cfg = self._ages_by_level.get(1, {})
        base_hp = float(age1_cfg.get("hdv_max_hp", 1000))
        age1_slots = int(age1_cfg.get("turret_slots", 1))
        self._bases: dict[int, BaseState] = {
            1: BaseState(
                player_id=1,
                hp=base_hp,
                max_hp=base_hp,
                age=1,
                turrets=[None] * age1_slots,
            ),
            2: BaseState(
                player_id=2,
                hp=base_hp,
                max_hp=base_hp,
                age=1,
                turrets=[None] * age1_slots,
            ),
        }
        self._units: list[UnitState] = []
        self._active_spells: list[ActiveSpell] = []
        self._active_attacks: list[ActiveAttack] = []
        self._unit_seq: int = 0
        self._spell_seq: int = 0
        self._attack_seq: int = 0
        self._elapsed_sec: float = 0.0
        self._match_status: str = "waiting"
        self._pending_events: list[dict[str, Any]] = []
        self._troops_deployed: dict[int, int] = {1: 0, 2: 0}
        self._units_killed: dict[int, int] = {1: 0, 2: 0}
        self._clicks_reported: dict[int, int] = {1: 0, 2: 0}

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
    def paused(self) -> bool:
        with self._lock:
            return self._paused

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
            unit_count = sum(1 for u in self._units if u.owner == base.player_id)
            return {
                "hp": int(round(max(0.0, base.hp))),
                "max_hp": int(round(base.max_hp)),
                "age": base.age,
                "turrets": [t.turret_id for t in base.turrets if t is not None],
                "turret_slots": [
                    t.turret_id if t is not None else None for t in base.turrets
                ],
                "buildings": dict(base.buildings),
                "troop_levels": dict(base.troop_levels),
                "unit_count": unit_count,
                "max_units": self._max_units_per_player,
            }

        units_list = []
        for u in self._units:
            entry: dict[str, Any] = {
                "id": u.uid,
                "owner": u.owner,
                "type": u.unit_type,
                "x": round(max(0.0, min(1.0, u.x / self._lane_length)), 4),
                "hp": int(round(max(0.0, u.hp))),
                "max_hp": int(round(u.max_hp)),
                "state": u.state,
                "is_air": u.is_air,
                "level": u.level,
            }
            if u.unit_type in SKELETAL_UNIT_ANIM_SPECS:
                entry["anim_frame"] = round(u.anim_frame, 3)
                entry["anim_state"] = (
                    "attacking" if u.state == "attacking" else "moving"
                )
            units_list.append(entry)

        spells_list = [
            {
                "uid": s.uid,
                "id": s.spell_id,
                "name": s.name,
                "owner": s.owner,
                "effect_type": s.effect_type,
                "elapsed_sec": round(s.elapsed_sec, 3),
                "duration_sec": round(s.duration_sec, 3),
                "remaining_sec": round(max(0.0, s.remaining_sec), 2),
                "progress": round(
                    max(0.0, min(1.0, s.elapsed_sec / max(1e-6, s.duration_sec))), 3
                ),
                "target_xs": list(s.target_xs),
            }
            for s in self._active_spells
        ]

        attacks_list = [
            {
                "id": a.attack_id,
                "type": a.attack_type,
                "owner": a.owner,
                "source_x": round(max(0.0, min(1.0, a.source_x)), 4),
                "target_x": round(max(0.0, min(1.0, a.target_x)), 4),
                "source_air": a.source_air,
                "target_air": a.target_air,
                "source_uid": a.source_uid,
                "turret_slot": a.turret_slot,
                "unit_type": a.unit_type,
                "style": a.style,
                "aoe_radius": round(max(0.0, a.aoe_radius), 4),
                "elapsed_sec": round(a.elapsed_sec, 3),
                "duration_sec": round(a.duration_sec, 3),
                "progress": round(
                    max(0.0, min(1.0, a.elapsed_sec / max(1e-6, a.duration_sec))), 3
                ),
            }
            for a in self._active_attacks
        ]

        return {
            "match_status": self._match_status,
            "paused": self._paused,
            "elapsed_sec": int(self._elapsed_sec),
            "max_units_per_player": self._max_units_per_player,
            "bases": {
                "p1": _base_dict(self._bases[1]),
                "p2": _base_dict(self._bases[2]),
            },
            "units": units_list,
            "active_spells": spells_list,
            "attacks": attacks_list,
            "match_stats": {
                "elapsed_sec": int(self._elapsed_sec),
                "p1": {
                    "clicks": self._clicks_reported[1],
                    "troops_deployed": self._troops_deployed[1],
                    "units_killed": self._units_killed[1],
                    "age_reached": self._bases[1].age,
                },
                "p2": {
                    "clicks": self._clicks_reported[2],
                    "troops_deployed": self._troops_deployed[2],
                    "units_killed": self._units_killed[2],
                    "age_reached": self._bases[2].age,
                },
            },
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
                igs.warn(
                    f"[GameEngine] validated_action P{expected_player} JSON invalide"
                )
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

            if self._paused:
                igs.info("[GameEngine] Action ignorée : jeu en pause")
                return False

            if "clicks" in data:
                try:
                    self._clicks_reported[expected_player] = max(
                        self._clicks_reported[expected_player],
                        max(0, int(data["clicks"])),
                    )
                except (TypeError, ValueError):
                    pass

            category = str(data.get("category", ""))
            item_id = str(data.get("item_id", ""))

            if category in ("building", "click_upgrade"):
                return self._handle_upgrade_notification(
                    expected_player, category, item_id, data.get("level")
                )
            if category == "troop_upgrade":
                return self._handle_troop_upgrade(
                    expected_player, item_id, data.get("level")
                )

            if self._match_status == "waiting":
                self._match_status = "running"
                self._pending_events.append(
                    {
                        "type": "match_start",
                        "player": expected_player,
                        "label": "Le combat commence !",
                    }
                )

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
            refund_payload = json.dumps(
                {
                    "gold_bonus": int(cfg["cost"]),
                    "xp_bonus": 0,
                    "refund_reason": "unit_cap_reached",
                    "unit_refunded": unit_id,
                },
                ensure_ascii=False,
            )
            if owner == 1:
                self.kill_reward_p1_o = refund_payload
            elif owner == 2:
                self.kill_reward_p2_o = refund_payload
            return False

        self._unit_seq += 1
        spawn_x = 0.0 if owner == 1 else self._lane_length
        u_lvl = max(1, int(self._bases[owner].troop_levels.get(unit_id, 1)))
        hp_mult = 1.0 + (u_lvl - 1) * self._troop_hp_bonus_per_level
        dmg_mult = 1.0 + (u_lvl - 1) * self._troop_dmg_bonus_per_level
        max_hp = float(round(float(cfg["hp"]) * hp_mult))
        dmg_val = float(round(float(cfg["damage"]) * dmg_mult, 2))
        unit = UnitState(
            uid=f"u-{self._unit_seq}",
            owner=owner,
            unit_type=unit_id,
            name=str(cfg.get("name", unit_id)),
            x=spawn_x,
            hp=max_hp,
            max_hp=max_hp,
            damage=dmg_val,
            attack_speed=float(cfg["attack_speed"]),
            attack_cooldown=0.0,
            range=float(cfg["range"]),
            speed=float(cfg["speed"]),
            aoe_radius=float(cfg.get("aoe_radius", 0.0)),
            is_air=bool(cfg.get("is_air", False)),
            kill_reward_gold=int(cfg.get("kill_reward_gold", 0)),
            kill_reward_xp=int(cfg.get("kill_reward_xp", 0)),
            state="moving",
            level=u_lvl,
        )
        self._units.append(unit)
        self._troops_deployed[owner] = self._troops_deployed.get(owner, 0) + 1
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

        prev_level = base.age
        new_level = int(age_cfg["level"])
        new_max_hp = float(age_cfg["hdv_max_hp"])
        heal = float(age_cfg.get("heal_on_upgrade", 0))
        new_slots = int(age_cfg.get("turret_slots", len(base.turrets)))

        base.age = new_level
        base.max_hp = new_max_hp
        if new_level == prev_level + 1:
            base.hp = min(new_max_hp, base.hp + heal)
        else:
            # Saut direct d'Âge (mode test sandbox) : restaure les PV max de l'Âge cible
            base.hp = new_max_hp
        while len(base.turrets) < new_slots:
            base.turrets.append(None)

        self._pending_events.append(
            {
                "type": "age_up",
                "player": player_id,
                "label": f"[J{player_id}] passe à l'Âge {new_level} : {age_cfg['name']} !",
            }
        )
        self.publish_world_state()
        return True

    def _handle_upgrade_notification(
        self, player_id: int, category: str, item_id: str, level: Any
    ) -> bool:
        if category == "building":
            cfg = self._buildings_cfg.get(item_id)
        else:
            cfg = self._click_upgrades_cfg.get(item_id)
        if cfg is None:
            return False
        name = str(cfg.get("name", item_id))
        try:
            lvl_num = int(level) if level is not None else None
        except (TypeError, ValueError):
            lvl_num = None
        lvl_str = f" (niv. {lvl_num})" if lvl_num and lvl_num > 0 else ""
        if category == "building":
            base = self._bases[player_id]
            next_lvl = (
                lvl_num
                if (lvl_num is not None and lvl_num > 0)
                else (base.buildings.get(item_id, 0) + 1)
            )
            base.buildings[item_id] = max(base.buildings.get(item_id, 0), next_lvl)
        self._pending_events.append(
            {
                "type": "upgrade",
                "player": player_id,
                "label": f"[J{player_id}] a amélioré : {name}{lvl_str}",
            }
        )
        self.publish_world_state()
        return True

    def _handle_troop_upgrade(
        self, player_id: int, unit_id: str, level: Any
    ) -> bool:
        cfg = self._units_cfg.get(unit_id)
        if cfg is None:
            return False
        base = self._bases[player_id]
        cur_lvl = max(1, int(base.troop_levels.get(unit_id, 1)))
        try:
            lvl_num = int(level) if level is not None else cur_lvl + 1
        except (TypeError, ValueError):
            lvl_num = cur_lvl + 1
        new_lvl = min(self._troop_upgrade_max_level, max(cur_lvl + 1, lvl_num))
        base.troop_levels[unit_id] = new_lvl
        self._pending_events.append(
            {
                "type": "upgrade",
                "player": player_id,
                "label": f"[J{player_id}] a amélioré : {cfg['name']} (Niv. {new_lvl})",
            }
        )
        self.publish_world_state()
        return True

    def _handle_turret(self, player_id: int, item_id: str, slot: Any) -> bool:
        base = self._bases[player_id]
        max_slots = len(base.turrets)

        if item_id == "sell":
            if slot is None:
                return False
            idx = int(slot)
            if idx < 0 or idx >= max_slots or base.turrets[idx] is None:
                return False
            sold = base.turrets[idx]
            base.turrets[idx] = None
            assert sold is not None
            self._pending_events.append(
                {
                    "type": "turret",
                    "player": player_id,
                    "label": f"[J{player_id}] a revendu : {sold.name} (slot {idx + 1})",
                }
            )
            self.publish_world_state()
            return True

        cfg = self._turrets_cfg.get(item_id)
        if cfg is None:
            return False

        if slot is None:
            idx = next((i for i, t in enumerate(base.turrets) if t is None), -1)
        else:
            idx = int(slot)
        if idx < 0 or idx >= max_slots:
            return False

        base.turrets[idx] = TurretState(
            slot=idx,
            turret_id=item_id,
            name=str(cfg.get("name", item_id)),
            damage=float(cfg["damage"]),
            attack_speed=float(cfg["attack_speed"]),
            range=float(cfg["range"]),
            aoe_radius=float(cfg.get("aoe_radius", 0.0)),
            targets_air=bool(cfg.get("targets_air", False)),
            ramp_up_multiplier=float(cfg.get("ramp_up_multiplier", 1.0)),
        )
        self._pending_events.append(
            {
                "type": "turret",
                "player": player_id,
                "label": f"[J{player_id}] a construit : {cfg['name']} (slot {idx + 1})",
            }
        )
        self.publish_world_state()
        return True

    def _handle_spell(self, player_id: int, item_id: str) -> bool:
        cfg = self._spells_cfg.get(item_id)
        if cfg is None:
            return False
        duration = max(0.2, float(cfg.get("duration_sec", 1.0)))
        effect_type = str(cfg.get("effect_type", "lane_damage"))
        self._spell_seq += 1
        enemy_owner = 2 if player_id == 1 else 1
        if effect_type == "ally_heal":
            allies = [u for u in self._units if u.owner == player_id and u.hp > 0.0]
            init_xs = [
                round(a.x / self._lane_length, 4) for a in allies[: int(cfg.get("max_targets", 99))]
            ] or ([0.08] if player_id == 1 else [0.92])
        elif effect_type == "strongest_enemies_damage":
            enemies = [u for u in self._units if u.owner == enemy_owner and u.hp > 0.0]
            enemies.sort(key=lambda e: e.hp, reverse=True)
            init_xs = [
                round(e.x / self._lane_length, 4) for e in enemies[: int(cfg.get("max_targets", 3))]
            ] or ([1.0] if player_id == 1 else [0.0])
        else:
            enemies = [u for u in self._units if u.owner == enemy_owner and u.hp > 0.0]
            init_xs = [
                round(e.x / self._lane_length, 4) for e in enemies[: int(cfg.get("max_targets", 99))]
            ] or ([0.25, 0.45, 0.65, 0.85] if player_id == 1 else [0.75, 0.55, 0.35, 0.15])

        self._active_spells.append(
            ActiveSpell(
                uid=f"sp-{self._spell_seq}",
                spell_id=item_id,
                name=str(cfg.get("name", item_id)),
                owner=player_id,
                effect_type=effect_type,
                total_value=float(cfg.get("value", 0.0)),
                duration_sec=duration,
                remaining_sec=duration,
                max_targets=int(cfg.get("max_targets", 99)),
                elapsed_sec=0.0,
                target_xs=init_xs,
            )
        )
        self._pending_events.append(
            {
                "type": "spell",
                "player": player_id,
                "label": f"[J{player_id}] lance : {cfg['name']} !",
            }
        )
        self.publish_world_state()
        return True

    def on_game_paused(self, paused: Any) -> None:
        with self._lock:
            new_state = bool(paused)
            if self._paused != new_state:
                self._paused = new_state
                self.publish_world_state()

    def on_reset_game(self) -> None:
        with self._lock:
            self._init_state()
            self.publish_world_state()

    # --- 1D Real-Time Simulation Step ---
    def schedule_resync(self, ticks: int = 16) -> None:
        with self._lock:
            self._resync_ticks = max(self._resync_ticks, int(ticks))

    def timer_timeout(self) -> None:
        self.step(self._engine_tick_ms / 1000.0)
        with self._lock:
            if self._resync_ticks > 0:
                self._resync_ticks -= 1
                if self._resync_ticks in (12, 6, 0):
                    self.publish_world_state()

    @staticmethod
    def _can_hit_air(unit: UnitState) -> bool:
        return unit.is_air or unit.range >= 100.0

    def _select_target(self, unit: UnitState) -> tuple[str, UnitState | None]:
        """Retourne ('unit', cible) ou ('base'|'none', None)."""
        direction = 1.0 if unit.owner == 1 else -1.0
        enemy_owner = 2 if unit.owner == 1 else 1
        can_hit_air = self._can_hit_air(unit)

        in_range_enemies: list[tuple[float, UnitState]] = []
        for candidate in self._units:
            if candidate.owner != enemy_owner or candidate.hp <= 0.0:
                continue
            if candidate.is_air and not can_hit_air:
                continue
            signed_dist = direction * (candidate.x - unit.x)
            if -10.0 <= signed_dist <= unit.range:
                in_range_enemies.append((abs(candidate.x - unit.x), candidate))

        if in_range_enemies:
            in_range_enemies.sort(key=lambda pair: pair[0])
            return "unit", in_range_enemies[0][1]

        enemy_base_x = self._lane_length if unit.owner == 1 else 0.0
        if abs(enemy_base_x - unit.x) <= unit.range:
            return "base", None

        return "none", None

    def _compute_movement_limit(self, unit: UnitState) -> float | None:
        """Empêche les unités opposées compatibles de se traverser sur la ligne 1D."""
        enemy_owner = 2 if unit.owner == 1 else 1
        if unit.is_air:
            return None

        if unit.owner == 1:
            ahead = [
                e.x
                for e in self._units
                if e.owner == enemy_owner and not e.is_air and e.x >= unit.x
            ]
            return min(ahead) if ahead else None
        ahead = [
            e.x
            for e in self._units
            if e.owner == enemy_owner and not e.is_air and e.x <= unit.x
        ]
        return max(ahead) if ahead else None

    def _record_attack(self, attack: ActiveAttack, replace_same_id: bool = False) -> None:
        if replace_same_id:
            self._active_attacks = [
                a for a in self._active_attacks if a.attack_id != attack.attack_id
            ]
        self._active_attacks.append(attack)
        if len(self._active_attacks) > 40:
            self._active_attacks = self._active_attacks[-40:]

    @staticmethod
    def _unit_attack_style(unit: UnitState) -> tuple[str, str, float]:
        is_ranged = unit.range >= 100.0
        attack_type = "ranged" if is_ranged else "melee"
        duration = 0.38 if is_ranged else 0.28
        if unit.unit_type == "dilophosaure":
            style = "venom"
        elif unit.unit_type == "panoramix":
            style = "potion"
        elif unit.unit_type == "legolas":
            style = "arrow"
        elif unit.unit_type == "iron_man":
            style = "repulsor"
        elif unit.unit_type in ("mandalorien", "at_st"):
            style = "laser"
        elif unit.unit_type in ("jedi", "dark_vador"):
            style = "lightsaber"
        elif unit.aoe_radius > 0.0:
            style = "aoe_cleave"
        else:
            style = "slash"
        return attack_type, style, duration

    def _resolve_turrets(
        self, dt_sec: float, unit_damage: dict[str, float]
    ) -> None:
        turret_visuals = {
            "tour_jurassic": ("turret_archer", "electric", 0.32),
            "catapulte_gauloise": ("turret_canon", "menhir", 0.48),
            "trebuchet_lotr": ("turret_mortier", "mortar_shell", 0.72),
            "tourelle_stark": ("turret_canon", "repulsor", 0.34),
            "turbolaser_sw": ("turret_enfer", "inferno_beam", 0.50),
        }
        for pid in (1, 2):
            base = self._bases[pid]
            base_x = 0.0 if pid == 1 else self._lane_length
            enemy_owner = 2 if pid == 1 else 1

            for turret in base.turrets:
                if turret is None:
                    continue
                turret.attack_cooldown = max(0.0, turret.attack_cooldown - dt_sec)

                eligible = [
                    e
                    for e in self._units
                    if e.owner == enemy_owner
                    and e.hp > 0.0
                    and abs(e.x - base_x) <= turret.range
                    and (not e.is_air or turret.targets_air)
                ]
                if not eligible:
                    turret.current_target_uid = None
                    turret.consecutive_hits = 0
                    if turret.ramp_up_multiplier > 1.0:
                        beam_id = f"atk-enfer-p{pid}-s{turret.slot}"
                        self._active_attacks = [
                            a for a in self._active_attacks if a.attack_id != beam_id
                        ]
                    continue

                target: UnitState | None = None
                if turret.ramp_up_multiplier > 1.0 and turret.current_target_uid:
                    target = next(
                        (e for e in eligible if e.uid == turret.current_target_uid),
                        None,
                    )
                if target is None:
                    eligible.sort(key=lambda e: abs(e.x - base_x))
                    target = eligible[0]
                    if turret.current_target_uid != target.uid:
                        turret.current_target_uid = target.uid
                        turret.consecutive_hits = 0

                if turret.attack_cooldown > 0.0:
                    continue

                turret.attack_cooldown = (
                    1.0 / turret.attack_speed if turret.attack_speed > 0.0 else 1.0
                )
                dmg = turret.damage * (
                    turret.ramp_up_multiplier ** min(turret.consecutive_hits, 10)
                )
                if turret.ramp_up_multiplier > 1.0:
                    turret.consecutive_hits += 1

                if turret.aoe_radius > 0.0:
                    for cand in self._units:
                        if (
                            cand.owner == enemy_owner
                            and cand.hp > 0.0
                            and (not cand.is_air or turret.targets_air)
                            and abs(cand.x - target.x) <= turret.aoe_radius
                        ):
                            unit_damage[cand.uid] = unit_damage.get(cand.uid, 0.0) + dmg
                else:
                    unit_damage[target.uid] = unit_damage.get(target.uid, 0.0) + dmg

                atk_type, atk_style, atk_dur = turret_visuals.get(
                    turret.turret_id, ("turret_canon", "cannonball", 0.42)
                )
                if turret.ramp_up_multiplier > 1.0:
                    atk_id = f"atk-enfer-p{pid}-s{turret.slot}"
                    replace = True
                else:
                    self._attack_seq += 1
                    atk_id = f"atk-{self._attack_seq}"
                    replace = False
                self._record_attack(
                    ActiveAttack(
                        attack_id=atk_id,
                        attack_type=atk_type,
                        owner=pid,
                        source_x=0.0 if pid == 1 else 1.0,
                        target_x=target.x / self._lane_length,
                        source_air=False,
                        target_air=target.is_air,
                        source_uid="",
                        turret_slot=turret.slot,
                        unit_type=turret.turret_id,
                        style=atk_style,
                        aoe_radius=turret.aoe_radius / self._lane_length,
                        elapsed_sec=0.0,
                        duration_sec=atk_dur,
                    ),
                    replace_same_id=replace,
                )

    def _resolve_active_spells(
        self,
        dt_sec: float,
        unit_damage: dict[str, float],
        unit_heal: dict[str, float],
        base_damage: dict[int, float],
        base_heal: dict[int, float],
    ) -> None:
        still_active: list[ActiveSpell] = []
        for spell in self._active_spells:
            step_dt = min(dt_sec, max(0.0, spell.remaining_sec))
            enemy_owner = 2 if spell.owner == 1 else 1
            enemy_base_x = 1.0 if spell.owner == 1 else 0.0
            own_base_x = 0.0 if spell.owner == 1 else 1.0

            if spell.effect_type == "strongest_enemies_damage":
                if not spell.applied_instant:
                    spell.applied_instant = True
                    enemies = [
                        e
                        for e in self._units
                        if e.owner == enemy_owner and e.hp > 0.0
                    ]
                    enemies.sort(key=lambda e: e.hp, reverse=True)
                    targeted = enemies[: spell.max_targets]
                    if targeted:
                        spell.target_xs = [
                            round(t.x / self._lane_length, 4) for t in targeted
                        ]
                        spell.affected_count += len(targeted)
                        for target in targeted:
                            unit_damage[target.uid] = (
                                unit_damage.get(target.uid, 0.0) + spell.total_value
                            )
                    else:
                        spell.target_xs = [enemy_base_x]
                        base_damage[enemy_owner] += spell.total_value * 0.25
                        spell.affected_count += 1
            elif spell.effect_type == "lane_damage" and step_dt > 0.0:
                ratio = step_dt / max(0.1, spell.duration_sec)
                tick_dmg = spell.total_value * ratio
                enemies = [
                    e for e in self._units if e.owner == enemy_owner and e.hp > 0.0
                ]
                targeted = enemies[: spell.max_targets]
                if targeted:
                    spell.target_xs = [
                        round(t.x / self._lane_length, 4) for t in targeted
                    ]
                    spell.affected_count += len(targeted)
                    for target in targeted:
                        unit_damage[target.uid] = unit_damage.get(target.uid, 0.0) + tick_dmg
                else:
                    spell.target_xs = (
                        [0.25, 0.45, 0.65, 0.85]
                        if spell.owner == 1
                        else [0.75, 0.55, 0.35, 0.15]
                    )
                if spell.spell_id == "etoile_mort" or not targeted:
                    base_damage[enemy_owner] += tick_dmg * 0.20
            elif spell.effect_type == "ally_heal" and step_dt > 0.0:
                ratio = step_dt / max(0.1, spell.duration_sec)
                tick_heal = spell.total_value * ratio
                allies = [
                    a for a in self._units if a.owner == spell.owner and a.hp > 0.0
                ]
                targeted = allies[: spell.max_targets]
                if targeted:
                    spell.target_xs = [
                        round(a.x / self._lane_length, 4) for a in targeted
                    ]
                    spell.affected_count += len(targeted)
                    for ally in targeted:
                        unit_heal[ally.uid] = unit_heal.get(ally.uid, 0.0) + tick_heal
                else:
                    spell.target_xs = [0.08 if spell.owner == 1 else 0.92]
                base_heal[spell.owner] += tick_heal * 0.25

            spell.elapsed_sec = min(spell.duration_sec, spell.elapsed_sec + dt_sec)
            spell.remaining_sec -= dt_sec
            if spell.remaining_sec > 1e-6:
                still_active.append(spell)

        self._active_spells = still_active

    def step(self, dt_sec: float) -> None:
        with self._lock:
            if self._paused or self._match_status != "running":
                return

            self._elapsed_sec += dt_sec
            p1_hp_before = self._bases[1].hp
            p2_hp_before = self._bases[2].hp

            kept_attacks: list[ActiveAttack] = []
            for atk in self._active_attacks:
                atk.elapsed_sec += dt_sec
                if atk.elapsed_sec < atk.duration_sec - 1e-6:
                    kept_attacks.append(atk)
            self._active_attacks = kept_attacks

            for unit in self._units:
                unit.attack_cooldown = max(0.0, unit.attack_cooldown - dt_sec)

            # 1. Acquisition de cibles et déplacement 1D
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
                        unit.x = min(self._lane_length, max(0.0, next_x))
                    else:
                        if limit_x is not None:
                            next_x = max(next_x, limit_x)
                        unit.x = max(0.0, min(self._lane_length, next_x))
                else:
                    unit.state = "attacking"

                skel_spec = SKELETAL_UNIT_ANIM_SPECS.get(unit.unit_type)
                if skel_spec is not None:
                    anim_fps, move_frames, _atk_frames, _imp_frame = skel_spec
                    if unit.state == "moving":
                        if unit.attack_windup_active and unit.attack_impact_done:
                            cd = (
                                1.0 / unit.attack_speed
                                if unit.attack_speed > 0.0
                                else 1.0
                            )
                            unit.attack_cooldown = max(
                                unit.attack_cooldown, cd - (unit.anim_frame / anim_fps)
                            )
                        unit.anim_frame = (
                            unit.anim_frame + dt_sec * anim_fps
                        ) % move_frames
                        unit.attack_windup_active = False
                        unit.attack_impact_done = False
                    else:
                        if not unit.attack_windup_active and unit.attack_cooldown <= 0.0:
                            unit.attack_windup_active = True
                            unit.anim_frame = 0.0
                            unit.attack_impact_done = False
                        if unit.attack_windup_active:
                            unit.anim_frame += dt_sec * anim_fps
                        else:
                            unit.anim_frame = 0.0

            # 2. Résolution simultanée des dégâts/soins (unités, tourelles, sorts)
            unit_damage: dict[str, float] = {}
            unit_heal: dict[str, float] = {}
            base_damage: dict[int, float] = {1: 0.0, 2: 0.0}
            base_heal: dict[int, float] = {1: 0.0, 2: 0.0}

            for unit in self._units:
                if unit.state != "attacking":
                    continue
                target_kind, target_unit = targets[unit.uid]
                if target_kind == "none":
                    continue

                cooldown = 1.0 / unit.attack_speed if unit.attack_speed > 0.0 else 1.0
                skel_spec = SKELETAL_UNIT_ANIM_SPECS.get(unit.unit_type)
                if skel_spec is not None:
                    anim_fps, _move_frames, atk_frames, imp_frame = skel_spec
                    should_strike = (
                        unit.attack_windup_active
                        and (not unit.attack_impact_done)
                        and unit.anim_frame >= imp_frame
                    )
                    if unit.attack_windup_active and unit.anim_frame >= atk_frames:
                        unit.attack_windup_active = False
                        unit.anim_frame = 0.0
                        unit.attack_impact_done = False
                        unit.attack_cooldown = max(
                            0.0, cooldown - (atk_frames / anim_fps)
                        )
                    if not should_strike:
                        continue
                    unit.attack_impact_done = True
                else:
                    if unit.attack_cooldown > 0.0:
                        continue
                    unit.attack_cooldown = cooldown
                enemy_owner = 2 if unit.owner == 1 else 1
                enemy_base_x = self._lane_length if unit.owner == 1 else 0.0

                if target_kind == "unit" and target_unit is not None:
                    can_hit_air = self._can_hit_air(unit)
                    if unit.aoe_radius > 0.0:
                        for cand in self._units:
                            if (
                                cand.owner == enemy_owner
                                and cand.hp > 0.0
                                and (not cand.is_air or can_hit_air)
                                and abs(cand.x - target_unit.x) <= unit.aoe_radius
                            ):
                                unit_damage[cand.uid] = (
                                    unit_damage.get(cand.uid, 0.0) + unit.damage
                                )
                    else:
                        unit_damage[target_unit.uid] = (
                            unit_damage.get(target_unit.uid, 0.0) + unit.damage
                        )
                    atk_type, atk_style, atk_dur = self._unit_attack_style(unit)
                    self._attack_seq += 1
                    self._record_attack(
                        ActiveAttack(
                            attack_id=f"atk-{self._attack_seq}",
                            attack_type=atk_type,
                            owner=unit.owner,
                            source_x=unit.x / self._lane_length,
                            target_x=target_unit.x / self._lane_length,
                            source_air=unit.is_air,
                            target_air=target_unit.is_air,
                            source_uid=unit.uid,
                            turret_slot=None,
                            unit_type=unit.unit_type,
                            style=atk_style,
                            aoe_radius=unit.aoe_radius / self._lane_length,
                            elapsed_sec=0.0,
                            duration_sec=atk_dur,
                        )
                    )
                elif target_kind == "base":
                    base_damage[enemy_owner] += unit.damage
                    if unit.aoe_radius > 0.0:
                        can_hit_air = self._can_hit_air(unit)
                        for cand in self._units:
                            if (
                                cand.owner == enemy_owner
                                and (not cand.is_air or can_hit_air)
                                and cand.hp > 0.0
                                and abs(cand.x - enemy_base_x) <= unit.aoe_radius
                            ):
                                unit_damage[cand.uid] = (
                                    unit_damage.get(cand.uid, 0.0) + unit.damage
                                )
                    atk_type, atk_style, atk_dur = self._unit_attack_style(unit)
                    self._attack_seq += 1
                    self._record_attack(
                        ActiveAttack(
                            attack_id=f"atk-{self._attack_seq}",
                            attack_type=atk_type,
                            owner=unit.owner,
                            source_x=unit.x / self._lane_length,
                            target_x=1.0 if unit.owner == 1 else 0.0,
                            source_air=unit.is_air,
                            target_air=False,
                            source_uid=unit.uid,
                            turret_slot=None,
                            unit_type=unit.unit_type,
                            style=atk_style,
                            aoe_radius=unit.aoe_radius / self._lane_length,
                            elapsed_sec=0.0,
                            duration_sec=atk_dur,
                        )
                    )

            self._resolve_turrets(dt_sec, unit_damage)
            self._resolve_active_spells(
                dt_sec, unit_damage, unit_heal, base_damage, base_heal
            )

            for unit in self._units:
                net = unit_heal.get(unit.uid, 0.0) - unit_damage.get(unit.uid, 0.0)
                unit.hp = min(unit.max_hp, unit.hp + net)

            for pid in (1, 2):
                self._bases[pid].hp = min(
                    self._bases[pid].max_hp,
                    max(0.0, self._bases[pid].hp + base_heal[pid] - base_damage[pid]),
                )

            # 3. Traitement des morts et primes kill_reward
            survivors: list[UnitState] = []
            for unit in self._units:
                if unit.hp <= 0.0:
                    killer = 2 if unit.owner == 1 else 1
                    self._units_killed[killer] = self._units_killed.get(killer, 0) + 1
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
