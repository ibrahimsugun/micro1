"""Sürüklenebilir / boyutlandırılabilir kalibrasyon çerçevesi.

Tasarım:
  * Üstte ince başlık şeridi: bölge adı + canlı okuma + Kaydet.
  * Ölçüm alanı 2 px renkli kenarlıkla çevrili; içi hafif tonlu.
  * Boyutlandırma köşe tutamağıyla değil, KENARLARDAN ve KÖŞELERDEN sürükleyerek
    yapılır (kenara 6 px yaklaşınca imleç değişir) — küçük tutamağı yakalamaya
    çalışmaktan çok daha kolay.

Pencere WDA_EXCLUDEFROMCAPTURE ile ekran yakalamadan çıkarıldığı için içindeki
ton ölçümü bozmaz; çıkarılamazsa iç alan tamamen saydama düşer.
"""

import math
import os
import sys

from PyQt5.QtCore import QPoint, QPointF, QRect, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QPainter, QPen, QPixmap, QPolygonF
from PyQt5.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..constants import (
    CALIB_COLORS,
    CALIB_LABELS,
    CALIB_PARTY,
    CALIB_RPR,
    CALIB_RPR2,
    CALIB_SKILL_BAR,
    PARTY_CALIB_ROWS,
)
from ..core import rpr_guide
from ..services.capture_shield import exclude_from_capture

BORDER_PX = 2
BODY_TINT_ALPHA = 14     # iç tül: görünür kalsın ama altındaki barı gizlemesin
HEADER_H = 26
GRIP = 6                 # kenara bu kadar yaklaşınca boyutlandırma başlar
MIN_BODY_W = 24
MIN_BODY_H = 12
MIN_HORZ_W = 70          # yatay çerçevenin alt sınırı (Kaydet sığsın). Gerçek alt
#                          sınırı yerleşim belirler: başlık etiketleri tam metin
#                          genişliğinin altına inmez (Ignored kaldırıldı), yani
#                          yazı daima okunur; okuması boş olan (parti) daha daralır.
FOOT_H = 46              # dikey çerçevede (skill bar) alttaki bilgi şeridi yüksekliği
VERT_DEFAULT_BODY = (38, 457)   # fiziksel px: oyundaki 10 slotluk dikey skill bar (kullanıcı ölçümü)
MIN_RPR_W = 24           # RPR çerçevesinin en dar hali (✓ düğmesi sığsın)
MIN_VERT_W = 40         # dikey çerçevenin en dar hali ("Kaydet" sığsın)
VERTICAL_REGIONS = {CALIB_SKILL_BAR}   # oyunda dikey duran barlar
# Ölçüm alanını eşit hücrelere bölen kılavuz çizgileri: kullanıcı her
# hücreyi bir slota / bir üyeye oturtarak çerçeveyi hizalar.
DIVISIONS = {CALIB_SKILL_BAR: 10, CALIB_PARTY: PARTY_CALIB_ROWS}
# RPR çerçevelerinde ölçüm alanına, oyundaki kılıcın BİREBİR silueti kılavuz
# olarak çizilir (app/ui/assets/rpr_guide_*.png — kullanıcının verdiği kalıp).
# Değer: (asset adı, polygon-fallback için ayna). Pencere yakalamadan çıkık
# olduğundan bu kılavuz ölçümü ETKİLEMEZ (altındaki gerçek kırmızı okunur).
GUIDES = {
    CALIB_RPR: ("rpr_guide_1.png", False),
    CALIB_RPR2: ("rpr_guide_2.png", True),
}


def _asset(name):
    """app/ui/assets altındaki paket içi görselin yolu (Nuitka/PyInstaller uyumlu)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "app", "ui", "assets", name)
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "..", "ui", "assets", name)


_GUIDE_CACHE = {}


def _guide_pixmap(name):
    """Kılavuz görselini (bir kez) yükler; bulunamazsa None."""
    if name not in _GUIDE_CACHE:
        pm = QPixmap(_asset(name))
        _GUIDE_CACHE[name] = pm if not pm.isNull() else None
    return _GUIDE_CACHE[name]


class _BodyFrame(QFrame):
    """Ölçüm alanı: kesikli kenarlık + yatay bölme çizgileri / kılıç kılavuzu.

    Çizgiler beyaz konturlu çizilir ki çimen, koyu çerçeve ya da ikon
    üstünde de görünsün. Pencere yakalamadan çıkarıldığı için ölçümü
    etkilemez.
    """

    def __init__(self, color, divisions, guide=None, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._divisions = int(divisions or 0)
        self._guide = guide or ""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._divisions < 2 and not self._guide:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self._divisions >= 2:
            top = BORDER_PX
            height = self.height() - 2 * BORDER_PX
            left, right = BORDER_PX + 1, self.width() - BORDER_PX - 2
            for pen in (QPen(QColor(255, 255, 255, 200), 3), QPen(self._color, 1)):
                painter.setPen(pen)
                for i in range(1, self._divisions):
                    y = top + int(round(height * i / float(self._divisions)))
                    painter.drawLine(left, y, right, y)
        if self._guide:
            fname, mirror = self._guide
            pm = _guide_pixmap(fname)
            if pm is not None:
                self._draw_guide_pixmap(painter, pm)
            else:
                self._draw_sword(painter, mirror)
        painter.end()

    def _draw_guide_pixmap(self, painter, pm):
        """Kılıç kılavuz görselini ölçüm alanına, en-boy koruyarak ortalanmış
        ve yarı saydam çizer. Yerleşim ölçüm maskesiyle (rpr_guide.fit_rect)
        BİREBİR aynıdır: okunan alan tam olarak çizilen kılıç şeklidir."""
        m = BORDER_PX
        w = self.width() - 2 * m
        h = self.height() - 2 * m
        if w < 6 or h < 6:
            return
        gx, gy, sw, sh = rpr_guide.fit_rect(w, h, pm.width(), pm.height())
        scaled = pm.scaled(sw, sh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        x = m + gx
        y = m + gy
        painter.save()
        painter.setOpacity(0.5)
        painter.drawPixmap(x, y, scaled)
        painter.restore()

    def _draw_sword(self, painter, mirror):
        """Ölçüm alanına soluk bir kılıç siluet kılavuzu çizer (yalnız hizalama
        için). Çapraz blade + crossguard + pommel; beyaz kontur + renkli çekirdek
        sayesinde her zeminde görünür."""
        m = BORDER_PX + 3
        w = self.width() - 2 * m
        h = self.height() - 2 * m
        if w < 8 or h < 8:
            return
        span = float(min(w, h))
        if mirror:                       # uç SOL-ALT, kabza SAĞ-ÜST
            hilt = QPointF(m + w * 0.80, m + h * 0.20)
            tip = QPointF(m + w * 0.20, m + h * 0.80)
        else:                            # uç SAĞ-ALT, kabza SOL-ÜST
            hilt = QPointF(m + w * 0.20, m + h * 0.20)
            tip = QPointF(m + w * 0.80, m + h * 0.80)
        dx, dy = tip.x() - hilt.x(), tip.y() - hilt.y()
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length        # blade yönü (birim)
        px, py = -uy, ux                          # dik yön (birim)
        hw = span * 0.06                          # blade yarı-genişliği
        gl = span * 0.22                          # crossguard yarı-uzunluğu
        pre = QPointF(tip.x() - ux * span * 0.16, tip.y() - uy * span * 0.16)
        blade = QPolygonF([
            QPointF(hilt.x() + px * hw, hilt.y() + py * hw),
            QPointF(pre.x() + px * hw, pre.y() + py * hw),
            QPointF(tip.x(), tip.y()),
            QPointF(pre.x() - px * hw, pre.y() - py * hw),
            QPointF(hilt.x() - px * hw, hilt.y() - py * hw),
        ])
        col = QColor(self._color)
        fill = QColor(col)
        fill.setAlpha(70)
        painter.setPen(QPen(QColor(255, 255, 255, 230), 2))
        painter.setBrush(QBrush(fill))
        painter.drawPolygon(blade)
        # crossguard: önce beyaz kontur, üstüne renkli çekirdek
        g0 = QPointF(hilt.x() + px * gl, hilt.y() + py * gl)
        g1 = QPointF(hilt.x() - px * gl, hilt.y() - py * gl)
        painter.setPen(QPen(QColor(255, 255, 255, 230), max(3.0, span * 0.09)))
        painter.drawLine(g0, g1)
        painter.setPen(QPen(col, max(1.0, span * 0.05)))
        painter.drawLine(g0, g1)
        # pommel: kabzanın arkasında küçük daire
        pom = QPointF(hilt.x() - ux * span * 0.10, hilt.y() - uy * span * 0.10)
        pr = span * 0.05
        painter.setPen(QPen(QColor(255, 255, 255, 230), 2))
        painter.setBrush(QBrush(fill))
        painter.drawEllipse(pom, pr, pr)

# Kenar/köşe -> imleç
_CURSORS = {
    (True, False, False, False): Qt.SizeHorCursor,    # sol
    (False, True, False, False): Qt.SizeHorCursor,    # sağ
    (False, False, True, False): Qt.SizeVerCursor,    # üst
    (False, False, False, True): Qt.SizeVerCursor,    # alt
    (True, False, True, False): Qt.SizeFDiagCursor,   # sol-üst
    (False, True, False, True): Qt.SizeFDiagCursor,   # sağ-alt
    (False, True, True, False): Qt.SizeBDiagCursor,   # sağ-üst
    (True, False, False, True): Qt.SizeBDiagCursor,   # sol-alt
}


class FrameWindow(QWidget):
    saveRequested = pyqtSignal(str)      # bölge adı
    closed = pyqtSignal(str)

    def __init__(self, name, initial_rect=None, parent=None):
        super().__init__(parent)
        self.name = name
        self.color = CALIB_COLORS.get(name, "#333333")
        self._drag_origin = None
        self._resize_edges = None
        self._resize_start = None
        self._shielded = False
        # Dikey bölgelerde bilgi şeridi ölçüm alanının ALTINDA, onunla aynı
        # genişlikte durur; ölçüm alanı dar ve uzun kalabilir.
        self.vertical = name in VERTICAL_REGIONS
        # RPR: oyundaki kılıç küçük; çerçeve kılıç boyuna inebilsin diye başlık
        # sıkıştırılır (başlık yazısı gizli, okuma kırpılır, Kaydet = ✓).
        self.compact = name in GUIDES

        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setWindowTitle(CALIB_LABELS.get(name, name))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- başlık şeridi -------------------------------------------------
        self.header = QWidget(self)
        self.header.setMouseTracking(True)
        if self.vertical:
            self.header.setFixedHeight(FOOT_H)
            radius = "border-bottom-left-radius: 5px; border-bottom-right-radius: 5px;"
            header_layout = QVBoxLayout(self.header)
            header_layout.setContentsMargins(2, 3, 2, 3)
            header_layout.setSpacing(2)
        else:
            self.header.setFixedHeight(HEADER_H)
            radius = "border-top-left-radius: 5px; border-top-right-radius: 5px;"
            header_layout = QHBoxLayout(self.header)
            if self.compact:
                header_layout.setContentsMargins(2, 0, 2, 0)
                header_layout.setSpacing(2)
            else:
                header_layout.setContentsMargins(8, 0, 4, 0)
                header_layout.setSpacing(8)
        self.header.setStyleSheet(
            "background-color: {}; color: white;{}".format(self.color, radius)
        )

        short = CALIB_LABELS.get(name, name).split(" (")[0]
        if self.vertical:
            short = short.split()[0]          # dar şerit: "Skill"
        fs = 10 if self.vertical else 11
        self.title_label = QLabel(short, self.header)
        self.title_label.setStyleSheet(
            "color: white; font-weight: 700; font-size: {}px; background: transparent;".format(fs)
        )
        self.title_label.setToolTip(CALIB_LABELS.get(name, name))
        if self.vertical:
            self.title_label.setAlignment(Qt.AlignHCenter)
        header_layout.addWidget(self.title_label)
        if self.compact:
            self.title_label.hide()

        self.reading_label = QLabel("—", self.header)
        self.reading_label.setStyleSheet(
            "color: rgba(255,255,255,220); font-size: {}px; background: transparent;".format(fs)
        )
        self.reading_label.setToolTip(
            "Çerçeve içindeki alandan şu an okunan değer. Kaydetmeden önce "
            "doğru okuduğundan emin ol."
        )
        if self.vertical:
            self.reading_label.setAlignment(Qt.AlignHCenter)
        if self.compact:
            # Dar çerçevede yazı kırpılır, genişliği çerçeveyi büyütmez.
            self.reading_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        header_layout.addWidget(self.reading_label)
        if not self.vertical:
            header_layout.addStretch(1)

        self.save_button = QPushButton("Kaydet", self.header)
        self.save_button.setFixedHeight(HEADER_H - 8)
        self.save_button.setCursor(Qt.PointingHandCursor)
        self.save_button.setStyleSheet(
            "QPushButton {{ background: rgba(255,255,255,235); color: #1e2430;"
            "border: none; border-radius: 4px; padding: 1px {}px;"
            "font-size: {}px; font-weight: 600; }}"
            "QPushButton:hover {{ background: #ffffff; }}"
            .format(2 if (self.vertical or self.compact) else 10, fs)
        )
        if self.compact:
            self.save_button.setText("✓")
            self.save_button.setFixedWidth(20)
        self.save_button.setToolTip(
            "Bu çerçeveyi kaydeder: bölge, referans renk ve doluluk oranı "
            "örneklenir."
        )
        self.save_button.clicked.connect(lambda: self.saveRequested.emit(self.name))
        header_layout.addWidget(self.save_button)
        if not self.vertical:
            root.addWidget(self.header)

        # --- ölçüm alanı ---------------------------------------------------
        self.body = _BodyFrame(self.color, DIVISIONS.get(name, 0), GUIDES.get(name), self)
        self.body.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        tint = QColor(self.color)
        # Kenarlık KESİKLİ ve iç tül ince: çerçeve, altındaki barın hemen
        # dışındaki pikselleri kapatmasın — hizalama oraya bakılarak yapılıyor.
        # (Ölçümü etkilemez; pencere WDA_EXCLUDEFROMCAPTURE ile yakalamadan
        # çıkarılmış durumda.)
        self.body.setStyleSheet(
            "border: {}px dashed {};"
            "background-color: rgba({}, {}, {}, {});".format(
                BORDER_PX, self.color, tint.red(), tint.green(), tint.blue(),
                BODY_TINT_ALPHA,
            )
        )
        self.body.setMinimumSize(MIN_BODY_W, MIN_BODY_H)
        root.addWidget(self.body, 1)
        if self.vertical:
            root.addWidget(self.header)     # bilgi şeridi okunan alanın altında

        if self.vertical:
            self.setMinimumSize(MIN_VERT_W, FOOT_H + MIN_BODY_H)
        elif self.compact:
            self.setMinimumSize(MIN_RPR_W, HEADER_H + MIN_BODY_H)
        else:
            self.setMinimumSize(MIN_HORZ_W, HEADER_H + MIN_BODY_H)
        # Gösterilmeden önce ekran ölçeği (DPI) yanlış bilinebilir; kayıtlı
        # dikdörtgen ilk gösterimde doğru ölçekle bir kez daha uygulanır.
        self._initial_rect = initial_rect
        if initial_rect:
            self.apply_body_rect(initial_rect)
        elif self.vertical:
            ratio = self._ratio() or 1.0
            w, h = VERT_DEFAULT_BODY
            self.resize(
                max(MIN_VERT_W, int(round(w / ratio)) + 2 * BORDER_PX),
                int(round(h / ratio)) + 2 * BORDER_PX + FOOT_H,
            )
        else:
            self.resize(180, HEADER_H + 30)
        if self._guide_aspect():
            # RPR: açılışta (eski kayıt / varsayılan boyut) oranı kılavuza oturt.
            self.setGeometry(self._fit_aspect(self.geometry(), False, False, True))

    # ------------------------------------------------------------------ en-boy (RPR)
    def _guide_aspect(self):
        """RPR çerçevesinde kılavuz görselin en/boy oranı; değilse None."""
        guide = GUIDES.get(self.name)
        if not guide:
            return None
        pm = _guide_pixmap(guide[0])
        if pm is None or pm.height() <= 0:
            return None
        return pm.width() / float(pm.height())

    def _fit_aspect(self, geo, keep_right, keep_bottom, width_driven):
        """Ölçüm alanını (kenarlık içi) kılavuzun en-boy oranına getirir.
        width_driven: genişlik esas alınır, yükseklik hesaplanır (aksi tersi).
        keep_right / keep_bottom: o kenar sabit kalır (sol/üst kenardan çekiliyor)."""
        aspect = self._guide_aspect()
        if not aspect:
            return geo
        extra_h = HEADER_H + 2 * BORDER_PX
        inner_w = geo.width() - 2 * BORDER_PX
        inner_h = geo.height() - extra_h
        if width_driven:
            inner_h = int(round(inner_w / aspect))
        else:
            inner_w = int(round(inner_h * aspect))
        new_w = inner_w + 2 * BORDER_PX
        if new_w < self.minimumWidth():     # Kaydet sığsın: alt sınırdan hesapla
            new_w = self.minimumWidth()
            inner_h = int(round((new_w - 2 * BORDER_PX) / aspect))
        new_h = max(self.minimumHeight(), inner_h + extra_h)
        out = QRect(geo)
        if keep_right:
            out.setLeft(geo.right() - new_w + 1)
        else:
            out.setWidth(new_w)
        if keep_bottom:
            out.setTop(geo.bottom() - new_h + 1)
        else:
            out.setHeight(new_h)
        return out

    # ------------------------------------------------------------------ ölçüm
    def _ratio(self) -> float:
        try:
            return float(self.devicePixelRatioF())
        except Exception:
            return 1.0

    def capture_rect(self):
        """Ölçülecek FİZİKSEL piksel dikdörtgeni (kenarlık dışarıda bırakılır)."""
        ratio = self._ratio()
        top_left = self.body.mapToGlobal(QPoint(BORDER_PX, BORDER_PX))
        width = max(1, self.body.width() - 2 * BORDER_PX)
        height = max(1, self.body.height() - 2 * BORDER_PX)
        return (
            int(round(top_left.x() * ratio)),
            int(round(top_left.y() * ratio)),
            int(round(width * ratio)),
            int(round(height * ratio)),
        )

    def apply_body_rect(self, rect):
        """Fiziksel piksel dikdörtgenini pencere geometrisine geri çevirir."""
        ratio = self._ratio() or 1.0
        x, y, w, h = (float(v) for v in rect)
        if self.vertical:
            self.resize(
                max(MIN_VERT_W, int(round(w / ratio)) + 2 * BORDER_PX),
                int(round(h / ratio)) + 2 * BORDER_PX + FOOT_H,
            )
            self.move(
                int(round(x / ratio)) - BORDER_PX,
                int(round(y / ratio)) - BORDER_PX,
            )
            return
        # Alt sınır pencerenin KENDİ sınırı (RPR'de MIN_RPR_W); sabit MIN_HORZ_W
        # küçük RPR kayıtlarını açılışta 70 px'e şişiriyordu.
        self.resize(
            max(self.minimumWidth(), int(round(w / ratio)) + 2 * BORDER_PX),
            HEADER_H + int(round(h / ratio)) + 2 * BORDER_PX,
        )
        if self._guide_aspect():
            self.setGeometry(self._fit_aspect(self.geometry(), False, False, True))
        self.move(
            int(round(x / ratio)) - BORDER_PX,
            int(round(y / ratio)) - BORDER_PX - HEADER_H,
        )

    def set_reading(self, text):
        self.reading_label.setText(text)

    # ------------------------------------------------------------------ olaylar
    def showEvent(self, event):
        super().showEvent(event)
        if self._initial_rect:
            rect, self._initial_rect = self._initial_rect, None
            self.apply_body_rect(rect)       # artık gerçek DPI ölçeği biliniyor
        if not self._shielded:
            self._shielded = exclude_from_capture(self)
            if not self._shielded:
                # Yakalamadan gizlenemedi: iç tonu kaldır ki ölçüm bozulmasın.
                self.body.setStyleSheet(
                    "border: {}px dashed {}; background-color: rgba(0,0,0,0);"
                    .format(BORDER_PX, self.color)
                )

    def _edges_at(self, pos):
        """İmlecin hangi kenar/köşede olduğunu döndürür (sol, sağ, üst, alt)."""
        return (
            pos.x() <= GRIP,
            pos.x() >= self.width() - GRIP,
            pos.y() <= GRIP,
            pos.y() >= self.height() - GRIP,
        )

    def _update_cursor(self, pos):
        edges = self._edges_at(pos)
        cursor = _CURSORS.get(edges)
        self.setCursor(cursor if cursor else Qt.SizeAllCursor)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        edges = self._edges_at(event.pos())
        if any(edges):
            self._resize_edges = edges
            self._resize_start = (event.globalPos(), self.geometry())
        else:
            self._drag_origin = event.globalPos() - self.frameGeometry().topLeft()
        event.accept()

    def mouseMoveEvent(self, event):
        if self._resize_edges and event.buttons() & Qt.LeftButton:
            self._resize_to(event.globalPos())
        elif self._drag_origin is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_origin)
        else:
            self._update_cursor(event.pos())
        event.accept()

    def _resize_to(self, global_pos):
        left, right, top, bottom = self._resize_edges
        start_pos, start_geo = self._resize_start
        delta = global_pos - start_pos
        geo = QRect(start_geo)
        if left:
            geo.setLeft(min(start_geo.left() + delta.x(),
                            start_geo.right() - self.minimumWidth()))
        if right:
            geo.setRight(max(start_geo.right() + delta.x(),
                             start_geo.left() + self.minimumWidth()))
        if top:
            geo.setTop(min(start_geo.top() + delta.y(),
                           start_geo.bottom() - self.minimumHeight()))
        if bottom:
            geo.setBottom(max(start_geo.bottom() + delta.y(),
                              start_geo.top() + self.minimumHeight()))
        if self._guide_aspect():
            # Yalnız RPR: en-boy oranı korunur. Yan kenar/köşe -> genişlik
            # esas; yalnız üst/alt kenar -> yükseklik esas.
            geo = self._fit_aspect(geo, left, top, bool(left or right))
        self.setGeometry(geo)

    def mouseReleaseEvent(self, event):
        self._drag_origin = None
        self._resize_edges = None
        self._resize_start = None
        event.accept()

    def leaveEvent(self, event):
        self.unsetCursor()
        super().leaveEvent(event)

    def closeEvent(self, event):
        self.closed.emit(self.name)
        super().closeEvent(event)
