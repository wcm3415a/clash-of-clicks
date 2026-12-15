#!/usr/bin/env python3
# coding: utf-8
"""Lanceur multi-plateforme (Windows / macOS / Linux) pour Clash of Clicks."""

from __future__ import annotations

import argparse
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def _find_python() -> str:
    """Retourne l'exécutable Python du .venv local s'il existe, sinon sys.executable."""
    candidates = [
        ROOT_DIR / ".venv" / "Scripts" / "python.exe",
        ROOT_DIR / ".venv" / "bin" / "python",
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return sys.executable


def _detect_device(python_bin: str) -> str:
    """Détecte automatiquement la première interface réseau Ingescape non-loopback."""
    code = (
        "import ingescape as igs; "
        "devs = [d for d in igs.net_devices_list() if 'loopback' not in d.lower() and not d.startswith('lo')]; "
        "print(devs[0] if devs else (igs.net_devices_list()[0] if igs.net_devices_list() else ''))"
    )
    try:
        out = subprocess.check_output(
            [python_bin, "-c", code],
            cwd=str(ROOT_DIR),
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return out
    except Exception:
        pass
    return "Wi-Fi" if os.name == "nt" else "en0"


def _detect_lan_ip() -> str:
    """Détecte l'adresse IP LAN locale pour le mode TCP direct."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def _encode_room_code(ip: str) -> str:
    """Encode une IPv4 (ex. 172.20.10.2) en code court lisible (ex. AC14-0A02)."""
    try:
        packed = socket.inet_aton(ip)
        h = packed.hex().upper()
        return f"{h[:4]}-{h[4:]}"
    except OSError:
        return ip


def _decode_room_code(code_or_ip: str) -> str:
    """Décode un code court (AC14-0A02) ou une IPv4 brute en adresse IP."""
    raw = code_or_ip.strip()
    cleaned = raw.replace("-", "").replace(" ", "")
    if len(cleaned) == 8:
        try:
            return socket.inet_ntoa(bytes.fromhex(cleaned))
        except ValueError:
            pass
    return raw


def _find_whiteboard() -> tuple[Path, Path] | None:
    """Retourne (exécutable, working_dir) du Whiteboard s'il est trouvé localement."""
    win_wb = ROOT_DIR / "Whiteboard-win64" / "Whiteboard-win64" / "Whiteboard.exe"
    if win_wb.is_file():
        return win_wb, win_wb.parent
    mac_wb = Path("/Applications/Whiteboard.app/Contents/MacOS/Whiteboard")
    if mac_wb.is_file():
        return mac_wb, mac_wb.parent
    return None


def _terminate_all(procs: list[subprocess.Popen[bytes]]) -> None:
    """Arrête proprement tous les processus lancés."""
    for proc in reversed(procs):
        if proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
    deadline = time.monotonic() + 2.0
    for proc in procs:
        remaining = max(0.0, deadline - time.monotonic())
        if proc.poll() is None:
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                proc.kill()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Lanceur simple Clash of Clicks (solo, host, join, 1v1)."
    )
    parser.add_argument(
        "mode",
        choices=["solo", "host", "join", "1v1"],
        help="solo (1J vs IA), host (PC 1 duo), join (PC 2 duo), 1v1 (2J sur 1 PC)",
    )
    parser.add_argument("-d", "--device", default="", help="Interface réseau Ingescape (auto par défaut)")
    parser.add_argument("-p", "--port", type=int, default=5670, help="Port Ingescape (défaut : 5670)")
    parser.add_argument("--tcp", action="store_true", help="[host] Active le mode TCP direct (actif par défaut sur host)")
    parser.add_argument("--no-tcp", action="store_true", help="[host] Désactive le pont TCP (LAN multicast seul)")
    parser.add_argument("--tcp-port", type=int, default=5671, help="Port du broker TCP (défaut : 5671)")
    parser.add_argument("--connect", default="", help="[join] Code de partie (ex. AC14-0A02) ou IP de l'hôte")
    parser.add_argument("--difficulty", choices=["easy", "medium", "hard"], default="medium")
    parser.add_argument("--no-auto-map", action="store_true", help="Désactive --auto-map (Circle)")
    parser.add_argument("--no-whiteboard", action="store_true", help="Ne lance pas Whiteboard automatiquement")
    parser.add_argument("--headless", action="store_true", help="Pygame en mode headless")
    parser.add_argument("-v", "--verbose", action="store_true", help="Logs Ingescape détaillés")
    args = parser.parse_args()

    python_bin = _find_python()
    device = args.device or _detect_device(python_bin)
    lan_ip = _detect_lan_ip()
    room_code = _encode_room_code(lan_ip)
    use_host_tcp = (args.mode == "host") and (not args.no_tcp)

    connect_target = args.connect.strip()
    if args.mode == "join" and not connect_target and sys.stdin.isatty():
        try:
            entered = input(
                "Code de la partie donné par l'hôte (ex. AC14-0A02 ou IP, vide = LAN auto) : "
            ).strip()
            if entered:
                connect_target = entered
        except EOFError:
            pass

    common = ["--port", str(args.port), "--device", device]
    if not args.no_auto_map:
        common.append("--auto-map")
    if args.verbose:
        common.append("--verbose")

    join_common = list(common)
    if args.mode == "join" and connect_target:
        decoded = _decode_room_code(connect_target)
        broker_arg = decoded
        if ":" not in broker_arg.replace("tcp://", ""):
            broker_arg = f"{broker_arg}:{args.tcp_port}"
        join_common = ["--broker", broker_arg]
        if not args.no_auto_map:
            join_common.append("--auto-map")
        if args.verbose:
            join_common.append("--verbose")

    input_extra = list(common)
    if args.headless:
        input_extra.append("--headless")

    join_input_extra = list(join_common)
    if args.headless:
        join_input_extra.append("--headless")

    procs: list[subprocess.Popen[bytes]] = []

    def _sig_handler(signum: int, frame: object) -> None:
        del signum, frame
        _terminate_all(procs)
        sys.exit(0)

    signal.signal(signal.SIGINT, _sig_handler)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _sig_handler)

    print("================================================================")
    print(f"  Clash of Clicks — Mode : {args.mode}")
    if use_host_tcp:
        print(f"  CODE DE LA PARTIE : {room_code}   (IP : {lan_ip}, port TCP {args.tcp_port})")
        print(f"  Ton ami lance     : python3 scripts/play.py join --connect {room_code}")
    elif args.mode == "join" and connect_target:
        print(f"  Connexion à l'hôte : {connect_target} -> {_decode_room_code(connect_target)}:{args.tcp_port}")
    else:
        print(f"  Device : {device} | Port : {args.port} | Auto-map : {not args.no_auto_map}")
    print("  Ctrl+C ou fermer la fenêtre de jeu pour tout arrêter.")
    print("================================================================")

    if use_host_tcp:
        bridge_cmd = [
            python_bin,
            "scripts/tcp_bridge.py",
            "--device",
            device,
            "--port",
            str(args.port),
            "--broker-ip",
            lan_ip,
            "--broker-port",
            str(args.tcp_port),
        ]
        if args.verbose:
            bridge_cmd.append("--verbose")
        procs.append(subprocess.Popen(bridge_cmd, cwd=str(ROOT_DIR)))
        time.sleep(0.5)

    if args.mode in ("solo", "host", "1v1") and not args.no_whiteboard:
        wb = _find_whiteboard()
        if wb is not None:
            wb_exe, wb_cwd = wb
            procs.append(
                subprocess.Popen(
                    [str(wb_exe), "--device", device, "--port", str(args.port)],
                    cwd=str(wb_cwd),
                )
            )
            time.sleep(2.0)
        else:
            print("[Info] Whiteboard non trouvé localement : lance-le manuellement.")

    if args.mode in ("solo", "host", "1v1"):
        procs.append(subprocess.Popen([python_bin, "agents/game_engine/main.py", *common], cwd=str(ROOT_DIR)))
        time.sleep(0.3)
        procs.append(subprocess.Popen([python_bin, "agents/central_display/main.py", *common], cwd=str(ROOT_DIR)))
        time.sleep(0.3)
        procs.append(subprocess.Popen([python_bin, "agents/click_economy/main.py", "--player", "1", *common], cwd=str(ROOT_DIR)))
        time.sleep(0.2)

    if args.mode == "solo":
        procs.append(
            subprocess.Popen(
                [python_bin, "agents/enemy_ai/main.py", "--difficulty", args.difficulty, *common],
                cwd=str(ROOT_DIR),
            )
        )
        time.sleep(0.2)

    if args.mode in ("join", "1v1"):
        p2_args = join_common if args.mode == "join" else common
        procs.append(subprocess.Popen([python_bin, "agents/click_economy/main.py", "--player", "2", *p2_args], cwd=str(ROOT_DIR)))
        time.sleep(0.2)

    if args.mode in ("solo", "host", "1v1"):
        procs.append(subprocess.Popen([python_bin, "agents/input_controller/main.py", "--player", "1", *input_extra], cwd=str(ROOT_DIR)))

    if args.mode in ("join", "1v1"):
        p2_in_args = join_input_extra if args.mode == "join" else input_extra
        procs.append(subprocess.Popen([python_bin, "agents/input_controller/main.py", "--player", "2", *p2_in_args], cwd=str(ROOT_DIR)))

    try:
        while True:
            if any(p.poll() is not None for p in procs):
                break
            time.sleep(0.4)
    finally:
        _terminate_all(procs)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
