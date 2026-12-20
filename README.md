# Marée

[![Tests](https://github.com/lepiepl/maree/actions/workflows/tests.yml/badge.svg?branch=master)](https://github.com/lepiepl/maree/actions/workflows/tests.yml)

Génère les **créneaux de navigation de jour** pour un port à partir des prédictions
officielles du [SHOM](https://maree.shom.fr).

Un créneau retenu correspond à une plage où :
- la hauteur d'eau est **≥ au seuil** configuré (par défaut 2,0 m) ;
- la **pleine mer** du créneau est incluse ;
- le créneau est de **jour** (intersection avec le lever/coucher du soleil, optionnel).

Les données sont lues directement via l'API publique de `maree.shom.fr` (pas de
navigateur, pas d'OCR). Le seuil est calculé par interpolation sur les hauteurs d'eau
(pas 5 minutes).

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
- `output/maree.html` — tableau HTML (avec `output/style.css`)

### Options en ligne de commande

Les options surchargent ponctuellement la configuration, sans modifier `config.toml` :

```bash
.venv/bin/python maree.py --help

.venv/bin/python maree.py --config config.toml
.venv/bin/python maree.py --date 2026-12-20 --days 7
.venv/bin/python maree.py --harbor ILES_DU_SALUT --threshold 2.0
.venv/bin/python maree.py --debug
```

| Option | Description |
|---|---|
| `-c, --config` | Fichier de configuration TOML (défaut : `config.toml`) |
| `--date` | Date de début `YYYY-MM-DD` (défaut : aujourd'hui) |
| `--days` | Nombre de jours à générer |
| `--harbor` | Identifiant du port SHOM |
| `--threshold` | Seuil de hauteur d'eau en mètres |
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
threshold_meters = 2.0      # hauteur d'eau minimale (m)
daylight_only = true        # ne garder que les créneaux de jour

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
file = "output/maree.html"
template = "templates/table.html"
copy_css = true
```

### Choisir un port

Le champ `shom.harbor` est l'identifiant SHOM du port (le même que dans l'URL de
`maree.shom.fr`, ex. `ILES_DU_SALUT`, `CAYENNE_DEGRAD_DES_CANNES`, ...).

### Formats de sortie

Vous pouvez déclarer plusieurs blocs `[[outputs]]` : chaque bloc produit un fichier.

| Format | Description |
|---|---|
| `jsonc` | JSON avec commentaires d'en-tête (port, seuil, fuseau, date de génération) |
| `json` | JSON pur (même structure) |
| `html` | Tableau HTML rendu depuis `templates/table.html` |

Structure d'un créneau (JSON/JSONC) :

```json
{
  "date": "2026-12-21",
  "label": "Lundi 21 décembre",
  "start": "2026-12-21T09:10:00-03:00",
  "end": "2026-12-21T13:05:00-03:00",
  "high": "2026-12-21T11:08:00-03:00"
}
```

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Documentation

- [`doc/ARCHITECTURE.md`](doc/ARCHITECTURE.md) — fonctionnement, architecture des modules
  et détail du calcul.

## Notes

- L'outil interroge l'API web publique de `maree.shom.fr` (non documentée comme produit).
  L'accès est isolé dans `shom.py` pour faciliter un remplacement si besoin.
- Les prédictions proviennent du SHOM ; vérifiez toujours les conditions réelles avant toute
  navigation.
