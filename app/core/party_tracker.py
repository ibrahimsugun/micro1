"""Parti üyelerinin satırlarını türetir ve HP oranlarını okur.

party_bar kaydı TAM 2 üyelik alanı kapsar; satır yüksekliği bu kayıttan
türetilir ve en fazla 8 üyeye kadar aşağı doğru uzatılır.

Üye SAYISI tercihen elle verilir (set_manual_count). Otomatik sayım bu işin en
zor görüntü problemi — boş satırın arkası oyun dünyasıdır — ve sayıyı kullanıcı
zaten biliyor; elle verilince sayım maliyeti de hata riski de sıfırlanır.
Solo seçilirse parti hiç okunmaz.

HP yüzdesi, kayıtlı bar geometrisi varsa RENKTEN BAĞIMSIZ okunur: yalnız
üyenin HP bandındaki boş sütunlar sayılır, MP barına hiç girilmez.
"""

import threading
import time

from ..constants import (
    CALIB_PARTY,
    MAX_PARTY_MEMBERS,
    PARTY_RESCAN_MS,
)
from . import vision

PARTY_DEAD_PERCENT = 1.0    # bunun altı ölü sayılır, heal atılmaz
# Ölü görünen satırlar ve son üyenin bir altı (yeni üye girdi mi) her karede
# değil, bu aralıkla okunur: ölü üyeye zaten heal atılmıyor, yeni üye de en
# geç bu kadar gecikmeyle fark edilir. Diriltilen üye de en geç bu sürede.
PARTY_SLOW_ROW_S = 1.0


class PartyTracker:
    """Thread güvenli; hem heal modülü hem de UI okuyucusu çağırabilir."""

    def __init__(self, scanner, calibration):
        self._scanner = scanner
        self._calib = calibration
        self._lock = threading.Lock()
        self._members = []
        self._count = 0
        self._last_stamp = None
        self._last_scan = 0.0
        self._force_scan = True
        self._manual_count = None      # None = otomatik say, 0 = solo, 1-8 = sabit
        self.count_changed = None      # callable(n): ekrana göre sayı değişince (thread'den)
        self._prev = {}                # satır -> son okuma (ölü satırı yavaş okumak için)
        self._watch_at = 0.0           # son üyenin altı en son ne zaman okundu

    # ------------------------------------------------------------------ arayüz
    def request_rescan(self):
        """'Partiyi Yeniden Tara' butonu (yalnız otomatik sayımda anlamlı)."""
        with self._lock:
            self._force_scan = True
            self._last_stamp = None      # kare önbelleğini geçersiz kıl

    def set_manual_count(self, count):
        """None = otomatik say, 0 = solo (parti hiç okunmaz), 1-8 = sabit sayı."""
        with self._lock:
            self._manual_count = None if count is None else max(0, int(count))
            self._force_scan = True
            self._reset_slow()
            # Kare değişmeden ayar değişti; önbellek geçersiz kılınmazsa eski
            # üye listesi dönerdi (solo seçilince parti kaybolmazdı).
            self._last_stamp = None

    def _reset_slow(self):
        """Sayı değişince satırlar kayabilir: yavaş-okuma işaretleri sıfırlanır
        (ölü sanılan satıra artık canlı başka üye gelmiş olabilir)."""
        self._prev = {}
        self._watch_at = 0.0

    def manual_count(self):
        with self._lock:
            return self._manual_count

    def member_count(self) -> int:
        with self._lock:
            return self._count

    def members(self):
        with self._lock:
            return list(self._members)

    def update(self, force=False):
        """Satırları okur; KARE BAŞINA en fazla bir kez gerçek iş yapar.

        Zaman freni yerine tarayıcı kare damgası kullanılır: kare değişmeden
        yeniden okumak birebir aynı sonucu verir. Heal modülü 10 Hz,
        StatusReader 3.3 Hz çağırıyor; ikisi de aynı kareyi işliyordu.
        """
        now = time.monotonic()
        stamp = self._scanner.stamp()
        with self._lock:
            if not force and stamp == self._last_stamp:
                return list(self._members)
            rescan = self._force_scan or (now - self._last_scan) * 1000.0 >= PARTY_RESCAN_MS
            manual = self._manual_count

        region = self._calib.get(CALIB_PARTY)
        if not region.saved or not region.rect or manual == 0:
            # Solo: hiçbir satır okunmaz, parti maliyeti sıfır.
            with self._lock:
                self._members, self._last_stamp = [], stamp
                if manual == 0:
                    self._count = 0
            return []

        ref = region.ref_color
        ratio_full = region.ratio_full
        geom = region.bar_geom
        if manual is None:
            limit = MAX_PARTY_MEMBERS
        else:
            # Son üyenin BİR ALTI da okunur: partiye biri girerse orada bar
            # belirir ve sayı artar (bkz. _follow_count).
            limit = min(manual + 1, MAX_PARTY_MEMBERS)

        members = []
        for i in range(limit):
            # Satır dikdörtgenini kalibrasyon yöneticisi kesirli yükseklikten
            # türetir; burada tam sayı çarpımı YAPILMAZ (kayma birikmesin).
            row_rect = self._calib.party_member_rect(i)
            if row_rect is None:
                break
            rx, ry, rw, rh = row_rect
            if geom is not None:
                # Tıklama HP barının ortasına: satır ortası MP barı ile ad
                # arasındaki boşluğa denk geliyordu.
                center = (int(round(rx + (geom.x0f + geom.x1f) / 2.0 * rw)),
                          int(round(ry + (geom.y0f + geom.y1f) / 2.0 * rh)))
            else:
                center = (rx + rw // 2, ry + rh // 2)
            if manual is not None:
                if i >= manual:
                    # Son üyenin altı: saniyede bir okunur.
                    if now - self._watch_at < PARTY_SLOW_ROW_S:
                        break
                    self._watch_at = now
                else:
                    prev = self._prev.get(i)
                    if (prev is not None and prev["percent"] < PARTY_DEAD_PERCENT
                            and now - prev["read_at"] < PARTY_SLOW_ROW_S):
                        members.append(prev)    # ölü: son okuma kullanılır
                        continue
            img = self._scanner.region(row_rect)
            if img is None or img.shape[0] < rh - 1 or img.shape[1] < rw - 1:
                members.append({
                    "index": i, "present": False, "percent": 0.0,
                    "center": center, "rect": row_rect, "state": None,
                })
                continue
            if manual is not None and i < manual:
                # Sayı elle verildi: bu satır üye kabul edilir, varlık testi
                # yapılmaz (işlemci). Boş satıra tıklamayı heal modülünün
                # tıklama öncesi kontrolü (row_present_now) önler.
                present = True
            elif geom is not None:
                # Otomatik sayım ya da son üyenin bir altı (yeni üye girdi mi)
                present = vision.band_row_present(img, geom)
            elif manual is not None:
                present = False        # eski kayıt (geometri yok): alt satır izlenmez
            else:
                # Geometri yoksa eski yol (kayıtlı kırmızı tonu + karanlık).
                present = vision.party_row_present(img, ref)

            if not present:
                percent, state = 0.0, None
            elif geom is not None:
                percent = vision.bar_percent_by_empty(img, geom)
                state = vision.bar_state(img, geom)
            else:
                percent = vision.bar_percent(img, ref, ratio_full=ratio_full)
                state = None
            member = {
                "index": i,
                "present": present,
                "percent": percent,
                "center": center,
                "rect": row_rect,
                "state": state,
                "read_at": now,
            }
            members.append(member)
            if manual is not None and i < manual:
                self._prev[i] = member

        changed_to = None
        with self._lock:
            if manual is not None:
                changed_to = self._follow_count(members, manual, geom is not None)
                if changed_to is not None:
                    self._manual_count = manual = changed_to
                    self._reset_slow()
                self._count = min(manual, len(members))
            elif rescan:
                count = 0
                for m in members:
                    if not m["present"]:
                        break
                    count += 1
                self._count = count
                self._last_scan = now
                self._force_scan = False
            count = self._count
            # Üye sayısı dışındaki satırlar listelenmez; sayı içindeki boş
            # satır da (present=False) listede kalır ama hiçbir seçimde
            # kullanılmaz -> asla tıklanmaz.
            self._members = members[:count]
            self._last_stamp = stamp
            result = list(self._members)
        if changed_to is not None and self.count_changed is not None:
            try:
                self.count_changed(changed_to)
            except Exception:
                pass
        return result

    def _follow_count(self, members, manual, checked):
        """Elle verilen sayıyı ekrana göre izler (kilit içinde çağrılır).

        Gözlenen sayı = baştan kesintisiz "üye var" satırları; farklıysa sayı
        HEMEN değişir (bekleme yok). 0 gözlemi yok sayılır (parti penceresi
        kapalı / oyun örtülü olabilir; "solo"ya düşüp izlemeyi bırakmasın).
        Dönüş: yeni sayı ya da None.
        """
        if not checked:
            return None
        observed = 0
        for m in members:
            if not m["present"]:
                break
            observed += 1
        if observed == manual or observed == 0:
            return None
        return observed

    def row_present_now(self, index):
        """Tıklamadan hemen önce: bu satırda EN SON karede hâlâ üye var mı?"""
        region = self._calib.get(CALIB_PARTY)
        if not region.saved or region.bar_geom is None:
            return True                # eski kayıt: kontrol edilemez
        row_rect = self._calib.party_member_rect(index)
        img = self._scanner.region(row_rect) if row_rect else None
        if img is None or img.shape[0] < row_rect[3] - 1:
            return False
        return vision.band_row_present(img, region.bar_geom)

    def mark_absent(self, index):
        """Tıklama öncesi kontrol satırı BOŞ buldu: üye partiden çıkmış.

        Oyun listeyi yukarı kaydırdığı için boş satırın altı da boştur; sayı
        hemen o satırın sırasına indirilir. Yoksa boş satır "en düşük can"
        olarak seçilmeye devam eder ve 30 sn'lik taramaya kadar diğer üyelere
        heal gitmezdi. 1. satır boşsa (parti penceresi kapalı / oyun örtülü
        olabilir) sayıya dokunulmaz.
        """
        with self._lock:
            manual = self._manual_count
            if not manual or index <= 0 or index >= manual:
                return
            self._manual_count = index
            self._reset_slow()
            self._count = min(self._count, index)
            self._members = self._members[:index]
            self._last_stamp = None
        if self.count_changed is not None:
            try:
                self.count_changed(index)
            except Exception:
                pass

    def scan_members(self, fresh=True):
        """'Partiyi tara': satırları SIRAYLA kontrol eder, ilk boş satırda durur.

        1. satır üye mi → 2. satır üye mi → ... ilk üye olmayan satırın sırası
        üye sayısıdır (ör. 4. satır boşsa partide 3 kişi var). Canların tam
        dolu olması gerekmez: varlık testi dolu kısmın soldan dolmasına ve
        tek renk olmasına bakar, ölü üyeyi de (tamamen karanlık bar + ad) tanır.
        Dönüş: bulunan üye sayısı ya da kalibrasyon eksikse None.
        """
        region = self._calib.get(CALIB_PARTY)
        if not region.saved or not region.rect or region.bar_geom is None:
            return None
        if fresh:
            self._scanner.wait_for_frame(self._scanner.stamp(), 1.0)   # taze kare
        count = 0
        for i in range(MAX_PARTY_MEMBERS):
            row_rect = self._calib.party_member_rect(i)
            img = self._scanner.region(row_rect) if row_rect else None
            if img is None or img.shape[0] < row_rect[3] - 1 or img.shape[1] < row_rect[2] - 1:
                break                      # satır ekranın dışına taşıyor
            if not vision.band_row_present(img, region.bar_geom):
                break
            count += 1
        return count

    # ------------------------------------------------------------------ seçim
    def lowest_below(self, threshold, exclude=()):
        """Eşik altındaki en düşük HP'li üye (yoksa None). exclude: atlanacak sıralar."""
        # Can ~%0 = ölü üye (bar tamamen karanlık): heal diriltmez, atlanır.
        candidates = [m for m in self.members()
                      if m["present"] and m["index"] not in exclude
                      and PARTY_DEAD_PERCENT <= m["percent"] < threshold]
        if not candidates:
            return None
        return min(candidates, key=lambda m: m["percent"])

    def count_below(self, threshold) -> int:
        return sum(1 for m in self.members()
                   if m["present"] and PARTY_DEAD_PERCENT <= m["percent"] < threshold)
