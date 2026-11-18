"""Priest sekmesindeki tek buff satırı — Atak sekmesindeki skill satırı düzeninde.

    [☐] [ikon] [Skill adı] [tuş ▼] [sayfa ▼] [☐ Partiye bas] [kalan]

Yeniden basma aralığı elle girilmez: skillin ETKİ SÜRESİ skill tablosundan
okunur ve süre + REPRESS_MARGIN_S sonra tekrar basılır (Atak > Diğer ile
aynı kural). Cooldown daha uzunsa o beklenir.

Her satırın skilli sabittir (ikon + isim yalnız gösterim içindir); basılan
tuş kullanıcının seçtiği tuştur.
"""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from ..theme import FAINT, ROW_SPACING
from .common import ActionKeyCombo, PageCombo

ICON_SIZE = 28
BUFF_KEY_W = 46
BUFF_PAGE_W = 56
_EMPTY_COLOR = "#d5d8dc"
REPRESS_MARGIN_S = 2           # buff düştükten bu kadar sn sonra yeniden basılır
FALLBACK_DURATION_S = 600      # tabloda süre yoksa


def buff_timing(skill):
    """(yeniden basma aralığı sn, etki süresi sn, süre kesin mi, cast sn) — tablodan."""
    try:
        from ...skills.cooldowns import get_skill_info
        info = get_skill_info(skill.get("name", ""), skill.get("job", "")) or {}
    except Exception:
        info = {}
    dur = int(round(info.get("dur_ms", 0) / 1000.0))
    exact = bool(info.get("dur_exact", False)) and dur > 0
    if dur <= 0:
        dur = FALLBACK_DURATION_S
    cd = info.get("cd_ms", 0) / 1000.0
    cast = info.get("cast_ms", 0) / 1000.0
    return max(int(round(cd)), dur + REPRESS_MARGIN_S), dur, exact, cast


def skill_pixmap(job: str, skill_id: str, size: int = ICON_SIZE) -> QPixmap:
    """Skill ikonu; bulunamazsa gri kutu."""
    pix = None
    try:
        from ...skills.definitions import JOBS
        from ...skills.icons import load_icon
        folder = JOBS.get(job, {}).get("folder", "")
        if folder:
            pix = load_icon(folder, skill_id, size)
    except Exception:
        pix = None
    if pix is not None:
        return pix
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(_EMPTY_COLOR))
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 4, 4)
    painter.end()
    return pix


def skill_icon_label(job: str, skill_id: str, tooltip: str = "", parent=None,
                     size: int = ICON_SIZE) -> QLabel:
    label = QLabel(parent)
    label.setPixmap(skill_pixmap(job, skill_id, size))
    label.setFixedSize(size, size)
    if tooltip:
        label.setToolTip(tooltip)
    return label


class BuffRowWidget(QWidget):
    changed = pyqtSignal()

    def __init__(self, index, skill=None, parent=None):
        """skill: {"job", "id", "name"} — satırın gösterdiği sabit skill."""
        super().__init__(parent)
        skill = skill or {}
        name = skill.get("name", "Buff {}".format(index + 1))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(ROW_SPACING)

        self.check = QCheckBox(self)
        self.check.setToolTip("{} çalışsın mı?".format(name))
        layout.addWidget(self.check)

        self.icon = skill_icon_label(skill.get("job", ""), skill.get("id", ""), name, self)
        layout.addWidget(self.icon)

        # Atak satırındaki isim kutusuyla aynı görünüm; tıklanmaz.
        self.name_box = QPushButton(name, self)
        self.name_box.setFlat(True)
        self.name_box.setFocusPolicy(Qt.NoFocus)
        self.name_box.setMinimumWidth(80)
        # Uzun ad satırı genişletmesin, kırpılsın (tam ad ipucunda); yer
        # "Partiye bas" tikine kalsın.
        self.name_box.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.name_box.setMaximumWidth(150)
        self.name_box.setStyleSheet("text-align: left; padding: 0 4px; font-size: 12px;")
        self.name_box.setToolTip(name)
        layout.addWidget(self.name_box, 1)

        self.key_combo = ActionKeyCombo(self)
        self.key_combo.setFixedWidth(BUFF_KEY_W)
        layout.addWidget(self.key_combo)

        self.page_combo = PageCombo(self)
        self.page_combo.setFixedWidth(BUFF_PAGE_W)
        layout.addWidget(self.page_combo)

        self._repress_s, dur, exact, self._cast_s = buff_timing(skill)

        self.party_check = QCheckBox(self)
        self.party_check.setToolTip("Partiye bas")
        layout.addWidget(self.party_check)
        dur_text = ("{} dk".format(dur // 60) if dur % 60 == 0 else "{} sn".format(dur))

        self.remaining = QLabel("—", self)
        self.remaining.setFixedWidth(40)
        self.remaining.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.remaining.setStyleSheet("color: {}; font-size: 11px;".format(FAINT))
        self.remaining.setToolTip(
            "Kalan süre. {} etki süresi {} ({}); düştükten {} sn sonra yeniden "
            "basılır. Her satırın sayacı bağımsızdır, parti değişikliği "
            "sayacı sıfırlamaz.".format(
                name, dur_text, "tablodan, kesin" if exact else "tablodan, tahmini",
                REPRESS_MARGIN_S))
        layout.addWidget(self.remaining)

        self.check.toggled.connect(lambda _: self.changed.emit())
        self.party_check.toggled.connect(lambda _: self.changed.emit())
        self.key_combo.currentIndexChanged.connect(lambda _: self.changed.emit())
        self.page_combo.currentIndexChanged.connect(lambda _: self.changed.emit())

    def values(self) -> dict:
        return {
            "enabled": self.check.isChecked(),
            "key": self.key_combo.key(),
            "fpage": self.page_combo.page(),
            "duration": self._repress_s,     # tablodan: etki süresi + pay
            "cast": self._cast_s,            # tablodan: sayaç cast bitince başlar
            "party": self.party_check.isChecked(),
        }

    def set_values(self, data):
        data = data or {}
        self.check.setChecked(bool(data.get("enabled", False)))
        self.party_check.setChecked(bool(data.get("party", False)))
        self.key_combo.set_key(data.get("key", ""))
        self.page_combo.set_page(data.get("fpage"))

    def set_remaining(self, seconds):
        if seconds is None:
            self.remaining.setText("—")
        else:
            s = int(seconds)
            self.remaining.setText("{}:{:02d}".format(s // 60, s % 60))

    def action_key(self) -> str:
        return self.key_combo.key()
