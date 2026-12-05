# Clash of Clicks (UPSSITECH / Ingescape)

Jeu 1v1 hybride (**Cookie Clicker × Age of War**, univers *Clash of Clans*) basé sur l'architecture distribuée *broker-free* **Ingescape** (port par défaut `5670`).

## Prérequis

* Python 3.10+
* Dépendances Python :
  * `ingescape` (runtime bus ZeroMQ/Zyre)
  * `pygame` (ou `pygame-ce`) pour les postes joueurs (`InputControllerAgent`)
* **Ingescape Whiteboard** (Moniteur 3) et optionnellement **Ingescape Circle** pour charger [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem)

## Lancement — Phase 3 (Système complet : 4 Âges, Tourelles, Sorts, IA)

Remplacer `<iface>` par votre interface réseau (ex. `en0`, `eth0` ou `lo0` en local).

### Mode 1v1 Humain vs Humain (avec Ingescape Circle ou `--auto-map`)
1. Ouvrir [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem) dans **Ingescape Circle** (ou ajouter `--auto-map` sur chaque commande Python).
2. Lancer **Whiteboard** (nom d'agent `Whiteboard`, port `5670`, interface `<iface>`).
3. Démarrer les agents dans l'ordre suivant :

```bash
# Terminal 1 : Moteur de combat 1D (50 ms)
python3 agents/game_engine/main.py --port 5670 --device <iface> --auto-map

# Terminal 2 : Pilote Whiteboard central (15 FPS)
python3 agents/central_display/main.py --port 5670 --device <iface> --auto-map

# Terminal 3 & 4 : Économies P1 et P2
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 2 --auto-map

# Terminal 5 & 6 : Postes Joueurs P1 et P2 (Pygame)
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 2 --auto-map
```

### Mode Solo Humain vs IA (`EnemyAIAgent`)
Remplacer les agents `_P2` par `EnemyAIAgent` (`--difficulty easy|medium|hard`) :

```bash
python3 agents/game_engine/main.py --port 5670 --device <iface> --auto-map
python3 agents/central_display/main.py --port 5670 --device <iface> --auto-map
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/enemy_ai/main.py --port 5670 --device <iface> --difficulty medium --auto-map
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1 --auto-map
```

Options utiles :
* `--verbose` (`-v`) : active les logs console Ingescape.
* `--interactive_loop` (`-i`) : mode console sans fenêtre Pygame (`/click`, `/buy`, `/world`, `/reset`, `/state`, `/quit`).
* `--headless` : exécute Pygame avec `SDL_VIDEODRIVER=dummy`.

## Vérification & Validation (V&V)

Exécuter les trois suites de tests (bus Ingescape simulé en mémoire + Pygame headless par défaut) :

```bash
# Phase 1 : Économie & Clicker
python3 vv/scripts/test_phase1_clicker.py -v

# Phase 2 : Moteur 1D, Whiteboard & Mini-map
python3 vv/scripts/test_phase2_combat.py -v

# Phase 3 : 4 Âges, Tourelles, 12 Unités, 4 Sorts & EnemyAI
python3 vv/scripts/test_phase3_progression.py -v
```
