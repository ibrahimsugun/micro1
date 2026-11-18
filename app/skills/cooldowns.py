"""Skill cooldown ve cast süreleri — tek kaynak: app/skills/data/*.csv

CSV dosyaları (sınıf başına bir tane, UTF-8):
    warrior.csv, rogue.csv, mage.csv, priest.csv
Sütunlar: Sınıf, Ağaç, Skill Adı, Tür, Lv/Pts, MP, Cooldown (s), Cast (s),
          Süre (s), Süre Kesin, Açıklama

Süre (s): buff/debuff etkisinin aktif kaldığı süre (boş = anlık etki).
Süre Kesin: "evet" (oyun metni/kaynakta geçiyor) ya da "tahmini" (doğrulanmadı).
Kaynak: Knight Online Skill DB Tablo.html içindeki DUR listesi.

Değer güncellemek için CSV'yi düzenlemek yeterli; kod değişmez. Dosyalar
ilk kullanımda bir kez okunur ve bellekte tutulur.

Aynı isim farklı sınıflarda farklı değer taşıyabilir (örn. Thrust: warrior
0.5 sn, rogue 10.2 sn), bu yüzden arama job ile yapılır.
"""

import csv
import os
import sys
import threading

CLASSES = ("warrior", "rogue", "mage", "priest")

# Programdaki job -> CSV sınıfı. "ortak" gibi sınıfsız job'lar tüm sınıflarda aranır.
JOB_CLASS = {
    "warrior": "warrior",
    "asas": "rogue",
    "okcu": "rogue",
    "mage": "mage",
    "priest": "priest",
}

_COL_NAME = "Skill Adı"
_COL_CD = "Cooldown (s)"
_COL_CAST = "Cast (s)"
_COL_DUR = "Süre (s)"
_COL_DUR_EXACT = "Süre Kesin"

_lock = threading.Lock()
_table = None   # {sınıf: {isim_küçük: {"cd_ms", "cast_ms", "name", "tree", "type"}}}


def _data_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)   # PyInstaller paketinde
    if base:
        return os.path.join(base, "app", "skills", "data")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _to_ms(value) -> int:
    try:
        return max(0, int(round(float(str(value).strip().replace(",", ".")) * 1000)))
    except (TypeError, ValueError):
        return 0   # boş / "—" → bekleme yok


def _load():
    table = {}
    folder = _data_dir()
    for cls in CLASSES:
        rows = {}
        path = os.path.join(folder, f"{cls}.csv")
        try:
            with open(path, encoding="utf-8-sig", newline="") as fh:
                for r in csv.DictReader(fh):
                    name = (r.get(_COL_NAME) or "").strip()
                    if not name:
                        continue
                    info = {
                        "name": name,
                        "tree": (r.get("Ağaç") or "").strip(),
                        "type": (r.get("Tür") or "").strip(),
                        "cd_ms": _to_ms(r.get(_COL_CD)),
                        "cast_ms": _to_ms(r.get(_COL_CAST)),
                        "dur_ms": _to_ms(r.get(_COL_DUR)),
                        "dur_exact": (r.get(_COL_DUR_EXACT) or "").strip().lower() == "evet",
                    }
                    key = name.lower()
                    prev = rows.get(key)
                    if prev is not None:
                        # Aynı sınıfta iki kez geçerse güvenli taraf: büyük süreler.
                        info["cd_ms"] = max(info["cd_ms"], prev["cd_ms"])
                        info["cast_ms"] = max(info["cast_ms"], prev["cast_ms"])
                        info["dur_ms"] = max(info["dur_ms"], prev["dur_ms"])
                    rows[key] = info
        except OSError:
            pass   # dosya yoksa o sınıf boş kalır; get_cd 0 döner
        table[cls] = rows
    return table


def _get_table():
    global _table
    if _table is None:
        with _lock:
            if _table is None:
                _table = _load()
    return _table


def reload():
    """CSV'leri yeniden okur (program açıkken dosya değiştiyse)."""
    global _table
    with _lock:
        _table = _load()


def get_skill_info(skill_name: str, job: str = "") -> dict | None:
    """Skill kaydı (cd_ms, cast_ms, name, tree, type) ya da None.

    job verilirse önce o job'un sınıfına bakılır. Sınıfsız job'da isim birden
    fazla sınıfta geçiyorsa en uzun cooldown'lu kayıt döner (güvenli taraf).
    """
    key = (skill_name or "").strip().lower()
    if not key:
        return None
    table = _get_table()
    cls = JOB_CLASS.get(job or "")
    if cls and key in table.get(cls, {}):
        return table[cls][key]
    found = [t[key] for t in table.values() if key in t]
    if not found:
        return None
    return max(found, key=lambda i: (i["cd_ms"], i["cast_ms"]))


def get_cd(skill_name: str, job: str = "") -> int:
    """Cooldown (ms). Bilinmiyorsa 0."""
    info = get_skill_info(skill_name, job)
    return info["cd_ms"] if info else 0


def get_cast(skill_name: str, job: str = "") -> int:
    """Cast süresi (ms). Bilinmiyorsa 0."""
    info = get_skill_info(skill_name, job)
    return info["cast_ms"] if info else 0


def get_duration(skill_name: str, job: str = "") -> int:
    """Etki süresi (ms). Anlık etki ya da bilinmiyorsa 0."""
    info = get_skill_info(skill_name, job)
    return info.get("dur_ms", 0) if info else 0
