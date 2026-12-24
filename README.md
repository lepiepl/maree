# Marée

[![Tests](https://github.com/lepiepl/maree/actions/workflows/tests.yml/badge.svg?branch=master)](https://github.com/lepiepl/maree/actions/workflows/tests.yml)

Génère les **créneaux de navigation de jour** pour un port à partir des prédictions
officielles du [SHOM](https://maree.shom.fr).

Chaque créneau est ancré sur une **pleine mer** et correspond à une plage où :
- la hauteur d'eau est **≥ aux seuils** configurés (par défaut 2,0 / 2,5 / 3,0 m) ;
- la fenêtre du seuil le plus bas dure au moins `min_navigable_minutes` (défaut : 60 min),
  sinon la pleine mer est masquée ;
- le créneau est de **jour** (intersection avec le lever/coucher du soleil, optionnel).

L'heure de pleine mer est l'horaire réel (officiel SHOM, sinon estimé sur la courbe) :
elle peut tomber **en dehors** du créneau de jour, par exemple avant le lever ou après le
coucher du soleil. Seule la fenêtre navigable est bornée au jour ; l'heure HM affichée et
son repère sur la timeline ne sont pas décalés.

Chaque seuil est évalué autour de la pleine mer : il peut être **atteint** (fenêtre horaire)
ou **non atteint** (quand la courbe ne croise pas ce seuil).

Les données sont lues directement via l'API publique de `maree.shom.fr` (pas de
navigateur, pas d'OCR). Les heures de franchissement des seuils sont calculées par
interpolation linéaire sur les hauteurs d'eau (pas de pas de 5 minutes).

## Prérequis

- Python **3.11+**
- Accès réseau vers `https://maree.shom.fr`

## Installation

```bash
git clone git@github.com:lepiepl/maree.git
cd maree
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Dépendances : `ephem` (lever/coucher du soleil) et `Jinja2` (rendu HTML).

## Utilisation

Lancer avec la configuration par défaut (`config.toml`) :

```bash
.venv/bin/python maree.py
```

Sorties générées (par défaut) :
- `output/maree.jsonc` — créneaux au format JSONC (horodatages ISO 8601, commenté)
- `output/index.html` — timeline HTML (avec `output/style.css`), prête pour GitHub Pages

### Options en ligne de commande

Les options surchargent ponctuellement la configuration, sans modifier `config.toml` :

```bash
.venv/bin/python maree.py --help

.venv/bin/python maree.py --config config.toml
.venv/bin/python maree.py --date 2026-12-20 --days 7
.venv/bin/python maree.py --harbor ILES_DU_SALUT --threshold 2.0 --threshold 2.5 --threshold 3.0
.venv/bin/python maree.py --debug
```

| Option | Description |
|---|---|
| `-c, --config` | Fichier de configuration TOML (défaut : `config.toml`) |
| `--date` | Date de début `YYYY-MM-DD` (défaut : aujourd'hui) |
| `--days` | Nombre de jours à générer |
| `--harbor` | Identifiant du port SHOM |
| `--threshold` | Seuil(s) en mètres (option répétable ou valeurs séparées par des virgules) |
| `--debug` | Affiche le détail du calcul (requêtes, points, créneaux) |

## Configuration

Toute la configuration se fait dans [`config.toml`](config.toml) (TOML, commenté).

Extrait :

```toml
[shom]
harbor = "ILES_DU_SALUT"   # identifiant du port SHOM
utc_offset = -3             # fuseau des prédictions SHOM (heures)
days = 10
start_date = ""             # vide = aujourd'hui, sinon "YYYY-MM-DD"

[tide]
# seuils (m), du plus large au plus resserré
thresholds_meters = [2.0, 2.5, 3.0]
daylight_only = true        # ne garder que les créneaux de jour
min_navigable_minutes = 60  # durée min du seuil le plus bas, sinon créneau masqué

[display]
language = "fr"             # langue intégrée : "fr" ou "en"
locale = "fr_FR.UTF-8"      # libellé du jour (repli i18n si locale absente)
indent = 2

# Surcharges optionnelles (prioritaires sur le catalogue de display.language)
[display.messages]
# navigable = "navigable"
# confort = "confort"
# optimal = "optimal"
# not_reached = "non atteint"

[location]
name = "Kourou"
latitude = 5.22
longitude = -52.78
timezone = "America/Cayenne"  # fuseau IANA pour les heures affichées

# Plusieurs sorties possibles en même temps
[[outputs]]
format = "jsonc"
file = "output/maree.jsonc"

[[outputs]]
format = "html"
file = "output/index.html"
template = "templates/table.html"
copy_css = true
```

### Choisir un port

Le champ `shom.harbor` est l'identifiant SHOM du port (le même que dans l'URL de
`maree.shom.fr`, ex. `ILES_DU_SALUT`, `CAYENNE_DEGRAD_DES_CANNES`, ...).

### Durée minimale du créneau

`tide.min_navigable_minutes` (défaut `60`, entier > 0) fixe la durée minimale de la fenêtre
du **seuil le plus bas** (le plus large, « navigable »). Si cette fenêtre est plus courte ou
n'est pas atteinte, **toute la pleine mer est masquée** (tous les seuils), dans toutes les
sorties. La durée est mesurée sur la fenêtre finale (après filtre jour si `daylight_only`).

### Libellés et internationalisation

Deux langues sont intégrées dans `i18n.py` : `fr` et `en`. `display.language` traduit
l'interface HTML (titres, légendes, repère HM, « non atteint », libellés `navigable` /
`confort` / `optimal`) et les commentaires d'en-tête JSONC. Le libellé du jour suit
`display.locale` avec un repli déterministe dans la langue choisie si la locale système
n'est pas installée.

Pour personnaliser un ou plusieurs textes sans modifier le code, ajoutez-les dans
`[display.messages]` (prioritaires sur le catalogue) :

```toml
[display]
language = "fr"

[display.messages]
navigable = "navigable"
confort = "confort"
optimal = "optimal"
not_reached = "non atteint"
```

Les clés disponibles sont celles du catalogue `fr` dans `i18n.py` (dont `title`, `legend`,
`rising`, `falling`, `hm`, `footer`, `navigable`, `confort`, `optimal`, `not_reached`,
`jsonc_*`).

### Formats de sortie

Vous pouvez déclarer plusieurs blocs `[[outputs]]` : chaque bloc produit un fichier.

| Format | Description |
|---|---|
| `jsonc` | JSON avec commentaires d'en-tête (port, seuils, fuseau, date de génération) |
| `json` | JSON pur (même structure) |
| `html` | Timeline HTML rendue depuis `templates/table.html` |

Structure d'un créneau (JSON/JSONC) :

```json
{
  "date": "2026-12-21",
  "label": "Lundi 21 décembre",
  "high": "2026-12-21T11:08:00-03:00",
  "thresholds": [
    { "m": 2.0, "reached": true,  "start": "2026-12-21T09:10:00-03:00", "end": "2026-12-21T13:05:00-03:00" },
    { "m": 2.5, "reached": true,  "start": "2026-12-21T09:40:00-03:00", "end": "2026-12-21T12:30:00-03:00" },
    { "m": 3.0, "reached": false, "start": null, "end": null }
  ]
}
```

`reached: false` (avec `start`/`end` à `null`) signifie que la courbe de marée n'a pas
atteint ce seuil autour de cette pleine mer.

## Tests

```bash
.venv/bin/ruff check .
.venv/bin/python -m unittest discover -s tests -v
```

## Documentation

- [`doc/ARCHITECTURE.md`](doc/ARCHITECTURE.md) — fonctionnement, architecture des modules
  et détail du calcul.

## Notes

- L'outil interroge l'API web publique de `maree.shom.fr` (non documentée comme produit).
  L'accès est isolé dans `shom.py` pour faciliter un remplacement si besoin.
- L'endpoint des pleines/basses mers (`/spm/hlt`) refuse `duration=1` (HTTP 403) : `shom.py`
  demande au moins 2 jours par tranche puis filtre sur la période demandée. Si HLT reste
  indisponible, les heures de pleine mer sont estimées depuis la courbe des hauteurs
  (maxima locaux, plateaux regroupés et sommet affiné par interpolation parabolique) ;
  voir [`doc/ARCHITECTURE.md`](doc/ARCHITECTURE.md) pour le détail.
- Les prédictions proviennent du SHOM ; vérifiez toujours les conditions réelles avant toute
  navigation.
