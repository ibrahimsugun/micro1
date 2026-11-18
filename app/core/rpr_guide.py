"""RPR kılıç kılavuzu: kalibrasyon çerçevesinde çizilen kılıç silueti.

Aynı görsel (app/ui/assets/rpr_guide_*.png) iki iş görür:
  * çerçevede yarı saydam hizalama kılavuzu olarak çizilir (frame_window),
  * ölçümde MASKE olarak kullanılır: yanık oranı yalnız kılıç şeklinin
    kapladığı piksellerden hesaplanır, aradaki zemin sayılmaz.

Çizim ve maske aynı yerleşimi kullanır: görsel ölçüm alanına en-boy oranı
korunarak sığdırılır ve ortalanır (fit_rect).
"""

import os
import sys

import numpy as np

from ..constants import CALIB_RPR, CALIB_RPR2, RPR_BURNT_COLOR_BGR
from . import vision

try:
    import cv2
except Exception:          # pragma: no cover - cv2 yoksa maske kullanılmaz
    cv2 = None

GUIDE_FILES = {
    CALIB_RPR: "rpr_guide_1.png",
    CALIB_RPR2: "rpr_guide_2.png",
}
MASK_ALPHA_MIN = 128       # kılavuzda bu opaklığın üstü "kılıç" sayılır
MASK_MIN_PIXELS = 10       # maske bundan küçükse tüm alan okunur


def asset_path(fname):
    """app/ui/assets altındaki paket içi görselin yolu (Nuitka/PyInstaller uyumlu)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "app", "ui", "assets", fname)
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "..", "ui", "assets", fname)


_ALPHA = {}
_MASKS = {}


def _alpha(name):
    """Kılavuzun alfa kanalı (uint8, h x w); yoksa None."""
    if name not in _ALPHA:
        alpha = None
        fname = GUIDE_FILES.get(name)
        if fname and cv2 is not None:
            img = cv2.imread(asset_path(fname), cv2.IMREAD_UNCHANGED)
            if img is not None and img.ndim == 3 and img.shape[2] == 4:
                alpha = img[:, :, 3].copy()
        _ALPHA[name] = alpha
    return _ALPHA[name]


def fit_rect(w, h, gw, gh):
    """(gw x gh) görseli (w x h) alana en-boy koruyarak sığdır, ortala.
    Dönüş: (x, y, genişlik, yükseklik)."""
    scale = min(w / float(gw), h / float(gh))
    sw = max(1, int(round(gw * scale)))
    sh = max(1, int(round(gh * scale)))
    return (w - sw) // 2, (h - sh) // 2, sw, sh


def guide_mask(name, w, h):
    """(h x w) boyutlu kılıç maskesi (bool); kılavuz yoksa None."""
    key = (name, int(w), int(h))
    if key in _MASKS:
        return _MASKS[key]
    alpha = _alpha(name)
    mask = None
    if alpha is not None and w > 2 and h > 2:
        gh, gw = alpha.shape[:2]
        x, y, sw, sh = fit_rect(w, h, gw, gh)
        scaled = cv2.resize(alpha, (sw, sh), interpolation=cv2.INTER_AREA)
        mask = np.zeros((int(h), int(w)), dtype=bool)
        mask[y:y + sh, x:x + sw] = scaled >= MASK_ALPHA_MIN
        if np.count_nonzero(mask) < MASK_MIN_PIXELS:
            mask = None
    _MASKS[key] = mask
    return mask


def burnt_ratio(img, name):
    """Kılıç şeklinin kapladığı piksellerde yanık kırmızısı oranı (0.0-1.0).

    Kılavuz/maske yoksa eskisi gibi tüm alana bakılır.
    """
    if img is None or img.size == 0:
        return 0.0
    band = vision.hsv_band_mask(img, RPR_BURNT_COLOR_BGR)
    if band is None or band.size == 0:
        return 0.0
    mask = guide_mask(name, img.shape[1], img.shape[0])
    if mask is None:
        return float(np.count_nonzero(band)) / float(band.size)
    return float(np.count_nonzero(band & mask)) / float(np.count_nonzero(mask))
