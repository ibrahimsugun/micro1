"""DC koruması testi: gerçek oyun / launcher ekran görüntüleri + yeniden giriş zinciri.

Çevrimdışıdır: pencere açmaz, tuş/tık göndermez. Oyun, launcher, fare ve
zaman SAHTE nesnelerle değiştirilir; dc_guard'ın kararları (nereye tıklar,
hangi sırayla, ne zaman vazgeçer) gerçek ekran görüntüleri üzerinde sınanır.

Senaryolar:
  * normal: DC → Confirm → launcher → START → ID → giriş → OTP bip bip
  * bağlantı yok: START gri → launcher kapat/aç 2 kez → kısa bip bip, dur
  * odak: launcher öne alınamıyor → 2 deneme → kısa bip bip, START'a BASILMAZ
"""

import os
import sys
import tempfile
import threading
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from PyQt5.QtCore import QCoreApplication          # noqa: E402

from app.services import dc_guard as dg            # noqa: E402
from app.services.template_finder import TemplateFinder  # noqa: E402

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ornekler", "dc")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    line = "[{}] {}{}".format("PASS" if ok else "FAIL", name,
                              ("  -- " + str(detail)) if detail else "")
    try:
        print(line)
    except UnicodeEncodeError:
        print(line.encode("ascii", "replace").decode("ascii"))


def img(name):
    image = cv2.imread(os.path.join(D, name))
    assert image is not None, name
    return image


# --------------------------------------------------------------- sahte dünya
class World:
    """Oyun/launcher durumu ve olay kaydı."""

    def __init__(self, start_off_times=0, focus_ok=True, after_login="otp", otp_replies=None,
                 correct_otp="123456", otp_closes=False, otp=False, intro=False, server_index=0,
                 channel_index=1, captcha_replies=None, correct_captcha="AbC1"):
        self.server_index = server_index
        self.channel_index = channel_index
        self.correct_captcha = correct_captcha
        self.typed_captchas = []
        self.clicks_on = []                 # (ekran, x, y)
        self.server_clicks = 0
        self.pending_captcha = None
        if captcha_replies:
            otp_replies = list(otp_replies or []) + list(captcha_replies)
        self.otp = otp
        self.intro = intro
        self.after_login = after_login          # "otp" | "closed" | "ingame"
        self.otp_replies = list(otp_replies or [])   # kullanıcının sırayla yazdıkları
        self.correct_otp = correct_otp
        self.otp_closes = otp_closes
        self.typed_otps = []
        self.game = True
        self.screen = "dc"
        self.launcher = None          # None | "on" | "off"
        self.start_off_left = start_off_times
        self.focus_ok = focus_ok
        self.fg = 77
        self.events = []


def build_guard(world, images, folder):
    for name in ("CONFIRM_RETRY_S", "GAME_CLOSE_WAIT_S", "LAUNCHER_WAIT_S",
                 "START_SEARCH_S", "GAME_OPEN_WAIT_S", "AFTER_ENTER_S", "OTP_SEARCH_S",
                 "START_DISABLED_S", "LAUNCHER_REOPEN_WAIT_S"):
        setattr(dg, name, 0.3 if name != "START_SEARCH_S" else 1.5)
    dg.GAME_OPEN_WAIT_S = getattr(world, "open_wait", 0.3)
    dg.OTP_WAIT_S = 2.5
    dg.OTP_RESULT_S = 2.5
    dg.OTP_STABLE_S = 0.4
    wc = dg.window_capture
    wc.find_game_window = lambda t, own_pid=None: 77 if world.game else None
    wc.is_window_alive = lambda h: world.game
    wc.foreground_window = lambda: world.fg

    def set_fg(hwnd, timeout=0):
        world.events.append(("focus", hwnd))
        if world.focus_ok or hwnd == 77:
            world.fg = hwnd
        return world.fg == hwnd
    wc.set_foreground = set_fg

    class Grabber:
        def __init__(self, provider):
            self.provider = provider

        def grab(self):
            hwnd = self.provider() if callable(self.provider) else self.provider
            if hwnd == 55 and world.launcher:
                return images["launcher_" + world.launcher].copy(), (300, 200)
            if hwnd == 77 and world.game:
                return images[world.screen].copy(), (10, 39)
            return None, (0, 0)

        def close(self):
            pass
    wc.WindowGrabber = Grabber

    class Input:
        def click_direct(self, x, y):
            if world.fg not in (55, 77):
                world.events.append(("click-WRONG-WINDOW", x, y))
                return True
            world.events.append(("click", world.screen if world.fg == 77 else "launcher", x, y))
            if world.fg == 77 and world.screen == "dc":
                world.game = False                      # Confirm oyunu kapatır
            elif world.fg == 77 and world.screen == "otp_error":
                world.screen = "otp"                    # hata çerçevesi kapanır
            elif world.fg == 77 and world.screen == "notice":
                world.clicks_on.append(("notice", x, y))
                world.screen = "server"
            elif world.fg == 77 and world.screen in ("server", "channel"):
                world.clicks_on.append((world.screen, x, y))
                world.server_clicks += 1
                if world.server_clicks == 1:
                    world.screen = "channel"           # kanal listesi açıldı
                elif world.server_clicks == 3:          # tek tık + çift tık
                    world.screen = "captcha"
            elif world.fg == 77 and world.screen == "captcha":
                world.clicks_on.append(("captcha", x, y))
                if world.pending_captcha is not None and x > 10 + 800:   # Confirm (sağda)
                    world.screen = ("ingame" if world.pending_captcha == world.correct_captcha
                                    else "captcha")
                    world.pending_captcha = None
            elif world.fg == 55 and world.launcher == "on":
                world.launcher = None
                world.game = True
                world.screen = "intro" if world.intro else "login"
            elif world.fg == 77 and world.screen == "intro":
                world.events.append(("intro-click",))
            return True

        _lock = threading.Lock()

        def exclusive(self):
            return self._lock

        def key_event_locked(self, scan, vk, up, extended=False):
            if world.screen == "intro" and up:
                world.events.append(("intro-key", vk))
                world.screen = "login"
            return True

    class State:
        def input_allowed(self):
            return True

    class Creds:
        username, password = "u", "p"

        def has_account(self):
            return True

    guard = dg.DcGuard(Input(), State(), Creds(), lambda: "", folder)

    def open_launcher(path):
        world.events.append(("launch",))
        if world.start_off_left > 0:
            world.start_off_left -= 1
            world.launcher = "off"
        else:
            world.launcher = "on"
        return {"pid": 999, "handle": None}

    def close_launcher(proc):
        world.events.append(("close-launcher",))
        world.launcher = None

    guard._open_launcher = open_launcher
    guard._close_launcher = close_launcher
    guard._launcher_hwnd = lambda proc: 55 if world.launcher else None

    def type_login(u, p, hwnd):
        world.events.append(("type", hwnd))
        if world.after_login == "closed":
            world.game = False
        else:
            world.screen = world.after_login
    guard.typer.type_login = type_login

    def type_and_enter(code, hwnd):
        world.events.append(("otp-type",))
        world.typed_otps.append(code)
        if world.otp_closes:
            world.game = False
        elif code == world.correct_otp:
            world.screen = "notice" if world.server_index else "ingame"
        else:
            world.screen = "otp_error"
    guard.typer.type_and_enter = type_and_enter

    def type_plain(code, hwnd):
        world.events.append(("captcha-type",))
        world.typed_captchas.append(code)
        world.pending_captcha = code
    guard.typer.type_plain = type_plain
    guard.server_index = world.server_index
    guard.channel_index = world.channel_index
    guard.otp_enabled = world.otp
    guard.otp_channel_ready = lambda: True
    messages, photos = [], []
    guard.message.connect(messages.append)
    guard.otpRequested.connect(messages.append)
    modes = []
    guard.otpModeChanged.connect(modes.append)
    guard._test_modes = modes
    guard.photo.connect(lambda data, caption: photos.append(caption))
    guard._test_messages, guard._test_photos = messages, photos

    # kullanıcı: OTP istenince sıradaki yanıtı "Telegram'dan" yazar
    replies = []

    def responder():
        while not guard._stop.is_set():
            if guard.otp_waiting() and world.otp_replies:
                text = world.otp_replies.pop(0)
                replies.append(guard.offer_otp(text))
                time.sleep(0.15)
            time.sleep(0.03)
    threading.Thread(target=responder, daemon=True).start()
    guard._test_replies = replies
    beeps = []
    guard._alarm_async = lambda pattern: beeps.append(pattern)
    guard._beep = lambda pattern: beeps.append(pattern)
    exe = os.path.join(folder, "Launcher.exe")
    open(exe, "w").close()
    guard.set_options(True, True, exe)
    return guard, beeps


def run_chain(world, images):
    folder = tempfile.mkdtemp()
    guard, beeps = build_guard(world, images, folder)
    logs = []
    guard.logLine.connect(logs.append)
    guard._handle_dc(dg.window_capture.WindowGrabber(guard._game_hwnd))
    QCoreApplication.processEvents()
    guard._stop.set()
    world.messages = guard._test_messages
    world.photos = guard._test_photos
    world.replies = guard._test_replies
    world.modes = guard._test_modes
    world.guard = guard
    return [e for e in world.events if e[0] != "focus"], beeps, logs


def main():
    app = QCoreApplication(sys.argv)  # noqa: F841  (sinyaller için)
    dc = img("dc_ekran_1280x800.png")
    dc125 = cv2.resize(dc, None, fx=1.25, fy=1.25, interpolation=cv2.INTER_LINEAR)
    login = img("login_ekrani_kullanici.webp")
    otp = img("otp_ekrani_kullanici.webp")
    l_on = img("launcher_kullanici.webp")
    l_off = img("launcher_baglanti_yok_kullanici.webp")

    # ---------------------------------------------------------- şablonlar
    finder = TemplateFinder()
    for frame, label, k in ((dc, "1280", 1.0), (dc125, "1600 (x1.25, gerçek DPI)", 1.25)):
        check("DC yazısı bulunur: " + label, finder.find(frame, "dc_text", dg.TH_DC) is not None)
        match = finder.find(frame, "dc_confirm", dg.TH_CONFIRM)
        check("Confirm doğru yerde: " + label, match is not None
              and abs(match.center()[0] - 639 * k) < 6 and abs(match.center()[1] - 505 * k) < 6,
              match)
    for frame, label in ((login, "giriş"), (otp, "OTP"), (l_on, "launcher"), (l_off, "launcher gri")):
        check("DC yazısı YOK: " + label, finder.find(frame, "dc_text", dg.TH_DC) is None)
    match = finder.find(login, "login_id", dg.TH_LOGIN)
    point = match.point(*dg.LOGIN_ID_BOX) if match else (0, 0)
    check("ID kutusu tıklama noktası kutunun içinde", 720 < point[0] < 890 and 373 < point[1] < 405,
          point)
    check("ID şablonu OTP ekranında yok", finder.find(otp, "login_id", dg.TH_LOGIN) is None)
    check("OTP ekranı bulunur", finder.find(otp, "otp_text", dg.TH_OTP) is not None)
    check("OTP giriş ekranında yok", finder.find(login, "otp_text", dg.TH_OTP) is None)

    guard_probe = dg.DcGuard.__new__(dg.DcGuard)
    guard_probe.finder = finder
    state_on, m_on = dg.DcGuard._start_state(guard_probe, l_on)
    state_off, m_off = dg.DcGuard._start_state(guard_probe, l_off)
    check("START aktif algılanır", state_on == "on", m_on)
    check("START gri (bağlantı yok) algılanır", state_off == "off", m_off)

    otp_err_dialog = img("otp_hata_kullanici.png")
    otp_error = otp.copy()
    oy, ox = 300, 570                      # hata çerçevesi OTP ekranının ortasına
    otp_error[oy:oy + otp_err_dialog.shape[0], ox:ox + otp_err_dialog.shape[1]] = otp_err_dialog
    ingame = np.full_like(otp, 40)          # OTP sonrası siyah/düz yükleme ekranı
    for name in ("otp_text", "dc_text", "login_id", "otp_error_text"):
        check("Düz (tek renk) ekranda sahte eşleşme yok: " + name,
              finder.find(ingame, name, 0.5) is None)

    check("OTP hata ekranı algılanır",
          finder.find(otp_error, "otp_error_text", dg.TH_OTP_ERROR) is not None)
    check("OTP hata Confirm'i bulunur",
          finder.find(otp_error, "otp_error_confirm", dg.TH_CONFIRM) is not None)
    for frame, label in ((dc125, "DC"), (login, "giriş"), (otp, "OTP"), (l_on, "launcher")):
        check("OTP hata yazısı YOK: " + label,
              finder.find(frame, "otp_error_text", dg.TH_OTP_ERROR) is None)
    m_otp = finder.find(otp, "otp_text", dg.TH_OTP)
    box = m_otp.point(*dg.OTP_BOX) if m_otp else (0, 0)
    check("OTP kutusu tıklama noktası beyaz kutunun içinde",
          707 < box[0] < 893 and 480 < box[1] < 507, box)

    intro_frame = np.zeros_like(otp)                     # mgame / NTT GAME tarzı
    intro_frame[380:560, 500:1090] = (40, 140, 230)      # ortada renkli logo
    check("Açılış logosu tanınır", dg.is_intro_screen(intro_frame))
    for frame, label in ((login, "giriş"), (otp, "OTP"), (dc125, "DC"), (l_on, "launcher"),
                         (np.zeros_like(otp), "tamamen siyah")):
        check("Açılış logosu DEĞİL: " + label, not dg.is_intro_screen(frame))
    images = {"intro": intro_frame, "dc": dc125, "login": login, "otp": otp, "launcher_on": l_on, "launcher_off": l_off,
              "otp_error": otp_error, "ingame": ingame}

    # ---------------------------------------------------------- normal
    world = World()
    events, beeps, logs = run_chain(world, images)
    kinds = [e[0] for e in events]
    check("Normal: sıra Confirm → launch → START → ID → yaz",
          kinds == ["click", "launch", "click", "click", "type"], kinds)
    if kinds[:1] == ["click"]:
        check("Normal: Confirm noktası (gerçek testte 809,671)",
              abs(events[0][2] - 809) < 6 and abs(events[0][3] - 671) < 6, events[0])
    if len(events) >= 4:
        check("Normal: START launcher penceresine göre",
              300 + 354 < events[2][2] < 300 + 486 and 200 + 494 < events[2][3] < 200 + 530,
              events[2])
        check("Normal: ID kutusu", 10 + 720 < events[3][2] < 10 + 890
              and 39 + 373 < events[3][3] < 39 + 405, events[3])
    check("Normal: OTP'de bip bip", any(p == [(1200, 160, 0.12), (1200, 160, 0.0)] for p in beeps),
          beeps)
    check("Normal: hata bip'i YOK", dg.FAIL_BEEP not in beeps)

    # ---------------------------------------------------------- bağlantı yok, 2. yeniden açılışta düzelir
    world = World(start_off_times=2)
    events, beeps, logs = run_chain(world, images)
    kinds = [e[0] for e in events]
    check("Bağlantı geri geldi: 2 kapat/aç sonra START",
          kinds == ["click", "launch", "close-launcher", "launch", "close-launcher", "launch",
                    "click", "click", "type"], kinds)
    check("Bağlantı geri geldi: hata bip'i YOK", dg.FAIL_BEEP not in beeps)

    # ---------------------------------------------------------- bağlantı hiç yok
    world = World(start_off_times=99)
    events, beeps, logs = run_chain(world, images)
    kinds = [e[0] for e in events]
    check("Bağlantı yok: en çok 3 açılış (1 + 2 yeniden)", kinds.count("launch") == 3, kinds)
    check("Bağlantı yok: START'a basılmadı", kinds.count("click") == 1, kinds)
    check("Bağlantı yok: kısa bip bip", dg.FAIL_BEEP in beeps, beeps)

    # ---------------------------------------------------------- launcher öne alınamıyor
    world = World(focus_ok=False)
    events, beeps, logs = run_chain(world, images)
    kinds = [e[0] for e in events]
    focus_tries = [e for e in world.events if e == ("focus", 55)]
    check("Odak yok: launcher 2 kez öne alınmaya çalışıldı", len(focus_tries) == 2, focus_tries)
    check("Odak yok: START'a / yanlış pencereye BASILMADI",
          "click-WRONG-WINDOW" not in kinds and kinds.count("click") == 1, kinds)
    check("Odak yok: kısa bip bip", dg.FAIL_BEEP in beeps, beeps)

    # ---------------------------------------------------------- OTP: doğru OTP
    world = World(otp=True, otp_replies=["123456"])
    events, beeps, logs = run_chain(world, images)
    kinds = [e[0] for e in events]
    check("OTP: istendi (Telegram mesajı)",
          any("6 haneli" in m for m in world.messages), world.messages)
    check("OTP: kutuya tıklanıp yazıldı", kinds[-2:] == ["click", "otp-type"], kinds)
    if kinds[-2:] == ["click", "otp-type"]:
        click = events[-2]
        check("OTP: tıklama beyaz kutuda", 10 + 707 < click[2] < 10 + 893
              and 39 + 480 < click[3] < 39 + 507, click)
    check("OTP: kabul bildirildi", any("OTP kabul edildi" in m for m in world.messages))
    check("OTP: sonrası ekran görüntüsü gönderildi", "OTP sonrası ekran" in world.photos,
          world.photos)
    check("OTP: rakamlar log'a YAZILMADI", not any("123456" in line for line in logs))

    # ---------------------------------------------------------- OTP: önce geçersiz, sonra hatalı, sonra doğru
    world = World(otp=True, otp_replies=["12ab", "111111", "123456"])
    events, beeps, logs = run_chain(world, images)
    kinds = [e[0] for e in events]
    check("OTP: geçersiz yanıt reddedildi",
          world.replies and "6 haneli" in world.replies[0], world.replies)
    check("OTP: hatalı ve doğru OTP yazıldı", world.typed_otps == ["111111", "123456"],
          world.typed_otps)
    check("OTP: hata ekranında Confirm'e basıldı",
          any("OTP hata çerçevesinde Confirm" in line for line in logs))
    check("OTP: hata bildirildi ve yeniden istendi",
          any("OTP hatalı" in m for m in world.messages)
          and any("Yeni OTP gerekli" in m for m in world.messages), world.messages)
    check("OTP: sonunda kabul edildi", any("OTP kabul edildi" in m for m in world.messages))

    # ---------------------------------------------------------- OTP: süre doldu
    world = World(otp=True, otp_replies=[])
    events, beeps, logs = run_chain(world, images)
    check("OTP süre doldu: bildirildi", any("süresi doldu" in m for m in world.messages),
          world.messages)
    check("OTP süre doldu: kısa bip bip", dg.FAIL_BEEP in beeps)
    check("OTP süre doldu: hiçbir şey yazılmadı", world.typed_otps == [])
    check("OTP süre doldu: tek bildirim (çift mesaj yok)",
          sum("süresi doldu" in m for m in world.messages) == 1, world.messages)

    # ---------------------------------------------------------- OTP sonrası oyun kapandı
    world = World(otp=True, otp_replies=["123456"], otp_closes=True)
    events, beeps, logs = run_chain(world, images)
    check("OTP sonrası oyun kapandı: bildirildi",
          any("OTP girildikten sonra OYUN KAPANDI" in m for m in world.messages), world.messages)
    check("OTP sonrası oyun kapandı: kısa bip bip", dg.FAIL_BEEP in beeps)

    # ---------------------------------------------------------- giriş sonrası oyun kapandı
    world = World(otp=True, after_login="closed")
    events, beeps, logs = run_chain(world, images)
    check("Giriş sonrası oyun kapandı: bildirildi",
          any("şifre girildikten sonra OYUN KAPANDI" in m for m in world.messages),
          world.messages)
    check("Giriş sonrası oyun kapandı: OTP istenmedi",
          not any("6 haneli OTP" in m for m in world.messages))

    # ---------------------------------------------------------- giriş sonrası beklenmeyen ekran
    world = World(otp=True, after_login="ingame")
    events, beeps, logs = run_chain(world, images)
    check("Giriş sonrası beklenmeyen ekran: bildirildi + ekran görüntüsü",
          any("OTP ekranı gelmedi" in m for m in world.messages) and world.photos,
          (world.messages, world.photos))

    # ---------------------------------------------------------- açılış (mgame) ekranı
    dg.SKIP_INTRO_EVERY_S = 0.2
    world = World(intro=True)
    world.open_wait = 5.0              # tık + boşluk insansı beklemeleri sığsın
    events, beeps, logs = run_chain(world, images)
    kinds = [e[0] for e in events]
    check("Açılış ekranı: ortaya tık + BOŞLUK, sonra giriş",
          "intro-click" in kinds and ("intro-key", 32) in events and "type" in kinds
          and kinds.index("intro-key") < kinds.index("type"), kinds)

    # ---------------------------------------------------------- OTP modu sinyalleri
    world = World(otp=True, otp_replies=["123456"])
    run_chain(world, images)
    check("OTP modu: True ile başlayıp False ile bitti", world.modes[:1] == [True]
          and world.modes[-1:] == [False], world.modes)
    check("OTP modu: istek mesajı OTP MODU açıklamalı",
          any("OTP MODU" in m and "/iptal" in m for m in world.messages))

    # ---------------------------------------------------------- durum sınıflandırma
    world = World()
    guard, _beeps = build_guard(world, images, tempfile.mkdtemp())
    live = {"hp_percent": 80.0, "hp_present": True, "mp_percent": 50.0}
    guard.live_provider = lambda: live
    guard.live_trusted = lambda: True
    cases = [("dc", True, "dc"), ("login", True, "login"), ("otp", True, "otp"),
             ("otp_error", True, "otp_error"), ("ingame", True, "ingame")]
    for screen, game, expected in cases:
        world.screen, world.game = screen, game
        got = guard.current_state()[0]
        check("Durum: {} ekranı → {}".format(screen, expected), got == expected, got)
    world.game = False
    check("Durum: pencere yok → closed", guard.current_state()[0] == "closed")
    world.game, world.screen = True, "ingame"
    live["hp_percent"] = 0.0
    check("Durum: HP %0 → dead", guard.current_state()[0] == "dead")
    guard.live_trusted = lambda: False
    check("Durum: HP okunamıyor (oyun arkada) → open, ÖLÜ DENMEZ",
          guard.current_state()[0] == "open")
    guard.live_trusted = lambda: True
    live["hp_percent"] = 80.0

    # ---------------------------------------------------------- izleme: ölüm / dirilme / kapanma
    dg.STATE_HOLD_S = {"dead": 0.3, "closed": 0.2}
    dg.STATE_HOLD_DEFAULT_S = 0.1
    notes, note_photos = [], []
    guard.notify.connect(notes.append)
    guard.notifyPhoto.connect(lambda d, c: note_photos.append(c))
    grab = dg.window_capture.WindowGrabber(guard._game_hwnd)

    def tick_for(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            guard._monitor_tick(grab)
            QCoreApplication.processEvents()
            time.sleep(0.05)
    tick_for(1.0)
    check("İzleme: ilk durum bildirim üretmez", notes == [], notes)
    live["hp_percent"] = 0.0
    guard._monitor_tick(grab)
    check("İzleme: anlık HP %0 hemen 'öldü' demez", not any("ÖLDÜ" in n for n in notes))
    tick_for(1.5)
    check("İzleme: kalıcı HP %0 → 'öldü' + ekran görüntüsü",
          any("ÖLDÜ" in n for n in notes) and note_photos, (notes, note_photos))
    live["hp_percent"] = 70.0
    tick_for(1.2)
    check("İzleme: HP geri gelince 'dirildi'", any("dirildi" in n for n in notes), notes)
    world.game = False
    tick_for(1.5)
    check("İzleme: oyun kapanınca bildirim", any("KAPANDI" in n for n in notes), notes)
    count = len(notes)
    tick_for(1.2)
    check("İzleme: aynı durum tekrar bildirilmez", len(notes) == count, notes)
    world.game, world.screen = True, "dc"
    guard.alarm_enabled = guard.relogin_enabled = False
    tick_for(1.2)
    check("İzleme: DC alarmı kapalıyken de DC bildirilir",
          any("DC" in n for n in notes[count:]), notes[count:])
    guard._stop.set()

    # ---------------------------------------------------------- /oyunagir kararları
    def enter(world_kwargs, screen, game=True, hp=80.0, trusted=True):
        w = World(**world_kwargs)
        w.screen, w.game = screen, game
        g, b = build_guard(w, images, tempfile.mkdtemp())
        g.live_provider = lambda: {"hp_percent": hp, "hp_present": True}
        g.live_trusted = lambda: trusted
        photos_ = []
        g.photo.connect(lambda d, c: photos_.append(c))
        g._run_chain("Oyuna gir", g._enter_game)
        time.sleep(0.05)
        QCoreApplication.processEvents()
        g._stop.set()
        return w, g._test_messages, photos_
    w, msgs, phs = enter({}, "ingame")
    check("/oyunagir oyunda: 'zaten oyunda' + ekran görüntüsü",
          any("zaten oyunda" in m for m in msgs) and phs, (msgs, phs))
    check("/oyunagir oyunda: hiçbir şeye tıklanmadı/yazılmadı",
          not [e for e in w.events if e[0] in ("click", "type", "launch")], w.events)
    w, msgs, phs = enter({}, "ingame", hp=0.0)
    check("/oyunagir ölü: 'oyunda ama ÖLÜ' bildirildi", any("ÖLÜ" in m for m in msgs), msgs)
    w, msgs, phs = enter({}, "ingame", trusted=False)
    check("/oyunagir HP okunamıyor: 'oyun zaten açık' + ekran",
          any("zaten açık" in m for m in msgs) and phs, msgs)
    w, msgs, phs = enter({}, "x", game=False)
    kinds = [e[0] for e in w.events if e[0] != "focus"]
    check("/oyunagir oyun kapalı: launcher'dan giriş",
          kinds[:4] == ["launch", "click", "click", "type"], kinds)
    w, msgs, phs = enter({}, "dc")
    kinds = [e[0] for e in w.events if e[0] != "focus"]
    check("/oyunagir DC: Confirm → launcher → giriş",
          kinds[:5] == ["click", "launch", "click", "click", "type"], kinds)
    w, msgs, phs = enter({}, "login")
    kinds = [e[0] for e in w.events if e[0] != "focus"]
    check("/oyunagir giriş ekranı: launcher AÇILMADAN ID'ye tıklayıp yazar",
          kinds[:2] == ["click", "type"] and "launch" not in kinds, kinds)
    w, msgs, phs = enter({"otp_replies": ["123456"]}, "otp")
    check("/oyunagir OTP ekranı: OTP istenip girildi (tik kapalı olsa da)",
          w.typed_otps == ["123456"] and any("OTP kabul" in m for m in msgs), (w.typed_otps, msgs))

    # ---------------------------------------------------------- Notice / sunucu / captcha şablonları
    notice = img("notice_kullanici.webp")
    servers = img("sunucu_secimi_kullanici.webp")
    channels = img("kanal_secimi_kullanici.webp")
    captcha = img("captcha_kullanici.webp")
    screens = {"notice": notice, "server": servers, "channel": channels, "captcha": captcha,
               "login": login, "otp": otp, "otp_error": otp_error, "dc": dc125}
    probe = dg.DcGuard.__new__(dg.DcGuard)
    probe.finder = TemplateFinder()
    probe.live_trusted = lambda: False
    probe.live_provider = lambda: {}
    expected = {"notice": "notice", "server": "server", "channel": "server",
                "captcha": "captcha", "login": "login", "otp": "otp",
                "otp_error": "otp_error", "dc": "dc"}
    for label, frame in screens.items():
        got = dg.DcGuard._classify(probe, frame)
        check("Ekran tanıma: {} → {}".format(label, expected[label]), got == expected[label], got)

    hdr = probe.finder.find(servers, "server_header", dg.TH_SCREEN)
    zero = hdr.point(dg.SERVER_ROW0[0], dg.SERVER_ROW0[1] + dg.SERVER_ROW_STEP * 7)
    check("Sunucu: ZERO satırına tıklanır", 662 < zero[0] < 940 and 444 < zero[1] < 466, zero)
    oreads = hdr.point(dg.SERVER_ROW0[0], dg.SERVER_ROW0[1])
    check("Sunucu: OREADS satırına tıklanır", 662 < oreads[0] < 940 and 242 < oreads[1] < 264,
          oreads)
    hdr_k = probe.finder.find(channels, "server_header", dg.TH_SCREEN)
    ch4 = hdr_k.point(dg.CHANNEL_DX, dg.SERVER_ROW0[1] + dg.SERVER_ROW_STEP * 7
                      + dg.CHANNEL_STEP * 3)
    check("Kanal: ZERO4 kutusuna çift tıklanır", 948 < ch4[0] < 1048 and 535 < ch4[1] < 556,
          ch4)
    ch1 = hdr_k.point(dg.CHANNEL_DX, dg.SERVER_ROW0[1] + dg.SERVER_ROW_STEP * 7)
    check("Kanal: ZERO1 kutusu", 948 < ch1[0] < 1048 and 445 < ch1[1] < 466, ch1)
    cap = probe.finder.find(captcha, "captcha_text", dg.TH_SCREEN)
    inp = cap.point(*dg.CAPTCHA_INPUT)
    check("Captcha: yazı kutusuna tıklanır", 614 < inp[0] < 840 and 608 < inp[1] < 640, inp)
    btn = probe.finder.find(captcha, "captcha_confirm", dg.TH_SCREEN)
    check("Captcha: Confirm bulunur", btn is not None
          and 855 < btn.center()[0] < 975 and 608 < btn.center()[1] < 640,
          btn.center() if btn else None)
    x1, y1 = cap.point(dg.CAPTCHA_IMAGE[0], dg.CAPTCHA_IMAGE[1])
    x2, y2 = cap.point(dg.CAPTCHA_IMAGE[2], dg.CAPTCHA_IMAGE[3])
    crop = captcha[y1:y2, x1:x2]
    white = float((crop.min(axis=2) > 200).mean()) if crop.size else 0
    check("Captcha: kesilen bölge beyaz captcha resmi", white > 0.6, round(white, 2))
    check("Notice Confirm bulunur",
          probe.finder.find(notice, "notice_confirm", dg.TH_SCREEN) is not None)

    # ---------------------------------------------------------- tam akış: OTP → sunucu → captcha
    images.update({"notice": notice, "server": servers, "channel": channels,
                   "captcha": captcha})
    world = World(otp=True, otp_replies=["123456"], server_index=8, channel_index=4,
                  captcha_replies=["xx", "WRNG", "AbC1"])
    events, beeps, logs = run_chain(world, images)
    check("Akış: Notice Confirm'e basıldı", any(c[0] == "notice" for c in world.clicks_on),
          world.clicks_on)
    srv = [c for c in world.clicks_on if c[0] in ("server", "channel")]
    check("Akış: sunucuya 1 + kanala 2 tık (çift tık)", len(srv) == 3, srv)
    if len(srv) == 3:
        check("Akış: tık ZERO satırında", 10 + 662 < srv[0][1] < 10 + 940
              and 39 + 444 < srv[0][2] < 39 + 466, srv[0])
        check("Akış: çift tık aynı noktada (ZERO4)", srv[1][1:] == srv[2][1:]
              and 10 + 948 < srv[1][1] < 10 + 1048, srv[1:])
    check("Akış: captcha resmi Telegram'a gitti", world.photos.count("🧩 Captcha") >= 2,
          world.photos)
    check("Akış: geçersiz yanıt reddedildi",
          any("4 karakter" in r for r in world.replies), world.replies)
    check("Akış: yanlış sonra doğru captcha yazıldı",
          world.typed_captchas == ["WRNG", "AbC1"], world.typed_captchas)
    check("Akış: CAPTCHA MODU mesajı", any("CAPTCHA MODU" in m for m in world.messages))
    check("Akış: karakter seçimine geçildi",
          any("Captcha kabul edildi" in m for m in world.messages), world.messages[-3:])
    check("Akış: captcha log'a YAZILMADI",
          not any("AbC1" in line or "WRNG" in line for line in logs))

    w2 = World(otp=True, otp_replies=["123456"], server_index=0)
    run_chain(w2, images)
    check("Sunucu seçilmemişse OTP sonrası durur",
          not w2.clicks_on and any("OTP kabul" in m for m in w2.messages))

    print("\n" + "=" * 60)
    failed = [n for n, ok in RESULTS if not ok]
    print("Toplam {} kontrol, {} başarısız".format(len(RESULTS), len(failed)))
    for name in failed:
        print("  BASARISIZ: " + name)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
