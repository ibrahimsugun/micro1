"""Genel sekmesindeki tek pot satırı: tık + eşik + tuş (+ F sayfası).

Tek satırlık düzen, eşik satır içi renkli kaydırıcı:
    [☑ HP potu] [━━━●──── %50] [tuş] [sayfa]
Kaydırıcı satırla aynı hizada durur (ayrı satır açmaz); rengi satırın
türünü gösterir (HP kırmızı, MP mavi, minör camgöbeği).
"""

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QCheckBox, QHBoxLayout, QWidget

from .common import PAGE_W, ActionKeyCombo, PageCombo, ThresholdSlider

ROW_GAP = 5
CHECK_W = 84   # "HP potu" / "MP potu" / "Minör" tik + yazı alanı


class PotRowWidget(QWidget):
    changed = pyqtSignal()

    def __init__(self, caption, tooltip="", with_page=True, default_threshold=50,
                 color="#2563eb", parent=None):
        super().__init__(parent)
        self.with_page = with_page

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(ROW_GAP)

        self.check = QCheckBox(caption, self)
        if tooltip:
            self.check.setToolTip(tooltip)
        self.check.setFixedWidth(CHECK_W)   # kaydırıcılar alt alta aynı yerden başlasın
        row.addWidget(self.check)

        self.threshold = ThresholdSlider(
            default_threshold, color, self,
            tooltip="Bu yüzdenin ALTINA düşünce tuşa basılır. Sürükle ya da "
                    "tıklayıp ok tuşlarıyla 1'er ayarla.",
        )
        row.addWidget(self.threshold, 1)

        self.key_combo = ActionKeyCombo(self)
        row.addWidget(self.key_combo)

        if with_page:
            self.page_combo = PageCombo(self)
            row.addWidget(self.page_combo)
        else:
            self.page_combo = None
            # Sayfası olmayan satırda kutular yine sağda hizalı dursun.
            # (Genişlik sabitten alınır; buraya kutu KOYULMAZ.)
            spacer = QWidget(self)
            spacer.setFixedWidth(PAGE_W)
            spacer.setStyleSheet("background: transparent;")
            row.addWidget(spacer)

        self.check.toggled.connect(lambda _: self.changed.emit())
        self.key_combo.currentIndexChanged.connect(lambda _: self.changed.emit())
        self.threshold.valueChanged.connect(lambda _: self.changed.emit())
        if self.page_combo is not None:
            self.page_combo.currentIndexChanged.connect(lambda _: self.changed.emit())

    # ------------------------------------------------------------------ veri
    def values(self) -> dict:
        data = {
            "enabled": self.check.isChecked(),
            "threshold": self.threshold.value(),
            "key": self.key_combo.key(),
        }
        if self.page_combo is not None:
            data["fpage"] = self.page_combo.page()
        return data

    def set_values(self, data):
        data = data or {}
        self.check.setChecked(bool(data.get("enabled", False)))
        self.threshold.setValue(int(data.get("threshold", 50)))
        self.key_combo.set_key(data.get("key", ""))
        if self.page_combo is not None:
            self.page_combo.set_page(data.get("fpage"))

    def action_key(self) -> str:
        return self.key_combo.key()
