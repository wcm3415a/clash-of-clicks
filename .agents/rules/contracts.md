---
trigger: model_decision
description: "Schémas JSON exacts des canaux Ingescape (PUB/SUB) et liste des I/O et services du Whiteboard pour Clash of Clicks."
---

# Contrats d'Échanges Ingescape — Clash of Clicks

Tous les agents doivent respecter strictement ces noms de canaux, types Ingescape et clés JSON.

## 1. Flux PUB/SUB (Inputs / Outputs)

### `click_farm` (`IMPULSION_T`)
* **Émetteur :** `InputControllerAgent_P1` / `_P2`
* **Destinataire :** `ClickEconomyAgent_P1` / `_P2`
* **Rôle :** Déclenche un clic manuel de récolte d'Or.

### `action_request` (`STRING_T` — JSON)
* **Émetteur :** `InputControllerAgent_P1` / `_P2`
* **Destinataire :** `ClickEconomyAgent_P1` / `_P2`
* **Format :**
```json
{
  "request_id": "req-001",
  "category": "troop | building | turret | age | spell | click_upgrade | troop_upgrade",
  "item_id": "barbarian",
  "slot": 0
}
```
*(Note : `slot` est optionnel, utilisé uniquement pour `turret`.)*

### `resources_state` (`STRING_T` — JSON)
* **Émetteur :** `ClickEconomyAgent_P1` / `_P2`
* **Destinataire :** `InputControllerAgent_P1` / `_P2`
* **Format :**
```json
{
  "player_id": 1,
  "gold": 250,
  "gold_per_sec": 15.5,
  "gold_per_click": 10,
  "xp": 120,
  "age": 1,
  "buildings": { "gold_mine": 2, "click_farm": 1 },
  "troop_levels": { "barbare": 2, "dragon": 1 },
  "active_units": 4,
  "max_units": 25,
  "spell_charge": 0.75,
  "last_error": ""
}
```

### `validated_action_p1` / `validated_action_p2` (`STRING_T` — JSON)
* **Émetteur :** `ClickEconomyAgent_P1` / `_P2`, `EnemyAIAgent`
* **Destinataire :** `GameEngineAgent`
* **Format :**
```json
{
  "player_id": 1,
  "category": "troop | turret | age | spell | building | click_upgrade | troop_upgrade",
  "item_id": "barbarian",
  "slot": 0,
  "level": 2
}
```
*(Note : `slot` est utilisé pour `turret`, `level` est optionnel et utilisé pour les notifications de `building`, `click_upgrade` et `troop_upgrade`.)*

### `player_chat` (`STRING_T` — JSON)
* **Émetteur :** `InputControllerAgent_P1` / `_P2`
* **Destinataire :** `CentralDisplayAgent`
* **Format :**
```json
{
  "player_id": 1,
  "message": "GG!"
}
```

### `kill_reward_p1` / `kill_reward_p2` (`STRING_T` — JSON)
* **Émetteur :** `GameEngineAgent`
* **Destinataire :** `ClickEconomyAgent_P1` / `_P2`
* **Format :**
```json
{
  "gold_bonus": 25,
  "xp_bonus": 15,
  "unit_killed": "archer",
  "refund_reason": "unit_cap_reached",
  "unit_refunded": "barbare"
}
```
*(Note : `refund_reason` et `unit_refunded` sont optionnels et émis en cas de rejet de spawn dû au plafond d'unités.)*

### `world_state` (`STRING_T` — JSON)
* **Émetteur :** `GameEngineAgent`
* **Destinataire :** `CentralDisplayAgent`, `InputControllerAgent_P1` / `_P2`, `ClickEconomyAgent_P1` / `_P2`, `EnemyAIAgent`
* **Format :**
```json
{
  "match_status": "waiting | running | p1_win | p2_win",
  "paused": false,
  "elapsed_sec": 142,
  "max_units_per_player": 25,
  "bases": {
    "p1": { "hp": 850, "max_hp": 1000, "age": 2, "turrets": ["archer_tower"], "buildings": { "mine_or_1": 2 }, "unit_count": 3, "max_units": 25, "troop_levels": { "barbare": 2 } },
    "p2": { "hp": 620, "max_hp": 1000, "age": 1, "turrets": [], "buildings": {}, "unit_count": 2, "max_units": 25, "troop_levels": {} }
  },
  "units": [
    { "id": "u-12", "owner": 1, "type": "barbarian", "x": 0.42, "hp": 80, "max_hp": 100, "state": "moving | attacking", "level": 2 }
  ],
  "active_spells": [
    {
      "uid": "sp-1",
      "id": "pluie_fleches",
      "name": "Pluie de Flèches",
      "owner": 1,
      "effect_type": "lane_damage",
      "elapsed_sec": 0.8,
      "duration_sec": 2.0,
      "remaining_sec": 1.2,
      "progress": 0.4,
      "target_xs": [0.42, 0.58]
    }
  ],
  "attacks": [
    {
      "id": "atk-4",
      "type": "melee | ranged | turret_canon | turret_archer | turret_mortier | turret_enfer",
      "owner": 1,
      "source_x": 0.42,
      "target_x": 0.55,
      "source_air": false,
      "target_air": false,
      "source_uid": "u-12",
      "turret_slot": null,
      "unit_type": "archer",
      "style": "arrow",
      "aoe_radius": 0.0,
      "elapsed_sec": 0.15,
      "duration_sec": 0.38,
      "progress": 0.395
    }
  ],
  "events": [
    { "type": "spell | age_up | upgrade | turret | kill", "player": 1, "label": "[J1] lance : Pluie de Flèches !" }
  ]
}
```
*(Note : `x` est normalisé entre `0.0` [HDV P1] et `1.0` [HDV P2] pour s'adapter à toutes les résolutions.)*

### `reset_game` (`IMPULSION_T`)
* **Émetteur :** `InputControllerAgent_P1` / `_P2` (ou Ingescape Circle)
* **Destinataire :** `GameEngineAgent`, `ClickEconomyAgent_P1` / `_P2`, `CentralDisplayAgent`
* **Rôle :** Réinitialise proprement une nouvelle partie sur tous les agents.

### `game_paused` (`BOOL_T`)
* **Émetteur :** `InputControllerAgent_P1` / `_P2`
* **Destinataire :** `GameEngineAgent`, `ClickEconomyAgent_P1` / `_P2`, `EnemyAIAgent`
* **Rôle :** Met en pause (`True`) ou reprend (`False`) la simulation, le farm passif et l'IA lorsque l'écran d'accueil/menu est affiché.

---

## 2. Intégration Complète du Whiteboard (Barème UPSSITECH)

`CentralDisplayAgent` doit exploiter **à la fois** les services et les inputs/outputs natifs du Whiteboard :

* **Inputs Whiteboard utilisés :**
  * `title` (`STRING_T`) : Titre de la fenêtre (ex. `"Clash of Clicks — 1v1 Arena"`).
  * `backgroundColor` (`STRING_T`) : Couleur de fond de la scène.
  * `chatMessage` (`STRING_T`) : Journal de combat en direct (passages d'âge, sorts lancés, victoire).
  * `labelsVisible` (`BOOL_T`) : Masquer/afficher les labels techniques (`False` en partie).
  * `clear` (`IMPULSION_T`) : Nettoyage rapide lors d'un `reset_game`.
* **Outputs Whiteboard observés :**
  * `whiteboardWidth` / `whiteboardHeight` (`INT_T`) : Adaptation dynamique des coordonnées `x` normalisées.
  * `lastAction` (`STRING_T`) & `ui_error` (`STRING_T`) : Journalisation et reprise sur erreur.
* **Services RPC Whiteboard :**
  * `addText`, `addImage`, `setStringProperty`, `clear` (avec suivi des callbacks `elementCreated` et `actionResult`).