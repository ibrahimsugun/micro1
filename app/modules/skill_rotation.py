"""Öncelikli skill döngüsü — kendi thread'inde, olay tabanlı.

Kural: skill aralığı (GCD) dolunca liste yukarıdan aşağı taranır, cooldown'u
dönmüş İLK skill basılır. Örn. 1-2-3-4: 1,2,3 basılır; 1 döndüyse 4'ten önce
yine 1 basılır.

Neden ayrı thread:
  - Saldırı modülünün ana döngüsü (hedef okuma, R, Z, RPR) F sayfası geçişi
    gibi skill basış beklemelerinden etkilenmez.
  - Döngü sürekli yoklama yapmaz: bir sonraki olayın (GCD bitişi ya da en erken
    cooldown dönüşü) zamanına kadar Event.wait ile uyur. Ayar değişince, hedef
    gelince ya da durdurulunca anında uyandırılır. CPU kullanımı ~0.

Cooldown zamanları skill kimliğine (job|skill|tuş|sayfa) göre tutulur, satır
sırasına göre değil. Böylece satırları yeniden dizmek, ayar değiştirmek ya da
oyun odağının gidip gelmesi cooldown'ları SIFIRLAMAZ.
"""

import threading
import time

from ..constants import NO_PAGE

_IDLE_WAIT_S = 0.10     # kapı kapalıyken (hedef yok vb.) yeniden kontrol aralığı
_RETRY_WAIT_S = 0.10    # basış başarısız olduysa (odak yok vb.) tekrar deneme


def slot_key(row) -> str:
    return "|".join((
        str(row.get("job") or ""),
        str(row.get("skill_id") or ""),
        str(row.get("key") or "").upper(),
        str(row.get("fpage") or NO_PAGE),
    ))


class SkillRotation:
    def __init__(self, name, press_fn, gcd_fn, gate_fn, cast_fn=None):
        """
        press_fn(fpage, key) -> bool : tuşu basar, başarılıysa True
        gcd_fn() -> float            : bir sonraki basışa kadar beklenecek sn
        gate_fn() -> bool            : şu an basılabilir mi (modül aktif, hedef var, cast yok...)
        cast_fn(sn)                  : cast'li skill basılınca çağrılır (None: cast yok sayılır)
        """
        self._on_cast = cast_fn
        self._name = name
        self._press = press_fn
        self._gcd = gcd_fn
        self._gate = gate_fn
        self._lock = threading.Lock()
        self._rows = []                       # [(slot_key, row, cd_s)]
        self._ready_at: dict[str, float] = {}  # slot_key -> monotonic zaman
        self._next_press_at = 0.0
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None

    # ------------------------------------------------------------------ ayar
    def set_rows(self, rows):
        """rows: [(row, cd_s, cast_s)] öncelik sırasında, yalnız basılabilir satırlar."""
        prepared = [(slot_key(r), r, cd, cast) for r, cd, cast in rows]
        with self._lock:
            self._rows = prepared
            live = {p[0] for p in prepared}
            # Listeden çıkan skillerin kaydını at; kalanlarınki korunur.
            self._ready_at = {k: v for k, v in self._ready_at.items() if k in live}
        self._wake.set()

    def wake(self):
        self._wake.set()

    # ------------------------------------------------------------------ yaşam
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name=f"SkillRotation-{self._name}", daemon=True
        )
        self._thread.start()

    def stop(self, timeout=1.0):
        self._stop.set()
        self._wake.set()
        t = self._thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=timeout)
        self._thread = None

    # ------------------------------------------------------------------ çekirdek
    def _pick(self, now):
        """(seçilen satır | None, en erken hazır olma zamanı | None)."""
        with self._lock:
            rows = self._rows
            ready_at = self._ready_at
            earliest = None
            for item in rows:
                t = ready_at.get(item[0], 0.0)
                if now >= t:
                    return item, None
                if earliest is None or t < earliest:
                    earliest = t
            return None, earliest

    def _sleep(self, seconds):
        self._wake.clear()
        if seconds > 0:
            self._wake.wait(seconds)

    def _run(self):
        while not self._stop.is_set():
            if not self._gate():
                self._sleep(_IDLE_WAIT_S)
                continue

            now = time.monotonic()
            if now < self._next_press_at:
                self._sleep(self._next_press_at - now)
                continue

            chosen, earliest = self._pick(now)
            if chosen is None:
                # Hepsi cooldown'da (ya da liste boş): en erken dönene kadar uyu.
                wait = (earliest - now) if earliest is not None else _IDLE_WAIT_S
                self._sleep(min(max(wait, 0.0), 5.0))
                continue

            key, row, cd, cast = chosen
            ok = False
            try:
                ok = bool(self._press(row.get("fpage", NO_PAGE), row["key"].upper()))
            except Exception:
                ok = False
            if not ok:
                # Basılamadı (odak yok, panik...) → cooldown başlatma, kısa bekle.
                self._sleep(_RETRY_WAIT_S)
                continue

            pressed_at = time.monotonic()
            with self._lock:
                self._ready_at[key] = pressed_at + cd
            gap = max(0.0, self._gcd())
            if cast > 0 and self._on_cast is not None:
                self._on_cast(cast)          # ortak kapı: atak ve diğerleri bekler
                gap = max(gap, cast)
            self._next_press_at = pressed_at + gap
