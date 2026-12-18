#!/usr/bin/env python3
# coding: utf-8

"""
Suite de tests V&V — Phase 2 (Moteur 1D, Whiteboard Central & Mini-map) — Clash of Clicks.

Exécution par défaut (bus Ingescape simulé en mémoire + Whiteboard simulé + Pygame headless) :
    python3 vv/scripts/test_phase2_combat.py -v

Exécution optionnelle contre de vrais agents Ingescape (si `ingescape` installé) :
    python3 vv/scripts/test_phase2_combat.py --live --device lo0 --port 5670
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


class MockWhiteboard:
    """Simulateur du Whiteboard natif Ingescape (services RPC et I/O)."""

    def __init__(self, bus: "MockIngescapeBus") -> None:
        self.bus = bus
        self.name = "Whiteboard"
        self.next_element_id = 1
        self.elements: dict[int, dict[str, Any]] = {}
        self.service_calls: list[tuple[str, tuple[Any, ...], str | None]] = []
        self.native_inputs: dict[str, Any] = {}
        self.labels_visible = True
        self.width = 1200
        self.height = 600
        self.force_next_action_fail = False

    def reset(self) -> None:
        self.next_element_id = 1
        self.elements.clear()
        self.service_calls.clear()
        self.native_inputs.clear()
        self.labels_visible = True
        self.width = 1200
        self.height = 600
        self.force_next_action_fail = False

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
        if service_name == "hideLabels":
            self.labels_visible = False
            return
        if service_name == "showLabels":
            self.labels_visible = True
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
            self.elements[eid] = {"service": service_name, "args": list(args)}
            self.bus.deliver_service_reply(
                self.name,
                caller_agent,
                "elementCreated",
                (eid,),
                token,
            )
            return

        if service_name in ("moveTo", "setStringProperty", "setDoubleProperty", "remove"):
            if self.force_next_action_fail:
                self.force_next_action_fail = False
                succeeded = False
            else:
                eid = int(args[0])
                succeeded = eid in self.elements
                if succeeded and service_name == "remove":
                    self.elements.pop(eid, None)
                elif succeeded and service_name == "moveTo":
                    self.elements[eid]["moved_to"] = (args[1], args[2])
                elif succeeded and service_name in ("setStringProperty", "setDoubleProperty"):
                    props = self.elements[eid].setdefault("props", {})
                    props[str(args[1])] = args[2]
            self.bus.deliver_service_reply(
                self.name,
                caller_agent,
                "actionResult",
                (succeeded,),
                token,
            )


class MockIngescapeBus(types.ModuleType):
    """Simulateur du bus Ingescape (PUB/SUB, mappings, timers, événements, services RPC)."""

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
        self.active_agent: str = "DefaultAgent"
        self.started: bool = False
        self.agent_classes: dict[str, str] = {}
        self.inputs: dict[str, dict[str, int]] = {}
        self.outputs: dict[str, dict[str, int]] = {}
        self.observers: dict[tuple[str, str], tuple[Callable[..., Any], Any]] = {}
        self.agent_event_observers: dict[str, tuple[Callable[..., Any], Any]] = {}
        self.services: dict[tuple[str, str], tuple[Callable[..., Any], Any]] = {}
        self.service_args: dict[tuple[str, str], list[tuple[str, int]]] = {}
        self.mappings: list[tuple[str, str, str, str]] = []
        self.timers: dict[int, tuple[int, int, Callable[..., Any], Any]] = {}
        self.next_timer_id: int = 1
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
                if dest_agent == "Whiteboard":
                    self.whiteboard.receive_native_input(dest_input, value)
                    continue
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

    def output_set_int(self, name: str, value: int) -> None:
        self._dispatch_output(name, self.INTEGER_T, int(value))

    def service_init(
        self, name: str, callback: Callable[..., Any], my_data: Any
    ) -> None:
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
if "--live" not in sys.argv:
    sys.modules["ingescape"] = MOCK_BUS

sys.path.insert(0, str(CLICK_ECONOMY_DIR))
sys.path.insert(0, str(INPUT_CONTROLLER_DIR))
sys.path.insert(0, str(GAME_ENGINE_DIR))
sys.path.insert(0, str(CENTRAL_DISPLAY_DIR))

from ClickEconomy import ClickEconomy  # noqa: E402
from InputController import InputController  # noqa: E402
from GameEngine import GameEngine  # noqa: E402
from CentralDisplay import CentralDisplay  # noqa: E402
from ui import ClickerUI  # noqa: E402


def _load_config() -> dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _wire_full_phase2_system(bus: MockIngescapeBus) -> dict[str, Any]:
    """Instancie et câble P1, P2, GameEngine, CentralDisplay et Whiteboard simulé."""
    players: dict[int, tuple[ClickEconomy, InputController]] = {}

    for pid in (1, 2):
        # En production P1 et P2 tournent dans des processus distincts ;
        # en test in-memory on vide le cache Singleton entre P1 et P2.
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        econ_name = f"ClickEconomyAgent_P{pid}"
        input_name = f"InputControllerAgent_P{pid}"

        bus.agent_set_name(econ_name)
        bus.definition_set_class("ClickEconomy")
        econ = ClickEconomy(player_id=pid, config_path=CONFIG_PATH)
        bus.input_create("click_farm", bus.IMPULSION_T, None)
        bus.observe_input("click_farm", lambda _t, _n, _vt, _v, obj: obj.on_click_farm(), econ)
        bus.input_create("action_request", bus.STRING_T, None)
        bus.observe_input("action_request", lambda _t, _n, _vt, val, obj: obj.on_action_request(val), econ)
        bus.input_create("kill_reward", bus.STRING_T, None)
        bus.observe_input("kill_reward", lambda _t, _n, _vt, val, obj: obj.on_kill_reward(val), econ)
        bus.input_create("reset_game", bus.IMPULSION_T, None)
        bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), econ)
        bus.output_create("resources_state", bus.STRING_T, None)
        bus.output_create("validated_action", bus.STRING_T, None)

        bus.agent_set_name(input_name)
        bus.definition_set_class("InputController")
        ctrl = InputController(player_id=pid, config_path=CONFIG_PATH)
        bus.input_create("resources_state", bus.STRING_T, None)
        bus.observe_input("resources_state", lambda _t, _n, _vt, val, obj: obj.on_resources_state(val), ctrl)
        bus.input_create("world_state", bus.STRING_T, None)
        bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), ctrl)
        bus.output_create("click_farm", bus.IMPULSION_T, None)
        bus.output_create("action_request", bus.STRING_T, None)
        bus.output_create("reset_game", bus.IMPULSION_T, None)
        bus.observe_agent_events(lambda ev, _u, name, _d, obj: obj.on_agent_event(ev, name), ctrl)

        players[pid] = (econ, ctrl)

    # GameEngineAgent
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
    bus.observe_agent_events(
        lambda ev, _u, _n, _d, obj: obj.publish_world_state() if ev == bus.AGENT_KNOWS_US else None,
        engine,
    )
    bus.timer_start(engine.engine_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), engine)

    # CentralDisplayAgent
    bus.agent_set_name("CentralDisplayAgent")
    bus.definition_set_class("CentralDisplay")
    display = CentralDisplay(config_path=CONFIG_PATH)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), display)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), display)
    bus.input_create("whiteboardWidth", bus.INTEGER_T, None)
    bus.observe_input("whiteboardWidth", lambda _t, _n, _vt, val, obj: obj.on_whiteboard_width(val), display)
    bus.input_create("whiteboardHeight", bus.INTEGER_T, None)
    bus.observe_input("whiteboardHeight", lambda _t, _n, _vt, val, obj: obj.on_whiteboard_height(val), display)
    bus.input_create("lastAction", bus.STRING_T, None)
    bus.observe_input("lastAction", lambda _t, _n, _vt, val, obj: obj.on_last_action(val), display)
    bus.input_create("ui_error", bus.STRING_T, None)
    bus.observe_input("ui_error", lambda _t, _n, _vt, val, obj: obj.on_ui_error(val), display)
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

    # Mappings complets Phase 2
    for pid in (1, 2):
        # En production P1 et P2 tournent dans des processus distincts ;
        # en test in-memory on vide le cache Singleton entre P1 et P2.
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        econ_name = f"ClickEconomyAgent_P{pid}"
        input_name = f"InputControllerAgent_P{pid}"
        bus.agent_set_name(econ_name)
        bus.mapping_add("click_farm", input_name, "click_farm")
        bus.mapping_add("action_request", input_name, "action_request")
        bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
        bus.mapping_add("reset_game", "InputControllerAgent_P2", "reset_game")
        bus.mapping_add("kill_reward", "GameEngineAgent", f"kill_reward_p{pid}")

        bus.agent_set_name(input_name)
        bus.mapping_add("resources_state", econ_name, "resources_state")
        bus.mapping_add("world_state", "GameEngineAgent", "world_state")

    bus.agent_set_name("GameEngineAgent")
    bus.mapping_add("validated_action_p1", "ClickEconomyAgent_P1", "validated_action")
    bus.mapping_add("validated_action_p2", "ClickEconomyAgent_P2", "validated_action")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
    bus.mapping_add("reset_game", "InputControllerAgent_P2", "reset_game")

    bus.agent_set_name("CentralDisplayAgent")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
    bus.mapping_add("reset_game", "InputControllerAgent_P2", "reset_game")
    bus.mapping_add("whiteboardWidth", "Whiteboard", "whiteboardWidth")
    bus.mapping_add("whiteboardHeight", "Whiteboard", "whiteboardHeight")
    bus.mapping_add("lastAction", "Whiteboard", "lastAction")
    bus.mapping_add("ui_error", "Whiteboard", "ui_error")

    bus.agent_set_name("Whiteboard")
    bus.mapping_add("title", "CentralDisplayAgent", "title")
    bus.mapping_add("backgroundColor", "CentralDisplayAgent", "backgroundColor")
    bus.mapping_add("chatMessage", "CentralDisplayAgent", "chatMessage")
    bus.mapping_add("labelsVisible", "CentralDisplayAgent", "labelsVisible")
    bus.mapping_add("clear", "CentralDisplayAgent", "clear")

    # Publications initiales + connexion Whiteboard
    for pid in (1, 2):
        bus.set_active_agent(f"ClickEconomyAgent_P{pid}")
        players[pid][0].publish_resources_state()
    bus.set_active_agent("GameEngineAgent")
    engine.publish_world_state()
    bus.trigger_agent_event("CentralDisplayAgent", bus.AGENT_KNOWS_US, "Whiteboard")

    return {
        "econ_p1": players[1][0],
        "ctrl_p1": players[1][1],
        "econ_p2": players[2][0],
        "ctrl_p2": players[2][1],
        "engine": engine,
        "display": display,
    }


class TestPhase2CombatVV(unittest.TestCase):
    """Tests V&V vérifiant REQ-01, REQ-02, REQ-06..REQ-11 de la Phase 2."""

    def setUp(self) -> None:
        MOCK_BUS.reset()
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        GameEngine._instances.clear()
        CentralDisplay._instances.clear()
        self.cfg = _load_config()

    def tearDown(self) -> None:
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        GameEngine._instances.clear()
        CentralDisplay._instances.clear()

    def test_req01_zero_cross_imports_and_cli_defaults(self) -> None:
        """REQ-01: Zéro import croisé entre agents et conformité au gabarit main.py."""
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
        }
        folders = [
            (GAME_ENGINE_DIR, all_agent_pkgs - {"game_engine", "GameEngine"}),
            (CENTRAL_DISPLAY_DIR, all_agent_pkgs - {"central_display", "CentralDisplay"}),
            (INPUT_CONTROLLER_DIR, all_agent_pkgs - {"input_controller", "InputController"}),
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

        for main_path in (
            GAME_ENGINE_DIR / "main.py",
            CENTRAL_DISPLAY_DIR / "main.py",
            INPUT_CONTROLLER_DIR / "main.py",
        ):
            src = main_path.read_text(encoding="utf-8")
            self.assertIn("port = 5670", src)
            self.assertIn("--device", src)
            self.assertIn("--port", src)
            self.assertIn("--name", src)
            self.assertIn("signal.SIGINT", src)
            self.assertIn("igs.timer_start", src)

    def test_req02_platform_igssystem_phase2(self) -> None:
        """REQ-02: Validité complète de platform/clash_of_clicks.igssystem (classes, agents, liens)."""
        data = json.loads(PLATFORM_PATH.read_text(encoding="utf-8"))
        classes = {c["className"]: c for c in data["library"]["classes"]}
        self.assertTrue(
            {"ClickEconomy", "InputController", "GameEngine", "CentralDisplay", "Whiteboard"}.issubset(
                classes.keys()
            )
        )

        ge_def = classes["GameEngine"]["definition"]
        self.assertEqual(
            {io["name"] for io in ge_def["inputs"]},
            {"validated_action_p1", "validated_action_p2", "reset_game", "game_paused"},
        )
        self.assertEqual(
            {io["name"] for io in ge_def["outputs"]},
            {"world_state", "kill_reward_p1", "kill_reward_p2"},
        )

        cd_def = classes["CentralDisplay"]["definition"]
        self.assertEqual(
            {io["name"] for io in cd_def["inputs"]},
            {
                "world_state",
                "reset_game",
                "whiteboardWidth",
                "whiteboardHeight",
                "lastAction",
                "ui_error",
                "player_chat",
            },
        )
        self.assertEqual(
            {io["name"] for io in cd_def["outputs"]},
            {"title", "backgroundColor", "chatMessage", "labelsVisible", "clear"},
        )
        self.assertEqual(
            {srv["name"] for srv in cd_def["services"]},
            {"elementCreated", "actionResult", "getWhiteboardSizeResult"},
        )

        view = data["systemViews"][0]
        children_by_uuid = {c["uuid"]: c for c in view["children"]}
        classes_by_uuid = {c["uuid"]: c for c in data["library"]["classes"]}
        agent_names = {c["name"] for c in view["children"]}
        self.assertTrue(
            {
                "InputControllerAgent_P1",
                "ClickEconomyAgent_P1",
                "InputControllerAgent_P2",
                "ClickEconomyAgent_P2",
                "GameEngineAgent",
                "CentralDisplayAgent",
                "Whiteboard",
            }.issubset(agent_names)
        )
        self.assertGreaterEqual(len(view["links"]["others"]), 30)

        for link in view["links"]["others"]:
            src_agent = children_by_uuid[link["source"]]
            dst_agent = children_by_uuid[link["destination"]]
            src_cls = classes_by_uuid[src_agent["class"]]["definition"]
            dst_cls = classes_by_uuid[dst_agent["class"]]["definition"]
            self.assertIn(link["sourceIO"]["name"], {o["name"] for o in src_cls["outputs"]})
            self.assertIn(link["destinationIO"]["name"], {i["name"] for i in dst_cls["inputs"]})

    def test_req06_spawn_movement_collision_and_combat(self) -> None:
        """REQ-06: Cadence 33 ms (30 Hz), spawn, déplacement 1D, anti-traversée, portée et plafond unités."""
        sys_agents = _wire_full_phase2_system(MOCK_BUS)
        engine: GameEngine = sys_agents["engine"]
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        ctrl_p2: InputController = sys_agents["ctrl_p2"]
        econ_p1: ClickEconomy = sys_agents["econ_p1"]
        econ_p2: ClickEconomy = sys_agents["econ_p2"]

        self.assertEqual(engine.engine_tick_ms, int(self.cfg["simulation"]["engine_tick_ms"]))
        self.assertEqual(engine.engine_tick_ms, 33)
        self.assertEqual(engine.get_world_state_dict()["match_status"], "waiting")

        # Créditer de l'Or aux deux joueurs et spawner Vélociraptor P1 (portée 26) vs Dilophosaure P2 (portée 150)
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 1000, "xp_bonus": 0}))
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P2")
        econ_p2.on_kill_reward(json.dumps({"gold_bonus": 1000, "xp_bonus": 0}))

        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_action_request("troop", "velociraptor")
        MOCK_BUS.set_active_agent("InputControllerAgent_P2")
        ctrl_p2.emit_action_request("troop", "dilophosaure")

        ws = engine.get_world_state_dict()
        self.assertEqual(ws["match_status"], "running")
        self.assertEqual(len(ws["units"]), 2)
        u1, u2 = ws["units"]
        self.assertEqual((u1["owner"], u1["x"]), (1, 0.0))
        self.assertEqual((u2["owner"], u2["x"]), (2, 1.0))

        # Faire avancer 450 ticks (22.5s) et vérifier qu'ils ne se traversent pas
        MOCK_BUS.set_active_agent("GameEngineAgent")
        archer_entered_combat = False
        for _ in range(450):
            MOCK_BUS.fire_timer(engine)
            cur = engine.get_world_state_dict()["units"]
            p1_units = [u for u in cur if u["owner"] == 1]
            p2_units = [u for u in cur if u["owner"] == 2]
            if p1_units and p2_units:
                self.assertLessEqual(p1_units[0]["x"], p2_units[0]["x"])
                if p2_units[0]["state"] == "attacking" and p1_units[0]["state"] == "moving":
                    # L'archer (portée 140) tire avant que le barbare (portée 25) n'arrive au corps à corps
                    archer_entered_combat = True
            if not p1_units or not p2_units:
                break

        self.assertTrue(archer_entered_combat)

        # Vérifier le plafond max_units_per_player (25)
        engine.on_reset_game()
        for _ in range(30):
            engine.on_validated_action(
                1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"})
            )
        self.assertEqual(
            len(engine.get_world_state_dict()["units"]),
            int(self.cfg["simulation"]["max_units_per_player"]),
        )

    def test_req07_kill_reward_closed_loop(self) -> None:
        """REQ-07: Élimination d'unité -> kill_reward_p1/p2 -> crédit Or + XP sur ClickEconomy."""
        sys_agents = _wire_full_phase2_system(MOCK_BUS)
        engine: GameEngine = sys_agents["engine"]
        econ_p1: ClickEconomy = sys_agents["econ_p1"]

        gold_before = econ_p1.get_state_dict()["gold"]
        xp_before = econ_p1.get_state_dict()["xp"]

        MOCK_BUS.set_active_agent("GameEngineAgent")
        # 3 vélociraptors P1 contre 1 dilophosaure P2 (le dilophosaure meurt rapidement)
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "dilophosaure"}))

        MOCK_BUS.events_log.clear()
        for _ in range(500):
            MOCK_BUS.fire_timer(engine)
            if econ_p1.get_state_dict()["xp"] > xp_before:
                break

        dilo_cfg = next(u for u in self.cfg["units"] if u["id"] == "dilophosaure")
        self.assertEqual(
            econ_p1.get_state_dict()["gold"],
            gold_before + int(dilo_cfg["kill_reward_gold"]),
        )
        self.assertEqual(
            econ_p1.get_state_dict()["xp"],
            xp_before + int(dilo_cfg["kill_reward_xp"]),
        )

    def test_req08_hdv_victory_and_global_reset(self) -> None:
        """REQ-08: Destruction HDV -> p1_win, blocage post-victoire, et reset_game global."""
        sys_agents = _wire_full_phase2_system(MOCK_BUS)
        engine: GameEngine = sys_agents["engine"]
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        econ_p1: ClickEconomy = sys_agents["econ_p1"]
        display: CentralDisplay = sys_agents["display"]

        # P1 clique pour modifier l'économie puis spawner des barbares
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_click_farm()
        self.assertEqual(econ_p1.get_state_dict()["gold"], 51)

        MOCK_BUS.set_active_agent("GameEngineAgent")
        for _ in range(6):
            engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))

        # Simuler jusqu'à destruction de l'HDV P2
        for _ in range(1800):
            MOCK_BUS.fire_timer(engine)
            if engine.match_status == "p1_win":
                break

        ws_end = engine.get_world_state_dict()
        self.assertEqual(ws_end["match_status"], "p1_win")
        self.assertEqual(ws_end["bases"]["p2"]["hp"], 0)
        self.assertGreater(ws_end["bases"]["p1"]["hp"], 0)

        # Action post-victoire ignorée
        self.assertFalse(
            engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        )

        # Reset global depuis P1
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_reset_game()

        ws_reset = engine.get_world_state_dict()
        self.assertEqual(ws_reset["match_status"], "waiting")
        self.assertEqual(ws_reset["bases"]["p1"]["hp"], 1000)
        self.assertEqual(ws_reset["bases"]["p2"]["hp"], 1000)
        self.assertEqual(ws_reset["units"], [])
        self.assertEqual(econ_p1.get_state_dict()["gold"], int(self.cfg["simulation"]["starting_gold"]))
        self.assertEqual(display.static_element_ids, {})
        self.assertGreaterEqual(len(MOCK_BUS.whiteboard.native_inputs.get("clear", [])), 1)

    def test_req09_whiteboard_integration_and_dirty_checking(self) -> None:
        """REQ-09: Whiteboard services + I/O natifs + adaptation taille + dirty checking 15 FPS."""
        sys_agents = _wire_full_phase2_system(MOCK_BUS)
        engine: GameEngine = sys_agents["engine"]
        display: CentralDisplay = sys_agents["display"]
        wb = MOCK_BUS.whiteboard

        self.assertEqual(display.whiteboard_fps, 15)
        self.assertTrue(display.whiteboard_connected)
        self.assertIn("Clash of Clicks", wb.native_inputs["title"][0])
        self.assertEqual(wb.native_inputs["labelsVisible"][0], False)
        self.assertFalse(wb.labels_visible)

        # Premier tick de rendu : création de la scène statique (bases, ligne, barres PV, bannière)
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)

        # Deuxième et troisième ticks sans changement -> 0 appel RPC (dirty checking strict)
        updates_after_init = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, updates_after_init)
        self.assertGreaterEqual(display.noop_ticks, 2)

        # Spawn d'une unité et déplacement -> addShape puis moveTo + chatMessage sur événement
        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "dilophosaure"}))

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.unit_element_ids), 1)
        self.assertIn("Le combat commence !", wb.native_inputs.get("chatMessage", []))

        # Avancer la simulation pour déplacer l'archer -> moveTo appelé
        MOCK_BUS.set_active_agent("GameEngineAgent")
        for _ in range(10):
            MOCK_BUS.fire_timer(engine)

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        move_calls = [c for c in wb.service_calls if c[0] == "moveTo"]
        self.assertGreaterEqual(len(move_calls), 1)

        # Adaptation dynamique whiteboardWidth / whiteboardHeight
        MOCK_BUS.set_active_agent("Whiteboard")
        MOCK_BUS._dispatch_output("whiteboardWidth", MOCK_BUS.INTEGER_T, 1600)
        MOCK_BUS._dispatch_output("whiteboardHeight", MOCK_BUS.INTEGER_T, 800)
        self.assertEqual(display.whiteboard_width, 1600)
        self.assertEqual(display.whiteboard_height, 800)
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(display.unit_element_ids), 1)

    def test_req10_pygame_minimap_and_age1_troop_buttons(self) -> None:
        """REQ-10: Bandeau Mini-map en haut de l'UI Pygame et 3 boutons d'unités Âge 1."""
        sys_agents = _wire_full_phase2_system(MOCK_BUS)
        ctrl_p1: InputController = sys_agents["ctrl_p1"]
        engine: GameEngine = sys_agents["engine"]

        ui = ClickerUI(ctrl_p1)
        try:
            self.assertLess(ui.minimap_rect.y, ui.chest_rect.y)
            self.assertEqual(len(ui.troop_buttons), 3)
            self.assertEqual(
                [item_id for _r, _c, item_id in ui.troop_buttons],
                ["velociraptor", "dilophosaure", "trex"],
            )

            # Clic sur Vélociraptor (coût 30 <= 50 Or initial)
            rap_rect = ui.troop_buttons[0][0]
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            action = ui.handle_click(rap_rect.center)
            self.assertEqual(action, "troop:velociraptor")
            self.assertEqual(ctrl_p1.get_resources_state()["gold"], 20)

            # GameEngine a spawné l'unité et InputController a reçu world_state
            ws = ctrl_p1.get_world_state()
            self.assertEqual(ws["match_status"], "running")
            self.assertEqual(len(ws["units"]), 1)
            self.assertEqual(ws["units"][0]["type"], "velociraptor")

            # Avancer et effectuer le rendu Pygame complet sans erreur
            MOCK_BUS.set_active_agent("GameEngineAgent")
            for _ in range(5):
                MOCK_BUS.fire_timer(engine)
            ui.update(0.016)
            ui.render()
        finally:
            ui.close()

    def test_req11_whiteboard_hot_restart_and_action_result_recovery(self) -> None:
        """REQ-11: Reconnexion Whiteboard à chaud, reprise actionResult(False) et ui_error."""
        sys_agents = _wire_full_phase2_system(MOCK_BUS)
        engine: GameEngine = sys_agents["engine"]
        display: CentralDisplay = sys_agents["display"]
        wb = MOCK_BUS.whiteboard

        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(display.unit_element_ids), 1)

        # 1. Reprise sur actionResult(False) -> clear + clean_ids + reconstruction au tick suivant
        wb.force_next_action_fail = True
        MOCK_BUS.set_active_agent("GameEngineAgent")
        MOCK_BUS.fire_timer(engine)
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.static_element_ids, {})

        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(display.unit_element_ids), 1)

        # 2. Reprise sur ui_error natif du Whiteboard
        MOCK_BUS.set_active_agent("Whiteboard")
        MOCK_BUS._dispatch_output("ui_error", MOCK_BUS.STRING_T, "Unknown elementId")
        self.assertEqual(display.last_ui_error, "Unknown elementId")
        self.assertEqual(display.static_element_ids, {})

        # 3. Arrêt puis redémarrage à chaud du Whiteboard (AGENT_EXITED -> AGENT_KNOWS_US)
        MOCK_BUS.trigger_agent_event("CentralDisplayAgent", MOCK_BUS.AGENT_EXITED, "Whiteboard")
        self.assertFalse(display.whiteboard_connected)
        MOCK_BUS.trigger_agent_event("CentralDisplayAgent", MOCK_BUS.AGENT_KNOWS_US, "Whiteboard")
        self.assertTrue(display.whiteboard_connected)

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(display.unit_element_ids), 1)


def _run_live_smoke_test(device: str, port: int) -> int:
    """Vérifie le démarrage réel des agents Phase 2 si `ingescape` est installé."""
    if importlib.util.find_spec("ingescape") is None:
        print("ERREUR: module `ingescape` non installé dans cet environnement.", file=sys.stderr)
        return 2

    procs = [
        subprocess.Popen(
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
        ),
        subprocess.Popen(
            [
                sys.executable,
                str(CLICK_ECONOMY_DIR / "main.py"),
                "--port",
                str(port),
                "--device",
                device,
                "--player",
                "2",
                "--auto-map",
            ]
        ),
        subprocess.Popen(
            [
                sys.executable,
                str(GAME_ENGINE_DIR / "main.py"),
                "--port",
                str(port),
                "--device",
                device,
                "--auto-map",
            ]
        ),
        subprocess.Popen(
            [
                sys.executable,
                str(CENTRAL_DISPLAY_DIR / "main.py"),
                "--port",
                str(port),
                "--device",
                device,
                "--auto-map",
            ]
        ),
        subprocess.Popen(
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
        ),
    ]
    try:
        time.sleep(2.5)
        for proc in procs:
            if proc.poll() is not None:
                print("ERREUR: un des agents Phase 2 s'est arrêté prématurément.", file=sys.stderr)
                return 1
        print("Smoke test live Ingescape Phase 2 OK (5 agents actifs).")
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
