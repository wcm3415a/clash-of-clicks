# Reste à faire — Visuels Âge 5 (Star Wars)

## 1. Objectif demandé
Refaire avec **Nano Banana** l'ensemble des visuels de l'**Âge 5 (Star Wars)** dans un style 2D illustré homogène (Age of War / Clash of Clans HD : contours noirs nets, ombrage peint métallique/cel-shaded, haute lisibilité en jeu) :
- **Fond** : passerelle spatiale Star Wars avec **6 slots/plateformes dédiés par côté** (hors emprise des HDV) pour ancrer proprement les bâtiments économiques.
- **Bâtiments** : tous les bâtiments économiques, la tourelle et le HDV en adéquation avec le thème **Star Wars**.
- **Troupes** : les 3 unités de l'Âge 5 (`jedi`, `mandalorien`, `at_st`) + leurs rigs articulés 5 pièces.

---

## 2. Déjà réalisé et intégré
- **Fond (`assets/sprites/bg_age_5.png`)** : passerelle en duracier avec 2 niveaux × 3 plateformes lumineuses par camp (6 slots J1 à gauche, 6 symétriques J2 à droite), coordonnées calibrées dans `agents/central_display/scene_renderer.py`.
- **HDV (`assets/sprites_raw/hdv_age_5.png`)** : citadelle Star Wars à 3 plateformes de tourelles (déjà HD).
- **Tourelle (`assets/sprites_raw/turret_turbolaser_sw.png`)** : Turbolaser Impérial double canon (P1 bleu / P2 rouge générés).
- **6 Bâtiments économiques Star Wars** (`assets/sprites_raw/farm_*_age_5.png`, support ajouté dans `scripts/generate_sprites.py`) :
  - `farm_mine_or_1_age_5.png` — Extracteur de Coaxium / Kyber
  - `farm_ferme_clics_age_5.png` — Vaporisateur d'Humidité & panneaux solaires
  - `farm_cabane_ouvrier_age_5.png` — Atelier de Droïdes
  - `farm_mine_or_avancee_age_5.png` — Raffinerie de Beskar / Tibanna
  - `farm_tresorerie_imperiale_age_5.png` — Chambre Forte Impériale
  - `farm_banque_clan_age_5.png` — Banque Galactique de Coruscant
- **Troupe 3/3 (`assets/sprites_raw/unit_at_st.png`)** : Marcheur AT-ST + sprites P1/P2 + rig articulé (`assets/sprites/rig/at_st/`).

---

## 3. Ce qu'il manque pour l'Âge 5 (bloqué par quota Nano Banana `429`)

Il reste **2 troupes** à générer avec Nano Banana (actuellement encore sur leur rendu SVG de secours) :

1. **Chevalier Jedi** → à enregistrer dans `assets/sprites_raw/unit_jedi.png`
2. **Mandalorien** (unité aérienne `is_air: true`) → à enregistrer dans `assets/sprites_raw/unit_mandalorien.png`

### Contraintes techniques obligatoires (pipeline `generate_sprites.py`)
- **Fond** : magenta fluo uni et plat `#FF00FF` sur 100 % du fond (aucun dégradé, aucune ombre au sol, aucun halo qui bave sur le magenta).
- **Orientation** : corps entier centré avec marge, vue profil / 3/4 **tourné vers la droite**.
- **Couleur d'équipe** : accents **bleu royal `#1E60E8`** (cape, épaulières, bandeaux) pour la recoloration automatique HSV en rouge pour le Joueur 2 (éviter le magenta/violet sur le personnage).
- **Style** : 2D illustré HD (Age of War / Clash of Clans), contours noirs nets, zéro texte, zéro UI.

### Prompts prêts à l'emploi pour Nano Banana

#### 1) `unit_jedi.png` — Chevalier Jedi
> 2D side-scrolling strategy game sprite (Age of War / Clash of Clans HD illustrated style, bold clean dark ink outlines, vibrant painted cel-shading, no text, no UI). Heroic Jedi Knight in 3/4 side view facing RIGHT, wearing cream/beige Jedi robes with a vivid royal blue (#1E60E8) hooded cloak and royal blue tunic sash, leather belt and boots, holding a glowing cyan-blue lightsaber angled forward ready to strike. Full body centered with comfortable margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 2) `unit_mandalorien.png` — Mandalorien
> 2D side-scrolling strategy game sprite (Age of War / Clash of Clans HD illustrated style, bold clean dark ink outlines, vibrant painted cel-shading, weathered metallic textures, no text, no UI). Armored Mandalorian bounty hunter hovering in mid-air (flying jetpack pose) in 3/4 side view facing RIGHT, wearing weathered silver-grey beskar armor, iconic T-visor helmet with rangefinder antenna, vivid royal blue (#1E60E8) shoulder pauldrons and chest trim, jetpack on back with crisp orange-yellow thruster flame, aiming a heavy dark-grey blaster rifle to the right. Full body centered with comfortable margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

---

## 4. Commandes d'intégration une fois les 2 images générées

1. Convertir/placer les 2 images dans :
   - `assets/sprites_raw/unit_jedi.png`
   - `assets/sprites_raw/unit_mandalorien.png`
2. Régénérer les sprites P1/P2 et les rigs articulés :
   ```bash
   python3 scripts/generate_sprites.py
   python3 scripts/generate_rigs.py
   ```
3. Vérifier visuellement les sorties :
   - `assets/sprites/unit_jedi_p1.png` et `unit_jedi_p2.png`
   - `assets/sprites/unit_mandalorien_p1.png` et `unit_mandalorien_p2.png`
   - `assets/sprites/rig/jedi/` et `assets/sprites/rig/mandalorien/`
