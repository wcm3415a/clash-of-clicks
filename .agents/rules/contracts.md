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
  "category": "troop | building | turret | age | spell | click_upgrade",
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
  "spell_charge": 0.75,
  "last_error": ""
}
```

### `validated_action_p1` / `validated_action_p2` (`STRING_T` — JSON)
* **Émetteur :** `ClickEconomyAgent_P1` / `_P2`
* **Destinataire :** `GameEngineAgent`
* **Format :**
```json
{
  "player_id": 1,
  "category": "troop | turret | age | spell",
  "item_id": "barbarian",
  "slot": 0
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
  "unit_killed": "archer"
}
```

### `world_state` (`STRING_T` — JSON)
* **Émetteur :** `GameEngineAgent`
* **Destinataire :** `CentralDisplayAgent`, `InputControllerAgent_P1` / `_P2`, `EnemyAIAgent`
* **Format :**
```json
{
  "match_status": "waiting | running | p1_win | p2_win",
  "paused": false,
  "elapsed_sec": 142,
  "bases": {
    "p1": { "hp": 850, "max_hp": 1000, "age": 2, "turrets": ["archer_tower"] },
    "p2": { "hp": 620, "max_hp": 1000, "age": 1, "turrets": [] }
  },
  "units": [
    { "id": "u-12", "owner": 1, "type": "barbarian", "x": 0.42, "hp": 80, "max_hp": 100, "state": "moving | attacking" }
  ],
  "events": [
    { "type": "spell | age_up | kill", "player": 1, "label": "Pluie de Flèches !" }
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