"""Yerel CaptchaResolver HTTP servisi üzerinden captcha otomatik çözme.

Servis: http://127.0.0.1:3000  (Node.js, ONNX pin-ocr modeli).
Model : pin-ocr.onnx — 4 karakterli PIN görsellerini CPU'da okur.

Sunucu PROJEYE GÖMÜLÜ (captcha_resolver/) ve gerekince OTOMATİK başlatılır;
kullanıcının elle start.bat çalıştırması gerekmez. ensure_running() servisi
ayağa kaldırır (node server.mjs), recognize() çözümü yapar.

Kullanım:
    from . import captcha_ocr
    captcha_ocr.ensure_running()                # servis yoksa başlat
    result = captcha_ocr.recognize(crop_bgr)    # numpy BGR array
    if result is not None:
        code, confidence = result
        if confidence >= captcha_ocr.MIN_CONFIDENCE:
            # otomatik kullan
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.error

import cv2

OCR_URL = "http://127.0.0.1:3000"
HEALTH_TIMEOUT_S = 1.5
RECOGNIZE_TIMEOUT_S = 8.0
MIN_CONFIDENCE = 0.70   # bu eşiğin altında Telegram'a yönlendir
_OCR_W, _OCR_H = 256, 64
_BOUNDARY = b"----MicroCapBoundary9e2b"

START_WAIT_S = 20.0     # node server.mjs ayağa kalkana kadar beklenir
_start_lock = threading.Lock()
_proc = None            # başlatılan node süreci (tekil)


def _resolver_dir():
    """Gömülü captcha_resolver klasörü (hem kaynak hem paketlenmiş exe için)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        cand = os.path.join(base, "captcha_resolver")
        if os.path.isdir(cand):
            return cand
    here = os.path.dirname(os.path.abspath(__file__))        # app/services
    root = os.path.dirname(os.path.dirname(here))            # proje kökü
    return os.path.join(root, "captcha_resolver")


def ensure_running(wait_s=START_WAIT_S):
    """Servis ayakta değilse gömülü sunucuyu başlatır ve hazır olmasını bekler.

    Returns: True (servis hazır) / False (başlatılamadı).
    """
    global _proc
    if is_alive():
        return True
    with _start_lock:
        if is_alive():
            return True
        resolver = _resolver_dir()
        server = os.path.join(resolver, "server.mjs")
        if not os.path.isfile(server):
            return False
        if not os.path.isdir(os.path.join(resolver, "node_modules")):
            return False          # bağımlılık yok (install.bat çalıştırılmalı)
        try:
            flags = 0
            if os.name == "nt":
                flags = 0x08000000      # CREATE_NO_WINDOW (konsol açılmasın)
            _proc = subprocess.Popen(
                ["node", "server.mjs"],
                cwd=resolver,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
        except Exception:
            return False
        end = time.monotonic() + wait_s
        while time.monotonic() < end:
            if is_alive():
                return True
            if _proc.poll() is not None:     # süreç erken öldü
                return False
            time.sleep(0.5)
    return is_alive()


def stop():
    """Başlatılan node sürecini kapatır (program kapanırken)."""
    global _proc
    if _proc is not None and _proc.poll() is None:
        try:
            _proc.terminate()
        except Exception:
            pass
    _proc = None


def _multipart(image_bytes):
    return (
        b"--" + _BOUNDARY + b"\r\n"
        b'Content-Disposition: form-data; name="image"; filename="cap.png"\r\n'
        b"Content-Type: image/png\r\n\r\n"
        + image_bytes
        + b"\r\n--" + _BOUNDARY + b"--\r\n"
    )


def is_alive():
    """Servis ayakta mı? (GET /api/health → {"ready": true})"""
    try:
        req = urllib.request.Request(OCR_URL + "/api/health")
        with urllib.request.urlopen(req, timeout=HEALTH_TIMEOUT_S):
            return True
    except Exception:
        return False


def recognize(frame_bgr):
    """Captcha görüntüsünü OCR servisine gönderir.

    Parameters
    ----------
    frame_bgr : numpy.ndarray | None
        BGR kare (herhangi bir boyut); 256×64'e yeniden boyutlandırılır.

    Returns
    -------
    (code: str, confidence: float) veya None (servis yoksa / hata)
    """
    if frame_bgr is None or frame_bgr.size == 0:
        return None
    try:
        resized = cv2.resize(frame_bgr, (_OCR_W, _OCR_H),
                             interpolation=cv2.INTER_LINEAR)
        ok, buf = cv2.imencode(".png", resized)
        if not ok:
            return None
        body = _multipart(buf.tobytes())
        req = urllib.request.Request(
            OCR_URL + "/api/recognize",
            data=body,
            method="POST",
            headers={"Content-Type": "multipart/form-data; boundary="
                     + _BOUNDARY.decode()},
        )
        with urllib.request.urlopen(req, timeout=RECOGNIZE_TIMEOUT_S) as resp:
            result = json.loads(resp.read().decode())
        code = result.get("code", "")
        confidence = float(result.get("confidence", 0.0))
        if len(code) == 4 and code.isalnum() and code.isascii():
            return code, confidence
        return None
    except Exception:
        return None
