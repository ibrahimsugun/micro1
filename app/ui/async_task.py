"""Uzun işi (ör. skill bar okuma) arka plan thread'inde çalıştırıp sonucu
arayüz thread'ine geri veren küçük yardımcı. Arayüz donmaz."""

import threading

from PyQt5.QtCore import QObject, pyqtSignal


class _Relay(QObject):
    done = pyqtSignal(object)


_alive = set()   # thread bitene kadar relay'ler çöp toplanmasın


def run_async(fn, callback):
    """fn() arka planda çalışır; dönüşü callback(result) ile arayüz thread'inde gelir.
    fn hata fırlatırsa callback(None) çağrılır."""
    relay = _Relay()
    _alive.add(relay)

    def finish(result):
        _alive.discard(relay)
        callback(result)

    relay.done.connect(finish)

    def work():
        try:
            result = fn()
        except Exception:
            result = None
        relay.done.emit(result)

    threading.Thread(target=work, name="AsyncTask", daemon=True).start()
