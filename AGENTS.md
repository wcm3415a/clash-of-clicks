# AGENTS.md — Clash of Clicks (UPSSITECH / Ingescape)

## 1. Contexte & Stack Technique
- **Projet :** *Clash of Clicks* — Jeu 1v1 hybride (Cookie Clicker × Age of War, univers Clash of Clans) sur 3 moniteurs (2 postes joueurs + 1 écran central partagé).
- **Architecture :** Système distribué *broker-free* basé sur **Ingescape** (ZeroMQ/Zyre) en **Python 3**.
- **Sources de vérité :**
  - Cahier des charges : `@docs/SPEC.md`
  - Exigences minimales : `@docs/REQUIREMENTS.md`
  - Contrats JSON & Whiteboard : `@.agents/rules/contracts.md`
  - Équilibrage du jeu : `@config/config.json` (ne jamais coder en dur les PV, coûts, dégâts ou vitesses).

## 2. Règles d'Architecture Ingescape (Strictes)
- **Zéro couplage direct :** Aucun import Python croisé entre dossiers dans `agents/`. Tous les échanges transitent exclusivement par le bus Ingescape (inputs/outputs PUB/SUB et services RPC).
- **Syntaxe vérifiée :** Avant d'écrire tout appel `igs.*` ou interaction Whiteboard, lire obligatoirement :
  - `@reference/main.py` (CLI `--port`, `--device`, `--name`, `--verbose`, gestion `SIGINT`, autodécouverte réseau).
  - `@reference/ClockWhiteboard.py` (patron Singleton, `igs.timer_start`, gestion `AGENT_KNOWS_US`, `AGENT_EXITED`, `elementCreated`, `actionResult`).
  - `@reference/WhiteboardDemo.igssystem` (noms exacts des inputs, outputs et services du Whiteboard).
- **Performance Whiteboard :** Limiter le rafraîchissement à **10–15 FPS** et appliquer un *dirty checking* strict (mettre à jour via `setStringProperty` uniquement les éléments modifiés, ne pas tout redessiner).
- **Tolérance aux pannes :** Chaque agent doit supporter un arrêt/redémarrage à chaud du Whiteboard ou d'un autre agent sans planter.

## 3. Alignement Barème UPSSITECH (Obligatoire)
1. **Intégration complète du Whiteboard (/5) :** Exploiter les services (`addText`, `addImage`, `setStringProperty`, `clear`) **ET** les inputs/outputs natifs (`title`, `backgroundColor`, `chatMessage` pour le journal de combat, `labelsVisible`, `whiteboardWidth`/`whiteboardHeight`, `lastAction`, `ui_error`).
2. **Ingénierie Système & V&V (/5) :**
   - Maintenir `@docs/REQUIREMENTS.md` concis (*less is more*) avec des exigences numérotées (`REQ-01`, `REQ-02`, ...).
   - À chaque nouvelle fonctionnalité, créer ou mettre à jour le script de test correspondant dans `vv/scripts/` et renseigner la matrice `@vv/traceability.md`.
   - Maintenir le fichier plateforme `@platform/clash_of_clicks.igssystem` synchronisé avec les définitions et mappings des agents.
3. **Qualité & Exécution (/5) :** Code conforme PEP 8, typé, clair et concis. Garder `@README.md` à jour avec les commandes exactes de lancement pour les enseignants (port 5670, `--device`, ordre de démarrage).

## 4. Arborescence du Dépôt
- `agents/input_controller/` : Postes joueurs P1/P2 (Clicker + Mini-map).
- `agents/click_economy/` : Économie privée P1/P2 (source de vérité sur l'Or, l'XP et la solvabilité).
- `agents/game_engine/` : Moteur temps réel 1D (source de vérité sur les positions, collisions, PV HDV).
- `agents/central_display/` : Pilote du Whiteboard (Moniteur 3).
- `agents/enemy_ai/` : IA optionnelle substituable à P2.
- `reference/` : Gabarits UPSSITECH en **lecture seule** (ne jamais modifier).

## 5. Workflow Git & Sécurité
- **Interdiction absolue** de commiter ou pousser directement sur `main`.
- Travailler sur une branche dédiée par jalon (`feat/phase-0-contracts`, `feat/phase-1-clicker`, `feat/phase-2-combat`, `feat/phase-3-content`, `feat/phase-4-vv`).
- **Avant chaque commit/push (en fin de jalon validé) :**
  1. Vérifier que les scripts V&V du jalon passent sans erreur.
  2. Exécuter `git status` pour s'assurer qu'aucun fichier sensible (`.env`, clés, logs Ingescape, `__pycache__/`) n'est inclus.
  3. Commiter avec un message clair au format Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`).
  4. Pousser sur la branche courante : `git push -u origin HEAD`.

## 6. Hygiène de Contexte (Tokens)
- Respecter strictement la priorisation **MoSCoW** : stabiliser le périmètre *Must Have* (2 âges complets, 3 unités, 1 tourelle, 3 écrans fonctionnels) avant d'implémenter les contenus avancés.
- Commencer les rendus graphiques avec des formes géométriques simples avant d'intégrer des sprites.
- Ne jamais modifier un agent hors du périmètre du jalon en cours.