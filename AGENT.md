# AGENT.md

Guide de travail pour les contributions humaines/agents sur ce projet.

## Aperçu du projet

- Outil Python **3.11+** qui génère des créneaux de marée de jour à partir de l'API SHOM.
- Code principal : `maree.py` (CLI/orchestration), `shom.py` (client API), `tides.py` (calculs purs), `render.py` (sorties).
- Configuration : `config.toml`. Gabarit HTML : `templates/table.html`. Sorties : `output/`.
- Documentation : `README.md`, `doc/ARCHITECTURE.md`.

## Environnement de développement

Créer un environnement virtuel local (non versionné) :

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Lancer l'outil :

```bash
.venv/bin/python maree.py --config config.toml
```

## Linter (imposé)

- Outil : **ruff** (configuré dans `pyproject.toml`).
- Règle : **aucune erreur ruff n'est acceptée**. Le lint doit passer avant commit.

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check .
```

Résultat attendu : `All checks passed!` (code de sortie `0`).

Pour appliquer les corrections automatiques sûres :

```bash
.venv/bin/ruff check . --fix
```

Configuration en vigueur (`pyproject.toml`) :

```toml
[tool.ruff]
target-version = "py311"
line-length = 100

[tool.ruff.lint]
select = ["E", "F", "I"]  # pycodestyle errors, pyflakes, imports
```

## Tests unitaires (imposés)

- Framework : `unittest` (stdlib).
- Règle : la suite doit passer avant chaque commit/push.

```bash
.venv/bin/python -m unittest discover -s tests -v
```

- Tout nouveau comportement ou correctif doit inclure un test dans `tests/`.
- Les tests doivent être **déterministes** et isolés (pas d'heure réelle non contrôlée, pas d'état global partagé, pas d'ordre dépendant).
- Les calculs métier vont de préférence dans `tides.py` / fonctions pures pour rester testables sans I/O.
- `tests/test_shom_live.py` appelle la vraie API SHOM : il doit **échouer** si le contrat API change ; les indisponibilités réseau/WAF temporaires peuvent être marquées `skip`. Désactivation locale possible :

```bash
SHOM_LIVE_TESTS=0 .venv/bin/python -m unittest discover -s tests -v
```

## Conventions Python

- Compatibilité cible : Python 3.11+.
- Séparation claire des responsabilités : I/O/API (`shom.py`), calcul (`tides.py`), rendu (`render.py`), CLI (`maree.py`).
- Fonctions petites, typées, noms explicites ; docstrings utiles (pas de bruit).
- Erreurs explicites (`ShomError`, `ValueError`, etc.) ; ne pas masquer silencieusement les exceptions.
- Pas de dépendance lourde sans justification (le projet évite navigateur/OCR).
- Dépendances runtime dans `requirements.txt` ; dépendances dev dans `requirements-dev.txt`.

## Git / CI / hygiène

- Ne pas committer : `.venv/`, `__pycache__/`, `.ruff_cache/`, fichiers générés (`output/*.html`, `output/*.json`, `output/*.jsonc`), secrets.
- CI GitHub Actions : `.github/workflows/tests.yml` exécute **ruff** puis `unittest discover` sur push/PR (Python 3.11/3.12).
- Mettre à jour `README.md` ou `doc/ARCHITECTURE.md` quand le comportement, la config ou l'architecture change.
- Commits petits et explicites, décrivant le pourquoi du changement.
