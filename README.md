# Clash of Clicks (UPSSITECH / Ingescape)

Jeu 1v1 hybride (**Cookie Clicker × Age of War**, univers *Clash of Clans*) basé sur l'architecture distribuée *broker-free* **Ingescape** (port par défaut `5670`).

## Prérequis

* Python 3.10+
* Dépendances Python :
  * `ingescape` (runtime bus ZeroMQ/Zyre)
  * `pygame` (ou `pygame-ce`) pour les postes joueurs (`InputControllerAgent`)
* Optionnel : **Ingescape Circle** pour charger [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem)

## Lancement — Phase 1 (Prototype Clicker)

### Option A : Avec Ingescape Circle
1. Ouvrir [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem) dans Ingescape Circle (les mappings P1 et P2 sont pré-câblés).
2. Démarrer l'agent d'économie puis l'interface joueur (remplacer `<iface>` par votre interface réseau, ex. `en0` ou `lo0`) :

```bash
# Terminal 1 : Économie Joueur 1
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1

# Terminal 2 : Poste Joueur 1 (Pygame)
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1
```

Pour lancer un second poste joueur (`_P2`), démarrer les mêmes scripts avec `--player 2`.

### Option B : Lancement autonome sans Circle (`--auto-map`)
L'option `--auto-map` configure automatiquement les mappings Ingescape entre `InputControllerAgent_P<id>` et `ClickEconomyAgent_P<id>` :

```bash
# Terminal 1 : Économie Joueur 1
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1 --auto-map

# Terminal 2 : Poste Joueur 1 (Pygame)
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1 --auto-map
```

Options utiles :
* `--verbose` (`-v`) : active les logs console Ingescape.
* `--interactive_loop` (`-i`) : mode console sans fenêtre Pygame (`/click`, `/buy`, `/reset`, `/state`, `/quit`).
* `--headless` : exécute Pygame avec `SDL_VIDEODRIVER=dummy`.

## Vérification & Validation (V&V)

Exécuter la suite de tests Phase 1 (fonctionne avec un bus Ingescape simulé en mémoire, ou `--live` sur un bus réel) :

```bash
python3 vv/scripts/test_phase1_clicker.py -v
```
