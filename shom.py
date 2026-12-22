"""Client minimal pour l'API publique de maree.shom.fr.

L'API est celle utilisée par le site (non documentée). On reproduit le flux:
  1) GET  /session/challenge  -> {salt, challenge, difficulty}
  2) résoudre un PoW SHA-256: hash(salt + nonce) commence par difficulty zéros hex
  3) POST /session/token      -> {token, expiresIn}
  4) GET  /spm/wl|hlt avec l'en-tête X-Maree-Token

Pas de navigateur, pas de dépendance externe (urllib + hashlib).
"""
from __future__ import annotations

import hashlib
import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

DEFAULT_BASE_URL = "https://maree.shom.fr/api/hdm"
USER_AGENT = "maree-cli/2.0 (+https://github.com/local)"


class ShomError(RuntimeError):
    pass


@dataclass
class Session:
    token: str
    expires_at: float


class ShomClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session: Session | None = None

    # --- HTTP -------------------------------------------------------------
    def _request(self, method: str, path: str, *, params: dict | None = None,
                 payload: dict | None = None, token: str | None = None) -> Any:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Referer": "https://maree.shom.fr/",
            "Origin": "https://maree.shom.fr",
        }
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["X-Maree-Token"] = token
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:  # type: ignore[attr-defined]
            body = ""
            try:
                body = exc.read().decode(errors="replace")[:300]
            except Exception:
                pass
            raise ShomError(f"HTTP {exc.code} sur {path}: {body}") from exc
        except urllib.error.URLError as exc:  # type: ignore[attr-defined]
            raise ShomError(f"Erreur réseau sur {path}: {exc.reason}") from exc
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ShomError(f"Réponse JSON invalide sur {path}") from exc

    # --- PoW / session ----------------------------------------------------
    @staticmethod
    def solve_pow(salt: str, difficulty: int) -> int:
        """Retourne le nonce tel que sha256(salt + nonce) commence par N zéros hex."""
        if difficulty < 0 or difficulty > 10:
            raise ShomError(f"Difficulté PoW inattendue: {difficulty}")
        target = "0" * difficulty
        nonce = 0
        while True:
            nonce += 1
            digest = hashlib.sha256(f"{salt}{nonce}".encode()).hexdigest()
            if digest.startswith(target):
                return nonce

    def _ensure_token(self) -> str:
        import time
        now = time.time()
        if self._session and self._session.expires_at - 30 > now:
            return self._session.token
        ch = self._request("GET", "/session/challenge")
        for key in ("salt", "challenge", "difficulty"):
            if key not in ch:
                raise ShomError(f"Challenge invalide (clé manquante: {key})")
        nonce = self.solve_pow(str(ch["salt"]), int(ch["difficulty"]))
        tok = self._request("POST", "/session/token", payload={
            "challenge": ch["challenge"],
            "nonce": nonce,
        })
        if "token" not in tok:
            raise ShomError("Réponse de session sans jeton")
        expires_in = int(tok.get("expiresIn", 1800))
        self._session = Session(token=tok["token"], expires_at=now + expires_in)
        return self._session.token

    # --- API métier -------------------------------------------------------
    def water_levels(self, harbor: str, day: date, utc_offset: int,
                     duration: int = 1, nb_water_levels: int = 1440) -> list[tuple[str, float]]:
        """Retourne la liste [(\"HH:MM:SS\", hauteur_m), ...] pour un port/jour."""
        token = self._ensure_token()
        data = self._request("GET", "/spm/wl", params={
            "harborName": harbor,
            "duration": str(duration),
            "date": day.isoformat(),
            "utc": str(utc_offset),
            "nbWaterLevels": str(nb_water_levels),
        }, token=token)
        if not isinstance(data, dict) or not data:
            raise ShomError(f"Réponse wl inattendue: {str(data)[:200]}")
        # La réponse est { "YYYY-MM-DD": [["HH:MM:SS", hauteur], ...], ... }
        day_key = day.isoformat()
        points = data.get(day_key)
        if points is None:
            # prendre la première clé disponible
            points = next(iter(data.values()))
        result: list[tuple[str, float]] = []
        for item in points:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            result.append((str(item[0]), float(item[1])))
        if not result:
            raise ShomError(f"Aucune hauteur d'eau pour {harbor} le {day_key}")
        return result

    def water_levels_5min(self, harbor: str, start: date, utc_offset: int,
                          days: int) -> dict[str, list[tuple[str, float]]]:
        """Hauteurs toutes les 5 minutes pour `days` jours (un seul appel)."""
        token = self._ensure_token()
        # 288 points / jour (toutes les 5 min). L'API applique nbWaterLevels par jour.
        nb_per_day = 288
        data = self._request("GET", "/spm/wl", params={
            "harborName": harbor,
            "duration": str(max(1, days)),
            "date": start.isoformat(),
            "utc": str(utc_offset),
            "nbWaterLevels": str(nb_per_day),
        }, token=token)
        return self._normalize_wl(data)

    @staticmethod
    def _normalize_wl(data: Any) -> dict[str, list[tuple[str, float]]]:
        if not isinstance(data, dict) or not data:
            raise ShomError(f"Réponse wl inattendue: {str(data)[:200]}")
        out: dict[str, list[tuple[str, float]]] = {}
        for day_key, points in data.items():
            rows: list[tuple[str, float]] = []
            if isinstance(points, list):
                for item in points:
                    if isinstance(item, (list, tuple)) and len(item) >= 2:
                        rows.append((str(item[0]), float(item[1])))
            if rows:
                out[str(day_key)] = rows
        if not out:
            raise ShomError("Aucune donnée de hauteur d'eau dans la réponse")
        return out

    @staticmethod
    def _normalize_hlt(data: Any) -> dict[str, list[dict[str, Any]]]:
        if not isinstance(data, dict) or not data:
            raise ShomError(f"Réponse hlt inattendue: {str(data)[:200]}")
        out: dict[str, list[dict[str, Any]]] = {}
        for day_key, items in data.items():
            rows: list[dict[str, Any]] = []
            if isinstance(items, list):
                for it in items:
                    if not isinstance(it, (list, tuple)) or len(it) < 3:
                        continue
                    kind = str(it[0])
                    t = str(it[1])
                    h_raw = it[2]
                    c_raw = it[3] if len(it) > 3 else None
                    try:
                        height = float(h_raw)
                    except Exception:
                        height = None
                    coef = None
                    try:
                        if c_raw not in (None, "---", "", "—"):
                            coef = int(c_raw)
                    except Exception:
                        coef = None
                    rows.append({"type": kind, "time": t, "height_m": height, "coef": coef})
            if rows:
                out[str(day_key)] = rows
        return out

    def high_low_tides(self, harbor: str, start: date, utc_offset: int,
                       days: int) -> dict[str, list[dict[str, Any]]]:
        """Retourne les pleines/basses mers (HLT) par jour.

        Chaque entrée: {"type": "tide.high"|"tide.low", "time": "HH:MM",
        "height_m": float|None, "coef": int|None}

        L'API HLT rejette `duration=1` (HTTP 403) et limite la période demandée :
        on interroge donc des tranches de 2 à 8 jours puis on ne conserve que la
        plage demandée. Les heures officielles SHOM sont ainsi récupérées même
        pour une génération d'un seul jour.
        """
        token = self._ensure_token()
        days = max(1, days)
        end_requested = start + timedelta(days=days - 1)
        by_day: dict[str, list[dict[str, Any]]] = {}
        offset = 0
        while offset < days:
            remaining = days - offset
            chunk = min(7, remaining)
            # jamais de tranche d'un seul jour (rejetée par le WAF SHOM)
            if remaining == 1:
                chunk = 2
            elif remaining - chunk == 1:
                chunk += 1
            chunk_start = start + timedelta(days=offset)
            data = self._request("GET", "/spm/hlt", params={
                "harborName": harbor,
                "duration": str(chunk),
                "date": chunk_start.isoformat(),
                "utc": str(utc_offset),
                "correlation": "1",
            }, token=token)
            by_day.update(self._normalize_hlt(data))
            offset += chunk
        return {
            day_key: by_day[day_key]
            for day_key in sorted(by_day)
            if start.isoformat() <= day_key <= end_requested.isoformat()
        }
