# Matrice de Traçabilité V&V — Clash of Clicks

Référence : [REQUIREMENTS.md](../docs/REQUIREMENTS.md)

| ID | Exigence | Composants concernés | Script / Preuve V&V | Statut |
| --- | --- | --- | --- | --- |
| `REQ-01` | Découplage bus Ingescape (port 5670, `--device`, zéro import croisé) | `agents/click_economy/`, `agents/input_controller/` | `vv/scripts/test_phase1_clicker.py` (`test_req01_zero_cross_imports_and_cli_defaults`) | Validé (Phase 1) |
| `REQ-02` | Modélisation plateforme Ingescape Circle | `platform/clash_of_clicks.igssystem` | `vv/scripts/test_phase1_clicker.py` (`test_req02_platform_igssystem_valid`) | Validé (Phase 1) |
| `REQ-03` | Récolte active (`click_farm` -> crédit `gold_per_click`) | `agents/click_economy/`, `agents/input_controller/` | `vv/scripts/test_phase1_clicker.py` (`test_req03_active_click_harvest`, `test_end_to_end_pygame_ui_closed_loop`) | Validé (Phase 1) |
| `REQ-04` | Récolte passive (`igs.timer_start` 1s, coût géométrique $1.15^n$ / $1.35^n$) | `agents/click_economy/`, `config/config.json` | `vv/scripts/test_phase1_clicker.py` (`test_req04_passive_farm_and_geometric_costs`) | Validé (Phase 1) |
| `REQ-05` | Solvabilité & émission `validated_action` après débit effectif | `agents/click_economy/` | `vv/scripts/test_phase1_clicker.py` (`test_req05_solvency_and_validated_action_order`) | Validé (Phase 1) |
| `REQ-06` | Simulation 1D temps réel (`GameEngineAgent`, 50–100 ms) | `agents/game_engine/` | — | Planifié (Phase 2) |
| `REQ-07` | Progression multi-âges, unités, tourelles, `kill_reward` | `agents/game_engine/`, `agents/click_economy/` | `vv/scripts/test_phase1_clicker.py` (`test_kill_reward_xp_and_reset_game` pour économie) | Partiel (Phase 1) / Planifié (Phase 2–3) |
| `REQ-08` | Fin de partie & réinitialisation globale (`reset_game`) | Tous les agents | `vv/scripts/test_phase1_clicker.py` (`test_kill_reward_xp_and_reset_game` pour économie) | Partiel (Phase 1) / Planifié (Phase 2) |
| `REQ-09` | Intégration complète Whiteboard (`CentralDisplayAgent`, 10–15 FPS) | `agents/central_display/` | — | Planifié (Phase 2) |
| `REQ-10` | Postes joueurs P1/P2 (Clicker/Boutique + Mini-map) | `agents/input_controller/` | `vv/scripts/test_phase1_clicker.py` (`test_end_to_end_pygame_ui_closed_loop` pour Clicker/Boutique) | Partiel (Phase 1) / Planifié (Phase 2) |
| `REQ-11` | Tolérance aux pannes & reconnexion à chaud (`AGENT_KNOWS_US`) | Tous les agents | `vv/scripts/test_phase1_clicker.py` (`test_req11_hot_restart_resync_and_contracts_schema`) | Partiel (Phase 1) / Planifié (Phase 4) |
| `REQ-12` | Mode solo optionnel (`EnemyAIAgent`) | `agents/enemy_ai/` | — | Planifié (Phase 3–4) |
