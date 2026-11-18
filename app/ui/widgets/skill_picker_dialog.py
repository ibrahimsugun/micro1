"""Skill seçici dialog: job sekmeleri + skill ızgarası."""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...skills.definitions import JOBS, JOB_KEYS
from ...skills.mode_filters import get_mode_skills

_ICON_SZ  = 46   # ikon piksel
_ITEM_W   = 50   # item genişlik
_ITEM_H   = 50   # item yükseklik
_COLS     = 6    # sütun sayısı


def _placeholder(color: str, size: int) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(color))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(2, 2, size - 4, size - 4, 6, 6)
    p.end()
    return pix


class _SkillItem(QLabel):
    """Tek bir skill kartı: sadece ikon, tooltip olarak isim."""

    def __init__(self, skill: dict, folder: str, color: str, on_click, parent=None):
        super().__init__(parent)
        self._on_click = on_click
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(_ITEM_W, _ITEM_H)
        self.setAlignment(Qt.AlignCenter)
        self.setToolTip(skill["name"])

        self._style_normal = (
            "QLabel { border: none; border-radius: 6px; background: transparent; }"
        )
        self._style_hover = (
            "QLabel { border: none; border-radius: 6px; background: rgba(255,255,255,0.10); }"
        )
        self.setStyleSheet(self._style_normal)

        pix = None
        try:
            from ...skills.icons import load_icon
            pix = load_icon(folder, skill["id"], _ICON_SZ)
        except Exception:
            pass
        if pix is None:
            pix = _placeholder(color, _ICON_SZ)
        self.setPixmap(pix)

    # --- olaylar ---
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._on_click()
        super().mousePressEvent(event)

    def enterEvent(self, event):
        self.setStyleSheet(self._style_hover)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setStyleSheet(self._style_normal)
        super().leaveEvent(event)


class SkillPickerDialog(QDialog):
    """
    Kullanım::
        dlg = SkillPickerDialog(current_job="warrior", mode="saldiri", parent=self)
        if dlg.exec_() == QDialog.Accepted:
            job, skill_id, name = dlg.result_job, dlg.result_id, dlg.result_name
    """

    def __init__(self, current_job: str = "", mode: str = "", parent=None):
        super().__init__(parent)
        self._mode = mode
        mode_label = {"saldiri": " — Saldırı", "diger": " — Diğer"}.get(mode, "")
        self.setWindowTitle(f"Skill Seç{mode_label}")
        self.setMinimumSize(360, 300)
        self.setModal(True)

        self.result_job  = ""
        self.result_id   = ""
        self.result_name = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        # --- Job sekme butonları ---
        tab_row = QHBoxLayout()
        tab_row.setSpacing(3)
        self._job_buttons: dict[str, QPushButton] = {}
        for jid in JOB_KEYS:
            jdata = JOBS[jid]
            btn = QPushButton(jdata["label"])
            btn.setCheckable(True)
            btn.setFixedHeight(24)
            btn.setStyleSheet(
                "QPushButton { border: 1px solid #555; border-radius: 5px;"
                "              padding: 0 10px; }"
                f"QPushButton:checked {{ background: {jdata['color']};"
                "                       color: white; border-color: transparent; }"
            )
            btn.clicked.connect(lambda _, j=jid: self._show_job(j))
            tab_row.addWidget(btn)
            self._job_buttons[jid] = btn
        tab_row.addStretch(1)
        root.addLayout(tab_row)

        # --- Skill ızgarası ---
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._grid_container = QWidget()
        self._grid = QGridLayout(self._grid_container)
        self._grid.setContentsMargins(2, 2, 2, 2)
        self._grid.setSpacing(3)
        self._scroll.setWidget(self._grid_container)
        root.addWidget(self._scroll, 1)

        # --- İptal ---
        cancel_btn = QPushButton("İptal")
        cancel_btn.setFixedWidth(80)
        cancel_btn.clicked.connect(self.reject)
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_row.addWidget(cancel_btn)
        root.addLayout(btn_row)

        start = current_job if current_job in JOBS else JOB_KEYS[0]
        self._show_job(start)

    def _show_job(self, job_id: str):
        for jid, btn in self._job_buttons.items():
            btn.setChecked(jid == job_id)

        # Mevcut grid'i temizle
        while self._grid.count():
            item = self._grid.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        jdata  = JOBS[job_id]
        folder = jdata["folder"]
        color  = jdata["color"]

        # Mod filtresini uygula
        if self._mode:
            skills = get_mode_skills(job_id, self._mode)
            if skills is None:
                skills = jdata["skills"]
        else:
            skills = jdata["skills"]

        def _lv(s):
            try:
                return int(s["id"].split("_")[1])
            except (IndexError, ValueError):
                return 999

        skills = sorted(skills, key=_lv)

        for i, skill in enumerate(skills):
            row, col = divmod(i, _COLS)
            item_w = _SkillItem(
                skill, folder, color,
                on_click=lambda j=job_id, s=skill: self._select(j, s),
                parent=self._grid_container,
            )
            self._grid.addWidget(item_w, row, col)

    def _select(self, job_id: str, skill: dict):
        self.result_job  = job_id
        self.result_id   = skill["id"]
        self.result_name = skill["name"]
        self.accept()
