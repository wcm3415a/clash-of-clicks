#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  main.py
#  CentralDisplay
#  Clash of Clicks — Phase 2
#

from __future__ import annotations

import getopt
import signal
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import ingescape as igs

from CentralDisplay import CentralDisplay

port = 5670
agent_name = "CentralDisplayAgent"
device: str | None = None
verbose = False
auto_map = False
config_path: str | None = None
is_interrupted = False

short_flag = "hvip:d:n:"
long_flag = [
    "help",
    "verbose",
    "interactive_loop",
    "port=",
    "device=",
    "name=",
    "config=",
    "auto-map",
]

ingescape_path = Path("~/Documents/Ingescape").expanduser()


def print_usage() -> None:
    print("Usage example: ", agent_name, " --verbose --port 5670 --device device_name")
    print("\nthese parameters have default value (indicated here above):")
    print("--verbose : enable verbose mode in the application (default is disabled)")
    print("--port port_number : port used for autodiscovery between agents (default: 5670)")
    print("--device device_name : name of the network device to be used (useful if several devices available)")
    print("--name agent_name : published name for this agent (default: ", agent_name, ")")
    print("--config path : path to config.json (default: config/config.json)")
    print("--auto-map : automatically map inputs from GameEngineAgent, InputController and Whiteboard")
    print("--interactive_loop : enables interactive loop to pass commands in CLI (default: false)")


def print_usage_help() -> None:
    print("Available commands in the terminal:")
    print("\t/clear : clears Whiteboard and resets local element cache")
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
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_agent_event(event, name)
    except Exception:
        print(traceback.format_exc())


# inputs
def world_state_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_world_state(value)
    except Exception:
        print(traceback.format_exc())


def reset_game_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type, value
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_reset_game()
    except Exception:
        print(traceback.format_exc())


def whiteboard_width_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_whiteboard_width(value)
    except Exception:
        print(traceback.format_exc())


def whiteboard_height_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_whiteboard_height(value)
    except Exception:
        print(traceback.format_exc())


def last_action_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_last_action(value)
    except Exception:
        print(traceback.format_exc())


def ui_error_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_ui_error(value)
    except Exception:
        print(traceback.format_exc())


def player_chat_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_player_chat(value)
    except Exception:
        print(traceback.format_exc())


# services
def element_created_callback(
    sender_agent_name: str,
    sender_agent_uuid: str,
    service_name: str,
    tuple_args: tuple[Any, ...],
    token: str,
    my_data: Any,
) -> None:
    del sender_agent_name, sender_agent_uuid, service_name
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        element_id = tuple_args[0]
        agent_object.element_created(element_id, token)
    except Exception:
        print(traceback.format_exc())


def action_result_callback(
    sender_agent_name: str,
    sender_agent_uuid: str,
    service_name: str,
    tuple_args: tuple[Any, ...],
    token: str,
    my_data: Any,
) -> None:
    del sender_agent_name, sender_agent_uuid, service_name
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        succeeded = bool(tuple_args[0])
        agent_object.on_action_result(succeeded, token)
    except Exception:
        print(traceback.format_exc())


def get_whiteboard_size_result_callback(
    sender_agent_name: str,
    sender_agent_uuid: str,
    service_name: str,
    tuple_args: tuple[Any, ...],
    token: str,
    my_data: Any,
) -> None:
    del sender_agent_name, sender_agent_uuid, service_name, token
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        width, height = tuple_args[0], tuple_args[1]
        agent_object.on_whiteboard_size_result(width, height)
    except Exception:
        print(traceback.format_exc())


def timer_timeout(timer_id: int, my_data: Any) -> None:
    del timer_id
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.timer_timeout()
    except Exception:
        print(traceback.format_exc())


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal_handler)
    interactive_loop = False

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
        elif o == "--config":
            config_path = a
        elif o == "--auto-map":
            auto_map = True
        else:
            assert False, "unhandled option"

    igs.agent_set_name(agent_name)
    igs.definition_set_class("CentralDisplay")
    igs.log_set_console(verbose)
    igs.log_set_file(True, None)
    igs.log_set_stream(verbose)
    igs.set_command_line(sys.executable + " " + " ".join(sys.argv))

    igs.debug(f"Ingescape version: {igs.version()} (protocol v{igs.protocol()})")

    if device is None:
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

    agent = CentralDisplay(config_path=config_path)

    igs.observe_agent_events(on_agent_event_callback, agent)

    igs.input_create("world_state", igs.STRING_T, None)
    igs.observe_input("world_state", world_state_input_callback, agent)
    igs.input_create("reset_game", igs.IMPULSION_T, None)
    igs.observe_input("reset_game", reset_game_input_callback, agent)
    igs.input_create("whiteboardWidth", igs.INTEGER_T, None)
    igs.observe_input("whiteboardWidth", whiteboard_width_input_callback, agent)
    igs.input_create("whiteboardHeight", igs.INTEGER_T, None)
    igs.observe_input("whiteboardHeight", whiteboard_height_input_callback, agent)
    igs.input_create("lastAction", igs.STRING_T, None)
    igs.observe_input("lastAction", last_action_input_callback, agent)
    igs.input_create("ui_error", igs.STRING_T, None)
    igs.observe_input("ui_error", ui_error_input_callback, agent)
    igs.input_create("player_chat", igs.STRING_T, None)
    igs.observe_input("player_chat", player_chat_input_callback, agent)

    igs.output_create("title", igs.STRING_T, None)
    igs.output_create("backgroundColor", igs.STRING_T, None)
    igs.output_create("chatMessage", igs.STRING_T, None)
    igs.output_create("labelsVisible", igs.BOOL_T, None)
    igs.output_create("clear", igs.IMPULSION_T, None)

    igs.service_init("elementCreated", element_created_callback, agent)
    igs.service_arg_add("elementCreated", "elementId", igs.INTEGER_T)

    igs.service_init("actionResult", action_result_callback, agent)
    igs.service_arg_add("actionResult", "succeeded", igs.BOOL_T)

    igs.service_init(
        "getWhiteboardSizeResult", get_whiteboard_size_result_callback, agent
    )
    igs.service_arg_add("getWhiteboardSizeResult", "width", igs.INTEGER_T)
    igs.service_arg_add("getWhiteboardSizeResult", "height", igs.INTEGER_T)

    if auto_map:
        igs.mapping_add("world_state", "GameEngineAgent", "world_state")
        igs.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
        igs.mapping_add("reset_game", "InputControllerAgent_P2", "reset_game")
        igs.mapping_add("whiteboardWidth", "Whiteboard", "whiteboardWidth")
        igs.mapping_add("whiteboardHeight", "Whiteboard", "whiteboardHeight")
        igs.mapping_add("lastAction", "Whiteboard", "lastAction")
        igs.mapping_add("ui_error", "Whiteboard", "ui_error")
        igs.mapping_add("player_chat", "InputControllerAgent_P1", "player_chat")
        igs.mapping_add("player_chat", "InputControllerAgent_P2", "player_chat")

    igs.start_with_device(device, port)
    signal.signal(signal.SIGINT, signal_handler)

    timer_id = igs.timer_start(agent.render_tick_ms, 0, timer_timeout, agent)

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
                elif command == "/clear":
                    agent.on_reset_game()
        else:
            while (not is_interrupted) and igs.is_started():
                time.sleep(0.1)
    finally:
        igs.timer_stop(timer_id)
        igs.stop()
