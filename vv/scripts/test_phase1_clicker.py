#!/usr/bin/env python3
# coding: utf-8

"""
Suite de tests V&V — Phase 1 (Prototype Clicker) — Clash of Clicks.

Exécution par défaut (bus Ingescape simulé en mémoire + Pygame headless) :
    python3 vv/scripts/test_phase1_clicker.py -v

Exécution optionnelle contre de vrais agents Ingescape (si `ingescape` installé) :
    python3 vv/scripts/test_phase1_clicker.py --live --device lo0 --port 5670
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path
from typing import Any, Callable

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

ROOT_DIR = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT_DIR / "config" / "config.json"
PLATFORM_PATH = ROOT_DIR / "platform" / "clash_of_clicks.igssystem"
CLICK_ECONOMY_DIR = ROOT_DIR / "agents" / "click_economy"
INPUT_CONTROLLER_DIR = ROOT_DIR / "agents" / "input_controller"


class MockIngescapeBus(types.ModuleType):
    """Simulateur fidèle du bus Ingescape (PUB/SUB, mappings, timers, événements)."""

    INTEGER_T = 1
    DOUBLE_T = 2
    BOOL_T = 3
    STRING_T = 4
    IMPULSION_T = 5
    DATA_T = 6

    INPUT_T = 1
    OUTPUT_T = 2

    PEER_ENTERED = 1
    PEER_EXITED = 2
    AGENT_ENTERED = 3
    AGENT_UPDATED_DEFINITION = 4
    AGENT_KNOWS_US = 5
    AGENT_EXITED = 6
    AGENT_UPDATED_MAPPING = 7
    AGENT_WON_ELECTION = 8
    AGENT_LOST_ELECTION = 9

    def __init__(self) -> None:
        super().__init__("ingescape")
        self.reset()

    def reset(self) -> None:
        self.active_agent: str = "DefaultAgent"
        self.started: bool = False
        self.agent_classes: dict[str, str] = {}
        self.inputs: dict[str, dict[str, int]] = {}
        self.outputs: dict[str, dict[str, int]] = {}
        self.observers: dict[tuple[str, str], tuple[Callable[..., Any], Any]] = {}
        self.agent_event_observers: dict[str, tuple[Callable[..., Any], Any]] = {}
        self.mappings: list[tuple[str, str, str, str]] = []
        self.timers: dict[int, tuple[int, int, Callable[..., Any], Any]] = {}
        self.next_timer_id: int = 1
        self.events_log: list[tuple[str, str, Any]] = []
        self.logs: list[tuple[str, str]] = []

    def set_active_agent(self, name: str) -> None:
        self.active_agent = name

    # --- SDK metadata & lifecycle ---
    def version(self) -> str:
        return "4.0.0-mock"

    def protocol(self) -> int:
        return 5

    def agent_set_name(self, name: str) -> None:
        self.active_agent = name
        self.inputs.setdefault(name, {})
        self.outputs.setdefault(name, {})

    def definition_set_class(self, class_name: str) -> None:
        self.agent_classes[self.active_agent] = class_name

    def log_set_console(self, enabled: bool) -> None:
        del enabled

    def log_set_file(self, enabled: bool, path: Any) -> None:
        del enabled, path

    def log_set_stream(self, enabled: bool) -> None:
        del enabled

    def set_command_line(self, cmd: str) -> None:
        del cmd

    def debug(self, msg: str) -> None:
        self.logs.append(("DEBUG", str(msg)))

    def info(self, msg: str) -> None:
        self.logs.append(("INFO", str(msg)))

    def warn(self, msg: str) -> None:
        self.logs.append(("WARN", str(msg)))

    def error(self, msg: str) -> None:
        self.logs.append(("ERROR", str(msg)))

    def net_devices_list(self) -> list[str]:
        return ["lo0"]

    def net_addresses_list(self) -> list[str]:
        return ["127.0.0.1"]

    def start_with_device(self, device: str, port: int) -> None:
        del device, port
        self.started = True

    def is_started(self) -> bool:
        return self.started

    def stop(self) -> None:
        self.started = False

    # --- I/O & mappings ---
    def input_create(self, name: str, value_type: int, initial_value: Any) -> None:
        del initial_value
        self.inputs.setdefault(self.active_agent, {})[name] = value_type

    def output_create(self, name: str, value_type: int, initial_value: Any) -> None:
        del initial_value
        self.outputs.setdefault(self.active_agent, {})[name] = value_type

    def observe_input(
        self, name: str, callback: Callable[..., Any], my_data: Any
    ) -> None:
        self.observers[(self.active_agent, name)] = (callback, my_data)

    def observe_agent_events(
        self, callback: Callable[..., Any], my_data: Any
    ) -> None:
        self.agent_event_observers[self.active_agent] = (callback, my_data)

    def mapping_add(
        self, input_name: str, source_agent: str, source_output: str
    ) -> None:
        entry = (self.active_agent, input_name, source_agent, source_output)
        if entry not in self.mappings:
            self.mappings.append(entry)

    def _dispatch_output(self, output_name: str, value_type: int, value: Any) -> None:
        source_agent = self.active_agent
        self.events_log.append((source_agent, output_name, value))

        for dest_agent, dest_input, src_agent, src_output in list(self.mappings):
            if src_agent == source_agent and src_output == output_name:
                obs = self.observers.get((dest_agent, dest_input))
                if obs is not None:
                    callback, my_data = obs
                    prev_agent = self.active_agent
                    self.active_agent = dest_agent
                    try:
                        callback(self.INPUT_T, dest_input, value_type, value, my_data)
                    finally:
                        self.active_agent = prev_agent

    def output_set_string(self, name: str, value: str) -> None:
        self._dispatch_output(name, self.STRING_T, value)

    def output_set_impulsion(self, name: str) -> None:
        self._dispatch_output(name, self.IMPULSION_T, None)

    def output_set_bool(self, name: str, value: bool) -> None:
        self._dispatch_output(name, self.BOOL_T, bool(value))

    def trigger_agent_event(
        self, target_agent: str, event: int, peer_name: str
    ) -> None:
        obs = self.agent_event_observers.get(target_agent)
        if obs is None:
            return
        callback, my_data = obs
        prev_agent = self.active_agent
        self.active_agent = target_agent
        try:
            callback(event, f"uuid-{peer_name}", peer_name, None, my_data)
        finally:
            self.active_agent = prev_agent

    # --- Timers ---
    def timer_start(
        self,
        delay_ms: int,
        repeat_count: int,
        callback: Callable[..., Any],
        my_data: Any,
    ) -> int:
        tid = self.next_timer_id
        self.next_timer_id += 1
        self.timers[tid] = (delay_ms, repeat_count, callback, my_data)
        return tid

    def timer_stop(self, timer_id: int) -> None:
        self.timers.pop(timer_id, None)

    def fire_timer(self, agent_instance: Any) -> None:
        for tid, (_, _, cb, my_data) in list(self.timers.items()):
            if my_data is agent_instance:
                cb(tid, my_data)


MOCK_BUS = MockIngescapeBus()
sys.modules["ingescape"] = MOCK_BUS

sys.path.insert(0, str(CLICK_ECONOMY_DIR))
sys.path.insert(0, str(INPUT_CONTROLLER_DIR))

from ClickEconomy import ClickEconomy  # noqa: E402
from InputController import InputController  # noqa: E402
from ui import ClickerUI  # noqa: E402


def _load_config() -> dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _wire_phase1_pair(
    bus: MockIngescapeBus, player_id: int = 1
) -> tuple[ClickEconomy, InputController]:
    """Instancie et câble une paire ClickEconomy <-> InputController sur le bus simulé."""
    econ_name = f"ClickEconomyAgent_P{player_id}"
    input_name = f"InputControllerAgent_P{player_id}"

    bus.agent_set_name(econ_name)
    bus.definition_set_class("ClickEconomy")
    econ = ClickEconomy(player_id=player_id, config_path=CONFIG_PATH)

    bus.input_create("click_farm", bus.IMPULSION_T, None)
    bus.observe_input(
        "click_farm",
        lambda _t, _n, _vt, _v, obj: obj.on_click_farm(),
        econ,
    )
    bus.input_create("action_request", bus.STRING_T, None)
    bus.observe_input(
        "action_request",
        lambda _t, _n, _vt, val, obj: obj.on_action_request(val),
        econ,
    )
    bus.input_create("kill_reward", bus.STRING_T, None)
    bus.observe_input(
        "kill_reward",
        lambda _t, _n, _vt, val, obj: obj.on_kill_reward(val),
        econ,
    )
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input(
        "reset_game",
        lambda _t, _n, _vt, _v, obj: obj.on_reset_game(),
        econ,
    )
    bus.output_create("resources_state", bus.STRING_T, None)
    bus.output_create("validated_action", bus.STRING_T, None)
    bus.observe_agent_events(
        lambda ev, _u, _n, _d, obj: (
            obj.publish_resources_state() if ev == bus.AGENT_KNOWS_US else None
        ),
        econ,
    )
    bus.timer_start(
        econ.economy_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), econ
    )

    bus.agent_set_name(input_name)
    bus.definition_set_class("InputController")
    ctrl = InputController(player_id=player_id, config_path=CONFIG_PATH)

    bus.input_create("resources_state", bus.STRING_T, None)
    bus.observe_input(
        "resources_state",
        lambda _t, _n, _vt, val, obj: obj.on_resources_state(val),
        ctrl,
    )
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input(
        "world_state",
        lambda _t, _n, _vt, val, obj: obj.on_world_state(val),
        ctrl,
    )
    bus.output_create("click_farm", bus.IMPULSION_T, None)
    bus.output_create("action_request", bus.STRING_T, None)
    bus.output_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_agent_events(
        lambda ev, _u, name, _d, obj: obj.on_agent_event(ev, name), ctrl
    )

    # Mappings bidirectionnels P1/P2
    bus.agent_set_name(econ_name)
    bus.mapping_add("click_farm", input_name, "click_farm")
    bus.mapping_add("action_request", input_name, "action_request")
    bus.mapping_add("reset_game", input_name, "reset_game")

    bus.agent_set_name(input_name)
    bus.mapping_add("resources_state", econ_name, "resources_state")

    # Publication initiale de l'économie
    bus.set_active_agent(econ_name)
    econ.publish_resources_state()
    bus.set_active_agent(input_name)

    return econ, ctrl


class TestPhase1ClickerVV(unittest.TestCase):
    """Tests V&V vérifiant les exigences REQ-01..REQ-05, REQ-10, REQ-11 de la Phase 1."""

    def setUp(self) -> None:
        MOCK_BUS.reset()
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        self.cfg = _load_config()

    def tearDown(self) -> None:
        ClickEconomy._instances.clear()
        InputController._instances.clear()

    def test_req01_zero_cross_imports_and_cli_defaults(self) -> None:
        """REQ-01: Zéro import croisé entre agents et conformité au gabarit main.py."""
        forbidden_tokens = {
            "agents",
            "game_engine",
            "central_display",
            "enemy_ai",
        }

        for folder, own_forbidden in (
            (CLICK_ECONOMY_DIR, forbidden_tokens | {"input_controller", "InputController"}),
            (INPUT_CONTROLLER_DIR, forbidden_tokens | {"click_economy", "ClickEconomy"}),
        ):
            for py_file in folder.glob("*.py"):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            top = alias.name.split(".")[0]
                            self.assertNotIn(
                                top,
                                own_forbidden,
                                f"Import croisé interdit '{alias.name}' dans {py_file}",
                            )
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        top = node.module.split(".")[0]
                        self.assertNotIn(
                            top,
                            own_forbidden,
                            f"Import croisé interdit '{node.module}' dans {py_file}",
                        )

        for main_path in (CLICK_ECONOMY_DIR / "main.py", INPUT_CONTROLLER_DIR / "main.py"):
            source = main_path.read_text(encoding="utf-8")
            self.assertIn("port = 5670", source)
            self.assertIn("--device", source)
            self.assertIn("--port", source)
            self.assertIn("--name", source)
            self.assertIn("signal.SIGINT", source)
            self.assertIn("igs.timer_start", source)

    def test_req02_platform_igssystem_valid(self) -> None:
        """REQ-02: Le fichier platform/clash_of_clicks.igssystem modélise classes et mappings."""
        self.assertTrue(PLATFORM_PATH.exists(), "platform/clash_of_clicks.igssystem manquant")
        data = json.loads(PLATFORM_PATH.read_text(encoding="utf-8"))

        classes = {c["className"]: c for c in data["library"]["classes"]}
        self.assertIn("ClickEconomy", classes)
        self.assertIn("InputController", classes)

        ce_inputs = {io["name"] for io in classes["ClickEconomy"]["definition"]["inputs"]}
        ce_outputs = {io["name"] for io in classes["ClickEconomy"]["definition"]["outputs"]}
        self.assertEqual(ce_inputs, {"click_farm", "action_request", "kill_reward", "reset_game", "game_paused", "world_state"})
        self.assertEqual(ce_outputs, {"resources_state", "validated_action"})

        ic_inputs = {io["name"] for io in classes["InputController"]["definition"]["inputs"]}
        ic_outputs = {io["name"] for io in classes["InputController"]["definition"]["outputs"]}
        self.assertEqual(ic_inputs, {"resources_state", "world_state"})
        self.assertEqual(
            ic_outputs,
            {"click_farm", "action_request", "reset_game", "game_paused", "player_chat"},
        )

        view = data["systemViews"][0]
        agent_names = {child["name"] for child in view["children"]}
        self.assertTrue(
            {
                "InputControllerAgent_P1",
                "ClickEconomyAgent_P1",
                "InputControllerAgent_P2",
                "ClickEconomyAgent_P2",
            }.issubset(agent_names)
        )
        self.assertGreaterEqual(len(view["links"]["others"]), 8)

    def test_req03_active_click_harvest(self) -> None:
        """REQ-03: Chaque impulsion click_farm crédite l'Or selon gold_per_click."""
        _, ctrl = _wire_phase1_pair(MOCK_BUS, player_id=1)

        starting_gold = int(self.cfg["simulation"]["starting_gold"])
        base_gpc = int(self.cfg["simulation"]["base_gold_per_click"])

        state = ctrl.get_resources_state()
        self.assertEqual(state["gold"], starting_gold)
        self.assertEqual(state["gold_per_click"], base_gpc)

        for _ in range(5):
            ctrl.emit_click_farm()

        state = ctrl.get_resources_state()
        self.assertEqual(state["gold"], starting_gold + 5 * base_gpc)

        # Achat de pioche_bois (base_cost=25, +1 Or/clic)
        ctrl.emit_action_request("click_upgrade", "pioche_bois")
        state = ctrl.get_resources_state()
        self.assertEqual(state["gold"], starting_gold + 5 * base_gpc - 25)
        self.assertEqual(state["gold_per_click"], base_gpc + 1)

        ctrl.emit_click_farm()
        state = ctrl.get_resources_state()
        self.assertEqual(state["gold"], starting_gold + 5 * base_gpc - 25 + (base_gpc + 1))

    def test_req04_passive_farm_and_geometric_costs(self) -> None:
        """REQ-04: Croissance géométrique 1.15^niveau / 1.35^niveau et tick passif 1s."""
        econ, ctrl = _wire_phase1_pair(MOCK_BUS, player_id=1)

        # Créditer de l'Or pour tester 3 achats successifs de mine_or_1 (base=40, x1.15)
        # Coûts attendus : 40, round(40*1.15)=46, round(40*1.15^2)=53, round(40*1.15^3)=61
        bus_econ = "ClickEconomyAgent_P1"
        MOCK_BUS.set_active_agent(bus_econ)
        econ.on_kill_reward(json.dumps({"gold_bonus": 200, "xp_bonus": 0}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")

        expected_building_costs = [40, 46, 53, 61]
        for level in range(3):
            self.assertEqual(econ.get_building_cost("mine_or_1"), expected_building_costs[level])
            self.assertEqual(ctrl.get_item_cost("building", "mine_or_1"), expected_building_costs[level])
            ctrl.emit_action_request("building", "mine_or_1")

        self.assertEqual(econ.get_building_cost("mine_or_1"), expected_building_costs[3])
        self.assertEqual(ctrl.get_item_cost("building", "mine_or_1"), expected_building_costs[3])

        state = ctrl.get_resources_state()
        self.assertEqual(state["buildings"]["mine_or_1"], 3)
        self.assertEqual(state["gold_per_sec"], 6.0)
        # Solde attendu : 50 + 200 - (40 + 46 + 53) = 111
        self.assertEqual(state["gold"], 111)

        # Vérifier la croissance géométrique click_upgrade (25 * 1.35^n -> 25, 34)
        self.assertEqual(econ.get_click_upgrade_cost("pioche_bois"), 25)
        ctrl.emit_action_request("click_upgrade", "pioche_bois")
        self.assertEqual(econ.get_click_upgrade_cost("pioche_bois"), 34)

        # Solde avant tick passif : 111 - 25 = 86
        gold_before_ticks = ctrl.get_resources_state()["gold"]
        self.assertEqual(gold_before_ticks, 86)

        # Déclencher 2 ticks du timer economy_tick_ms (1000ms -> +6 Or par tick)
        MOCK_BUS.set_active_agent(bus_econ)
        MOCK_BUS.fire_timer(econ)
        MOCK_BUS.fire_timer(econ)
        self.assertEqual(ctrl.get_resources_state()["gold"], 86 + 12)

    def test_req05_solvency_and_validated_action_order(self) -> None:
        """REQ-05: Rejet des achats insolvables/verrouillés et publication après débit."""
        _, ctrl = _wire_phase1_pair(MOCK_BUS, player_id=1)

        # 1. Or insuffisant (50 Or < 200 Or pour ferme_clics, qui requiert aussi Âge 2)
        ctrl.emit_action_request("building", "ferme_clics")
        state = ctrl.get_resources_state()
        self.assertEqual(state["gold"], 50)
        self.assertNotEqual(state["last_error"], "")

        # 2. Item Âge 1 achetable (velociraptor = 30 OK, puis second velociraptor = 30 rejeté car 20 < 30)
        MOCK_BUS.events_log.clear()
        ctrl.emit_action_request("troop", "velociraptor")
        state = ctrl.get_resources_state()
        self.assertEqual(state["gold"], 20)
        self.assertEqual(state["last_error"], "")

        # Vérifier l'ordre strict : resources_state débité AVANT validated_action
        econ_events = [
            (out_name, payload)
            for src, out_name, payload in MOCK_BUS.events_log
            if src == "ClickEconomyAgent_P1"
        ]
        self.assertEqual([e[0] for e in econ_events], ["resources_state", "validated_action"])
        self.assertEqual(json.loads(econ_events[0][1])["gold"], 20)
        self.assertEqual(
            json.loads(econ_events[1][1]),
            {"player_id": 1, "category": "troop", "item_id": "velociraptor"},
        )

        # 3. Second velociraptor insolvable (20 < 30) -> aucune validated_action émise
        MOCK_BUS.events_log.clear()
        ctrl.emit_action_request("troop", "velociraptor")
        validated = [
            e for e in MOCK_BUS.events_log if e[1] == "validated_action"
        ]
        self.assertEqual(validated, [])
        self.assertEqual(ctrl.get_resources_state()["gold"], 20)
        self.assertIn("insuffisant", ctrl.get_resources_state()["last_error"].lower())

        # 4. Requête invalide et item inconnu
        ctrl.emit_action_request("unknown_cat", "xyz")
        self.assertIn("inconnue", ctrl.get_resources_state()["last_error"].lower())

    def test_kill_reward_xp_and_reset_game(self) -> None:
        """Vérifie le crédit kill_reward (Or + XP) et la réinitialisation sur reset_game."""
        econ, ctrl = _wire_phase1_pair(MOCK_BUS, player_id=1)

        ctrl.emit_click_farm()
        ctrl.emit_action_request("building", "mine_or_1")

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ.on_kill_reward(json.dumps({"gold_bonus": 45, "xp_bonus": 30, "unit_killed": "archer"}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")

        state = ctrl.get_resources_state()
        self.assertEqual(state["xp"], 30)
        self.assertEqual(state["gold"], 50 + 1 - 40 + 45)
        self.assertEqual(state["gold_per_sec"], 2.0)

        # Reset via InputController -> ClickEconomy
        ctrl.emit_reset_game()
        reset_state = ctrl.get_resources_state()
        self.assertEqual(reset_state["gold"], int(self.cfg["simulation"]["starting_gold"]))
        self.assertEqual(reset_state["gold_per_sec"], 0.0)
        self.assertEqual(reset_state["gold_per_click"], int(self.cfg["simulation"]["base_gold_per_click"]))
        self.assertEqual(reset_state["xp"], 0)
        self.assertEqual(reset_state["buildings"]["mine_or_1"], 0)
        self.assertEqual(reset_state["last_error"], "")

    def test_end_to_end_pygame_ui_closed_loop(self) -> None:
        """REQ-03/04/10: Boucle fermée UI Pygame headless <-> InputController <-> ClickEconomy."""
        econ, ctrl = _wire_phase1_pair(MOCK_BUS, player_id=1)
        ui = ClickerUI(ctrl)
        try:
            # 1. Clic souris sur le coffre d'Or (50 -> 51)
            action = ui.handle_click(ui.chest_rect.center)
            self.assertEqual(action, "click_farm")
            self.assertEqual(ctrl.get_resources_state()["gold"], 51)

            # 2. Achat de mine_or_1 via bouton boutique (51 - 40 = 11, +2 Or/s)
            mine_rect = next(
                rect
                for rect, cat, item_id in ui.shop_buttons
                if cat == "building" and item_id == "mine_or_1"
            )
            action = ui.handle_click(mine_rect.center)
            self.assertEqual(action, "building:mine_or_1")
            self.assertEqual(ctrl.get_resources_state()["gold"], 11)
            self.assertEqual(ctrl.get_resources_state()["gold_per_sec"], 2.0)
            self.assertEqual(ctrl.get_item_cost("building", "mine_or_1"), 46)

            # 3. Tick passif + rendu Pygame complet
            MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
            MOCK_BUS.fire_timer(econ)
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            self.assertEqual(ctrl.get_resources_state()["gold"], 13)

            ui.update(0.016)
            ui.render()

            # 4. Clic sur Reset
            action = ui.handle_click(ui.reset_rect.center)
            self.assertEqual(action, "reset_game")
            self.assertEqual(ctrl.get_resources_state()["gold"], 50)
            self.assertEqual(ctrl.get_resources_state()["gold_per_sec"], 0.0)
        finally:
            ui.close()

    def test_req11_hot_restart_resync_and_contracts_schema(self) -> None:
        """REQ-11 & Contrats: Resynchronisation sur AGENT_KNOWS_US et validation JSON."""
        econ, ctrl = _wire_phase1_pair(MOCK_BUS, player_id=1)

        ctrl.emit_click_farm()
        MOCK_BUS.events_log.clear()

        # Simuler reconnexion à chaud du poste joueur
        MOCK_BUS.trigger_agent_event(
            "ClickEconomyAgent_P1", MOCK_BUS.AGENT_KNOWS_US, "InputControllerAgent_P1"
        )
        MOCK_BUS.trigger_agent_event(
            "InputControllerAgent_P1", MOCK_BUS.AGENT_KNOWS_US, "ClickEconomyAgent_P1"
        )
        self.assertTrue(ctrl.economy_connected)

        republished = [
            json.loads(payload)
            for src, out_name, payload in MOCK_BUS.events_log
            if src == "ClickEconomyAgent_P1" and out_name == "resources_state"
        ]
        self.assertEqual(len(republished), 1)
        state = republished[0]

        required_keys = {
            "player_id",
            "gold",
            "gold_per_sec",
            "gold_per_click",
            "xp",
            "age",
            "buildings",
            "spell_charge",
            "last_error",
        }
        self.assertTrue(required_keys.issubset(state.keys()))
        self.assertEqual(state["gold"], 51)
        self.assertIsInstance(econ.get_state_dict(), dict)


def _run_live_smoke_test(device: str, port: int) -> int:
    """Vérifie le démarrage réel des deux agents si le module `ingescape` est installé."""
    if importlib.util.find_spec("ingescape") is None:
        print("ERREUR: module `ingescape` non installé dans cet environnement.", file=sys.stderr)
        return 2

    econ_proc = subprocess.Popen(
        [
            sys.executable,
            str(CLICK_ECONOMY_DIR / "main.py"),
            "--port",
            str(port),
            "--device",
            device,
            "--player",
            "1",
            "--auto-map",
        ]
    )
    input_proc = subprocess.Popen(
        [
            sys.executable,
            str(INPUT_CONTROLLER_DIR / "main.py"),
            "--port",
            str(port),
            "--device",
            device,
            "--player",
            "1",
            "--auto-map",
            "--headless",
        ]
    )
    try:
        time.sleep(2.0)
        if econ_proc.poll() is not None or input_proc.poll() is not None:
            print("ERREUR: un des agents s'est arrêté prématurément.", file=sys.stderr)
            return 1
        print("Smoke test live Ingescape Phase 1 OK (2 agents actifs).")
        return 0
    finally:
        for proc in (input_proc, econ_proc):
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    if "--live" in sys.argv:
        live_device = "lo0"
        live_port = 5670
        if "--device" in sys.argv:
            live_device = sys.argv[sys.argv.index("--device") + 1]
        if "--port" in sys.argv:
            live_port = int(sys.argv[sys.argv.index("--port") + 1])
        sys.exit(_run_live_smoke_test(live_device, live_port))

    unittest.main()
