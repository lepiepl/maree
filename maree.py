#!/usr/bin/env python3
"""Génère les créneaux de navigation (marée haute de jour) à partir des données SHOM.

- Source: API publique maree.shom.fr (pas de navigateur, pas d'OCR).
- Configuration: config.toml (TOML).
- Sorties: jsonc / json / html (plusieurs simultanées).
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

try:
    import tomllib  # py>=3.11
except Exception:  # pragma: no cover
    tomllib = None  # type: ignore

from i18n import normalize_language
from render import render_all
from shom import ShomClient, ShomError
from tides import compute_windows

DEFAULT_CONFIG = "config.toml"


def load_config(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Fichier de configuration introuvable: {path}")
    if tomllib is None:
        raise RuntimeError("Python 3.11+ requis (module tomllib absent).")
    with path.open("rb") as f:
        data = tomllib.load(f)
    if not isinstance(data, dict):
        raise ValueError("Configuration TOML invalide (racine doit être une table).")
    return data


def _parse_thresholds(cli_thresholds: list[str] | None, tide: dict) -> list[float]:
    raw: list[object] = []
    if cli_thresholds:
        for item in cli_thresholds:
            for part in str(item).split(","):
                part = part.strip()
                if part:
                    raw.append(part)
    else:
        if "thresholds_meters" in tide:
            value = tide.get("thresholds_meters")
            if isinstance(value, list):
                raw.extend(value)
            else:
                raw.append(value)
        elif "threshold_meters" in tide:
            raw.append(tide.get("threshold_meters"))
        else:
            raw.extend([2.0, 2.5, 3.0])

    thresholds: list[float] = []
    for value in raw:
        try:
            threshold = float(value)
        except Exception as exc:
            raise ValueError(f"Seuil invalide: {value!r}") from exc
        if threshold <= 0:
            raise ValueError(f"Le seuil doit être > 0: {value!r}")
        thresholds.append(threshold)

    if not thresholds:
        raise ValueError("Au moins un seuil doit être configuré")

    # dédoublonnage en conservant un ordre stable (du plus bas au plus haut)
    uniq: list[float] = []
    for value in sorted(thresholds):
        if not any(abs(value - existing) < 1e-9 for existing in uniq):
            uniq.append(value)
    return uniq


def build_settings(cfg: dict, args: argparse.Namespace) -> dict:
    shom = cfg.get("shom", {}) if isinstance(cfg.get("shom"), dict) else {}
    tide = cfg.get("tide", {}) if isinstance(cfg.get("tide"), dict) else {}
    loc = cfg.get("location", {}) if isinstance(cfg.get("location"), dict) else {}
    display = cfg.get("display", {}) if isinstance(cfg.get("display"), dict) else {}
    debug = cfg.get("debug", {}) if isinstance(cfg.get("debug"), dict) else {}
    outputs = cfg.get("outputs", [])

    start_date_str = args.date or shom.get("start_date") or ""
    if start_date_str:
        start = date.fromisoformat(str(start_date_str))
    else:
        start = datetime.now().date()

    days = int(args.days if args.days is not None else shom.get("days", 10))
    if days < 1 or days > 30:
        raise ValueError("days doit être compris entre 1 et 30")

    harbor = str(args.harbor or shom.get("harbor", "ILES_DU_SALUT")).strip()
    if not harbor:
        raise ValueError("shom.harbor est vide")

    thresholds = _parse_thresholds(args.threshold, tide)
    try:
        min_navigable_minutes = int(tide.get("min_navigable_minutes", 60))
    except (TypeError, ValueError) as exc:
        raise ValueError("tide.min_navigable_minutes doit être un entier") from exc
    if min_navigable_minutes <= 0:
        raise ValueError("tide.min_navigable_minutes doit être > 0")

    language = normalize_language(
        str(display.get("language") or "") or str(display.get("locale") or "")
    )
    msg_overrides_raw = display.get("messages") or {}
    if not isinstance(msg_overrides_raw, dict):
        raise ValueError("[display.messages] doit être une table (clé = texte)")
    msg_overrides: dict[str, str] = {}
    for key, value in msg_overrides_raw.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise ValueError("[display.messages] doit associer des clés textuelles à des textes")
        msg_overrides[key] = value

    tz_name = str(loc.get("timezone", "America/Cayenne"))
    # validation fuseau
    ZoneInfo(tz_name)

    if not outputs:
        outputs = [{"format": "jsonc", "file": "output/maree.jsonc"}]
    if not isinstance(outputs, list):
        raise ValueError("[[outputs]] doit être une liste de tables")

    return {
        "api_url": str(shom.get("api_url", "https://maree.shom.fr/api/hdm")),
        "harbor": harbor,
        "utc_offset": int(shom.get("utc_offset", -3)),
        "days": days,
        "start_date": start,
        "thresholds_m": thresholds,
        "daylight_only": bool(tide.get("daylight_only", True)),
        "min_navigable_minutes": min_navigable_minutes,
        "language": language,
        "message_overrides": msg_overrides,
        "latitude": float(loc.get("latitude", 5.22)),
        "longitude": float(loc.get("longitude", -52.78)),
        "timezone": tz_name,
        "location_name": str(loc.get("name", "")),
        "locale": str(display.get("locale", "fr_FR.UTF-8") or ""),
        "indent": int(display.get("indent", 2)),
        "outputs": outputs,
        "debug": bool(args.debug or debug.get("enabled", False)),
    }


def run(settings: dict) -> list[Path]:
    client = ShomClient(base_url=settings["api_url"])
    start: date = settings["start_date"]
    days: int = settings["days"]
    harbor: str = settings["harbor"]
    utc_offset: int = settings["utc_offset"]

    if settings["debug"]:
        th = ", ".join(str(v) for v in settings["thresholds_m"])
        print(
            f"[debug] port={harbor} start={start} days={days} "
            f"utc={utc_offset} seuils=[{th}]m"
        )

    # Un appel pour les N jours (hauteurs toutes les 5 min) + un pour les pleines/basses mers.
    levels = client.water_levels_5min(harbor, start, utc_offset, days)
    try:
        hlt = client.high_low_tides(harbor, start, utc_offset, days)
    except ShomError as exc:
        # non bloquant : on sait calculer les pleines mers via les maxima locaux
        if settings["debug"]:
            print(f"[debug] HLT indisponible, fallback sur maxima locaux: {exc}")
        hlt = {}

    if settings["debug"]:
        total = sum(len(v) for v in levels.values())
        print(f"[debug] points={total} jours={len(levels)} hlt_jours={len(hlt)}")

    windows = compute_windows(
        day_points=levels,
        high_tides_by_day=hlt,
        thresholds=settings["thresholds_m"],
        tz_name=settings["timezone"],
        latitude=settings["latitude"],
        longitude=settings["longitude"],
        daylight_only=settings["daylight_only"],
        locale_name=settings["locale"] or None,
        language=settings["language"],
        min_navigable_minutes=settings["min_navigable_minutes"],
    )

    if settings["debug"]:
        for w in windows:
            parts = []
            for t in w.get("thresholds", []):
                if t.get("reached"):
                    parts.append(f"{t['m']}m:{t['start']}-{t['end']}")
                else:
                    parts.append(f"{t['m']}m:non-atteint")
            print(f"[debug] {w['date']} HM={w['high']} {' '.join(parts)}")

    tz = ZoneInfo(settings["timezone"])
    meta = {
        "generated_at": datetime.now(tz).isoformat(timespec="seconds"),
        "harbor": harbor,
        "thresholds_m": settings["thresholds_m"],
        "timezone": settings["timezone"],
        "indent": settings["indent"],
        "language": settings["language"],
        "message_overrides": settings["message_overrides"],
    }
    written = render_all(windows, settings["outputs"], meta=meta)
    return written


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Génère les créneaux de marée (SHOM) en JSONC/JSON/HTML."
    )
    p.add_argument(
        "--config",
        "-c",
        default=DEFAULT_CONFIG,
        help=f"Fichier de configuration TOML (défaut: {DEFAULT_CONFIG})",
    )
    p.add_argument("--date", help="Date de début YYYY-MM-DD (surcharge la config)")
    p.add_argument("--days", type=int, help="Nombre de jours (surcharge la config)")
    p.add_argument("--harbor", help="Identifiant du port SHOM (surcharge la config)")
    p.add_argument(
        "--threshold",
        action="append",
        help="Seuil en mètres (répéter l'option ou séparer par des virgules). Surcharge la config",
    )
    p.add_argument("--debug", action="store_true", help="Mode verbeux")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        cfg = load_config(args.config)
        settings = build_settings(cfg, args)
        written = run(settings)
    except FileNotFoundError as exc:
        print(f"Erreur: {exc}", file=sys.stderr)
        return 2
    except (ValueError, ShomError, RuntimeError) as exc:
        print(f"Erreur: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrompu.", file=sys.stderr)
        return 130

    for path in written:
        print(f"Écrit: {path}")
    if not written:
        print("Aucune sortie générée (vérifiez [[outputs]] dans la config).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
