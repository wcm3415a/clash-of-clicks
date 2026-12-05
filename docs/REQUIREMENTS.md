# Exigences Minimales — Clash of Clicks

Document volontairement concis (*less is more*) servant de référence à la matrice de traçabilité `@vv/traceability.md`.

## Architecture & Ingescape
* **REQ-01 (Découplage) :** Le système est composé d'agents Python indépendants communiquant exclusivement via le bus Ingescape (port 5670 par défaut, sélection d'interface via `--device`).
* **REQ-02 (Plateforme) :** L'ensemble des agents et de leurs mappings est modélisé dans un fichier plateforme `@platform/clash_of_clicks.igssystem` exploitable sous Ingescape Circle.

## Économie & Clicker
* **REQ-03 (Récolte active) :** Chaque impulsion `click_farm` crédite immédiatement l'Or du joueur concerné selon sa valeur `gold_per_click`.
* **REQ-04 (Récolte passive) :** Les bâtiments achetés génèrent automatiquement de l'Or chaque seconde (`igs.timer_start`) et leur coût augmente géométriquement selon `@config/config.json`.
* **REQ-05 (Solvabilité) :** `ClickEconomyAgent` rejette toute `action_request` dont le coût dépasse l'Or disponible et ne publie `validated_action` qu'après débit effectif.

## Moteur de Combat & Progression
* **REQ-06 (Simulation 1D) :** `GameEngineAgent` gère les déplacements, la portée, les combats entre unités, les tirs de tourelles et les PV des deux HDV à une cadence de 50–100 ms.
* **REQ-07 (Progression) :** Le jeu supporte au minimum 2 âges complets (4 en cible), 3 types d'unités par camp, 1 tourelle défensive et l'attribution de primes (`kill_reward`) à chaque élimination.
* **REQ-08 (Fin de partie & Reset) :** Lorsque les PV d'un HDV atteignent 0, la partie passe en état de victoire/défaite ; une impulsion `reset_game` réinitialise l'état de tous les agents.

## Affichage Multi-écrans & Whiteboard
* **REQ-09 (Intégration Whiteboard) :** `CentralDisplayAgent` affiche la ligne de front, les deux HDV et leurs PV sur le Whiteboard à 10–15 FPS avec *dirty checking*, tout en exploitant `title`, `chatMessage`, `whiteboardWidth`/`Height` et `ui_error`.
* **REQ-10 (Postes joueurs) :** Les moniteurs P1 et P2 affichent l'interface privée de clicker/achats ainsi qu'une mini-map temps réel alimentée par `world_state`.

## Robustesse & Mode Solo
* **REQ-11 (Tolérance aux pannes) :** L'arrêt puis le redémarrage à chaud du Whiteboard ou d'un agent n'interrompt pas la simulation et restaure proprement l'affichage (`AGENT_KNOWS_US` / `AGENT_EXITED`).
* **REQ-12 (Mode solo optionnel) :** `EnemyAIAgent` peut se substituer de manière transparente aux agents `_P2` pour tester ou jouer en solo.