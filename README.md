# Clash of Clicks (UPSSITECH / Ingescape)

Jeu 1v1 hybride (**Cookie Clicker × Age of War**, univers *Clash of Clans*) basé sur l'architecture distribuée *broker-free* **Ingescape** (port par défaut `5670`).

## Prérequis

* Python 3.10+
* Dépendances Python :
  * `ingescape` (runtime bus ZeroMQ/Zyre)
  * `pygame` (ou `pygame-ce`) pour les postes joueurs (`InputControllerAgent`)
* **Ingescape Whiteboard** (Moniteur 3) et optionnellement **Ingescape Circle** pour charger [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem)

## Lancement — Phase 2 (Système complet 1v1 + Whiteboard)

Remplacer `<iface>` par votre interface réseau (ex. `en0`, `eth0` ou `lo0` en local sur une seule machine).

### Option A : Avec Ingescape Circle (Recommandé en soutenance)
1. Ouvrir [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem) dans **Ingescape Circle** (tous les mappings P1, P2, `GameEngineAgent`, `CentralDisplayAgent` et `Whiteboard` sont pré-câblés).
2. Lancer **Whiteboard** (nom d'agent `Whiteboard`, port `5670`, interface `<iface>`).
3. Démarrer les agents Python dans l'ordre suivant :

```bash
# Terminal 1 : Moteur de combat 1D (50 ms)
python3 agents/game_engine/main.py --port 5670 --device <iface>

# Terminal 2 : Pilote Whiteboard central (15 FPS)
python3 agents/central_display/main.py --port 5670 --device <iface>

# Terminal 3 : Économie Joueur 1
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1

# Terminal 4 : Économie Joueur 2
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 2

# Terminal 5 : Poste Joueur 1 (Pygame + Mini-map + Unités Âge 1)
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1

# Terminal 6 : Poste Joueur 2 (Pygame + Mini-map + Unités Âge 1)
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 2
```

### Option B : Lancement autonome sans Circle (`--auto-map`)
L'option `--auto-map` câble automatiquement les mappings PUB/SUB entre tous les agents et le `Whiteboard` :

```bash
# Terminal 1 : Moteur de combat 1D
python3 agents/game_engine/main.py --port 5670 --device <iface> --auto-map

# Terminal 2 : Pilote Whiteboard central
python3 agents/central_display/main.py --port 5670 --device <iface> --auto-map

# Terminal 3 & 4 : Économies P1 et P2
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 2 --auto-map

# Terminal 5 & 6 : Postes Joueurs P1 et P2
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 2 --auto-map
```

*(Note : dans `agents/click_economy/main.py`, ajouter aussi les mappings `kill_reward <- GameEngineAgent` ou utiliser Circle pour la boucle complète de primes d'élimination).*

Options utiles :
* `--verbose` (`-v`) : active les logs console Ingescape.
* `--interactive_loop` (`-i`) : mode console sans fenêtre Pygame (`/click`, `/buy`, `/world`, `/reset`, `/state`, `/quit`).
* `--headless` : exécute Pygame avec `SDL_VIDEODRIVER=dummy`.

## Vérification & Validation (V&V)

Exécuter les suites de tests (bus Ingescape simulé en mémoire + Pygame headless par défaut) :

```bash
# Suite Phase 1 (Économie & Clicker)
python3 vv/scripts/test_phase1_clicker.py -v

# Suite Phase 2 (Moteur 1D, Whiteboard & Mini-map)
python3 vv/scripts/test_phase2_combat.py -v

# Smoke test live multi-agents sur bus Ingescape réel
python3 vv/scripts/test_phase2_combat.py --live --device lo0 --port 5670
```
