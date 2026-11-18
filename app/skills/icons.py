"""Skill ikon yükleyici.

İkon arama sırası (her adımda hem skillicon_LL_TTTT hem de canonical isim denenir):
  1. KO_Skill_Icons/all/
  2. KO_Skill_Icons/{folder}/
  3. assets/skills/{folder}/

skill_id = "skillicon_LL_TTTT" formatı (definitions.py ile uyumlu).
Bulunamazsa None döner; UI placeholder gösterir.
"""

import json
import os

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap

_CACHE: dict[str, QPixmap | None] = {}

_PROJECT_ROOT = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..")
)
_KO_ICONS_DIR = os.path.join(_PROJECT_ROOT, "KO_Skill_Icons")
_ASSETS_DIR = os.path.join(_PROJECT_ROOT, "assets", "skills")

_ICON_SIZE = 32   # piksel

# canonical isim haritası (stem -> canonical)
_NAME_MAP: dict[str, str] = {}
_name_map_loaded = False


def _load_name_map():
    global _NAME_MAP, _name_map_loaded
    if _name_map_loaded:
        return
    _name_map_loaded = True
    path = os.path.join(_KO_ICONS_DIR, "skill_name_map.json")
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for stem, entry in data.items():
            _NAME_MAP[stem] = entry.get("canonical", "")
    except Exception:
        pass


def _resolve(folder: str, skill_id: str) -> str | None:
    """Skill ikon dosya yolunu bul; yoksa None."""
    _load_name_map()
    canonical = _NAME_MAP.get(skill_id, "")
    names = [skill_id + ".png"]
    if canonical:
        names.append(canonical + ".png")
    dirs = [
        (os.path.join(_KO_ICONS_DIR, "all"), names),
        (os.path.join(_KO_ICONS_DIR, folder), names),
        (os.path.join(_ASSETS_DIR, folder), names),
    ]
    for dirpath, fnames in dirs:
        for fname in fnames:
            path = os.path.join(dirpath, fname)
            if os.path.isfile(path):
                return path
    return None


def load_icon(folder: str, skill_id: str, size: int = _ICON_SIZE) -> QPixmap | None:
    """Job klasörü ve skill_id'ye göre QPixmap döner; bulunamazsa None."""
    cache_key = f"{folder}/{skill_id}@{size}"
    if cache_key in _CACHE:
        return _CACHE[cache_key]

    path = _resolve(folder, skill_id)
    if path is None:
        _CACHE[cache_key] = None
        return None

    pix = QPixmap(path)
    if pix.isNull():
        _CACHE[cache_key] = None
        return None

    pix = pix.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    _CACHE[cache_key] = pix
    return pix


def set_ko_icons_dir(path: str):
    """Çalışma zamanında KO_Skill_Icons klasörünü değiştir (testler için)."""
    global _KO_ICONS_DIR, _name_map_loaded
    _KO_ICONS_DIR = path
    _name_map_loaded = False
    _NAME_MAP.clear()
    _CACHE.clear()


def set_assets_dir(path: str):
    """Çalışma zamanında proje assets klasörünü değiştir (testler için)."""
    global _ASSETS_DIR
    _ASSETS_DIR = path
    _CACHE.clear()
