#!/usr/bin/env python3
# coding: utf-8

"""
Suite de tests V&V — Phase 4 (Intégration finale, Tolérance aux pannes & Livraison) — Clash of Clicks.

Exécution par défaut (bus Ingescape simulé en mémoire + Whiteboard simulé + Pygame headless) :
    python3 vv/scripts/test_phase4_robustness.py -v

Exécution optionnelle contre de vrais agents Ingescape (redémarrage à chaud d'agents) :
    python3 vv/scripts/test_phase4_robustness.py --live --device lo0 --port 5670
"""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
import signal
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
REQUIREMENTS_PATH = ROOT_DIR / "docs" / "REQUIREMENTS.md"
TRACEABILITY_PATH = ROOT_DIR / "vv" / "traceability.md"
SCRIPTS_DIR = ROOT_DIR / "scripts"

CLICK_ECONOMY_DIR = ROOT_DIR / "agents" / "click_economy"
INPUT_CONTROLLER_DIR = ROOT_DIR / "agents" / "input_controller"
GAME_ENGINE_DIR = ROOT_DIR / "agents" / "game_engine"
CENTRAL_DISPLAY_DIR = ROOT_DIR / "agents" / "central_display"
ENEMY_AI_DIR = ROOT_DIR / "agents" / "enemy_ai"


class MockWhiteboard:
    """Simulateur du Whiteboard natif Ingescape avec gestion d'arrêt/redémarrage."""

    def __init__(self, bus: "MockIngescapeBus") -> None:
        self.bus = bus
        self.name = "Whiteboard"
        self.next_element_id = 1
        self.elements: dict[int, dict[str, Any]] = {}
        self.service_calls: list[tuple[str, tuple[Any, ...], str | None]] = []
        self.native_inputs: dict[str, list[Any]] = {}
        self.width = 1200
        self.height = 600
        self.online = True

    def reset(self) -> None:
        self.next_element_id = 1
        self.elements.clear()
        self.service_calls.clear()
        self.native_inputs.clear()
        self.online = True

    def crash(self) -> None:
        self.online = False
        self.elements.clear()

    def restart(self) -> None:
        self.online = True
        self.elements.clear()

    def receive_native_input(self, input_name: str, value: Any) -> None:
        if not self.online:
            return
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
        if not self.online:
            return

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
            self.elements[eid] = {
                "service": service_name,
                "args": list(args),
                "token": token,
            }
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
    """Simulateur du bus Ingescape (PUB/SUB, timers, RPC, déconnexion d'agents)."""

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
        self.offline_agents: set[str] = set()
        self.whiteboard.reset()

    def set_active_agent(self, name: str) -> None:
        self.active_agent = name

    def mark_agent_offline(self, name: str) -> None:
        self.offline_agents.add(name)

    def mark_agent_online(self, name: str) -> None:
        self.offline_agents.discard(name)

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
                if dest_agent in self.offline_agents:
                    continue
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


def _register_click_economy(bus: MockIngescapeBus, player_id: int) -> ClickEconomy:
    name = f"ClickEconomyAgent_P{player_id}"
    bus.agent_set_name(name)
    bus.definition_set_class("ClickEconomy")
    ClickEconomy._instances.clear()
    econ = ClickEconomy(player_id=player_id, config_path=CONFIG_PATH)
    bus.input_create("click_farm", bus.IMPULSION_T, None)
    bus.observe_input("click_farm", lambda _t, _n, _vt, _v, obj: obj.on_click_farm(), econ)
    bus.input_create("action_request", bus.STRING_T, None)
    bus.observe_input("action_request", lambda _t, _n, _vt, val, obj: obj.on_action_request(val), econ)
    bus.input_create("kill_reward", bus.STRING_T, None)
    bus.observe_input("kill_reward", lambda _t, _n, _vt, val, obj: obj.on_kill_reward(val), econ)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), econ)
    bus.input_create("game_paused", bus.BOOL_T, False)
    bus.observe_input("game_paused", lambda _t, _n, _vt, val, obj: obj.on_game_paused(val), econ)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), econ)
    bus.output_create("resources_state", bus.STRING_T, None)
    bus.output_create("validated_action", bus.STRING_T, None)
    bus.observe_agent_events(
        lambda ev, _u, _n, _d, obj: obj.publish_resources_state() if ev == bus.AGENT_KNOWS_US else None,
        econ,
    )
    bus.timer_start(econ.economy_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), econ)
    return econ


def _register_input_controller(bus: MockIngescapeBus, player_id: int) -> InputController:
    name = f"InputControllerAgent_P{player_id}"
    bus.agent_set_name(name)
    bus.definition_set_class("InputController")
    InputController._instances.clear()
    ctrl = InputController(player_id=player_id, config_path=CONFIG_PATH)
    bus.input_create("resources_state", bus.STRING_T, None)
    bus.observe_input("resources_state", lambda _t, _n, _vt, val, obj: obj.on_resources_state(val), ctrl)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), ctrl)
    bus.output_create("click_farm", bus.IMPULSION_T, None)
    bus.output_create("action_request", bus.STRING_T, None)
    bus.output_create("reset_game", bus.IMPULSION_T, None)
    bus.output_create("game_paused", bus.BOOL_T, False)
    bus.output_create("player_chat", bus.STRING_T, None)
    bus.observe_agent_events(lambda ev, _u, pname, _d, obj: obj.on_agent_event(ev, pname), ctrl)
    return ctrl


def _register_enemy_ai(bus: MockIngescapeBus, difficulty: str = "medium") -> EnemyAI:
    bus.agent_set_name("EnemyAIAgent")
    bus.definition_set_class("EnemyAI")
    EnemyAI._instances.clear()
    ai = EnemyAI(difficulty=difficulty, config_path=CONFIG_PATH)
    bus.input_create("world_state", bus.STRING_T, None)
    bus.observe_input("world_state", lambda _t, _n, _vt, val, obj: obj.on_world_state(val), ai)
    bus.input_create("kill_reward", bus.STRING_T, None)
    bus.observe_input("kill_reward", lambda _t, _n, _vt, val, obj: obj.on_kill_reward(val), ai)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), ai)
    bus.input_create("game_paused", bus.BOOL_T, False)
    bus.observe_input("game_paused", lambda _t, _n, _vt, val, obj: obj.on_game_paused(val), ai)
    bus.output_create("validated_action", bus.STRING_T, None)
    bus.output_create("resources_state", bus.STRING_T, None)
    bus.observe_agent_events(
        lambda ev, _u, _n, _d, obj: obj.publish_resources_state() if ev == bus.AGENT_KNOWS_US else None,
        ai,
    )
    bus.timer_start(ai.ai_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), ai)
    return ai


def _wire_solo_system(bus: MockIngescapeBus, difficulty: str = "medium") -> dict[str, Any]:
    econ_p1 = _register_click_economy(bus, player_id=1)
    ctrl_p1 = _register_input_controller(bus, player_id=1)
    ai = _register_enemy_ai(bus, difficulty=difficulty)

    bus.agent_set_name("GameEngineAgent")
    bus.definition_set_class("GameEngine")
    engine = GameEngine(config_path=CONFIG_PATH)
    bus.input_create("validated_action_p1", bus.STRING_T, None)
    bus.observe_input("validated_action_p1", lambda _t, _n, _vt, val, obj: obj.on_validated_action(1, val), engine)
    bus.input_create("validated_action_p2", bus.STRING_T, None)
    bus.observe_input("validated_action_p2", lambda _t, _n, _vt, val, obj: obj.on_validated_action(2, val), engine)
    bus.input_create("reset_game", bus.IMPULSION_T, None)
    bus.observe_input("reset_game", lambda _t, _n, _vt, _v, obj: obj.on_reset_game(), engine)
    bus.input_create("game_paused", bus.BOOL_T, False)
    bus.observe_input("game_paused", lambda _t, _n, _vt, val, obj: obj.on_game_paused(val), engine)
    bus.output_create("world_state", bus.STRING_T, None)
    bus.output_create("kill_reward_p1", bus.STRING_T, None)
    bus.output_create("kill_reward_p2", bus.STRING_T, None)
    bus.observe_agent_events(
        lambda ev, _u, _n, _d, obj: obj.publish_world_state() if ev == bus.AGENT_KNOWS_US else None,
        engine,
    )
    bus.timer_start(engine.engine_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), engine)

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
    bus.input_create("player_chat", bus.STRING_T, None)
    bus.observe_input("player_chat", lambda _t, _n, _vt, val, obj: obj.on_player_chat(val), display)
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
    bus.observe_agent_events(lambda ev, _u, pname, _d, obj: obj.on_agent_event(ev, pname), display)
    bus.timer_start(display.render_tick_ms, 0, lambda _tid, obj: obj.timer_timeout(), display)

    # Mappings Solo
    bus.agent_set_name("ClickEconomyAgent_P1")
    bus.mapping_add("click_farm", "InputControllerAgent_P1", "click_farm")
    bus.mapping_add("action_request", "InputControllerAgent_P1", "action_request")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
    bus.mapping_add("game_paused", "InputControllerAgent_P1", "game_paused")
    bus.mapping_add("kill_reward", "GameEngineAgent", "kill_reward_p1")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")

    bus.agent_set_name("InputControllerAgent_P1")
    bus.mapping_add("resources_state", "ClickEconomyAgent_P1", "resources_state")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")

    bus.agent_set_name("EnemyAIAgent")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")
    bus.mapping_add("kill_reward", "GameEngineAgent", "kill_reward_p2")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
    bus.mapping_add("game_paused", "InputControllerAgent_P1", "game_paused")

    bus.agent_set_name("GameEngineAgent")
    bus.mapping_add("validated_action_p1", "ClickEconomyAgent_P1", "validated_action")
    bus.mapping_add("validated_action_p2", "EnemyAIAgent", "validated_action")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
    bus.mapping_add("game_paused", "InputControllerAgent_P1", "game_paused")

    bus.agent_set_name("CentralDisplayAgent")
    bus.mapping_add("world_state", "GameEngineAgent", "world_state")
    bus.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
    bus.mapping_add("whiteboardWidth", "Whiteboard", "whiteboardWidth")
    bus.mapping_add("whiteboardHeight", "Whiteboard", "whiteboardHeight")
    bus.mapping_add("lastAction", "Whiteboard", "lastAction")
    bus.mapping_add("ui_error", "Whiteboard", "ui_error")
    bus.mapping_add("player_chat", "InputControllerAgent_P1", "player_chat")
    bus.mapping_add("player_chat", "InputControllerAgent_P2", "player_chat")

    bus.agent_set_name("Whiteboard")
    bus.mapping_add("title", "CentralDisplayAgent", "title")
    bus.mapping_add("backgroundColor", "CentralDisplayAgent", "backgroundColor")
    bus.mapping_add("chatMessage", "CentralDisplayAgent", "chatMessage")
    bus.mapping_add("labelsVisible", "CentralDisplayAgent", "labelsVisible")
    bus.mapping_add("clear", "CentralDisplayAgent", "clear")

    # Initialisations & connexion Whiteboard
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


class TestPhase4RobustnessVV(unittest.TestCase):
    """Tests V&V Phase 4 : fin de partie, tolérance aux pannes, scripts et traçabilité."""

    def setUp(self) -> None:
        MOCK_BUS.reset()
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        GameEngine._instances.clear()
        CentralDisplay._instances.clear()
        EnemyAI._instances.clear()
        with CONFIG_PATH.open("r", encoding="utf-8") as handle:
            self.cfg = json.load(handle)

    def tearDown(self) -> None:
        ClickEconomy._instances.clear()
        InputController._instances.clear()
        GameEngine._instances.clear()
        CentralDisplay._instances.clear()
        EnemyAI._instances.clear()

    def test_req01_zero_cross_imports_and_launch_scripts(self) -> None:
        """REQ-01: Zéro import croisé et validité des scripts launch_solo.sh / launch_1v1.sh."""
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

        for script_name in (
            "launch_solo.sh",
            "launch_1v1.sh",
            "launch_p1_host.sh",
            "launch_p2_remote.sh",
        ):
            script_path = SCRIPTS_DIR / script_name
            self.assertTrue(script_path.exists(), f"{script_name} manquant")
            self.assertTrue(os.access(script_path, os.X_OK), f"{script_name} non exécutable")
            src = script_path.read_text(encoding="utf-8")
            self.assertIn('DEVICE="en0"', src)
            self.assertIn('PORT="5670"', src)
            self.assertIn("--device", src)
            self.assertIn("--port", src)
            self.assertIn("--broker", src)
            self.assertIn("SIGINT", src)
            self.assertIn("trap ", src)
            if script_name == "launch_p1_host.sh":
                self.assertIn("game_engine/main.py", src)
                self.assertIn("central_display/main.py", src)
                self.assertIn("click_economy/main.py", src)
                self.assertIn("input_controller/main.py", src)
                self.assertIn("--player 1", src)
                self.assertIn("--broker-host", src)
                self.assertNotIn("enemy_ai/main.py", src)
                self.assertNotIn("--player 2", src)
            elif script_name == "launch_p2_remote.sh":
                self.assertIn("click_economy/main.py", src)
                self.assertIn("input_controller/main.py", src)
                self.assertIn("--player 2", src)
                self.assertNotIn("game_engine/main.py", src)
                self.assertNotIn("central_display/main.py", src)
                self.assertNotIn("enemy_ai/main.py", src)

            res = subprocess.run(
                ["bash", "-n", str(script_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"bash -n échoué sur {script_name}: {res.stderr}")

    def test_req08_full_match_victory_stats_reset_and_replay(self) -> None:
        """REQ-08: Boucle complète jusqu'à victoire, stats de match, reset_game sans fuite et rejeu."""
        agents = _wire_solo_system(MOCK_BUS, difficulty="easy")
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        ai: EnemyAI = agents["ai"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        wb = MOCK_BUS.whiteboard

        ui = ClickerUI(ctrl_p1)
        try:
            # 1. Récolte active + combat initial + passage Âge 2
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            for _ in range(10):
                ui.handle_click(ui.chest_rect.center)
            self.assertEqual(ctrl_p1.total_clicks, 10)

            # Simuler primes de combat pour accélérer le passage d'âge et l'assaut final
            MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
            econ_p1.on_kill_reward(json.dumps({"gold_bonus": 2500, "xp_bonus": 200}))

            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            self.assertEqual(ui.handle_click(ui.age_upgrade_rect.center), "age:age_2")
            for _ in range(4):
                ctrl_p1.emit_action_request("troop", "obelix")
            for _ in range(3):
                ctrl_p1.emit_action_request("troop", "asterix")

            # Faire tourner la simulation complète (GameEngine + EnemyAI + CentralDisplay) jusqu'à p1_win
            for step_idx in range(2200):
                if step_idx % 10 == 0:
                    MOCK_BUS.set_active_agent("EnemyAIAgent")
                    MOCK_BUS.fire_timer(ai)
                MOCK_BUS.set_active_agent("GameEngineAgent")
                MOCK_BUS.fire_timer(engine)
                if step_idx % 2 == 0:
                    MOCK_BUS.set_active_agent("CentralDisplayAgent")
                    MOCK_BUS.fire_timer(display)
                if engine.match_status == "p1_win":
                    break

            self.assertEqual(engine.match_status, "p1_win")

            # Tick final d'affichage pour poser le panneau de statistiques SUMMARY:*
            MOCK_BUS.set_active_agent("CentralDisplayAgent")
            MOCK_BUS.fire_timer(display)
            self.assertEqual(len(display.summary_element_ids), 4)

            # Dirty checking sur le panneau de fin de match
            before_rpc = display.rpc_updates_sent
            MOCK_BUS.fire_timer(display)
            self.assertEqual(display.rpc_updates_sent, before_rpc)

            # Vérifier les 4 statistiques de match (temps, clics, troupes, âge atteint)
            ws_end = engine.get_world_state_dict()
            stats = ws_end["match_stats"]
            self.assertGreater(stats["elapsed_sec"], 0)
            self.assertGreaterEqual(stats["p1"]["clicks"], 10)
            self.assertGreaterEqual(stats["p1"]["troops_deployed"], 7)
            self.assertEqual(stats["p1"]["age_reached"], 2)

            summary = ctrl_p1.get_match_summary()
            self.assertTrue(summary["is_finished"])
            self.assertTrue(summary["is_victory"])
            self.assertEqual(summary["winner"], 1)
            self.assertGreater(summary["elapsed_sec"], 0)
            self.assertGreaterEqual(summary["total_clicks"], 10)
            self.assertGreaterEqual(summary["troops_deployed"], 7)
            self.assertEqual(summary["age_reached"], 2)

            chat_msgs = wb.native_inputs.get("chatMessage", [])
            self.assertTrue(
                any("FIN DE MATCH" in m and "clics" in m and "troupes" in m and "Âge 2" in m for m in chat_msgs)
            )

            # Rendu Pygame de l'overlay de victoire sans erreur
            ui.update(0.016)
            ui.render()

            # 2. Reset via le bouton "Rejouer (Reset)" de l'overlay de fin de partie
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            self.assertEqual(ui.handle_click(ui.play_again_rect.center), "reset_game")

            # Tous les 5 agents doivent être réinitialisés proprement
            self.assertEqual(econ_p1.get_state_dict()["gold"], int(self.cfg["simulation"]["starting_gold"]))
            self.assertEqual(econ_p1.get_state_dict()["xp"], 0)
            self.assertEqual(econ_p1.get_state_dict()["age"], 1)
            self.assertEqual(econ_p1.get_state_dict()["total_clicks"], 0)
            self.assertEqual(econ_p1.get_state_dict()["troops_deployed"], 0)

            self.assertEqual(ai.get_state_dict()["gold"], int(self.cfg["simulation"]["starting_gold"]))
            self.assertEqual(ai.get_state_dict()["age"], 1)
            self.assertEqual(ai.get_state_dict()["total_clicks"], 0)
            self.assertEqual(ai.get_state_dict()["troops_deployed"], 0)

            ws_reset = engine.get_world_state_dict()
            self.assertEqual(ws_reset["match_status"], "waiting")
            self.assertEqual(ws_reset["elapsed_sec"], 0)
            self.assertEqual(ws_reset["units"], [])
            self.assertEqual(ws_reset["bases"]["p1"]["age"], 1)
            self.assertEqual(ws_reset["bases"]["p2"]["age"], 1)
            self.assertEqual(ws_reset["match_stats"]["p1"]["clicks"], 0)
            self.assertEqual(ws_reset["match_stats"]["p1"]["troops_deployed"], 0)

            self.assertEqual(ctrl_p1.total_clicks, 0)
            self.assertEqual(ctrl_p1.troops_deployed, 0)
            self.assertFalse(ctrl_p1.get_match_summary()["is_finished"])

            # Zéro fuite sur le Whiteboard après reset_game
            self.assertEqual(display.total_tracked_elements, 0)
            self.assertEqual(display.summary_element_ids, {})
            self.assertEqual(wb.elements, {})

            # Callback tardif post-reset -> doit être supprimé immédiatement (anti-fuite)
            display.element_created(9999, "UNIT:u-stale")
            display.element_created(10000, "SUMMARY:BG")
            self.assertEqual(display.total_tracked_elements, 0)

            # Reconstruction propre au tick suivant (4 décor illustré ou 12 repli + 10 statiques + 2 badges d'âge)
            MOCK_BUS.set_active_agent("CentralDisplayAgent")
            MOCK_BUS.fire_timer(display)
            expected_decor = 4 if display.using_illustrated_bg else 12
            self.assertEqual(len(display.decor_element_ids), expected_decor)
            self.assertEqual(len(display.static_element_ids), 10)
            self.assertEqual(len(display.age_badge_element_ids), 2)
            self.assertEqual(display.summary_element_ids, {})
            self.assertEqual(len(wb.elements), display.total_tracked_elements)

            # 3. Rejouabilité : démarrer une 2e partie immédiatement
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            ctrl_p1.emit_click_farm()
            ctrl_p1.emit_action_request("troop", "velociraptor")
            self.assertEqual(engine.match_status, "running")
            self.assertEqual(len(engine.get_world_state_dict()["units"]), 1)
        finally:
            ui.close()

    def test_req11_whiteboard_hot_disconnect_and_reconnect(self) -> None:
        """REQ-11: Coupure à chaud du Whiteboard (AGENT_EXITED -> clean_ids -> AGENT_KNOWS_US)."""
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        wb = MOCK_BUS.whiteboard

        # Mettre en place une scène riche (Âge 2, tourelle, sort, unités)
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 2000, "xp_bonus": 300}))
        for _ in range(35):
            MOCK_BUS.fire_timer(econ_p1)

        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_upgrade_age()
        ctrl_p1.emit_buy_turret("catapulte_gauloise", slot=0)
        ctrl_p1.emit_cast_spell()
        ctrl_p1.emit_action_request("troop", "asterix")
        ctrl_p1.emit_action_request("troop", "panoramix")

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(display.turret_element_ids), 1)
        self.assertEqual(len(display.spell_element_ids), 1)
        self.assertEqual(len(display.unit_element_ids), 2)

        # Coupure brutale du Whiteboard (arrêt processus)
        wb.crash()
        MOCK_BUS.trigger_agent_event("CentralDisplayAgent", MOCK_BUS.AGENT_EXITED, "Whiteboard")
        self.assertFalse(display.whiteboard_connected)
        self.assertEqual(display.total_tracked_elements, 0)

        # La simulation continue sans bloquer pendant l'absence du Whiteboard
        for _ in range(10):
            MOCK_BUS.set_active_agent("GameEngineAgent")
            MOCK_BUS.fire_timer(engine)
            MOCK_BUS.set_active_agent("CentralDisplayAgent")
            MOCK_BUS.fire_timer(display)
        self.assertEqual(engine.match_status, "running")
        self.assertEqual(display.total_tracked_elements, 0)

        # Redémarrage à chaud du Whiteboard
        wb.restart()
        MOCK_BUS.trigger_agent_event("CentralDisplayAgent", MOCK_BUS.AGENT_KNOWS_US, "Whiteboard")
        self.assertTrue(display.whiteboard_connected)

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(display.age_badge_element_ids), 2)
        self.assertEqual(len(display.turret_element_ids), 1)
        self.assertEqual(len(display.unit_element_ids), 2)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # Vérifier que le dirty checking reste efficace juste après reconstruction
        before_rpc = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, before_rpc)

    def test_req11_enemy_ai_stop_and_restart_mid_game(self) -> None:
        """REQ-11: Arrêt et relance de EnemyAIAgent en pleine partie sans bloquer GameEngine."""
        agents = _wire_solo_system(MOCK_BUS, difficulty="hard")
        ai: EnemyAI = agents["ai"]
        engine: GameEngine = agents["engine"]

        # Démarrer le match : l'IA accumule de l'or et agit
        MOCK_BUS.set_active_agent("EnemyAIAgent")
        for _ in range(15):
            MOCK_BUS.fire_timer(ai)
        self.assertGreater(ai.actions_emitted, 0)
        self.assertEqual(engine.match_status, "running")

        # Simuler une avancée de P2 (Âge 2 + tourelle) avant coupure de EnemyAIAgent
        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "age", "item_id": "age_2"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "turret", "item_id": "catapulte_gauloise", "slot": 0}))

        # Arrêt brutal de EnemyAIAgent
        MOCK_BUS.mark_agent_offline("EnemyAIAgent")
        MOCK_BUS.trigger_agent_event("GameEngineAgent", MOCK_BUS.AGENT_EXITED, "EnemyAIAgent")

        # GameEngine continue sa boucle 50 ms sans blocage pendant 40 ticks (2s)
        elapsed_before = engine.get_world_state_dict()["elapsed_sec"]
        MOCK_BUS.set_active_agent("GameEngineAgent")
        for _ in range(40):
            MOCK_BUS.fire_timer(engine)
        elapsed_after = engine.get_world_state_dict()["elapsed_sec"]
        self.assertGreater(elapsed_after, elapsed_before)

        # Relance d'une nouvelle instance EnemyAIAgent en pleine partie
        MOCK_BUS.mark_agent_online("EnemyAIAgent")
        new_ai = _register_enemy_ai(MOCK_BUS, difficulty="hard")
        MOCK_BUS.trigger_agent_event("GameEngineAgent", MOCK_BUS.AGENT_KNOWS_US, "EnemyAIAgent")
        MOCK_BUS.trigger_agent_event("EnemyAIAgent", MOCK_BUS.AGENT_KNOWS_US, "GameEngineAgent")

        # Vérifier resynchronisation de l'âge et des 3 slots tourelles P2 sur la nouvelle instance
        self.assertEqual(new_ai.get_state_dict()["age"], 2)
        self.assertEqual(new_ai.get_state_dict()["turrets"], ["catapulte_gauloise", "", ""])

        # La nouvelle IA reprend ses déploiements normalement
        for _ in range(15):
            MOCK_BUS.set_active_agent("EnemyAIAgent")
            MOCK_BUS.fire_timer(new_ai)
        self.assertGreater(new_ai.actions_emitted, 0)

    def test_req11_input_controller_stop_and_restart_mid_game(self) -> None:
        """REQ-11: Arrêt et relance d'un InputController en pleine partie sans blocage."""
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]

        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        for _ in range(25):
            ctrl_p1.emit_click_farm()
        ctrl_p1.emit_action_request("building", "mine_or_1")
        ctrl_p1.emit_action_request("troop", "velociraptor")
        self.assertEqual(engine.match_status, "running")

        # Coupure de InputControllerAgent_P1
        MOCK_BUS.mark_agent_offline("InputControllerAgent_P1")
        MOCK_BUS.trigger_agent_event("ClickEconomyAgent_P1", MOCK_BUS.AGENT_EXITED, "InputControllerAgent_P1")
        MOCK_BUS.trigger_agent_event("GameEngineAgent", MOCK_BUS.AGENT_EXITED, "InputControllerAgent_P1")

        # ClickEconomy (récolte passive) et GameEngine (combat 1D) continuent normalement
        for _ in range(5):
            MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
            MOCK_BUS.fire_timer(econ_p1)
        for _ in range(20):
            MOCK_BUS.set_active_agent("GameEngineAgent")
            MOCK_BUS.fire_timer(engine)

        expected_gold = econ_p1.get_state_dict()["gold"]
        self.assertGreater(expected_gold, 5)

        # Relance de InputControllerAgent_P1
        MOCK_BUS.mark_agent_online("InputControllerAgent_P1")
        new_ctrl = _register_input_controller(MOCK_BUS, player_id=1)
        MOCK_BUS.trigger_agent_event("ClickEconomyAgent_P1", MOCK_BUS.AGENT_KNOWS_US, "InputControllerAgent_P1")
        MOCK_BUS.trigger_agent_event("GameEngineAgent", MOCK_BUS.AGENT_KNOWS_US, "InputControllerAgent_P1")
        MOCK_BUS.trigger_agent_event("InputControllerAgent_P1", MOCK_BUS.AGENT_KNOWS_US, "ClickEconomyAgent_P1")
        MOCK_BUS.trigger_agent_event("InputControllerAgent_P1", MOCK_BUS.AGENT_KNOWS_US, "GameEngineAgent")

        # Resynchronisation complète et reprise des clics
        self.assertTrue(new_ctrl.has_synced)
        self.assertEqual(new_ctrl.get_resources_state()["gold"], expected_gold)
        self.assertEqual(new_ctrl.total_clicks, 25)
        self.assertEqual(new_ctrl.troops_deployed, 1)
        self.assertEqual(new_ctrl.get_world_state()["match_status"], "running")

        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        new_ctrl.emit_click_farm()
        self.assertEqual(econ_p1.get_state_dict()["gold"], expected_gold + 1)

    def test_req02_traceability_100_percent_and_repo_size(self) -> None:
        """REQ-02 & Livraison: 100 % des exigences tracées/validées et taille dépôt < 250 Mo."""
        req_text = REQUIREMENTS_PATH.read_text(encoding="utf-8")
        req_ids = sorted(set(re.findall(r"REQ-\d+", req_text)))
        self.assertEqual(len(req_ids), 12)

        trace_text = TRACEABILITY_PATH.read_text(encoding="utf-8")
        for req_id in req_ids:
            pattern = rf"^\|\s*`{req_id}`\s*\|.*\|\s*Validé"
            self.assertRegex(
                trace_text,
                re.compile(pattern, re.MULTILINE),
                f"{req_id} non tracée comme Validé dans vv/traceability.md",
            )

        self.assertIn("test_phase4_robustness.py", trace_text)

        # Vérification plateforme .igssystem intacte
        igssystem = json.loads(PLATFORM_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(igssystem["library"]["classes"]), 6)
        self.assertEqual(len(igssystem["systemViews"][0]["children"]), 8)
        self.assertEqual(len(igssystem["systemViews"][0]["links"]["others"]), 45)

        # Vérification taille dépôt < 250 Mo
        total_bytes = sum(
            p.stat().st_size
            for p in ROOT_DIR.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        )
        self.assertLess(total_bytes, 250 * 1024 * 1024)

    def test_polish_village_menu_audio_and_whiteboard(self) -> None:
        """Polish UX/Gameplay: piste musicale MP3 réelle [M], menu 1J/2J LAN, Mon Village et Whiteboard."""
        import audio as audio_mod

        music_path = audio_mod.find_music_track()
        self.assertIsNotNone(music_path)
        assert music_path is not None
        self.assertTrue(music_path.is_file())
        self.assertEqual(music_path.name, "01. Age of War - Theme Song.mp3")
        self.assertGreater(music_path.stat().st_size, 1024 * 1024)
        self.assertFalse(hasattr(audio_mod, "generate_epic_loop_wav"))
        self.assertFalse(hasattr(audio_mod, "generate_theme_wav"))

        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        wb = MOCK_BUS.whiteboard

        ui = ClickerUI(ctrl_p1, show_menu=True, port=5670, device="en0", enable_audio=False)
        try:
            self.assertTrue(ui.show_menu)
            ui.render()

            # Sélection difficulté & lancement Solo
            hard_rect = next(r for r, d in ui.menu_difficulty_buttons if d == "hard")
            self.assertEqual(ui.handle_click(hard_rect.center), "menu:difficulty:hard")
            self.assertEqual(ui.selected_difficulty, "hard")
            self.assertEqual(ui.handle_click(ui.menu_solo_btn_rect.center), "menu:start_solo:hard")
            self.assertFalse(ui.show_menu)
            self.assertEqual(ui.selected_mode, "solo")

            # Bouton Mute [M]
            self.assertFalse(ui.is_muted)
            self.assertEqual(ui.handle_click(ui.mute_rect.center), "toggle_mute")
            self.assertTrue(ui.is_muted)
            self.assertEqual(ui.handle_click(ui.mute_rect.center), "toggle_mute")
            self.assertFalse(ui.is_muted)

            # Réouvrir le menu et passer en mode 2J LAN
            self.assertEqual(ui.handle_click(ui.menu_btn_rect.center), "open_menu")
            self.assertTrue(ui.show_menu)
            self.assertEqual(ui.handle_click(ui.menu_lan_btn_rect.center), "menu:start_lan")
            self.assertFalse(ui.show_menu)
            self.assertEqual(ui.selected_mode, "lan")

            # Achat de bâtiments de farm + passage des 5 âges pour tester le rendu Mon Village
            MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
            econ_p1.on_kill_reward(json.dumps({"gold_bonus": 50000, "xp_bonus": 5000}))
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            for _ in range(4):
                ctrl_p1.emit_upgrade_age()
            for b_cfg in self.cfg["farm_buildings"]:
                for _ in range(3):
                    ctrl_p1.emit_action_request("building", b_cfg["id"])

            ui.update(0.25)
            ui.render()

            # Whiteboard : unités distinctes + mini-barres PV + dirty checking
            ctrl_p1.emit_action_request("troop", "aragorn")
            ctrl_p1.emit_action_request("troop", "legolas")
            MOCK_BUS.set_active_agent("CentralDisplayAgent")
            MOCK_BUS.fire_timer(display)
            expected_decor = 4 if display.using_illustrated_bg else 12
            self.assertEqual(len(display.decor_element_ids), expected_decor)
            self.assertEqual(len(display.unit_element_ids), 2)
            self.assertEqual(len(display.unit_hp_element_ids), 2)
            self.assertEqual(len(wb.elements), display.total_tracked_elements)

            before_rpc = display.rpc_updates_sent
            MOCK_BUS.fire_timer(display)
            self.assertEqual(display.rpc_updates_sent, before_rpc)

            # Reset nettoie tout sans fuite
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            ctrl_p1.emit_reset_game()
            self.assertEqual(display.total_tracked_elements, 0)
            self.assertEqual(wb.elements, {})
        finally:
            ui.close()

    def test_polish_25d_sprites_and_whiteboard_fallback(self) -> None:
        """Sprites 2.5D PNG, rendu addImage sur Whiteboard avec dirty checking et repli addShape."""
        sprites_dir = ROOT_DIR / "assets" / "sprites"
        png_files = list(sprites_dir.glob("*.png"))
        self.assertEqual(len(png_files), 144)
        for p in png_files:
            self.assertTrue(p.read_bytes().startswith(b"\x89PNG"))

        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        display: CentralDisplay = agents["display"]
        display.set_hybrid_canvas(False)
        wb = MOCK_BUS.whiteboard

        self.assertTrue(display.using_sprites)
        self.assertEqual(display.loaded_sprite_count, 144)

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 5000, "xp_bonus": 500}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_buy_turret("tour_jurassic", slot=0)
        ctrl_p1.emit_action_request("troop", "velociraptor")

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        add_image_calls = [c for c in wb.service_calls if c[0] == "addImage"]
        # 1 décor de fond + 2 HDV + 1 tourelle + 1 barbare = 5 appels addImage
        self.assertEqual(len(add_image_calls), 5)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # Dirty checking strict en mode sprite
        before = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, before)

        # Passage d'âge met à jour le sprite de l'HDV via remove + addImage
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_upgrade_age()
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertGreater(len([c for c in wb.service_calls if c[0] == "addImage"]), 4)

        # Erreur image Whiteboard -> repli automatique sur formes géométriques (addShape)
        wb.service_calls.clear()
        MOCK_BUS.set_active_agent("Whiteboard")
        MOCK_BUS._dispatch_output("ui_error", MOCK_BUS.STRING_T, "addImage base64 failed")
        self.assertFalse(display.using_sprites)
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual([c for c in wb.service_calls if c[0] == "addImage"], [])
        self.assertGreater(len([c for c in wb.service_calls if c[0] == "addShape"]), 0)

    def test_polish_auto_pause_on_menu(self) -> None:
        """Pause automatique sur le menu d'accueil et reprise au lancement / réouverture."""
        agents = _wire_solo_system(MOCK_BUS, difficulty="hard")
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        ai: EnemyAI = agents["ai"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]

        # Préparer un bâtiment passif et une unité pour vérifier le gel complet
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 500, "xp_bonus": 0}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_action_request("building", "mine_or_1")
        ctrl_p1.emit_action_request("troop", "velociraptor")
        self.assertFalse(engine.paused)

        # Ouverture avec show_menu=True -> pause automatique
        ui = ClickerUI(ctrl_p1, show_menu=True, port=5670, device="en0", enable_audio=False)
        try:
            self.assertTrue(ui.show_menu)
            self.assertTrue(engine.paused)
            self.assertTrue(econ_p1.paused)
            self.assertTrue(ai.paused)

            gold_frozen = econ_p1.get_state_dict()["gold"]
            unit_x_frozen = engine.get_world_state_dict()["units"][0]["x"]
            ai_actions_frozen = ai.actions_emitted

            for _ in range(10):
                MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
                MOCK_BUS.fire_timer(econ_p1)
                MOCK_BUS.set_active_agent("EnemyAIAgent")
                MOCK_BUS.fire_timer(ai)
                MOCK_BUS.set_active_agent("GameEngineAgent")
                MOCK_BUS.fire_timer(engine)

            self.assertEqual(econ_p1.get_state_dict()["gold"], gold_frozen)
            self.assertEqual(engine.get_world_state_dict()["units"][0]["x"], unit_x_frozen)
            self.assertEqual(ai.actions_emitted, ai_actions_frozen)
            self.assertEqual(engine.get_world_state_dict()["elapsed_sec"], 0)

            MOCK_BUS.set_active_agent("CentralDisplayAgent")
            MOCK_BUS.fire_timer(display)

            # Lancement 1J depuis le menu -> reprise normale
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            ui.handle_click(ui.menu_solo_btn_rect.center)
            self.assertFalse(ui.show_menu)
            self.assertFalse(engine.paused)
            self.assertFalse(econ_p1.paused)
            self.assertFalse(ai.paused)

            for _ in range(25):
                MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
                MOCK_BUS.fire_timer(econ_p1)
                MOCK_BUS.set_active_agent("GameEngineAgent")
                MOCK_BUS.fire_timer(engine)

            self.assertGreater(econ_p1.get_state_dict()["gold"], gold_frozen)
            self.assertGreater(engine.get_world_state_dict()["units"][0]["x"], unit_x_frozen)

            # Réouverture du menu en cours de partie -> remise en pause
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            ui.handle_click(ui.menu_btn_rect.center)
            self.assertTrue(ui.show_menu)
            self.assertTrue(engine.paused)

            # Lancement 2J LAN -> reprise
            ui.handle_click(ui.menu_lan_btn_rect.center)
            self.assertFalse(ui.show_menu)
            self.assertFalse(engine.paused)
        finally:
            ui.close()

    def test_polish_procedural_sfx_and_mute_sync(self) -> None:
        """Effets sonores MP3 réels (toutes catégories SFX) et synchronisation avec le bouton Mute [M]."""
        import audio as audio_mod
        from audio import SFX_NAMES, resolve_sfx_paths

        self.assertFalse(hasattr(audio_mod, "generate_sfx_wav"))
        for name in SFX_NAMES:
            paths = resolve_sfx_paths(name)
            self.assertGreaterEqual(len(paths), 1, f"Aucun MP3 résolu pour {name}")
            for p in paths:
                self.assertTrue(p.is_file(), f"Fichier MP3 manquant : {p}")
                self.assertEqual(p.suffix.lower(), ".mp3")
                self.assertGreater(p.stat().st_size, 1024)

        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]

        ui = ClickerUI(ctrl_p1, show_menu=False, port=5670, device="en0", enable_audio=False)
        try:
            # Initialiser le snapshot audio
            ui.update(0.016)

            # 1. Clic coffre & achat troupe
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            ui.handle_click(ui.chest_rect.center)
            ui.handle_click(ui.troop_buttons[0][0].center)
            self.assertIn("click", ui.sfx_history)
            self.assertIn("buy", ui.sfx_history)

            # 2. Déploiement ennemi + dégâts subis sur notre unité/HDV
            MOCK_BUS.set_active_agent("GameEngineAgent")
            engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
            ui.update(0.05)
            self.assertIn("enemy_deploy", ui.sfx_history)

            engine._bases[1].hp -= 50.0
            engine.publish_world_state()
            ui.update(0.05)
            self.assertIn("damage_taken", ui.sfx_history)

            # 2b. Attaques ciblées (archer, canon) & mort d'unité
            from GameEngine import ActiveAttack

            engine._attack_seq += 1
            engine._active_attacks.append(
                ActiveAttack(
                    attack_id=f"atk-{engine._attack_seq}",
                    attack_type="ranged",
                    owner=1,
                    source_x=0.2,
                    target_x=0.4,
                    style="arrow",
                )
            )
            engine._attack_seq += 1
            engine._active_attacks.append(
                ActiveAttack(
                    attack_id=f"atk-{engine._attack_seq}",
                    attack_type="turret_canon",
                    owner=1,
                    source_x=0.0,
                    target_x=0.3,
                    turret_slot=0,
                    style="menhir",
                )
            )
            engine.publish_world_state()
            ui.update(0.05)
            self.assertIn("attack_arrow", ui.sfx_history)
            self.assertIn("attack_cannon", ui.sfx_history)

            engine._units = []
            engine.publish_world_state()
            ui.update(0.05)
            self.assertIn("unit_death", ui.sfx_history)

            # 3. Passage d'âge + Sort ciblé (Éruption Volcanique)
            MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
            econ_p1.on_kill_reward(json.dumps({"gold_bonus": 5000, "xp_bonus": 500}))
            econ_p1._spell_charge = 1.0
            econ_p1.publish_resources_state()
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            ui.handle_click(ui.spell_rect.center)
            self.assertIn("spell_meteor", ui.sfx_history)
            ui.handle_click(ui.age_upgrade_rect.center)
            ui.update(0.05)
            self.assertIn("age_up", ui.sfx_history)

            # 4. Victoire
            MOCK_BUS.set_active_agent("GameEngineAgent")
            engine._bases[2].hp = 0.0
            engine.step(0.05)
            ui.update(0.05)
            self.assertIn("victory", ui.sfx_history)

            # 5. Mute [M] bloque les nouveaux SFX
            count_before = len(ui.sfx_history)
            ui.handle_click(ui.mute_rect.center)
            self.assertTrue(ui.is_muted)
            ui.handle_click(ui.chest_rect.center)
            self.assertEqual(len(ui.sfx_history), count_before)
        finally:
            ui.close()

    def test_v2_sprites_high_res_and_aspect_ratio(self) -> None:
        """Amélioration 1 : 144 sprites haute résolution (5 âges/fonds + fermes par âge) et ratio exact sans déformation."""
        import struct

        sprites_dir = ROOT_DIR / "assets" / "sprites"
        png_files = sorted(sprites_dir.glob("*.png"))
        self.assertEqual(len(png_files), 144)

        natural_sizes: dict[str, tuple[int, int]] = {}
        for p in png_files:
            raw = p.read_bytes()
            self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
            nat_w, nat_h = struct.unpack(">II", raw[16:24])
            natural_sizes[p.stem] = (nat_w, nat_h)
            if p.stem == "bg_battlefield" or p.stem.startswith("bg_age_"):
                self.assertEqual((nat_w, nat_h), (1440, 820))
            elif p.stem.startswith("hdv_"):
                self.assertEqual((nat_w, nat_h), (256, 304))
            elif p.stem.startswith("turret_"):
                self.assertEqual((nat_w, nat_h), (160, 160))
            elif p.stem.startswith("unit_"):
                self.assertEqual((nat_w, nat_h), (192, 224))
            elif p.stem.startswith("farm_"):
                self.assertEqual((nat_w, nat_h), (144, 144))
            elif p.stem.startswith("fx_"):
                self.assertGreaterEqual(nat_w, 48)
                self.assertGreaterEqual(nat_h, 48)

        for b_cfg in self.cfg["farm_buildings"]:
            bid = b_cfg["id"]
            for age_idx in range(1, 6):
                for pid in (1, 2):
                    self.assertIn(f"farm_{bid}_age_{age_idx}_p{pid}", natural_sizes)

        agents = _wire_solo_system(MOCK_BUS)
        ctrl_p1: InputController = agents["ctrl_p1"]
        econ_p1: ClickEconomy = agents["econ_p1"]
        display: CentralDisplay = agents["display"]
        display.set_hybrid_canvas(False)
        wb = MOCK_BUS.whiteboard

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 5000, "xp_bonus": 500}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_upgrade_age()
        ctrl_p1.emit_buy_turret("catapulte_gauloise", slot=0)
        ctrl_p1.emit_action_request("troop", "asterix")

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)

        add_imgs = [c for c in wb.service_calls if c[0] == "addImage"]
        self.assertEqual(len(add_imgs), 5)
        for _srv, args, tok in add_imgs:
            w_arg, h_arg = float(args[3]), float(args[4])
            if tok == "DECOR:BG_SCENE":
                self.assertEqual(
                    (w_arg, h_arg),
                    (float(display.whiteboard_width), float(display.whiteboard_height)),
                )
                continue
            if tok == "BASE_P1":
                nat_w, nat_h = natural_sizes["hdv_age_2_p1"]
            elif tok == "BASE_P2":
                nat_w, nat_h = natural_sizes["hdv_age_1_p2"]
            elif tok and tok.startswith("TURRET:"):
                nat_w, nat_h = natural_sizes["turret_catapulte_gauloise_p1"]
            else:
                nat_w, nat_h = natural_sizes["unit_asterix_p1"]
            self.assertAlmostEqual(w_arg / h_arg, nat_w / nat_h, places=2)

    def test_v2_attacks_exposure_and_whiteboard_animations(self) -> None:
        """Amélioration 2 : Attaques actives (melee/ranged/5 tourelles), animations Whiteboard et nettoyage."""
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        display.set_hybrid_canvas(False)
        wb = MOCK_BUS.whiteboard

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 50000, "xp_bonus": 8000}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        for _ in range(4):
            ctrl_p1.emit_upgrade_age()  # Âge 5

        ctrl_p1.emit_buy_turret("tour_jurassic", slot=0)
        ctrl_p1.emit_buy_turret("catapulte_gauloise", slot=1)
        ctrl_p1.emit_buy_turret("trebuchet_lotr", slot=2)

        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "troop", "item_id": "dilophosaure"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "obelix"}))
        engine._units[0].x = 200.0
        engine._units[1].x = 120.0
        engine._units[2].x = 215.0  # à portée des 3 tourelles P1, du velociraptor et du dilophosaure
        atk_types: set[str] = set()
        for _ in range(10):
            engine.step(0.05)
            ws = engine.get_world_state_dict()
            atk_types.update(a["type"] for a in ws["attacks"])
        self.assertTrue(
            {"melee", "ranged", "turret_archer", "turret_canon", "turret_mortier"}.issubset(atk_types)
        )

        # Remplacer slot 0 par turbolaser_sw et vérifier turret_enfer
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_sell_turret(0)
        ctrl_p1.emit_buy_turret("turbolaser_sw", slot=0)
        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.step(0.05)
        ws2 = engine.get_world_state_dict()
        self.assertIn("turret_enfer", {a["type"] for a in ws2["attacks"]})

        # Rendu Whiteboard des attaques + dirty checking strict + nettoyage à expiration
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertGreater(len(display.attack_element_ids), 0)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        before = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, before)

        # Purger les unités et avancer suffisamment pour que toutes les attaques expirent
        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine._units.clear()
        engine.step(1.0)
        self.assertEqual(engine.get_world_state_dict()["attacks"], [])
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.attack_element_ids, {})
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

    def test_v2_spells_audit_and_progressive_animations(self) -> None:
        """Amélioration 3 : Audit des sorts (J1 & J2, lane vide incluse) et animations progressives."""
        agents = _wire_solo_system(MOCK_BUS)
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        display.set_hybrid_canvas(False)
        wb = MOCK_BUS.whiteboard

        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.start_match()
        engine._bases[1].hp = 500.0
        engine._bases[2].hp = 500.0

        # 1. Lane vide : chaque sort J1/J2 doit avoir un effet réel (soin HDV ou dégâts HDV)
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "spell", "item_id": "potion_magique"}))
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "spell", "item_id": "foudre_gandalf"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "spell", "item_id": "eruption_volcan"}))
        engine.step(0.1)

        ws = engine.get_world_state_dict()
        self.assertEqual(len(ws["active_spells"]), 3)
        for sp in ws["active_spells"]:
            self.assertGreater(sp["progress"], 0.0)
            self.assertGreater(len(sp["target_xs"]), 0)
        self.assertLess(engine._bases[2].hp, 400.0)

        # Animations progressives sur Whiteboard (SPELL:* + SPELL_FX:*)
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(display.spell_element_ids), 3)
        self.assertGreater(len(display.spell_fx_element_ids), 0)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # Expiration complète -> suppression propre sans fuite
        MOCK_BUS.set_active_agent("GameEngineAgent")
        for _ in range(90):
            engine.step(0.05)
        self.assertEqual(engine.get_world_state_dict()["active_spells"], [])
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.spell_element_ids, {})
        self.assertEqual(display.spell_fx_element_ids, {})
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

    def test_v2_chat_upgrade_notifications_and_player_dialogue(self) -> None:
        """Amélioration 4 : Notifications d'upgrades (J1 & IA/J2) et dialogue Pygame -> player_chat -> Whiteboard."""
        agents = _wire_solo_system(MOCK_BUS, difficulty="hard")
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        ai: EnemyAI = agents["ai"]
        display: CentralDisplay = agents["display"]
        wb = MOCK_BUS.whiteboard

        # 1. Upgrades P1 (click_upgrade + farm_building + turret + age) -> chatMessage
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 5000, "xp_bonus": 500}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_action_request("click_upgrade", "pioche_bois")
        ctrl_p1.emit_action_request("building", "mine_or_1")
        ctrl_p1.emit_buy_turret("tour_jurassic", slot=0)
        ctrl_p1.emit_upgrade_age()

        # 2. Upgrades IA (J2) -> chatMessage
        MOCK_BUS.set_active_agent("EnemyAIAgent")
        ai._gold = 2000.0
        self.assertTrue(ai._try_buy_economy())

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        msgs = wb.native_inputs.get("chatMessage", [])
        self.assertTrue(any("[J1] a amélioré : Pioche en bois (niv. 1)" in m for m in msgs))
        self.assertTrue(any("[J1] a amélioré : Mine d'Or niv. 1 (niv. 1)" in m for m in msgs))
        self.assertTrue(any("[J1] a construit : Tour Électrique JP" in m for m in msgs))
        self.assertTrue(any("[J1] passe à l'Âge 2" in m for m in msgs))
        self.assertTrue(any("[J2] a amélioré :" in m for m in msgs))

        # 2b. Un événement kill ne doit pas spammer le chat Whiteboard
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        kill_label = "J1 élimine Vélociraptor (+15 Or, +12 XP)"
        display.on_world_state(
            json.dumps(
                {
                    "match_status": "running",
                    "bases": {"p1": {"hp": 1000, "max_hp": 1000, "age": 2}, "p2": {"hp": 1000, "max_hp": 1000, "age": 1}},
                    "units": [],
                    "events": [{"type": "kill", "player": 1, "label": kill_label}],
                }
            )
        )
        MOCK_BUS.fire_timer(display)
        self.assertNotIn(kill_label, wb.native_inputs.get("chatMessage", []))

        # 3. Dialogue joueur depuis UI Pygame (message rapide + saisie clavier + Entrée)
        ui = ClickerUI(ctrl_p1, show_menu=False, port=5670, device="en0", enable_audio=False)
        try:
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            q_rect, q_lbl = ui.quick_chat_buttons[0]
            self.assertEqual(ui.handle_click(q_rect.center), f"chat:quick:{q_lbl}")

            # Saisie clavier après focus sur la zone de chat
            self.assertEqual(ui.handle_click(ui.chat_input_rect.center), "chat:focus")
            self.assertTrue(ui.chat_focused)
            for ch in "Salut J2!":
                pygame_ev = __import__("pygame").event.Event(
                    __import__("pygame").KEYDOWN, key=ord(ch.lower()), unicode=ch
                )
                __import__("pygame").event.post(pygame_ev)
            ret_ev = __import__("pygame").event.Event(
                __import__("pygame").KEYDOWN, key=__import__("pygame").K_RETURN, unicode="\r"
            )
            __import__("pygame").event.post(ret_ev)
            ui.process_events()
            ui.render()

            msgs = wb.native_inputs.get("chatMessage", [])
            self.assertIn(f"[J1] {q_lbl}", msgs)
            self.assertIn("[J1] Salut J2!", msgs)
        finally:
            ui.close()

    def test_v2_audio_menu_settings_and_realtime_controls(self) -> None:
        """Amélioration 5 : Contrôles audio indépendants (Musique/SFX ON/OFF, volumes 0-100%, Mute [M])."""
        from audio import SFX_NAMES, resolve_sfx_paths

        self.assertIn("attack", SFX_NAMES)
        self.assertGreaterEqual(len(resolve_sfx_paths("attack")), 1)

        agents = _wire_solo_system(MOCK_BUS)
        ctrl_p1: InputController = agents["ctrl_p1"]
        ui = ClickerUI(ctrl_p1, show_menu=True, port=5670, device="en0", enable_audio=False)
        try:
            self.assertTrue(ui.show_menu)
            self.assertTrue(ui.music_enabled)
            self.assertTrue(ui.sfx_enabled)
            ui.render()

            # 1. Couper uniquement la musique, les SFX restent actifs
            self.assertEqual(ui.handle_click(ui.menu_music_toggle_rect.center), "menu:audio:music_toggle")
            self.assertFalse(ui.music_enabled)
            self.assertTrue(ui.sfx_enabled)
            count_sfx = len(ui.sfx_history)
            time.sleep(0.07)
            self.assertEqual(ui.handle_click(ui.menu_music_vol_up_rect.center), "menu:audio:music_vol_up")
            self.assertGreater(len(ui.sfx_history), count_sfx)

            # 2. Réglage volume Musique & SFX (- / + / slider)
            vol_before = ui.music_volume
            ui.handle_click(ui.menu_music_vol_down_rect.center)
            self.assertAlmostEqual(ui.music_volume, max(0.0, vol_before - 0.1), places=2)

            slider_mid_x = ui.menu_sfx_slider_rect.x + ui.menu_sfx_slider_rect.w // 2
            self.assertEqual(
                ui.handle_click((slider_mid_x, ui.menu_sfx_slider_rect.centery)),
                "menu:audio:sfx_slider",
            )
            self.assertAlmostEqual(ui.sfx_volume, 0.5, delta=0.05)

            # 3. Couper uniquement les SFX -> bloque play_sfx
            self.assertEqual(ui.handle_click(ui.menu_sfx_toggle_rect.center), "menu:audio:sfx_toggle")
            self.assertFalse(ui.sfx_enabled)
            count_blocked = len(ui.sfx_history)
            ui.handle_click(ui.menu_music_toggle_rect.center)  # click ne doit pas ajouter de SFX
            self.assertEqual(len(ui.sfx_history), count_blocked)
            self.assertTrue(ui.music_enabled)

            # 4. Mute global [M] fonctionne toujours indépendamment
            ui.handle_click(ui.mute_rect.center)
            self.assertTrue(ui.is_muted)
            ui.handle_click(ui.mute_rect.center)
            self.assertFalse(ui.is_muted)
            ui.render()
        finally:
            ui.close()

    def test_v3_whiteboard_enlarged_scale_farm_buildings_and_clean_text(self) -> None:
        """Passe v3 : Échelle agrandie, bâtiments de ressources sur Whiteboard et texte épuré."""
        agents = _wire_solo_system(MOCK_BUS, difficulty="hard")
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        ai: EnemyAI = agents["ai"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        display.set_hybrid_canvas(False)
        wb = MOCK_BUS.whiteboard

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 8000, "xp_bonus": 1000}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_upgrade_age()
        ctrl_p1.emit_action_request("building", "mine_or_1")
        ctrl_p1.emit_action_request("building", "ferme_clics")
        ctrl_p1.emit_buy_turret("catapulte_gauloise", slot=0)
        ctrl_p1.emit_action_request("troop", "velociraptor")

        # L'IA achète aussi des bâtiments de ressources côté J2
        MOCK_BUS.set_active_agent("EnemyAIAgent")
        for _ in range(8):
            ai._gold = 2000.0
            self.assertTrue(ai._try_buy_economy())

        ws = engine.get_world_state_dict()
        self.assertEqual(ws["bases"]["p1"]["buildings"].get("mine_or_1"), 1)
        self.assertEqual(ws["bases"]["p1"]["buildings"].get("ferme_clics"), 1)
        self.assertGreater(len(ws["bases"]["p2"]["buildings"]), 0)

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertGreaterEqual(len(display.farm_element_ids), 3)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # Vérifier l'agrandissement effectif des éléments addImage (proportionnel à 1200x600 puis pleine échelle 1440x820)
        add_imgs_by_tok = {c[2]: c[1] for c in wb.service_calls if c[0] == "addImage" and c[2]}
        self.assertGreaterEqual(float(add_imgs_by_tok["BASE_P1"][4]), 175.0)
        self.assertGreaterEqual(float(add_imgs_by_tok["TURRET:p1:0"][4]), 56.0)
        unit_img = next(v for k, v in add_imgs_by_tok.items() if k.startswith("UNIT:"))
        self.assertGreaterEqual(float(unit_img[4]), 50.0)
        farm_img = add_imgs_by_tok["FARM:p1:mine_or_1"]
        self.assertGreaterEqual(float(farm_img[4]), 50.0)

        # Vérifier texte épuré (aucun nom d'âge verbeux ni "COMBAT EN COURS" surchargé)
        hp_txt_eid = display.static_element_ids["HP_TXT_P1"]
        hp_txt_val = str(wb.elements[hp_txt_eid]["args"][0])
        self.assertNotIn("Campement", hp_txt_val)
        self.assertNotIn("Village", hp_txt_val)
        banner_eid = display.static_element_ids["BANNER"]
        banner_val = str(wb.elements[banner_eid]["args"][0])
        self.assertLessEqual(len(banner_val), 12)

        # Dirty checking strict avec bâtiments de farm affichés
        before = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, before)

        # Reset supprime proprement les bâtiments de farm sans fuite
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_reset_game()
        self.assertEqual(display.farm_element_ids, {})
        self.assertEqual(display.total_tracked_elements, 0)
        self.assertEqual(wb.elements, {})

    def test_v3_village_sprites_and_audio_playlist_variants(self) -> None:
        """Passe v3 : Sprites HD dans Mon Village, piste musicale MP3 réelle et variantes SFX MP3."""
        import audio as audio_mod
        from audio import SFX_NAMES, find_music_track, resolve_sfx_paths

        # 1. Piste musicale réelle Age of War (et aucune musique synthétisée)
        self.assertFalse(hasattr(audio_mod, "MUSIC_THEMES"))
        self.assertFalse(hasattr(audio_mod, "generate_theme_wav"))
        track = find_music_track()
        self.assertIsNotNone(track)
        assert track is not None
        self.assertEqual(track.name, "01. Age of War - Theme Song.mp3")

        # 2. Catégories multi-variantes résolvant vers plusieurs MP3 distincts
        for name in ("attack", "unit_death", "buy", "attack_cannon", "damage_taken"):
            self.assertIn(name, SFX_NAMES)
            paths = resolve_sfx_paths(name)
            self.assertGreaterEqual(len(paths), 2, f"Variantes insuffisantes pour {name}")
            self.assertEqual(len(set(paths)), len(paths))

        # 3. Mon Village UI charge les sprites HD et dessine tous les paliers sans erreur
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        ui = ClickerUI(ctrl_p1, show_menu=False, port=5670, device="en0", enable_audio=False)
        try:
            self.assertGreaterEqual(ui.loaded_village_sprites_count, 12)
            ui.render()
            MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
            econ_p1.on_kill_reward(json.dumps({"gold_bonus": 40000, "xp_bonus": 4000}))
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            for _ in range(4):
                ctrl_p1.emit_upgrade_age()
            for idx, b_cfg in enumerate(self.cfg["farm_buildings"]):
                for _ in range(1 + idx):
                    ctrl_p1.emit_action_request("building", b_cfg["id"])
            ui.update(0.35)
            ui.render()
        finally:
            ui.close()

    def test_v3_unit_cap_no_gold_loss_and_ui_guard(self) -> None:
        """v3 Amélioration 1 : Plafond d'unités bloqué en amont & remboursé sans perte d'or + garde UI."""
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]

        max_u = int(self.cfg["simulation"]["max_units_per_player"])
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 10000, "xp_bonus": 0}))

        ui = ClickerUI(ctrl_p1, show_menu=False, port=5670, device="en0", enable_audio=False)
        try:
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            for _ in range(max_u):
                ctrl_p1.emit_action_request("troop", "velociraptor")

            self.assertEqual(len(engine.get_world_state_dict()["units"]), max_u)
            self.assertEqual(ctrl_p1.get_army_status(), (max_u, max_u))
            gold_at_cap = float(ctrl_p1.get_resources_state()["gold"])

            # 1. Garde UI bloque clic et raccourci quand l'armée est pleine
            res_click = ui.handle_click(ui.troop_buttons[0][0].center)
            self.assertIsNone(res_click)
            self.assertEqual(float(ctrl_p1.get_resources_state()["gold"]), gold_at_cap)
            ui.render()

            # 2. Garde proactive ClickEconomy ne débite pas d'or au-delà du plafond
            ctrl_p1.emit_action_request("troop", "velociraptor")
            self.assertEqual(float(ctrl_p1.get_resources_state()["gold"]), gold_at_cap)
            self.assertIn("armée pleine", ctrl_p1.get_resources_state()["last_error"].lower())
            self.assertEqual(len(engine.get_world_state_dict()["units"]), max_u)

            # 3. Repli réactif : même si ClickEconomy laisse passer un spawn désynchronisé,
            # GameEngine rejette et rembourse intégralement via kill_reward(unit_cap_reached)
            with econ_p1._lock:
                econ_p1._active_unit_count = 0
            ctrl_p1.emit_action_request("troop", "velociraptor")
            self.assertEqual(float(ctrl_p1.get_resources_state()["gold"]), gold_at_cap)
            self.assertEqual(len(engine.get_world_state_dict()["units"]), max_u)
        finally:
            ui.close()

    def test_v3_whiteboard_canvas_farm_qty_and_fx_images(self) -> None:
        """v3 Améliorations 2, 3 & 4 : Toile 1440x820, badges xN fermes et FX addImage sans fuite."""
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        display.set_hybrid_canvas(False)
        wb = MOCK_BUS.whiteboard

        # La toile adopte la taille réelle reportée par le Whiteboard (1200x600 dans MockWhiteboard)
        self.assertEqual((display.whiteboard_width, display.whiteboard_height), (1200, 600))

        # Adaptation dynamique au-delà du minimum spacieux
        MOCK_BUS.set_active_agent("Whiteboard")
        MOCK_BUS._dispatch_output("whiteboardWidth", MOCK_BUS.INTEGER_T, 1680)
        MOCK_BUS._dispatch_output("whiteboardHeight", MOCK_BUS.INTEGER_T, 920)
        self.assertEqual((display.whiteboard_width, display.whiteboard_height), (1680, 920))

        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 40000, "xp_bonus": 5000}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        for _ in range(4):
            ctrl_p1.emit_upgrade_age()
        ctrl_p1.emit_action_request("building", "mine_or_1")
        ctrl_p1.emit_action_request("building", "mine_or_1")
        ctrl_p1.emit_action_request("building", "ferme_clics")
        ctrl_p1.emit_buy_turret("catapulte_gauloise", slot=0)
        ctrl_p1.emit_action_request("troop", "dilophosaure")
        ctrl_p1.emit_action_request("troop", "panoramix")

        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "spell", "item_id": "etoile_mort"}))
        for u in engine._units:
            if u.owner == 2:
                u.x = 220.0
        for _ in range(4):
            engine.step(0.05)

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)

        # Compteurs xN sur les fermes
        qty_ids = display.farm_qty_element_ids
        self.assertIn("p1:mine_or_1", qty_ids)
        self.assertIn("p1:ferme_clics", qty_ids)
        self.assertEqual(wb.elements[qty_ids["p1:mine_or_1"]]["args"][0], "x2")
        self.assertEqual(wb.elements[qty_ids["p1:ferme_clics"]]["args"][0], "x1")

        # Mise à jour dynamique x2 -> x3 via setStringProperty + dirty checking strict
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_action_request("building", "mine_or_1")
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(
            wb.elements[display.farm_qty_element_ids["p1:mine_or_1"]]["props"]["text"],
            "x3",
        )

        before_rpc = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, before_rpc)

        # Les FX de sorts/attaques utilisent addImage (tokens SPELL_FX:* / ATK:*)
        fx_img_toks = [
            c[2]
            for c in wb.service_calls
            if c[0] == "addImage" and c[2] and (c[2].startswith("SPELL_FX:") or c[2].startswith("ATK:"))
        ]
        self.assertGreater(len(fx_img_toks), 0)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # Reset complet : zéro fuite sur les compteurs et FX
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_reset_game()
        self.assertEqual(display.farm_qty_element_ids, {})
        self.assertEqual(display.total_tracked_elements, 0)
        self.assertEqual(wb.elements, {})

    def test_v3_age4_troop_upgrade_tree(self) -> None:
        """v3 Amélioration 5 : Arbre d'amélioration des troupes à l'Âge 5 (+PV/+Dégâts réels + UI)."""
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        wb = MOCK_BUS.whiteboard

        ui = ClickerUI(ctrl_p1, show_menu=False, port=5670, device="en0", enable_audio=False)
        try:
            # 1. Verrouillé avant l'Âge 5
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            ctrl_p1.emit_upgrade_troop("velociraptor")
            self.assertIn("âge 5", ctrl_p1.get_resources_state()["last_error"].lower())
            self.assertIsNone(ui.handle_click(ui.tab_tree_rect.center))
            self.assertEqual(ui.right_tab, "shop")

            # 2. Passage à l'Âge 5 -> onglet débloqué & 15 nœuds en 3 branches
            MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
            econ_p1.on_kill_reward(json.dumps({"gold_bonus": 200000, "xp_bonus": 10000}))
            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            for _ in range(4):
                ctrl_p1.emit_upgrade_age()
            self.assertEqual(ctrl_p1.get_resources_state()["age"], 5)
            self.assertEqual(len(ui.troop_tree_buttons), 15)
            self.assertEqual(ui.handle_click(ui.tab_tree_rect.center), "tab:tree")
            self.assertEqual(ui.right_tab, "tree")
            ui.render()

            # 3. Amélioration du Vélociraptor Niv.1 -> Niv.3 via l'UI + notification chat
            rap_rect = next(r for r, u in ui.troop_tree_buttons if u == "velociraptor")
            c1 = ctrl_p1.get_troop_upgrade_cost("velociraptor")
            gold_before = float(ctrl_p1.get_resources_state()["gold"])
            self.assertEqual(ui.handle_click(rap_rect.center), "troop_upgrade:velociraptor")
            self.assertEqual(ctrl_p1.get_troop_level("velociraptor"), 2)
            self.assertAlmostEqual(float(ctrl_p1.get_resources_state()["gold"]), gold_before - c1, places=1)

            c2 = ctrl_p1.get_troop_upgrade_cost("velociraptor")
            self.assertEqual(ui.handle_click(rap_rect.center), "troop_upgrade:velociraptor")
            self.assertEqual(ctrl_p1.get_troop_level("velociraptor"), 3)
            self.assertAlmostEqual(float(ctrl_p1.get_resources_state()["gold"]), gold_before - c1 - c2, places=1)

            # 4. Vérification stats effectives dans GameEngine (Niv.3 -> +30% PV & Dégâts)
            ctrl_p1.emit_action_request("troop", "velociraptor")
            ws = engine.get_world_state_dict()
            rap_unit = next(u for u in ws["units"] if u["owner"] == 1 and u["type"] == "velociraptor")
            rap_cfg = next(u for u in self.cfg["units"] if u["id"] == "velociraptor")
            hp_mult = 1.0 + 2 * float(self.cfg["troop_upgrades"]["hp_bonus_per_level"])
            dmg_mult = 1.0 + 2 * float(self.cfg["troop_upgrades"]["damage_bonus_per_level"])
            self.assertEqual(rap_unit["level"], 3)
            self.assertEqual(rap_unit["max_hp"], round(float(rap_cfg["hp"]) * hp_mult))
            self.assertAlmostEqual(engine._units[-1].damage, round(float(rap_cfg["damage"]) * dmg_mult, 2), places=2)

            # 5. Notification dans chat Whiteboard + plafond Niv.5 respecté
            MOCK_BUS.set_active_agent("CentralDisplayAgent")
            MOCK_BUS.fire_timer(display)
            msgs = wb.native_inputs.get("chatMessage", [])
            self.assertTrue(any("[J1] a amélioré : Vélociraptor (Niv. 3)" in m for m in msgs))

            MOCK_BUS.set_active_agent("InputControllerAgent_P1")
            for _ in range(4):
                ctrl_p1.emit_upgrade_troop("at_st")
            self.assertEqual(ctrl_p1.get_troop_level("at_st"), 5)
            gold_max = float(ctrl_p1.get_resources_state()["gold"])
            ctrl_p1.emit_upgrade_troop("at_st")
            self.assertEqual(ctrl_p1.get_troop_level("at_st"), 5)
            self.assertEqual(float(ctrl_p1.get_resources_state()["gold"]), gold_max)
        finally:
            ui.close()

    def test_whiteboard_autoscale_fits_all_screen_sizes(self) -> None:
        """Auto-scaling Whiteboard : tous les éléments tiennent dans l'écran quelle que soit la résolution."""
        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        display.set_hybrid_canvas(False)
        wb = MOCK_BUS.whiteboard

        # Peuple la scène avec tous les types d'éléments (HDV Âge 5, 6 fermes, tourelles, unités sol/air, sorts, attaques, fin de partie)
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 200000, "xp_bonus": 10000}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        for _ in range(4):
            ctrl_p1.emit_upgrade_age()
        for b_id in (
            "mine_or_1",
            "ferme_clics",
            "cabane_ouvrier",
            "mine_or_avancee",
            "tresorerie_imperiale",
            "banque_clan",
        ):
            ctrl_p1.emit_action_request("building", b_id)
        ctrl_p1.emit_buy_turret("trebuchet_lotr", slot=0)
        ctrl_p1.emit_buy_turret("turbolaser_sw", slot=1)
        ctrl_p1.emit_action_request("troop", "at_st")
        ctrl_p1.emit_action_request("troop", "mandalorien")

        MOCK_BUS.set_active_agent("GameEngineAgent")
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "troop", "item_id": "velociraptor"}))
        engine.on_validated_action(1, json.dumps({"player_id": 1, "category": "spell", "item_id": "foudre_gandalf"}))
        engine.on_validated_action(2, json.dumps({"player_id": 2, "category": "spell", "item_id": "etoile_mort"}))
        for _ in range(4):
            engine.step(0.05)

        # Force un état victoire pour tester aussi le panneau SUMMARY:*
        with engine._lock:
            engine._bases[2].hp = 0.0
            engine._match_status = "p1_win"
            engine.publish_world_state()

        # Teste le redimensionnement dynamique du plus grand vers le plus petit puis inversement
        for wb_w, wb_h in ((1920, 1080), (1280, 720), (1024, 600), (800, 480), (1280, 720)):
            MOCK_BUS.set_active_agent("Whiteboard")
            MOCK_BUS._dispatch_output("whiteboardWidth", MOCK_BUS.INTEGER_T, wb_w)
            MOCK_BUS._dispatch_output("whiteboardHeight", MOCK_BUS.INTEGER_T, wb_h)
            self.assertEqual((display.whiteboard_width, display.whiteboard_height), (wb_w, wb_h))

            MOCK_BUS.set_active_agent("CentralDisplayAgent")
            MOCK_BUS.fire_timer(display)

            self.assertGreater(len(wb.elements), 0)
            self.assertEqual(len(wb.elements), display.total_tracked_elements)

            for eid, elem in wb.elements.items():
                srv = elem["service"]
                args = elem["args"]
                tok = elem.get("token")
                if srv in ("addShape", "addImage"):
                    x = float(args[1])
                    y = float(args[2])
                    w = float(args[3])
                    h = float(args[4])
                    self.assertGreaterEqual(x, 0.0, f"{tok} ({eid}) x={x} < 0 on {wb_w}x{wb_h}")
                    self.assertGreaterEqual(y, 0.0, f"{tok} ({eid}) y={y} < 0 on {wb_w}x{wb_h}")
                    self.assertLessEqual(
                        x + w, wb_w + 1.0, f"{tok} ({eid}) x+w={x + w} > {wb_w} on {wb_w}x{wb_h}"
                    )
                    self.assertLessEqual(
                        y + h, wb_h + 1.0, f"{tok} ({eid}) y+h={y + h} > {wb_h} on {wb_w}x{wb_h}"
                    )
                elif srv == "addText":
                    x = float(args[1])
                    y = float(args[2])
                    self.assertGreaterEqual(x, 0.0, f"{tok} ({eid}) text x={x} < 0 on {wb_w}x{wb_h}")
                    self.assertGreaterEqual(y, 0.0, f"{tok} ({eid}) text y={y} < 0 on {wb_w}x{wb_h}")
                    self.assertLess(x, float(wb_w), f"{tok} ({eid}) text x={x} >= {wb_w} on {wb_w}x{wb_h}")
                    self.assertLess(y, float(wb_h), f"{tok} ({eid}) text y={y} >= {wb_h} on {wb_w}x{wb_h}")

            # Dirty checking strict maintenu après redimensionnement
            before_rpc = display.rpc_updates_sent
            MOCK_BUS.fire_timer(display)
            self.assertEqual(display.rpc_updates_sent, before_rpc)

    def test_lan_host_and_join_menu_modes(self) -> None:
        """Modes Héberger (PC 1) / Rejoindre (PC 2) dans le menu et détection des pairs."""
        # 1. Poste Joueur 1 : rôle LAN par défaut = "host", détection P2
        agents = _wire_solo_system(MOCK_BUS)
        ctrl_p1: InputController = agents["ctrl_p1"]

        ui_p1 = ClickerUI(ctrl_p1, show_menu=True, port=5670, device="en0", enable_audio=False)
        try:
            self.assertEqual(ui_p1.lan_role, "host")
            self.assertFalse(ctrl_p1.p2_connected)
            ui_p1.render()

            # Bascule vers l'onglet Rejoindre puis retour sur Héberger
            self.assertEqual(ui_p1.handle_click(ui_p1.menu_lan_join_tab_rect.center), "menu:lan_role:join")
            self.assertEqual(ui_p1.lan_role, "join")
            self.assertEqual(ui_p1.selected_mode, "lan")
            ui_p1.render()

            self.assertEqual(ui_p1.handle_click(ui_p1.menu_lan_host_tab_rect.center), "menu:lan_role:host")
            self.assertEqual(ui_p1.lan_role, "host")

            # Connexion / déconnexion P2 sur InputController P1
            ctrl_p1.on_agent_event(MOCK_BUS.AGENT_KNOWS_US, "InputControllerAgent_P2")
            self.assertTrue(ctrl_p1.p2_connected)
            ui_p1.render()
            ctrl_p1.on_agent_event(MOCK_BUS.AGENT_EXITED, "InputControllerAgent_P2")
            self.assertFalse(ctrl_p1.p2_connected)

            # Lancement du mode LAN depuis le menu
            self.assertEqual(ui_p1.handle_click(ui_p1.menu_lan_btn_rect.center), "menu:start_lan")
            self.assertFalse(ui_p1.show_menu)
            self.assertFalse(ctrl_p1.is_paused)
            ui_p1.render()
        finally:
            ui_p1.close()

        # 2. Poste Joueur 2 : rôle LAN par défaut = "join", détection hôte (GameEngineAgent + P1)
        InputController._instances.clear()
        MOCK_BUS.set_active_agent("InputControllerAgent_P2")
        ctrl_p2 = InputController(player_id=2, config_path=CONFIG_PATH)
        ui_p2 = ClickerUI(ctrl_p2, show_menu=True, port=5670, device="en0", enable_audio=False)
        try:
            self.assertEqual(ui_p2.selected_mode, "lan")
            self.assertEqual(ui_p2.lan_role, "join")
            self.assertFalse(ctrl_p2.host_connected)
            self.assertFalse(ctrl_p2.p1_connected)
            ui_p2.render()

            ctrl_p2.on_agent_event(MOCK_BUS.AGENT_KNOWS_US, "GameEngineAgent")
            ctrl_p2.on_agent_event(MOCK_BUS.AGENT_KNOWS_US, "InputControllerAgent_P1")
            ctrl_p2.on_agent_event(MOCK_BUS.AGENT_KNOWS_US, "ClickEconomyAgent_P2")
            self.assertTrue(ctrl_p2.host_connected)
            self.assertTrue(ctrl_p2.p1_connected)
            self.assertTrue(ctrl_p2.economy_connected)
            ui_p2.render()

            self.assertEqual(ui_p2.handle_click(ui_p2.menu_lan_btn_rect.center), "menu:start_lan")
            self.assertFalse(ui_p2.show_menu)
            ui_p2.render()

            ctrl_p2.on_agent_event(MOCK_BUS.AGENT_EXITED, "GameEngineAgent")
            self.assertFalse(ctrl_p2.host_connected)
        finally:
            ui_p2.close()

    def test_broker_mode_helpers_and_ui(self) -> None:
        """Mode Broker TCP natif : CLI --broker/--broker-host, parsing endpoint et rendu menu."""
        for main_path in (
            GAME_ENGINE_DIR / "main.py",
            CENTRAL_DISPLAY_DIR / "main.py",
            CLICK_ECONOMY_DIR / "main.py",
            INPUT_CONTROLLER_DIR / "main.py",
            ENEMY_AI_DIR / "main.py",
        ):
            src = main_path.read_text(encoding="utf-8")
            self.assertIn("--broker", src)
            self.assertIn("start_with_brokers", src)
        self.assertIn("--broker-host", (GAME_ENGINE_DIR / "main.py").read_text(encoding="utf-8"))
        self.assertIn("--broker-relay", (CENTRAL_DISPLAY_DIR / "main.py").read_text(encoding="utf-8"))

        spec = importlib.util.spec_from_file_location("ge_main_broker_test", GAME_ENGINE_DIR / "main.py")
        assert spec is not None and spec.loader is not None
        ge_main = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ge_main)

        self.assertEqual(
            ge_main._parse_broker_endpoint("192.168.1.24", 5670),
            ("192.168.1.24", 5670, "tcp://192.168.1.24:5670"),
        )
        self.assertEqual(
            ge_main._parse_broker_endpoint("192.168.1.24:5680", 5670),
            ("192.168.1.24", 5680, "tcp://192.168.1.24:5680"),
        )
        self.assertEqual(
            ge_main._parse_broker_endpoint("tcp://10.0.0.1:5670", 5670),
            ("10.0.0.1", 5670, "tcp://10.0.0.1:5670"),
        )
        free_port = ge_main._pick_free_tcp_port(avoid=5670)
        self.assertGreater(free_port, 0)
        self.assertNotEqual(free_port, 5670)

        agents = _wire_solo_system(MOCK_BUS)
        ctrl_p1: InputController = agents["ctrl_p1"]
        ui = ClickerUI(
            ctrl_p1,
            show_menu=True,
            port=5670,
            device="en0",
            enable_audio=False,
            broker="192.168.1.24",
        )
        try:
            self.assertEqual(ui.broker, "192.168.1.24")
            ui.render()
            ui.handle_click(ui.menu_lan_join_tab_rect.center)
            self.assertEqual(ui.lan_role, "join")
            ui.render()
        finally:
            ui.close()

    def test_hybrid_webp_double_buffer_and_dirty_checking(self) -> None:
        """Mode hybride jeu vidéo 2D : WebP base64, double-buffering sans clignotement, 0 RPC au repos et 0 fuite."""
        import base64

        agents = _wire_solo_system(MOCK_BUS)
        econ_p1: ClickEconomy = agents["econ_p1"]
        ctrl_p1: InputController = agents["ctrl_p1"]
        engine: GameEngine = agents["engine"]
        display: CentralDisplay = agents["display"]
        wb = MOCK_BUS.whiteboard

        self.assertTrue(display.hybrid_canvas)

        # 1. Frame initiale + HUD natif Whiteboard (4 décor + 10 statiques + 2 badges + 1 FRAME WebP)
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        frame_calls = [c for c in wb.service_calls if c[0] == "addImage" and c[2] and c[2].startswith("FRAME:")]
        self.assertEqual(len(frame_calls), 1)
        raw_webp = base64.b64decode(frame_calls[0][1][0])
        self.assertEqual(raw_webp[:4], b"RIFF")
        self.assertEqual(raw_webp[8:12], b"WEBP")
        self.assertEqual(len(display.decor_element_ids), 4)
        self.assertEqual(len(display.static_element_ids), 10)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # 2. Dirty checking strict : 2 ticks sans changement -> 0 RPC
        before_rpc = display.rpc_updates_sent
        MOCK_BUS.fire_timer(display)
        MOCK_BUS.fire_timer(display)
        self.assertEqual(display.rpc_updates_sent, before_rpc)

        # 3. Double-buffering : Frame 2 créée, Frame 1 supprimée uniquement après elementCreated
        MOCK_BUS.set_active_agent("ClickEconomyAgent_P1")
        econ_p1.on_kill_reward(json.dumps({"gold_bonus": 5000, "xp_bonus": 500}))
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_upgrade_age()
        ctrl_p1.emit_action_request("troop", "asterix")
        MOCK_BUS.set_active_agent("GameEngineAgent")
        for _ in range(5):
            MOCK_BUS.fire_timer(engine)

        wb.service_calls.clear()
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        add_idx = next(
            i for i, c in enumerate(wb.service_calls)
            if c[0] == "addImage" and c[2] and c[2].startswith("FRAME:")
        )
        rem_idxs = [i for i, c in enumerate(wb.service_calls) if c[0] == "remove"]
        self.assertGreaterEqual(len(rem_idxs), 1)
        self.assertTrue(any(r > add_idx for r in rem_idxs))
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # 4. Reset & déconnexion/reconnexion Whiteboard sans fuite
        MOCK_BUS.set_active_agent("InputControllerAgent_P1")
        ctrl_p1.emit_reset_game()
        self.assertEqual(display.total_tracked_elements, 0)
        self.assertEqual(wb.elements, {})

        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertGreater(display.total_tracked_elements, 0)

        wb.crash()
        MOCK_BUS.trigger_agent_event("CentralDisplayAgent", MOCK_BUS.AGENT_EXITED, "Whiteboard")
        self.assertEqual(display.total_tracked_elements, 0)
        wb.restart()
        MOCK_BUS.trigger_agent_event("CentralDisplayAgent", MOCK_BUS.AGENT_KNOWS_US, "Whiteboard")
        MOCK_BUS.set_active_agent("CentralDisplayAgent")
        MOCK_BUS.fire_timer(display)
        self.assertEqual(len(wb.elements), display.total_tracked_elements)

        # 5. Triple-buffer ordonné : 2 frames en vol + callback hors-ordre nettoyé sans fuite
        display._pending_frame_tokens = ["FRAME:901", "FRAME:902"]
        wb.service_calls.clear()
        display.element_created(9002, "FRAME:902")
        self.assertEqual(display._active_frame_id, 9002)
        self.assertEqual(display._pending_frame_tokens, [])
        # Callback tardif de FRAME:901 -> supprimé immédiatement
        wb.service_calls.clear()
        display.element_created(9001, "FRAME:901")
        self.assertTrue(any(c[0] == "remove" and c[1] == (9001,) for c in wb.service_calls))

    def test_articulated_rigs_and_fallback(self) -> None:
        """Rigs articulés 2D (15 unités × 5 membres), rendu WebP animé et repli sur sprite complet."""
        import base64
        from scene_renderer import RIG_PARTS, BattlefieldRenderer

        rig_root = ROOT_DIR / "assets" / "sprites" / "rig"
        unit_ids = [str(u["id"]) for u in self.cfg["units"]]
        self.assertEqual(len(unit_ids), 15)
        for uid in unit_ids:
            u_dir = rig_root / uid
            self.assertTrue(u_dir.is_dir(), f"Dossier rig manquant pour {uid}")
            for pname in RIG_PARTS:
                pfile = u_dir / f"{pname}.png"
                self.assertTrue(pfile.is_file(), f"Membre manquant: {pfile}")
                self.assertTrue(pfile.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

        renderer = BattlefieldRenderer(ROOT_DIR / "assets" / "sprites")
        self.assertTrue(renderer.available)
        self.assertEqual(set(renderer._rigs.keys()), set(unit_ids))

        ws = {
            "match_status": "running",
            "bases": {
                "p1": {"hp": 900, "max_hp": 1000, "age": 2, "turret_slots": ["catapulte_gauloise"], "buildings": {"mine_or_1": 1}},
                "p2": {"hp": 850, "max_hp": 1000, "age": 5, "turret_slots": ["turbolaser_sw"], "buildings": {}},
            },
            "units": [
                {"id": "u1", "type": "velociraptor", "owner": 1, "x": 0.30, "hp": 80, "max_hp": 100, "state": "moving"},
                {"id": "u2", "type": "aragorn", "owner": 1, "x": 0.45, "hp": 120, "max_hp": 150, "state": "attacking"},
                {"id": "u3", "type": "iron_man", "owner": 2, "x": 0.65, "hp": 200, "max_hp": 240, "state": "moving", "is_air": True},
            ],
            "attacks": [{"id": "a1", "type": "melee", "owner": 1, "source_uid": "u2", "progress": 0.5, "source_x": 0.45, "target_x": 0.5}],
            "active_spells": [],
        }
        raw1 = base64.b64decode(renderer.render_webp_b64(ws, 4, ["mine_or_1"], {}))
        self.assertEqual((raw1[:4], raw1[8:12]), (b"RIFF", b"WEBP"))

        # Repli transparent sur unit_<id>_p<1|2>.png si un rig est absent
        saved = renderer._rigs.pop("velociraptor")
        try:
            raw2 = base64.b64decode(renderer.render_webp_b64(ws, 5, ["mine_or_1"], {}))
            self.assertEqual((raw2[:4], raw2[8:12]), (b"RIFF", b"WEBP"))
        finally:
            renderer._rigs["velociraptor"] = saved

    def test_spells_keep_scene_visible_and_farms_baked_once(self) -> None:
        """Non-régression : aucun sort ne masque la scène et les bâtiments collines sont mis en cache."""
        import base64
        import io
        from PIL import Image
        import numpy as np
        from scene_renderer import BattlefieldRenderer

        renderer = BattlefieldRenderer(ROOT_DIR / "assets" / "sprites")
        self.assertTrue(renderer.available)
        farm_order = [b["id"] for b in self.cfg["farm_buildings"]]
        units_cfg = {u["id"]: u for u in self.cfg["units"]}
        ages = {int(a["level"]): a for a in self.cfg["ages"]}

        all_farms = {fid: 1 for fid in farm_order}
        ws = {
            "match_status": "running",
            "elapsed_sec": 42,
            "paused": False,
            "bases": {
                "p1": {"hp": 950, "max_hp": 1000, "age": 3, "turret_slots": ["catapulte_gauloise", "trebuchet_lotr"], "buildings": dict(all_farms)},
                "p2": {"hp": 880, "max_hp": 1000, "age": 2, "turret_slots": ["tour_jurassic"], "buildings": {"mine_or_1": 1, "ferme_clics": 1}},
            },
            "units": [
                {"id": "u1", "type": "aragorn", "owner": 1, "x": 0.35, "hp": 150, "max_hp": 200, "state": "moving"},
                {"id": "u2", "type": "at_st", "owner": 2, "x": 0.65, "hp": 320, "max_hp": 400, "state": "moving"},
            ],
            "attacks": [],
            "active_spells": [],
        }
        renderer.render_webp_b64(ws, 1, farm_order, units_cfg, ages_by_level=ages)
        cached_terrain = renderer._terrain_with_farms
        self.assertIsNotNone(cached_terrain)
        self.assertGreaterEqual(len(renderer._drawn_farms), 8)

        # Augmenter la quantité d'une ferme existante ne doit ni reconstruire le terrain ni le cache statique
        cached_static = renderer._static_back_rgba
        ws["bases"]["p1"]["buildings"]["mine_or_1"] = 5
        renderer.render_webp_b64(ws, 2, farm_order, units_cfg, ages_by_level=ages)
        self.assertIs(renderer._terrain_with_farms, cached_terrain)
        self.assertIs(renderer._static_back_rgba, cached_static)

        # Chaque sort doit conserver les détails du décor (écart-type élevé, aucun écrasement uni)
        for sp_id in ("eruption_volcan", "potion_magique", "foudre_gandalf", "frappe_thor", "etoile_mort"):
            ws_sp = dict(ws)
            ws_sp["active_spells"] = [
                {"id": sp_id, "name": sp_id, "owner": 1, "progress": 0.45, "target_xs": [0.3, 0.5, 0.7]}
            ]
            raw = base64.b64decode(renderer.render_webp_b64(ws_sp, 3, farm_order, units_cfg, ages_by_level=ages))
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            arr = np.array(img, dtype=np.float32)
            mid_std = float(np.std(arr[140:380, 20:-20, :]))
            self.assertGreater(mid_std, 28.0, f"Scène écrasée pendant le sort {sp_id} (std={mid_std:.2f})")

    def test_hdv_and_turrets_baked_permanently(self) -> None:
        """HDV, 3 tourelles par âge (1..5), fond dynamique max(P1, P2) et cache incrémental."""
        import base64
        import io
        from PIL import Image
        import numpy as np
        from scene_renderer import BattlefieldRenderer

        renderer = BattlefieldRenderer(ROOT_DIR / "assets" / "sprites")
        self.assertTrue(renderer.available)
        self.assertEqual(set(renderer._bg_srcs_492.keys()), {1, 2, 3, 4, 5})
        farm_order = [b["id"] for b in self.cfg["farm_buildings"]]
        units_cfg = {u["id"]: u for u in self.cfg["units"]}
        ages = {int(a["level"]): a for a in self.cfg["ages"]}

        ws = {
            "match_status": "running",
            "elapsed_sec": 10,
            "paused": False,
            "bases": {
                "p1": {"hp": 1000, "max_hp": 1000, "age": 3, "turret_slots": ["catapulte_gauloise", None, None], "buildings": {"mine_or_1": 1}},
                "p2": {"hp": 1000, "max_hp": 1000, "age": 3, "turret_slots": ["tour_jurassic", None, None], "buildings": {}},
            },
            "units": [],
            "attacks": [],
            "active_spells": [],
        }
        renderer.render_webp_b64(ws, 1, farm_order, units_cfg, ages_by_level=ages)
        struct_cache = renderer._terrain_with_structures
        self.assertIsNotNone(struct_cache)
        self.assertEqual(renderer._drawn_turrets, {"p1:0": "catapulte_gauloise", "p2:0": "tour_jurassic"})
        self.assertEqual(renderer._current_bg_age, 3)

        # Changement de chrono et PV -> même objet _terrain_with_structures (zéro recalcul HDV/tourelles)
        ws["elapsed_sec"] = 11
        ws["bases"]["p1"]["hp"] = 810
        renderer.render_webp_b64(ws, 2, farm_order, units_cfg, ages_by_level=ages)
        self.assertIs(renderer._terrain_with_structures, struct_cache)

        # Ajout d'une nouvelle tourelle sur un slot libre -> incrustation incrémentale en place
        ws["bases"]["p1"]["turret_slots"][1] = "trebuchet_lotr"
        renderer.render_webp_b64(ws, 3, farm_order, units_cfg, ages_by_level=ages)
        self.assertIs(renderer._terrain_with_structures, struct_cache)
        self.assertEqual(renderer._drawn_turrets.get("p1:1"), "trebuchet_lotr")

        # Passage d'Âge -> nouveau château + nouveau fond d'âge + bâtiments de ressources adaptés à l'âge
        self.assertIn((1, "mine_or_1", 3), renderer._drawn_farms)
        farms_before = renderer._terrain_with_farms
        ws["bases"]["p1"]["age"] = 4
        raw_age4 = base64.b64decode(renderer.render_webp_b64(ws, 4, farm_order, units_cfg, ages_by_level=ages))
        self.assertIsNot(renderer._terrain_with_structures, struct_cache)
        self.assertIsNot(renderer._terrain_with_farms, farms_before)
        self.assertIn((1, "mine_or_1", 4), renderer._drawn_farms)
        self.assertEqual(renderer._drawn_turrets.get("p1:1"), "trebuchet_lotr")
        self.assertEqual(renderer._current_bg_age, 4)

        # P2 atteint l'Âge 5 pendant que P1 est Âge 1 -> fond bascule sur bg_age_5 (max(p1, p2)) + 3 slots vérifiés sur les 5 âges
        for test_age in range(1, 6):
            ws_age = {
                "match_status": "running",
                "elapsed_sec": 20 + test_age,
                "paused": False,
                "bases": {
                    "p1": {"hp": 1000, "max_hp": 1000, "age": 1, "turret_slots": ["tour_jurassic", "catapulte_gauloise", "turbolaser_sw"], "buildings": {}},
                    "p2": {"hp": 1000, "max_hp": 1000, "age": test_age, "turret_slots": ["tour_jurassic", "tourelle_stark", "turbolaser_sw"], "buildings": {}},
                },
                "units": [],
                "attacks": [],
                "active_spells": [],
            }
            raw_cur = base64.b64decode(renderer.render_webp_b64(ws_age, 10 + test_age, farm_order, units_cfg, ages_by_level=ages))
            self.assertEqual(renderer._current_bg_age, test_age)
            self.assertEqual(len(renderer._static_turret_boxes), 6)
            for t_key, (ix, iy, tw, th) in renderer._static_turret_boxes.items():
                self.assertGreaterEqual(ix, 0.0, f"{t_key} âge {test_age} hors cadre")
                self.assertGreaterEqual(iy, 0.0, f"{t_key} âge {test_age} hors cadre")
                self.assertLessEqual(ix + tw, 864.0, f"{t_key} âge {test_age} déborde à droite")
                self.assertLessEqual(iy + th, 492.0, f"{t_key} âge {test_age} déborde en bas")
            if test_age == 5:
                arr4 = np.array(Image.open(io.BytesIO(raw_age4)).convert("RGB"), dtype=np.float32)
                arr5 = np.array(Image.open(io.BytesIO(raw_cur)).convert("RGB"), dtype=np.float32)
                self.assertGreater(float(np.mean(np.abs(arr5 - arr4))), 5.0)


def _terminate_proc(proc: subprocess.Popen[Any]) -> None:
    if proc.poll() is not None:
        return
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=3.0)
    except subprocess.TimeoutExpired:
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.kill()


def _run_live_robustness_test(device: str, port: int) -> int:
    """Valide en live l'arrêt et le redémarrage à chaud d'EnemyAIAgent et InputController."""
    if importlib.util.find_spec("ingescape") is None:
        print("ERREUR: module `ingescape` non installé dans cet environnement.", file=sys.stderr)
        return 2

    econ_p1 = subprocess.Popen(
        [sys.executable, str(CLICK_ECONOMY_DIR / "main.py"), "--port", str(port), "--device", device, "--player", "1", "--auto-map"]
    )
    engine = subprocess.Popen(
        [sys.executable, str(GAME_ENGINE_DIR / "main.py"), "--port", str(port), "--device", device, "--auto-map"]
    )
    display = subprocess.Popen(
        [sys.executable, str(CENTRAL_DISPLAY_DIR / "main.py"), "--port", str(port), "--device", device, "--auto-map"]
    )
    enemy_ai = subprocess.Popen(
        [sys.executable, str(ENEMY_AI_DIR / "main.py"), "--port", str(port), "--device", device, "--difficulty", "medium", "--auto-map"]
    )
    ctrl_p1 = subprocess.Popen(
        [sys.executable, str(INPUT_CONTROLLER_DIR / "main.py"), "--port", str(port), "--device", device, "--player", "1", "--auto-map", "--headless"]
    )
    procs = [econ_p1, engine, display, enemy_ai, ctrl_p1]

    try:
        time.sleep(2.5)
        for p in procs:
            if p.poll() is not None:
                print("ERREUR: un agent a quitté au démarrage.", file=sys.stderr)
                return 1

        # 1. Arrêt et relance de EnemyAIAgent sans perturber GameEngineAgent
        _terminate_proc(enemy_ai)
        time.sleep(1.0)
        if engine.poll() is not None or econ_p1.poll() is not None:
            print("ERREUR: GameEngine ou ClickEconomy a planté après arrêt de EnemyAI.", file=sys.stderr)
            return 1
        enemy_ai = subprocess.Popen(
            [sys.executable, str(ENEMY_AI_DIR / "main.py"), "--port", str(port), "--device", device, "--difficulty", "medium", "--auto-map"]
        )
        procs[3] = enemy_ai
        time.sleep(1.5)
        if enemy_ai.poll() is not None:
            print("ERREUR: EnemyAI relancé s'est arrêté.", file=sys.stderr)
            return 1

        # 2. Arrêt et relance de InputControllerAgent_P1 sans perturber GameEngineAgent
        _terminate_proc(ctrl_p1)
        time.sleep(1.0)
        if engine.poll() is not None or econ_p1.poll() is not None:
            print("ERREUR: GameEngine ou ClickEconomy a planté après arrêt de InputController.", file=sys.stderr)
            return 1
        ctrl_p1 = subprocess.Popen(
            [sys.executable, str(INPUT_CONTROLLER_DIR / "main.py"), "--port", str(port), "--device", device, "--player", "1", "--auto-map", "--headless"]
        )
        procs[4] = ctrl_p1
        time.sleep(1.5)
        for p in procs:
            if p.poll() is not None:
                print("ERREUR: un agent s'est arrêté après reconnexion à chaud.", file=sys.stderr)
                return 1

        print("Test live robustesse Phase 4 OK (redémarrage à chaud EnemyAI + InputController).")
        return 0
    finally:
        for p in reversed(procs):
            _terminate_proc(p)


if __name__ == "__main__":
    if "--live" in sys.argv:
        live_device = "lo0"
        live_port = 5670
        if "--device" in sys.argv:
            live_device = sys.argv[sys.argv.index("--device") + 1]
        if "--port" in sys.argv:
            live_port = int(sys.argv[sys.argv.index("--port") + 1])
        sys.exit(_run_live_robustness_test(live_device, live_port))

    unittest.main()
