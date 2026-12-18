# Clash of Clicks (UPSSITECH / Ingescape)

Jeu 1v1 hybride (**Cookie Clicker × Age of War**, univers *Clash of Clans*) basé sur l'architecture distribuée *broker-free* **Ingescape** (port par défaut `5670`, 3 moniteurs : 2 postes joueurs Pygame + 1 Whiteboard central partagé).

---

## 1. Prérequis & Installation

* **Python 3.10+**
* **Dépendances Python :**
  ```bash
  pip install ingescape pygame-ce
  ```
  *(ou `pygame` à la place de `pygame-ce`)*
* **Outils Ingescape :**
  * **Ingescape Whiteboard** (Moniteur 3 — lancer l'agent nommé `Whiteboard` sur le même port et la même interface réseau).
  * **Ingescape Circle** (optionnel — pour charger visuellement la topologie [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem)).

---

## 2. Lancement Rapide (Scripts en une commande)

Démarrer d'abord **Ingescape Whiteboard** (`Whiteboard`, port `5670`, interface `<iface>`, par défaut `en0` sur macOS ou `eth0`/`lo0` sous Linux), puis exécuter l'un des scripts suivants depuis la racine du dépôt :

### Mode Solo (Joueur 1 vs `EnemyAIAgent`)
```bash
./scripts/launch_solo.sh --device en0 --port 5670
```
Option de difficulté IA (`easy`, `medium`, `hard`, défaut `medium`) :
```bash
./scripts/launch_solo.sh --device en0 --port 5670 --difficulty hard
```

### Mode 1v1 (Joueur 1 vs Joueur 2)
```bash
./scripts/launch_1v1.sh --device en0 --port 5670
```

### Mode Test Sandbox (Sélection d'Âge + Or/XP illimités + Bot Miroir)
Ce mode est **exclusivement accessible** via le script `launch_test.sh` (menu de sélection directe de l'Âge 1 à 5, argent/XP illimités, sort chargé en permanence et bot J2 miroir qui reproduit toutes les actions de J1).

Lancement complet **avec Ingescape Whiteboard en une seule commande** :
```bash
./scripts/launch_test.sh --with-whiteboard --device en0 --port 5670
```
*(Sans `--with-whiteboard` si Whiteboard est déjà ouvert manuellement.)*

### Mode 2 Joueurs en Réseau LAN (2 PC distincts)
Sur le **PC 1 (Hébergeur / Host)** — lance `Whiteboard` puis uniquement les 4 agents P1 + moteur + affichage central (sans IA ni P2 local) :
```bash
./scripts/launch_p1_host.sh --device en0 --port 5670
```
Sur le **PC 2 (Rejoindre / Join)** — même sous-réseau IPv4 local (pas d'adresse `/32` CLAT46 ni Wi-Fi à isolation client) et même port `5670` pour lancer uniquement `ClickEconomyAgent_P2` et `InputControllerAgent_P2` :
```bash
./scripts/launch_p2_remote.sh --device en0 --port 5670
```

### Mode Broker TCP direct (`--broker <IP_PC1>`, sans broadcast UDP)
Si le broadcast UDP est bloqué (Wi-Fi d'école/campus, partage mobile, VPN/Tailscale), utilisez le **mode Broker TCP natif d'Ingescape** :
* **PC 1 (Hébergeur)** — `Whiteboard` tourne en local (ex. `--device en0` ou `feth0` sur macOS), et `GameEngineAgent` héberge le broker TCP sur `<IP_PC1>` (ex. `192.168.1.24` ou IP Tailscale) :
  ```bash
  ./scripts/launch_p1_host.sh --broker <IP_PC1> --device en0 --port 5670
  ```
* **PC 2 (Rejoindre — macOS / Linux)** :
  ```bash
  ./scripts/launch_p2_remote.sh --broker <IP_PC1> --port 5670
  ```
* **PC 2 (Rejoindre — Windows PowerShell, 2 terminaux)** :
  ```powershell
  python agents/click_economy/main.py --player 2 --broker <IP_PC1> --port 5670 --auto-map
  python agents/input_controller/main.py --player 2 --broker <IP_PC1> --port 5670 --auto-map
  ```

Options communes aux scripts :
* `-d, --device <iface>` : interface réseau Ingescape (défaut : `en0`).
* `-p, --port <port>` : port d'autodiscovery / broker Ingescape (défaut : `5670`).
* `-b, --broker <ip[:port]>` : active la connexion directe par broker TCP (sans broadcast UDP).
* `--no-auto-map` : désactive l'auto-câblage Python (à utiliser si les liens sont déployés via **Ingescape Circle**).
* `--headless` : exécute Pygame avec `SDL_VIDEODRIVER=dummy`.
* `-v, --verbose` : active les logs console Ingescape.
* **Arrêt propre :** appuyer sur `Ctrl+C` (`SIGINT`) dans le terminal lanceur pour arrêter proprement tous les agents dans l'ordre inverse.

---

## 3. Utilisation avec Ingescape Circle (`clash_of_clicks.igssystem`)

1. Ouvrir **Ingescape Circle** et charger le fichier [platform/clash_of_clicks.igssystem](platform/clash_of_clicks.igssystem).
2. Démarrer **Whiteboard** (`Whiteboard`, port `5670`, interface `<iface>`).
3. Lancer les scripts avec `--no-auto-map` (ou démarrer chaque agent manuellement sans `--auto-map`) :
   ```bash
   ./scripts/launch_1v1.sh --device en0 --port 5670 --no-auto-map
   ```
4. Les mappings PUB/SUB entre `InputControllerAgent_P1/_P2`, `ClickEconomyAgent_P1/_P2`, `GameEngineAgent`, `CentralDisplayAgent`, `Whiteboard` et `EnemyAIAgent` sont automatiquement appliqués par Circle.

---

## 4. Lancement Manuel Agent par Agent (Ordre de démarrage)

Remplacer `<iface>` par votre interface réseau (`en0`, `eth0`, `lo0`, etc.) :

### Mode 1v1 (6 agents + Whiteboard)
```bash
# 1. Moteur de combat 1D (50 ms)
python3 agents/game_engine/main.py --port 5670 --device <iface> --auto-map

# 2. Pilote Whiteboard central (15 FPS)
python3 agents/central_display/main.py --port 5670 --device <iface> --auto-map

# 3. Économies privées P1 et P2
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 2 --auto-map

# 4. Postes Joueurs Pygame P1 et P2
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 2 --auto-map
```

### Mode Solo (5 agents + Whiteboard)
Remplacer `ClickEconomyAgent_P2` et `InputControllerAgent_P2` par `EnemyAIAgent` :
```bash
python3 agents/game_engine/main.py --port 5670 --device <iface> --auto-map
python3 agents/central_display/main.py --port 5670 --device <iface> --auto-map
python3 agents/click_economy/main.py --port 5670 --device <iface> --player 1 --auto-map
python3 agents/enemy_ai/main.py --port 5670 --device <iface> --difficulty medium --auto-map
python3 agents/input_controller/main.py --port 5670 --device <iface> --player 1 --auto-map
```

---

## 5. Contrôles Joueur, Village & Fin de Partie

* **Écran d'accueil :** choix entre **1 Joueur (vs IA — Facile/Moyen/Difficile)** et **2 Joueurs (Réseau LAN — port 5670)** avec rappel de la commande PC 2 (`./scripts/launch_p2_remote.sh`).
* **Mon Village :** vue évolutive de l'HDV (Âge 1 → 4) et des 6 bâtiments de farm/mines achetés qui apparaissent et s'améliorent visuellement avec leur niveau.
* **Clic sur le coffre** ou `Espace` : récolter de l'Or manuellement (`click_farm`).
* **Touches `1` / `2` / `3`** : recruter une des 3 troupes de l'onglet d'Âge sélectionné.
* **Touche `U`** : passer à l'Âge supérieur (Âge 1 → 4).
* **Touche `S`** : déclencher le Sort ultime de l'Âge courant lorsque la jauge atteint 100 %.
* **Touche `M` ou bouton `[M] Son / Muet`** : activer ou couper la bande-son officielle (*"Glorious Morning"* / `assets/audio/age_of_war/01. Age of War - Theme Song.mp3`) ainsi que les effets sonores MP3 de combat (voir `assets/audio/ATTRIBUTION.txt`).
* **Bouton `Reset` / Fin de partie (`[R] Rejouer (Reset)`)** : lorsque les PV d'un HDV tombent à 0, les écrans joueurs et le Whiteboard affichent les statistiques complètes du match (**temps écoulé**, **clics effectués**, **troupes déployées**, **âge atteint**). Un clic sur **Rejouer** (ou touche `R`) émet `reset_game` et réinitialise proprement tous les agents.

---

## 6. Vérification & Validation (Suite V&V Complète)

### Mode simulé (bus Ingescape en mémoire + Whiteboard simulé + Pygame headless)
```bash
# Phase 1 : Économie & Clicker
python3 vv/scripts/test_phase1_clicker.py -v

# Phase 2 : Moteur 1D, Whiteboard & Mini-map
python3 vv/scripts/test_phase2_combat.py -v

# Phase 3 : 4 Âges, Tourelles, 12 Unités, 4 Sorts & EnemyAI
python3 vv/scripts/test_phase3_progression.py -v

# Phase 4 : Fin de partie, Rejouabilité, Tolérance aux pannes & Traçabilité
python3 vv/scripts/test_phase4_robustness.py -v
```

### Mode live (sous-processus Ingescape réels)
```bash
python3 vv/scripts/test_phase1_clicker.py --live --device lo0 --port 5670
python3 vv/scripts/test_phase2_combat.py --live --device lo0 --port 5670
python3 vv/scripts/test_phase3_progression.py --live --device lo0 --port 5670
python3 vv/scripts/test_phase4_robustness.py --live --device lo0 --port 5670
```

La matrice complète des exigences (`REQ-01` à `REQ-12`) est consultable dans [vv/traceability.md](vv/traceability.md).
