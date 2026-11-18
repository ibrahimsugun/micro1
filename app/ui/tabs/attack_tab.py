"""Atak sekmesi: job seçici, skill sırası (ikon+isim), cooldown kontrolü, R, RPR, Z."""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...constants import (
    ATTACK_RANDOM_MAX_DEFAULT,
    CALIB_SKILL_BAR,
    NO_PAGE,
    DEFAULT_LOOP_MS,
    MODULE_ATTACK,
    R_ATTACK_INTERVAL_MS,
    RPR_REPEAT_MS,
    Z_MAX_MS,
    Z_MIN_MS,
)
from ...modules.attack_module import BUFF_ROW_COUNT, MAX_ROW_COUNT, SKILL_ROW_COUNT
from ...skills.definitions import JOB_KEYS, JOB_LABELS
from ...services import skillbar_reader
from ..async_task import run_async
from ..theme import CARD_SPACING
from ..widgets.card import Card, field_label, field_row
from ..widgets.common import ActionKeyCombo, AnimatedComboBox, PageCombo
from ..widgets.module_header import ModuleHeader
from ..widgets.skill_slot_widget import SkillSlotWidget


# CSV "Tür" değerlerinden saldırı sayılanlar (gerisi Diğer listesine gider)
_ATTACK_TYPES = {"aktif", "ateş", "buz", "şimşek"}


class AttackTab(QWidget):
    changed = pyqtSignal()
    calibrateSkillBarRequested = pyqtSignal()   # "Kalibrasyon eksik" tıklanınca

    def __init__(self, manager, hotkey_service, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.module = manager.get(MODULE_ATTACK)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(CARD_SPACING + 1)

        self.header = ModuleHeader(
            "Atak", MODULE_ATTACK, hotkey_service, DEFAULT_LOOP_MS["attack"], self
        )
        root.addWidget(self.header)

        # --- Skill sırası ---------------------------------------------------
        skills_box = Card("Skill sırası", self)
        skills_box.setToolTip(
            "Her skill aralığında liste yukarıdan aşağı taranır, cooldown'u dönmüş "
            "ilk skill basılır. Cooldown'lar skill veritabanından okunur."
        )

        # Job seçici
        job_row = QHBoxLayout()
        job_row.setSpacing(8)
        job_row.addWidget(QLabel("Job:", self), 0, Qt.AlignVCenter)
        self.job_combo = AnimatedComboBox(self)
        self.job_combo.addItem("— Seçilmedi —", "")
        for jid in JOB_KEYS:
            if jid == "ortak":   # ortak bir job değil; skill seçicide zaten görünür
                continue
            self.job_combo.addItem(JOB_LABELS[jid], jid)
        self.job_combo.setFixedWidth(130)
        self.job_combo.setToolTip("Skill seçicinin hangi job'u göstereceğini belirler.")
        job_row.addWidget(self.job_combo, 0, Qt.AlignVCenter)

        job_row.addSpacing(6)
        job_row.addWidget(QLabel("Mod:", self), 0, Qt.AlignVCenter)

        self._skill_mode = "saldiri"  # "saldiri" | "diger"
        self.mode_btn = QPushButton("Saldırı", self)
        # Yükseklik job kutusuyla aynı: sabit 24 px, temanın buton dolgusuyla
        # taşıp satırda aşağı kayıyordu.
        self.mode_btn.setFixedHeight(self.job_combo.sizeHint().height())
        self.mode_btn.setFixedWidth(70)
        self.mode_btn.setCursor(Qt.PointingHandCursor)
        self.mode_btn.setToolTip("Saldırı ve Diğer skill listeleri arasında geçiş yapar.")
        self.mode_btn.clicked.connect(self._toggle_mode)
        self._apply_mode_style()
        job_row.addWidget(self.mode_btn, 0, Qt.AlignVCenter)

        job_row.addSpacing(6)
        self.read_btn = QPushButton("Skill oku", self)
        self.read_btn.setFixedHeight(self.job_combo.sizeHint().height())
        self.read_btn.setMinimumWidth(96)
        self.read_btn.setCursor(Qt.PointingHandCursor)
        self.read_btn.clicked.connect(self._on_read_clicked)
        self._reading = False
        self._read_ready = False
        job_row.addWidget(self.read_btn, 0, Qt.AlignVCenter)
        self.refresh_skill_read_state()

        job_row.addStretch(1)
        skills_box.add_layout(job_row)

        # --- Saldırı satırları kapsayıcısı ---
        self._attack_container = QWidget(skills_box)
        _atk_vbox = QVBoxLayout(self._attack_container)
        _atk_vbox.setContentsMargins(0, 0, 0, 0)
        _atk_vbox.setSpacing(4)
        self.skills_layout = _atk_vbox
        self.skill_rows: list[SkillSlotWidget] = []
        self.add_skill_btn = self._make_add_button(self._attack_container, "attack")
        _atk_vbox.addWidget(self.add_skill_btn)
        self._ensure_rows("attack", SKILL_ROW_COUNT)
        skills_box.add(self._attack_container)

        # --- Diğer (buff) satırları kapsayıcısı ---
        self._buff_container = QWidget(skills_box)
        _buf_vbox = QVBoxLayout(self._buff_container)
        _buf_vbox.setContentsMargins(0, 0, 0, 0)
        _buf_vbox.setSpacing(4)
        _buf_sep = QLabel("Diğer Skill Sırası", self._buff_container)
        _buf_sep.setStyleSheet(
            "color: #888; font-size: 11px; font-weight: 600; "
            "letter-spacing: 0.5px; padding: 2px 0 2px 0;"
        )
        _buf_vbox.addWidget(_buf_sep)
        self.buff_layout = _buf_vbox
        self.buff_rows: list[SkillSlotWidget] = []
        self.add_buff_btn = self._make_add_button(self._buff_container, "other")
        _buf_vbox.addWidget(self.add_buff_btn)
        self._ensure_rows("other", BUFF_ROW_COUNT)
        skills_box.add(self._buff_container)
        self._buff_container.setVisible(False)  # Saldırı modu başlangıç

        root.addWidget(skills_box)

        # --- Zamanlama --------------------------------------------------
        timing_box = Card("Gecikme", self)
        self.delay_spin = QSpinBox(timing_box)
        self.delay_spin.setRange(0, 20000)
        self.delay_spin.setValue(800)
        self.delay_spin.setSuffix(" ms")
        self.delay_spin.setFixedWidth(90)
        self.delay_spin.setToolTip(
            "İki skill arasındaki temel bekleme. Rastgele tiki kapalı olsa bile "
            "otomatik olarak ±%10 doğal sapma uygulanır."
        )
        timing_box.add_layout(field_row(
            field_label("Skill aralığı", timing_box), None, self.delay_spin
        ))

        self.random_check = QCheckBox("Rastgele ekle", timing_box)
        self.random_check.setChecked(True)
        self.random_spin = QSpinBox(timing_box)
        self.random_spin.setRange(0, 20000)
        self.random_spin.setValue(ATTACK_RANDOM_MAX_DEFAULT)
        self.random_spin.setSuffix(" ms")
        self.random_spin.setFixedWidth(90)
        timing_box.add_layout(field_row(self.random_check, None, self.random_spin))
        root.addWidget(timing_box)

        # --- R / RPR / Z ------------------------------------------------
        extra_box = Card("R, RPR ve Hedef", self)
        self.r_check = QCheckBox("R atak", extra_box)
        self.r_check.setChecked(True)
        self.r_check.setToolTip(
            "Hedef varken sabit {} ms aralıklarla R basar.".format(R_ATTACK_INTERVAL_MS)
        )
        extra_box.add(self.r_check)

        self.rpr_check = QCheckBox("RPR (çekiç)", extra_box)
        self.rpr_key = ActionKeyCombo(extra_box)
        self.rpr_page = PageCombo(extra_box)
        extra_box.add_layout(field_row(
            self.rpr_check, None, self.rpr_key, self.rpr_page
        ))

        self.z_check = QCheckBox("Z bas (hedef seç)", extra_box)
        self.z_check.setChecked(True)
        self.z_check.setToolTip(
            "Kapalıyken bot hiç Z basmaz (hedefi sen seçersin); aşağıdaki "
            "Z ayarları da devre dışı kalır."
        )
        extra_box.add(self.z_check)

        self.no_z_check = QCheckBox("Mob ölmeden Z yapma", extra_box)
        extra_box.add(self.no_z_check)

        self.z_min_spin = QSpinBox(extra_box)
        self.z_min_spin.setRange(0, 20000)
        self.z_min_spin.setValue(Z_MIN_MS)
        self.z_min_spin.setSuffix(" ms")
        self.z_min_spin.setFixedWidth(90)
        self.z_min_spin.setToolTip("Z basışları arasındaki minimum bekleme süresi.")
        self.z_max_spin = QSpinBox(extra_box)
        self.z_max_spin.setRange(0, 20000)
        self.z_max_spin.setValue(Z_MAX_MS)
        self.z_max_spin.setSuffix(" ms")
        self.z_max_spin.setFixedWidth(90)
        self.z_max_spin.setToolTip("Z basışları arasındaki maksimum bekleme süresi.")
        extra_box.add_layout(field_row(
            field_label("Z aralığı", extra_box), None, self.z_min_spin, self.z_max_spin
        ))
        root.addWidget(extra_box)
        root.addStretch(1)

        # --- Sinyal bağlantıları ----------------------------------------
        for w in (self.delay_spin, self.random_spin, self.z_min_spin, self.z_max_spin):
            w.valueChanged.connect(self._on_changed)
        for w in (self.random_check, self.r_check, self.rpr_check, self.no_z_check,
                  self.z_check):
            w.toggled.connect(self._on_changed)
        self.z_check.toggled.connect(self._refresh_z_widgets)
        for w in (self.rpr_key, self.rpr_page):
            w.currentIndexChanged.connect(self._on_changed)
        self.job_combo.currentIndexChanged.connect(self._on_job_changed)

        self.header.enabledChanged.connect(self._on_toggle)
        self.header.hotkeyChanged.connect(lambda _: self.changed.emit())
        self.header.loopChanged.connect(self._on_loop)

    # ------------------------------------------------------------------ skill oku
    def _skillbar_region(self):
        try:
            return self.manager.ctx.calibration.get(CALIB_SKILL_BAR)
        except Exception:
            return None

    def refresh_skill_read_state(self):
        """Buton: skill bar okunabildiyse aktif, yoksa gri "Kalibrasyon eksik"."""
        if self._reading:
            return
        region = self._skillbar_region()
        ready = bool(region and region.saved and getattr(region, "skills_ok", False))
        self._read_ready = ready
        if ready:
            self.read_btn.setText("Skill oku")
            self.read_btn.setToolTip(
                "Oyundaki skill sayfalarını okur ve tanınan skilleri tuş + F "
                "sayfasıyla Saldırı / Diğer listelerine dizer.")
            self.read_btn.setStyleSheet(
                "QPushButton { background: #1f5f3a; color: #d8f5e3; "
                "border: 1px solid #2e8b57; border-radius: 4px; "
                "font-weight: 600; font-size: 11px; padding: 0 8px; }"
                "QPushButton:hover { background: #267347; }")
        else:
            self.read_btn.setText("Kalibrasyon eksik")
            self.read_btn.setToolTip(
                "Skill çubuğu kalibre edilmedi ya da skiller okunamadı. "
                "Tıkla: skill çubuğu çerçevesi açılır, 1. sayfanın üstüne "
                "koyup Kaydet'e bas.")
            self.read_btn.setStyleSheet(
                "QPushButton { background: #d5d8dc; color: #6c737a; "
                "border: 1px solid #b3b8bd; border-radius: 4px; "
                "font-weight: 600; font-size: 11px; padding: 0 8px; }")

    def _on_read_clicked(self):
        if self._reading:
            return
        if not getattr(self, "_read_ready", False):
            self.calibrateSkillBarRequested.emit()
            return
        region = self._skillbar_region()
        try:
            scanner = self.manager.ctx.scanner
        except Exception:
            scanner = None
        if scanner is None or region is None or not region.rect:
            QMessageBox.warning(self, "Skill oku", "Okunamadı: ekran görüntüsü yok.")
            return
        rect = region.rect
        job = self.job_combo.currentData() or ""
        self._reading = True
        self.read_btn.setEnabled(False)
        self.read_btn.setText("Okunuyor…")
        run_async(lambda: skillbar_reader.read_from_scanner(scanner, rect, job, True),
                  self._on_read_done)

    def _on_read_done(self, result):
        self._reading = False
        self.read_btn.setEnabled(True)
        self.refresh_skill_read_state()
        if not result or not result.get("ok"):
            reason = (result or {}).get("error") or "bilinmeyen hata"
            QMessageBox.warning(self, "Skill oku", "Okunamadı ({}).".format(reason))
            return
        attack, other, summary = self._arrange(result)
        if not attack and not other:
            QMessageBox.warning(self, "Skill oku", "Okunamadı (tanınan skill yok).")
            return

        job = result.get("job") or ""
        idx = self.job_combo.findData(job)
        if job and idx >= 0 and idx != self.job_combo.currentIndex():
            self.job_combo.setCurrentIndex(idx)   # satırları temizler, R ayarını günceller
        for which, rows in (("attack", attack), ("other", other)):
            minimum = SKILL_ROW_COUNT if which == "attack" else BUFF_ROW_COUNT
            self._ensure_rows(which, max(minimum, len(rows)))
            widgets = self._list_info(which)[0]
            for i, w in enumerate(widgets):
                w.blockSignals(True)
                w.set_values(rows[i] if i < len(rows) else None)
                w.blockSignals(False)
        self._on_changed()
        QMessageBox.information(
            self, "Skill oku",
            "Skiller dizildi: {} saldırı, {} diğer.\n\n{}".format(
                len(attack), len(other), summary))

    @staticmethod
    def _arrange(result):
        """Okuma sonucu -> (saldırı satırları, diğer satırları, özet metni).
        1. sayfa önce, yan sayfalar soldan sağa; aynı skill ikinci kez eklenmez."""
        from ...skills.cooldowns import get_skill_info
        from ...skills.mode_filters import get_mode_skills

        job = result.get("job") or ""
        attack_ids = {s["id"] for s in (get_mode_skills(job, "saldiri") or [])}
        pages = sorted(result.get("pages", []),
                       key=lambda p: (not p.get("primary"), p.get("dx", 0)))
        attack, other, seen, lines = [], [], set(), []
        for page in pages:
            fpage = page.get("fpage")
            label = fpage or ("1. sayfa (no okunamadı)" if page.get("primary")
                              else "yan sayfa (no okunamadı)")
            if fpage is None and not page.get("primary"):
                if page.get("skills"):
                    lines.append("{}: atlandı".format(label))
                continue          # numarası okunamayan yan sayfa: yanlış F'ye basılmasın
            names = []
            for f in page.get("skills", []):
                key = (f["job"], f["skill_id"])
                if key in seen:
                    continue
                seen.add(key)
                row = {"enabled": True, "job": f["job"], "skill_id": f["skill_id"],
                       "key": f["key"], "fpage": fpage or NO_PAGE}
                info = get_skill_info(f["name"], f["job"]) or {}
                is_attack = (f["skill_id"] in attack_ids
                             or (info.get("type") or "").lower() in _ATTACK_TYPES)
                (attack if is_attack else other).append(row)
                names.append("{} {}".format(f["key"], f["name"]))
            if names:
                lines.append("{}: {}".format(label, ", ".join(names)))
        return attack[:MAX_ROW_COUNT], other[:MAX_ROW_COUNT], "\n".join(lines)

    # ------------------------------------------------------------------ mod toggle
    def _toggle_mode(self):
        self._skill_mode = "diger" if self._skill_mode == "saldiri" else "saldiri"
        self._apply_mode_style()

    def _apply_mode_style(self):
        is_attack = self._skill_mode == "saldiri"
        if hasattr(self, "_attack_container"):
            self._attack_container.setVisible(is_attack)
            self._buff_container.setVisible(not is_attack)
        if is_attack:
            self.mode_btn.setText("Saldırı")
            self.mode_btn.setStyleSheet(
                "QPushButton { background: #7b1f1f; color: #f5c6c6; "
                "border: 1px solid #c0392b; border-radius: 4px; "
                "font-weight: 600; font-size: 11px; }"
                "QPushButton:hover { background: #9b2929; }"
            )
        else:
            self.mode_btn.setText("Diğer")
            self.mode_btn.setStyleSheet(
                "QPushButton { background: #1a3a6e; color: #bcd4f5; "
                "border: 1px solid #2471a3; border-radius: 4px; "
                "font-weight: 600; font-size: 11px; }"
                "QPushButton:hover { background: #224d8e; }"
            )

    # ------------------------------------------------------------------ skill seçici
    def _open_picker(self, slot: SkillSlotWidget):
        from ..widgets.skill_picker_dialog import SkillPickerDialog
        current_job = self.job_combo.currentData() or slot.current_job() or ""
        dlg = SkillPickerDialog(current_job=current_job, mode=self._skill_mode, parent=self)
        if dlg.exec_() == QDialog.Accepted:
            slot.assign_skill(dlg.result_job, dlg.result_id, dlg.result_name)
            # Job combosunu seçilen job ile güncelle (eğer farklıysa)
            idx = self.job_combo.findData(dlg.result_job)
            if idx >= 0 and self.job_combo.currentIndex() != idx:
                self.job_combo.blockSignals(True)
                self.job_combo.setCurrentIndex(idx)
                self.job_combo.blockSignals(False)

    def _on_job_changed(self, _):
        for row in self.skill_rows + self.buff_rows:
            row.blockSignals(True)
            row.clear_skill()
            row.blockSignals(False)
        job_id = self.job_combo.currentData() or ""
        if job_id == "okcu":
            self.r_check.setChecked(False)
            self.r_check.setEnabled(False)
            self.r_check.setToolTip("Okçuda R atak kullanılamaz.")
        else:
            self.r_check.setEnabled(True)
            self.r_check.setToolTip(
                "Hedef varken sabit {} ms aralıklarla R basar.".format(R_ATTACK_INTERVAL_MS)
            )
        self._on_changed()

    # ------------------------------------------------------------------ satırlar
    def _list_info(self, which):
        """(satır listesi, layout, ekle butonu, layout'ta ilk satırın indexi)"""
        if which == "attack":
            return self.skill_rows, self.skills_layout, self.add_skill_btn, 0
        return self.buff_rows, self.buff_layout, self.add_buff_btn, 1  # 0: başlık etiketi

    def _make_add_button(self, parent, which):
        btn = QPushButton("+ Skill ekle", parent)
        btn.setFixedHeight(24)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip("Listeye yeni bir skill satırı ekler (en fazla {}).".format(MAX_ROW_COUNT))
        btn.clicked.connect(lambda: self._add_row(which))
        return btn

    def _new_row(self, which):
        rows, layout, btn, offset = self._list_info(which)
        row = SkillSlotWidget(len(rows), btn.parentWidget())
        row.changed.connect(self._on_changed)
        row.moveUp.connect(lambda r, w=which: self._move(w, r, -1))
        row.moveDown.connect(lambda r, w=which: self._move(w, r, +1))
        row.removeRequested.connect(lambda r, w=which: self._remove_row(w, r))
        row.openPicker.connect(self._open_picker)
        layout.insertWidget(offset + len(rows), row)   # ekle butonunun üstüne
        rows.append(row)
        return row

    def _ensure_rows(self, which, count):
        rows, _, _, _ = self._list_info(which)
        count = max(1, min(MAX_ROW_COUNT, count))
        while len(rows) < count:
            self._new_row(which)
        while len(rows) > count:
            row = rows.pop()
            row.setParent(None)
            row.deleteLater()
        self._reindex(which)

    def _add_row(self, which):
        rows, _, _, _ = self._list_info(which)
        if len(rows) >= MAX_ROW_COUNT:
            return
        self._new_row(which)
        self._reindex(which)
        self._on_changed()

    def _remove_row(self, which, row):
        rows, _, _, _ = self._list_info(which)
        minimum = SKILL_ROW_COUNT if which == "attack" else BUFF_ROW_COUNT
        if len(rows) <= minimum:
            row.clear_all()          # varsayılan sayının altına inme, sadece temizle
            return
        rows.remove(row)
        row.setParent(None)
        row.deleteLater()
        self._reindex(which)
        self._on_changed()

    def _reindex(self, which):
        rows, _, btn, _ = self._list_info(which)
        for i, row in enumerate(rows):
            row.set_order(i)
        btn.setEnabled(len(rows) < MAX_ROW_COUNT)

    def _move(self, which, row, step):
        rows, layout, _, offset = self._list_info(which)
        a = rows.index(row)
        b = a + step
        if b < 0 or b >= len(rows):
            return
        rows[a], rows[b] = rows[b], rows[a]
        for i, r in enumerate(rows):
            layout.insertWidget(offset + i, r)
        self._reindex(which)
        self._on_changed()

    @staticmethod
    def _trim_saved(rows, minimum):
        """Kayıttaki sondaki boş satırları atar (eski 8 satırlık profiller)."""
        rows = list(rows or [])
        while len(rows) > minimum:
            last = rows[-1] or {}
            if last.get("skill_id") or last.get("key"):
                break
            rows.pop()
        return rows

    # ------------------------------------------------------------------ olaylar
    def _refresh_z_widgets(self, *_):
        """Z kapalıyken Z'ye bağlı ayarlar soluk (devre dışı) görünür."""
        on = self.z_check.isChecked()
        for w in (self.no_z_check, self.z_min_spin, self.z_max_spin):
            w.setEnabled(on)

    def _on_changed(self, *_):
        self.apply()
        self.changed.emit()

    def _on_toggle(self, checked):
        ok = self.manager.request_enable(MODULE_ATTACK, checked)
        if checked and not ok:
            self.header.set_checked_silently(False)
        self.changed.emit()

    def _on_loop(self, value):
        self.module.set_loop_ms(value)
        self.changed.emit()

    # ------------------------------------------------------------------ veri
    def _config(self) -> dict:
        return {
            "skills": [row.values() for row in self.skill_rows],
            "buff_skills": [row.values() for row in self.buff_rows],
            "job": self.job_combo.currentData() or "",
            "delay_ms": self.delay_spin.value(),
            "random_enabled": self.random_check.isChecked(),
            "random_max": self.random_spin.value(),
            "r_enabled": self.r_check.isChecked(),
            "rpr_enabled": self.rpr_check.isChecked(),
            "rpr_key": self.rpr_key.key(),
            "rpr_fpage": self.rpr_page.page(),
            "z_enabled": self.z_check.isChecked(),
            "no_z_until_dead": self.no_z_check.isChecked(),
            "z_min_ms": self.z_min_spin.value(),
            "z_max_ms": self.z_max_spin.value(),
        }

    def apply(self):
        self.module.set_config(self._config())

    def action_keys(self):
        keys = [row.action_key() for row in self.skill_rows if row.action_key()]
        keys += [row.action_key() for row in self.buff_rows if row.action_key()]
        if self.rpr_key.key():
            keys.append(self.rpr_key.key())
        keys.extend(["R", "Z"])
        return keys

    def to_dict(self) -> dict:
        data = self._config()
        data["enabled"] = self.header.is_checked()
        data["hotkey"] = self.header.hotkey_value()
        data["loop_ms"] = self.header.loop_ms()
        data["skill_mode"] = self._skill_mode
        return data

    def from_dict(self, data):
        data = data or {}

        # Job combo
        job = data.get("job", "")
        idx = self.job_combo.findData(job)
        self.job_combo.blockSignals(True)
        self.job_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.job_combo.blockSignals(False)

        # Skill satırları
        skills = self._trim_saved(data.get("skills"), SKILL_ROW_COUNT)
        self._ensure_rows("attack", max(SKILL_ROW_COUNT, len(skills)))
        for i, row in enumerate(self.skill_rows):
            row.blockSignals(True)
            row.set_values(skills[i] if i < len(skills) else None)
            row.blockSignals(False)

        # Buff skill satırları
        buff_skills = self._trim_saved(data.get("buff_skills"), BUFF_ROW_COUNT)
        self._ensure_rows("other", max(BUFF_ROW_COUNT, len(buff_skills)))
        for i, row in enumerate(self.buff_rows):
            row.blockSignals(True)
            row.set_values(buff_skills[i] if i < len(buff_skills) else None)
            row.blockSignals(False)

        for widget, key, default in (
            (self.delay_spin, "delay_ms", 800),
            (self.random_spin, "random_max", ATTACK_RANDOM_MAX_DEFAULT),
            (self.z_min_spin, "z_min_ms", Z_MIN_MS),
            (self.z_max_spin, "z_max_ms", Z_MAX_MS),
        ):
            widget.blockSignals(True)
            widget.setValue(int(data.get(key, default)))
            widget.blockSignals(False)

        for widget, key, default in (
            (self.random_check, "random_enabled", True),
            (self.r_check, "r_enabled", True),
            (self.rpr_check, "rpr_enabled", False),
            (self.no_z_check, "no_z_until_dead", False),
            (self.z_check, "z_enabled", True),
        ):
            widget.blockSignals(True)
            widget.setChecked(bool(data.get(key, default)))
            widget.blockSignals(False)
        self._refresh_z_widgets()

        self.rpr_page.blockSignals(True)
        self.rpr_page.set_page(data.get("rpr_fpage"))
        self.rpr_page.blockSignals(False)
        self.rpr_key.blockSignals(True)
        self.rpr_key.set_key(data.get("rpr_key", ""))
        self.rpr_key.blockSignals(False)

        saved_mode = data.get("skill_mode", "saldiri")
        self._skill_mode = saved_mode if saved_mode in ("saldiri", "diger") else "saldiri"
        self._apply_mode_style()

        self.header.set_hotkey(data.get("hotkey", ""))
        self.header.set_loop_ms(data.get("loop_ms", DEFAULT_LOOP_MS["attack"]))
        self.module.set_loop_ms(self.header.loop_ms())
        self.header.set_checked_silently(bool(data.get("enabled", False)))
        job_id = self.job_combo.currentData() or ""
        if job_id == "okcu":
            self.r_check.setChecked(False)
            self.r_check.setEnabled(False)
            self.r_check.setToolTip("Okçuda R atak kullanılamaz.")
        else:
            self.r_check.setEnabled(True)
            self.r_check.setToolTip(
                "Hedef varken sabit {} ms aralıklarla R basar.".format(R_ATTACK_INTERVAL_MS)
            )
        self.apply()

    def pending_enabled(self) -> bool:
        return self.header.is_checked()

    def set_state(self, state):
        self.header.set_state(state)

    def force_unchecked(self):
        self.header.set_checked_silently(False)
