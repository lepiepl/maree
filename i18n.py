"""Catalogues de traduction et libellés personnalisables (stdlib uniquement).

Priorité des messages : catalogue de la langue < surcharges [display.messages].
"""
from __future__ import annotations

from datetime import date

DEFAULT_LANGUAGE = "fr"

CATALOGS: dict[str, dict[str, str]] = {
    "fr": {
        "title": "Créneaux de navigation",
        "eyebrow": "Prévisions SHOM",
        "timezone": "Fuseau",
        "legend": "Légende des seuils",
        "rising": "marée montante",
        "falling": "marée descendante",
        "hm": "HM",
        "not_reached": "non atteint",
        "empty": "Aucun créneau de navigation pour la période.",
        "footer": "Horaires indicatifs. Vérifier les conditions réelles avant navigation.",
        "aria_direction": "Sens de la marée",
        "aria_timeline": "Timeline des seuils autour de la pleine mer {high}",
        "navigable": "navigable",
        "confort": "confort",
        "optimal": "optimal",
        "jsonc_generated": "Marées générées le",
        "jsonc_port": "Port",
        "jsonc_thresholds": "seuils",
        "jsonc_timezone": "fuseau",
        "jsonc_format": (
            "Format: créneaux par pleine mer, avec fenêtres par seuil (ISO 8601, heure locale)"
        ),
        "jsonc_not_reached": (
            "reached=false signifie que le seuil n'est pas atteint autour de cette pleine mer"
        ),
    },
    "en": {
        "title": "Navigation windows",
        "eyebrow": "SHOM forecasts",
        "timezone": "Timezone",
        "legend": "Height thresholds",
        "rising": "rising tide",
        "falling": "falling tide",
        "hm": "HW",
        "not_reached": "not reached",
        "empty": "No navigation window for this period.",
        "footer": "Indicative times. Always check real conditions before sailing.",
        "aria_direction": "Tide direction",
        "aria_timeline": "Threshold timeline around high tide {high}",
        "navigable": "navigable",
        "confort": "comfortable",
        "optimal": "optimal",
        "jsonc_generated": "Tides generated on",
        "jsonc_port": "Harbor",
        "jsonc_thresholds": "thresholds",
        "jsonc_timezone": "timezone",
        "jsonc_format": (
            "Format: windows per high tide, with time ranges per threshold (ISO 8601, local time)"
        ),
        "jsonc_not_reached": (
            "reached=false means the threshold is not reached around this high tide"
        ),
    },
}

# Noms de jours (lundi -> dimanche) et de mois, en repli quand la locale OS
# demandée n'est pas installée (ex. CI).
DAY_MONTH_NAMES: dict[str, dict[str, list[str]]] = {
    "fr": {
        "weekdays": [
            "Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche",
        ],
        "months": [
            "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
            "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
        ],
    },
    "en": {
        "weekdays": [
            "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
        ],
        "months": [
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ],
    },
}


def normalize_language(language: str | None) -> str:
    """Normalise 'fr_FR.UTF-8', 'en-US', 'FR' en code de catalogue connu."""
    if not language:
        return DEFAULT_LANGUAGE
    base = str(language).strip().lower().replace("-", "_").split("_")[0]
    return base if base in CATALOGS else DEFAULT_LANGUAGE


def build_messages(
    language: str | None = None, overrides: dict[str, str] | None = None
) -> dict[str, str]:
    """Fusionne le catalogue de la langue et les surcharges de configuration."""
    lang = normalize_language(language)
    messages = dict(CATALOGS[DEFAULT_LANGUAGE])
    messages.update(CATALOGS[lang])
    if overrides:
        for key, value in overrides.items():
            if isinstance(key, str) and isinstance(value, str):
                messages[key] = value
    return messages


def day_label(day: date, language: str | None = None) -> str:
    """Libellé déterministe 'Lundi 21 Décembre' / 'Monday 21 December'."""
    names = DAY_MONTH_NAMES[normalize_language(language)]
    label = f"{names['weekdays'][day.weekday()]} {day.day:02d} {names['months'][day.month - 1]}"
    return label[:1].upper() + label[1:]
