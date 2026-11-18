"""Job başına Saldırı / Diğer modu için skill filtresi."""

import os

_KO_ICONS_DIR = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "KO_Skill_Icons")
)

_ROGUE_DIGER = {
    "cat's eyes", "evade", "light feet", "lupine eyes",
    "magic shield", "safety", "scaled skin", "strength of wolf", "swift",
}

# Her job için mod yapılandırması:
#   "folder"  → KO_Skill_Icons altında bir klasör; içindeki PNG'lerle eşleş
#   "names"   → küçük harfli skill adları kümesi
#   "ids"     → skill_id kümesi (özel durumlar)
MODE_CONFIG: dict[str, dict[str, dict]] = {
    "warrior": {
        "saldiri": {"folder": "warrior/Atk"},
        "diger":   {"folder": "warrior/Buff"},
    },
    "mage": {
        "saldiri": {"names": {
            "fire ball", "fire blade", "fire impact", "fire spear", "fire staff",
            "fire thorn", "flame", "ignition", "igzination", "incineration",
            "manes of fire", "pillar of fire", "specter of fire",
        }},
        "diger": {"folder": "mage/Buff"},
    },
    "priest": {
        "saldiri": {"names": {
            "bloody", "collapse", "hades", "judgment", "helis",
            "malice", "parasite", "massive", "superior parasite",
        }},
        "diger": {
            "names": {"wildness", "insensibility peel", "massiveness", "fresh mind"},
            "ids":   {"skillicon_26_4900"},
        },
    },
    "asas": {
        "saldiri": {"folder": "rogue/Asas"},
        "diger":   {"names": _ROGUE_DIGER},
    },
    "okcu": {
        "saldiri": {"folder": "rogue/Archer"},
        "diger":   {"names": _ROGUE_DIGER},
    },
}

# skillicon_26_4900 → oyunda "Kitap" olarak bilinen skill
_DISPLAY_NAME_OVERRIDES = {
    "skillicon_26_4900": "Kitap",
}


def get_mode_skills(job_id: str, mode: str) -> list[dict] | None:
    """
    Verilen job ve mod için filtrelenmiş skill listesi döner.
    Filtre yoksa (örn. 'ortak') None döner; caller tüm skill'leri gösterir.
    Her eleman: {"id": skill_id, "name": display_name}
    """
    cfg = MODE_CONFIG.get(job_id, {}).get(mode)
    if cfg is None:
        return None

    from .definitions import JOBS, ORTAK_SKILLS

    job_skills = list(JOBS.get(job_id, {}).get("skills", []))
    all_known: list[dict] = job_skills + ORTAK_SKILLS

    # Klasör tabanlı filtrede tüm job skilllerini arar (rogue gibi paylaşımlı ağaçlar için)
    _all_skills: list[dict] = []
    for jd in JOBS.values():
        _all_skills.extend(jd["skills"])
    _all_skills.extend(ORTAK_SKILLS)

    # --- Klasör tabanlı filtre ---
    if "folder" in cfg:
        folder_path = os.path.join(_KO_ICONS_DIR, cfg["folder"])
        try:
            stems = {
                os.path.splitext(f)[0].lower()
                for f in os.listdir(folder_path)
                if f.endswith(".png")
            }
        except Exception:
            stems = set()

        # PNG stem == canonical == skill display adı; tüm skilllerde ara
        name_index: dict[str, dict] = {}
        for s in _all_skills:
            name_index.setdefault(s["name"].lower(), s)

        result, seen = [], set()
        for stem in sorted(stems):
            s = name_index.get(stem)
            if s and s["id"] not in seen:
                result.append(dict(s))
                seen.add(s["id"])
        result.sort(key=lambda x: x["name"])
        return result

    # --- Ad / ID tabanlı filtre (önce job+ortak, bulunamazsa tüm skilller) ---
    name_set = cfg.get("names", set())
    id_set = cfg.get("ids", set())
    result, seen = [], set()
    for s in (all_known + [x for x in _all_skills if x not in all_known]):
        if s["id"] in seen:
            continue
        if s["name"].lower() in name_set or s["id"] in id_set:
            entry = dict(s)
            if s["id"] in _DISPLAY_NAME_OVERRIDES:
                entry["name"] = _DISPLAY_NAME_OVERRIDES[s["id"]]
            result.append(entry)
            seen.add(s["id"])
    return result
