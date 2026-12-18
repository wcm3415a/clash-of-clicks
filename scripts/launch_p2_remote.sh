#!/usr/bin/env bash
# Lancement Joueur 2 distant (PC 2 sur réseau LAN) — Clash of Clicks (UPSSITECH / Ingescape)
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

Lance uniquement les 2 agents du Joueur 2 sur un deuxième PC (réseau LAN) :
  1. ClickEconomyAgent_P2
  2. InputControllerAgent_P2

Pré-requis sur le PC 1 (même réseau local & même port) :
  GameEngineAgent, CentralDisplayAgent, ClickEconomyAgent_P1, InputControllerAgent_P1 et Whiteboard.

Options :
  -d, --device <iface>       Interface réseau Ingescape (défaut : en0)
  -p, --port <port>          Port autodiscovery / broker Ingescape (défaut : 5670)
  -b, --broker <ip[:port]>   Connexion TCP directe au broker du PC 1 (recommandé si UDP bloqué)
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
  echo "[Clash of Clicks] Arrêt des agents Joueur 2 distant..."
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
  echo "[Clash of Clicks] Agents Joueur 2 arrêtés."
}

trap cleanup SIGINT SIGTERM EXIT

if [ -n "$BROKER" ]; then
  COMMON_ARGS=(--port "$PORT" --broker "$BROKER")
else
  COMMON_ARGS=(--port "$PORT" --device "$DEVICE")
fi
[ "$AUTO_MAP" -eq 1 ] && COMMON_ARGS+=(--auto-map)
[ "$VERBOSE" -eq 1 ] && COMMON_ARGS+=(--verbose)

INPUT_ARGS=("${COMMON_ARGS[@]}")
[ "$HEADLESS" -eq 1 ] && INPUT_ARGS+=(--headless)

echo "================================================================"
echo "  Clash of Clicks — Poste Joueur 2 Distant (Réseau LAN)"
echo "  Agents : ClickEconomyAgent_P2 + InputControllerAgent_P2"
if [ -n "$BROKER" ]; then
  echo "  Mode : Broker TCP ($BROKER) | Port : $PORT | Auto-map : $AUTO_MAP"
else
  echo "  Device : $DEVICE | Port : $PORT | Auto-map : $AUTO_MAP"
fi
echo "  Connecté au GameEngineAgent du PC 1 sur le même réseau/port."
echo "  Appuyez sur Ctrl+C pour arrêter proprement."
echo "================================================================"

cd "$ROOT_DIR"

"$PYTHON_BIN" "$ROOT_DIR/agents/click_economy/main.py" --player 2 "${COMMON_ARGS[@]}" &
PIDS+=($!)
sleep 0.2

"$PYTHON_BIN" "$ROOT_DIR/agents/input_controller/main.py" --player 2 "${INPUT_ARGS[@]}" &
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
