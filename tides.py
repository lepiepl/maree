"""Calculs de marée: franchissements de seuil et créneaux exploitables.

Fonctions pures, sans I/O, pour faciliter les tests.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Crossing:
    at: datetime
    kind: str  # "rising" (monte au-dessus) ou "falling" (passe en dessous)


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime
    high: datetime | None = None


def parse_time(day: date, hhmmss: str, tz: ZoneInfo) -> datetime:
    """Parse 'HH:MM' ou 'HH:MM:SS' en datetime aware."""
    parts = hhmmss.strip().split(":")
    if len(parts) == 2:
        h, m = parts
        s = 0
    elif len(parts) == 3:
        h, m, s = parts
    else:
        raise ValueError(f"Heure invalide: {hhmmss!r}")
    return datetime(day.year, day.month, day.day, int(h), int(m), int(s), tzinfo=tz)


def _lerp_time(t1: datetime, v1: float, t2: datetime, v2: float, threshold: float) -> datetime:
    """Interpolation linéaire du moment où la valeur vaut `threshold` entre (t1,v1) et (t2,v2)."""
    if v2 == v1:
        return t1
    ratio = (threshold - v1) / (v2 - v1)
    # borner pour éviter les dérives numériques
    ratio = max(0.0, min(1.0, ratio))
    delta = t2 - t1
    return t1 + timedelta(seconds=delta.total_seconds() * ratio)


def threshold_crossings(points: list[tuple[datetime, float]], threshold: float) -> list[Crossing]:
    """Trouve les instants où la courbe croise `threshold`.

    - rising : valeur passe de < threshold à >= threshold
    - falling: valeur passe de >= threshold à < threshold
    Les points doivent être triés chronologiquement.
    """
    crossings: list[Crossing] = []
    if len(points) < 2:
        return crossings
    prev_t, prev_v = points[0]
    for cur_t, cur_v in points[1:]:
        if prev_v < threshold <= cur_v:
            crossings.append(Crossing(at=_lerp_time(prev_t, prev_v, cur_t, cur_v, threshold), kind="rising"))
        elif prev_v >= threshold > cur_v:
            crossings.append(Crossing(at=_lerp_time(prev_t, prev_v, cur_t, cur_v, threshold), kind="falling"))
        prev_t, prev_v = cur_t, cur_v
    return crossings


def windows_above_threshold(points: list[tuple[datetime, float]], threshold: float) -> list[Window]:
    """Retourne les intervalles où hauteur >= threshold.

    Gère le cas où la courbe démarre déjà au-dessus du seuil.
    """
    if not points:
        return []
    crossings = threshold_crossings(points, threshold)
    windows: list[Window] = []
    # si on commence au-dessus (ou pile au seuil) le premier événement pertinent est un falling
    above = points[0][1] >= threshold
    start: datetime | None = points[0][0] if above else None
    for c in crossings:
        if c.kind == "rising":
            if start is None:
                start = c.at
        elif c.kind == "falling":
            if start is not None:
                if c.at >= start:
                    windows.append(Window(start=start, end=c.at))
                start = None
    # finit au-dessus du seuil
    if start is not None:
        end = points[-1][0]
        if end >= start:
            windows.append(Window(start=start, end=end))
    return windows


def intersection(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> tuple[datetime, datetime] | None:
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    if start <= end:
        return (start, end)
    return None


def local_maxima(points: list[tuple[datetime, float]]) -> list[tuple[datetime, float]]:
    """Maxima locaux (pleines mers) sur une série discrète."""
    res: list[tuple[datetime, float]] = []
    for i in range(1, len(points) - 1):
        t, v = points[i]
        if points[i - 1][1] < v >= points[i + 1][1]:
            res.append((t, v))
    return res


def high_tides_in_window(window: Window, points: list[tuple[datetime, float]]) -> list[datetime]:
    """Heures des maxima locaux (pleines mers) situés dans la fenêtre."""
    highs: list[datetime] = []
    for t, _v in local_maxima(points):
        if window.start <= t <= window.end:
            highs.append(t)
    # fallback : prendre le point max de la fenêtre si aucun max local discret
    if not highs:
        in_win = [(t, v) for t, v in points if window.start <= t <= window.end]
        if in_win:
            highs.append(max(in_win, key=lambda x: x[1])[0])
    return highs


def sunrise_sunset(day: date, latitude: float, longitude: float, tz_name: str) -> tuple[datetime, datetime] | None:
    """Lever/coucher du soleil en heure locale (aware). Retourne None si non défini."""
    try:
        import ephem  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "Le module 'ephem' est requis pour le calcul jour/nuit. "
            "Installez-le avec: pip install ephem"
        ) from exc

    obs = ephem.Observer()
    obs.lat = str(latitude)
    obs.lon = str(longitude)
    obs.date = day.strftime("%Y/%m/%d")

    sun = ephem.Sun()
    try:
        rise_utc = obs.next_rising(sun).datetime().replace(tzinfo=ZoneInfo("UTC"))
        set_utc = obs.next_setting(sun).datetime().replace(tzinfo=ZoneInfo("UTC"))
    except (ephem.AlwaysUpError, ephem.NeverUpError):
        return None

    tz = ZoneInfo(tz_name)
    rise_local = rise_utc.astimezone(tz)
    set_local = set_utc.astimezone(tz)

    # selon l'heure de calcul, next_setting peut tomber avant next_rising
    # on normalise pour avoir lever < coucher sur la journée locale demandée
    if set_local < rise_local:
        # recalculer coucher après le lever
        obs.date = rise_utc
        try:
            set_utc = obs.next_setting(sun).datetime().replace(tzinfo=ZoneInfo("UTC"))
            set_local = set_utc.astimezone(tz)
        except (ephem.AlwaysUpError, ephem.NeverUpError):
            return None
    return (rise_local, set_local)


def _format_day_label(day: date, locale_name: str | None) -> str:
    """Libellé type 'Lundi 21 décembre'."""
    import locale as locale_mod

    loc = locale_name or ""
    previous = locale_mod.setlocale(locale_mod.LC_TIME)
    try:
        if loc:
            try:
                locale_mod.setlocale(locale_mod.LC_TIME, loc)
            except locale.Error:
                # fallback: laisser la locale courante
                pass
        label = day.strftime("%A %d %B")
    finally:
        try:
            locale_mod.setlocale(locale_mod.LC_TIME, previous)
        except Exception:
            pass
    # capitalisation sobre
    return label[:1].upper() + label[1:] if label else label


def compute_windows(
    *,
    day_points: dict[str, list[tuple[str, float]]],
    high_tides_by_day: dict[str, list[dict]] | None,
    threshold: float,
    tz_name: str,
    latitude: float,
    longitude: float,
    daylight_only: bool,
    locale_name: str | None = None,
) -> list[dict]:
    """Calcule les créneaux exploitables.

    Retourne une liste de dicts prêts à sérialiser:
      {date, label, start, end, high, start_ts, end_ts, high_ts}
    où *_ts sont des ISO 8601 aware et start/end/high des HH:MM locaux.
    """
    tz = ZoneInfo(tz_name)
    results: list[dict] = []

    for day_key in sorted(day_points.keys()):
        rows = day_points[day_key]
        points: list[tuple[datetime, float]] = []
        day = date.fromisoformat(day_key)
        for t_str, h in rows:
            try:
                points.append((parse_time(day, t_str, tz), float(h)))
            except Exception:
                continue
        points.sort(key=lambda x: x[0])
        if not points:
            continue

        # Étendre un peu avec les points du jour suivant/précédent si présents
        # (inutile ici car on traite jour par jour; l'API donne des journées complètes)

        wins = windows_above_threshold(points, threshold)

        # index des pleines mers fournies par l'API (plus fiable que les maxima locaux)
        api_highs: list[datetime] = []
        for item in (high_tides_by_day or {}).get(day_key, []):
            if item.get("type") == "tide.high" and item.get("time"):
                try:
                    api_highs.append(parse_time(day, str(item["time"]), tz))
                except Exception:
                    pass

        # Si on n'a pas de HLT, on déduit des maxima locaux
        if not api_highs:
            api_highs = [t for t, _ in local_maxima(points)]

        sun = sunrise_sunset(day, latitude, longitude, tz_name) if daylight_only else None

        for w in wins:
            # garder les fenêtres qui contiennent une pleine mer (ou à défaut toutes)
            highs_in = [h for h in api_highs if w.start <= h <= w.end]
            if not highs_in:
                # pas de pleine mer cataloguée dans la fenêtre : on prend le max local
                highs_in = high_tides_in_window(w, points)

            # s'il y a plusieurs pleines mers dans la même fenêtre (rare), on duplique
            if not highs_in:
                highs_in = [None]  # type: ignore[list-item]

            for high in highs_in:
                start, end = w.start, w.end
                if daylight_only:
                    if sun is None:
                        continue
                    inter = intersection(start, end, sun[0], sun[1])
                    if inter is None:
                        continue
                    start, end = inter
                # la pleine mer doit être dans le créneau final
                if high is not None and not (start <= high <= end):
                    # si la pleine mer est hors créneau jour, on garde quand même le créneau
                    # mais on ne force pas la haute; on prend la haute la plus proche dans le créneau
                    in_slot = [h for h in api_highs if start <= h <= end]
                    if in_slot:
                        high = in_slot[0]
                    else:
                        # recalculer un max local dans le créneau
                        local = [(t, v) for t, v in points if start <= t <= end]
                        high = max(local, key=lambda x: x[1])[0] if local else high

                results.append({
                    "date": day_key,
                    "label": _format_day_label(day, locale_name),
                    "start": start.strftime("%H:%M"),
                    "end": end.strftime("%H:%M"),
                    "high": high.strftime("%H:%M") if high else None,
                    "start_iso": start.isoformat(),
                    "end_iso": end.isoformat(),
                    "high_iso": high.isoformat() if high else None,
                })

    # dédoublonner (peut arriver si la fenêtre touche deux jours/itérations)
    seen: set[tuple[str, str, str]] = set()
    uniq: list[dict] = []
    for r in results:
        key = (r["date"], r["start_iso"], r["end_iso"])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)
    uniq.sort(key=lambda r: r["start_iso"])
    return uniq
