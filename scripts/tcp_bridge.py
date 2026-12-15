#!/usr/bin/env python3
# coding: utf-8
"""Pont Ingescape TCP Broker <-> Bus local (UDP) pour le mode Duo sans multicast.

Permet au PC 1 de garder Whiteboard et les agents locaux en mode standard
(`start_with_device`), tout en exposant un Broker TCP Ingescape (`tcp://<IP>:5671`)
sur lequel le PC 2 (Joueur 2) se connecte directement via `--broker`.
"""

from __future__ import annotations

import argparse
import json
import signal
import socket
import subprocess
import sys
import threading
import time
from typing import Any


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


class _RelayHub:
    """Mini hub TCP loopback (127.0.0.1) qui relie les workers Ingescape locaux."""

    def __init__(self, on_control: Any = None) -> None:
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(8)
        self.port = int(self._srv.getsockname()[1])
        self._clients: list[socket.socket] = []
        self._lock = threading.Lock()
        self._on_control = on_control
        self._running = True
        self._thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._thread.start()

    def _accept_loop(self) -> None:
        self._srv.settimeout(0.5)
        while self._running:
            try:
                conn, _ = self._srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self._lock:
                self._clients.append(conn)
            threading.Thread(target=self._client_loop, args=(conn,), daemon=True).start()

    def _client_loop(self, conn: socket.socket) -> None:
        buf = b""
        try:
            while self._running:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if not line:
                        continue
                    if self._on_control is not None and b'"ch": "ctrl_' in line:
                        try:
                            msg = json.loads(line.decode("utf-8"))
                            self._on_control(msg.get("ch"), msg.get("v"))
                        except Exception:
                            pass
                    self._broadcast(line + b"\n", sender=conn)
        except OSError:
            pass
        finally:
            with self._lock:
                if conn in self._clients:
                    self._clients.remove(conn)
            try:
                conn.close()
            except OSError:
                pass

    def _broadcast(self, payload: bytes, sender: socket.socket) -> None:
        with self._lock:
            targets = [c for c in self._clients if c is not sender]
        for c in targets:
            try:
                c.sendall(payload)
            except OSError:
                pass

    def close(self) -> None:
        self._running = False
        try:
            self._srv.close()
        except OSError:
            pass
        with self._lock:
            for c in self._clients:
                try:
                    c.close()
                except OSError:
                    pass
            self._clients.clear()


def _relay_connect(relay_port: int) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect(("127.0.0.1", relay_port))
    return sock


def _send_msg(sock: socket.socket, lock: threading.Lock, channel: str, value: Any) -> None:
    raw = (json.dumps({"ch": channel, "v": value}, ensure_ascii=False) + "\n").encode("utf-8")
    with lock:
        try:
            sock.sendall(raw)
        except OSError:
            pass


def _run_worker(role: str, relay_port: int, device: str, udp_port: int, broker_ip: str, broker_port: int, verbose: bool) -> int:
    import ingescape as igs

    sock = _relay_connect(relay_port)
    send_lock = threading.Lock()
    stop_event = threading.Event()

    def _sig(signum: int, frame: object) -> None:
        del signum, frame
        stop_event.set()

    signal.signal(signal.SIGINT, _sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _sig)

    igs.log_set_console(verbose)
    igs.log_set_file(False, None)

    if role == "broker-engine":
        last_world_state: list[str] = [""]

        def _on_broker_agent_event(event: int, uuid: str, name: str, event_data: Any, my_data: Any) -> None:
            del uuid, event_data, my_data
            if event == igs.AGENT_KNOWS_US:
                if last_world_state[0]:
                    igs.output_set_string("world_state", last_world_state[0])
                if name in ("InputControllerAgent_P2", "ClickEconomyAgent_P2"):
                    _send_msg(sock, send_lock, "ctrl_p2_joined", name)
            elif event == igs.AGENT_EXITED:
                if name in ("InputControllerAgent_P2", "ClickEconomyAgent_P2"):
                    _send_msg(sock, send_lock, "ctrl_p2_left", name)

        igs.agent_set_name("GameEngineAgent")
        igs.observe_agent_events(_on_broker_agent_event, None)
        igs.output_create("world_state", igs.STRING_T, "")
        igs.output_create("kill_reward_p2", igs.STRING_T, "")
        igs.input_create("validated_action_p2", igs.STRING_T, "")
        igs.input_create("reset_game", igs.IMPULSION_T, None)
        igs.input_create("game_paused", igs.BOOL_T, False)
        igs.input_create("player_chat", igs.STRING_T, "")

        igs.observe_input("validated_action_p2", lambda _t, _n, _vt, v, _d: _send_msg(sock, send_lock, "p2_action", v), None)
        igs.observe_input("reset_game", lambda _t, _n, _vt, _v, _d: _send_msg(sock, send_lock, "p2_reset", True), None)
        igs.observe_input("game_paused", lambda _t, _n, _vt, v, _d: _send_msg(sock, send_lock, "p2_paused", bool(v)), None)
        igs.observe_input("player_chat", lambda _t, _n, _vt, v, _d: _send_msg(sock, send_lock, "p2_chat", v), None)

        igs.mapping_add("validated_action_p2", "ClickEconomyAgent_P2", "validated_action")
        igs.mapping_add("reset_game", "InputControllerAgent_P2", "reset_game")
        igs.mapping_add("game_paused", "InputControllerAgent_P2", "game_paused")
        igs.mapping_add("player_chat", "InputControllerAgent_P2", "player_chat")

        igs.broker_enable_with_endpoint(f"tcp://{broker_ip}:{broker_port}")
        igs.start_with_brokers(f"tcp://{broker_ip}:{_free_port()}")

    elif role == "broker-p1":
        igs.agent_set_name("InputControllerAgent_P1")
        igs.output_create("reset_game", igs.IMPULSION_T, None)
        igs.output_create("game_paused", igs.BOOL_T, False)
        igs.broker_add(f"tcp://{broker_ip}:{broker_port}")
        igs.start_with_brokers(f"tcp://{broker_ip}:{_free_port()}")

    elif role == "local-p2-eco":
        igs.agent_set_name("ClickEconomyAgent_P2")
        igs.output_create("validated_action", igs.STRING_T, "")
        igs.input_create("world_state", igs.STRING_T, "")
        igs.input_create("kill_reward", igs.STRING_T, "")
        igs.input_create("reset_game", igs.IMPULSION_T, None)
        igs.input_create("game_paused", igs.BOOL_T, False)

        igs.observe_input("world_state", lambda _t, _n, _vt, v, _d: _send_msg(sock, send_lock, "world_state", v), None)
        igs.observe_input("kill_reward", lambda _t, _n, _vt, v, _d: _send_msg(sock, send_lock, "kill_reward_p2", v), None)
        igs.observe_input("reset_game", lambda _t, _n, _vt, _v, _d: _send_msg(sock, send_lock, "p1_reset", True), None)
        igs.observe_input("game_paused", lambda _t, _n, _vt, v, _d: _send_msg(sock, send_lock, "p1_paused", bool(v)), None)

        igs.mapping_add("world_state", "GameEngineAgent", "world_state")
        igs.mapping_add("kill_reward", "GameEngineAgent", "kill_reward_p2")
        igs.mapping_add("reset_game", "InputControllerAgent_P1", "reset_game")
        igs.mapping_add("game_paused", "InputControllerAgent_P1", "game_paused")

        igs.start_with_device(device, udp_port)

    elif role == "local-p2-input":
        igs.agent_set_name("InputControllerAgent_P2")
        igs.output_create("reset_game", igs.IMPULSION_T, None)
        igs.output_create("game_paused", igs.BOOL_T, False)
        igs.output_create("player_chat", igs.STRING_T, "")
        igs.start_with_device(device, udp_port)

    else:
        raise ValueError(f"Unknown role: {role}")

    def _recv_loop() -> None:
        buf = b""
        sock.settimeout(0.5)
        while not stop_event.is_set():
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line:
                    continue
                try:
                    msg = json.loads(line.decode("utf-8"))
                except Exception:
                    continue
                ch = msg.get("ch")
                val = msg.get("v")
                if role == "broker-engine":
                    if ch == "world_state" and isinstance(val, str):
                        last_world_state[0] = val
                        igs.output_set_string("world_state", val)
                    elif ch == "kill_reward_p2" and isinstance(val, str):
                        igs.output_set_string("kill_reward_p2", val)
                elif role == "broker-p1":
                    if ch == "p1_reset":
                        igs.output_set_impulsion("reset_game")
                    elif ch == "p1_paused":
                        igs.output_set_bool("game_paused", bool(val))
                elif role == "local-p2-eco":
                    if ch == "p2_action" and isinstance(val, str):
                        igs.output_set_string("validated_action", val)
                elif role == "local-p2-input":
                    if ch == "p2_reset":
                        igs.output_set_impulsion("reset_game")
                    elif ch == "p2_paused":
                        igs.output_set_bool("game_paused", bool(val))
                    elif ch == "p2_chat" and isinstance(val, str):
                        igs.output_set_string("player_chat", val)

    t = threading.Thread(target=_recv_loop, daemon=True)
    t.start()

    try:
        while not stop_event.is_set() and igs.is_started():
            time.sleep(0.1)
    finally:
        stop_event.set()
        try:
            sock.close()
        except OSError:
            pass
        igs.stop()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Pont Ingescape TCP Broker <-> Bus local")
    parser.add_argument("--device", required=True, help="Interface locale Ingescape")
    parser.add_argument("--port", type=int, default=5670, help="Port UDP local (défaut : 5670)")
    parser.add_argument("--broker-ip", default="", help="IP d'écoute du broker TCP (auto par défaut)")
    parser.add_argument("--broker-port", type=int, default=5671, help="Port TCP du broker (défaut : 5671)")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--worker", default="", help=argparse.SUPPRESS)
    parser.add_argument("--relay-port", type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()

    broker_ip = args.broker_ip or _detect_lan_ip()

    if args.worker:
        return _run_worker(
            args.worker,
            args.relay_port,
            args.device,
            args.port,
            broker_ip,
            args.broker_port,
            args.verbose,
        )

    p2_active = threading.Event()
    p2_procs_lock = threading.Lock()
    local_p2_procs: list[subprocess.Popen[bytes]] = []

    def _spawn_worker(role: str) -> subprocess.Popen[bytes]:
        cmd = [
            sys.executable,
            __file__,
            "--worker",
            role,
            "--relay-port",
            str(hub.port),
            "--device",
            args.device,
            "--port",
            str(args.port),
            "--broker-ip",
            broker_ip,
            "--broker-port",
            str(args.broker_port),
        ]
        if args.verbose:
            cmd.append("--verbose")
        return subprocess.Popen(cmd)

    def _stop_procs(plist: list[subprocess.Popen[bytes]]) -> None:
        for p in reversed(plist):
            if p.poll() is None:
                try:
                    p.terminate()
                except OSError:
                    pass
        for p in plist:
            if p.poll() is None:
                try:
                    p.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    p.kill()

    def _on_control(ch: Any, val: Any) -> None:
        del val
        if ch == "ctrl_p2_joined":
            with p2_procs_lock:
                if not p2_active.is_set():
                    p2_active.set()
                    print("[TCP Bridge] Joueur 2 connecté ! Activation du relais local P2.", flush=True)
                    local_p2_procs.append(_spawn_worker("local-p2-eco"))
                    time.sleep(0.1)
                    local_p2_procs.append(_spawn_worker("local-p2-input"))
        elif ch == "ctrl_p2_left":
            with p2_procs_lock:
                if p2_active.is_set():
                    p2_active.clear()
                    print("[TCP Bridge] Joueur 2 déconnecté.", flush=True)
                    _stop_procs(local_p2_procs)
                    local_p2_procs.clear()

    hub = _RelayHub(on_control=_on_control)
    procs: list[subprocess.Popen[bytes]] = []
    stop_event = threading.Event()

    def _sig(signum: int, frame: object) -> None:
        del signum, frame
        stop_event.set()

    signal.signal(signal.SIGINT, _sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _sig)

    for role in ("broker-engine", "broker-p1"):
        procs.append(_spawn_worker(role))
        time.sleep(0.25 if role == "broker-engine" else 0.1)

    print(f"[TCP Bridge] Broker Ingescape actif sur tcp://{broker_ip}:{args.broker_port}", flush=True)

    try:
        while not stop_event.is_set():
            if any(p.poll() is not None for p in procs):
                break
            time.sleep(0.3)
    finally:
        with p2_procs_lock:
            _stop_procs(local_p2_procs)
            local_p2_procs.clear()
        _stop_procs(procs)
        hub.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
