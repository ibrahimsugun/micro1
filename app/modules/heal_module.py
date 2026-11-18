"""Priest sekmesi: tekli heal ve parti heal.

Tekli heal "Partiye bas" tiki KAPALIYKEN yalnız kendi HP'sine bakar ve tıklama
yapmaz; ACIKKEN eşik altındaki en düşük HP'li üyeye TEK tık atip heal tuşuna
basar ve fare tıklanan yerde KALIR.
"""

import time

from PyQt5.QtCore import pyqtSignal

from ..constants import (
    CALIB_HP,
    CALIB_PARTY,
    DEFAULT_LOOP_MS,
    HEAL_MEMBER_COOLDOWN_MS,
    MODULE_HEAL,
    NO_PAGE,
    PRIEST_CAST_MS,
)
from ..core.module_base import ModuleBase

PARTY_AUTO_SCAN_S = 30.0   # 'Partiyi tara' bu aralıkla sessizce kendiliğinden yapılır

# Heal tuttu mu? Cast bitiminden bu kadar sonra üyenin canına bakılır; can en
# az HEAL_GAIN_MIN puan artmadıysa heal tutmamış sayılır (uzak / town / görüş).
HEAL_CHECK_DELAY_S = 1.0
HEAL_GAIN_MIN = 3.0
HEAL_FAILS_TO_PENALTY = 2
# Kademeli ceza: üye bu sürelerle heal seçiminde atlanır. İlk cezadan sonra
# her ceza bitiminde 1 deneme yapılır; o da tutmazsa bir sonraki kademe.
# Heal tutunca kademe sıfırlanır.
HEAL_PENALTY_S = (30.0, 120.0, 600.0, 1800.0)

# Bir heal basıldıktan sonra bir sonraki deneme için minimum bekleme (cast + tampon).
HEAL_RETRY_DELAY_S = PRIEST_CAST_MS / 1000.0 + 0.1
# Heal tuşuna basmadan önce önceki cast animasyonunun bitmesini beklemek için kısa tampon.
PRE_HEAL_DELAY_S = 0.2

DEFAULT_CONFIG = {
    "single": {
        "enabled": False, "threshold": 70, "key": "", "fpage": NO_PAGE,
        "party_click": False,
    },
    "party": {
        "enabled": False, "threshold": 60, "key": "", "fpage": NO_PAGE,
        "trigger_count": 3,
    },
}


class HealModule(ModuleBase):
    module_id = MODULE_HEAL
    # Tamamen ekran okumasiyla calisir: yeni kare gelmeden tekrar donmez.
    # Bekleme sayaclari monotonic tabanli oldugu icin bundan etkilenmez.
    frame_driven = True
    # Ekrana göre bulunan yeni üye sayısı (otomatik tarama / izleme). Arayüz
    # Üye sayısı listesini SESSİZCE günceller; bildirim çıkmaz.
    partyCountDetected = pyqtSignal(int)
    # Parti kontrolünde partide KİMSE yok (parti bozuldu): bot pasife alınır.
    partyEmpty = pyqtSignal()

    def __init__(self, ctx, party_tracker, parent=None):
        super().__init__(ctx, DEFAULT_LOOP_MS["heal"], parent)
        self.party = party_tracker
        self._config = {k: dict(v) for k, v in DEFAULT_CONFIG.items()}
        self._member_last = {}       # uye indeksi -> son heal (monotonic)
        self._next_party_scan = 0.0  # 0 = ilk turda hemen tara (aktifleşince)
        self._next_heal_at = 0.0     # son healden HEAL_RETRY_DELAY_S geçmeden yeni heal yok
        self._pending = {}           # uye -> (heal öncesi %, kontrol zamanı)
        self._fails = {}             # uye -> art arda tutmayan heal sayısı
        self._level = {}             # uye -> ceza kademesi (0 = cezasız)
        self._penalty_until = {}     # uye -> ceza bitişi (monotonic)
        self._penalty_count = None   # cezaların verildiği üye sayısı
        party_tracker.count_changed = self.partyCountDetected.emit

    # ------------------------------------------------------------------ ayarlar
    def set_config(self, config):
        merged = {k: dict(v) for k, v in DEFAULT_CONFIG.items()}
        for section, values in (config or {}).items():
            if section in merged:
                merged[section].update(values or {})
        self._config = merged

    def config(self):
        return {k: dict(v) for k, v in self._config.items()}

    def required_now(self):
        cfg = self._config
        needed = []
        if cfg["single"].get("enabled"):
            if cfg["single"].get("party_click"):
                needed.append(CALIB_PARTY)
            else:
                needed.append(CALIB_HP)
        if cfg["party"].get("enabled"):
            needed.append(CALIB_PARTY)
        return needed

    # ------------------------------------------------------------------ döngü
    def on_activate(self):
        self._member_last.clear()
        self._pending.clear()        # cezalar KORUNUR (uyuyan oyuncu yine atlanır)
        self._next_party_scan = 0.0  # her aktifleşmede parti sayısı kontrol edilir
        self._next_heal_at = 0.0

    def tick(self):
        cfg = self._config
        single = cfg["single"]
        party = cfg["party"]

        if single.get("enabled") or party.get("enabled"):
            if single.get("party_click") or party.get("enabled"):
                self._auto_scan()
                self.party.update()
                self._check_heal_effects()

        if single.get("enabled"):
            if single.get("party_click"):
                self._heal_lowest_member(single, float(single.get("threshold", 70)))
            else:
                self._heal_self(single)

        if party.get("enabled"):
            threshold = float(party.get("threshold", 60))
            trigger = max(1, int(party.get("trigger_count", 1)))
            if self.party.count_below(threshold) >= trigger:
                self._heal_lowest_member(party, threshold)

    # ------------------------------------------------------------------ parçalar
    def _auto_scan(self):
        """Aktifleşince ve PARTY_AUTO_SCAN_S'de bir 'Partiyi tara'nın sessiz hali.

        Elle seçilmiş Solo'ya dokunmaz. 0 bulunursa sayı değiştirilmez ama
        partyEmpty yayılır: "Partiye bas" açıkken parti bozulduysa bot pasife
        alınır (bu tarama yalnız tekli heal "Partiye bas" ya da parti heal
        açıkken çalışır).
        """
        now = time.monotonic()
        if now < self._next_party_scan:
            return
        self._next_party_scan = now + PARTY_AUTO_SCAN_S
        manual = self.party.manual_count()
        if manual == 0:
            return                           # Solo seçili
        count = self.party.scan_members(fresh=False)
        if count == 0:
            self.partyEmpty.emit()
            return
        if manual and count and count != manual:
            self.party.set_manual_count(count)
            self.partyCountDetected.emit(count)

    def _heal_self(self, row):
        key = (row.get("key") or "").upper()
        if not key:
            return
        now = time.monotonic()
        if now < self._next_heal_at:
            return
        hp = self.ctx.bar_percent(CALIB_HP)
        if hp is None or hp > float(row.get("threshold", 70)):
            return
        cast = PRIEST_CAST_MS / 1000.0
        self.ctx.state.begin_cast(PRE_HEAL_DELAY_S + cast)   # karar anında attack dur
        time.sleep(PRE_HEAL_DELAY_S)
        if self.ctx.input.press_with_page(row.get("fpage", NO_PAGE), key):
            self._next_heal_at = time.monotonic() + HEAL_RETRY_DELAY_S

    def _heal_lowest_member(self, row, threshold):
        key = (row.get("key") or "").upper()
        if not key:
            return
        now = time.monotonic()
        if now < self._next_heal_at:
            return
        member = self.party.lowest_below(threshold, self._skipped(now))
        if member is None:
            return
        index = member["index"]
        before = member["percent"]
        last = self._member_last.get(index, 0.0)
        if (now - last) * 1000.0 < HEAL_MEMBER_COOLDOWN_MS:
            return
        cast = PRIEST_CAST_MS / 1000.0
        self.ctx.state.begin_cast(PRE_HEAL_DELAY_S + cast)   # karar anında attack dur
        time.sleep(PRE_HEAL_DELAY_S)
        # Hedef seçimi + tuş, buff modülüyle ortak kilit altında: arada buff'ın
        # tıklaması hedefi değiştirip heal'i yanlış üyeye göndermesin.
        with self.ctx.input.target_lock:
            if not self.party.row_present_now(index):
                # Üye partiden çıkmış: boş satıra tıklayıp yürüme; sayıyı düşür
                # ki sonraki turda gerçek üyeler seçilsin.
                self.party.mark_absent(index)
                return
            x, y = member["center"]
            if not self.ctx.input.click(x, y):
                return
            if self.ctx.input.press_with_page(row.get("fpage", NO_PAGE), key):
                pressed_at = time.monotonic()
                self._pending[index] = (before, pressed_at + cast + HEAL_CHECK_DELAY_S)
                self._next_heal_at = pressed_at + HEAL_RETRY_DELAY_S
        self._member_last[index] = time.monotonic()

    # ------------------------------------------------------------------ etki / ceza
    def _skipped(self, now):
        """Heal seçiminde atlanacak üyeler: cezalılar + etkisi henüz ölçülmeyenler."""
        out = set(self._pending)
        for index, until in self._penalty_until.items():
            if now < until:
                out.add(index)
        return out

    def _check_heal_effects(self):
        """Cast bitiminden ~1 sn sonra üyenin canı arttı mı? Artmadıysa sayılır,
        art arda tutmazsa üye kademeli olarak cezalandırılır (heal'de atlanır)."""
        count = self.party.member_count()
        if count != self._penalty_count:
            # Üye sayısı değişti: satırlar kaymış olabilir, ceza başkasına geçmesin.
            self._penalty_count = count
            self._pending.clear()
            self._fails.clear()
            self._level.clear()
            self._penalty_until.clear()
            return
        if not self._pending:
            return
        now = time.monotonic()
        percents = {m["index"]: m["percent"] for m in self.party.members() if m["present"]}
        for index, (before, check_at) in list(self._pending.items()):
            if now < check_at:
                continue
            del self._pending[index]
            after = percents.get(index)
            if after is None:
                continue                       # satır boş / okunamadı: karar verilmez
            if after >= min(before + HEAL_GAIN_MIN, 99.0):
                self._fails.pop(index, None)   # heal tuttu: her şey sıfırlanır
                self._level.pop(index, None)
                self._penalty_until.pop(index, None)
                continue
            fails = self._fails.get(index, 0) + 1
            level = self._level.get(index, 0)
            # Cezasız üyede 2 art arda tutmama; ceza sonrası denemede 1 yeter.
            if fails < (HEAL_FAILS_TO_PENALTY if level == 0 else 1):
                self._fails[index] = fails
                continue
            self._fails.pop(index, None)
            level = min(level + 1, len(HEAL_PENALTY_S))
            self._level[index] = level
            self._penalty_until[index] = now + HEAL_PENALTY_S[level - 1]
