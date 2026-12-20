"""Rendu des créneaux en JSONC, JSON ou HTML."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _group_by_label(windows: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for w in windows:
        grouped.setdefault(w["label"], []).append(w)
    return grouped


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
    now = meta.get("generated_at")
    if now:
        lines.append(f"// Marées générées le {now}")
    harbor = meta.get("harbor")
    thresholds = meta.get("thresholds_m")
    tz = meta.get("timezone")
    bits = []
    if harbor:
        bits.append(f"Port: {harbor}")
    if thresholds:
        vals = ", ".join(str(v) for v in thresholds)
        bits.append(f"seuils: {vals} m")
    if tz:
        bits.append(f"fuseau: {tz}")
    if bits:
        lines.append("// " + " — ".join(bits))
    lines.append(
        "// Format: créneaux par pleine mer, avec fenêtres par seuil (ISO 8601, heure locale)"
    )
    lines.append(
        "// reached=false signifie que le seuil n'est pas atteint autour de cette pleine mer"
    )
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


def render_html(windows: list[dict], path: str | Path, *, template: str | Path,
                copy_css: bool = True) -> Path:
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
    grouped = _group_by_label(windows)
    tpl = Template(template.read_text(encoding="utf-8"))
    html = tpl.render(data=grouped)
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
            written.append(render_html(windows, file, template=template, copy_css=copy_css))
        else:
            raise ValueError(f"Format de sortie inconnu: {fmt!r} (attendu: json, jsonc, html)")
    return written
