"""DC koruması: oyundan düşmeyi algılar, loglar, alarm çalar, yeniden girer.

ALGILAMA: Oyun penceresi ~1,5 sn'de bir yakalanır (arka planda da çalışır) ve
ortadaki "Disconnected from server (x) (y)" yazısı şablonla aranır. Hata
kodları değişse de "Disconnected from" kısmı sabittir.

AKIŞ (tikler Hızlı Giriş sekmesinde):
  DC alarmı  : log + alarm + Confirm'e bas.
               Confirm önce KAYITLI konuma (son bulunduğu yer, pencereye
               oranla) tıklanır; 10 sn sonra çerçeve hâlâ duruyorsa ekranda
               ARANIR ve tekrar tıklanır (en çok 3 tur).
  Yeniden gir: Confirm → oyunun kapanması 10 sn beklenir → kayıtlı Launcher
               açılır → 10 sn → START'a tıklanır → oyunun açılması 1 dk
               beklenir → ID kutusuna tıklanır → hızlı giriş (ID, TAB, şifre,
               ENTER) → 1 sn → OTP ekranı gelince "bip bip" ve BEKLER.

GÜVENLİK: Panik tuşu ve İptal zinciri her adımda keser. Oyun 10 sn içinde
kapanmazsa ikinci bir istemci AÇILMAZ. DC algılanınca master kapatılır ki
modüller launcher'a / giriş ekranına tuş basmasın.
"""

import datetime
import os
import random
import threading
import time

from PyQt5.QtCore import QObject, pyqtSignal

from . import captcha_ocr, window_capture
from . import win_ocr
from .login_typer import LoginAborted, LoginTyper
from .template_finder import TemplateFinder

try:
    import winsound
except Exception:                                    # pragma: no cover
    winsound = None

try:
    import mss
except Exception:                                    # pragma: no cover
    mss = None

DEFAULT_GAME_TITLE = "Knight OnLine Client"
LOG_FILE = "dc_log.txt"

POLL_S = 1.5
CONFIRM_RETRY_S = 10.0       # çerçeve bu kadar sürede kapanmazsa ara + tekrar tıkla
CONFIRM_ROUNDS = 3
GAME_CLOSE_WAIT_S = 10.0
LAUNCHER_WAIT_S = 10.0
START_SEARCH_S = 30.0        # START düğmesi bu süre içinde aranır
GAME_OPEN_WAIT_S = 60.0
AFTER_ENTER_S = 1.0
OTP_SEARCH_S = 30.0
SKIP_INTRO_EVERY_S = 2.0     # açılış ekranı geçilene kadar tık+harf aralığı

LAUNCHER_RESTARTS = 2        # START gri kalırsa launcher en çok 2 kez yeniden açılır
LAUNCHER_REOPEN_WAIT_S = 2.0
START_DISABLED_S = 10.0      # START bu kadar süre gri kalırsa "bağlantı yok" sayılır
FOCUS_TRIES = 2              # pencere öne alma denemesi
START_ACTIVE_SAT = 60.0      # START bölgesi ortalama doygunluk: aktif ≈170, gri ≈15

FAIL_BEEP = [(700, 120, 0.10), (700, 120, 0.0)]       # kısa bip bip: zincir durdu

TH_DC = 0.78
TH_START_ANY = 0.70          # aktif ya da gri START (durum doygunlukla ayrılır)
TH_CONFIRM = 0.78
TH_START = 0.78
TH_LOGIN = 0.82
TH_OTP = 0.80

TH_OTP_ERROR = 0.80

# login_id şablonunda ID kutusunun ortası (şablonun orijinal ölçeğinde)
LOGIN_ID_BOX = (91, 39)
# otp_text şablonuna göre beyaz OTP kutusunun ortası
OTP_BOX = (185, 63)

# Sunucu / kanal seçimi ve captcha (şablon orijinal ölçeğinde, piksel)
# Konumlar şablonun SOL ÜST köşesine göredir; ölçek Match.point ile uygulanır.
# Sekmede seçilebilen sunucular. Tıklama, sunucunun OYUNDAKİ listedeki sırasına
# göre yapılır (SERVER_ROWS, 1 = en üst satır).
SERVER_NAMES = ["OREADS", "MINARK", "DESTAN", "DRYADS", "PANDORA", "FELIS",
                "AGARTHA", "ZERO", "ATLAS", "LUNA", "ORACLE", "CARNAC"]
SERVER_ROWS = {
    "OREADS": 1, "MINARK": 2, "DESTAN": 3, "DRYADS": 4,
    "PANDORA": 5, "FELIS": 6, "AGARTHA": 7, "ZERO": 8,
    "ATLAS": 9, "LUNA": 10, "ORACLE": 11, "CARNAC": 12,
}
SERVER_ROW0 = (75, 75)        # server_header → 1. sunucu satırının (adının) ortası
SERVER_ROW_STEP = 28.7        # sunucu satırları arası
CHANNEL_DX = 321              # server_header sol üstünden kanal kutusu ortasına (x)
CHANNEL_STEP = 30.0           # kanal kutuları arası; 1. kanal seçili sunucu hizasında
CAPTCHA_IMAGE = (20, 63, 341, 144)   # captcha_text → captcha resmi (x1, y1, x2, y2)
CAPTCHA_INPUT = (130, 181)           # captcha_text → yazı kutusu ortası
CAPTCHA_CONFIRM = (318, 181)         # captcha_text → Confirm ortası (bulunamazsa)
AUTO_REFRESH_MAX = 3                 # güven düşükse en fazla bu kadar yenile (3. denemede Telegram)
CAPTCHA_REFRESH_WAIT_S = 10.0       # yenile öncesi bekleme (saniye)
# "Entered characters does not match" uyarısı → altındaki Confirm'ün ortası
MISMATCH_CONFIRM = (183, 217)
SC_BACKSPACE, VK_BACK = 0x0E, 0x08

# Karakter seçimi (charselect_start = "Start Game" düğmesi şablonu, sol üst köşeye göre)
CHAR_NAME_BOX = (-15, -454, 185, -427)   # karakter adı kutusu (x1, y1, x2, y2)
CHAR_LEFT = (-591, 211)                   # sol ok ortası (Start Game'in solunda, altta)
CHAR_RIGHT = (-535, 211)                  # sağ ok ortası
CHAR_SWITCH_WAIT_S = 4.0                  # ok sonrası geçiş efekti
CHAR_ARROW_ACTIVE_SAT = 100.0             # sarı (basılabilir) ≈225, gri (son) ≈4
CHAR_SLOTS = 4
TH_SCREEN = 0.80
SCREEN_WAIT_S = 25.0          # Notice / sunucu listesi / captcha bekleme
CAPTCHA_WAIT_S = 180.0        # kullanıcıdan captcha yanıtı (her istekte yeniden)
CAPTCHA_MAX_TRIES = 5
CAPTCHA_RESULT_S = 8.0

# Aşama sürücüsü: ekrana bakıp hangi aşamada olunduğunu anlar, o aşamanın işini
# yapar, tekrar bakar. Sıra sabit değildir; hangi ekran gelirse onun işi yapılır.
STAGES = [
    ("closed",     "Launcher / oyunu aç"),
    ("login",      "Giriş (ID / şifre)"),
    ("otp_queue",  "OTP giriş kuyruğu"),
    ("otp",        "OTP"),
    ("notice",     "Duyuru (Notice)"),
    ("server",     "Sunucu / kanal"),
    ("captcha",    "Captcha"),
    ("charselect", "Karakter seçimi"),
    ("ingame",     "Oyunda"),
]
STAGE_OF = {"otp_error": "otp", "captcha_error": "captcha", "dc": "closed", "dead": "ingame",
            "queue": "server", "otp_queue": "otp_queue"}
# Bir aşama bu kadar kez işlenip hâlâ geçilemiyorsa takılmış sayılır
STAGE_LIMITS = {"closed": 2, "dc": 3, "login": 3, "otp_queue": 2, "otp": 2, "otp_error": 3,
                "notice": 5, "server": 4, "captcha": 2, "captcha_error": 4, "charselect": 2}
DRIVE_TIMEOUT_S = 15 * 60     # tüm giriş için üst sınır (OTP/captcha bekleme dahil)
UNKNOWN_WAIT_S = 40.0         # tanınmayan ekran (yükleme) bu kadar sürerse dur
# Sunucu dolu → sıra penceresi ("Your place in the queue", Cancel). Kanala çift
# tıklandıktan sonra Cancel görünürse sıradayız: Cancel KAYBOLANA kadar beklenir
# (yeniden tıklanmaz), sonra sıradaki aşamaya geçilir. Sıra süresi genel giriş
# süresine (DRIVE_TIMEOUT_S) sayılmaz.
QUEUE_WAIT_S = 60 * 60        # sırada en çok bu kadar beklenir
QUEUE_POLL_S = 2.0
QUEUE_GONE_S = 4.0            # Cancel bu kadar süre görünmezse sıra bitti sayılır

# OTP iste modülü
OTP_WAIT_S = 180.0           # kullanıcıdan yanıt bekleme (her istekte yeniden başlar)
OTP_MAX_TRIES = 5            # hatalı OTP'de yeniden isteme üst sınırı
OTP_RESULT_S = 10.0          # ENTER'dan sonra sonucun belli olması için süre
OTP_STABLE_S = 2.0           # OTP ekranı bu kadar süre görünmezse "kabul" sayılır
OTP_BEEP = [(1200, 160, 0.12), (1200, 160, 0.0)]
# Oyuna giriş tamamlandı: yükselen üç ton
LOGIN_BEEP = [(900, 140, 0.08), (1200, 140, 0.08), (1500, 220, 0.0)]
# Giriş sonrası ne yapılsın (Hızlı Giriş → "Giriş sonrası")
AFTER_NOTHING = "none"
AFTER_NOTIFY = "notify"      # bip + Telegram mesajı
AFTER_FISH = "fish"          # oyunu öne al + 1 kez BOŞLUK (balık tutmayı başlatır)
AFTER_LOGIN_ACTIONS = [
    (AFTER_NOTHING, "Hiçbir şey yapma"),
    (AFTER_NOTIFY, "Bip çal + Telegram mesajı"),
    (AFTER_FISH, "Balık tut"),
]

# Durum izleme: bir durum bu kadar süre KESİNTİSİZ görülürse "değişti" sayılır
# (tek karelik okuma hataları bildirim üretmesin).
STATE_HOLD_S = {"dead": 5.0, "closed": 3.0}
STATE_HOLD_DEFAULT_S = 2.0

STATE_LABELS = {
    "closed":      "Oyun kapalı",
    "dc":          "DC — sunucu bağlantısı koptu (Disconnected)",
    "login":       "Giriş ekranında (ID / şifre)",
    "otp_queue":   "OTP giriş kuyruğunda — sıra bekleniyor",
    "otp":         "OTP ekranında — OTP bekleniyor",
    "otp_error":   "OTP hata çerçevesi açık",
    "ingame":      "Oyunda, karakter yaşıyor",
    "dead":        "Oyunda, karakter ÖLÜ (HP %0)",
    "open":        "Oyun açık (oyun içi / menü — HP okunamıyor)",
    "notice":      "Duyuru (Notice) penceresi açık",
    "server":      "Sunucu / kanal seçim ekranında",
    "queue":       "Sunucu dolu — sırada bekleniyor",
    "captcha":     "Captcha ekranında — captcha bekleniyor",
    "captcha_error": "Captcha hatalı uyarısı açık (Entered characters does not match)",
    "charselect":  "Karakter seçim ekranında",
}


SC_SPACE, VK_SPACE = 0x39, 0x20
SC_LEFT,  VK_LEFT  = 0x4B, 0x25   # extended=True ile Sol ok tuşu


def is_intro_screen(frame):
    """Açılış logosu mu? (mgame, NTT GAME tarzı: zemin neredeyse tamamen
    SİYAH, ortada renkli/parlak bir logo). Giriş/OTP ekranları sanatlı ve
    aydınlık olduğu için bu desene uymaz."""
    try:
        small = frame[::8, ::8, :3]
        bright = small.max(axis=2)
        dark_ratio = float((bright < 30).mean())
        h, w = bright.shape
        center = bright[int(h * 0.25):int(h * 0.75), int(w * 0.15):int(w * 0.85)]
        logo_ratio = float((center > 90).mean())
        return dark_ratio >= 0.75 and 0.01 <= logo_ratio <= 0.45
    except Exception:
        return False


class Cancelled(Exception):
    pass


class Reported(LoginAborted):
    """Kullanıcıya ZATEN bildirilmiş hata: tekrar mesaj/bip gönderilmez."""


class DcGuard(QObject):
    logLine = pyqtSignal(str)          # zaman damgalı log satırı
    status = pyqtSignal(str, str)      # (metin, renk anahtarı: ok/warn/err/idle)
    dcDetected = pyqtSignal()          # ana pencere: master'ı kapat
    notify = pyqtSignal(str)           # önemli olay → Telegram bildirimi (tike bağlı)
    message = pyqtSignal(str)          # HER ZAMAN gönderilir (OTP isteme vb.)
    photo = pyqtSignal(bytes, str)     # ekran görüntüsü + açıklama (her zaman)
    notifyPhoto = pyqtSignal(bytes, str)   # ekran görüntüsü (bildirim tikine bağlı)
    otpModeChanged = pyqtSignal(bool)  # True: OTP bekleniyor (komutlar kısıtlı)
    otpRequested = pyqtSignal(str)     # OTP isteme mesajı (yanıt zorlamalı gönderilir)
    stateChanged = pyqtSignal(str)     # izlenen oyun durumu (STATE_LABELS anahtarı)
    busyChanged = pyqtSignal(bool)
    optionsChanged = pyqtSignal(dict)  # kayıtlı Confirm konumu güncellendi

    def __init__(self, input_service, app_state, credentials, title_provider,
                 log_folder, parent=None):
        super().__init__(parent)
        self._input = input_service
        self._state = app_state
        self._creds = credentials
        self._title_provider = title_provider
        self._log_path = os.path.join(log_folder or ".", LOG_FILE)
        self.finder = TemplateFinder()
        self.typer = LoginTyper(input_service, app_state)

        # GUI thread'i yazar, izleyici thread okur (basit değerler)
        self.alarm_enabled = False
        self.relogin_enabled = False
        self.launcher_path = ""
        self.confirm_pos = None          # (x/genişlik, y/yükseklik)
        self.otp_enabled = False
        self.server_index = 0            # 0 = sunucu seçme (OTP sonrası dur), 1..N
        self.channel_index = 1
        self.character_name = ""         # boş = karakter seçim ekranında dur
        self.after_login = AFTER_NOTHING  # giriş tamamlanınca yapılacak iş
        self._prompt_kind = "otp"        # Telegram'dan beklenen yanıt: otp | captcha
        self._telegram_initiated = False  # zincir Telegram komutuyla mı başladı
        self.otp_channel_ready = lambda: False   # ana pencere: Telegram eşleşmiş mi
        # Ana pencere: canlı HP/MP okuması ve o okumaya GÜVENİLİR mi (ekran
        # modunda oyun öndeyse ya da arka plan modundaysa güvenilir).
        self.live_provider = lambda: {}
        self.live_trusted = lambda: False

        # Durum izleme
        self._reported_state = None
        self._candidate_state = None
        self._candidate_since = 0.0
        self.last_state = None

        # OTP bekleme (izleyici thread bekler, GUI thread offer_otp ile doldurur)
        self._otp_lock = threading.Lock()
        self._otp_waiting = False
        self._otp_value = None
        self._otp_event = threading.Event()

        self.soft_notify = False       # yalnız 4 kritik olay Telegram'a gitsin

        self._stop = threading.Event()
        self._cancel = threading.Event()
        self._busy = False
        self._thread = None

    # ------------------------------------------------------------ yaşam
    def start(self):
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="dc-guard", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self.cancel()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def cancel(self):
        """Süren zinciri keser (panik / İptal)."""
        self._cancel.set()
        self.typer.cancel()

    def busy(self) -> bool:
        return self._busy

    def set_options(self, alarm, relogin, launcher_path, confirm_pos=None):
        self.alarm_enabled = bool(alarm)
        self.relogin_enabled = bool(relogin)
        self.launcher_path = launcher_path or ""
        if confirm_pos is not None:
            self.confirm_pos = confirm_pos

    # ------------------------------------------------------------ yardımcı
    def log(self, text):
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = "{}  {}".format(stamp, text)
        try:
            with open(self._log_path, "a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        except Exception:
            pass
        self.logLine.emit(line)

    def _set_busy(self, value):
        self._busy = bool(value)
        self.busyChanged.emit(self._busy)

    def _check(self):
        if self._stop.is_set() or self._cancel.is_set():
            raise Cancelled("İptal edildi.")
        if not self._state.input_allowed():
            raise Cancelled("Panik tuşu: zincir durduruldu.")

    def _sleep(self, seconds):
        end = time.monotonic() + seconds
        while True:
            self._check()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(0.1, left))

    def _title(self):
        try:
            title = (self._title_provider() or "").strip()
        except Exception:
            title = ""
        return title or DEFAULT_GAME_TITLE

    def _game_hwnd(self):
        return window_capture.find_game_window(self._title(), own_pid=os.getpid())

    @staticmethod
    def _beep(pattern):
        if winsound is None:
            return
        for freq, dur, pause in pattern:
            try:
                winsound.Beep(int(freq), int(dur))
            except Exception:
                pass
            time.sleep(pause)

    def _alarm_async(self, pattern):
        threading.Thread(target=self._beep, args=(pattern,), daemon=True).start()

    def _click(self, x, y, what):
        if not self._input.click_direct(x, y):
            raise LoginAborted(
                "{} tıklanamadı. Oyun yönetici olarak çalışıyorsa bu programı da "
                "YÖNETİCİ olarak başlat.".format(what))

    # ------------------------------------------------------------ izleme döngüsü
    def _loop(self):
        grabber = window_capture.WindowGrabber(self._game_hwnd)
        try:
            while not self._stop.is_set():
                if not self._busy:
                    try:
                        self._monitor_tick(grabber)
                    except Exception as exc:                 # izleme asla ölmesin
                        self.log("İzleme hatası: {}".format(exc))
                        self._stop.wait(5.0)
                self._stop.wait(POLL_S)
        finally:
            grabber.close()

    # ------------------------------------------------------------ durum kontrolü
    def _classify(self, frame, alive=True):
        """Kareden oyun durumu (STATE_LABELS anahtarı)."""
        if not alive:
            return "closed"
        if frame is None:
            return "open"
        if self.finder.find(frame, "dc_text", TH_DC) is not None:
            return "dc"
        if self.finder.find(frame, "otp_error_text", TH_OTP_ERROR) is not None:
            return "otp_error"
        # OTP ekranı mı, yoksa OTP giriş kuyruğu mu?
        # Cancel butonu hem OTP kuyruğunda hem sunucu sırasında aynı görsel.
        # OTP başlığı (otp_text) + Cancel → OTP giriş kuyruğu.
        # OTP başlığı tek başına → asıl OTP giriş ekranı.
        # Cancel tek başına → sunucu sırası.
        _otp_hdr = self.finder.find(frame, "otp_text", TH_OTP) is not None
        _cancel   = self.finder.find(frame, "queue_cancel", TH_SCREEN) is not None
        if _otp_hdr and _cancel:
            return "otp_queue"
        if _otp_hdr:
            return "otp"
        if self.finder.find(frame, "login_id", TH_LOGIN) is not None:
            return "login"
        if self.finder.find(frame, "captcha_mismatch_text", TH_SCREEN) is not None:
            return "captcha_error"
        if self.finder.find(frame, "captcha_text", TH_SCREEN) is not None:
            return "captcha"
        if self.finder.find(frame, "notice_title", TH_SCREEN) is not None:
            return "notice"
        if self.finder.find(frame, "charselect_start", TH_SCREEN) is not None:
            return "charselect"
        if _cancel:
            return "queue"
        if self.finder.find(frame, "server_header", TH_SCREEN) is not None:
            return "server"
        live = self._live()
        if live is None:
            return "open"
        hp, present = live.get("hp_percent"), live.get("hp_present", False)
        if hp is None:
            return "open"
        if present and hp > 0.5:
            return "ingame"
        if present and hp <= 0.5:
            return "dead"
        return "open"           # HP barı görünmüyor: menü/yükleme ekranı olabilir

    def _live(self):
        try:
            if not self.live_trusted():
                return None
            return dict(self.live_provider() or {})
        except Exception:
            return None

    def current_state(self, grabber=None):
        """(durum, kare). Her thread'den çağrılabilir (kendi yakalayıcısını açar)."""
        hwnd = self._game_hwnd()
        if not hwnd:
            return "closed", None
        if grabber is None:
            frame, _origin = self._grab_window(hwnd)
        else:
            frame, _origin = grabber.grab()
        return self._classify(frame), frame

    def _monitor_tick(self, grabber):
        state, frame = self.current_state(grabber)
        if state == "dc" and (self.alarm_enabled or self.relogin_enabled):
            self._handle_dc(grabber)
            self._reported_state = self._candidate_state = None
            return
        now = time.monotonic()
        if state != self._candidate_state:
            self._candidate_state, self._candidate_since = state, now
        if state == self._reported_state:
            return
        hold = STATE_HOLD_S.get(state, STATE_HOLD_DEFAULT_S)
        if now - self._candidate_since < hold:
            return
        previous, self._reported_state = self._reported_state, state
        self.last_state = state
        self.stateChanged.emit(state)
        if previous is None:
            return                              # ilk okuma: bildirim yok
        self._announce_change(previous, state, frame)

    def _announce_change(self, previous, state, frame):
        text = None
        photo = False
        if state == "dead":
            text, photo = "💀 Karakter ÖLDÜ (HP %0).", True
            self._alarm_async(FAIL_BEEP)
        elif previous == "dead" and state == "ingame":
            text = "✨ Karakter dirildi, HP geri geldi."
        elif state == "closed" and previous in ("ingame", "dead", "open"):
            text = "❌ Oyun KAPANDI (pencere yok)."
            self._alarm_async(FAIL_BEEP)
        elif state == "dc":
            text, photo = ("⚠️ DC: karakter oyundan düştü (DC alarmı / yeniden gir "
                           "kapalı olduğu için işlem yapılmadı)."), True
        elif state == "login" and previous in ("ingame", "dead", "open"):
            text, photo = "⚠️ Oyun giriş ekranına döndü.", True
        if text:
            self.log("Durum: " + text)
            self.notify.emit(text)
            if photo and frame is not None:
                data = self._jpeg(frame)
                if data:
                    self.notifyPhoto.emit(data, text)

    @staticmethod
    def _jpeg(frame):
        try:
            import cv2

            ok, data = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            return data.tobytes() if ok else None
        except Exception:
            return None

    def status_report(self):
        """(/durum) metin + jpeg (oyun açık değilse jpeg None)."""
        state, frame = self.current_state()
        lines = ["📊 Durum: " + STATE_LABELS.get(state, state)]
        live = self._live()
        if live and state in ("ingame", "dead", "open"):
            hp, mp = live.get("hp_percent"), live.get("mp_percent")
            lines.append("HP: {} · MP: {}".format(
                "—" if hp is None else "%{:.0f}".format(hp),
                "—" if mp is None else "%{:.0f}".format(mp)))
        elif state in ("ingame", "open", "dead") and not live:
            lines.append("(HP/MP: oyun önde değil ya da kalibre değil — okunamadı)")
        if self._busy:
            lines.append("⏳ Şu an bir giriş işlemi sürüyor.")
        if self._otp_waiting:
            lines.append("🔐 OTP bekleniyor.")
        return state, "\n".join(lines), (self._jpeg(frame) if frame is not None else None)

    # ------------------------------------------------------------ /oyunagir
    def enter_game(self):
        """Telegram /oyunagir: duruma göre gereken adımdan başlar. Hemen döner."""
        if self._busy:
            self.message.emit("⏳ Zaten bir giriş işlemi sürüyor.")
            return False
        self._set_busy(True)                 # izleme döngüsü araya girmesin
        self._telegram_initiated = True      # OTP/captcha Telegram'dan istensin
        threading.Thread(target=self._run_chain, args=("Oyuna gir", self._enter_game),
                         name="enter-game", daemon=True).start()
        return True

    def _enter_game(self):
        state, frame = self.current_state()
        self.log("/oyunagir: durum = {}".format(state))
        if state in ("ingame", "dead", "open"):
            text = {
                "ingame": "✅ Karakter zaten oyunda.",
                "dead": "⚠️ Karakter oyunda ama ÖLÜ görünüyor (HP %0).",
                "open": "✅ Oyun zaten açık (giriş/DC ekranı değil). Ekran:",
            }[state]
            self.message.emit(text)
            data = self._jpeg(frame) if frame is not None else None
            if data:
                self.photo.emit(data, text)
            return
        self._msg("▶️ Oyuna giriş başlıyor (şu an: {}).".format(
            STATE_LABELS.get(state, state)))
        self._drive()

    def _run_chain(self, name, func):
        """Zincir çalıştırıcı: hata yakalama + bildirim tek yerde."""
        self._cancel.clear()
        self.typer._cancel.clear()
        self._set_busy(True)
        try:
            func()
        except Cancelled as exc:
            self.log("{} durdu: {}".format(name, exc))
            self.status.emit(str(exc), "idle")
            self.message.emit("⏹ {} durdu: {}".format(name, exc))
        except Reported as exc:
            self.status.emit(str(exc), "err")
        except LoginAborted as exc:
            self.log("HATA: {}".format(exc))
            self.status.emit(str(exc), "err")
            self.message.emit("❌ {}".format(exc))
            self._alarm_async(FAIL_BEEP)
        except Exception as exc:                             # pragma: no cover
            self.log("Beklenmeyen hata: {}".format(exc))
            self.status.emit("Beklenmeyen hata: {}".format(exc), "err")
            self.message.emit("❌ Beklenmeyen hata: {}".format(exc))
        finally:
            self._reported_state = self._candidate_state = None
            self._telegram_initiated = False
            self._set_busy(False)

    def relogin_now(self):
        """Elle tetikleme: DC beklemeden yeniden giriş zincirini başlatır.

        Oyun açıksa önce kapanması beklenir (10 sn), kapanmazsa iptal edilir —
        yani açık bir oyunun üstüne ikinci istemci asla açılmaz.
        """
        if self._busy:
            return False
        self._set_busy(True)
        threading.Thread(target=self._manual_relogin, name="relogin-now",
                         daemon=True).start()
        return True

    def _manual_relogin(self):
        self.log("Yeniden giriş elle başlatıldı.")
        self._run_chain("Yeniden giriş", self._relogin)

    # ------------------------------------------------------------ DC zinciri
    def _handle_dc(self, grabber):
        self._cancel.clear()
        self.typer._cancel.clear()
        self._set_busy(True)
        relogin = self.relogin_enabled
        try:
            self.log("DC: karakter oyundan düştü (Disconnected from server).")
            self.notify.emit("⚠️ DC: karakter oyundan düştü.{}".format(
                " Yeniden giriş başlıyor…" if relogin else ""))
            self.dcDetected.emit()
            self.status.emit("DC algılandı!", "err")
            if self.alarm_enabled:
                self._alarm_async([(880, 350, 0.12), (660, 350, 0.12)] * 3)
            self._press_confirm(grabber)
            if relogin:
                self._relogin()
            else:
                self.status.emit("DC sonrası Confirm'e basıldı.", "warn")
                self.notify.emit("Confirm'e basıldı (yeniden giriş kapalı).")
        except Cancelled as exc:
            self.log("Zincir durdu: {}".format(exc))
            self.status.emit(str(exc), "idle")
            self.notify.emit("⏹ Zincir durdu: {}".format(exc))
        except Reported as exc:
            self.status.emit(str(exc), "err")
        except LoginAborted as exc:
            self.log("HATA: {}".format(exc))
            self.status.emit(str(exc), "err")
            self.notify.emit("❌ {}".format(exc))
            self._alarm_async(FAIL_BEEP)
        except Exception as exc:                             # pragma: no cover
            self.log("Beklenmeyen hata: {}".format(exc))
            self.status.emit("Beklenmeyen hata: {}".format(exc), "err")
        finally:
            # Aynı çerçeve hâlâ ekrandaysa döngü onu hemen tekrar yakalamasın
            self._stop.wait(3.0)
            self._set_busy(False)

    def _dialog_state(self, grabber):
        """('closed' | 'gone' | 'present', frame, origin)"""
        hwnd = self._game_hwnd()
        if not hwnd or not window_capture.is_window_alive(hwnd):
            return "closed", None, (0, 0)
        frame, origin = grabber.grab()
        if frame is None:
            return "present", None, origin      # okunamadı: kapanmış sayma
        if self.finder.find(frame, "dc_text", TH_DC) is None:
            return "gone", frame, origin
        return "present", frame, origin

    def _press_confirm(self, grabber):
        for round_no in range(1, CONFIRM_ROUNDS + 1):
            self._check()
            hwnd = self._game_hwnd()
            if not hwnd:
                return
            window_capture.set_foreground(hwnd, timeout=1.0)
            frame, origin = grabber.grab()
            if frame is None:
                raise LoginAborted("Oyun görüntüsü alınamadı.")
            h, w = frame.shape[:2]
            point, how = None, ""
            if round_no == 1 and self.confirm_pos:
                point = (int(self.confirm_pos[0] * w), int(self.confirm_pos[1] * h))
                how = "kayıtlı konum"
            else:
                match = self.finder.find(frame, "dc_confirm", TH_CONFIRM)
                if match is not None:
                    point = match.center()
                    how = "arandı ({:.2f})".format(match.score)
                    self.confirm_pos = (point[0] / float(w), point[1] / float(h))
                    self.optionsChanged.emit({"confirm_pos": list(self.confirm_pos)})
            if point is None:
                self.log("Confirm düğmesi bulunamadı (tur {}).".format(round_no))
            else:
                self._click(origin[0] + point[0], origin[1] + point[1], "Confirm")
                self.log("Confirm'e tıklandı ({}, tur {}).".format(how, round_no))

            # Çerçeve kapanana / oyun kapanana kadar en çok 10 sn bekle
            end = time.monotonic() + CONFIRM_RETRY_S
            while time.monotonic() < end:
                self._sleep(0.5)
                state, _f, _o = self._dialog_state(grabber)
                if state in ("closed", "gone"):
                    self.log("DC çerçevesi kapandı ({}).".format(
                        "oyun kapandı" if state == "closed" else "çerçeve gitti"))
                    return
            self.log("10 sn geçti, çerçeve hâlâ ekranda — düğme aranıp tekrar denenecek.")
        raise LoginAborted("Confirm {} denemede kapatılamadı.".format(CONFIRM_ROUNDS))

    def _require_account(self):
        if not self._creds.has_account():
            raise LoginAborted("Kayıtlı hesap yok (Hızlı Giriş sekmesinden kaydet).")

    def _relogin(self):
        self._require_account()
        path = self.launcher_path
        if not path or not os.path.isfile(path):
            raise LoginAborted("Yeniden giriş: Launcher yolu geçersiz ({}).".format(path or "boş"))

        # 1) oyunun kapanmasını bekle (Confirm çerçeveyi kapatınca oyun kapanıyor)
        self.status.emit("Oyunun kapanması bekleniyor…", "warn")
        end = time.monotonic() + GAME_CLOSE_WAIT_S
        while self._game_hwnd():
            if time.monotonic() >= end:
                raise LoginAborted(
                    "Oyun 10 sn içinde kapanmadı — ikinci istemci açılmasın diye "
                    "yeniden giriş iptal edildi.")
            self._sleep(0.5)
        self.log("Oyun kapandı.")

        # 2) buradan sonrası aşama sürücüsünde: launcher → giriş → OTP → … → oyun
        self._drive()

    def _stage_launch(self):
        """Aşama 'closed': launcher → START → oyunun giriş ekranına gelmesi."""
        self._require_account()
        path = self.launcher_path
        if not path or not os.path.isfile(path):
            raise LoginAborted("Launcher yolu geçersiz ({}) — Hızlı Giriş sekmesinden "
                               "seç.".format(path or "boş"))
        # launcher → START (bağlantı yoksa launcher yeniden başlatılır)
        self._launch_and_start(path)
        self.status.emit("Oyunun açılması bekleniyor (1 dk)…", "warn")
        hwnd, match, _origin = self._wait_login_screen(GAME_OPEN_WAIT_S)
        if match is None:
            raise LoginAborted("Oyun 1 dk içinde giriş ekranına gelmedi.")
        self.log("Giriş ekranı açıldı.")

    def _login_on_screen(self, hwnd, match):
        """Giriş ekranı açıkken: ID kutusu → hızlı giriş → beklenen ekranı bekle."""
        creds = self._creds
        self._bring_front(hwnd, "Oyun penceresi")
        self._sleep(0.4)
        frame, origin = self._grab_window(hwnd)
        fresh = self.finder.find(frame, "login_id", TH_LOGIN)
        if fresh is not None:
            match = fresh
        # Ekran ortasına tıkla: odak garantisi
        if frame is not None:
            h, w = frame.shape[:2]
            self._click(origin[0] + w // 2, origin[1] + h // 2, "ekran ortası")
            self._sleep(0.3)
        # ID kutusuna tıkla
        self._bring_front(hwnd, "Oyun penceresi")
        bx, by = match.point(*LOGIN_ID_BOX)
        self._click(origin[0] + bx, origin[1] + by, "ID kutusu")
        self.log("ID kutusuna tıklandı.")
        self._sleep(0.5)
        self.status.emit("Hızlı giriş yazılıyor…", "warn")
        self.typer._cancel.clear()
        self.typer.type_login(creds.username, creds.password, hwnd)
        self.log("Kullanıcı adı / şifre gönderildi.")
        # ENTER sonrası beklenen ekranı bekle
        self._sleep(random.uniform(0.8, 1.5))   # ENTER sonrası insansı bekleme
        nxt, _f, _o, _hw = self._wait_screen(
            {"otp_queue", "otp", "notice", "server", "ingame", "dead", "queue"}, 35.0)
        if nxt is None:
            self._report_problem(
                "⚠️ Giriş ENTER'ından sonra 35 sn içinde beklenen ekran gelmedi. Ekran:",
                with_photo=True)
            raise Reported("Giriş sonrası ekran gelmedi.")

    # ------------------------------------------------------------ giriş sonrası
    def _msg(self, text, soft=False):
        """message.emit sarmalayıcı: soft_notify açıksa yalnız soft=True olanlar gönderilir."""
        if not self.soft_notify or soft:
            self.message.emit(text)

    def _report_problem(self, text, with_photo=False):
        """Önemli sorun: log + kısa bip bip + Telegram (tike bakılmaksızın)."""
        self.log(text)
        self.message.emit(text)      # hatalar soft_notify'dan bağımsız HER ZAMAN gönderilir
        if with_photo:
            self._send_screenshot(text if len(text) < 200 else "")
        self._alarm_async(FAIL_BEEP)

    def _send_screenshot(self, caption, soft=False):
        """Ekran görüntüsü gönder. soft=True ise soft_notify modunda da gönderilir."""
        hwnd = self._game_hwnd()
        frame = None
        if hwnd:
            frame, _origin = self._grab_window(hwnd)
        if frame is None:
            return
        try:
            import cv2

            ok, data = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if ok and (not self.soft_notify or soft):
                self.photo.emit(data.tobytes(), caption)
        except Exception:
            pass

    def _game_screen(self):
        """('closed'|'dc'|'otp_error'|'otp'|'login'|'other', frame, origin)."""
        hwnd = self._game_hwnd()
        if not hwnd:
            return "closed", None, (0, 0)
        frame, origin = self._grab_window(hwnd)
        if frame is None:
            return "other", None, origin
        if self.finder.find(frame, "dc_text", TH_DC) is not None:
            return "dc", frame, origin
        if self.finder.find(frame, "otp_error_text", TH_OTP_ERROR) is not None:
            return "otp_error", frame, origin
        if self.finder.find(frame, "otp_text", TH_OTP) is not None:
            return "otp", frame, origin
        if self.finder.find(frame, "login_id", TH_LOGIN) is not None:
            return "login", frame, origin
        return "other", frame, origin

    def _wait_after_login(self, timeout):
        """Giriş ENTER'ından sonra: 'otp' | 'closed' | 'dc' | 'otp_error' | 'timeout'."""
        end = time.monotonic() + timeout
        closed_since = None
        while True:
            self._check()
            screen, _f, _o = self._game_screen()
            if screen in ("otp", "dc", "otp_error"):
                return screen
            if screen == "closed":
                # pencere bir an kaybolup gelebilir: 2 sn kapalı kalırsa kapandı say
                closed_since = closed_since or time.monotonic()
                if time.monotonic() - closed_since >= 2.0:
                    return "closed"
            else:
                closed_since = None
            if time.monotonic() >= end:
                return "closed" if closed_since is not None else "timeout"
            self._sleep(0.7)

    # ------------------------------------------------------------ OTP iste
    def otp_waiting(self) -> bool:
        return self._otp_waiting

    def prompt_kind(self) -> str:
        """Beklenen yanıt türü: 'otp' ya da 'captcha' (yalnız beklerken anlamlı)."""
        return self._prompt_kind

    def offer_otp(self, text):
        """Telegram'dan gelen yanıt (GUI thread). Döndürür: kullanıcıya cevap metni.

        Hem OTP hem captcha yanıtı buradan geçer; beklenen türe göre doğrulanır.
        """
        value = "".join(ch for ch in (text or "") if not ch.isspace())
        for prefix in ("/otp", "/captcha"):
            if value.lower().startswith(prefix):
                value = value[len(prefix):]
        with self._otp_lock:
            if not self._otp_waiting:
                return "Şu an OTP / captcha beklenmiyor."
            if self._prompt_kind == "captcha":
                if len(value) != 4 or not value.isalnum() or not value.isascii():
                    return ("Captcha 4 karakter olmalı (harf/rakam, büyük-küçük harf "
                            "önemli). Tekrar yaz.")
                self._otp_value = value
                self._otp_event.set()
                return "👍 Captcha alındı, giriliyor…"
            if len(value) != 6 or not value.isdigit():
                return "OTP 6 haneli rakam olmalı. Tekrar yaz."
            self._otp_value = value
            self._otp_event.set()
        return "👍 OTP alındı, giriliyor…"

    def _ask_otp(self, attempt):
        prefix = "🔐 OTP ekranı açık." if attempt == 1 else "🔁 Yeni OTP gerekli."
        return self._ask_prompt(
            "otp", OTP_WAIT_S,
            "{}\n\n🔒 OTP MODU: yalnızca 6 haneli kodu yaz ({} dk içinde).\n"
            "Bu sırada komutlar kapalı — vazgeçmek için /iptal.".format(
                prefix, int(OTP_WAIT_S // 60)),
            "OTP", attempt)

    def _ask_prompt(self, kind, wait_s, request_text, label, attempt):
        """Telegram'dan tek bir yanıt ister (OTP / captcha) ve bekler."""
        with self._otp_lock:
            self._otp_value = None
            self._otp_event.clear()
            self._prompt_kind = kind
            self._otp_waiting = True
        self.otpModeChanged.emit(True)
        try:
            self.otpRequested.emit(request_text)
            self._beep(OTP_BEEP)
            self.status.emit("Telegram'dan {} bekleniyor ({} dk)…".format(
                label, int(wait_s // 60)), "warn")
            self.log("Kullanıcıdan {} istendi (deneme {}).".format(label, attempt))
            end = time.monotonic() + wait_s
            while not self._otp_event.is_set():
                self._check()
                if time.monotonic() >= end:
                    self._report_problem("⏰ {} süresi doldu ({} dk yanıt gelmedi). "
                                         "Giriş durduruldu.".format(label, int(wait_s // 60)))
                    raise Reported("{} süresi doldu.".format(label))
                if not self._game_hwnd():
                    self._report_problem("❌ {} beklenirken oyun kapandı.".format(label))
                    raise Reported("{} beklenirken oyun kapandı.".format(label))
                self._otp_event.wait(0.3)
            with self._otp_lock:
                return self._otp_value
        finally:
            with self._otp_lock:
                self._otp_waiting = False
            self.otpModeChanged.emit(False)

    def _type_otp(self, code):
        hwnd = self._game_hwnd()
        if not hwnd:
            raise LoginAborted("OTP yazılacakken oyun penceresi yok.")
        self._bring_front(hwnd, "Oyun penceresi")
        self._sleep(0.3)
        frame, origin = self._grab_window(hwnd)
        match = self.finder.find(frame, "otp_text", TH_OTP)
        if match is None:
            raise LoginAborted("OTP kutusu bulunamadı (OTP ekranı kapanmış olabilir).")
        bx, by = match.point(*OTP_BOX)
        self._bring_front(hwnd, "Oyun penceresi")
        self._click(origin[0] + bx, origin[1] + by, "OTP kutusu")
        self._sleep(0.4)
        self.typer.type_and_enter(code, hwnd)
        self.log("OTP yazıldı (******), ENTER'a basıldı.")

    def _wait_otp_result(self):
        """'accepted' | 'error' | 'closed' | 'dc' | 'still'."""
        end = time.monotonic() + OTP_RESULT_S
        gone_since = None
        closed_since = None
        while True:
            self._check()
            screen, _f, _o = self._game_screen()
            if screen in ("otp_error", "dc"):
                return "error" if screen == "otp_error" else "dc"
            if screen == "login":
                return "login"
            if screen == "closed":
                closed_since = closed_since or time.monotonic()
                if time.monotonic() - closed_since >= 2.0:
                    return "closed"
            else:
                closed_since = None
            if screen in ("otp", "closed"):
                gone_since = None
            else:
                gone_since = gone_since or time.monotonic()
                if time.monotonic() - gone_since >= OTP_STABLE_S:
                    return "accepted"
            if time.monotonic() >= end:
                return "closed" if closed_since is not None else "still"
            self._sleep(0.5)

    def _press_otp_error_confirm(self):
        for _ in range(3):
            hwnd = self._game_hwnd()
            if not hwnd:
                return
            self._bring_front(hwnd, "Oyun penceresi")
            frame, origin = self._grab_window(hwnd)
            match = self.finder.find(frame, "otp_error_confirm", TH_CONFIRM)
            if match is None:
                if self.finder.find(frame, "otp_error_text", TH_OTP_ERROR) is None:
                    return                          # hata çerçevesi zaten kapandı
                self._sleep(1.0)
                continue
            cx, cy = match.center()
            self._click(origin[0] + cx, origin[1] + cy, "OTP hata Confirm")
            self.log("OTP hata çerçevesinde Confirm'e basıldı.")
            nxt, _f, _o, _hw = self._wait_screen({"otp", "notice", "server"}, 10.0)
            if nxt is not None:
                return
        raise LoginAborted("OTP hata çerçevesi kapatılamadı.")

    def _otp_flow(self, force=False):
        # Telegram'dan /oyunagir ile başlatıldıysa kullanıcı zaten Telegram'da:
        # "OTP iste" tiki kapalı olsa bile OTP Telegram'dan istenir.
        manual = None
        if not (self.otp_enabled or force or self._telegram_initiated):
            manual = ("🔐 OTP ekranı açık — OTP'yi OYUNA elle gir (\"OTP iste\" tiki "
                      "kapalı). {} dk bekleniyor, girince giriş kaldığı yerden sürer.")
        elif not self.otp_channel_ready():
            manual = ("🔐 OTP ekranı açık — Telegram bağlı değil, OTP'yi OYUNA elle gir. "
                      "{} dk bekleniyor, girince giriş kaldığı yerden sürer.")
        if manual:
            # Elle giriş: OTP ekranı kapanana kadar bekle; sonra sürücü devam eder.
            self.notify.emit(manual.format(int(OTP_WAIT_S // 60)))
            self._beep(OTP_BEEP)
            self.status.emit("OTP ekranında — OTP'yi oyuna gir.", "warn")
            end = time.monotonic() + OTP_WAIT_S
            while self.current_state()[0] in ("otp", "otp_error"):
                if time.monotonic() >= end:
                    self._report_problem("⏰ OTP {} dk içinde girilmedi.".format(
                        int(OTP_WAIT_S // 60)))
                    raise Reported("OTP girilmedi.")
                self._sleep(1.0)
            return
        for attempt in range(1, OTP_MAX_TRIES + 1):
            code = self._ask_otp(attempt)
            self.status.emit("OTP yazılıyor…", "warn")
            self._type_otp(code)
            result = self._wait_otp_result()
            if result == "accepted":
                self.log("OTP kabul edildi.")
                self.status.emit("OTP kabul edildi.", "ok")
                self._msg("✅ OTP kabul edildi.")
                # OTP sonrası geçiş ekranlarını bekle (notice / server / charselect).
                # ingame burada direkt gelmez; live scanner'ın eski HP değerleriyle
                # false-positive oluşmasın diye bekliyoruz.
                self._wait_screen(
                    {"notice", "server", "charselect", "login", "closed", "dc"},
                    SCREEN_WAIT_S,
                )
                return                       # sonraki aşamaya sürücü karar verir
            if result == "closed":
                self._report_problem("❌ OTP girildikten sonra OYUN KAPANDI.")
                raise Reported("OTP sonrası oyun kapandı.")
            if result == "login":
                self._report_problem("❌ OTP sonrası giriş ekranına geri dönüldü.",
                                     with_photo=True)
                raise Reported("OTP sonrası giriş ekranına dönüldü.")
            if result == "dc":
                self._report_problem("❌ OTP sonrası sunucu bağlantısı koptu.", with_photo=True)
                raise Reported("OTP sonrası bağlantı koptu.")
            if result == "error":
                self.log("OTP hatalı (OTP Error).")
                self._msg("❌ OTP hatalı / reddedildi (OTP Error). Confirm'e "
                                  "basılıyor…")
                self._press_otp_error_confirm()
                continue
            # 'still': ekran değişmedi
            self.log("OTP girildi ama ekran değişmedi.")
            self._report_problem("⚠️ OTP girildi ama OTP ekranı hâlâ açık. Ekran:",
                                 with_photo=True)
        self._report_problem("❌ OTP {} denemede kabul edilmedi, giriş durduruldu.".format(
            OTP_MAX_TRIES))
        raise Reported("OTP {} denemede kabul edilmedi.".format(OTP_MAX_TRIES))

    # ------------------------------------------------------------ OTP sonrası
    def _wait_screen(self, wanted, timeout):
        """İstenen ekranlardan biri gelene kadar bekler → (durum, kare, orijin, hwnd).

        Oyun kapanır ya da DC gelirse bildirip durur."""
        end = time.monotonic() + timeout
        closed_since = None
        while True:
            self._check()
            hwnd = self._game_hwnd()
            if not hwnd:
                closed_since = closed_since or time.monotonic()
                if time.monotonic() - closed_since >= 2.0:
                    self._report_problem("❌ Oyun KAPANDI (sunucu seçimi sırasında).")
                    raise Reported("Sunucu seçimi sırasında oyun kapandı.")
            else:
                closed_since = None
                frame, origin = self._grab_window(hwnd)
                state = self._classify(frame) if frame is not None else "open"
                if state == "dc":
                    self._report_problem("❌ Sunucu bağlantısı koptu (Disconnected).",
                                         with_photo=True)
                    raise Reported("Sunucu seçimi sırasında bağlantı koptu.")
                if state in wanted:
                    return state, frame, origin, hwnd
            if time.monotonic() >= end:
                return None, None, None, hwnd
            self._sleep(1.0)

    def _double_click(self, x, y, what):
        self._click(x, y, what)
        time.sleep(random.uniform(0.07, 0.13))
        self._click(x, y, what)

    def _server_name(self):
        if not self.server_index or self.server_index > len(SERVER_NAMES):
            return None
        return SERVER_NAMES[self.server_index - 1]

    # ------------------------------------------------------------ aşama sürücüsü
    def _stage_number(self, state):
        key = STAGE_OF.get(state, state)
        for index, (name, title) in enumerate(STAGES, start=1):
            if name == key:
                return index, title
        return None, STATE_LABELS.get(state, state)

    def _drive(self):
        """Oyuna girene kadar: ekrana bak → aşamayı belirle → o aşamanın işini yap.

        Her aşama değişiminde Telegram'a "📍 Aşama n/8" bildirimi gider. Bir aşama
        sınırından fazla tekrarlanırsa (ilerlemiyorsa) ya da tanınmayan ekran
        uzun sürerse ekran görüntüsüyle durur — sessizce beklemez.
        """
        counts = {}
        last_stage = None
        unknown_since = None
        deadline = time.monotonic() + DRIVE_TIMEOUT_S
        total = len(STAGES)
        while True:
            self._check()
            if time.monotonic() >= deadline:
                self._report_problem("⏰ Giriş {} dk içinde tamamlanamadı. Ekran:".format(
                    DRIVE_TIMEOUT_S // 60), with_photo=True)
                raise Reported("Giriş zaman aşımı.")
            state, frame = self.current_state()

            if state in ("open",):
                # Yükleme / geçiş ekranı: tanıdık bir ekran gelmesini bekle
                unknown_since = unknown_since or time.monotonic()
                if time.monotonic() - unknown_since >= UNKNOWN_WAIT_S:
                    self._report_problem(
                        "⚠️ {} sn'dir tanınmayan bir ekran var (son aşama: {}). Ekran:".format(
                            int(UNKNOWN_WAIT_S),
                            self._stage_number(last_stage)[1] if last_stage else "—"),
                        with_photo=True)
                    raise Reported("Tanınmayan ekranda takıldı.")
                self._sleep(1.0)
                continue
            unknown_since = None

            stage = STAGE_OF.get(state, state)
            if stage != last_stage:
                number, title = self._stage_number(state)
                self.log("Aşama {}/{}: {}.".format(number, total, title))
                self.status.emit("Aşama {}/{}: {}".format(number, total, title), "warn")
                self._msg("📍 Aşama {}/{} — {}".format(number, total, title),
                          soft=(stage == "otp"))
                last_stage = stage

            if stage == "ingame":
                self._msg("✅ Oyundasın.", soft=True)
                self._send_screenshot("Oyun içi", soft=True)
                self.status.emit("Oyunda.", "ok")
                self._after_login()
                return

            if state == "otp_queue":
                deadline += self._wait_otp_queue()    # OTP kuyruk süresi sayılmaz
                continue
            if state == "queue":
                deadline += self._wait_queue()        # sunucu sıra süresi sayılmaz
                continue

            counts[state] = counts.get(state, 0) + 1
            if counts[state] > STAGE_LIMITS.get(state, 4):
                self._report_problem(
                    "❌ '{}' aşaması {} kez denendi ama ilerlemiyor — durduruldu. "
                    "Ekran:".format(STATE_LABELS.get(state, state), counts[state] - 1),
                    with_photo=True)
                raise Reported("Aşama ilerlemiyor: {}.".format(state))

            if self._run_stage(state, frame):
                return                                   # oyuna girildi / bilerek duruldu

    def _run_stage(self, state, frame):
        """Tek bir aşamanın işi. True = akış bitti (oyunda / bilerek durdu)."""
        hwnd = self._game_hwnd()
        if state == "closed":
            self._stage_launch()
        elif state == "dc":
            grabber = window_capture.WindowGrabber(self._game_hwnd)
            try:
                self._press_confirm(grabber)
            finally:
                grabber.close()
            self._wait_game_closed()
        elif state == "login":
            frame, _origin = self._grab_window(hwnd)
            match = self.finder.find(frame, "login_id", TH_LOGIN) if frame is not None else None
            if match is None:
                return False                              # bir sonraki turda tekrar bak
            self._require_account()
            self._login_on_screen(hwnd, match)
        elif state in ("otp", "otp_error"):
            if state == "otp_error":
                self._press_otp_error_confirm()
            self._otp_flow(force=self._telegram_initiated)
        elif state == "notice":
            frame, origin = self._grab_window(hwnd)
            self._press_screen_button(hwnd, frame, origin, "notice_confirm", "Notice Confirm")
            nxt, _f, _o, _hw = self._wait_screen(
                {"server", "login", "ingame", "dead"}, 15.0)
            if nxt is None:
                self._report_problem(
                    "⚠️ Notice Confirm'den sonra 15 sn içinde beklenen ekran gelmedi. Ekran:",
                    with_photo=True)
                raise Reported("Notice sonrası ekran gelmedi.")
        elif state == "server":
            name = self._server_name()
            if name is None:
                self._msg("⏸ Sunucu seçim ekranındasın ama Hızlı Giriş sekmesinde "
                                  "SUNUCU SEÇİLMEMİŞ — burada duruldu. Sunucu/kanal "
                                  "seçip /oyunagir yaz.")
                self._send_screenshot("Sunucu seçim ekranı")
                self.status.emit("Sunucu seçilmemiş — sunucu ekranında duruldu.", "warn")
                return True
            frame, origin = self._grab_window(hwnd)
            self._select_server(hwnd, frame, origin, name)
            # Kanal çift tıktan sonra captcha gelebilir de gelmeyebilir de;
            # bilinen bir sonraki ekranı bekle (sabit sleep yerine).
            next_s, _f, _o, _hw = self._wait_screen(
                {"captcha", "captcha_error", "charselect", "notice", "queue"},
                SCREEN_WAIT_S,
            )
            if next_s is None:
                self._report_problem(
                    "⚠️ Kanal seçiminden sonra {} sn içinde beklenen ekran (captcha / "
                    "karakter seçimi / duyuru / sıra) gelmedi. Ekran:".format(int(SCREEN_WAIT_S)),
                    with_photo=True)
                raise Reported("Kanal sonrası ekran gelmedi.")
        elif state in ("captcha", "captcha_error"):
            self._captcha_flow()
        elif state == "charselect":
            self._select_character()
            return True                                   # oyuna girdi ya da bilerek durdu
        return False

    def _queue_visible(self):
        hwnd = self._game_hwnd()
        if not hwnd:
            return None
        frame, _origin = self._grab_window(hwnd)
        if frame is None:
            return None
        return self.finder.find(frame, "queue_cancel", TH_SCREEN) is not None

    def _wait_otp_queue(self):
        """OTP giriş kuyruğu: Cancel butonu kaybolana kadar bekler. Geçen süreyi döner."""
        start = time.monotonic()
        self.log("OTP giriş kuyruğu — sırada bekleniyor.")
        self.status.emit("OTP giriş kuyruğunda bekleniyor…", "warn")
        self._msg("⏳ OTP giriş kuyruğundayız. Sıra bitince OTP ekranı açılacak.")
        self._send_screenshot("OTP giriş kuyruğu")
        self._sleep(random.uniform(1.5, 2.5))   # insansı başlangıç gecikmesi
        exit_since = None
        while True:
            self._check()
            elapsed = time.monotonic() - start
            if elapsed >= QUEUE_WAIT_S:
                self._report_problem(
                    "⏰ {} dk OTP kuyruğunda beklendi, sıra bitmedi — durduruldu. "
                    "Ekran:".format(QUEUE_WAIT_S // 60), with_photo=True)
                raise Reported("OTP giriş kuyruğu bitmedi.")
            state, _frame = self.current_state()
            if state == "closed":
                return time.monotonic() - start
            if state == "dc":
                self._report_problem("❌ OTP kuyruğunda beklenirken bağlantı koptu.",
                                     with_photo=True)
                raise Reported("OTP kuyruğunda beklenirken DC.")
            if state not in ("otp_queue", "queue"):
                exit_since = exit_since or time.monotonic()
                if time.monotonic() - exit_since >= QUEUE_GONE_S:
                    minutes = (time.monotonic() - start) / 60.0
                    self.log("OTP kuyruğu bitti ({:.1f} dk).".format(minutes))
                    self._msg("✅ OTP kuyruğu bitti ({:.0f} dk), OTP ekranı bekleniyor.".format(
                        max(1, round(minutes))))
                    self._sleep(random.uniform(1.0, 2.0))   # kuyruk sonu insansı duraklama
                    return time.monotonic() - start
            else:
                exit_since = None
            self._sleep(QUEUE_POLL_S)

    def _wait_queue(self):
        """Sunucu sırası: queue dışı ekran gelene kadar bekler (tıklamaz). Geçen süreyi döner."""
        start = time.monotonic()
        self.log("Sunucu dolu — sırada bekleniyor.")
        self.status.emit("Sunucu dolu — sırada bekleniyor…", "warn")
        self._msg("⏳ Sunucu dolu, sıradasın. Sıra bitince otomatik devam edilecek.")
        self._send_screenshot("Sıra ekranı")
        exit_since = None
        while True:
            self._check()
            elapsed = time.monotonic() - start
            if elapsed >= QUEUE_WAIT_S:
                self._report_problem("⏰ {} dk sırada beklendi, sıra bitmedi — durduruldu. "
                                     "Ekran:".format(QUEUE_WAIT_S // 60), with_photo=True)
                raise Reported("Sunucu sırası bitmedi.")
            state, _frame = self.current_state()
            if state == "closed":
                return time.monotonic() - start      # oyun kapandı: sürücü halleder
            if state == "dc":
                self._report_problem("❌ Sırada beklenirken bağlantı koptu.", with_photo=True)
                raise Reported("Sırada beklenirken DC.")
            if state != "queue":
                exit_since = exit_since or time.monotonic()
                if time.monotonic() - exit_since >= QUEUE_GONE_S:
                    minutes = (time.monotonic() - start) / 60.0
                    self.log("Sıra bitti ({:.1f} dk), sonraki ekran: {}.".format(minutes, state))
                    self._msg("✅ Sıra bitti ({:.0f} dk), devam ediliyor.".format(
                        max(1, round(minutes))))
                    return time.monotonic() - start
            else:
                exit_since = None
            self._sleep(1.0)

    def _wait_game_closed(self):
        """DC Confirm'ünden sonra istemci kapanır; kapanmasını bekle."""
        end = time.monotonic() + GAME_CLOSE_WAIT_S
        while self._game_hwnd():
            if time.monotonic() >= end:
                raise LoginAborted(
                    "Oyun 10 sn içinde kapanmadı — ikinci istemci açılmasın diye "
                    "durduruldu.")
            self._sleep(0.5)
        self.log("Oyun kapandı.")

    def _press_screen_button(self, hwnd, frame, origin, template, what):
        match = self.finder.find(frame, template, TH_SCREEN)
        if match is None:
            raise LoginAborted("{} düğmesi bulunamadı.".format(what))
        self._bring_front(hwnd, "Oyun penceresi")
        cx, cy = match.center()
        self._click(origin[0] + cx, origin[1] + cy, what)
        self.log("{} düğmesine basıldı.".format(what))

    def _select_server(self, hwnd, frame, origin, server_name):
        header = self.finder.find(frame, "server_header", TH_SCREEN)
        if header is None:
            raise LoginAborted("Sunucu listesi okunamadı.")
        row = SERVER_ROWS.get(server_name, self.server_index) - 1
        sx, sy = header.point(SERVER_ROW0[0], SERVER_ROW0[1] + SERVER_ROW_STEP * row)
        self._bring_front(hwnd, "Oyun penceresi")
        self._click(origin[0] + sx, origin[1] + sy, "Sunucu " + server_name)
        self.log("Sunucuya tıklandı: {}.".format(server_name))
        self._sleep(random.uniform(1.1, 1.9))
        cx, cy = header.point(CHANNEL_DX, SERVER_ROW0[1] + SERVER_ROW_STEP * row
                              + CHANNEL_STEP * (self.channel_index - 1))
        self._bring_front(hwnd, "Oyun penceresi")
        self._double_click(origin[0] + cx, origin[1] + cy,
                           "Kanal {}{}".format(server_name, self.channel_index))
        self.log("Kanala çift tıklandı: {}{}.".format(server_name, self.channel_index))
        self._msg("🌐 {}{} kanalına giriliyor…".format(server_name, self.channel_index))

    def _captcha_flow(self):
        """Captcha: OCR dener; güven düşükse yeniler (maks AUTO_REFRESH_MAX kez, sonra Telegram)."""
        captcha_ocr.ensure_running()        # gömülü OCR sunucusunu gerekirse başlat
        for attempt in range(1, CAPTCHA_MAX_TRIES + 1):
            code = self._captcha_get_code(attempt)
            self._type_captcha(code)
            result = self._wait_captcha_result()
            if result == "accepted":
                self.log("Captcha kabul edildi.")
                self._msg("✅ Captcha kabul edildi.")
                return
            if result == "server":
                self._msg("⚠️ Captcha sonrası sunucu listesine dönüldü.")
                return
            self.log("Captcha reddedildi (Entered characters does not match).")
            self._msg("❌ Captcha yanlış girildi — uyarı kapatılıyor, yenisi "
                              "isteniyor…")
            self._sleep(1.0)
        self._report_problem("❌ Captcha {} denemede geçilemedi.".format(CAPTCHA_MAX_TRIES),
                             with_photo=True)
        raise Reported("Captcha geçilemedi.")

    def _captcha_get_code(self, attempt):
        """Captcha görselini yakalar ve OCR ile kod döner.

        Akış:
          1. Yüksek güven (≥MIN_CONFIDENCE): doğrudan kabul.
          2. Düşük güven: aynı görseli 2. kez OCR'a gönder.
             İki sonuç aynıysa düşük güvende kabul et (denesin, mismatch gelirse
             dış döngü tekrar girer).
          3. İki sonuç farklı veya OCR servisi yok: 10 sn bekle, yenile, 1 sn bekle.
          4. AUTO_REFRESH_MAX kez başarısızsa Telegram'a sor.

        Captcha_error (mismatch uyarısı) görülünce:
          - Hata kapatılır (Confirm)
          - 10 sn beklenir, yenile butonuna basılır, 1 sn beklenir
          - Yeni captcha okunur
        """
        for auto_try in range(1, AUTO_REFRESH_MAX + 1):
            state, frame, origin, hwnd = self._wait_screen(
                ("captcha", "captcha_error"), SCREEN_WAIT_S)
            if state == "captcha_error":
                self._dismiss_captcha_error(hwnd, frame, origin)
                self._sleep(CAPTCHA_REFRESH_WAIT_S)
                self._refresh_captcha(hwnd)
                self._sleep(1.0)
                state, frame, origin, hwnd = self._wait_screen(("captcha",), SCREEN_WAIT_S)
            if state is None:
                raise LoginAborted("Captcha ekranı kayboldu.")
            match = self.finder.find(frame, "captcha_text", TH_SCREEN)
            x1, y1 = match.point(CAPTCHA_IMAGE[0], CAPTCHA_IMAGE[1])
            x2, y2 = match.point(CAPTCHA_IMAGE[2], CAPTCHA_IMAGE[3])
            crop = frame[max(0, y1):y2, max(0, x1):x2]
            data = self._jpeg(crop if crop.size else frame)
            if data:
                self.photo.emit(data, "🧩 Captcha")
            prefix = ("🧩 Captcha geldi." if attempt == 1 and auto_try == 1
                      else "🔁 Yeni captcha.")
            ocr1 = captcha_ocr.recognize(crop if crop.size else None)
            if ocr1 is not None and ocr1[1] >= captcha_ocr.MIN_CONFIDENCE:
                code, confidence = ocr1
                self.log("Captcha OCR: {} (güven {:.2f}).".format(code, confidence))
                self._msg("🤖 Captcha otomatik okundu ({:.0f}% güven) → {}".format(
                    confidence * 100, code))
                return code
            # Güven düşük: 2. deneme ile tutarlılık kontrolü
            reason = ("OCR güveni düşük ({:.0f}%)".format(ocr1[1] * 100)
                      if ocr1 is not None else "OCR servisi bağlı değil")
            if ocr1 is not None:
                ocr2 = captcha_ocr.recognize(crop)
                if ocr2 is not None and ocr1[0] == ocr2[0]:
                    self.log("Captcha OCR tutarlı (düşük güven): {} ({:.0f}%/{:.0f}%).".format(
                        ocr1[0], ocr1[1] * 100, ocr2[1] * 100))
                    self._msg(
                        "🤖 Captcha düşük güvende deneniyor ({:.0f}%/{:.0f}%) → {}".format(
                            ocr1[1] * 100, ocr2[1] * 100, ocr1[0]))
                    return ocr1[0]
            # İki sonuç farklı veya OCR yok: yenile döngüsü
            if auto_try < AUTO_REFRESH_MAX:
                self._msg(
                    "⚠️ {} — 10 sn bekleniyor, captcha yenileniyor ({}/{})…".format(
                        reason, auto_try, AUTO_REFRESH_MAX - 1))
                self._sleep(CAPTCHA_REFRESH_WAIT_S)
                self._refresh_captcha(hwnd)
                self._sleep(1.0)
            else:
                # AUTO_REFRESH_MAX kez başarısız: Telegram'a sor
                if not self.otp_channel_ready():
                    self._report_problem(
                        "🧩 Captcha ekranı geldi; {} ve Telegram bağlı değil — "
                        "captcha'yı elle gir.".format(reason))
                    raise Reported("Captcha: OCR başarısız, Telegram bağlı değil.")
                self._msg(
                    "⚠️ {} kez OCR başarısız ({}) — Telegram'dan isteniyor.".format(
                        AUTO_REFRESH_MAX, reason), soft=True)
                return self._ask_prompt(
                    "captcha", CAPTCHA_WAIT_S,
                    "{} Resimdeki 4 karakteri yaz (büyük/küçük harf önemli, {} dk "
                    "içinde).\n\n🔒 CAPTCHA MODU: komutlar kapalı — vazgeçmek için "
                    "/iptal.".format(prefix, int(CAPTCHA_WAIT_S // 60)),
                    "Captcha", attempt)
        raise LoginAborted("Captcha kodu alınamadı.")   # normalde ulaşılmaz

    def _refresh_captcha(self, hwnd):
        """Captcha yenile butonunu ekranda arar (şablon eşleşmesi) ve tıklar."""
        frame, origin = self._grab_window(hwnd)
        if frame is None:
            self.log("Captcha yenile: pencere yakalanamadı.")
            return
        btn = self.finder.find(frame, "captcha_refresh", TH_SCREEN)
        if btn is None:
            self.log("Captcha yenile butonu bulunamadı; atlanıyor.")
            return
        cx, cy = btn.center()
        self._bring_front(hwnd, "Oyun penceresi")
        self._click(origin[0] + cx, origin[1] + cy, "Captcha yenile")
        self.log("Captcha yenile butonuna basıldı.")

    # ------------------------------------------------------------ karakter seçimi
    def _read_character(self, hwnd):
        """(ad, start eşleşmesi, kare, orijin) — ad Windows OCR ile okunur."""
        frame, origin = self._grab_window(hwnd)
        start = self.finder.find(frame, "charselect_start", TH_SCREEN) if frame is not None else None
        if start is None:
            return None, None, frame, origin
        x1, y1 = start.point(CHAR_NAME_BOX[0], CHAR_NAME_BOX[1])
        x2, y2 = start.point(CHAR_NAME_BOX[2], CHAR_NAME_BOX[3])
        name = win_ocr.read_text(frame[max(0, y1):y2, max(0, x1):x2])
        return name, start, frame, origin

    def _select_character(self):
        """Karakter seçim ekranı: klavye sol ok ile slotları gez → Start Game.

        Başlangıç slotu her zaman en sağdaki (4. slot). Sol ok ile sola doğru
        CHAR_SLOTS-1 kez geçiş yapılır; her geçişten sonra CHAR_SWITCH_WAIT_S
        beklenir ve slot okunur.
        """
        state, frame, origin, hwnd = self._wait_screen(("charselect",), SCREEN_WAIT_S)
        if state is None:
            self._report_problem("⚠️ Karakter seçim ekranı gelmedi. Ekran:", with_photo=True)
            raise Reported("Karakter seçim ekranı gelmedi.")
        target = win_ocr.normalize_name(self.character_name)
        if not target:
            self._msg("👤 Karakter seçim ekranındasın (karakter adı ayarlanmamış, "
                              "burada duruldu). Ekran:")
            self._send_screenshot("Karakter seçim ekranı")
            self.status.emit("Karakter seçim ekranında.", "ok")
            return
        self.status.emit("Karakter aranıyor: {}…".format(self.character_name), "warn")
        seen = []
        for step in range(CHAR_SLOTS):
            self._check()
            name, start, frame, origin = self._read_character(hwnd)
            if start is None:
                self._report_problem("⚠️ Karakter seçim ekranı kayboldu. Ekran:",
                                     with_photo=True)
                raise Reported("Karakter seçim ekranı kayboldu.")
            self.log("Karakter slotu okundu ({}): '{}'.".format(step + 1, name or "?"))
            if name and name not in seen:
                seen.append(name)
            if target and win_ocr.normalize_name(name) == target:
                self._press_start_game(hwnd, start, origin, name)
                return
            if step < CHAR_SLOTS - 1:
                self._bring_front(hwnd, "Oyun penceresi")
                self._input.key_event_locked(SC_LEFT, VK_LEFT, up=False, extended=True)
                time.sleep(0.08)
                self._input.key_event_locked(SC_LEFT, VK_LEFT, up=True, extended=True)
                self._sleep(CHAR_SWITCH_WAIT_S)
        self._report_problem(
            "❌ '{}' adlı karakter bu sunucuda bulunamadı. Görülen karakterler: {}".format(
                self.character_name, ", ".join(seen) or "—"), with_photo=True)
        raise Reported("Karakter bulunamadı.")

    def _press_start_game(self, hwnd, start, origin, name):
        cx, cy = start.center()
        self._bring_front(hwnd, "Oyun penceresi")
        self._click(origin[0] + cx, origin[1] + cy, "Start Game")
        self.log("Karakter seçildi: {} — Start Game'e basıldı.".format(name))
        self._msg("🎮 {} seçildi, Start Game'e basıldı…".format(name))
        end = time.monotonic() + SCREEN_WAIT_S
        while time.monotonic() < end:
            self._sleep(1.0)
            state, _frame = self.current_state()
            if state == "closed":
                self._report_problem("❌ Start Game sonrası oyun KAPANDI.")
                raise Reported("Start Game sonrası oyun kapandı.")
            if state not in ("charselect",):
                # Yükleme ekranı geçip HP barı görünene kadar bekle
                self._wait_screen({"ingame", "dead"}, GAME_OPEN_WAIT_S)
                self._msg("✅ Oyuna girildi ({}). Ekran:".format(name), soft=True)
                self._send_screenshot("Oyun içi", soft=True)
                self.status.emit("Oyuna girildi: {}.".format(name), "ok")
                self._after_login()
                return
        self._report_problem("⚠️ Start Game'e basıldı ama karakter seçim ekranı kapanmadı.",
                             with_photo=True)
        raise Reported("Start Game sonrası ekran değişmedi.")

    def _dismiss_captcha_error(self, hwnd, frame, origin):
        """'Entered characters does not match' uyarısındaki Confirm'e basar."""
        for _ in range(3):
            match = self.finder.find(frame, "captcha_mismatch_text", TH_SCREEN)
            if match is None:
                return                                  # uyarı kapandı
            bx, by = match.point(*MISMATCH_CONFIRM)
            self._bring_front(hwnd, "Oyun penceresi")
            self._click(origin[0] + bx, origin[1] + by, "Captcha hata Confirm")
            self.log("Captcha hata uyarısında Confirm'e basıldı.")
            self._sleep(1.0)
            frame, origin = self._grab_window(hwnd)
            if frame is None:
                return
        raise LoginAborted("Captcha hata uyarısı kapatılamadı.")

    def _clear_input(self, hwnd, count=8):
        """Kutuda önceki denemeden kalan karakterleri siler (Backspace)."""
        with self._input.exclusive():
            for _ in range(count):
                if window_capture.foreground_window() != int(hwnd):
                    return
                self._input.key_event_locked(SC_BACKSPACE, VK_BACK, up=False)
                time.sleep(random.uniform(0.03, 0.07))
                self._input.key_event_locked(SC_BACKSPACE, VK_BACK, up=True)
                time.sleep(random.uniform(0.04, 0.09))

    def _type_captcha(self, code):
        hwnd = self._game_hwnd()
        if not hwnd:
            raise LoginAborted("Captcha yazılacakken oyun penceresi yok.")
        self._bring_front(hwnd, "Oyun penceresi")
        frame, origin = self._grab_window(hwnd)
        match = self.finder.find(frame, "captcha_text", TH_SCREEN)
        if match is None:
            raise LoginAborted("Captcha penceresi kapanmış.")
        ix, iy = match.point(*CAPTCHA_INPUT)
        self._click(origin[0] + ix, origin[1] + iy, "Captcha kutusu")
        self._sleep(0.3)
        self._clear_input(hwnd)          # önceki denemeden kalan harfler (ör. "S")
        self._sleep(0.2)
        self.typer.type_plain(code, hwnd)
        self.log("Captcha yazıldı (****).")
        self._sleep(random.uniform(0.3, 0.6))
        frame, origin = self._grab_window(hwnd)
        button = self.finder.find(frame, "captcha_confirm", TH_SCREEN)
        if button is not None:
            bx, by = button.center()
        else:
            bx, by = match.point(*CAPTCHA_CONFIRM)
        self._bring_front(hwnd, "Oyun penceresi")
        self._click(origin[0] + bx, origin[1] + by, "Captcha Confirm")

    def _wait_captcha_result(self):
        """'accepted' | 'rejected' | 'server'."""
        end = time.monotonic() + CAPTCHA_RESULT_S
        gone_since = None
        while True:
            self._check()
            hwnd = self._game_hwnd()
            if not hwnd:
                self._report_problem("❌ Captcha sonrası oyun KAPANDI.")
                raise Reported("Captcha sonrası oyun kapandı.")
            frame, _origin = self._grab_window(hwnd)
            state = self._classify(frame) if frame is not None else "open"
            if state == "dc":
                self._report_problem("❌ Captcha sonrası bağlantı koptu.", with_photo=True)
                raise Reported("Captcha sonrası bağlantı koptu.")
            if state == "captcha_error":
                return "rejected"
            if state == "captcha":
                gone_since = None
            else:
                gone_since = gone_since or time.monotonic()
                if time.monotonic() - gone_since >= 1.5:
                    return "server" if state == "server" else "accepted"
            if time.monotonic() >= end:
                return "rejected"
            self._sleep(0.5)

    # ------------------------------------------------------------ launcher
    def _launch_and_start(self, path):
        """Launcher'ı aç, START'a bas. START gri kalırsa (bağlantı yok) launcher
        kapatılıp 2 sn sonra yeniden açılır — en çok LAUNCHER_RESTARTS kez."""
        for attempt in range(LAUNCHER_RESTARTS + 1):
            self._check()
            if attempt:
                self.status.emit("Launcher yeniden açılıyor ({}/{})…".format(
                    attempt, LAUNCHER_RESTARTS), "warn")
            else:
                self.status.emit("Launcher açılıyor…", "warn")
            proc = self._open_launcher(path)
            self.log("Launcher açıldı: {}".format(path))
            self._sleep(LAUNCHER_WAIT_S)
            self.status.emit("START düğmesi aranıyor…", "warn")
            if self._press_start(proc) == "clicked":
                return
            if attempt < LAUNCHER_RESTARTS:
                self.notify.emit("🌐 START basılamıyor (bağlantı yok?) — launcher "
                                 "yeniden açılıyor ({}/{}).".format(attempt + 1, LAUNCHER_RESTARTS))
                self.log("START basılamıyor (giriş sunucusuna bağlanılamadı?) — "
                         "launcher kapatılıp yeniden açılacak ({}/{}).".format(
                             attempt + 1, LAUNCHER_RESTARTS))
            self._close_launcher(proc)
            if attempt < LAUNCHER_RESTARTS:
                self._sleep(LAUNCHER_REOPEN_WAIT_S)
        raise LoginAborted(
            "START {} denemede de basılabilir olmadı (internet / giriş sunucusu "
            "yok?). Yeniden giriş durduruldu.".format(LAUNCHER_RESTARTS + 1))

    def _open_launcher(self, path):
        """Launcher'ı başlatır → {'pid', 'handle', 'before'}.

        'before': açılıştan ÖNCEKİ görünür pencereler. Launcher kendini başka
        süreçle yeniden başlatırsa (güncelleyici, Win11 Notepad'deki gibi)
        PID'den pencere bulunamaz; o zaman YENİ açılan pencerelerin içinde
        START aranır (arkada kalmış pencere de yakalanabilir).
        """
        folder = os.path.dirname(path)
        before = set(self._visible_windows())
        try:
            from win32com.shell import shell, shellcon
            import win32process

            info = shell.ShellExecuteEx(
                fMask=shellcon.SEE_MASK_NOCLOSEPROCESS, lpVerb="open",
                lpFile=path, lpDirectory=folder, nShow=1)
            handle = info.get("hProcess")
            pid = win32process.GetProcessId(handle) if handle else None
            return {"pid": pid, "handle": handle, "before": before}
        except ImportError:
            pass
        except Exception as exc:
            raise LoginAborted("Launcher açılamadı: {}".format(exc))
        try:
            os.startfile(path, cwd=folder)
        except Exception as exc:
            raise LoginAborted("Launcher açılamadı: {}".format(exc))
        return {"pid": None, "handle": None, "before": before}

    @staticmethod
    def _visible_windows():
        """Görünür, makul boyutlu üst düzey pencereler (hwnd listesi)."""
        try:
            import win32gui
        except Exception:
            return []
        found = []

        def callback(hwnd, _):
            try:
                if win32gui.IsWindowVisible(hwnd):
                    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                    if right - left >= 200 and bottom - top >= 150:
                        found.append(hwnd)
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(callback, None)
        except Exception:
            return []
        return found

    @staticmethod
    def _windows_of_pid(pid):
        """pid'e ait görünür üst düzey pencereler (başlıksız olanlar dahil),
        büyükten küçüğe."""
        if not pid:
            return []
        try:
            import win32gui
            import win32process
        except Exception:
            return []
        found = []

        def callback(hwnd, _):
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return True
                if win32process.GetWindowThreadProcessId(hwnd)[1] != pid:
                    return True
                left, top, right, bottom = win32gui.GetWindowRect(hwnd)
                if right - left >= 200 and bottom - top >= 150:
                    found.append(((right - left) * (bottom - top), hwnd))
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(callback, None)
        except Exception:
            return []
        return [hwnd for _area, hwnd in sorted(found, reverse=True)]

    def _launcher_hwnd(self, proc):
        """Önce süreçten bul; olmazsa ekranda START arayıp altındaki pencereyi al
        (launcher kendini başka süreçle yeniden başlatmış olabilir)."""
        windows = self._windows_of_pid(proc.get("pid"))
        if windows:
            return windows[0]
        before = proc.get("before") or set()
        for hwnd in self._visible_windows():
            if hwnd in before or window_capture.window_pid(hwnd) == os.getpid():
                continue
            frame, _origin = self._grab_window(hwnd)
            if frame is not None and self._start_state(frame)[0] is not None:
                proc["pid"] = window_capture.window_pid(hwnd) or proc.get("pid")
                return hwnd
        try:
            match, origin = self._search_screen_once(("launcher_start", "launcher_start_off"))
        except Exception:
            match = None
        if match is None:
            return None
        cx, cy = match.center()
        try:
            import win32gui

            hwnd = win32gui.WindowFromPoint((origin[0] + cx, origin[1] + cy))
            root = win32gui.GetAncestor(hwnd, 2)          # GA_ROOT
            proc["pid"] = window_capture.window_pid(root) or proc.get("pid")
            return root
        except Exception:
            return None

    def _start_state(self, frame):
        """('on' | 'off' | None, Match). Gri/aktif ayrımı renk doygunluğuyla:
        aktif START eflatun (S≈170), basılamaz START gri (S≈15)."""
        on = self.finder.find(frame, "launcher_start", TH_START_ANY)
        off = self.finder.find(frame, "launcher_start_off", TH_START_ANY)
        candidates = [m for m in (on, off) if m is not None]
        if not candidates:
            return None, None
        match = max(candidates, key=lambda m: m.score)
        region = frame[match.y:match.y + match.h, match.x:match.x + match.w]
        if region.size == 0:
            return None, None
        import cv2

        saturation = float(cv2.cvtColor(region[:, :, :3], cv2.COLOR_BGR2HSV)[:, :, 1].mean())
        return ("on" if saturation >= START_ACTIVE_SAT else "off"), match

    def _grab_window(self, hwnd):
        grabber = window_capture.WindowGrabber(hwnd)
        try:
            return grabber.grab()
        finally:
            grabber.close()

    def _press_start(self, proc):
        """'clicked' ya da 'disabled'. Pencere/düğme hiç bulunamazsa LoginAborted."""
        end = time.monotonic() + START_SEARCH_S
        disabled_since = None
        seen_window = False
        while True:
            self._check()
            hwnd = self._launcher_hwnd(proc)
            if hwnd:
                seen_window = True
                frame, _origin = self._grab_window(hwnd)
                state, _match = self._start_state(frame)
                if state == "on":
                    self._bring_front(hwnd, "Launcher")
                    # Öne aldıktan sonra konumu TAZE oku ve hemen bas
                    frame, origin = self._grab_window(hwnd)
                    state, match = self._start_state(frame)
                    if state == "on":
                        self._bring_front(hwnd, "Launcher")
                        cx, cy = match.center()
                        self._click(origin[0] + cx, origin[1] + cy, "START")
                        self.log("START'a tıklandı ({:.2f}).".format(match.score))
                        return "clicked"
                if state == "off":
                    if disabled_since is None:
                        disabled_since = time.monotonic()
                        self.log("START gri (basılamıyor) — bekleniyor.")
                    elif time.monotonic() - disabled_since >= START_DISABLED_S:
                        return "disabled"
                else:
                    disabled_since = None
            if time.monotonic() >= end:
                if disabled_since is not None:
                    return "disabled"
                raise LoginAborted(
                    "Launcher'da START düğmesi bulunamadı." if seen_window
                    else "Launcher penceresi bulunamadı.")
            self._sleep(1.0)

    def _close_launcher(self, proc):
        windows = self._windows_of_pid(proc.get("pid"))
        try:
            import win32con
            import win32gui

            for hwnd in windows:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        except Exception:
            pass
        end = time.monotonic() + 3.0
        while time.monotonic() < end and self._windows_of_pid(proc.get("pid")):
            time.sleep(0.2)
        if self._windows_of_pid(proc.get("pid")):
            self._terminate(proc)
        self.log("Launcher kapatıldı.")

    @staticmethod
    def _terminate(proc):
        try:
            import win32api
            import win32con

            # pid, launcher başka süreçle yeniden başladıysa GÜNCEL süreçtir
            handle = None
            if proc.get("pid"):
                handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE, False, proc["pid"])
            handle = handle or proc.get("handle")
            if handle:
                win32api.TerminateProcess(handle, 1)
        except Exception:
            pass

    # ------------------------------------------------------------ odak
    def _bring_front(self, hwnd, what):
        """Pencere önde değilse öne almayı FOCUS_TRIES kez dener; olmazsa kısa
        bip bip ve zincir durur (başka pencereye tıklanmasın)."""
        for attempt in range(1, FOCUS_TRIES + 1):
            self._check()
            if window_capture.foreground_window() == int(hwnd):
                return
            window_capture.set_foreground(hwnd, timeout=1.0)
            time.sleep(0.25)
            if window_capture.foreground_window() == int(hwnd):
                if attempt > 1:
                    self.log("{} öne alındı.".format(what))
                return
            self.log("{} öne alınamadı ({}/{}).".format(what, attempt, FOCUS_TRIES))
        raise LoginAborted(
            "{} {} denemede öne alınamadı — yanlış pencereye tıklanmasın diye "
            "durduruldu.".format(what, FOCUS_TRIES))

    def _after_login(self):
        """Oyuna giriş tamamlandı: Hızlı Giriş'teki "Giriş sonrası" seçimi."""
        action = self.after_login
        if action == AFTER_NOTIFY:
            self.log("Giriş sonrası: bip + Telegram mesajı.")
            self._alarm_async(LOGIN_BEEP)
            self._msg("🔔 Oyuna giriş tamamlandı.")
        elif action == AFTER_FISH:
            hwnd = self._game_hwnd()
            if not hwnd:
                self.log("Giriş sonrası balık: oyun penceresi bulunamadı.")
                self._msg("⚠️ Balık tutma başlatılamadı: oyun penceresi yok.")
                return
            self._bring_front(hwnd, "Oyun penceresi")
            self._sleep(0.5)
            if self._input.press_raw("space"):
                self.log("Giriş sonrası: boşluk basıldı (balık tutma).")
                self._msg("🎣 Balık tutma başlatıldı (boşluk basıldı).")
            else:
                self.log("Giriş sonrası: boşluk tuşu gönderilemedi.")
                self._msg("⚠️ Balık tutma için boşluk tuşu gönderilemedi.")

    # ------------------------------------------------------------ arama
    def _search_screen_once(self, names):
        """Tüm masaüstünde tek kare: verilen şablonlardan en iyi eşleşme."""
        if mss is None:
            return None, None
        import numpy as np

        with mss.mss() as sct:
            mon = sct.monitors[0]
            shot = np.ascontiguousarray(np.asarray(sct.grab(mon))[:, :, :3])
        best = None
        for name in names:
            match = self.finder.find(shot, name, TH_START_ANY)
            if match is not None and (best is None or match.score > best.score):
                best = match
        return best, (mon["left"], mon["top"])

    def _wait_login_screen(self, timeout):
        end = time.monotonic() + timeout
        grabber = window_capture.WindowGrabber(self._game_hwnd)
        try:
            while True:
                self._check()
                hwnd = self._game_hwnd()
                if hwnd:
                    frame, origin = grabber.grab()
                    match = self.finder.find(frame, "login_id", TH_LOGIN)
                    if match is not None:
                        return hwnd, match, origin
                    if frame is not None and is_intro_screen(frame):
                        # Açılış logosu (mgame / NTT GAME): tıkla + boşluk → atla.
                        # Kaçırılırsa sorun yok: giriş ekranı zaten beklenir.
                        self._skip_intro(hwnd, frame, origin)
                if time.monotonic() >= end:
                    return None, None, None
                self._sleep(SKIP_INTRO_EVERY_S)
        finally:
            grabber.close()

    def _skip_intro(self, hwnd, frame, origin):
        """Açılış logosu ekranda: ekranın ORTA bölgesinde rastgele bir noktaya
        tıklar ve BOŞLUK'a basar; logo geçilir, giriş ekranı hızla gelir."""
        if window_capture.foreground_window() != int(hwnd):
            if not window_capture.set_foreground(hwnd, timeout=1.0):
                return                       # öne alınamadıysa yanlış yere basma
        h, w = frame.shape[:2]
        x = int(w * random.uniform(0.35, 0.65))
        y = int(h * random.uniform(0.35, 0.65))
        if not self._input.click_direct(origin[0] + x, origin[1] + y):
            return
        time.sleep(random.uniform(0.15, 0.35))
        with self._input.exclusive():
            if window_capture.foreground_window() != int(hwnd):
                return
            self._input.key_event_locked(SC_SPACE, VK_SPACE, up=False)
            time.sleep(random.uniform(0.04, 0.10))
            self._input.key_event_locked(SC_SPACE, VK_SPACE, up=True)
        self.log("Açılış logosu geçiliyor: tık + BOŞLUK.")

    def _wait_in_game(self, name, threshold, timeout):
        end = time.monotonic() + timeout
        grabber = window_capture.WindowGrabber(self._game_hwnd)
        try:
            while True:
                self._check()
                frame, _origin = grabber.grab()
                if self.finder.find(frame, name, threshold) is not None:
                    return True
                if time.monotonic() >= end:
                    return False
                self._sleep(0.7)
        finally:
            grabber.close()
