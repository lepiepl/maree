# Marée — fonctionnalités et architecture

## Objectif

Générer les **créneaux de navigation de jour** pour un port, à partir des prédictions
de marée du SHOM. Un créneau est une plage horaire où :

1. la hauteur d'eau est **≥ aux seuils** configurés (par défaut 2,0 / 2,5 / 3,0 m) ;
2. la pleine mer (haute mer) du créneau est incluse ;
3. (option) le créneau est limité au **jour** (intersection avec lever/coucher du soleil).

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
- `output/index.html` (tableau, utilise `output/style.css` ; compatible GitHub Pages)

## Fonctionnalités

- **Source de données SHOM sans navigateur** : appel direct de l'API publique utilisée par
  `https://maree.shom.fr` (`/api/hdm`). Plus de Selenium, plus de geckodriver, plus de
  capture d'écran, plus d'OCR.
- **Calcul précis du seuil** : interpolation linéaire entre les hauteurs d'eau (pas 5 min)
  pour déterminer l'heure de franchissement du seuil, au lieu de lire un graphique en image.
- **Pleine mer fiable** : heure de pleine mer prise depuis les horaires officiels SHOM (HLT),
  avec repli sur le maximum local de la courbe si HLT indisponible.
- **Filtre jour/nuit** : intersection avec lever/coucher du soleil (lib `ephem`), position
  et fuseau configurables.
- **Configuration TOML** lisible et commentée (`config.toml`) : port, seuil, nombre de
  jours, date de départ, fuseau, position, sorties.
- **Sorties multiples** : une même exécution peut écrire plusieurs fichiers (ex. JSONC + HTML).
- **Formats** :
  - `jsonc` : JSON précédé de commentaires d'en-tête (port, seuils, fuseau, date de génération).
  - `json` : même contenu, JSON pur.
  - `html` : rendu Jinja2 à partir de `templates/table.html` (+ copie de `output/style.css`).
- **CLI** : surcharges ponctuelles (`--date`, `--days`, `--harbor`, `--threshold`, `--debug`).
- **Robuste** : erreurs réseau/format remontées clairement ; pas d'état global mutable ;
  le HLT manquant ne bloque pas le calcul (fallback).

## Architecture

```
config.toml          Configuration (TOML, éditable)
maree.py             Point d'entrée / orchestration CLI
shom.py              Client API SHOM (session PoW + requêtes)
tides.py             Calculs purs (franchissements, fenêtres, soleil)
render.py            Rendu des sorties (jsonc/json/html)
templates/
  table.html         Gabarit Jinja2 pour le HTML
output/
  style.css          Feuille de style HTML (copiée à côté du HTML généré)
doc/
  ARCHITECTURE.md    Ce document
tests/
  test_tides.py      Tests unitaires calculs
  test_shom.py       Tests unitaires PoW/normalisation
  test_render.py     Tests unitaires rendu
  test_config.py     Tests unitaires config/CLI
```

### Modules et responsabilités

| Module | Rôle | Dépendances |
|---|---|---|
| `maree.py` | Charge la config TOML, fusionne les options CLI, orchestre la récupération, le calcul et le rendu. | stdlib (`tomllib`, `argparse`, `zoneinfo`) + modules locaux |
| `shom.py` | Gère le défi PoW SHA-256, le jeton de session, et les appels `spm/wl` (hauteurs) et `spm/hlt` (pleines/basses mers). Normalise les réponses. | stdlib uniquement (`urllib`, `hashlib`, `json`) |
| `tides.py` | Fonctions pures : parsing d'heures, interpolation de franchissement de seuil, fenêtres au-dessus du seuil, intersection d'intervalles, maxima locaux, lever/coucher du soleil, assemblage des créneaux. | stdlib (`datetime`, `zoneinfo`) + `ephem` (optionnel selon config) |
| `render.py` | Sérialise les créneaux en JSON/JSONC/HTML. Regroupe par libellé de jour pour le HTML. | stdlib + `jinja2` (seulement pour HTML) |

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

1. **Hauteurs d'eau** : 288 points/jour (toutes les 5 min) récupérés en un appel par plage.
2. **Franchissements** : on parcourt la série ; quand la hauteur croise un seuil, on calcule
   l'instant par interpolation linéaire entre les deux points encadrants.
3. **Fenêtres** : paires (montée au-dessus, redescente en dessous) → intervalles `>= seuil`.
   Le seuil le plus bas définit la fenêtre de référence (filtre jour) autour de la pleine mer.
4. **Pleine mer** : heure HLT `tide.high` tombant dans la fenêtre (sinon maximum local).
5. **Jour** : si `daylight_only=true`, intersection avec `[lever, coucher]` calculé par `ephem`
   pour la latitude/longitude/fuseau configurés ; la pleine mer est réajustée au créneau final.
6. **Multi-seuils** : pour chaque seuil, on calcule la fenêtre `>= seuil` contenant la pleine mer.
   Si la courbe n'atteint pas le seuil (`reached: false`), `start/end` sont `null` (pas d'erreur).
7. **Sortie** : horodatages ISO 8601 avec fuseau (ex. `2026-12-21T09:10:00-03:00`), plus
   un libellé jour localisé.

### API SHOM utilisée

L'API n'est pas un produit public documenté ; c'est le backend du site `maree.shom.fr`.
Elle est isolée dans `shom.py` pour limiter l'impact d'un changement.

- `GET /api/hdm/session/challenge` → PoW (difficulté observée : 4).
- `POST /api/hdm/session/token` avec `{challenge, nonce}` → jeton `X-Maree-Token` (30 min).
- `GET /api/hdm/spm/wl?harborName=...&date=...&duration=...&utc=...&nbWaterLevels=...`
  → hauteurs (par jour).
- `GET /api/hdm/spm/hlt?harborName=...&date=...&duration=...&utc=...&correlation=1`
  → pleines/basses mers (heures officielles). L'endpoint rejette `duration=1`
  (HTTP 403) : `shom.py` demande donc au minimum 2 jours par appel, découpe les
  longues plages en tranches de 2 à 8 jours, puis filtre sur la période demandée.
  En cas d'indisponibilité de HLT, `tides.py` retombe sur les maxima locaux de la
  courbe (plateaux regroupés, sommet affiné par interpolation parabolique) et
  conserve toujours l'heure réelle de pleine mer, même si elle tombe avant le lever
  du soleil (seul le créneau navigable est borné au jour).

Si cette API devenait inaccessible, le remplacement se ferait uniquement dans `shom.py`
(par exemple en branchant une autre source de hauteurs) sans toucher à `tides.py` ni `render.py`.

## Configuration (référence)

Voir `config.toml` commenté. Points clés :

- `shom.harbor` : identifiant SHOM du port.
- `shom.utc_offset` : décalage horaire des prédictions SHOM (entier).
- `tide.thresholds_meters` : liste de seuils en mètres (du plus large au plus resserré).
  `threshold_meters` (scalaire, ancien nom) reste accepté.
- `tide.daylight_only` : filtre lever/coucher du soleil.
- `location.*` : position/fuseau pour le calcul solaire (IANA, ex. `America/Cayenne`).
- `[[outputs]]` : liste de sorties ; chaque entrée a `format` + `file` (+ options HTML).

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Les tests couvrent : interpolation/franchissements/fenêtres/intersections (tides),
PoW et normalisation des réponses (shom), rendu JSON/JSONC/HTML (render),
chargement config et surcharges CLI (config). Les tests dépendant d'`ephem` sont
sautés automatiquement si le module n'est pas installé.

## Dépendances

- Python 3.11+ (stdlib `tomllib`, `zoneinfo`).
- `ephem` : lever/coucher du soleil (requis quand `daylight_only = true`).
- `Jinja2` : requis uniquement pour la sortie HTML.

Aucune dépendance navigateur/OCR (`selenium`, `opencv`, `pytesseract`, `numpy` supprimés).
