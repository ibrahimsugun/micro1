"""Atak sekmesindeki tek skill satırı (von69 mimarisi).

[✓] [ikon] [Skill Adı ▼]  [tuş ▼] [F sayfası ▼]  [▲][▼]
     Yok ise renkli placeholder gösterilir.
     İkon veya isme tıklamak skill seçici açar.
"""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)

from ..theme import FAINT, ROW_SPACING
from .common import ActionKeyCombo, PageCombo

_ICON_SIZE = 28
_EMPTY_COLOR = "#d5d8dc"   # seçilmemiş slot kutusu (boş görünüm)
_PLACEHOLDER_COLORS = [
    "#c0392b", "#2471a3", "#1e8449", "#7d3c98",
    "#b7950b", "#1abc9c", "#e67e22", "#2c3e50",
]


def _make_placeholder(color: str, size: int = _ICON_SIZE) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 4, 4)
    painter.end()
    return pix


class SkillSlotWidget(QWidget):
    changed = pyqtSignal()
    moveUp = pyqtSignal(object)
    moveDown = pyqtSignal(object)
    openPicker = pyqtSignal(object)   # skill seçici isteği
    removeRequested = pyqtSignal(object)

    def __init__(self, index, parent=None):
        super().__init__(parent)
        self._index = index
        self._skill_id = ""
        self._job = ""
        self._skill_name = ""
        self._job_color = _PLACEHOLDER_COLORS[index % len(_PLACEHOLDER_COLORS)]

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ROW_SPACING)

        self.check = QCheckBox(self)
        self.check.setToolTip("Bu skill sırada kullanılsın mı?")
        layout.addWidget(self.check)

        self.order_label = QLabel(str(index + 1), self)
        self.order_label.setFixedWidth(12)
        self.order_label.setStyleSheet(f"color: {FAINT}; font-size: 11px;")
        layout.addWidget(self.order_label)

        # İkon
        self.icon_btn = QPushButton(self)
        self.icon_btn.setFixedSize(_ICON_SIZE, _ICON_SIZE)
        self.icon_btn.setFlat(True)
        self.icon_btn.setToolTip("Skill seç")
        self.icon_btn.setCursor(Qt.PointingHandCursor)
        layout.addWidget(self.icon_btn)

        # Skill isim butonu
        self.name_btn = QPushButton("— Skill seç —", self)
        self.name_btn.setFlat(True)
        self.name_btn.setCursor(Qt.PointingHandCursor)
        self.name_btn.setMinimumWidth(110)
        self.name_btn.setMaximumWidth(160)
        self.name_btn.setToolTip("Skill seç")
        self.name_btn.setStyleSheet(
            "text-align: left; padding: 0 4px; color: {}; font-size: 12px;".format(FAINT)
        )
        layout.addWidget(self.name_btn)

        self.key_combo = ActionKeyCombo(self)
        layout.addWidget(self.key_combo)

        self.page_combo = PageCombo(self)
        layout.addWidget(self.page_combo)

        layout.addStretch(1)

        self.up_button = QPushButton("▲", self)
        self.down_button = QPushButton("▼", self)
        self.remove_button = QPushButton("✕", self)
        for button, tip in ((self.up_button, "Yukarı taşı"),
                            (self.down_button, "Aşağı taşı"),
                            (self.remove_button, "Satırı sil (varsayılan 4 satırın altına inmez, temizler)")):
            button.setObjectName("iconButton")
            button.setFixedSize(22, 24)
            button.setToolTip(tip)
            layout.addWidget(button)

        self._refresh_icon()

        self.check.toggled.connect(lambda _: self.changed.emit())
        self.key_combo.currentIndexChanged.connect(lambda _: self.changed.emit())
        self.page_combo.currentIndexChanged.connect(lambda _: self.changed.emit())
        self.up_button.clicked.connect(lambda: self.moveUp.emit(self))
        self.down_button.clicked.connect(lambda: self.moveDown.emit(self))
        self.remove_button.clicked.connect(lambda: self.removeRequested.emit(self))
        self.icon_btn.clicked.connect(lambda: self.openPicker.emit(self))
        self.name_btn.clicked.connect(lambda: self.openPicker.emit(self))

    # ------------------------------------------------------------------ ikon
    def _refresh_icon(self):
        pix = None
        if self._skill_id and self._job:
            from ...skills.icons import load_icon
            from ...skills.definitions import JOBS
            folder = JOBS.get(self._job, {}).get("folder", "")
            if folder:
                pix = load_icon(folder, self._skill_id, _ICON_SIZE)

        if pix is None:
            # Boş slot: nötr gri. Skill seçili ama ikonu yoksa job rengi.
            color = self._job_color if self._skill_id else _EMPTY_COLOR
            pix = _make_placeholder(color, _ICON_SIZE)

        from PyQt5.QtGui import QIcon
        self.icon_btn.setIcon(QIcon(pix))
        self.icon_btn.setIconSize(pix.size())

    # ------------------------------------------------------------------ veri
    def set_order(self, index):
        self._index = index
        self.order_label.setText(str(index + 1))

    def assign_skill(self, job: str, skill_id: str, skill_name: str):
        """Skill seçici tarafından çağrılır."""
        self._job = job
        self._skill_id = skill_id
        self._skill_name = skill_name
        from ...skills.definitions import JOBS
        self._job_color = JOBS.get(job, {}).get("color", _PLACEHOLDER_COLORS[0])
        self._refresh_icon()
        self.name_btn.setText(skill_name)
        self.name_btn.setStyleSheet(
            "text-align: left; padding: 0 4px; font-size: 12px;"
        )
        self.changed.emit()

    def clear_all(self):
        """Satırı tamamen boşaltır (skill, tuş, sayfa, tik)."""
        self.set_values(None)
        self._job_color = _PLACEHOLDER_COLORS[self._index % len(_PLACEHOLDER_COLORS)]
        self._refresh_icon()
        self.changed.emit()

    def clear_skill(self):
        self._job = ""
        self._skill_id = ""
        self._skill_name = ""
        self._job_color = _PLACEHOLDER_COLORS[self._index % len(_PLACEHOLDER_COLORS)]
        self._refresh_icon()
        self.name_btn.setText("— Skill seç —")
        self.name_btn.setStyleSheet(
            f"text-align: left; padding: 0 4px; color: {FAINT}; font-size: 12px;"
        )
        self.changed.emit()

    def values(self) -> dict:
        return {
            "enabled": self.check.isChecked(),
            "skill_id": self._skill_id,
            "job": self._job,
            "key": self.key_combo.key(),
            "fpage": self.page_combo.page(),
        }

    def set_values(self, data):
        data = data or {}
        self.check.blockSignals(True)
        self.key_combo.blockSignals(True)
        self.page_combo.blockSignals(True)
        self.check.setChecked(bool(data.get("enabled", False)))
        self.key_combo.set_key(data.get("key", ""))
        self.page_combo.set_page(data.get("fpage"))
        self.check.blockSignals(False)
        self.key_combo.blockSignals(False)
        self.page_combo.blockSignals(False)

        job = data.get("job", "")
        skill_id = data.get("skill_id", "")
        if job and skill_id:
            from ...skills.definitions import skill_name, JOBS
            self._job = job
            self._skill_id = skill_id
            self._skill_name = skill_name(job, skill_id)
            self._job_color = JOBS.get(job, {}).get("color", _PLACEHOLDER_COLORS[0])
            self._refresh_icon()
            self.name_btn.setText(self._skill_name or skill_id)
            self.name_btn.setStyleSheet(
                "text-align: left; padding: 0 4px; font-size: 12px;"
            )
        else:
            self._job = ""
            self._skill_id = ""
            self._skill_name = ""
            self._refresh_icon()
            self.name_btn.setText("— Skill seç —")
            self.name_btn.setStyleSheet(
                f"text-align: left; padding: 0 4px; color: {FAINT}; font-size: 12px;"
            )

    def action_key(self) -> str:
        return self.key_combo.key()

    def current_job(self) -> str:
        return self._job
