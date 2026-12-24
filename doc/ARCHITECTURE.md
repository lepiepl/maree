# Marée — fonctionnalités et architecture

## Objectif

Générer les **créneaux de navigation de jour** pour un port, à partir des prédictions
de marée du SHOM. Chaque créneau est ancré sur une pleine mer (haute mer) et correspond
à une plage horaire où :

1. la hauteur d'eau est **≥ aux seuils** configurés (par défaut 2,0 / 2,5 / 3,0 m) ;
2. la fenêtre du seuil le plus bas dure au moins `min_navigable_minutes` (défaut : 60 min) ;
3. (option) la fenêtre navigable est limitée au **jour** (intersection avec
   lever/coucher du soleil).

L'heure de pleine mer reste l'horaire réel (officiel SHOM, sinon estimé sur la courbe) :
elle peut tomber **en dehors** du créneau de jour, par exemple avant le lever ou après le
coucher du soleil. Dans ce cas, seule la fenêtre navigable est bornée au jour ; l'heure HM
affichée et le repère rouge ne sont pas décalés.

Exemples à `ILES_DU_SALUT` : HM `05:41` le 25/12/2026 avec un créneau `06:36–08:42`
(lever à `06:36`) ; HM `18:43` le 26/12/2026 avec un créneau `15:02–18:26` (coucher à
`18:26`).

Les créneaux sont exportés en **JSONC** et/ou **JSON** et/ou **HTML**, en une seule
exécution (plusieurs sorties simultanées).

## Exemple d'usage

```bash
pip install -r requirements.txt
python3 maree.py                      # lit config.toml
python3 maree.py -c config.toml --days 7 --date 2026-12-20 --debug
python3 maree.py --harbor ILES_DU_SALUT --threshold 2.0
```

Sorties par défaut (voir `config.toml`) :
- `output/maree.jsonc` (commenté, lisible par un humain)
- `output/index.html` (timeline, utilise `output/style.css` ; compatible GitHub Pages)

## Fonctionnalités

- **Source de données SHOM sans navigateur** : appel direct de l'API publique utilisée par
  `https://maree.shom.fr` (`/api/hdm`). Plus de Selenium, plus de geckodriver, plus de
  capture d'écran, plus d'OCR.
- **Calcul précis du seuil** : interpolation linéaire entre les hauteurs d'eau (pas 5 min)
  pour déterminer l'heure de franchissement du seuil, au lieu de lire un graphique en image.
- **Pleine mer fiable** : heure de pleine mer prise depuis les horaires officiels SHOM (HLT),
  avec repli sur les maxima locaux de la courbe si HLT indisponible (voir
  « Échec HLT et fallback avec interpolation »).
- **Filtre jour/nuit** : intersection avec lever/coucher du soleil (lib `ephem`), position
  et fuseau configurables.
- **Durée minimale configurable** : `tide.min_navigable_minutes` (défaut 60) masque les
  pleines mers dont la fenêtre du seuil le plus bas est trop courte (ou non atteinte).
- **Internationalisation et libellés** : catalogues `fr`/`en` dans `i18n.py` + surcharges
  `[display.messages]` dans la config (prioritaires sur le catalogue).
- **Configuration TOML** lisible et commentée (`config.toml`) : port, seuils, durée
  minimale, langue/messages, nombre de jours, date de départ, fuseau, position, sorties.
- **Sorties multiples** : une même exécution peut écrire plusieurs fichiers (ex. JSONC + HTML).
- **Formats** :
  - `jsonc` : JSON précédé de commentaires d'en-tête (port, seuils, fuseau, date de génération).
  - `json` : même contenu, JSON pur.
  - `html` : rendu Jinja2 à partir de `templates/table.html` (+ copie de `output/style.css`).
- **CLI** : surcharges ponctuelles (`--date`, `--days`, `--harbor`, `--threshold`, `--debug`).
- **Publication quotidienne** : `.github/workflows/pages.yml` régénère les sorties chaque
  jour (08:30 UTC, 05:30 en Guyane) et publie `output/index.html` + `output/style.css`
  sur GitHub Pages.
- **Robuste** : erreurs réseau/format remontées clairement ; pas d'état global mutable ;
  le HLT manquant ne bloque pas le calcul (fallback), contrairement aux hauteurs `wl` qui
  sont indispensables.

## Architecture

```
config.toml          Configuration (TOML, éditable)
maree.py             Point d'entrée / orchestration CLI
i18n.py              Catalogues fr/en, surcharges, libellés de jours
shom.py              Client API SHOM (session PoW + requêtes)
tides.py             Calculs purs (franchissements, fenêtres, soleil)
render.py            Rendu des sorties (jsonc/json/html)
templates/
  table.html         Gabarit Jinja2 pour la timeline HTML
output/
  style.css          Feuille de style HTML (copiée à côté du HTML généré)
doc/
  ARCHITECTURE.md    Ce document
.github/workflows/
  tests.yml          CI : ruff + unittest (Python 3.11/3.12)
  pages.yml          Publication quotidienne de index.html sur GitHub Pages
tests/
  test_tides.py      Tests unitaires calculs
  test_shom.py       Tests unitaires PoW/normalisation/découpage HLT
  test_shom_live.py  Test d'intégration contre la vraie API SHOM
  test_render.py     Tests unitaires rendu (dont i18n)
  test_config.py     Tests unitaires config/CLI
  test_i18n.py       Tests unitaires catalogues/surcharges/libellés de jours
```

### Modules et responsabilités

| Module | Rôle | Dépendances |
|---|---|---|
| `maree.py` | Charge la config TOML, fusionne les options CLI, orchestre la récupération, le calcul et le rendu. | stdlib (`tomllib`, `argparse`, `zoneinfo`) + modules locaux |
| `shom.py` | Gère le défi PoW SHA-256, le jeton de session, et les appels `spm/wl` (hauteurs) et `spm/hlt` (pleines/basses mers). Normalise les réponses. | stdlib uniquement (`urllib`, `hashlib`, `json`) |
| `tides.py` | Fonctions pures : parsing d'heures, interpolation de franchissement de seuil, fenêtres au-dessus du seuil, intersection d'intervalles, maxima locaux, lever/coucher du soleil, assemblage des créneaux. | stdlib (`datetime`, `zoneinfo`) + `ephem` (optionnel selon config) |
| `i18n.py` | Catalogues `fr`/`en`, fusion avec `[display.messages]`, normalisation de langue, libellés de jours déterministes. | stdlib (`datetime`) |
| `render.py` | Sérialise les créneaux en JSON/JSONC/HTML. Regroupe par libellé de jour pour le HTML, résout les messages. | stdlib + `jinja2` (seulement pour HTML) |

### Flux de données

```
config.toml + CLI
      │
      v
  maree.py (settings)
      │
      ├─> shom.ShomClient.water_levels_5min()  ──> { "YYYY-MM-DD": [("HH:MM:SS", h), ...] }
      ├─> shom.ShomClient.high_low_tides()      ──> { "YYYY-MM-DD": [{"type","time","height_m",...}] }
      │
      v
  tides.compute_windows()  (interpolation seuil + filtre soleil + pleine mer)
      │
      v
  [ {date, label, high_iso, thresholds:[{m,reached,start,end,...}]}, ... ]
      │
      v
  render.render_all()  ──> output/maree.jsonc
                      ──> output/index.html (+ style.css)
```

### Détail du calcul d'un créneau

1. **Hauteurs d'eau** : 288 points/jour (toutes les 5 min) récupérés en un appel pour toute
   la période. `_flatten_points()` aplatit les jours en une série continue triée et
   dédoublonnée, pour ne pas couper les fenêtres qui traversent minuit.
2. **Franchissements** : on parcourt la série ; quand la hauteur croise un seuil, l'instant
   est calculé par **interpolation linéaire** (`_lerp_time`) entre les deux points encadrants.
3. **Fenêtres** : paires (montée au-dessus, redescente en dessous) → intervalles `>= seuil`.
   Le seuil le plus bas définit la fenêtre de référence autour de la pleine mer.
4. **Pleine mer** : heure HLT `tide.high` tombant dans la fenêtre de référence ; si HLT est
   absente ou si aucune HLT ne tombe dans la fenêtre, on utilise les maxima locaux de la
   courbe (voir « Échec HLT et fallback avec interpolation »). Les fenêtres collées aux
   bords de la série de points sont ignorées pour éviter une HM fantôme à `00:00`.
5. **Jour** : si `daylight_only=true`, `_daylight_window()` intersecte la fenêtre avec
   `[lever, coucher]` calculé par `ephem` (latitude/longitude/fuseau configurés, avec
   gestion des fenêtres qui chevauchent minuit). **L'heure de pleine mer n'est pas
   réajustée au créneau final** : seule la fenêtre navigable est bornée au jour.
6. **Multi-seuils** : pour chaque seuil, on calcule la fenêtre `>= seuil` contenant la pleine
   mer, puis on la borne au créneau de référence (le créneau jour). Si la courbe n'atteint
   pas le seuil (`reached: false`), `start/end` sont `null` (pas d'erreur).
7. **Durée minimale** : si `min_navigable_minutes` est défini, la durée de la fenêtre du
   seuil le plus bas (rang 0, indépendant du libellé texte) est comparée à ce seuil. Si elle
   est inférieure ou si le seuil n'est pas atteint, le créneau entier est écarté avant
   l'ajout aux résultats (donc dans toutes les sorties). `None` désactive le filtre (tests).
8. **Date et libellé** : ancrés sur la pleine mer (sinon sur le début du créneau) ; les
   résultats sont dédoublonnés et triés. `_format_day_label()` utilise `display.locale` si
   disponible, avec repli déterministe sur les noms de jours/mois de `i18n.py`.
9. **Sortie** : horodatages ISO 8601 avec fuseau (ex. `2026-12-21T09:10:00-03:00`) et
   libellé jour localisé. En HTML, `render.py` construit une timeline par jour : barres des
   seuils avec heure de début/fin de part et d'autre, sans padding supplémentaire, et
   repère HM (ligne rouge au premier plan, étiquette au-dessus des barres dans le
   prolongement de la ligne). Quand la HM tombe après la fin du créneau (ou à plus de 85 %
   de la largeur de la piste), `hm_side = "left"` place l'étiquette **à gauche** de la
   ligne rouge pour éviter qu'elle ne déborde ; sinon `hm_side = "right"`.
   Chaque barre indique le **sens de la marée** : dégradé clair → foncé jusqu'à la HM puis
   foncé → clair après, avec de petits chevrons `▲`/`▼` (CSS pur) aux extrémités montante
   et descendante. `render.py` calcule `hm_pct_in_bar` (position de la HM dans la barre,
   bornée à `[0, 100]`) et les drapeaux `rising`/`falling` : une HM hors du créneau donne
   une barre entièrement montante (stop à `100 %`) ou descendante (stop à `0 %`).

### Internationalisation (`i18n.py`)

- `CATALOGS` fournit deux catalogues complets (`fr`, `en`) pour l'interface HTML, les
  commentaires JSONC et les libellés de qualité (`navigable`, `confort`, `optimal`) ainsi
  que `not_reached`.
- `build_messages(language, overrides)` part du catalogue `DEFAULT_LANGUAGE = "fr"`,
  applique celui de `language` (normalisé depuis `fr_FR.UTF-8`, `en-US`, etc.), puis les
  surcharges `[display.messages]` : **catalogue < surcharges config**.
- `_quality()` renvoie une **clé** (`navigable`/`confort`/`optimal`), jamais un texte en dur :
  `render.py` résout la clé au rendu, ce qui découpe le filtre de durée (rang 0) du libellé.
- Le gabarit `templates/table.html` reçoit `t` (messages), `lang` et `legend` ; aucune
  chaîne de l'interface n'est codée en dur dans le HTML. `render_jsonc()` traduit aussi ses
  commentaires d'en-tête.

### API SHOM utilisée

L'API n'est pas un produit public documenté ; c'est le backend du site `maree.shom.fr`.
Elle est isolée dans `shom.py` pour limiter l'impact d'un changement.

1. **Session PoW** :
   - `GET /api/hdm/session/challenge` → `{salt, challenge, difficulty}` (difficulté
     observée : 4).
   - `ShomClient.solve_pow()` cherche un `nonce` tel que `sha256(salt + nonce)` commence
     par `difficulty` zéros hexadécimaux.
   - `POST /api/hdm/session/token` avec `{challenge, nonce}` → jeton `X-Maree-Token`
     (durée `expiresIn` observée : 1800 s = 30 min), mis en cache puis renouvelé
     automatiquement avant expiration.
2. **Hauteurs d'eau (`wl`, indispensable)** :
   `GET /api/hdm/spm/wl?harborName=...&date=...&duration=...&utc=...&nbWaterLevels=288`
   → `{ "YYYY-MM-DD": [["HH:MM:SS", hauteur_m], ...] }`.
   Un seul appel récupère les 288 points/jour de toute la période. **Aucun fallback** :
   si cet appel échoue (`ShomError`), `maree.py` remonte l'erreur et l'exécution se
   termine avec le code `1`.
3. **Pleines/basses mers (`hlt`, heures officielles)** :
   `GET /api/hdm/spm/hlt?harborName=...&date=...&duration=...&utc=...&correlation=1`
   → `{ "YYYY-MM-DD": [["tide.high"|"tide.low", "HH:MM", hauteur, coef], ...] }`.

   **Contrainte de l'endpoint (pas une panne réseau)** : même avec un jeton valide,
   `duration=1` est rejeté avec **HTTP 403 « Security Error »** (WAF), et une période
   supérieure à 8 jours avec **HTTP 400 « Wrong period requested »**. Pour obtenir les
   heures officielles même sur une génération d'un seul jour (`--days 1`),
   `ShomClient.high_low_tides()` découpe la période en tranches de **2 à 8 jours**
   (jamais 1 jour), puis filtre les jours hors de `[start, start + days - 1]`.

Exemple vérifié (`ILES_DU_SALUT`, UTC-3) : HM officielles `05:41` le 25/12/2026 et
`06:30` le 26/12/2026, y compris avec `--days 1`.

### Échec HLT et fallback avec interpolation

Si `/spm/hlt` échoue malgré le découpage (WAF, erreur réseau, changement de contrat), le
calcul **ne s'arrête pas** : les hauteurs `wl`, déjà récupérées, suffisent à estimer les
pleines mers. Ce repli est distinct du contournement `duration=1` décrit ci-dessus.

1. **Déclenchement (`maree.py:run`)** : l'appel `high_low_tides()` est entouré d'un
   `try/except ShomError`. En cas d'échec, `[debug] HLT indisponible, fallback sur maxima
   locaux: ...` est affiché si `--debug`, puis `hlt = {}` est transmis à
   `compute_windows()`. Cet échec est **non bloquant** ; une erreur sur `wl` reste, elle,
   bloquante.
2. **Ancrage sur les maxima locaux (`tides.py:compute_windows`)** : quand aucune HLT n'est
   disponible, les heures de HM sont tirées de `local_maxima(points)` sur la série continue
   aplatie. Si une fenêtre de seuil ne contient aucune HLT connue, `high_tides_in_window()`
   cherche un maximum local dans cette fenêtre ; les fenêtres qui touchent les bords de la
   série sont ignorées (pas de HM fantôme en début/fin de plage).
3. **Détection des sommets et regroupement des plateaux (`local_maxima`)** : un pic est
   retenu quand `v[i-1] < v[i] >= v[i+1]`. Les valeurs égales consécutives au sommet sont
   regroupées en un **seul** maximum placé au milieu du plateau — par exemple
   `05:35–05:50` à `3,18 m` donne une seule pleine mer, et non quatre HM successives.
4. **Affinement parabolique (`_parabolic_peak`)** : une parabole passant par trois points
   voisins (espacements éventuellement irréguliers) estime le sommet entre deux mesures de
   5 min. L'instant est arrondi à la minute, borné à l'intervalle des trois points, et
   retenu seulement s'il ne dégrade pas la hauteur du maximum ; sinon le milieu du plateau
   est conservé tel quel.

**Deux interpolations distinctes :**

| Interpolation | Fonction | Rôle | Utilisation |
|---|---|---|---|
| **Linéaire** | `_lerp_time` | Heure de franchissement d'un seuil entre deux points de 5 min | **Toujours** (avec ou sans HLT) |
| **Parabolique** | `_parabolic_peak` | Affinement de l'heure de pleine mer sur un sommet/plateau | **Uniquement en fallback HLT** |

**Limite du fallback** : l'heure HM est estimée à partir d'une courbe échantillonnée toutes
les 5 min et peut différer de 1 à 2 min de l'horaire officiel SHOM (ex. ~`05:40–05:43`
au lieu de `05:41`). Seul un appel `/spm/hlt` réussi garantit l'heure officielle. Dans tous
les cas, l'heure réelle de HM est conservée même si elle tombe avant le lever ou après le
coucher du soleil : le filtre jour ne s'applique qu'à la fenêtre navigable.

Si l'API devenait globalement inaccessible, le remplacement se ferait uniquement dans
`shom.py` (par exemple en branchant une autre source de hauteurs), sans toucher à
`tides.py` ni `render.py`.

## Configuration (référence)

Voir `config.toml` commenté. Points clés :

- `shom.harbor` : identifiant SHOM du port.
- `shom.utc_offset` : décalage horaire des prédictions SHOM (entier).
- `tide.thresholds_meters` : liste de seuils en mètres (du plus large au plus resserré).
  `threshold_meters` (scalaire, ancien nom) reste accepté.
- `tide.daylight_only` : filtre lever/coucher du soleil.
- `tide.min_navigable_minutes` : durée minimale (entier > 0, défaut `60`) de la fenêtre du
  seuil le plus bas ; en dessous, le créneau entier est masqué.
- `display.language` : langue intégrée (`fr` ou `en`, défaut `fr`).
- `display.locale` : locale pour le libellé du jour (repli i18n si absente de l'OS).
- `display.messages` : table de surcharges des clés de messages (prioritaires).
- `location.*` : position/fuseau pour le calcul solaire (IANA, ex. `America/Cayenne`).
- `[[outputs]]` : liste de sorties ; chaque entrée a `format` + `file` (+ options HTML).

## Tests

```bash
.venv/bin/ruff check .
.venv/bin/python -m unittest discover -s tests -v
```

Les tests couvrent : interpolation/franchissements/fenêtres/intersections/maxima locaux
et filtre de durée minimale (tides), PoW, normalisation et découpage HLT sans tranche
d'un jour (shom), rendu JSON/JSONC/HTML, position de l'étiquette HM et i18n (render),
catalogues et surcharges de messages (i18n), chargement config et surcharges CLI
(config).

- Tests de non-régression : plateaux de marée, HM avant le lever du soleil (25–26/12/2026 à
  `ILES_DU_SALUT`), découpage HLT, bascule `hm_side` dans le HTML.
- `tests/test_shom_live.py` appelle la vraie API SHOM pour détecter une rupture de contrat ;
  les blocages WAF/réseau temporaires sont marqués `skip`, et le test peut être désactivé
  localement avec `SHOM_LIVE_TESTS=0`.
- Les tests dépendant d'`ephem` sont sautés automatiquement si le module n'est pas installé.

## Dépendances

- Python 3.11+ (stdlib `tomllib`, `zoneinfo`).
- `ephem` : lever/coucher du soleil (requis quand `daylight_only = true`).
- `Jinja2` : requis uniquement pour la sortie HTML.

Aucune dépendance navigateur/OCR (`selenium`, `opencv`, `pytesseract`, `numpy` supprimés).
