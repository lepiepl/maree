"""Rendu des créneaux en JSONC, JSON ou HTML."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from i18n import build_messages, normalize_language


def _messages(meta: dict[str, Any] | None) -> dict[str, str]:
    meta = meta or {}
    return build_messages(meta.get("language"), meta.get("message_overrides"))


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _parse_iso(dt: str | None):
    from datetime import datetime

    if not dt:
        return None
    return datetime.fromisoformat(dt)


def _fmt_hm(dt) -> str:
    return dt.strftime("%H:%M") if dt else "—"


def _quality(rank: int, total: int) -> str:
    # rank 0 = seuil le plus bas (plus large)
    if total <= 1:
        return "navigable"
    if rank == 0:
        return "navigable"
    if rank == total - 1:
        return "optimal"
    return "confort"


def _level_class(rank: int, total: int) -> str:
    # map to 3 visual levels; higher threshold => higher level number
    if total <= 1:
        return "level-1"
    if rank == 0:
        return "level-1"
    if rank == total - 1:
        return "level-3"
    return "level-2"


def _build_timeline_window(w: dict, messages: dict[str, str] | None = None) -> dict:
    messages = messages or build_messages()
    thresholds = list(w.get("thresholds", []))
    reached = [
        t for t in thresholds if t.get("reached") and t.get("start_iso") and t.get("end_iso")
    ]
    # fallback: use high tide time if no reached threshold
    high = _parse_iso(w.get("high_iso"))
    if reached:
        starts = [_parse_iso(t["start_iso"]) for t in reached]
        ends = [_parse_iso(t["end_iso"]) for t in reached]
        range_start = min(starts)
        range_end = max(ends)
    elif high is not None:
        from datetime import timedelta

        range_start = high - timedelta(hours=2)
        range_end = high + timedelta(hours=2)
    else:
        range_start = range_end = None

    # no extra padding: keep the timeline tight to actual windows

    total_seconds = (range_end - range_start).total_seconds() if range_start and range_end else 0

    def pct(dt) -> float:
        if not dt or not total_seconds:
            return 0.0
        value = (dt - range_start).total_seconds() / total_seconds * 100
        return max(0.0, min(100.0, value))

    thresholds_view = []
    total = len(thresholds)
    for idx, t in enumerate(thresholds):
        start = _parse_iso(t.get("start_iso"))
        end = _parse_iso(t.get("end_iso"))
        start_s = _fmt_hm(start) if t.get("reached") else None
        end_s = _fmt_hm(end) if t.get("reached") else None
        quality = _quality(idx, total)
        quality_label = messages.get(quality, quality)
        if t.get("reached"):
            label = f"{t.get('m')}m {quality_label} {start_s}–{end_s}"
        else:
            label = f"{t.get('m')}m {messages.get('not_reached', 'non atteint')}"
        # Position de la HM dans cette barre (bornée): 0 % = HM avant la barre
        # (toute la barre est descendante), 100 % = HM après (toute montante).
        hm_pct_in_bar: float | None = None
        rising = False
        falling = False
        if t.get("reached") and start and end and end > start and high is not None:
            ratio = (high - start).total_seconds() / (end - start).total_seconds() * 100
            hm_pct_in_bar = max(0.0, min(100.0, ratio))
            rising = high > start
            falling = high < end

        item = {
            "m": t.get("m"),
            "reached": bool(t.get("reached")),
            "start": start_s,
            "end": end_s,
            "label": label,
            "quality": quality,
            "quality_label": quality_label,
            "level_class": _level_class(idx, total),
            "left_pct": pct(start),
            "width_pct": max(0.0, pct(end) - pct(start)),
            "hm_pct_in_bar": hm_pct_in_bar,
            "rising": rising,
            "falling": falling,
        }
        thresholds_view.append(item)

    high_pct = pct(high)
    # Quand la HM est après le créneau (ou tout près du bord droit), l'étiquette
    # doit se placer à gauche de la ligne rouge pour rester dans la piste.
    high_after = high is not None and range_end is not None and high > range_end
    hm_side = "left" if (high_after or high_pct > 85.0) else "right"
    return {
        "date": w.get("date"),
        "label": w.get("label"),
        "high": _fmt_hm(high),
        "high_iso": w.get("high_iso"),
        "range_start": _fmt_hm(range_start),
        "range_end": _fmt_hm(range_end),
        "high_pct": high_pct,
        "hm_side": hm_side,
        "thresholds": thresholds_view,
    }


def _group_by_label(
    windows: list[dict], messages: dict[str, str] | None = None
) -> list[dict]:
    days: list[dict] = []
    index: dict[str, dict] = {}
    for w in windows:
        label = w.get("label") or w.get("date") or ""
        day = index.get(label)
        if day is None:
            day = {"label": label, "date": w.get("date"), "slots": []}
            index[label] = day
            days.append(day)
        day["slots"].append(_build_timeline_window(w, messages))
    return days


def _thresholds_payload(w: dict) -> list[dict]:
    out = []
    for t in w.get("thresholds", []):
        out.append(
            {
                "m": t.get("m"),
                "reached": bool(t.get("reached")),
                "start": t.get("start_iso"),
                "end": t.get("end_iso"),
            }
        )
    return out


def render_json(windows: list[dict], path: str | Path, *, indent: int = 2) -> Path:
    path = Path(path)
    _ensure_parent(path)
    payload = [
        {
            "date": w["date"],
            "label": w["label"],
            "high": w["high_iso"],
            "thresholds": _thresholds_payload(w),
        }
        for w in windows
    ]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")
    return path


def render_jsonc(windows: list[dict], path: str | Path, *, indent: int = 2,
                 meta: dict[str, Any] | None = None) -> Path:
    path = Path(path)
    _ensure_parent(path)
    lines: list[str] = []
    meta = meta or {}
    t = _messages(meta)
    now = meta.get("generated_at")
    if now:
        lines.append(f"// {t['jsonc_generated']} {now}")
    harbor = meta.get("harbor")
    thresholds = meta.get("thresholds_m")
    tz = meta.get("timezone")
    bits = []
    if harbor:
        bits.append(f"{t['jsonc_port']}: {harbor}")
    if thresholds:
        vals = ", ".join(str(v) for v in thresholds)
        bits.append(f"{t['jsonc_thresholds']}: {vals} m")
    if tz:
        bits.append(f"{t['jsonc_timezone']}: {tz}")
    if bits:
        lines.append("// " + " — ".join(bits))
    lines.append(f"// {t['jsonc_format']}")
    lines.append(f"// {t['jsonc_not_reached']}")
    payload = [
        {
            "date": w["date"],
            "label": w["label"],
            "high": w["high_iso"],
            "thresholds": _thresholds_payload(w),
        }
        for w in windows
    ]
    lines.append(json.dumps(payload, ensure_ascii=False, indent=indent))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def render_html(
    windows: list[dict],
    path: str | Path,
    *,
    template: str | Path,
    copy_css: bool = True,
    meta: dict[str, Any] | None = None,
) -> Path:
    try:
        from jinja2 import Template  # type: ignore
    except Exception as exc:
        raise RuntimeError(
            "Le module 'jinja2' est requis pour la sortie HTML. "
            "Installez-le avec: pip install jinja2"
        ) from exc

    path = Path(path)
    template = Path(template)
    _ensure_parent(path)
    meta = meta or {}
    t = _messages(meta)
    days = _group_by_label(windows, t)
    thresholds = meta.get("thresholds_m") or []
    legend = []
    total = len(thresholds)
    for idx, m in enumerate(sorted(thresholds)):
        quality = _quality(idx, total)
        legend.append(
            {
                "m": m,
                "quality_label": t.get(quality, quality),
                "level_class": _level_class(idx, total),
            }
        )
    tpl = Template(template.read_text(encoding="utf-8"))
    html = tpl.render(
        days=days,
        meta=meta,
        legend=legend,
        t=t,
        lang=normalize_language(meta.get("language")),
    )
    path.write_text(html, encoding="utf-8")

    if copy_css:
        css_src = Path("output/style.css")
        css_dst = path.parent / "style.css"
        if css_src.exists() and css_src.resolve() != css_dst.resolve():
            shutil.copyfile(css_src, css_dst)
    return path


def render_all(
    windows: list[dict], outputs: list[dict], *, meta: dict[str, Any] | None = None
) -> list[Path]:
    written: list[Path] = []
    for out in outputs:
        fmt = (out.get("format") or "").lower().strip()
        file = out.get("file")
        if not fmt or not file:
            raise ValueError(f"Sortie invalide (format/file requis): {out!r}")
        if fmt == "json":
            default_indent = meta.get("indent", 2) if meta else 2
            indent = int(out.get("indent", default_indent))
            written.append(render_json(windows, file, indent=indent))
        elif fmt == "jsonc":
            indent = int(out.get("indent", meta.get("indent", 2) if meta else 2))
            written.append(render_jsonc(windows, file, indent=indent, meta=meta))
        elif fmt == "html":
            template = out.get("template", "templates/table.html")
            copy_css = bool(out.get("copy_css", True))
            written.append(
                render_html(windows, file, template=template, copy_css=copy_css, meta=meta)
            )
        else:
            raise ValueError(f"Format de sortie inconnu: {fmt!r} (attendu: json, jsonc, html)")
    return written
