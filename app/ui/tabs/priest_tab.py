"""Priest sekmesi: tekli heal, parti heal ve 4 satırlık buff bölümü.

Heal ve buff içeride AYRI modüllerdir, ama tek bir AKTİF/PASİF anahtarı ve
tek kısayolla birlikte açılıp kapanırlar (yalnız tiki açık satırlar çalışır).
Buff satırları Atak sekmesindeki skill satırı düzenindedir (alt alta, ikonlu).
"""

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...constants import (
    DEFAULT_LOOP_MS,
    HEAL_MEMBER_COOLDOWN_MS,
    MAX_PARTY_MEMBERS,
    MODULE_BUFF,
    MODULE_HEAL,
)
from ...modules.buff_module import BUFF_ROW_COUNT
from ..async_task import run_async
from ..theme import CARD_SPACING
from ..widgets.buff_row_widget import BuffRowWidget, skill_icon_label
from ..widgets.card import Card, field_label, field_row
from ..widgets.common import ActionKeyCombo, AnimatedComboBox, PageCombo, ThresholdSlider
from ..widgets.module_header import ModuleHeader


# Satır sırasıyla sabit buff skilleri (yalnız ikon + isim gösterimi).
BUFF_SKILLS = [
    {"job": "priest", "id": "skillicon_57_1116", "name": "Massiveness"},
    {"job": "priest", "id": "skillicon_60_1116", "name": "Insensibility Peel"},
    # Priest "Strength" (Base, Lv4, STR +15, 5 dk). Oyunda ikonu Gain ile aynı.
    {"job": "priest", "id": "skillicon_04_1040", "name": "Strength"},
    {"job": "priest", "id": "skillicon_45_1116", "name": "Fresh Mind"},
]
SINGLE_HEAL_COLOR = "#16a34a"   # yeşil
PARTY_HEAL_COLOR = "#e08a00"    # turuncu
SINGLE_HEAL_SKILL = ("priest", "skillicon_45_1115", "Superior Healing")
PARTY_HEAL_SKILL = ("priest", "skillicon_60_1115", "Group Complete Healing")


class PriestTab(QWidget):
    changed = pyqtSignal()
    partyCountChanged = pyqtSignal(object)   # None = otomatik, 0 = solo, 1-8 = sabit

    def __init__(self, manager, hotkey_service, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.heal = manager.get(MODULE_HEAL)
        self.buff = manager.get(MODULE_BUFF)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(CARD_SPACING + 1)

        # ------------------------------------------------------------- başlık
        # Tek anahtar: heal + buff modüllerini birlikte açar/kapatır. Kısayol
        # heal modülünün kimliğiyle kaydedilir (eski profillerle uyumlu).
        self.header = ModuleHeader(
            "Priest", MODULE_HEAL, hotkey_service, DEFAULT_LOOP_MS["heal"], self,
        )
        self.header.setToolTip(
            "Heal ve buff birlikte açılır/kapanır; yalnız tiki açık satırlar çalışır."
        )
        root.addWidget(self.header)
        self._states = {MODULE_HEAL: "stopped", MODULE_BUFF: "stopped"}

        single_box = Card("Tekli heal", self)
        single_box.setToolTip(
            "Tek bir ortak yüzde eşiği kullanır. 'Partiye bas' kapalıyken "
            "yalnızca kendi HP'ne bakar ve tıklama yapmaz."
        )
        self.single_check = QCheckBox("Aktif", single_box)
        self.single_check.setToolTip("Tekli heal satırını aç/kapa.")
        self.single_threshold = ThresholdSlider(
            70, SINGLE_HEAL_COLOR, single_box,
            tooltip="Bu yüzdenin altına düşen hedefe heal basılır.",
        )
        self.single_key = ActionKeyCombo(single_box)
        self.single_page = PageCombo(single_box)
        self.single_icon = skill_icon_label(*SINGLE_HEAL_SKILL, single_box)
        single_row = field_row(
            self.single_check, self.single_icon, self.single_threshold,
            self.single_key, self.single_page, spacing=5,
        )
        single_row.setStretchFactor(self.single_threshold, 1)
        single_box.add_layout(single_row)

        self.party_click_check = QCheckBox("Partiye bas", single_box)
        self.party_click_check.setToolTip(
            "Açıkken eşik altındaki EN DÜŞÜK HP'li üyenin satır merkezine TEK "
            "tık atılır ve heal tuşuna basılır. Aynı üyeye {} ms içinde tekrar "
            "basılmaz. Fare tıklanan yerde kalır.".format(HEAL_MEMBER_COOLDOWN_MS)
        )
        single_box.add(self.party_click_check)
        root.addWidget(single_box)

        party_box = Card("Parti heal", self)
        party_box.setToolTip(
            "Eşik altındaki üye sayısı tetik değerine ulaşınca en düşük HP'li "
            "üyeye tıklanıp parti heal tuşuna basılır."
        )
        self.party_check = QCheckBox("Aktif", party_box)
        self.party_check.setToolTip("Parti heal satırını aç/kapa.")
        self.party_threshold = ThresholdSlider(
            60, PARTY_HEAL_COLOR, party_box,
            tooltip="Üyeler bu yüzdenin altına düşünce sayılır.",
        )
        self.party_key = ActionKeyCombo(party_box)
        self.party_page = PageCombo(party_box)
        self.party_icon = skill_icon_label(*PARTY_HEAL_SKILL, party_box)
        party_row = field_row(
            self.party_check, self.party_icon, self.party_threshold,
            self.party_key, self.party_page, spacing=5,
        )
        party_row.setStretchFactor(self.party_threshold, 1)
        party_box.add_layout(party_row)

        self.party_trigger = QSpinBox(party_box)
        self.party_trigger.setRange(1, MAX_PARTY_MEMBERS)
        self.party_trigger.setValue(3)
        self.party_trigger.setFixedWidth(58)
        self.party_trigger.setToolTip(
            "Kaç üye eşiğin altına düştüğünde parti heal atılsın."
        )
        party_box.add_layout(field_row(
            field_label("Tetik üye sayısı", party_box), None, self.party_trigger
        ))

        # Üye sayısı: otomatik sayım bu işin en zor görüntü problemi (boş
        # satırın arkası oyun dünyasıdır) ve sayıyı kullanıcı zaten biliyor.
        # Elle verilince sayım maliyeti de hata riski de sıfırlanır; Solo
        # seçilirse parti hiç okunmaz.
        self.party_count = AnimatedComboBox(party_box)
        self.party_count.addItem("Otomatik", None)
        self.party_count.addItem("Solo (parti yok)", 0)
        for n in range(1, MAX_PARTY_MEMBERS + 1):
            self.party_count.addItem("{} kişi".format(n), n)
        self.party_count.setFixedWidth(120)
        self.party_count.setToolTip(
            "Partide kaç kişi olduğunu elle söyle: yalnız o kadar satır okunur.\n"
            "Solo seçilirse parti hiç okunmaz. Otomatik sayım oyun dünyasını "
            "üye sanabilir, bu yüzden elle vermek daha güvenilirdir."
        )
        self.scan_button = QPushButton("Partiyi tara", party_box)
        self.scan_button.setToolTip(
            "Parti satırlarını sırayla kontrol eder: 1. üye var mı, 2. üye var "
            "mı... İlk boş satırda durur ve bulunan sayıyı Üye sayısına yazar. "
            "Canların tam dolu olması gerekmez.")
        self.scan_button.clicked.connect(self._scan_party)
        party_box.add_layout(field_row(
            field_label("Üye sayısı", party_box), None, self.scan_button,
            self.party_count
        ))
        root.addWidget(party_box)

        # ------------------------------------------------------------- buff
        buff_box = Card("Buff satırları", self)
        buff_list = QVBoxLayout()
        buff_list.setContentsMargins(0, 0, 0, 0)
        buff_list.setSpacing(4)
        self.buff_rows = []
        for i in range(BUFF_ROW_COUNT):
            skill = BUFF_SKILLS[i] if i < len(BUFF_SKILLS) else None
            row = BuffRowWidget(i, skill, buff_box)
            row.changed.connect(self._on_buff_changed)
            self.buff_rows.append(row)
            buff_list.addWidget(row)
        buff_box.add_layout(buff_list)
        root.addWidget(buff_box)
        root.addStretch(1)

        for widget in (self.single_check, self.party_click_check, self.party_check):
            widget.toggled.connect(self._on_heal_changed)
        for widget in (self.single_key, self.single_page, self.party_key,
                       self.party_page):
            widget.currentIndexChanged.connect(self._on_heal_changed)
        self.single_threshold.valueChanged.connect(self._on_heal_changed)
        self.party_threshold.valueChanged.connect(self._on_heal_changed)
        self.party_trigger.valueChanged.connect(self._on_heal_changed)
        self.party_count.currentIndexChanged.connect(self._on_party_count)
        self.heal.partyCountDetected.connect(self._on_party_count_detected)

        self.header.enabledChanged.connect(self._on_toggle)
        self.header.hotkeyChanged.connect(lambda _: self.changed.emit())

    # ------------------------------------------------------------------ olaylar
    def _on_heal_changed(self, *_args):
        self.apply_heal()
        self.changed.emit()

    def _on_buff_changed(self, *_args):
        self.apply_buff()
        self.changed.emit()

    def _on_toggle(self, checked):
        ok_heal = self.manager.request_enable(MODULE_HEAL, checked)
        if checked and not ok_heal:
            # Heal kalibrasyonu eksik: ikisini birden kapalı tut (yarım açık kalmasın).
            self.manager.request_enable(MODULE_BUFF, False)
            self.header.set_checked_silently(False)
        else:
            self.manager.request_enable(MODULE_BUFF, checked)
        self.changed.emit()

    # ------------------------------------------------------------------ veri
    def _heal_config(self) -> dict:
        return {
            "single": {
                "enabled": self.single_check.isChecked(),
                "threshold": self.single_threshold.value(),
                "key": self.single_key.key(),
                "fpage": self.single_page.page(),
                "party_click": self.party_click_check.isChecked(),
            },
            "party": {
                "enabled": self.party_check.isChecked(),
                "threshold": self.party_threshold.value(),
                "key": self.party_key.key(),
                "fpage": self.party_page.page(),
                "trigger_count": self.party_trigger.value(),
            },
        }

    def party_count_value(self):
        """None = otomatik, 0 = solo, 1-8 = sabit üye sayısı."""
        return self.party_count.currentData()

    def _on_party_count_detected(self, count):
        """Otomatik tarama / izleme yeni sayı buldu: listeyi SESSİZCE güncelle."""
        index = self.party_count.findData(count)
        if index >= 0 and index != self.party_count.currentIndex():
            self.party_count.setCurrentIndex(index)   # takipçi + profil kaydı

    def _scan_party(self):
        tracker = getattr(self.heal, "party", None)
        if tracker is None:
            return
        self.scan_button.setEnabled(False)
        self.scan_button.setText("Taranıyor…")
        run_async(tracker.scan_members, self._on_party_scanned)

    def _on_party_scanned(self, count):
        self.scan_button.setEnabled(True)
        self.scan_button.setText("Partiyi tara")
        if count is None:
            QMessageBox.warning(
                self, "Partiyi tara",
                "Parti barı kalibre edilmemiş.@@Kalibrasyon sekmesinde parti "
                "çerçevesini 2 üyenin üstüne koyup Kaydet'e bas (en az birinin "
                "canı tam dolu olmalı).".replace("@@", chr(10) * 2))
            return
        if count == 0:
            QMessageBox.warning(
                self, "Partiyi tara",
                "Hiç üye bulunamadı.@@Parti penceresi açık mı ve kalibrasyon "
                "yerinde mi? Üye sayısı değiştirilmedi.".replace("@@", chr(10) * 2))
            return
        index = self.party_count.findData(count)
        if index >= 0:
            self.party_count.setCurrentIndex(index)   # sinyal: takipçi + kayıt
        QMessageBox.information(self, "Partiyi tara",
                                "Partide {} kişi bulundu.".format(count))

    def _on_party_count(self):
        self.partyCountChanged.emit(self.party_count_value())
        self.changed.emit()

    def apply_heal(self):
        self.heal.set_config(self._heal_config())

    def apply_buff(self):
        self.buff.set_rows([row.values() for row in self.buff_rows])

    def apply(self):
        self.apply_heal()
        self.apply_buff()

    def action_keys(self):
        keys = [self.single_key.key(), self.party_key.key()]
        keys.extend(row.action_key() for row in self.buff_rows)
        return [k for k in keys if k]

    def refresh_buff_timers(self):
        for row, remaining in zip(self.buff_rows, self.buff.remaining_seconds()):
            row.set_remaining(remaining)

    def to_dict(self) -> dict:
        data = self._heal_config()
        data["party_count"] = self.party_count_value()
        data["enabled"] = self.header.is_checked()
        data["hotkey"] = self.header.hotkey_value()
        data["buffs"] = [row.values() for row in self.buff_rows]
        return data

    def from_dict(self, data):
        data = data or {}
        single = data.get("single") or {}
        party = data.get("party") or {}

        index = self.party_count.findData(data.get("party_count", None))
        self.party_count.blockSignals(True)
        self.party_count.setCurrentIndex(index if index >= 0 else 0)
        self.party_count.blockSignals(False)

        for widget, value in (
            (self.single_check, single.get("enabled", False)),
            (self.party_click_check, single.get("party_click", False)),
            (self.party_check, party.get("enabled", False)),
        ):
            widget.blockSignals(True)
            widget.setChecked(bool(value))
            widget.blockSignals(False)

        for widget, value in ((self.single_key, single.get("key", "")),
                              (self.party_key, party.get("key", ""))):
            widget.blockSignals(True)
            widget.set_key(value)
            widget.blockSignals(False)
        for widget, value in ((self.single_page, single.get("fpage")),
                              (self.party_page, party.get("fpage"))):
            widget.blockSignals(True)
            widget.set_page(value)
            widget.blockSignals(False)
        for widget, value in (
            (self.single_threshold, int(single.get("threshold", 70))),
            (self.party_threshold, int(party.get("threshold", 60))),
        ):
            widget.blockSignals(True)
            widget.setValue(value)
            widget.blockSignals(False)
        self.party_trigger.blockSignals(True)
        self.party_trigger.setValue(int(party.get("trigger_count", 3)))
        self.party_trigger.blockSignals(False)

        buffs = data.get("buffs") or []
        for i, row in enumerate(self.buff_rows):
            row.blockSignals(True)
            row.set_values(buffs[i] if i < len(buffs) else None)
            row.blockSignals(False)

        # Eski profiller: heal_/buff_ anahtarları ayrıydı; biri açıksa açık say.
        if "enabled" in data:
            enabled = bool(data.get("enabled"))
        else:
            enabled = bool(data.get("heal_enabled")) or bool(data.get("buff_enabled"))
        hotkey = data.get("hotkey")
        if hotkey is None:
            hotkey = data.get("heal_hotkey") or data.get("buff_hotkey") or ""
        self.header.set_hotkey(hotkey)
        self.heal.set_loop_ms(int(data.get("heal_loop_ms", DEFAULT_LOOP_MS["heal"])))
        self.buff.set_loop_ms(int(data.get("buff_loop_ms", DEFAULT_LOOP_MS["buff"])))
        self.header.set_checked_silently(enabled)

        self.apply()

    def pending_enabled(self) -> bool:
        return self.header.is_checked()

    # Eski çağrılar için (ana pencere iki modülü ayrı sorar).
    pending_heal_enabled = pending_enabled
    pending_buff_enabled = pending_enabled

    def set_state(self, module_id, state):
        """İki modülün durumu tek noktada: hata > çalışıyor > bekliyor > durdu."""
        self._states[module_id] = state
        for wanted in ("error", "running", "waiting", "stopped"):
            if wanted in self._states.values():
                self.header.set_state(wanted)
                return
        self.header.set_state(state)

    def force_unchecked(self, module_id=None):
        """Biri durdurulursa ikisi birden kapanır; anahtar yarım açık kalmaz."""
        self.header.set_checked_silently(False)
        for mid in (MODULE_HEAL, MODULE_BUFF):
            if mid != module_id:
                self.manager.request_enable(mid, False)
