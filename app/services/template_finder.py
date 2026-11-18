"""Çok ölçekli şablon arama (DC çerçevesi, Confirm, launcher START, ID kutusu, OTP).

Şablonlar farklı ekran ölçeklerinde alındı (ör. DC şablonları 1280x800
mantıksal görüntüden, program ise DPI farkında olduğu için oyunu 1600x1000
fiziksel piksel görüyor → ölçek 1.25). Bu yüzden birkaç ölçek denenir; bir
şablon için bulunan en iyi ölçek hatırlanır ve sonraki aramalarda ÖNCE o
denenir (yeterli skor gelirse diğerlerine bakılmaz → hızlı).
"""

import os
import sys
import threading
import time

import cv2
import numpy as np

SCALES = (1.0, 1.25, 0.8, 1.1, 0.9, 1.5, 0.75, 1.33, 0.67, 1.75, 2.0)

# Oyun penceresinden alınan şablonlar (fiziksel ölçek, ~1600 px genişlik)
GAME_TEMPLATES = {"dc_text", "dc_confirm", "login_id", "otp_text",
                  "otp_error_text", "otp_error_confirm", "notice_title",
                  "notice_confirm", "server_header", "captcha_text", "captcha_confirm",
                  "captcha_mismatch_text", "charselect_start", "queue_cancel"}
GAME_REF_WIDTH = 1600.0
GUESS_RETRY_S = 20.0


def _nearest_scales(estimate, count=3):
    """Tahmine en yakın `count` ölçek (önce en yakını)."""
    return sorted(SCALES, key=lambda s: abs(s - estimate))[:count]


def templates_dir() -> str:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "app", "templates")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "templates")


class Match:
    __slots__ = ("score", "x", "y", "w", "h", "scale")

    def __init__(self, score, x, y, w, h, scale):
        self.score, self.x, self.y, self.w, self.h, self.scale = score, x, y, w, h, scale

    def center(self):
        return self.x + self.w // 2, self.y + self.h // 2

    def point(self, ox, oy):
        """Şablon İÇİNDEKİ (orijinal ölçekte) bir noktayı kare koordinatına çevirir."""
        return self.x + int(round(ox * self.scale)), self.y + int(round(oy * self.scale))

    def __repr__(self):
        return "Match(%.3f @ %d,%d x%.2f)" % (self.score, self.x, self.y, self.scale)


class TemplateFinder:
    def __init__(self, folder=None):
        self._folder = folder or templates_dir()
        self._cache = {}
        self._resized = {}
        self._best_scale = {}
        self._width_scale = {}         # kare genişliği → son tutan ölçek
        self._guess_time = {}          # (şablon, genişlik) → son 3-ölçek denemesi
        self._lock = threading.Lock()

    def template(self, name):
        with self._lock:
            if name not in self._cache:
                path = os.path.join(self._folder, name + ".png")
                image = cv2.imread(path, cv2.IMREAD_COLOR)
                if image is None:
                    raise FileNotFoundError(path)
                self._cache[name] = image
            return self._cache[name]

    def _scaled(self, name, scale):
        key = (name, scale)
        with self._lock:
            cached = self._resized.get(key)
        if cached is not None:
            return cached
        base = self.template(name)
        image = base if scale == 1.0 else cv2.resize(
            base, None, fx=scale, fy=scale,
            interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        with self._lock:
            self._resized[key] = image
        return image

    def find(self, frame, name, threshold=0.8):
        """En iyi eşleşme (skor eşiği geçerse) ya da None."""
        if frame is None:
            return None
        if frame.ndim == 3 and frame.shape[2] == 4:
            frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        # Hızlı yol: tüm şablonlar AYNI fiziksel ölçekten alındığı için aynı
        # genişlikteki karede bir şablonun tuttuğu ölçek diğerlerine de uyar.
        # Ekranda OLMAYAN bir şablon (oyundayken OTP yazısı vb.) için 11
        # ölçeği her seferinde taramak izlemeyi çok yavaşlatıyordu: ipucu
        # varsa yalnız o denenir.
        width = frame.shape[1]
        known = self._best_scale.get((name, width))
        hint = self._width_scale.get(width)
        preferred = [s for s in (known, hint) if s]
        preferred = list(dict.fromkeys(preferred))
        # Bu genişlikte ölçek biliniyorsa tam tarama YAPILMAZ (pencere boyutu
        # değişirse genişlik de değişir → yeni genişlikte yeniden taranır).
        if name in GAME_TEMPLATES:
            # Oyun içindeyken HİÇBİR şablon görünmez → ölçek hiç öğrenilemez ve
            # her turda tam tarama yapılırdı (izleme işlemciyi yerdi). Ölçek
            # pencere genişliğinden tahmin edilir (şablonlar ~1600 px
            # istemciden). AMA oyunun giriş/OTP çerçeveleri SABİT piksel
            # boyutludur: oyun çözünürlüğü değişse de çerçeve büyümez → 1.0 her
            # zaman adaydır (1274 px pencerede tahmin 0.8 çıkıp 1.0 hiç
            # denenmiyordu, giriş ekranı görülmüyordu). Bilinen ölçek tutmazsa
            # tahminler en çok GUESS_RETRY_S'de bir yeniden denenir.
            near = list(dict.fromkeys([1.0] + _nearest_scales(width / GAME_REF_WIDTH)))
            key = (name, width)
            now = time.monotonic()
            retry = now - self._guess_time.get(key, -1e9) >= GUESS_RETRY_S
            if retry:
                self._guess_time[key] = now
            if preferred:
                order = preferred + ([s for s in near if s not in preferred] if retry else [])
            else:
                order = near if retry else near[:2]
        elif preferred:
            order = preferred
        else:
            order = list(SCALES)       # launcher vb.: nadir, tam tarama
        best = None
        for scale in order:
            tmpl = self._scaled(name, scale)
            th, tw = tmpl.shape[:2]
            if th > frame.shape[0] or tw > frame.shape[1]:
                continue
            result = cv2.matchTemplate(frame, tmpl, cv2.TM_CCOEFF_NORMED)
            # Tek renk bölgede (siyah yükleme ekranı vb.) payda 0 olur ve
            # skor inf/NaN çıkar → sahte "bulundu". Bunları eşleşme sayma.
            result = np.nan_to_num(result, nan=0.0, posinf=0.0, neginf=0.0)
            _, score, _, loc = cv2.minMaxLoc(result)
            if best is None or score > best.score:
                best = Match(float(score), loc[0], loc[1], tw, th, scale)
            if scale in preferred and score >= threshold:
                break                      # bilinen ölçek tuttu: yeter
        if best is None or best.score < threshold:
            return None
        self._best_scale[(name, width)] = best.scale
        self._width_scale[width] = best.scale
        return best
