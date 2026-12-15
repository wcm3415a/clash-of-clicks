#!/usr/bin/env bash
# Lancement Mode Hébergeur LAN (PC 1 — Sans IA ni P2 local) — Clash of Clicks (UPSSITECH / Ingescape)
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

DEVICE="en0"
PORT="5670"
BROKER=""
AUTO_MAP=1
HEADLESS=0
VERBOSE=0
PYTHON_BIN="${PYTHON_BIN:-python3}"

print_usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Lance les 4 agents du PC 1 Hébergeur (Mode 2 Joueurs LAN) :
  1. GameEngineAgent
  2. CentralDisplayAgent
  3. ClickEconomyAgent_P1
  4. InputControllerAgent_P1

Le Joueur 2 doit lancer ./scripts/launch_p2_remote.sh sur son PC (même réseau IPv4 & port).

Options :
  -d, --device <iface>       Interface réseau Ingescape (défaut : en0, utilisée pour Whiteboard)
  -p, --port <port>          Port autodiscovery / broker Ingescape (défaut : 5670)
  -b, --broker <ip[:port]>   Active le mode Broker TCP natif (contourne les blocages UDP)
      --no-auto-map          Désactive --auto-map (si mappings gérés via Ingescape Circle)
      --headless             Lance Pygame avec SDL_VIDEODRIVER=dummy
  -v, --verbose              Active les logs console Ingescape
  -h, --help                 Affiche cette aide
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    -d|--device)
      [ $# -ge 2 ] || { echo "Erreur: --device attend un argument." >&2; exit 2; }
      DEVICE="$2"
      shift 2
      ;;
    -p|--port)
      [ $# -ge 2 ] || { echo "Erreur: --port attend un argument." >&2; exit 2; }
      PORT="$2"
      shift 2
      ;;
    -b|--broker)
      [ $# -ge 2 ] || { echo "Erreur: --broker attend un argument." >&2; exit 2; }
      BROKER="$2"
      shift 2
      ;;
    --no-auto-map)
      AUTO_MAP=0
      shift
      ;;
    --headless)
      HEADLESS=1
      shift
      ;;
    -v|--verbose)
      VERBOSE=1
      shift
      ;;
    -h|--help)
      print_usage
      exit 0
      ;;
    *)
      echo "Option inconnue : $1" >&2
      print_usage >&2
      exit 2
      ;;
  esac
done

PIDS=()
CLEANED_UP=0

cleanup() {
  if [ "$CLEANED_UP" -eq 1 ]; then
    return
  fi
  CLEANED_UP=1
  echo ""
  echo "[Clash of Clicks] Arrêt des agents Hébergeur LAN (PC 1)..."
  local i pid
  for (( i=${#PIDS[@]}-1; i>=0; i-- )); do
    pid="${PIDS[$i]}"
    if kill -0 "$pid" 2>/dev/null; then
      kill -INT "$pid" 2>/dev/null || true
    fi
  done

  local elapsed=0
  while [ "$elapsed" -lt 20 ]; do
    local still_alive=0
    for pid in "${PIDS[@]}"; do
      if kill -0 "$pid" 2>/dev/null; then
        still_alive=1
        break
      fi
    done
    [ "$still_alive" -eq 0 ] && break
    sleep 0.1
    elapsed=$((elapsed + 1))
  done

  for pid in "${PIDS[@]}"; do
    if kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
    fi
  done
  sleep 0.2
  for pid in "${PIDS[@]}"; do
    if kill -0 "$pid" 2>/dev/null; then
      kill -KILL "$pid" 2>/dev/null || true
    fi
  done
  wait 2>/dev/null || true
  echo "[Clash of Clicks] Agents Hébergeur LAN (PC 1) arrêtés."
}

trap cleanup SIGINT SIGTERM EXIT

COMMON_ARGS=(--port "$PORT")
if [ -n "$BROKER" ]; then
  ENGINE_ARGS=("${COMMON_ARGS[@]}" --broker "$BROKER" --broker-host)
  DISPLAY_ARGS=("${COMMON_ARGS[@]}" --device "$DEVICE" --broker "$BROKER")
  CLIENT_ARGS=("${COMMON_ARGS[@]}" --broker "$BROKER")
else
  ENGINE_ARGS=("${COMMON_ARGS[@]}" --device "$DEVICE")
  DISPLAY_ARGS=("${COMMON_ARGS[@]}" --device "$DEVICE")
  CLIENT_ARGS=("${COMMON_ARGS[@]}" --device "$DEVICE")
fi

if [ "$AUTO_MAP" -eq 1 ]; then
  ENGINE_ARGS+=(--auto-map)
  DISPLAY_ARGS+=(--auto-map)
  CLIENT_ARGS+=(--auto-map)
fi
if [ "$VERBOSE" -eq 1 ]; then
  ENGINE_ARGS+=(--verbose)
  DISPLAY_ARGS+=(--verbose)
  CLIENT_ARGS+=(--verbose)
fi

INPUT_ARGS=("${CLIENT_ARGS[@]}")
[ "$HEADLESS" -eq 1 ] && INPUT_ARGS+=(--headless)

echo "================================================================"
echo "  Clash of Clicks — Mode Hébergeur LAN (PC 1 / Joueur 1)"
echo "  Agents : GameEngine + CentralDisplay + P1 (sans IA ni P2 local)"
if [ -n "$BROKER" ]; then
  echo "  Broker TCP : $BROKER | Port : $PORT | Whiteboard Device : $DEVICE | Auto-map : $AUTO_MAP"
  echo "  Rappel : Lancez Ingescape Whiteboard sur --device $DEVICE --port $PORT"
  echo "  Sur PC 2 (Joueur 2) : ./scripts/launch_p2_remote.sh --broker $BROKER --port $PORT"
else
  echo "  Device : $DEVICE | Port : $PORT | Auto-map : $AUTO_MAP"
  echo "  Rappel : Lancez Ingescape Whiteboard sur --device $DEVICE --port $PORT"
  echo "  Sur PC 2 (Joueur 2) : ./scripts/launch_p2_remote.sh --device <iface_pc2> --port $PORT"
fi
echo "  Appuyez sur Ctrl+C pour arrêter proprement tous les agents."
echo "================================================================"

if [ -z "$BROKER" ] && command -v ifconfig >/dev/null 2>&1; then
  IF_INFO="$(ifconfig "$DEVICE" 2>/dev/null || true)"
  if printf '%s\n' "$IF_INFO" | grep -q "0xffffffff"; then
    echo "[Attention] $DEVICE a un masque /32 (0xffffffff, ex. CLAT46/IPv6-only) : la découverte UDP LAN risque d'être bloquée." >&2
  fi
fi

cd "$ROOT_DIR"

"$PYTHON_BIN" "$ROOT_DIR/agents/game_engine/main.py" "${ENGINE_ARGS[@]}" &
PIDS+=($!)
sleep 0.4

"$PYTHON_BIN" "$ROOT_DIR/agents/central_display/main.py" "${DISPLAY_ARGS[@]}" &
PIDS+=($!)
sleep 0.3

"$PYTHON_BIN" "$ROOT_DIR/agents/click_economy/main.py" --player 1 "${CLIENT_ARGS[@]}" &
PIDS+=($!)
sleep 0.2

"$PYTHON_BIN" "$ROOT_DIR/agents/input_controller/main.py" --player 1 "${INPUT_ARGS[@]}" &
PIDS+=($!)

while [ "$CLEANED_UP" -eq 0 ]; do
  local_alive=0
  for pid in "${PIDS[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then
      local_alive=1
      break
    fi
  done
  if [ "$local_alive" -eq 1 ]; then
    break
  fi
  sleep 0.5
done

cleanup
