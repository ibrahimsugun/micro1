"""Atak modülü: skill sırası, timer-bazlı cooldown, R sayacı, RPR ve hedef arama.

Öncelikli cooldown döngüsü:
  - Her skill slot: skill_id + job (ikon/isim/cooldown için), key, fpage
  - Cooldown elle girilmez; skill veritabanından (skills/cooldowns.py) okunur
  - Skill aralığı (delay_ms + rastgele): iki basış arası minimum süre (GCD)
  - GCD dolunca liste yukarıdan aşağı taranır, cooldown'u dönmüş İLK skill basılır.
    Örn. 1-2-3-4: 1,2,3 basılır; 1 döndüyse 4'ten önce yine 1 basılır.
  - Skill basışları SkillRotation thread'lerinde (saldırı + diğer) olay tabanlı döner;
    bu modülün ana döngüsü yalnız hedef okur, R/Z/RPR basar.
  - Bizim kendi tıklama sistemi (interception) korunur.
"""

import random
import time

from ..constants import (
    ATTACK_NATURAL_JITTER,
    ATTACK_RANDOM_MAX_DEFAULT,
    CALIB_RPR,
    CALIB_RPR_REGIONS,
    CALIB_TARGET,
    DEFAULT_LOOP_MS,
    MODULE_ATTACK,
    NO_PAGE,
    R_ATTACK_INTERVAL_MS,
    RPR_REPEAT_MS,
    RPR_STABLE_SECONDS,
    RPR_STABLE_SWING_FRACTION,
    TARGET_PRESENT_RATIO,
    Z_MAX_MS,
    Z_MIN_MS,
)
from ..core import vision
from ..core.module_base import ModuleBase
from .skill_rotation import SkillRotation

SKILL_ROW_COUNT = 4    # varsayılan saldırı satırı; kullanıcı arttırabilir
BUFF_ROW_COUNT = 4     # varsayılan "diğer" satırı; kullanıcı arttırabilir
MAX_ROW_COUNT = 16
OTHER_REPRESS_MARGIN_S = 2.0   # "diğer" skilleri: etki süresi + bu kadar sn sonra yeniden basılır


def _empty_row():
    return {"enabled": False, "skill_id": "", "job": "", "key": "", "fpage": NO_PAGE}


def default_skills():
    return [_empty_row() for _ in range(SKILL_ROW_COUNT)]


def default_buff_skills():
    return [_empty_row() for _ in range(BUFF_ROW_COUNT)]


def _db_times_s(row) -> tuple[float, float, float]:
    """Slotun skillinin (cooldown sn, cast sn, etki süresi sn). Bilinmiyorsa 0."""
    job = row.get("job") or ""
    skill_id = row.get("skill_id") or ""
    if not skill_id:
        return 0.0, 0.0, 0.0
    try:
        from ..skills.cooldowns import get_skill_info
        from ..skills.definitions import skill_name
        name = skill_name(job, skill_id)
        # Ortak fallback: skill bu job'un listesinde değilse "ortak"'ta ara.
        # (Eski profillerden gelen job="asas" ama skill "ortak"'ta olan durumlar.)
        if name == skill_id:
            fallback = skill_name("ortak", skill_id)
            if fallback != skill_id:
                name = fallback
        info = get_skill_info(name, job)
        if not info:
            return 0.0, 0.0, 0.0
        return (info["cd_ms"] / 1000.0, info["cast_ms"] / 1000.0,
                info.get("dur_ms", 0) / 1000.0)
    except Exception:
        return 0.0, 0.0, 0.0


def _db_cooldown_s(row) -> float:
    return _db_times_s(row)[0]


def _normalize_rows(value):
    rows = []
    for row in (value or [])[:MAX_ROW_COUNT]:
        r = _empty_row()
        r.update(row or {})
        r.pop("cooldown_ms", None)   # eski profillerden kalan elle girilmiş değer
        rows.append(r)
    return rows


def _active_rows(rows, use_cast):
    """Basılabilir satırlar, öncelik sırasında: [(row, cd_s, cast_s)].
    Veritabanı araması burada bir kez yapılır; döngü içinde arama yapılmaz.

    use_cast=False (saldırı listesi): cast yok sayılır — örn. okçu skillerinin
    hepsi cast'li ama beklemeye gerek yok.
    use_cast=True ("diğer" listesi): cast'li skill basılınca cast bitene kadar
    atak durur. Yeniden basma aralığı cooldown DEĞİL, etki süresi + güvenlik
    payıdır (buff düşmeden tazelenir). Süresi olmayan (anlık) skillde cooldown
    kullanılır. Cooldown daha uzunsa o zaten beklenmek zorunda: max alınır.
    """
    out = []
    for r in rows:
        if not (r.get("enabled") and r.get("key")):
            continue
        cd, cast, dur = _db_times_s(r)
        if use_cast and dur > 0:
            cd = max(cd, dur + OTHER_REPRESS_MARGIN_S)
        out.append((r, cd, cast if use_cast else 0.0))
    return out


DEFAULT_CONFIG = {
    "skills": None,              # default_skills() ile doldurulur
    "buff_skills": None,         # default_buff_skills() ile doldurulur
    "job": "",                   # seçili job (warrior/mage/...)
    "delay_ms": 800,
    "random_enabled": True,
    "random_max": ATTACK_RANDOM_MAX_DEFAULT,
    "r_enabled": True,
    "rpr_enabled": False,
    "rpr_key": "",
    "rpr_fpage": NO_PAGE,
    "z_enabled": True,
    "no_z_until_dead": False,
    "z_min_ms": Z_MIN_MS,
    "z_max_ms": Z_MAX_MS,
}


class AttackModule(ModuleBase):
    module_id = MODULE_ATTACK

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, DEFAULT_LOOP_MS["attack"], parent)
        config = dict(DEFAULT_CONFIG)
        config["skills"] = default_skills()
        config["buff_skills"] = default_buff_skills()
        self._config = config
        self._next_r_at = 0.0
        self._next_z_at = 0.0
        self._next_rpr_at = 0.0
        self._rpr_track = {}          # kılıç alanı adı -> {since, lo, hi} kararlılık izi
        self._active = False
        self._has_target = False
        press = lambda page, key: self.ctx.input.press_with_page(page, key)
        casting = lambda: self.ctx.state.casting()
        self._attack_rot = SkillRotation(
            "attack", press, self._skill_delay,
            lambda: self._may_press() and self._has_target and not casting(),
        )
        self._buff_rot = SkillRotation(
            "other", press, self._skill_delay,
            lambda: self._may_press() and not casting(),
            cast_fn=lambda sec: self.ctx.state.begin_cast(sec),
        )

    def _may_press(self) -> bool:
        # Hata kilidi modülü _enabled=False yapar ama on_deactivate çağırmaz;
        # bu yüzden ikisi birden kontrol edilir.
        return self._active and self._enabled and self.ctx.state.modules_may_run()

    # ------------------------------------------------------------------ ayarlar
    def set_config(self, config):
        merged = dict(DEFAULT_CONFIG)
        merged["skills"] = default_skills()
        merged["buff_skills"] = default_buff_skills()
        for key, value in (config or {}).items():
            if key in ("skills", "buff_skills"):
                merged[key] = _normalize_rows(value)
            elif key in merged:
                merged[key] = value
        self._config = merged
        self._attack_rot.set_rows(_active_rows(merged["skills"], use_cast=False))
        self._buff_rot.set_rows(_active_rows(merged["buff_skills"], use_cast=True))

    def config(self):
        out = dict(self._config)
        out["skills"] = [dict(r) for r in self._config["skills"]]
        out["buff_skills"] = [dict(r) for r in self._config["buff_skills"]]
        return out

    def required_now(self):
        needed = [CALIB_TARGET]
        if self._config.get("rpr_enabled"):
            # İki kılıç alanından EN AZ BİRİ kayıtlı olmalı (ikisi şart değil).
            if not any(self.ctx.calibration.is_saved(n) for n in CALIB_RPR_REGIONS):
                needed.append(CALIB_RPR)
        return needed

    # ------------------------------------------------------------------ zamanlama
    def _skill_delay(self) -> float:
        cfg = self._config
        base = max(0.0, float(cfg.get("delay_ms", 800)))
        if cfg.get("random_enabled"):
            base += random.uniform(0.0, max(0.0, float(cfg.get("random_max", 0))))
        jitter = 1.0 + random.uniform(-ATTACK_NATURAL_JITTER, ATTACK_NATURAL_JITTER)
        return (base * jitter) / 1000.0

    def _z_delay(self) -> float:
        lo = max(0, int(self._config.get("z_min_ms", Z_MIN_MS)))
        hi = max(lo, int(self._config.get("z_max_ms", Z_MAX_MS)))
        return random.uniform(lo, hi) / 1000.0

    # ------------------------------------------------------------------ döngü
    def on_activate(self):
        # Skill cooldown'ları SIFIRLANMAZ (gerçek oyun süresi); yalnız R/Z/RPR.
        now = time.monotonic()
        self._next_r_at = now
        self._next_z_at = now
        self._next_rpr_at = now
        self._rpr_track = {}          # kararlılık penceresi sıfırdan başlar
        self._active = True
        self._attack_rot.start()
        self._buff_rot.start()
        self._attack_rot.wake()
        self._buff_rot.wake()

    def on_deactivate(self):
        # Thread'ler uyur (kapı kapalı); durdurmaya gerek yok, çok ucuz.
        self._active = False
        self._has_target = False

    def stop(self):
        self._active = False
        self._attack_rot.stop()
        self._buff_rot.stop()
        super().stop()

    def tick(self):
        cfg = self._config
        now = time.monotonic()

        percent = self.ctx.bar_percent(CALIB_TARGET)
        if percent is None:
            percent = 0.0
        has_target = percent > TARGET_PRESENT_RATIO

        if has_target != self._has_target:
            self._has_target = has_target
            if has_target:
                self._attack_rot.wake()   # hedef geldi: skill thread'i hemen uyansın

        self._handle_rpr(cfg, now)

        if self.ctx.state.casting():
            # Cast'li diğer/priest skili sürüyor: R/Z basma, cast'i bozma.
            return

        if has_target:
            self._handle_r(cfg, now)
            if not cfg.get("no_z_until_dead"):
                self._handle_z(now)
            return

        self._handle_z(now)

    # ------------------------------------------------------------------ parçalar
    def _handle_r(self, cfg, now):
        if not cfg.get("r_enabled"):
            return
        if now < self._next_r_at:
            return
        self.ctx.input.press_key("R")
        self._next_r_at = time.monotonic() + (R_ATTACK_INTERVAL_MS / 1000.0)

    def _handle_z(self, now):
        if not self._config.get("z_enabled", True):
            return                      # Atak sekmesinde "Z bas" kapalı
        if now < self._next_z_at:
            return
        self.ctx.input.press_key("Z")
        self._next_z_at = time.monotonic() + self._z_delay()

    def _handle_rpr(self, cfg, now):
        if not cfg.get("rpr_enabled"):
            return
        key = (cfg.get("rpr_key") or "").upper()
        if not key:
            return
        measurements = self.ctx.rpr_measurements()
        if not measurements:
            return
        # Her kılıç alanının kararlılığı HER tikte güncellenir (bekleme süresinde
        # de): aranan koşul son RPR_STABLE_SECONDS boyunca kesintisiz + sabit
        # kırmızı. İki alandan herhangi biri bu koşulu sağlarsa çekiç basılır.
        stable = False
        seen = set()
        for name, ratio, trigger, full in measurements:
            seen.add(name)
            if self._rpr_region_stable(name, ratio, trigger, full, now):
                stable = True
        for gone in [n for n in self._rpr_track if n not in seen]:
            self._rpr_track.pop(gone, None)   # artık okunmayan alanın izini at

        if not stable:
            return
        if now < self._next_rpr_at:            # bastıktan sonraki tekrar beklemesi
            return
        self.ctx.input.press_with_page(cfg.get("rpr_fpage", NO_PAGE), key)
        self._next_rpr_at = time.monotonic() + (RPR_REPEAT_MS / 1000.0)

    def _rpr_region_stable(self, name, ratio, trigger, full, now) -> bool:
        """Bir kılıç alanı son RPR_STABLE_SECONDS boyunca KESİNTİSİZ + SABİT
        kırmızı mı? Kırmızı kaybolur ya da oran çok dalgalanırsa sayaç sıfırlanır.
        """
        if ratio < trigger:                    # kırmızı değil: pencere sıfırlanır
            self._rpr_track.pop(name, None)
            return False
        swing_limit = max(0.01, full * RPR_STABLE_SWING_FRACTION)
        track = self._rpr_track.get(name)
        if track is None:                      # yeni yanmaya başladı: sayacı kur
            self._rpr_track[name] = {"since": now, "lo": ratio, "hi": ratio}
            return False
        lo = min(track["lo"], ratio)
        hi = max(track["hi"], ratio)
        if (hi - lo) > swing_limit:            # renk oturmadı (dalgalanma): baştan
            self._rpr_track[name] = {"since": now, "lo": ratio, "hi": ratio}
            return False
        track["lo"], track["hi"] = lo, hi
        return (now - track["since"]) >= RPR_STABLE_SECONDS
