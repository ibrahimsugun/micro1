"""Windows'un yerleşik OCR motoruyla (Windows.Media.Ocr) arayüz yazısı okuma.

Yalnız oyunun NORMAL arayüz yazıları için (ör. karakter seçim ekranındaki
karakter adı). Ek paket gerekmez: Windows 10/11 ile gelen motor, PowerShell
üzerinden çağrılır (win_ocr.ps1). Bir okuma ~0,4 sn sürer.
"""

import os
import subprocess
import sys
import tempfile

import cv2

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "win_ocr.ps1")
if getattr(sys, "_MEIPASS", None):
    SCRIPT = os.path.join(sys._MEIPASS, "app", "services", "win_ocr.ps1")

CREATE_NO_WINDOW = 0x08000000


def read_text(image, upscale=3, timeout=20.0) -> str:
    """BGR görüntüdeki yazıyı döndürür ('' = okunamadı). Küçük yazı için büyütülür."""
    if image is None or not image.size:
        return ""
    big = cv2.resize(image, None, fx=upscale, fy=upscale, interpolation=cv2.INTER_CUBIC)
    handle, path = tempfile.mkstemp(suffix=".png", prefix="ko_ocr_")
    os.close(handle)
    try:
        cv2.imwrite(path, big)
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NoLogo", "-NonInteractive",
             "-ExecutionPolicy", "Bypass", "-File", SCRIPT, path],
            capture_output=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return result.stdout.decode("utf-8", "replace").strip()
    except Exception:
        return ""
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def normalize_name(text) -> str:
    """Karşılaştırma için: boşluk/noktalama atılır, büyük-küçük harf yok sayılır."""
    return "".join(ch for ch in (text or "") if ch.isalnum()).casefold()
