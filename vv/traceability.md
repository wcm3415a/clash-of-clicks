# Matrice de Traçabilité V&V — Clash of Clicks

Référence : [REQUIREMENTS.md](../docs/REQUIREMENTS.md)

| ID | Exigence | Composants concernés | Script / Preuve V&V | Statut |
| --- | --- | --- | --- | --- |
| `REQ-01` | Découplage bus Ingescape (port 5670, `--device`, zéro import croisé) | Tous les 5 dossiers `agents/*` | `test_phase1_clicker.py`, `test_phase2_combat.py`, `test_phase3_progression.py` (`test_req01_zero_cross_imports_all_agents`) | Validé (Phase 3) |
| `REQ-02` | Modélisation plateforme Ingescape Circle | `platform/clash_of_clicks.igssystem` | `test_phase1_clicker.py`, `test_phase2_combat.py`, `test_phase3_progression.py` (`test_req02_platform_igssystem_phase3`) | Validé (Phase 3) |
| `REQ-03` | Récolte active (`click_farm` -> crédit `gold_per_click`) | `agents/click_economy/`, `agents/input_controller/` | `vv/scripts/test_phase1_clicker.py` (`test_req03_active_click_harvest`, `test_end_to_end_pygame_ui_closed_loop`) | Validé (Phase 1) |
| `REQ-04` | Récolte passive (`igs.timer_start` 1s, coût géométrique $1.15^n$ / $1.35^n$) | `agents/click_economy/`, `config/config.json` | `vv/scripts/test_phase1_clicker.py` (`test_req04_passive_farm_and_geometric_costs`) | Validé (Phase 1) |
| `REQ-05` | Solvabilité & émission `validated_action` après débit effectif | `agents/click_economy/` | `vv/scripts/test_phase1_clicker.py` (`test_req05_solvency_and_validated_action_order`) | Validé (Phase 1) |
| `REQ-06` | Simulation 1D temps réel (`GameEngineAgent`, 50–100 ms, 12 unités) | `agents/game_engine/` | `test_phase2_combat.py` (`test_req06_spawn_movement_collision_and_combat`), `test_phase3_progression.py` (`test_req06_all_12_units_special_behaviors`) | Validé (Phase 3) |
| `REQ-07` | Progression 4 âges, 12 unités, 4 tourelles, 4 sorts, `kill_reward` | `agents/game_engine/`, `agents/click_economy/` | `test_phase2_combat.py` (`test_req07_kill_reward_closed_loop`), `test_phase3_progression.py` (`test_req07_*`) | Validé (Phase 3) |
| `REQ-08` | Fin de partie & réinitialisation globale (`reset_game`) | Tous les agents | `vv/scripts/test_phase2_combat.py` (`test_req08_hdv_victory_and_global_reset`) | Validé (Phase 2) |
| `REQ-09` | Intégration complète Whiteboard (`CentralDisplayAgent`, 10–15 FPS) | `agents/central_display/` | `test_phase2_combat.py` (`test_req09_*`), `test_phase3_progression.py` (`test_req09_whiteboard_ages_turrets_and_spells`) | Validé (Phase 3) |
| `REQ-10` | Postes joueurs P1/P2 (Clicker/Boutique + Mini-map + Âges/Tourelles/Sorts) | `agents/input_controller/` | `test_phase1_clicker.py`, `test_phase2_combat.py`, `test_phase3_progression.py` (`test_req10_pygame_ui_phase3_controls`) | Validé (Phase 3) |
| `REQ-11` | Tolérance aux pannes & reconnexion à chaud (`AGENT_KNOWS_US`) | Tous les agents | `vv/scripts/test_phase1_clicker.py` & `vv/scripts/test_phase2_combat.py` (`test_req11_*`) | Validé (Phase 2) / Durcissement (Phase 4) |
| `REQ-12` | Mode solo optionnel (`EnemyAIAgent` profils `easy`/`medium`/`hard`) | `agents/enemy_ai/` | `vv/scripts/test_phase3_progression.py` (`test_req12_enemy_ai_profiles_and_solo_substitution`) | Validé (Phase 3) |
