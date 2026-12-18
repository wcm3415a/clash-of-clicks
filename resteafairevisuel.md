# Reste à faire — Visuels Âge 4 (Marvel)

> **Règle de suivi :** Dès qu'un modèle est généré, converti dans `assets/sprites_raw/` et intégré avec `generate_sprites.py` / `generate_rigs.py`, passer sa case de `[ ]` à `[x]` et indiquer **Terminé** sur sa ligne dans ce fichier.

---

## 1. Direction artistique Âge 4 (Marvel) — Style épuré (moins de détails)

- **Style visuel :** 2D cartoon illustré **simple et épuré** (style Clash of Clans / Age of War lisible à petite taille, 46–70 px en jeu) :
  - Formes géométriques nettes et silhouettes immédiatement reconnaissables.
  - Aplats *cel-shading* propres (2 à 3 tons maximum par couleur), contours noirs nets.
  - **Moins de détails :** pas de micro-rivets, pas de griffures complexes, pas de textures surchargées ni d'éléments minuscules illisibles en jeu.
- **Contraintes techniques obligatoires (`generate_sprites.py`) :**
  - **Fond :** magenta fluo uni et plat `#FF00FF` sur 100 % du fond (zéro dégradé, zéro ombre au sol, zéro halo qui bave sur le magenta).
  - **Orientation :** corps entier centré avec marge ; **troupes tournées vers la droite** (profil / 3/4 droite) ; bâtiments posés bien à plat sur une base horizontale.
  - **Couleur d'équipe :** accents **bleu royal `#1E60E8`** pour la recoloration automatique HSV en rouge pour le Joueur 2 (éviter le magenta/violet sur le sujet).
  - **Prompts sûrs :** formulés sans noms de marques ou personnages protégés afin d'éviter les blocages du filtre de génération d'image.

---

## 2. Checklist Âge 4 (Marvel)

### Déjà en place (HD)
- [x] **Fond** : `assets/sprites/bg_age_4.png` — New York / Central Park — **Terminé**
- [x] **HDV** : `assets/sprites_raw/hdv_age_4.png` — Tour Avengers/Stark à 3 plateformes — **Terminé**
- [x] **Tourelle** : `assets/sprites_raw/turret_tourelle_stark.png` — Tourelle Stark — **Terminé**

### 3 Troupes à générer (style épuré)
- [ ] `assets/sprites_raw/unit_captain_america.png` — **Captain America** (Mêlée, bouclier) — *Bloqué filtre image (`no image generated in response` sur 2 variantes)*
- [ ] `assets/sprites_raw/unit_iron_man.png` — **Iron Man** (Aérien `is_air: true`, armure volante) — *Bloqué quota Nano Banana `429` (reset `4h34m38s`)*
- [ ] `assets/sprites_raw/unit_hulk.png` — **Hulk** (Tank colosse vert) — *Non tenté suite au quota `429` (reset `4h34m38s`)*

### 6 Bâtiments économiques Âge 4 à générer (style épuré)
- [x] `assets/sprites_raw/farm_mine_or_1_age_4.png` — **Extracteur de Vibranium** (Mine d'Or niv. 1) — **Terminé**
- [x] `assets/sprites_raw/farm_ferme_clics_age_4.png` — **Générateur Arc / Éolienne High-Tech** (Ferme à Clics) — **Terminé**
- [x] `assets/sprites_raw/farm_cabane_ouvrier_age_4.png` — **Atelier / Labo High-Tech** (Cabane d'Ouvrier) — **Terminé**
- [x] `assets/sprites_raw/farm_mine_or_avancee_age_4.png` — **Raffinerie d'Énergie Moderne** (Mine d'Or Avancée) — **Terminé**
- [x] `assets/sprites_raw/farm_tresorerie_imperiale_age_4.png` — **Coffre-Fort Blindé Moderne** (Trésorerie) — **Terminé**
- [ ] `assets/sprites_raw/farm_banque_clan_age_4.png` — **Tour Financière de Manhattan** (Banque) — *Bloqué quota Nano Banana `429` (reset `4h34m43s`)*

---

## 3. Prompts Nano Banana prêts à l'emploi (style épuré, sans termes IP bloquants)

### Troupes (3)

#### 1) `unit_captain_america.png` — Captain America
> Clean simple 2D mobile game sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified shapes, no micro-textures, no text, no UI). Heroic super-soldier warrior in 3/4 side view facing RIGHT, wearing a bright royal blue (#1E60E8) padded tactical suit with a simple white star on the chest, blue cowl helmet with small white side wings, brown belt and boots, holding a clean round red-white-and-royal-blue star shield forward. Full body centered with comfortable margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 2) `unit_iron_man.png` — Iron Man (`is_air: true`)
> Clean simple 2D mobile game sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified smooth armor plates, no micro-rivets, no text, no UI). Sleek high-tech flying armored hero hovering mid-air in 3/4 side view facing RIGHT, smooth crimson-red and gold robotic suit with vivid royal blue (#1E60E8) shoulder pauldrons, glowing cyan chest reactor circle and visor eyes, small clean orange-yellow boot jet flames underneath, extending right hand forward with a small glowing cyan palm repulsor. Full body centered with comfortable margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 3) `unit_hulk.png` — Hulk
> Clean simple 2D mobile game sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, chunky simplified muscles, no skin pores or veins, no text, no UI). Massive green muscular giant bruiser in 3/4 side view facing RIGHT, simple spiky black hair, determined expression, wearing torn bright royal blue (#1E60E8) shorts, huge fists clenched ready to smash. Full body centered with comfortable margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

---

### Bâtiments économiques Âge 4 (6)

#### 1) `farm_mine_or_1_age_4.png` — Extracteur de Vibranium
> Clean simple 2D mobile game building sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified shapes, no tiny bolts or clutter, no text, no UI). Compact sleek modern high-tech mining pod sitting on a flat horizontal base, smooth light-grey and dark-slate metallic panels, vivid royal blue (#1E60E8) roof stripe, small simple energy drill on top, glowing cyan crystal container beside a clean dark doorway. Centered with margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 2) `farm_ferme_clics_age_4.png` — Générateur Arc / Éolienne High-Tech
> Clean simple 2D mobile game building sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified shapes, no clutter, no text, no UI). Sleek futuristic wind-arc power tower sitting on a flat horizontal base, smooth white-grey tapered pylon with vivid royal blue (#1E60E8) base trim, 3 clean aerodynamic turbine blades around a glowing cyan energy hub. Centered with margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 3) `farm_cabane_ouvrier_age_4.png` — Atelier / Labo High-Tech
> Clean simple 2D mobile game building sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified shapes, no clutter, no text, no UI). Compact modern glass-and-steel robotics lab dome sitting on a flat horizontal base, smooth brushed-silver hull, vivid royal blue (#1E60E8) accent band, glowing cyan lab window, small simple rooftop radar dish and orange-lit garage bay. Centered with margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 4) `farm_mine_or_avancee_age_4.png` — Raffinerie d'Énergie Moderne
> Clean simple 2D mobile game building sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified shapes, no clutter, no text, no UI). Sleek modern high-tech energy refinery sitting on a flat horizontal base, twin smooth cylindrical metal tanks linked by one glowing golden energy pipe, vivid royal blue (#1E60E8) faction stripes, clean dark-grey base platform. Centered with margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 5) `farm_tresorerie_imperiale_age_4.png` — Coffre-Fort Blindé Moderne
> Clean simple 2D mobile game building sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified shapes, no clutter, no text, no UI). Sturdy modern armored bank vault bunker sitting on a flat horizontal base, smooth silver-grey beveled walls, vivid royal blue (#1E60E8) stripe, simple round steel vault door in front, small stack of gold bars and a glowing cyan security light on top. Centered with margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

#### 6) `farm_banque_clan_age_4.png` — Tour Financière de Manhattan
> Clean simple 2D mobile game building sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified shapes, no clutter, no text, no UI). Sleek mini high-tech skyscraper bank headquarters sitting on a flat horizontal base, smooth blue-tinted glass and white-steel facade, vivid royal blue (#1E60E8) banners/trim, simple glowing gold emblem on the upper facade, clean modern entrance. Centered with margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).

---

## 4. Commandes d'intégration (après chaque génération)

1. Convertir/placer chaque image dans `assets/sprites_raw/<nom>.png`.
2. Régénérer les sprites P1/P2 et les rigs articulés :
   ```bash
   python3 scripts/generate_sprites.py
   python3 scripts/generate_rigs.py
   ```
3. Vérifier visuellement les sorties dans `assets/sprites/` (détourage sans frange magenta et recoloration bleu → rouge en P2), puis cocher `[x]` **Terminé** dans la section 2 ci-dessus.

---

## 5. Âge 5 (Star Wars) — Suivi & Retouches restantes
- [x] **Base Âge 5 terminée :** fond `bg_age_5.png` (6 slots/côté), `hdv_age_5.png`, `turret_turbolaser_sw.png`, 6 bâtiments économiques (`farm_*_age_5.png`), `unit_at_st.png` (+ rig).
- [ ] `assets/sprites_raw/unit_jedi.png` — **Remplacer le Chevalier Jedi par un Sandtrooper** (plus visuel en jeu ; penser aussi à mettre à jour le nom dans `config/config.json` si besoin) — *À faire*
  > **Prompt Nano Banana (`unit_jedi.png` → Sandtrooper, style épuré) :** Clean simple 2D mobile game sprite (Clash of Clans cartoon style, bold dark outlines, flat 2-tone cel-shading, low detail, simplified armor plates, no text, no UI). Futuristic desert space-trooper soldier in 3/4 side view facing RIGHT, wearing weathered white-and-sand ceramic armor plates over a black undersuit, iconic white enclosed sci-fi trooper helmet with dark eye visor, vivid royal blue (#1E60E8) shoulder pauldron and belt stripe, desert survival backpack on back, holding a futuristic dark-grey energy shock-baton / stun lance forward ready for melee combat. Full body centered with comfortable margin, zero ground shadow, pure flat solid neon magenta background (#FF00FF).
- [ ] `assets/sprites_raw/unit_mandalorien.png` — **Mandalorien** — *Bloqué par filtre de génération (`no image generated in response`, toujours sur rendu SVG de secours).*
