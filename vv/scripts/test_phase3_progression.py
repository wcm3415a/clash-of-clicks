#!/usr/bin/env python3
# coding: utf-8

"""
Suite de tests V&V — Phase 3 (4 Âges, Tourelles, Sorts Ultimes & Agent IA) — Clash of Clicks.

Exécution par défaut (bus Ingescape simulé en mémoire + Whiteboard simulé + Pygame headless) :
    python3 vv/scripts/test_phase3_progression.py -v

Exécution optionnelle contre de vrais agents Ingescape (mode Solo avec EnemyAI) :
    python3 vv/scripts/test_phase3_progression.py --live --device lo0 --port 5670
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
GAME_ENGINE_DIR = ROOT_DIR / "agents" / "game_engine"
CENTRAL_DISPLAY_DIR = ROOT_DIR / "agents" / "central_display"
ENEMY_AI_DIR = ROOT_DIR / "agents" / "enemy_ai"


class MockWhiteboard:
    """Simulateur du Whiteboard natif Ingescape."""

    def __init__(self, bus: "MockIngescapeBus") -> None:
        self.bus = bus
        self.name = "Whiteboard"
        self.next_element_id = 1
        self.elements: dict[int, dict[str, Any]] = {}
        self.service_calls: list[tuple[str, tuple[Any, ...], str | None]] = []
        self.native_inputs: dict[str, list[Any]] = {}
        self.width = 1200
        self.height = 600

    def reset(self) -> None:
        self.next_element_id = 1
        self.elements.clear()
        self.service_calls.clear()
        self.native_inputs.clear()

    def receive_native_input(self, input_name: str, value: Any) -> None:
        self.native_inputs.setdefault(input_name, []).append(value)
        if input_name == "clear":
            self.elements.clear()

    def handle_service_call(
        self,
        caller_agent: str,
        service_name: str,
        arguments: tuple[Any, ...] | None,
        token: str | None,
    ) -> None:
        args = tuple(arguments) if arguments is not None else ()
        self.service_calls.append((service_name, args, token))

        if service_name == "clear":
            self.elements.clear()
            return
        if service_name in ("hideLabels", "showLabels"):
            return
        if service_name == "getWhiteboardSize":
            self.bus.deliver_service_reply(
                self.name,
                caller_agent,
                "getWhiteboardSizeResult",
                (self.width, self.height),
                token,
            )
            return

        if service_name in ("addShape", "addText", "addImage"):
            eid = self.next_element_id
            self.next_element_id += 1
            self.elements[eid] = {"service": service_name, "args": list(args), "token": token}
            self.bus.deliver_service_reply(
                self.name,
                caller_agent,
                "elementCreated",
                (eid,),
                token,
            )
            return

        if service_name in ("moveTo", "setStringProperty", "setDoubleProperty", "remove"):
            eid = int(args[0])
            succeeded = eid in self.elements
            if succeeded and service_name == "remove":
                self.elements.pop(eid, None)
            elif succeeded and service_name in ("setStringProperty", "setDoubleProperty"):
                self.elements[eid].setdefault("props", {})[str(args[1])] = args[2]
            self.bus.deliver_service_reply(
                self.name,
                caller_agent,
                "actionResult",
                (succeeded,),
                token,
            )


class MockIngescapeBus(types.ModuleType):
    """Simulateur du bus Ingescape (PUB/SUB, mappings, timers, services RPC)."""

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
        self.whiteboard = MockWhiteboard(self)
        self.reset()

    def reset(self) -> None:
        self.active_agent = "DefaultAgent"
        self.started = False
        self.agent_classes: dict[str, str] = {}
        self.inputs: dict[str, dict[str, int]] = {}
        self.outputs: dict[str, dict[str, int]] = {}
        self.observers: dict[tuple[str, str], tuple[Callable[..., Any], Any]] = {}
        self.agent_event_observers: dict[str, tuple[Callable[..., Any], Any]] = {}
        self.services: dict[tuple[str, str], tuple[Callable[..., Any], Any]] = {}
        self.service_args: dict[tuple[str, str], list[tuple[str, int]]] = {}
        self.mappings: list[tuple[str, str, str, str]] = []
        self.timers: dict[int, tuple[int, int, Callable[..., Any], Any]] = {}
        self.next_timer_id = 1
        self.events_log: list[tuple[str, str, Any]] = []
        self.logs: list[tuple[str, str]] = []
        self.whiteboard.reset()

    def set_active_agent(self, name: str) -> None:
        self.active_agent = name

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

    def input_create(self, name: str, value_type: int, initial_value: Any) -> None:
        del initial_value
        self.inputs.setdefault(self.active_agent, {})[name] = value_type

    def output_create(self, name: str, value_type: int, initial_value: Any) -> None:
        del initial_value
        self.outputs.setdefault(self.active_agent, {})[name] = value_type

    def observe_input(self, name: str, callback: Callable[..., Any], my_data: Any) -> None:
        self.observers[(self.active_agent, name)] = (callback, my_data)

    def observe_agent_events(self, callback: Callable[..., Any], my_data: Any) -> None:
        self.agent_event_observers[self.active_agent] = (callback, my_data)

    def mapping_add(self, input_name: str, source_agent: str, source_output: str) -> None:
        entry = (self.active_agent, input_name, source_agent, source_output)
        if entry not in self.mappings:
            self.mappings.append(entry)

    def _dispatch_output(self, output_name: str, value_type: int, value: Any) -> None:
        source_agent = self.active_agent
        self.events_log.append((source_agent, output_name, value))

        for dest_agent, dest_input, src_agent, src_output in list(self.mappings):
            if src_agent == source_agent and src_output == output_name:
                if dest_agent == "Whiteboard":
                    self.whiteboard.receive_native_input(dest_input, value)
                    continue
                obs = self.observers.get((dest_agent, dest_input))
                if obs is not None:
                    callback, my_data = obs
                    prev = self.active_agent
                    self.active_agent = dest_agent
                    try:
                        callback(self.INPUT_T, dest_input, value_type, value, my_data)
                    finally:
                        self.active_agent = prev

    def output_set_string(self, name: str, value: str) -> None:
        self._dispatch_output(name, self.STRING_T, value)

    def output_set_impulsion(self, name: str) -> None:
        self._dispatch_output(name, self.IMPULSION_T, None)

    def output_set_bool(self, name: str, value: bool) -> None:
        self._dispatch_output(name, self.BOOL_T, bool(value))

    def output_set_int(self, name: str, value: int) -> None:
        self._dispatch_output(name, self.INTEGER_T, int(value))

    def service_init(self, name: str, callback: Callable[..., Any], my_data: Any) -> None:
        self.services[(self.active_agent, name)] = (callback, my_data)

    def service_arg_add(self, service_name: str, arg_name: str, value_type: int) -> None:
        self.service_args.setdefault((self.active_agent, service_name), []).append(
            (arg_name, value_type)
        )

    def service_call(
        self,
        agent_name: str,
        service_name: str,
        arguments: tuple[Any, ...] | None,
        token: str | None,
    ) -> None:
        caller = self.active_agent
        if agent_name == "Whiteboard":
            self.whiteboard.handle_service_call(caller, service_name, arguments, token)

    def deliver_service_reply(
        self,
        sender_name: str,
        target_agent: str,
        service_name: str,
        tuple_args: tuple[Any, ...],
        token: str | None,
    ) -> None:
        entry = self.services.get((target_agent, service_name))
        if entry is None:
            return
        cb, my_data = entry
        prev = self.active_agent
        self.active_agent = target_agent
        try:
            cb(sender_name, f"uuid-{sender_name}", service_name, tuple_args, token or "", my_data)
        finally:
            self.active_agent = prev

    def trigger_agent_event(self, target_agent: str, event: int, peer_name: str) -> None:
        obs = self.agent_event_observers.get(target_agent)
        if obs is None:
            return
        cb, my_data = obs
        prev = self.active_agent
        self.active_agent = target_agent
        try:
            cb(event, f"uuid-{peer_name}", peer_name, None, my_data)
        finally:
            self.active_agent = prev

    def timer_start(
        self, delay_ms: int, repeat_count: int, callback: Callable[..., Any], my_data: Any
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
if "--live" not in sys.argv:
    sys.modules["ingescape"] = MOCK_BUS

sys.path.insert(0, str(CLICK_ECONOMY_DIR))
sys.path.insert(0, str(INPUT_CONTROLLER_DIR))
sys.path.insert(0, str(GAME_ENGINE_DIR))
sys.path.insert(0, str(CENTRAL_DISPLAY_DIR))
sys.path.insert(0, str(ENEMY_AI_DIR))

from ClickEconomy import ClickEconomy  # noqa: E402
from InputController import InputController  # noqa: E402
from GameEngine import GameEngine  # noqa: E402
from CentralDisplay import CentralDisplay  # noqa: E402
from EnemyAI import EnemyAI  # noqa: E402
from ui import ClickerUI  # noqa: E402


def _load_config() -> dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _wire_solo_vs_ai(
    bus: MockIngescapeBus, difficulty: str = "medium"
) -> dict[str, Any]:
    """Câble P1 (InputController + ClickEconomy) vs EnemyAI + GameEngine + CentralDisplay."""
    bus.agent_set_name("ClickEconomyAgent_P1")
    bus.definition_set_class("ClickEconomy")
    econ_p1 = ClickEconomy(player_id=1, config_path=CONFIG_PATH)
    bus.input_create("click_farm", bus.IMPULSION_T, None)
    bus.observe_input("click_farm", lambda _t, _n, _vt, _v, obj: obj.on_click_farm(), econ_p1)
    bus.input_create("action_request", bus.STRING_T, None)
    bus.observe_input("action_request", lambda _t, _n, _vt, val, obj: obj.on_action_request(val), econ_p1)
    bus.input_create("kill_reward", bus.STRING_T, None)
    bus.observe_input("kill_reward", lambda _t, _n, _vt, val, obj: obj.on_kill_reward(val), econ_p1)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), econ_p1)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), econ_p1)
    bus.output_create("resources_state", bus.STRING_T, None)
    bus.output_create("validated_action", bus.STRING_T, None)
    bus.timer_start(econ_p1.economy_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), econ_p1)

    bus.agent_set_name("InputControllerAgent_P1")
    bus.definition_set_class("InputController")
    ctrl_p1 = InputController(player_id=1, config_path=CONFIG_PATH)
    bus.input_create("resources_state", bus.STRING_T, None)
    bus.observe_input("resources_state", lambda _t, _n, _vt, val, obj: obj.on_resources_state(val), ctrl_p1)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), ctrl_p1)
    bus.output_create("click_farm", bus.IMPULSION_T, None)
    bus.output_create("action_request", bus.STRING_T, None)
    bus.output_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_agent_events(lambda ev, _u, name, _d, obj: obj.on_agent_event(ev, name), ctrl_p1)

    bus.agent_set_name("EnemyAIAgent")
    bus.definition_set_class("EnemyAI")
    ai = EnemyAI(difficulty=difficulty, config_path=CONFIG_PATH)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), ai)
    bus.input_create("kill_reward", bus.STRING_T, None)
    bus.observe_input("kill_reward", lambda _t, _n, _vt, val, obj: obj.on_kill_reward(val), ai)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), ai)
    bus.output_create("validated_action", bus.STRING_T, None)
    bus.output_create("resources_state", bus.STRING_T, None)
    bus.timer_start(ai.ai_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), ai)

    bus.agent_set_name("GameEngineAgent")
    bus.definition_set_class("GameEngine")
    engine = GameEngine(config_path=CONFIG_PATH)
    bus.input_create("validated_action_p1", bus.STRING_T, None)
    bus.observe_input("validated_action_p1", lambda _t, _n, _vt, val, obj: obj.on_validated_action(1, val), engine)
    bus.input_create("validated_action_p2", bus.STRING_T, None)
    bus.observe_input("validated_action_p2", lambda _t, _n, _vt, val, obj: obj.on_validated_action(2, val), engine)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), engine)
    bus.output_create("world_state", bus.STRING_T, None)
    bus.output_create("kill_reward_p1", bus.STRING_T, None)
    bus.output_create("kill_reward_p2", bus.STRING_T, None)
    bus.timer_start(engine.engine_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), engine)

    bus.agent_set_name("CentralDisplayAgent")
    bus.definition_set_class("CentralDisplay")
    display = CentralDisplay(config_path=CONFIG_PATH)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), display)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), display)
    bus.output_create("title", bus.STRING_T, None)
    bus.output_create("backgroundColor", bus.STRING_T, None)
    bus.output_create("chatMessage", bus.STRING_T, None)
    bus.output_create("labelsVisible", bus.BOOL_T, None)
    bus.output_create("clear", bus.IMPULSION_T, None)
    bus.service_init("elementCreated", lambda _sn, _su, _s, args, tok, obj: obj.element_created(args[0], tok), display)
    bus.service_arg_add("elementCreated", "elementId", bus.INTEGER_T)
    bus.service_init("actionResult", lambda _sn, _su, _s, args, tok, obj: obj.on_action_result(bool(args[0]), tok), display)
    bus.service_arg_add("actionResult", "succeeded", bus.BOOL_T)
    bus.service_init("getWhiteboardSizeResult", lambda _sn, _su, _s, args, _tok, obj: obj.on_whiteboard_size_result(args[0], args[1]), display)
    bus.service_arg_add("getWhiteboardSizeResult", "width", bus.INTEGER_T)
    bus.service_arg_add("getWhiteboardSizeResult", "height", bus.INTEGER_T)
    bus.observe_agent_events(lambda ev, _u, name, _d, obj: obj.on_agent_event(ev, name), display)
    bus.timer_start(display.render_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), display)

    # Mappings Solo vs IA
    bus.agent_set_name("ClickEconomyAgent_P1")
    bus.mapping_add("click_farm", "InputControllerAgent_P1", "click_farm")
    bus.mapping_add("action_request", "InputControllerAgent_P1", "action_request")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
    bus.mapping_add("kill_reward", "GameEngineAgent", "kill_reward_p1")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")

    bus.agent_set_name("InputControllerAgent_P1")
    bus.mapping_add("resources_state", "ClickEconomyAgent_P1", "resources_state")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")

    bus.agent_set_name("EnemyAIAgent")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")
    bus.mapping_add("kill_reward", "GameEngineAgent", "kill_reward_p2")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")

    bus.agent_set_name("GameEngineAgent")
    bus.mapping_add("validated_action_p1", "ClickEconomyAgent_P1", "validated_action")
    bus.mapping_add("validated_action_p2", "EnemyAIAgent", "validated_action")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")

    bus.agent_set_name("CentralDisplayAgent")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")

    bus.agent_set_name("Whiteboard")
    bus.mapping_add("title", "CentralDisplayAgent", "title")
    bus.mapping_add("backgroundColor", "CentralDisplayAgent", "backgroundColor")
    bus.mapping_add("chatMessage", "CentralDisplayAgent", "chatMessage")
    bus.mapping_add("labelsVisible", "CentralDisplayAgent", "labelsVisible")
    bus.mapping_add("clear", "CentralDisplayAgent", "clear")

    bus.set_active_agent("ClickEconomyAgent_P1")
    econ_p1.publish_resources_state()
    bus.set_active_agent("EnemyAIAgent")
    ai.publish_resources_state()
    bus.set_active_agent("GameEngineAgent")
    engine.publish_world_state()
    bus.trigger_agent_event("CentralDisplayAgent", bus.AGENT_KNOWS_US, "Whiteboard")

    return {
        "econ_p1": econ_p1,
        "ctrl_p1": ctrl_p1,
        "ai": ai,
        "engine": engine,
        "display": display,
    }


class TestPhase3ProgressionVV(unittest.TestCase):
    """Tests V&V vérifiant les 4 âges, tourelles, 12 unités, 4 sorts et EnemyAI."""

    def setUp(self) -> None:
        MOCK_BUS.reset()
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        GameEngine._instances.clear()
        CentralDisplay._instances.clear()
        EnemyAI._instances.clear()
        self.cfg = _load_config()

    def tearDown(self) -> None:
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        GameEngine._instances.clear()
        CentralDisplay._instances.clear()
        EnemyAI._instances.clear()

    def test_req01_zero_cross_imports_all_agents(self) -> None:
        """REQ-01: Zéro import croisé entre les 5 agents + conformité CLI main.py."""
        all_agent_pkgs = {
            "agents",
            "click_economy",
            "ClickEconomy",
            "input_controller",
            "InputController",
            "game_engine",
            "GameEngine",
            "central_display",
            "CentralDisplay",
            "enemy_ai",
            "EnemyAI",
        }
        folders = [
            (CLICK_ECONOMY_DIR, all_agent_pkgs - {"click_economy", "ClickEconomy"}),
            (INPUT_CONTROLLER_DIR, all_agent_pkgs - {"input_controller", "InputController"}),
            (GAME_ENGINE_DIR, all_agent_pkgs - {"game_engine", "GameEngine"}),
            (CENTRAL_DISPLAY_DIR, all_agent_pkgs - {"central_display", "CentralDisplay"}),
            (ENEMY_AI_DIR, all_agent_pkgs - {"enemy_ai", "EnemyAI"}),
        ]
        for folder, forbidden in folders:
            for py_file in folder.glob("*.py"):
                tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            self.assertNotIn(alias.name.split(".")[0], forbidden)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        self.assertNotIn(node.module.split(".")[0], forbidden)

        ai_main = (ENEMY_AI_DIR / "main.py").read_text(encoding="utf-8")
        self.assertIn("port = 5670", ai_main)
        self.assertIn("--difficulty", ai_main)
        self.assertIn("--device", ai_main)
        self.assertIn("signal.SIGINT", ai_main)
        self.assertIn("igs.timer_start", ai_main)

    def test_req02_platform_igssystem_phase3(self) -> None:
        """REQ-02: Plateforme complète (6 classes, 8 agents, 34 liens dont EnemyAIAgent)."""
        data = json.loads(PLATFORM_PATH.read_text(encoding="utf-8"))
        classes = {c["className"]: c for c in data["library"]["classes"]}
        self.assertEqual(
            set(classes.keys()),
            {"ClickEconomy", "InputController", "GameEngine", "CentralDisplay", "Whiteboard", "EnemyAI"},
        )

        view = data["systemViews"][0]
        children_by_uuid = {c["uuid"]: c for c in view["children"]}
        classes_by_uuid = {c["uuid"]: c for c in data["library"]["classes"]}
        self.assertEqual(len(view["children"]), 8)
        self.assertEqual(len(view["links"]["others"]), 45)
        self.assertIn("EnemyAIAgent", {c["name"] for c in view["children"]})

        for link in view["links"]["others"]:
            src_cls = classes_by_uuid[children_by_uuid[link["source"]]["class"]]["definition"]
            dst_cls = classes_by_uuid[children_by_uuid[link["destination"]]["class"]]["definition"]
            self.assertIn(link["sourceIO"]["name"], {o["name"] for o in src_cls["outputs"]})
            self.assertIn(link["destinationIO"]["name"], {i["name"] for i in dst_cls["inputs"]})

    def test_req07_four_ages_progression_and_unlocks(self) -> None:
        """REQ-07: Passage 5 âges (seuils Or/XP, PV max HDV, soin heal_on_upgrade, 3 slots/âge)."""
        sys_agents = _wire_solo_vs_ai(MOCK_BUS)
        econ_p1: ClickEconomy = sys_agents["econ_p1"]
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        engine: GameEngine = sys_agents["engine"]

        # En Âge 1, unités Âge 2 verrouillées et passage Âge 2 rejeté sans Or/XP
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_action_request("troop", "asterix")
        self.assertIn("âge 2", ctrl_p1.get_resources_state()["last_error"].lower())

        ctrl_p1.emit_upgrade_age()
        self.assertEqual(ctrl_p1.get_resources_state()["age"], 1)
        self.assertEqual(len(ctrl_p1.get_resources_state()["turrets"]), 3)

        # Réduire légèrement l'HDV P1 pour vérifier le soin lors du passage d'âge
        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        engine._bases[1].hp = 400.0  # simulation de dégâts subis

        # Créditer largement Or & XP et passer de l'Âge 1 -> 2 -> 3 -> 4 -> 5
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 35000, "xp_bonus": 6000}))

        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        for expected_age in (2, 3, 4, 5):
            age_cfg = next(a for a in self.cfg["ages"] if a["level"] == expected_age)
            ctrl_p1.emit_upgrade_age()
            st = ctrl_p1.get_resources_state()
            ws = engine.get_world_state_dict()
            self.assertEqual(st["age"], expected_age)
            self.assertEqual(int(age_cfg["turret_slots"]), 3)
            self.assertEqual(len(st["turrets"]), 3)
            self.assertEqual(ws["bases"]["p1"]["age"], expected_age)
            self.assertEqual(ws["bases"]["p1"]["max_hp"], int(age_cfg["hdv_max_hp"]))
            if expected_age == 2:
                self.assertEqual(ws["bases"]["p1"]["hp"], 400 + int(age_cfg["heal_on_upgrade"]))

        # En Âge 5, Marcheur AT-ST débloqué et recrutable
        ctrl_p1.emit_action_request("troop", "at_st")
        ws = engine.get_world_state_dict()
        self.assertTrue(any(u["type"] == "at_st" for u in ws["units"]))

    def test_req07_turrets_buy_sell_air_aoe_and_inferno_ramp(self) -> None:
        """REQ-07: Tourelles (achat, 3 slots dès Âge 1, revente 50%, targets_air, AoE trébuchet, ramp-up turbolaser)."""
        sys_agents = _wire_solo_vs_ai(MOCK_BUS)
        econ_p1: ClickEconomy = sys_agents["econ_p1"]
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        engine: GameEngine = sys_agents["engine"]

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 40000, "xp_bonus": 6000}))

        # 1. Achat Tour Électrique JP (150 Or) puis revente (remboursement 50% = 75 Or)
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        gold_before = ctrl_p1.get_resources_state()["gold"]
        ctrl_p1.emit_buy_turret("tour_jurassic", slot=0)
        self.assertEqual(ctrl_p1.get_resources_state()["gold"], gold_before - 150)
        self.assertEqual(engine.get_world_state_dict()["bases"]["p1"]["turrets"], ["tour_jurassic"])

        ctrl_p1.emit_sell_turret(0)
        self.assertEqual(ctrl_p1.get_resources_state()["gold"], gold_before - 75)
        self.assertEqual(engine.get_world_state_dict()["bases"]["p1"]["turrets"], [])

        # Monter 3 tourelles simultanément dès l'Âge 1 (3 slots dédiés)
        for s_i in range(3):
            ctrl_p1.emit_buy_turret("tour_jurassic", slot=s_i)
        self.assertEqual(
            engine.get_world_state_dict()["bases"]["p1"]["turret_slots"],
            ["tour_jurassic", "tour_jurassic", "tour_jurassic"],
        )
        for s_i in range(3):
            ctrl_p1.emit_sell_turret(s_i)

        # 2. Monter Âge 5 et tester Catapulte (sol only) vs Iron Man (is_air)
        for _ in range(4):
            ctrl_p1.emit_upgrade_age()
        ctrl_p1.emit_buy_turret("catapulte_gauloise", slot=0)

        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "iron_man"}))
        # Placer Iron Man à portée de la catapulte P1 (x=150)
        engine._units[0].x = 150.0
        hp_before = engine._units[0].hp
        engine.step(0.05)
        # Catapulte (targets_air=False) ne doit PAS toucher Iron Man (is_air=True)
        self.assertEqual(engine._units[0].hp, hp_before)

        # Ajouter Turbolaser Impérial (targets_air=True, damage=110, ramp_up_multiplier=1.15) en slot 1
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_buy_turret("turbolaser_sw", slot=1)
        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.step(0.5)  # 1er tir : 110 dégâts
        dmg1 = hp_before - engine._units[0].hp
        self.assertAlmostEqual(dmg1, 110.0, places=2)
        hp_after_1 = engine._units[0].hp
        engine.step(0.5)  # 2e tir : 110 * 1.15 = 126.5 dégâts
        dmg2 = hp_after_1 - engine._units[0].hp
        self.assertAlmostEqual(dmg2, 110.0 * 1.15, places=2)

        # 3. Trébuchet du Gondor AoE (aoe_radius=85, damage=130) sur deux unités sol groupées
        engine.on_reset_game()
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_reset_game()
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 15000, "xp_bonus": 2000}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        for _ in range(2):
            ctrl_p1.emit_upgrade_age()  # Âge 3
        ctrl_p1.emit_buy_turret("trebuchet_lotr", slot=0)

        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        engine._units[0].x = 200.0
        engine._units[1].x = 240.0  # dans aoe_radius=85
        engine.step(0.05)
        # 1er tir (130 dégâts AoE) sur 2 vélociraptors (140 PV) -> 10 PV restants chacun
        self.assertEqual(len(engine.get_world_state_dict()["units"]), 2)
        for u in engine._units:
            self.assertAlmostEqual(u.hp, 10.0, places=2)
        # 2e tir après rechargement Trébuchet -> les 2 vélociraptors éliminés
        engine.step(2.3)
        self.assertEqual(engine.get_world_state_dict()["units"], [])

    def test_req06_all_12_units_special_behaviors(self) -> None:
        """REQ-06/07: 15 unités offensives spawnables + mêlée résistante, AoE/distance, is_air."""
        sys_agents = _wire_solo_vs_ai(MOCK_BUS)
        engine: GameEngine = sys_agents["engine"]

        # 1. Vérifier que les 16 unités de config.json sont acceptées par GameEngine
        self.assertEqual(len(self.cfg["units"]), 16)
        MOCK_BUS.set_active_agent("GameEngineAgent")
        for u_cfg in self.cfg["units"]:
            ok = engine.on_validated_action(
                1, json.dumps({"player_id": 1, "category": "troop", "item_id": u_cfg["id"]})
            )
            self.assertTrue(ok, f"Spawn échoué pour {u_cfg['id']}")
        self.assertEqual(len(engine.get_world_state_dict()["units"]), 16)

        # Vérifier que chaque unité attaque efficacement l'HDV ennemi
        for u_cfg in self.cfg["units"]:
            engine.on_reset_game()
            engine.on_validated_action(
                1, json.dumps({"player_id": 1, "category": "troop", "item_id": u_cfg["id"]})
            )
            engine._units[0].x = engine.lane_length - min(15.0, float(u_cfg["range"]))
            hp_before = engine.get_world_state_dict()["bases"]["p2"]["hp"]
            steps = (
                12
                if u_cfg["id"]
                in (
                    "trex",
                    "velociraptor",
                    "dilophosaure",
                    "asterix",
                    "panoramix",
                    "obelix",
                    "aragorn",
                    "legolas",
                    "troll",
                    "dark_vador",
                )
                else 1
            )
            for _ in range(steps):
                engine.step(0.05)
            hp_after = engine.get_world_state_dict()["bases"]["p2"]["hp"]
            self.assertLess(
                hp_after,
                hp_before,
                f"L'unité {u_cfg['id']} n'a pas infligé de dégâts à l'HDV ennemi",
            )

        # 2. Astérix (mêlée Âge 2) bat un Vélociraptor et survit
        engine.on_reset_game()
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "asterix"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        for _ in range(600):
            engine.step(0.05)
            units = engine.get_world_state_dict()["units"]
            if len(units) == 1:
                break
        remaining = engine.get_world_state_dict()["units"]
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["type"], "asterix")
        self.assertEqual(remaining[0]["owner"], 1)

        # 3. Iron Man (distance AoE Âge 4) touche plusieurs ennemis dont aérien (Mandalorien)
        engine.on_reset_game()
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "iron_man"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "dilophosaure"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "mandalorien"}))
        engine._units[0].x = 400.0
        engine._units[1].x = 530.0
        engine._units[2].x = 550.0  # dans aoe_radius=55 de 530 et portée 175
        mando_hp_before = engine._units[2].hp
        engine.step(0.05)
        # 1er tir (155 AoE) : Dilophosaure (105 PV) tué instantanément, Mandalorien blessé de 155 PV
        self.assertEqual(len(engine.get_world_state_dict()["units"]), 2)
        self.assertAlmostEqual(engine._units[1].hp, mando_hp_before - 155.0, places=2)
        engine.step(1.1)
        # 2e tir : Mandalorien blessé encore de 155 PV
        self.assertAlmostEqual(engine._units[1].hp, mando_hp_before - 310.0, places=2)

        # 4. Unité sol mêlée ne touche pas une unité is_air (Iron Man)
        engine.on_reset_game()
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "iron_man"}))
        rap, iman = engine._units[0], engine._units[1]
        rap.x = 500.0
        iman.x = 500.0
        engine.step(0.05)
        self.assertEqual(iman.hp, iman.max_hp)

    def test_req07_four_spells_cooldown_and_effects(self) -> None:
        """REQ-07: Recharge cooldown_sec et exécution des 5 sorts ultimes."""
        sys_agents = _wire_solo_vs_ai(MOCK_BUS)
        econ_p1: ClickEconomy = sys_agents["econ_p1"]
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        engine: GameEngine = sys_agents["engine"]

        # Rejet si pas encore chargé
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_cast_spell("eruption_volcan")
        self.assertIn("chargé", ctrl_p1.get_resources_state()["last_error"].lower())

        # Simuler 30 ticks de 1s (cooldown eruption_volcan = 30s)
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        for _ in range(30):
            MOCK_BUS.fire_timer(econ_p1)
        self.assertGreaterEqual(ctrl_p1.get_resources_state()["spell_charge"], 1.0)

        # Lancer eruption_volcan sur un velociraptor ennemi (140 PV, sort=80 dégâts sur 2.2s)
        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_cast_spell("eruption_volcan")
        self.assertEqual(ctrl_p1.get_resources_state()["spell_charge"], 0.0)
        active = engine.get_world_state_dict()["active_spells"]
        self.assertEqual(len(active), 1)
        self.assertIn("progress", active[0])

        MOCK_BUS.set_active_agent("GameEngineAgent")
        for _ in range(48):  # 2.4s -> sort appliqué et expiré
            engine.step(0.05)
        self.assertEqual(engine.get_world_state_dict()["active_spells"], [])
        self.assertAlmostEqual(engine._units[0].hp, 60.0, places=1)

        # Tester foudre_gandalf (650 dégâts sur 3 ennemis les plus forts) & potion_magique
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "trex"}))
        engine._units[1].hp = 100.0
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "spell", "item_id": "foudre_gandalf"}))
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "spell", "item_id": "potion_magique"}))
        engine.step(0.5)
        # Vélociraptor (60 PV) tué par foudre_gandalf, T-Rex soigné par potion_magique
        self.assertFalse(any(u["owner"] == 2 for u in engine.get_world_state_dict()["units"]))
        self.assertGreater(engine._units[0].hp, 100.0)

        # Tester etoile_mort (J2 vers J1 : dégâts unités + siège HDV P1)
        p1_hp_before = engine._bases[1].hp
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "spell", "item_id": "etoile_mort"}))
        for _ in range(65):
            engine.step(0.05)
        self.assertLess(engine._bases[1].hp, p1_hp_before)

    def test_req09_whiteboard_ages_turrets_and_spells(self) -> None:
        """REQ-09: Whiteboard affiche âges HDV, tourelles, sorts, chatMessage et dirty checking."""
        sys_agents = _wire_solo_vs_ai(MOCK_BUS)
        econ_p1: ClickEconomy = sys_agents["econ_p1"]
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        display: CentralDisplay = sys_agents["display"]
        wb = MOCK_BUS.whiteboard

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 5000, "xp_bonus": 500}))
        for _ in range(34):
            MOCK_BUS.fire_timer(econ_p1)

        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_upgrade_age()
        ctrl_p1.emit_buy_turret("catapulte_gauloise", slot=0)
        ctrl_p1.emit_cast_spell()

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(display.age_badge_element_ids), 2)
        self.assertEqual(len(display.turret_element_ids), 1)
        self.assertEqual(len(display.spell_element_ids), 1)
        chat_msgs = wb.native_inputs.get("chatMessage", [])
        self.assertTrue(any("Âge 2" in m for m in chat_msgs))
        self.assertTrue(any("Catapulte" in m for m in chat_msgs))

        # Dirty checking : tick suivant identique -> 0 appel RPC
        before = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, before)

        # Revente tourelle -> suppression sur Whiteboard via remove
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_sell_turret(0)
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.turret_element_ids), 0)
        self.assertTrue(any(c[0] == "remove" for c in wb.service_calls))

    def test_req10_pygame_ui_phase3_controls(self) -> None:
        """REQ-10: Interface Pygame complète (âge+, sort+jauge, tourelles achat/revente, onglets)."""
        sys_agents = _wire_solo_vs_ai(MOCK_BUS)
        econ_p1: ClickEconomy = sys_agents["econ_p1"]
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        engine: GameEngine = sys_agents["engine"]

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 5000, "xp_bonus": 500}))
        for _ in range(34):
            MOCK_BUS.fire_timer(econ_p1)

        ui = ClickerUI(ctrl_p1)
        try:
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            # 1. Passage Âge 2 via bouton age_upgrade_rect
            res_age = ui.handle_click(ui.age_upgrade_rect.center)
            self.assertEqual(res_age, "age:age_2")
            self.assertEqual(ctrl_p1.get_resources_state()["age"], 2)
            # La bascule automatique sur Âge 2 affiche les 3 unités d'Âge 2
            self.assertEqual(
                [item_id for _r, _c, item_id in ui.troop_buttons],
                ["asterix", "panoramix", "obelix"],
            )

            # 2. Achat puis revente tourelle via Pygame UI
            cat_btn = next(r for r, tid in ui.turret_buy_buttons if tid == "catapulte_gauloise")
            self.assertEqual(ui.handle_click(cat_btn.center), "turret:catapulte_gauloise")
            self.assertEqual(engine.get_world_state_dict()["bases"]["p1"]["turrets"], ["catapulte_gauloise"])

            slot0_btn = ui.turret_slot_buttons[0][0]
            self.assertEqual(ui.handle_click(slot0_btn.center), "turret:sell:0")
            self.assertEqual(engine.get_world_state_dict()["bases"]["p1"]["turrets"], [])

            # 3. Déclenchement sort ultime via spell_rect + rendu complet
            res_spell = ui.handle_click(ui.spell_rect.center)
            self.assertEqual(res_spell, "spell:potion_magique")
            ui.update(0.016)
            ui.render()
        finally:
            ui.close()

    def test_req12_enemy_ai_profiles_and_solo_substitution(self) -> None:
        """REQ-12: EnemyAI remplace _P2 avec profils easy/medium/hard depuis config.json."""
        for diff in ("easy", "medium", "hard"):
            MOCK_BUS.reset()
            ClickEconomy._instances.clear()
            InputController._instances.clear()
            GameEngine._instances.clear()
            CentralDisplay._instances.clear()
            EnemyAI._instances.clear()

            sys_agents = _wire_solo_vs_ai(MOCK_BUS, difficulty=diff)
            ai: EnemyAI = sys_agents["ai"]
            engine: GameEngine = sys_agents["engine"]

            prof = self.cfg["ai_profiles"][diff]
            self.assertEqual(ai.clicks_per_sec, float(prof["clicks_per_sec"]))
            self.assertEqual(ai.decision_interval_sec, float(prof["decision_interval_sec"]))

            # Simuler 20 ticks IA (10s) + ticks moteur -> l'IA doit économiser, acheter/recruter et agir sur GameEngine
            for _ in range(20):
                MOCK_BUS.set_active_agent("EnemyAIAgent")
                MOCK_BUS.fire_timer(ai)
                MOCK_BUS.set_active_agent("GameEngineAgent")
                for _ in range(10):
                    MOCK_BUS.fire_timer(engine)

            self.assertGreater(ai.actions_emitted, 0)
            ws = engine.get_world_state_dict()
            self.assertEqual(ws["match_status"], "running")

        # Vérifier la réinitialisation sur reset_game
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        sys_agents["ctrl_p1"].emit_reset_game()
        self.assertEqual(ai.get_state_dict()["gold"], int(self.cfg["simulation"]["starting_gold"]))
        self.assertEqual(ai.get_state_dict()["age"], 1)


def _run_live_smoke_test(device: str, port: int) -> int:
    """Vérifie le démarrage réel du mode Solo (5 agents dont EnemyAIAgent)."""
    if importlib.util.find_spec("ingescape") is None:
        print("ERREUR: module `ingescape` non installé dans cet environnement.", file=sys.stderr)
        return 2

    procs = [
        subprocess.Popen(
            [sys.executable, str(CLICK_ECONOMY_DIR / "main.py"), "--port", str(port), "--device", device, "--player", "1", "--auto-map"]
        ),
        subprocess.Popen(
            [sys.executable, str(GAME_ENGINE_DIR / "main.py"), "--port", str(port), "--device", device, "--auto-map"]
        ),
        subprocess.Popen(
            [sys.executable, str(CENTRAL_DISPLAY_DIR / "main.py"), "--port", str(port), "--device", device, "--auto-map"]
        ),
        subprocess.Popen(
            [sys.executable, str(ENEMY_AI_DIR / "main.py"), "--port", str(port), "--device", device, "--difficulty", "medium", "--auto-map"]
        ),
        subprocess.Popen(
            [sys.executable, str(INPUT_CONTROLLER_DIR / "main.py"), "--port", str(port), "--device", device, "--player", "1", "--auto-map", "--headless"]
        ),
    ]
    try:
        time.sleep(2.5)
        for proc in procs:
            if proc.poll() is not None:
                print("ERREUR: un des agents Phase 3 s'est arrêté prématurément.", file=sys.stderr)
                return 1
        print("Smoke test live Ingescape Phase 3 OK (5 agents solo actifs).")
        return 0
    finally:
        for proc in reversed(procs):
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
