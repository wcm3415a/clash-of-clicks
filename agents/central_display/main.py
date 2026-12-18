#!/usr/bin/env -P /usr/bin:/usr/local/bin python3 -B
# coding: utf-8

#
#  main.py
#  CentralDisplay
#  Clash of Clicks — Phase 2
#

from __future__ import annotations

import getopt
import json
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

import ingescape as igs

from CentralDisplay import CentralDisplay

port = 5670
agent_name = "CentralDisplayAgent"
device: str | None = None
broker: str | None = None
broker_relay = False
verbose = False
auto_map = False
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
    "broker-relay",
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
    print("--broker ip[:port] : subscribe to GameEngine/InputController via Ingescape TCP broker relay")
    print("--broker-relay : internal mode that relays broker events as JSON lines to stdout")
    print("--auto-map : automatically map inputs from GameEngineAgent, InputController and Whiteboard")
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


def _run_broker_relay(
    relay_name: str,
    raw_broker: str,
    default_port: int,
    use_auto_map: bool,
    use_verbose: bool,
) -> int:
    write_lock = threading.Lock()

    def _emit_line(payload: dict[str, Any]) -> None:
        line = json.dumps(payload, ensure_ascii=False)
        with write_lock:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    def _relay_world_state(_t: int, _n: str, _vt: int, val: Any, _m: Any) -> None:
        if isinstance(val, str) and val:
            _emit_line({"type": "world_state", "value": val})

    def _relay_reset_game(_t: int, _n: str, _vt: int, _val: Any, _m: Any) -> None:
        _emit_line({"type": "reset_game"})

    def _relay_player_chat(_t: int, _n: str, _vt: int, val: Any, _m: Any) -> None:
        if isinstance(val, str) and val:
            _emit_line({"type": "player_chat", "value": val})

    igs.agent_set_name(relay_name)
    igs.definition_set_class("CentralDisplayBrokerRelay")
    igs.log_set_console(use_verbose)
    igs.log_set_file(False, None)
    igs.log_set_stream(use_verbose)

    igs.input_create("world_state", igs.STRING_T, None)
    igs.observe_input("world_state", _relay_world_state, None)
    igs.input_create("reset_game", igs.IMPULSION_T, None)
    igs.observe_input("reset_game", _relay_reset_game, None)
    igs.input_create("player_chat", igs.STRING_T, None)
    igs.observe_input("player_chat", _relay_player_chat, None)

    if use_auto_map:
        igs.mapping_add("world_state", "GameEngineAgent", "world_state")
        igs.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
        igs.mapping_add("reset_game", "InputControllerAgent_P2", "reset_game")
        igs.mapping_add("player_chat", "InputControllerAgent_P1", "player_chat")
        igs.mapping_add("player_chat", "InputControllerAgent_P2", "player_chat")
        igs.mapping_add("lastChatMessage", "Whiteboard", "lastChatMessage")

    b_host, b_port, b_endpoint = _parse_broker_endpoint(raw_broker, default_port)
    igs.broker_add(b_endpoint)
    local_ip = _detect_outbound_ip(b_host, b_port)
    agent_port = _pick_free_tcp_port()
    igs.start_with_brokers(f"tcp://{local_ip}:{agent_port}")
    signal.signal(signal.SIGINT, signal_handler)

    try:
        while (not is_interrupted) and igs.is_started():
            time.sleep(0.1)
    finally:
        igs.stop()
    return 0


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


def last_chat_message_input_callback(
    io_type: int, name: str, value_type: int, value: Any, my_data: Any
) -> None:
    del io_type, name, value_type
    try:
        agent_object = my_data
        assert isinstance(agent_object, CentralDisplay)
        agent_object.on_last_chat_message(value)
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
        elif o in ("-b", "--broker"):
            broker = a
        elif o == "--broker-relay":
            broker_relay = True
        elif o == "--config":
            config_path = a
        elif o == "--auto-map":
            auto_map = True
        else:
            assert False, "unhandled option"

    if broker_relay:
        if not broker:
            igs.error("--broker-relay requiert --broker <ip[:port]>.")
            sys.exit(2)
        relay_name = (
            "CentralDisplayAgent_BrokerRelay"
            if agent_name == "CentralDisplayAgent"
            else agent_name
        )
        sys.exit(_run_broker_relay(relay_name, broker, port, auto_map, verbose))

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

    agent = CentralDisplay(config_path=config_path, auto_map=auto_map)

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
    igs.input_create("lastChatMessage", igs.STRING_T, None)
    igs.observe_input("lastChatMessage", last_chat_message_input_callback, agent)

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
        igs.mapping_add("lastChatMessage", "Whiteboard", "lastChatMessage")

    igs.start_with_device(device, port)
    signal.signal(signal.SIGINT, signal_handler)

    relay_proc: subprocess.Popen[str] | None = None
    if broker is not None:
        relay_cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--broker-relay",
            "--broker",
            broker,
            "--port",
            str(port),
            "--name",
            f"{agent_name}_BrokerRelay",
        ]
        if auto_map:
            relay_cmd.append("--auto-map")
        if verbose:
            relay_cmd.append("--verbose")
        relay_proc = subprocess.Popen(
            relay_cmd,
            stdout=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

        def _pump_relay_stdout(proc: subprocess.Popen[str], target_agent: CentralDisplay) -> None:
            if proc.stdout is None:
                return
            for raw_line in proc.stdout:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(msg, dict):
                    continue
                m_type = msg.get("type")
                if m_type == "world_state":
                    target_agent.on_world_state(msg.get("value", ""))
                elif m_type == "reset_game":
                    target_agent.on_reset_game()
                elif m_type == "player_chat":
                    target_agent.on_player_chat(msg.get("value", ""))

        threading.Thread(
            target=_pump_relay_stdout,
            args=(relay_proc, agent),
            daemon=True,
        ).start()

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
        if relay_proc is not None and relay_proc.poll() is None:
            relay_proc.send_signal(signal.SIGINT)
            try:
                relay_proc.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                relay_proc.terminate()
                try:
                    relay_proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    relay_proc.kill()
        igs.timer_stop(timer_id)
        igs.stop()
