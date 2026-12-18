#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  main.py
#  InputController
#  Clash of Clicks — Phase 1
#

from __future__ import annotations

import getopt
import json
import os
import signal
import socket
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import ingescape as igs

from InputController import InputController

port = 5670
player_id = 1
agent_name: str | None = None
device: str | None = None
broker: str | None = None
verbose = False
auto_map = False
headless = False
no_menu = False
test_mode = False
config_path: str | None = None
is_interrupted = False

short_flag = "hvip:d:n:b:"
long_flag = [
    "help",
    "verbose",
    "interactive_loop",
    "port=",
    "device=",
    "name=",
    "broker=",
    "player=",
    "config=",
    "auto-map",
    "headless",
    "no-menu",
    "test-mode",
]

ingescape_path = Path("~/Documents/Ingescape").expanduser()


def print_usage() -> None:
    default_name = f"InputControllerAgent_P{player_id}"
    print("Usage example: ", default_name, " --verbose --port 5670 --device device_name --player 1")
    print("\nthese parameters have default value (indicated here above):")
    print("--verbose : enable verbose mode in the application (default is disabled)")
    print("--port port_number : port used for autodiscovery between agents (default: 5670)")
    print("--device device_name : name of the network device to be used (useful if several devices available)")
    print("--name agent_name : published name for this agent (default: ", default_name, ")")
    print("--player 1|2 : player identifier (default: 1)")
    print("--config path : path to config.json (default: config/config.json)")
    print("--broker ip[:port] : connect via Ingescape TCP broker instead of UDP device")
    print("--auto-map : automatically map resources_state from ClickEconomyAgent_P<player> and world_state from GameEngineAgent")
    print("--headless : run Pygame with SDL_VIDEODRIVER=dummy")
    print("--no-menu : skip the welcome mode-selection menu on startup")
    print("--interactive_loop : enables interactive loop to pass commands in CLI (default: false)")


def _parse_broker_endpoint(raw_broker: str, default_port: int) -> tuple[str, int, str]:
    cleaned = raw_broker.strip()
    if cleaned.startswith("tcp://"):
        cleaned = cleaned[6:]
    if ":" in cleaned:
        host_part, port_part = cleaned.rsplit(":", 1)
        b_port = int(port_part)
    else:
        host_part = cleaned
        b_port = int(default_port)
    b_host = host_part.strip() or "127.0.0.1"
    return b_host, b_port, f"tcp://{b_host}:{b_port}"


def _detect_outbound_ip(target_host: str, target_port: int) -> str:
    if target_host in ("127.0.0.1", "localhost"):
        return "127.0.0.1"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect((target_host, target_port))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("0."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def _pick_free_tcp_port(avoid: int = 0) -> int:
    for _ in range(16):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("", 0))
            cand = int(sock.getsockname()[1])
            if cand > 0 and cand != avoid:
                return cand
    raise RuntimeError("Impossible de trouver un port TCP libre.")


def print_usage_help() -> None:
    print("Available commands in the terminal:")
    print("\t/click : sends a click_farm impulsion")
    print("\t/buy <category> <item_id> : sends an action_request")
    print("\t/reset : sends a reset_game impulsion")
    print("\t/state : prints current synced resources_state JSON")
    print("\t/world : prints current synced world_state JSON")
    print("\t/quit : quits the agent")
    print("\t/help : displays this message")


def return_io_value_type_as_str(value_type: int) -> str:
    if value_type == igs.INTEGER_T:
        return "Integer"
    if value_type == igs.DOUBLE_T:
        return "Double"
    if value_type == igs.BOOL_T:
        return "Bool"
    if value_type == igs.STRING_T:
        return "String"
    if value_type == igs.IMPULSION_T:
        return "Impulsion"
    if value_type == igs.DATA_T:
        return "Data"
    return "Unknown"


def return_event_type_as_str(event_type: int) -> str:
    if event_type == igs.PEER_ENTERED:
        return "PEER_ENTERED"
    if event_type == igs.PEER_EXITED:
        return "PEER_EXITED"
    if event_type == igs.AGENT_ENTERED:
        return "AGENT_ENTERED"
    if event_type == igs.AGENT_UPDATED_DEFINITION:
        return "AGENT_UPDATED_DEFINITION"
    if event_type == igs.AGENT_KNOWS_US:
        return "AGENT_KNOWS_US"
    if event_type == igs.AGENT_EXITED:
        return "AGENT_EXITED"
    if event_type == igs.AGENT_UPDATED_MAPPING:
        return "AGENT_UPDATED_MAPPING"
    if event_type == igs.AGENT_WON_ELECTION:
        return "AGENT_WON_ELECTION"
    if event_type == igs.AGENT_LOST_ELECTION:
        return "AGENT_LOST_ELECTION"
    return "UNKNOWN"


def signal_handler(signal_received: int, frame: Any) -> None:
    global is_interrupted
    del frame
    print("\n", signal.strsignal(signal_received), sep="")
    is_interrupted = True


def on_agent_event_callback(
    event: int, uuid: str, name: str, event_data: Any, my_data: Any
) -> None:
    del uuid, event_data
    try:
        agent_object = my_data
        assert isinstance(agent_object, InputController)
        agent_object.on_agent_event(event, name)
    except Exception:
        print(traceback.format_exc())


# inputs
def resources_state_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, InputController)
        agent_object.on_resources_state(value)
    except Exception:
        print(traceback.format_exc())


def world_state_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, InputController)
        agent_object.on_world_state(value)
    except Exception:
        print(traceback.format_exc())


def timer_timeout(timer_id: int, my_data: Any) -> None:
    del timer_id
    try:
        agent_object = my_data
        assert isinstance(agent_object, InputController)
        agent_object.timer_timeout()
    except Exception:
        print(traceback.format_exc())


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal_handler)
    interactive_loop = False
    player_explicit = False

    try:
        opts, args = getopt.getopt(sys.argv[1:], short_flag, long_flag)
    except getopt.GetoptError as err:
        igs.error(str(err))
        sys.exit(2)

    for o, a in opts:
        if o in ("-h", "--help"):
            print_usage()
            sys.exit(0)
        elif o in ("-v", "--verbose"):
            verbose = True
        elif o in ("-i", "--interactive_loop"):
            interactive_loop = True
        elif o in ("-p", "--port"):
            port = int(a)
        elif o in ("-d", "--device"):
            device = a
        elif o in ("-n", "--name"):
            agent_name = a
        elif o in ("-b", "--broker"):
            broker = a
        elif o == "--player":
            player_id = int(a)
            player_explicit = True
        elif o == "--config":
            config_path = a
        elif o == "--auto-map":
            auto_map = True
        elif o == "--headless":
            headless = True
        elif o == "--no-menu":
            no_menu = True
        elif o == "--test-mode":
            test_mode = True
        else:
            assert False, "unhandled option"

    if not player_explicit and agent_name is not None:
        if agent_name.endswith("_P2"):
            player_id = 2
        elif agent_name.endswith("_P1"):
            player_id = 1

    if agent_name is None:
        agent_name = f"InputControllerAgent_P{player_id}"

    if headless:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

    igs.agent_set_name(agent_name)
    igs.definition_set_class("InputController")
    igs.log_set_console(verbose)
    igs.log_set_file(True, None)
    igs.log_set_stream(verbose)
    igs.set_command_line(sys.executable + " " + " ".join(sys.argv))

    igs.debug(f"Ingescape version: {igs.version()} (protocol v{igs.protocol()})")

    if broker is None and device is None:
        list_devices = igs.net_devices_list()
        list_addresses = igs.net_addresses_list()
        if len(list_devices) == 1:
            device = list_devices[0]
            igs.info(
                "using %s as default network device (this is the only one available)"
                % str(device)
            )
        elif len(list_devices) == 2 and (
            list_addresses[0] == "127.0.0.1" or list_addresses[1] == "127.0.0.1"
        ):
            if list_addresses[0] == "127.0.0.1":
                device = list_devices[1]
            else:
                device = list_devices[0]
            print(
                "using %s as default network device (this is the only one available that is not the loopback)"
                % str(device)
            )
        else:
            if len(list_devices) == 0:
                igs.error("No network device found: aborting.")
            else:
                igs.error(
                    "No network device passed as command line parameter and several are available."
                )
                print("Please use one of these network devices:")
                for dev in list_devices:
                    print("\t", dev)
                print_usage()
            sys.exit(1)

    agent = InputController(player_id=player_id, config_path=config_path)

    igs.observe_agent_events(on_agent_event_callback, agent)

    igs.input_create("resources_state", igs.STRING_T, None)
    igs.observe_input("resources_state", resources_state_input_callback, agent)
    igs.input_create("world_state", igs.STRING_T, None)
    igs.observe_input("world_state", world_state_input_callback, agent)

    igs.output_create("click_farm", igs.IMPULSION_T, None)
    igs.output_create("action_request", igs.STRING_T, None)
    igs.output_create("reset_game", igs.IMPULSION_T, None)
    igs.output_create("game_paused", igs.BOOL_T, False)
    igs.output_create("player_chat", igs.STRING_T, None)

    if auto_map:
        source_agent = f"ClickEconomyAgent_P{player_id}"
        igs.mapping_add("resources_state", source_agent, "resources_state")
        igs.mapping_add("world_state", "GameEngineAgent", "world_state")

    if broker is not None:
        b_host, b_port, b_endpoint = _parse_broker_endpoint(broker, port)
        igs.broker_add(b_endpoint)
        local_ip = _detect_outbound_ip(b_host, b_port)
        agent_port = _pick_free_tcp_port()
        igs.start_with_brokers(f"tcp://{local_ip}:{agent_port}")
    else:
        igs.start_with_device(device, port)
    signal.signal(signal.SIGINT, signal_handler)

    timer_id = igs.timer_start(1000, 0, timer_timeout, agent)
    ui = None

    try:
        if interactive_loop:
            print_usage_help()
            while not is_interrupted:
                try:
                    command = input().strip()
                except EOFError:
                    break
                if command == "/quit":
                    break
                elif command == "/help":
                    print_usage_help()
                elif command == "/click":
                    agent.emit_click_farm()
                elif command == "/reset":
                    agent.emit_reset_game()
                elif command == "/state":
                    print(json.dumps(agent.get_resources_state(), indent=2, ensure_ascii=False))
                elif command == "/world":
                    print(json.dumps(agent.get_world_state(), indent=2, ensure_ascii=False))
                elif command.startswith("/buy "):
                    parts = command.split()
                    if len(parts) >= 3:
                        agent.emit_action_request(parts[1], parts[2])
                    else:
                        print("Usage: /buy <category> <item_id>")
                elif command.startswith("/chat "):
                    agent.emit_chat_message(command[6:])
        else:
            from ui import ClickerUI

            ui = ClickerUI(
                agent,
                show_menu=(not headless and not no_menu),
                port=port,
                device=device or "en0",
                broker=broker,
                test_mode=test_mode,
            )
            while (not is_interrupted) and igs.is_started() and ui.running:
                ui.step()
    finally:
        if ui is not None:
            ui.close()
        igs.timer_stop(timer_id)
        igs.stop()
