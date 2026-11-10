"""Yerel CaptchaResolver HTTP servisi üzerinden captcha otomatik çözme.

Servis: http://127.0.0.1:3000  (Node.js, start.bat ile başlatılır)
Model : pin-ocr.onnx — 4 karakterli PIN görsellerini CPU'da okur, %85 başarı.

Kullanım:
    from . import captcha_ocr
    result = captcha_ocr.recognize(crop_bgr)   # numpy BGR array
    if result is not None:
        code, confidence = result
        if confidence >= captcha_ocr.MIN_CONFIDENCE:
            # otomatik kullan
"""

import json
import urllib.request
import urllib.error

import cv2

OCR_URL = "http://127.0.0.1:3000"
HEALTH_TIMEOUT_S = 1.5
RECOGNIZE_TIMEOUT_S = 8.0
MIN_CONFIDENCE = 0.70   # bu eşiğin altında Telegram'a yönlendir
_OCR_W, _OCR_H = 256, 64
_BOUNDARY = b"----MicroCapBoundary9e2b"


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
