"""Calculs de marée: franchissements de seuil et créneaux exploitables.

Fonctions pures, sans I/O, pour faciliter les tests.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from i18n import day_label as _i18n_day_label
from i18n import normalize_language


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
            at = _lerp_time(prev_t, prev_v, cur_t, cur_v, threshold)
            crossings.append(Crossing(at=at, kind="rising"))
        elif prev_v >= threshold > cur_v:
            at = _lerp_time(prev_t, prev_v, cur_t, cur_v, threshold)
            crossings.append(Crossing(at=at, kind="falling"))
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


def intersection(
    a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime
) -> tuple[datetime, datetime] | None:
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    if start <= end:
        return (start, end)
    return None


def _parabolic_peak(
    t1: datetime, v1: float, t2: datetime, v2: float, t3: datetime, v3: float
) -> tuple[datetime, float]:
    """Affinement parabolique du sommet (3 points uniformément espacés ou non)."""
    x1, x2, x3 = t1.timestamp(), t2.timestamp(), t3.timestamp()
    denom = (x1 - x2) * (x1 - x3) * (x2 - x3)
    if denom == 0:
        return (t2, v2)
    a = (x3 * (v2 - v1) + x2 * (v1 - v3) + x1 * (v3 - v2)) / denom
    b = (x3 * x3 * (v1 - v2) + x2 * x2 * (v3 - v1) + x1 * x1 * (v2 - v3)) / denom
    if a == 0:
        return (t2, v2)
    xv = -b / (2 * a)
    # ne pas extrapoler hors de l'intervalle
    if not (min(x1, x3) <= xv <= max(x1, x3)):
        return (t2, v2)
    yv = a * xv * xv + b * xv + (
        (x2 * x3 * (x2 - x3) * v1 + x3 * x1 * (x3 - x1) * v2 + x1 * x2 * (x1 - x2) * v3) / denom
    )
    if yv < v2:
        return (t2, v2)
    # arrondir à la minute pour rester lisible/stable
    dt = datetime.fromtimestamp(xv, tz=t2.tzinfo).replace(second=0, microsecond=0)
    # choisir la minute la plus proche
    frac = datetime.fromtimestamp(xv, tz=t2.tzinfo)
    if frac.second >= 30:
        dt = dt + timedelta(minutes=1)
    return (dt, float(yv))


def local_maxima(points: list[tuple[datetime, float]]) -> list[tuple[datetime, float]]:
    """Maxima locaux (pleines mers) sur une série discrète.

    Gère les plateaux (valeurs égales au sommet) en retenant le milieu du plateau,
    ce qui évite les faux maxima multiples sur une mer quasi-étale.
    Affine le sommet par interpolation parabolique (utile quand le vrai pic tombe
    entre deux points de 5 minutes).
    """
    res: list[tuple[datetime, float]] = []
    i = 1
    n = len(points)
    while i < n - 1:
        t, v = points[i]
        if points[i - 1][1] < v >= points[i + 1][1]:
            # étendre le plateau éventuel (valeurs égales au sommet)
            j = i
            while j + 1 < n and points[j + 1][1] == v:
                j += 1
            # vrai maximum seulement si la valeur retombe après le plateau
            if j + 1 < n and points[j + 1][1] < v:
                mid = (i + j) // 2
                # affiner avec le voisin du pic (ou du milieu de plateau)
                left = max(0, mid - 1)
                right = min(n - 1, mid + 1)
                if right - left == 2:
                    peak_t, _ = _parabolic_peak(
                        points[left][0], points[left][1],
                        points[mid][0], points[mid][1],
                        points[right][0], points[right][1],
                    )
                    res.append((peak_t, v))
                else:
                    res.append(points[mid])
                i = j + 1
                continue
            # plateau au bord de série: pas un maximum confirmé
            if j + 1 >= n:
                break
        i += 1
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


def sunrise_sunset(
    day: date, latitude: float, longitude: float, tz_name: str
) -> tuple[datetime, datetime] | None:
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


def _format_day_label(
    day: date, locale_name: str | None, language: str | None = None
) -> str:
    """Libellé type 'Lundi 21 Décembre', avec repli i18n si la locale OS est absente."""
    import locale as locale_mod

    lang = normalize_language(language or locale_name)
    loc = locale_name or ""
    if not loc:
        return _i18n_day_label(day, lang)
    previous = locale_mod.setlocale(locale_mod.LC_TIME)
    try:
        try:
            locale_mod.setlocale(locale_mod.LC_TIME, loc)
        except locale_mod.Error:
            return _i18n_day_label(day, lang)
        label = day.strftime("%A %d %B")
    finally:
        try:
            locale_mod.setlocale(locale_mod.LC_TIME, previous)
        except Exception:
            pass
    # capitalisation sobre
    return label[:1].upper() + label[1:] if label else label


def _normalize_thresholds(thresholds: list[float] | tuple[float, ...]) -> list[float]:
    if not thresholds:
        raise ValueError("Au moins un seuil est requis")
    cleaned: list[float] = []
    for value in thresholds:
        value = float(value)
        if value <= 0:
            raise ValueError(f"Seuil invalide (doit être > 0): {value}")
        cleaned.append(value)
    uniq: list[float] = []
    for value in sorted(cleaned):
        if not any(abs(value - existing) < 1e-9 for existing in uniq):
            uniq.append(value)
    return uniq


def _window_for_high(
    points: list[tuple[datetime, float]], threshold: float, high: datetime
) -> Window | None:
    for window in windows_above_threshold(points, threshold):
        if window.start <= high <= window.end:
            return window
    return None


def _clip_window(window: Window, start: datetime, end: datetime) -> Window | None:
    s = max(window.start, start)
    e = min(window.end, end)
    if s <= e:
        return Window(start=s, end=e)
    return None


def _flatten_points(
    day_points: dict[str, list[tuple[str, float]]], tz: ZoneInfo
) -> list[tuple[datetime, float]]:
    """Aplati les points jour->hauteurs en une série continue triée."""
    flat: list[tuple[datetime, float]] = []
    for day_key in sorted(day_points.keys()):
        try:
            day = date.fromisoformat(day_key)
        except Exception:
            continue
        for t_str, h in day_points[day_key]:
            try:
                flat.append((parse_time(day, str(t_str), tz), float(h)))
            except Exception:
                continue
    flat.sort(key=lambda x: x[0])
    # dédoublonnage sur l'instant (conserve la dernière valeur)
    dedup: list[tuple[datetime, float]] = []
    for t, v in flat:
        if dedup and dedup[-1][0] == t:
            dedup[-1] = (t, v)
        else:
            dedup.append((t, v))
    return dedup


def _collect_highs(
    high_tides_by_day: dict[str, list[dict]] | None, tz: ZoneInfo
) -> list[datetime]:
    highs: list[datetime] = []
    for day_key in sorted((high_tides_by_day or {}).keys()):
        try:
            day = date.fromisoformat(day_key)
        except Exception:
            continue
        for item in (high_tides_by_day or {}).get(day_key, []):
            if item.get("type") == "tide.high" and item.get("time"):
                try:
                    highs.append(parse_time(day, str(item["time"]), tz))
                except Exception:
                    pass
    highs.sort()
    # dédoublonnage
    uniq: list[datetime] = []
    for h in highs:
        if not uniq or uniq[-1] != h:
            uniq.append(h)
    return uniq


def _daylight_window(
    high: datetime | None, start: datetime, end: datetime,
    latitude: float, longitude: float, tz_name: str,
) -> tuple[datetime, datetime] | None:
    """Intersection du créneau avec le jour (lever/coucher) autour de la pleine mer.

    Gère les fenêtres qui chevauchent minuit en essayant le jour de la pleine mer
    et, si besoin, les jours adjacents couverts par la fenêtre.
    """
    anchor = (high or start).astimezone(ZoneInfo(tz_name))
    candidate_days = [anchor.date()]
    start_day = start.astimezone(ZoneInfo(tz_name)).date()
    end_day = end.astimezone(ZoneInfo(tz_name)).date()
    for d in (start_day, end_day):
        if d not in candidate_days:
            candidate_days.append(d)
    # aussi la veille du start si proche de minuit
    prev = start_day - timedelta(days=1)
    if prev not in candidate_days:
        candidate_days.append(prev)

    best: tuple[datetime, datetime] | None = None
    for day in candidate_days:
        sun = sunrise_sunset(day, latitude, longitude, tz_name)
        if sun is None:
            continue
        inter = intersection(start, end, sun[0], sun[1])
        if inter is None:
            continue
        # garder l'intersection qui contient la pleine mer, sinon la plus large
        if high is not None and inter[0] <= high <= inter[1]:
            return inter
        if best is None or (inter[1] - inter[0]) > (best[1] - best[0]):
            best = inter
    # si aucune ne contient la HM, retourner la meilleure intersection (la HM
    # sera recadrée sur le créneau par l'appelant) ou None.
    return best


def compute_windows(
    *,
    day_points: dict[str, list[tuple[str, float]]],
    high_tides_by_day: dict[str, list[dict]] | None,
    threshold: float | None = None,
    thresholds: list[float] | tuple[float, ...] | None = None,
    tz_name: str,
    latitude: float,
    longitude: float,
    daylight_only: bool,
    locale_name: str | None = None,
    language: str | None = None,
    min_navigable_minutes: int | None = None,
) -> list[dict]:
    """Calcule les créneaux exploitables pour un ou plusieurs seuils.

    Retourne une liste de dicts prêts à sérialiser:
      {date, label, high, high_iso, thresholds: [{m, reached, start, end, start_iso, end_iso}]}

    - Les créneaux sont ancrés sur les pleines mers (HLT, sinon maxima locaux).
    - Le calcul se fait sur une timeline continue (tous les jours aplatis) pour
      ne pas couper les fenêtres qui traversent minuit.
    - Le seuil le plus bas définit la fenêtre de référence (et le filtre jour).
    - Pour chaque seuil, on calcule la fenêtre >= seuil contenant la pleine mer.
      Si le seuil n'est pas atteint autour de cette pleine mer: reached=False et horaires None.
    - Si `min_navigable_minutes` est fourni, les créneaux dont la fenêtre du seuil le plus
      bas dure moins de cette durée (ou n'est pas atteinte) sont masqués.
    """
    if thresholds is None:
        if threshold is None:
            raise ValueError("threshold ou thresholds requis")
        thresholds = [threshold]
    threshold_values = _normalize_thresholds(list(thresholds))
    reference_threshold = threshold_values[0]

    tz = ZoneInfo(tz_name)
    points = _flatten_points(day_points, tz)
    if not points:
        return []

    api_highs = _collect_highs(high_tides_by_day, tz)
    # fallback global si aucune HLT fournie
    if not api_highs:
        api_highs = [t for t, _ in local_maxima(points)]

    wins = windows_above_threshold(points, reference_threshold)
    results: list[dict] = []

    for w in wins:
        # garder les fenêtres qui contiennent une pleine mer (ou à défaut toutes)
        highs_in = [h for h in api_highs if w.start <= h <= w.end]
        if not highs_in:
            # fenêtre tronquée au bord de la plage de données (pas de HLT connu dedans)
            # -> on ignore pour éviter une HM fantôme au bord (00:00 / fin de série)
            at_start_edge = w.start == points[0][0]
            at_end_edge = w.end == points[-1][0]
            if at_start_edge or at_end_edge:
                continue
            # pas de pleine mer cataloguée dans la fenêtre : on prend le max local
            highs_in = high_tides_in_window(w, points)

        # s'il y a plusieurs pleines mers dans la même fenêtre (rare), on duplique
        if not highs_in:
            highs_in = [None]  # type: ignore[list-item]

        for high in highs_in:
            start, end = w.start, w.end
            if daylight_only:
                inter = _daylight_window(high, start, end, latitude, longitude, tz_name)
                if inter is None:
                    continue
                start, end = inter

            # Conserver l'heure réelle de pleine mer (même si elle tombe hors de la
            # fenêtre jour). Le créneau navigable reste l'intersection jour/fenêtre.

            slot_points = [(t, v) for t, v in points if start <= t <= end]
            thresholds_out: list[dict] = []
            for threshold_m in threshold_values:
                slot_window = (
                    _window_for_high(points, threshold_m, high)
                    if high is not None
                    else None
                )
                if slot_window is None and high is None and slot_points:
                    # pas de pleine mer identifiée: prendre la fenêtre du seuil sur le slot
                    slot_wins = windows_above_threshold(slot_points, threshold_m)
                    slot_window = slot_wins[0] if slot_wins else None

                # borner au créneau de référence (ex: fenêtre jour) pour cohérence
                if slot_window is not None:
                    slot_window = _clip_window(slot_window, start, end)

                reached = slot_window is not None
                thresholds_out.append(
                    {
                        "m": threshold_m,
                        "reached": reached,
                        "start": slot_window.start.strftime("%H:%M") if slot_window else None,
                        "end": slot_window.end.strftime("%H:%M") if slot_window else None,
                        "start_iso": slot_window.start.isoformat() if slot_window else None,
                        "end_iso": slot_window.end.isoformat() if slot_window else None,
                    }
                )

            # durée minimale de la fenêtre « navigable » (seuil le plus bas, rang 0)
            if min_navigable_minutes is not None:
                nav = thresholds_out[0]
                if not (nav["reached"] and nav["start_iso"] and nav["end_iso"]):
                    continue
                minutes = (
                    datetime.fromisoformat(nav["end_iso"])
                    - datetime.fromisoformat(nav["start_iso"])
                ).total_seconds() / 60
                if minutes < min_navigable_minutes:
                    continue

            # date/label ancrés sur la pleine mer (sinon début du créneau)
            anchor = high or start
            day = anchor.astimezone(tz).date()
            results.append(
                {
                    "date": day.isoformat(),
                    "label": _format_day_label(day, locale_name, language),
                    "high": high.strftime("%H:%M") if high else None,
                    "high_iso": high.isoformat() if high else None,
                    "thresholds": thresholds_out,
                }
            )

    # dédoublonner (défensif)
    seen: set[tuple[str, str]] = set()
    uniq: list[dict] = []
    for r in results:
        key = (r["date"], r["high_iso"] or f"{r['thresholds'][0]['start_iso']}")
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)
    uniq.sort(key=lambda r: (r["date"], r["high_iso"] or ""))
    return uniq
