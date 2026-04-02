"""
cpyvpn_gui/profiles.py
Bağlantı profillerini ~/.config/cpyvpn-gui/profiles.json dosyasına kaydeder.
"""

from __future__ import annotations
import json
from pathlib import Path


_CONFIG_DIR  = Path.home() / ".config" / "cpyvpn-gui"
_PROFILE_FILE = _CONFIG_DIR / "profiles.json"


def _load() -> dict:
    if _PROFILE_FILE.exists():
        try:
            return json.loads(_PROFILE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _dump(data: dict) -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _PROFILE_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


class ProfileStore:
    def __init__(self):
        self._data = _load()

    def list(self) -> list[str]:
        return list(self._data.keys())

    def get(self, name: str) -> dict | None:
        return self._data.get(name)

    def save(self, name: str, cfg: dict) -> None:
        self._data[name] = cfg
        _dump(self._data)

    def delete(self, name: str) -> None:
        self._data.pop(name, None)
        _dump(self._data)
