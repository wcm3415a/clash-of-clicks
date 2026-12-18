#!/usr/bin/env bash
# Lancement Mode 1v1 (2 Joueurs Humains) — Clash of Clicks (UPSSITECH / Ingescape)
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

Lance les 6 agents du mode 1v1 (Joueur 1 vs Joueur 2) :
  1. GameEngineAgent
  2. CentralDisplayAgent
  3. ClickEconomyAgent_P1 & ClickEconomyAgent_P2
  4. InputControllerAgent_P1 & InputControllerAgent_P2

Options :
  -d, --device <iface>       Interface réseau Ingescape (défaut : en0)
  -p, --port <port>          Port autodiscovery / broker Ingescape (défaut : 5670)
  -b, --broker <ip[:port]>   Active le mode Broker TCP natif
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
  echo "[Clash of Clicks] Arrêt des agents 1v1..."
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
  echo "[Clash of Clicks] Tous les agents sont arrêtés."
}

trap cleanup SIGINT SIGTERM EXIT

if [ -n "$BROKER" ]; then
  ENGINE_ARGS=(--port "$PORT" --broker "$BROKER" --broker-host)
  DISPLAY_ARGS=(--port "$PORT" --device "$DEVICE" --broker "$BROKER")
  CLIENT_ARGS=(--port "$PORT" --broker "$BROKER")
else
  ENGINE_ARGS=(--port "$PORT" --device "$DEVICE")
  DISPLAY_ARGS=(--port "$PORT" --device "$DEVICE")
  CLIENT_ARGS=(--port "$PORT" --device "$DEVICE")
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
echo "  Clash of Clicks — Mode 1v1 (Joueur 1 vs Joueur 2)"
if [ -n "$BROKER" ]; then
  echo "  Broker TCP : $BROKER | Port : $PORT | Whiteboard Device : $DEVICE | Auto-map : $AUTO_MAP"
else
  echo "  Device : $DEVICE | Port : $PORT | Auto-map : $AUTO_MAP"
fi
echo "  Rappel : Lancez Ingescape Whiteboard sur --device $DEVICE --port $PORT"
echo "  Appuyez sur Ctrl+C pour arrêter proprement tous les agents."
echo "================================================================"

cd "$ROOT_DIR"

"$PYTHON_BIN" "$ROOT_DIR/agents/game_engine/main.py" "${ENGINE_ARGS[@]}" &
PIDS+=($!)
sleep 0.3

"$PYTHON_BIN" "$ROOT_DIR/agents/central_display/main.py" "${DISPLAY_ARGS[@]}" &
PIDS+=($!)
sleep 0.3

"$PYTHON_BIN" "$ROOT_DIR/agents/click_economy/main.py" --player 1 "${CLIENT_ARGS[@]}" &
PIDS+=($!)
sleep 0.2

"$PYTHON_BIN" "$ROOT_DIR/agents/click_economy/main.py" --player 2 "${CLIENT_ARGS[@]}" &
PIDS+=($!)
sleep 0.2

"$PYTHON_BIN" "$ROOT_DIR/agents/input_controller/main.py" --player 1 "${INPUT_ARGS[@]}" &
PIDS+=($!)
sleep 0.2

"$PYTHON_BIN" "$ROOT_DIR/agents/input_controller/main.py" --player 2 "${INPUT_ARGS[@]}" &
PIDS+=($!)

# Attend la fermeture d'une interface joueur ou d'un agent critique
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
