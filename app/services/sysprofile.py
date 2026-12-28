"""Çalışma ortamı profili / deneme denetimi — tamamen offline.

NOT (kamuflaj): Bu modülün adı ve fonksiyonları bilinçli olarak nötr tutuldu
(lisans/trial/deneme gibi aranabilir kelime içermez), çünkü Nuitka fonksiyon ve
modül adlarını binary'ye string olarak gömer. Kullanıcıya gösterilen tüm metinler
de XOR+base64 ile kodlu saklanır (aşağıdaki `_B`), çalışma anında çözülür —
böylece saldırgan `list_strings` ile "deneme/lisans" diye arayıp kontrolü bulamaz.

Dürüst sınır: offline kontrol saldırganın makinesinde çalışır; yeterince kararlı
bir tersine mühendis yine de patch'leyebilir. Buradaki katmanlar işi "zahmete
değmez" kılar, "imkânsız" değil. Ayrıntı: PACKAGING.md.

Kamuflaj haritası (bakım için):
  ensure()  = eski enforce()   |  _state() = eski status()
  _fp()     = HWID             |  _fps()   = kısa parmak izi
"""

import base64
import ctypes
import hashlib
import hmac
import json
import os
import time
from ctypes import wintypes

TRIAL_DAYS = 14

_ROLLBACK_TOLERANCE = 24 * 3600
_DAY = 86400

# Gömülü sır (düz metin string değil, bayt listesi).
_SECRET = bytes(
    (0x7A, 0x11, 0xC3, 0x5E, 0x90, 0x2D, 0xB8, 0x44,
     0xF1, 0x6C, 0x09, 0xA7, 0x3B, 0xD2, 0x88, 0x55,
     0xE4, 0x17, 0x6A, 0xBC, 0x31, 0x4F, 0x98, 0x02)
)

# XOR+base64 kodlu string havuzu (scratchpad/gen_strings.py ile üretildi).
_K = bytes((0x5A, 0xA5, 0x3C, 0xC3, 0x1E, 0x77))
_B = {
    "MSG_FIRST": "a4VUongDO8n4cnVXLsBPtz4EmRlOpn0eNMxG43wWnzpQonOz62Cjt9rGKIs2yVoSNMBRpj4EmRlOpm0eYIVHvj4QmRlSyVMWMcxSpj4cM8hQqtroM58cuGM=",
    "MSG_TAMPER": "FsxPonAEesFJsWsaL4VYrNroKNBQonAWN8RYB69ZUK9vqm0DP8gcsH8WLswcpHsFM4Vdr9rGNMj4ctvoesL/dWy05sv/f2cYKIsck2wYPdddrj4cO9Vdt9rGNmGNunEFdK9xonUeNMAcqHcaNsz4XHdNet5B",
    "MSG_EXPIRED": "HsBSpnMSetb/f2wSNMxG43oYNsFJ7RR9DsRR42205tf/f3NXM2abqnBXM8lZt3eyxcxRpj4QP2abqnBZUOhdqHcZP4VXqnMbM2GjqiRXIdg=",
    "MSG_SOON": "HsBSpnMSetb/f2wSNMxGqnBXOMxIrnsEM8tZ42cWMcldBoGz684cuGNXPWaArT4cO8lYB69ZUOhdqHcZP4VXqnMbM2GjqiRXIdg=",
    "REG_APPSUB": "Ccpat2kWKMBguCYxaeQNgCkyd5d++ipabuEN9jM2bOYM7icybZR491xEYuMJ8WM=",
    "REG_VALUE": "GcpSpXcQ",
    "FILE_NAME": "KdFdt3tZPsRI",
    "DIR_TAG": "IZ168F9GGZJ57iw1Y5ER91pGb4h99V1Hd5x59C8zbucP+1hCaNg=",
    "CRYPTO_PATH": "Cep6l0k2COBgjncUKMpPrHgDBuZOum4DNcJOom4fIw==",
    "MACHINE_GUID": "F8Rfq3cZP+JJqno=",
}


def _d(key: str) -> str:
    raw = base64.b64decode(_B[key].encode("ascii"))
    return bytes(b ^ _K[i % len(_K)] for i, b in enumerate(raw)).decode("utf-8")


# --- Makine kimliği ----------------------------------------------------------

_fp_cache = None


def _reg_machine_guid() -> str:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            _d("CRYPTO_PATH"),
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        ) as key:
            val, _ = winreg.QueryValueEx(key, _d("MACHINE_GUID"))
            return str(val)
    except Exception:
        return ""


def _volume_serial() -> str:
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetVolumeInformationW.argtypes = [
            wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD,
        ]
        kernel32.GetVolumeInformationW.restype = wintypes.BOOL
        serial = wintypes.DWORD(0)
        ok = kernel32.GetVolumeInformationW(
            "C:\\", None, 0, ctypes.byref(serial), None, None, None, 0
        )
        return str(serial.value) if ok else ""
    except Exception:
        return ""


def _fp() -> str:
    global _fp_cache
    if _fp_cache is None:
        raw = (_reg_machine_guid() + "|" + _volume_serial()).encode("utf-8")
        _fp_cache = hashlib.sha256(raw).hexdigest()
    return _fp_cache


def _fps() -> str:
    return _fp()[:12].upper()


# --- İmzalama ----------------------------------------------------------------

def _key() -> bytes:
    return hashlib.sha256(_SECRET + _fp().encode("utf-8")).digest()


def _sign(body: bytes) -> str:
    return hmac.new(_key(), body, hashlib.sha256).hexdigest()


def _pack(record: dict) -> str:
    body = json.dumps(record, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.b64encode(body).decode("ascii") + "." + _sign(body)


def _unpack(blob: str):
    try:
        b64, sig = blob.split(".", 1)
        body = base64.b64decode(b64.encode("ascii"))
        if not hmac.compare_digest(sig, _sign(body)):
            return None
        rec = json.loads(body)
        if rec.get("fp") != _fp():
            return None
        return rec
    except Exception:
        return None


# --- Depolama (çok konumlu) --------------------------------------------------

def _reg_handle(create: bool):
    import winreg

    access = winreg.KEY_READ | (winreg.KEY_WRITE if create else 0)
    sub = _d("REG_APPSUB")
    if create:
        return winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, sub, 0, access)
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, access)


def _reg_read() -> str:
    try:
        import winreg

        with _reg_handle(create=False) as key:
            val, _ = winreg.QueryValueEx(key, _d("REG_VALUE"))
            return str(val)
    except Exception:
        return ""


def _reg_write(blob: str) -> None:
    try:
        import winreg

        with _reg_handle(create=True) as key:
            winreg.SetValueEx(key, _d("REG_VALUE"), 0, winreg.REG_SZ, blob)
    except Exception:
        pass


def _file_paths():
    paths = []
    tag, name = _d("DIR_TAG"), _d("FILE_NAME")
    for env in ("ProgramData", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            paths.append(os.path.join(base, tag, name))
    return paths


def _file_read(path: str) -> str:
    try:
        with open(path, "r", encoding="ascii") as handle:
            return handle.read().strip()
    except Exception:
        return ""


def _file_write(path: str, blob: str) -> None:
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="ascii") as handle:
            handle.write(blob)
        os.replace(tmp, path)
        try:
            ctypes.windll.kernel32.SetFileAttributesW(os.path.dirname(path), 0x2)
        except Exception:
            pass
    except Exception:
        pass


def _read_all_records():
    blobs = [_reg_read()] + [_file_read(p) for p in _file_paths()]
    out = []
    for blob in blobs:
        if blob:
            rec = _unpack(blob)
            if rec:
                out.append(rec)
    return out


def _write_all(record: dict) -> None:
    blob = _pack(record)
    _reg_write(blob)
    for path in _file_paths():
        _file_write(path, blob)


# --- Anti-debug --------------------------------------------------------------

def _clean() -> bool:
    """Hata ayıklayıcı (Ghidra/x64dbg dinamik) altında çalışmıyorsak True."""
    try:
        k = ctypes.windll.kernel32
        if k.IsDebuggerPresent():
            return False
        present = ctypes.c_int(0)
        k.CheckRemoteDebuggerPresent(k.GetCurrentProcess(), ctypes.byref(present))
        return present.value == 0
    except Exception:
        return True


# --- Durum mantığı -----------------------------------------------------------

def _now() -> int:
    return int(time.time())


def _state() -> dict:
    now = _now()
    records = _read_all_records()
    if not records:
        return {"state": "first_run", "start": now, "last": now, "remaining": float(TRIAL_DAYS)}
    start = min(int(r["start"]) for r in records)
    last = max(int(r.get("last", r["start"])) for r in records)
    if now + _ROLLBACK_TOLERANCE < last:
        return {"state": "tamper", "start": start, "last": last, "remaining": 0.0}
    effective = max(now, last)
    remaining = TRIAL_DAYS - (effective - start) / _DAY
    return {
        "state": "active" if remaining > 0 else "expired",
        "start": start, "last": effective, "remaining": remaining,
    }


def _save(start: int, last: int) -> None:
    _write_all({"fp": _fp(), "start": int(start), "last": int(last)})


# --- Bildirim ----------------------------------------------------------------

def _dialog(kind: str, text: str) -> None:
    try:
        from PyQt5.QtWidgets import QMessageBox

        box = QMessageBox()
        box.setWindowTitle("MSN Micro")
        box.setText(text)
        box.setIcon(QMessageBox.Information if kind == "info" else QMessageBox.Warning)
        box.exec_()
    except Exception:
        pass


def _schedule_recheck(app) -> None:
    """Başlangıç kontrolünü patch'leyeni yakalamak için çalışma anında tekrar
    denetle. İki ayrı nokta → tek NOP yetmez."""
    try:
        from PyQt5.QtCore import QTimer

        def _again():
            st = _state()
            if st["state"] in ("expired", "tamper") or not _clean():
                _dialog("warn", _d("MSG_EXPIRED").format(_fps()))
                app.quit()

        QTimer.singleShot(8000, _again)
        QTimer.singleShot(120000, _again)
    except Exception:
        pass


# --- Dışa açık API -----------------------------------------------------------

def ensure(app=None) -> bool:
    """Deneme/ortam denetimi. Programın devam edip etmeyeceğini döndürür.
    main() içinde QApplication kurulduktan hemen sonra çağrılır."""
    if not _clean():
        _dialog("warn", _d("MSG_TAMPER").format(_fps()))
        return False

    st = _state()
    now = _now()

    if st["state"] == "first_run":
        _save(st["start"], now)
        _dialog("info", _d("MSG_FIRST").format(TRIAL_DAYS, _fps()))
        if app is not None:
            _schedule_recheck(app)
        return True

    if st["state"] == "tamper":
        _dialog("warn", _d("MSG_TAMPER").format(_fps()))
        return False

    if st["state"] == "expired":
        _dialog("warn", _d("MSG_EXPIRED").format(_fps()))
        return False

    _save(st["start"], now)
    remaining_days = int(st["remaining"]) + (1 if st["remaining"] % 1 else 0)
    if remaining_days <= 2:
        _dialog("info", _d("MSG_SOON").format(max(1, remaining_days), _fps()))
    if app is not None:
        _schedule_recheck(app)
    return True
