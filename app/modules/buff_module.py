"""Priest sekmesi: buff satırları, KENDİ ana tiki.

Her satırın süresi skill tablosundan gelir (etki süresi + pay, bkz.
buff_row_widget.buff_timing).

"Partiye bas" KAPALI satır: yalnız tuşa basılır; sayaç basış + cast + süre.

"Partiye bas" AÇIK satır TUR halinde çalışır:
  1. Sayaç dolunca tur başlar; partideki üye sayısı o an belirlenir.
  2. Her üyeye SIRAYLA 1 kez denenir: üyenin satırına tıklanır, tuşa basılır.
  3. Her denemeden önce bir öncekinin cast süresi + BUFF_GAP_S beklenir.
  4. Herkese 1 kez denenince satırın sayacı (süre, ör. 602 sn) son basışın
     cast bitişinden başlar.
  Ölü ya da satırı boşalmış üye atlanır (bekleme yapılmaz). Odak yokluğu gibi
  bir sebeple basılamazsa aynı üye kısa süre sonra yeniden denenir; tur
  boşa harcanıp 10 dakika buffsız kalınmaz.

Hiçbir yerde uyuma/bekleme yoktur: tick yalnız zamanı gelmiş TEK basışı yapar
ve döner. Bütün buff basışları ortak bir aralık kapısından geçer (cast + 2 sn);
satırlar birbirinin araya girmesiyle cast'i kesmez. Hedef seçimi + tuş, heal
modülüyle ortak kilit altında yapılır (input.target_lock).
"""

import time

from PyQt5.QtCore import pyqtSignal

from ..constants import DEFAULT_LOOP_MS, MODULE_BUFF, NO_PAGE, PRIEST_CAST_MS
from ..core.module_base import ModuleBase

BUFF_ROW_COUNT = 4
BUFF_GAP_S = 2.0           # her basıştan sonra: cast + bu kadar beklenir
RETRY_S = 1.0              # basılamadıysa (odak yok, tıklanamadı) yeniden deneme
MAX_RETRY = 3              # aynı üyeye en fazla bu kadar deneme; sonra atlanır
PARTY_CHECK_S = 30.0       # 'Partiye bas'lı satır varken parti bu aralıkla kontrol edilir


def default_rows():
    return [
        {"enabled": False, "key": "", "fpage": NO_PAGE, "duration": 600,
         "cast": PRIEST_CAST_MS / 1000.0, "party": False}
        for _ in range(BUFF_ROW_COUNT)
    ]


class BuffModule(ModuleBase):
    module_id = MODULE_BUFF
    # Parti kontrolünde partide KİMSE yok (parti bozuldu): bot pasife alınır.
    partyEmpty = pyqtSignal()

    def __init__(self, ctx, party_tracker=None, parent=None):
        super().__init__(ctx, DEFAULT_LOOP_MS["buff"], parent)
        self.party = party_tracker
        self._rows = default_rows()
        self._reset_timers()
        self._next_party_check = 0.0   # 0 = aktifleşince ilk turda kontrol

    def _reset_timers(self):
        self._due = [0.0] * BUFF_ROW_COUNT       # satırın sayacı (tur / basış zamanı)
        self._queue = [None] * BUFF_ROW_COUNT    # partide süren tur: kalan üye sıraları
        self._last_end = [0.0] * BUFF_ROW_COUNT  # turdaki son basışın cast bitişi
        self._next_press_at = 0.0                # ortak aralık kapısı (cast + 2 sn)
        self._retries = [0] * BUFF_ROW_COUNT     # turdaki mevcut üyeye kaç kez basılamadı

    # ------------------------------------------------------------------ ayarlar
    def set_rows(self, rows):
        merged = default_rows()
        for i, row in enumerate(rows or []):
            if i >= BUFF_ROW_COUNT:
                break
            merged[i].update(row or {})
        for i in range(BUFF_ROW_COUNT):
            if not merged[i].get("party"):
                self._queue[i] = None             # tik kapatıldı: süren tur biter
        self._rows = merged

    def rows(self):
        return [dict(r) for r in self._rows]

    def required_now(self):
        return []

    def remaining_seconds(self):
        """UI için: her satırın kalan süresi (kapalı satırda None, turda 0)."""
        now = time.monotonic()
        out = []
        for i, row in enumerate(self._rows):
            if not row.get("enabled"):
                out.append(None)
            elif self._queue[i] is not None:
                out.append(0.0)
            else:
                out.append(max(0.0, self._due[i] - now))
        return out

    # ------------------------------------------------------------------ döngü
    def set_enabled(self, value: bool):
        # Sayaçlar YALNIZ kullanıcı modülü kapalıdan açığa aldığında sıfırlanır
        # (açılınca bütün buff'lar hemen basılsın). Oyun penceresinden çıkıp
        # dönmek, master'ın beklemeye geçmesi vb. sayacı SIFIRLAMAZ: buff oyunda
        # sürmeye devam ediyor; süren tur da kaldığı yerden devam eder.
        if bool(value) and not self._enabled:
            self._reset_timers()
        super().set_enabled(value)

    def on_activate(self):
        # Buff sayaçları korunur; yalnız parti kontrolü her aktifleşmede yapılır.
        self._next_party_check = 0.0

    def _check_party(self, now):
        """'Partiye bas'lı satır varsa: aktifleşince ve 30 sn'de bir partide
        kimse kalmadı mı diye bakılır (Solo seçiliyse bakılmaz)."""
        if self.party is None or now < self._next_party_check:
            return
        if not any(r.get("enabled") and r.get("party") for r in self._rows):
            return
        self._next_party_check = now + PARTY_CHECK_S
        try:
            if self.party.manual_count() == 0:
                return
            if self.party.scan_members(fresh=False) == 0:
                self.partyEmpty.emit()
        except Exception:
            pass

    def tick(self):
        now = time.monotonic()
        self._check_party(now)
        if now < self._next_press_at or self.ctx.state.casting():
            return                    # önceki cast + 2 sn dolmadı / başka cast sürüyor
        for i, row in enumerate(self._rows):
            if not row.get("enabled"):
                continue
            key = (row.get("key") or "").upper()
            if not key:
                continue
            if row.get("party") and self.party is not None:
                if self._party_step(i, row, key, now):
                    return            # bir tikte tek basış
            elif now >= self._due[i]:
                self._self_press(i, row, key)
                return

    # ------------------------------------------------------------------ parçalar
    def _times(self, row):
        cast = max(0.0, float(row.get("cast", PRIEST_CAST_MS / 1000.0)))
        period = max(1.0, float(row.get("duration", 600)))
        return cast, period

    def _self_press(self, i, row, key):
        cast, period = self._times(row)
        if self.ctx.input.press_with_page(row.get("fpage", NO_PAGE), key):
            pressed_at = time.monotonic()
            if cast > 0:
                self.ctx.state.begin_cast(cast)
            self._due[i] = pressed_at + cast + period
            self._next_press_at = pressed_at + cast + BUFF_GAP_S
        else:
            self._due[i] = time.monotonic() + RETRY_S

    def _party_step(self, i, row, key, now):
        """Turun bir adımı. True = bu tikte bir basış yapıldı/denendi."""
        if self._queue[i] is None:
            if now < self._due[i]:
                return False
            try:
                self.party.update()
                count = len(self.party.members())
            except Exception:
                count = 0
            if count <= 0:
                self._due[i] = now + RETRY_S     # parti okunamadı: kısa süre sonra
                return False
            self._queue[i] = list(range(count))
            self._last_end[i] = 0.0

        cast, period = self._times(row)
        queue = self._queue[i]
        while queue:
            index = queue[0]
            result = self._cast_on_member(row, key, index, cast)
            if result == "skip":
                queue.pop(0)                    # ölü / satır boş: beklemeden sıradaki
                continue
            if result == "retry":
                self._retries[i] += 1
                if self._retries[i] < MAX_RETRY:
                    self._next_press_at = time.monotonic() + RETRY_S
                    return True
                result = "gave_up"              # olmuyor: üyeyi atla, tur sürsün
            self._retries[i] = 0
            queue.pop(0)                        # denendi
            if result == "gave_up":
                if not queue:
                    self._finish_round(i, period)
                self._next_press_at = time.monotonic() + RETRY_S
                return True
            end = time.monotonic() + cast
            self._last_end[i] = end
            self._next_press_at = end + BUFF_GAP_S
            if not queue:
                self._finish_round(i, period)
            return True
        self._finish_round(i, period)
        return False

    def _finish_round(self, i, period):
        """Herkese 1 kez denendi: satırın sayacı son cast bitişinden başlar."""
        start = self._last_end[i] or time.monotonic()
        self._due[i] = start + period
        self._queue[i] = None

    def _member(self, index):
        for m in self.party.members():
            if m.get("index") == index:
                return m
        return None

    def _cast_on_member(self, row, key, index, cast):
        """'ok' | 'skip' (ölü / yok) | 'retry' (basılamadı)."""
        from ..core.party_tracker import PARTY_DEAD_PERCENT
        member = self._member(index)
        if member is None or not member.get("present"):
            return "skip"
        if member.get("percent", 0.0) < PARTY_DEAD_PERCENT:
            return "skip"                       # ölüye buff tutmaz
        lock = getattr(self.ctx.input, "target_lock", None)
        if lock is not None:
            lock.acquire()
        try:
            if not self.party.row_present_now(index):
                self.party.mark_absent(index)   # üye çıkmış: tıklayıp yürüme
                return "skip"
            x, y = member["center"]
            if not self.ctx.input.click(x, y):
                return "retry"
            if not self.ctx.input.press_with_page(row.get("fpage", NO_PAGE), key):
                return "retry"
            if cast > 0:
                self.ctx.state.begin_cast(cast)  # atak ve heal'in cast kapısı
            return "ok"
        finally:
            if lock is not None:
                lock.release()
