"""Telegram servisi testi: yerel SAHTE Telegram API sunucusuna karşı.

Çevrimdışıdır: gerçek Telegram'a bağlanmaz, pencere açmaz, tuş/tık göndermez.
Sınananlar: token doğrulama, birikmiş eski mesajları atlama, kodla eşleştirme,
yabancı sohbeti yok sayma, komut ayrıştırma (/durum@BotAdi), mesaj gönderimi,
geçersiz token.
"""

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtCore import QCoreApplication           # noqa: E402

from app.services.telegram_service import (  # noqa: E402
    FORCE_REPLY_OTP,
    KEYBOARD_COMMANDS,
    TelegramService,
)

TOKEN = "123456:TESTTOKEN"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    line = "[{}] {}{}".format("PASS" if ok else "FAIL", name,
                              ("  -- " + str(detail)) if detail else "")
    try:
        print(line)
    except UnicodeEncodeError:
        print(line.encode("ascii", "replace").decode("ascii"))


class FakeTelegram:
    def __init__(self):
        self.updates = []          # bekleyen güncellemeler
        self.next_id = 100
        self.sent = []
        self.markups = []
        self.commands = []
        self.lock = threading.Lock()

    def push(self, chat_id, text, name="Kral"):
        with self.lock:
            self.updates.append({"update_id": self.next_id, "message": {
                "chat": {"id": chat_id, "first_name": name}, "text": text}})
            self.next_id += 1


def make_handler(fake):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, status, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            params = json.loads(self.rfile.read(length) or b"{}")
            _, bot, method = self.path.split("/", 2)
            if bot != "bot" + TOKEN:
                return self._reply(401, {"ok": False, "error_code": 401,
                                         "description": "Unauthorized"})
            if method == "getMe":
                return self._reply(200, {"ok": True, "result": {"username": "TestKoBot"}})
            if method == "sendMessage":
                with fake.lock:
                    fake.sent.append((params["chat_id"], params["text"]))
                    fake.markups.append(params.get("reply_markup"))
                return self._reply(200, {"ok": True, "result": {}})
            if method == "setMyCommands":
                fake.commands = [c["command"] for c in params.get("commands", [])]
                return self._reply(200, {"ok": True, "result": True})
            if method == "getUpdates":
                offset = params.get("offset")
                deadline = time.monotonic() + min(float(params.get("timeout", 0)), 1.0)
                while True:
                    with fake.lock:
                        if offset == -1:
                            result = fake.updates[-1:]
                        else:
                            if offset is not None:
                                fake.updates = [u for u in fake.updates if u["update_id"] >= offset]
                            result = list(fake.updates)
                    if result or time.monotonic() >= deadline:
                        return self._reply(200, {"ok": True, "result": result})
                    time.sleep(0.05)
            return self._reply(404, {"ok": False, "error_code": 404, "description": "?"})
    return Handler


def pump(app, seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.02)
    return until() if until else True


def main():
    app = QCoreApplication(sys.argv)
    fake = FakeTelegram()
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(fake))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:{}".format(server.server_address[1])

    # Program kapalıyken yazılmış eski bir komut — ÇALIŞMAMALI
    fake.push(555, "/panik")

    svc = TelegramService(api_base=base)
    statuses, paired, commands, texts, bots = [], [], [], [], []
    svc.status.connect(lambda t, k: statuses.append((t, k)))
    svc.paired.connect(lambda c, n: paired.append((c, n)))
    svc.commandReceived.connect(lambda c, a: commands.append((c, a)))
    svc.textReceived.connect(texts.append)
    svc.botIdentified.connect(bots.append)

    svc.configure(TOKEN)
    check("Bot tanındı (getMe)", pump(app, 5, lambda: bots == ["TestKoBot"]), bots)
    check("Durum: eşleşme bekleniyor",
          pump(app, 2, lambda: any("eşleşme bekleniyor" in t for t, _ in statuses)), statuses)

    code = svc.start_pairing()
    fake.push(999, "selam " + code, name="Yabanci")   # yanlış değil: KOD doğru → eşleşir
    check("Kodla eşleşti", pump(app, 5, lambda: paired), paired)
    check("Eşleşen sohbet kaydedildi", svc.chat_id == 999, svc.chat_id)
    check("Eşleşme onay mesajı gitti",
          pump(app, 3, lambda: any(c == 999 and "Eşleşti" in t for c, t in fake.sent)), fake.sent)
    check("Eski /panik çalışmadı", ("/panik", "") not in commands, commands)

    fake.push(555, "/durum")                        # yabancı sohbet
    fake.push(999, "/durum@TestKoBot ayrinti")
    fake.push(999, "merhaba")
    pump(app, 5, lambda: commands and texts)
    check("Komut ayrıştırıldı (/durum@Bot → /durum)", commands == [("/durum", "ayrinti")], commands)
    check("Yabancı sohbetin komutu yok sayıldı", len(commands) == 1, commands)
    check("Düz metin iletildi", texts == ["merhaba"], texts)

    old_code = code
    fake.push(555, old_code)
    pump(app, 2)
    check("Kullanılmış kod ikinci kez eşleştirmez", svc.chat_id == 999 and len(paired) == 1)

    fake.sent.clear()
    check("send() eşleşmiş sohbete gönderir", svc.send("bildirim"))
    check("Mesaj sunucuya ulaştı",
          pump(app, 3, lambda: (999, "bildirim") in fake.sent), fake.sent)
    check("Komut menüsü kaydedildi (oyunagir, durum)",
          "oyunagir" in fake.commands and "durum" in fake.commands, fake.commands)
    fake.markups.clear()
    svc.send("komut", markup=KEYBOARD_COMMANDS)
    svc.send("otp?", markup=FORCE_REPLY_OTP)
    pump(app, 3, lambda: len(fake.markups) >= 2)
    check("Komut modu: düğmeli klavye gitti",
          fake.markups[:1] and fake.markups[0] and "keyboard" in fake.markups[0], fake.markups)
    check("OTP modu: yanıt zorlamalı (force_reply) gitti",
          len(fake.markups) > 1 and fake.markups[1] and fake.markups[1].get("force_reply"),
          fake.markups)
    fake.sent.clear()
    check("send_photo kuyruğa alındı", svc.send_photo(b"\xff\xd8jpg", "ekran"))
    svc.unpair()
    check("Eşleşme yokken send() False", svc.send("x") is False)
    svc.stop()

    # Geçersiz token
    bad = TelegramService(api_base=base)
    bad_status = []
    bad.status.connect(lambda t, k: bad_status.append((t, k)))
    bad.configure("999:WRONG")
    check("Geçersiz token bildirildi",
          pump(app, 5, lambda: any("Token geçersiz" in t for t, _ in bad_status)), bad_status)
    pump(app, 0.5)
    check("Geçersiz token'da yoklama durdu", not bad.running())
    bad.stop()
    server.shutdown()

    print("\n" + "=" * 60)
    failed = [n for n, ok in RESULTS if not ok]
    print("Toplam {} kontrol, {} başarısız".format(len(RESULTS), len(failed)))
    for name in failed:
        print("  BASARISIZ: " + name)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
