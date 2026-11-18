"""Skill bar okuyucu: oyundaki dikey skill sayfalarında hangi slotta hangi skill var.

Kalibrasyonda kaydedilen `skill_bar` bölgesi 1. sayfanın (öncelikli sayfa) 10
slotunu kapsar; slot sırası yukarıdan aşağı 1,2,...,9,0 tuşlarıdır.

Okuma adımları (hepsi saf görüntü işlemi, oyuna tuş basılmaz):
  1. Slot tanıma: her slot, seçili job'un (+ ortak) skill ikonlarıyla çok
     ölçekli şablon eşleştirmeyle karşılaştırılır. Boş / tanınmayan slot atlanır.
  2. Yan sayfalar: 1. sayfanın üstündeki 9 noktalı tutamaç kesilip şablon
     yapılır, aynı yükseklikte sağa/sola aranır. Bulunan her tutamaç bir sayfa
     sütunudur (en fazla 4 sayfa).
  3. Sayfa numarası: her sütunun slotlarının hemen üstündeki rakam okunur
     (rakam şablonları: app/templates/skillbar_digits/d0..d9.png). Rakam N ise
     o sütundaki skiller FN sayfasındadır.

Hiçbir adım istisna fırlatmaz; okunamayan kısım boş döner, çağıran tıkanmaz.
"""

import os
import sys

import cv2
import numpy as np

KEYS = "1234567890"
MAX_PAGES = 4
MATCH_MIN = 0.80          # ikon eşleşmesi için en düşük benzerlik (doğrular ~0.83-0.94, yanlışlar ~0.70)
SLOT_FROM_BOX = 1         # px: slotlar sayı kutusunun alt kenarının bu kadar altından başlar
SLOT_PER_BOX = 2.95        # slot aralığı ≈ sayı kutusu yüksekliği × bu oran
ANCHOR_DOWN = 1.6          # sayı kutusu kaydedilen alanın bu kadar slot içine kadar aranır (çerçeve tutamağı da kapsayabilir)
BOX_MIN = 0.55            # yan sayfa sayı kutusu benzerliği (rakam farklı, kutu aynı)
GRIP_MIN = 0.70           # yan sayfa tutamacı için en düşük benzerlik (arkada oyun dünyası görünür)
DIGIT_MIN_CORR = 0.60     # rakam şablonu benzerliği bundan düşükse "okunamadı"
DIGIT_MARGIN = 0.12       # en benzer rakam ikinciden en az bu kadar önde olmalı
ASSIGN_MIN_CORR = 0.45    # sayfalar birlikte numaralanırken kabul edilen en düşük benzerlik
DIGIT_INSET = 0.15        # sayı kutusunun açık renkli kenarı rakama karışmasın
GLYPH_SIZE = (10, 14)     # rakam karşılaştırma boyutu (g, y)

# 1. sayfa bölgesine (slot yüksekliği s, genişlik w) göre oranlar.
GRIP_Y = (-1.30, -0.95)   # 9 noktalı tutamaç: slotların üstünde
GRIP_X = (0.10, 0.90)     # tutamaç gövdesi (yalnız noktalar tekrarlı desen verir, kayma yapar)
CELL_PAD = 0.20           # slot araması komşu slotlara bu kadar taşar (kalibrasyon kayması)
DIGIT_Y = (-0.46, -0.04)  # sayfa numarası kutusu
DIGIT_X = (0.30, 0.70)    # sayı kutusu sütunun ortasında; pencere kutudan dar (oklarla birleşmesin)
DIGIT_BOTTOM = 0.30       # sayı kutusu araması slotların bu kadar içine taşar (kalibrasyon kayması)


# ---------------------------------------------------------------- yardımcılar
def _base_dir():
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, "app")
    return os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))


def _digits_dir():
    return os.path.join(_base_dir(), "templates", "skillbar_digits")


def _crop(img, x0, y0, x1, y1):
    h, w = img.shape[:2]
    x0, y0 = max(0, int(round(x0))), max(0, int(round(y0)))
    x1, y1 = min(w, int(round(x1))), min(h, int(round(y1)))
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return img[y0:y1, x0:x1]


def glyph(img, factor=0.5):
    """Beyaz rakamı keser ve GLYPH_SIZE'a normalleştirir (0..1 float) ya da None.

    Kutuda rakamdan başka parlak şey yoktur (zemin koyu, kenarlar soluk); eşiği
    geçen tüm pikseller tek rakam sayılır. Kopuk çizgiler (soluk çapraz) böylece
    kaybolmaz.
    """
    if img is None or img.size == 0:
        return None
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    v = hsv[:, :, 2]
    thr = max(100, int(v.max()) * factor)     # rakam parlaklığı ekrana göre değişir
    mask = ((v > thr) & (hsv[:, :, 1] < 90)).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    for i in range(1, n):
        if stats[i][4] < 2:
            mask[labels == i] = 0
    ys, xs = np.nonzero(mask)
    if len(xs) < 4 or (ys.max() - ys.min() + 1) < mask.shape[0] * 0.25:
        return None
    xs0, xs1, ys0, ys1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    g = mask[ys0:ys1, xs0:xs1].astype(np.float32)
    # En-boy oranı korunsun ("1" ince kalsın): kare tuvale ortalanır.
    gh, gw = g.shape
    side_w = max(gw, int(round(gh * GLYPH_SIZE[0] / GLYPH_SIZE[1])))
    canvas = np.zeros((gh, side_w), np.float32)
    off = (side_w - gw) // 2
    canvas[:, off:off + gw] = g
    return cv2.resize(canvas, GLYPH_SIZE, interpolation=cv2.INTER_AREA)


_DIGITS = None


def _digit_templates():
    global _DIGITS
    if _DIGITS is None:
        # Her rakam için birden çok şablon: d3.png, d3_a.png, d3_b.png ...
        # (farklı ekranlardan alınmış gerçek kesitler; çizim/bulanıklık değişir).
        out = {}
        folder = _digits_dir()
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            names = []
        for name in names:
            if not (name.startswith("d") and name.endswith(".png") and name[1:2].isdigit()):
                continue
            img = cv2.imdecode(np.fromfile(os.path.join(folder, name), np.uint8),
                               cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            t = cv2.resize(img, GLYPH_SIZE).astype(np.float32) / 255.0
            # Hafif yumuşatma: oyundaki küçük rakamlar bulanık çizilir.
            out.setdefault(int(name[1]), []).append(cv2.GaussianBlur(t, (3, 3), 0.8))
        _DIGITS = out
    return _DIGITS


def digit_scores(img):
    """{rakam: benzerlik} — her rakamın şablonlarından en benzeri. Kesit yoksa {}."""
    g = gray_glyph(img)
    tmpl = _digit_templates()
    if g is None or not tmpl:
        return {}
    return {d: max(_corr(g, t) for t in ts) for d, ts in tmpl.items()}


def gray_glyph(img):
    """Rakamın gri tonlu kesiti (0..1, GLYPH_SIZE) ya da None.

    İkili (siyah-beyaz) kesit küçük/bulanık rakamlarda şekli bozar; gri ton
    korunur, yer ise parlak piksellerin sınırından bulunur.
    """
    if img is None or img.size == 0:
        return None
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    v = hsv[:, :, 2].astype(np.float32)
    thr = max(80.0, float(v.max()) * 0.5)
    ys, xs = np.nonzero((v > thr) & (hsv[:, :, 1] < 90))
    if len(xs) < 3 or (ys.max() - ys.min() + 1) < img.shape[0] * 0.25:
        return None
    g = v[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    g = (g - g.min()) / max(1.0, float(g.max() - g.min()))
    gh, gw = g.shape
    side_w = max(gw, int(round(gh * GLYPH_SIZE[0] / GLYPH_SIZE[1])))
    canvas = np.zeros((gh, side_w), np.float32)
    off = (side_w - gw) // 2
    canvas[:, off:off + gw] = g
    return cv2.resize(canvas, GLYPH_SIZE, interpolation=cv2.INTER_AREA)


def _corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    return float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9))


def read_digit(img):
    """Kutudaki rakam (0-9) ya da None (korelasyonla en benzer şablon)."""
    scores = digit_scores(img)
    if not scores:
        return None
    ranked = sorted(((c, d) for d, c in scores.items()), reverse=True)
    best_c, best = ranked[0]
    second = ranked[1][0] if len(ranked) > 1 else -1.0
    # Hem yeterince benzer hem de ikinci adaydan belirgin farklı olmalı.
    if best_c >= DIGIT_MIN_CORR and best_c - second >= DIGIT_MARGIN:
        return best
    return None


# ---------------------------------------------------------------- ikonlar
_ICON_CACHE = {}


def _candidates(job):
    """[(job, skill_id, name, bgr_icon)] — job'un skilleri + ortak skiller."""
    key = job or "*"
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    from ..skills.definitions import JOBS
    from ..skills.icons import _resolve
    jobs = [job, "ortak"] if job and job in JOBS else [j for j in JOBS]
    out, seen = [], set()
    for jid in jobs:
        folder = JOBS[jid]["folder"]
        for s in JOBS[jid]["skills"]:
            path = _resolve(folder, s["id"])
            if not path or path in seen:
                continue
            img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            seen.add(path)
            out.append((jid, s["id"], s["name"], img))
    _ICON_CACHE[key] = out
    return out


def _is_empty(cell):
    g = cv2.cvtColor(cell, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(cell, cv2.COLOR_BGR2HSV)
    # Boş slot: koyu ve renksiz; ikon: renkli ya da parlak bölgeler içerir.
    return float(g.std()) < 14 and float(np.mean(hsv[:, :, 1] > 90)) < 0.05


_RESIZED = {}


def _resized(cand, sz):
    """Boyutlandırılmış ikon (önbellekli: her hücrede yeniden boyutlandırmak yavaştı)."""
    key = (cand[1], cand[0], sz)
    t = _RESIZED.get(key)
    if t is None:
        t = cv2.resize(cand[3], (sz, sz), interpolation=cv2.INTER_AREA)
        _RESIZED[key] = t
    return t


def _match_cell(cell, cands, sizes):
    """(aday, skor, ikon merkezinin hücredeki y'si) — en iyi ikon eşleşmesi."""
    best, best_s, best_cy, best_sz = None, -1.0, 0.0, 0
    ch, cw = cell.shape[:2]
    for cand in cands:
        for sz in sizes:
            if sz > ch or sz > cw:
                continue
            t = _resized(cand, sz)
            r = cv2.matchTemplate(cell, t, cv2.TM_CCOEFF_NORMED)
            _, s, _, loc = cv2.minMaxLoc(r)
            if s > best_s:
                best, best_s, best_cy, best_sz = cand, float(s), loc[1] + sz / 2.0, sz
    return best, best_s, best_cy, best_sz


def read_column(frame, x, y, w, h, job, sizes=None):
    """Bir sütunun 10 slotu → [{slot, key, job, skill_id, name, score}] (tanınanlar)."""
    s = h / 10.0
    cands = _candidates(job)
    if sizes is None:
        m = min(w, s)
        sizes = sorted({max(8, int(round(m * f))) for f in (0.74, 0.80, 0.86, 0.92, 0.98)})
    # Kalibre edilen alan gerçek slotlardan birkaç piksel kayık olabilir: her slot
    # komşularına taşan bir pencerede aranır, ikonun MERKEZİ hangi slota düşüyorsa
    # tuş odur. Komşu slotun ikonu yakalanırsa (merkez başka slotta) atlanır.
    found = {}
    fh = frame.shape[0]
    for k in range(10):
        y0 = max(0, int(round(y + (k - CELL_PAD) * s)))
        y1 = min(fh, int(round(y + (k + 1 + CELL_PAD) * s)))
        cell = _crop(frame, x - 0.12 * w, y0, x + 1.12 * w, y1)   # yatay kayma payı
        own = _crop(frame, x - 2, y + k * s, x + w + 2, y + (k + 1) * s)
        if cell is None or own is None or _is_empty(own):
            continue
        cand, score, cy, sz = _match_cell(cell, cands, sizes)
        if cand is None or score < MATCH_MIN:
            continue
        slot = int((y0 + cy - y) // s)
        if slot != k:
            continue
        prev = found.get(slot)
        if prev is None or score > prev["score"]:
            found[slot] = {"slot": k, "key": KEYS[k], "job": cand[0],
                           "skill_id": cand[1], "name": cand[2], "score": round(score, 3),
                           "size": sz}
    return [found[k] for k in sorted(found)]


# ---------------------------------------------------------------- sayfalar
def find_columns(frame, rect):
    """1. sayfa dahil sayfa sütunlarının x ofsetleri (1. sayfa = 0, en fazla 4)."""
    x, y, w, h = rect
    s = h / 10.0
    gx = x + GRIP_X[0] * w
    grip = _crop(frame, gx, y + GRIP_Y[0] * s, x + GRIP_X[1] * w, y + GRIP_Y[1] * s)
    if grip is None:
        return [0]
    pitch_max = w * 1.6
    span = pitch_max * (MAX_PAGES - 1)
    bx0 = max(0, int(x - span))
    band = _crop(frame, bx0, y + GRIP_Y[0] * s - 3, x + w + span, y + GRIP_Y[1] * s + 3)
    if band is None or band.shape[1] < grip.shape[1] or band.shape[0] < grip.shape[0]:
        return [0]
    res = cv2.matchTemplate(band, grip, cv2.TM_CCOEFF_NORMED).max(axis=0)
    offsets = []
    res = res.copy()
    while len(offsets) < MAX_PAGES * 2:
        i = int(res.argmax())
        if res[i] < GRIP_MIN:
            break
        offsets.append(bx0 + i - int(round(gx)))
        lo, hi = max(0, i - int(w * 0.7)), i + int(w * 0.7)
        res[lo:hi] = -1
    if not any(abs(o) <= 3 for o in offsets):
        offsets.append(0)
    offsets = [0 if abs(o) <= 3 else o for o in offsets]
    # İkinci yol: sayı kutuları. 1. sayfanın siyah sayı kutusu kendiliğinden
    # bulunur; aynı hizada, aynı boydaki diğer kutular yan sayfalardır. Tutamağın
    # arkasında oyun dünyası görünse ya da kalibrasyon birkaç piksel kaysa da
    # çalışır. İki yolun sonuçları birleştirilir.
    for o in _columns_by_digit_box(frame, rect, span):
        if all(abs(o - p) > w * 0.5 for p in offsets):
            offsets.append(o)
    # 1. sayfaya yakın olanlar önce; komşu sütunlar arası boşluk pitch_max'ı aşmasın.
    offsets = sorted(set(offsets), key=abs)
    chosen = [0]
    for o in offsets:
        if o == 0:
            continue
        nearest = min(abs(o - c) for c in chosen)
        if nearest <= pitch_max and len(chosen) < MAX_PAGES:
            chosen.append(o)
    return sorted(chosen)


def _dark_boxes(strip, w, s):
    """Şeritteki sayı kutusu boyutundaki koyu bileşenler: [(x, y, gen, yük)]."""
    v = cv2.cvtColor(strip, cv2.COLOR_BGR2HSV)[:, :, 2]
    dark = (v < 45).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(dark, 8)
    out = []
    for i in range(1, n):
        bx, by, bw, bh, area = stats[i]
        if 0.15 * w <= bw <= 0.62 * w and 0.18 * s <= bh <= 0.65 * s:
            out.append((int(bx), int(by), int(bw), int(bh), int(area)))
    return out


def _columns_by_digit_box(frame, rect, span):
    """Sayı kutularından yan sayfa ofsetleri (1. sayfa hariç)."""
    x, y, w, h = rect
    s = h / 10.0
    x0 = max(0, int(round(x - span)))
    strip = _crop(frame, x0, y + GRIP_Y[1] * s, x + w + span, y + DIGIT_BOTTOM * s)
    if strip is None:
        return []
    boxes = _dark_boxes(strip, w, s)
    # 1. sayfanın kutusu: sütunun ortasında olan
    lo, hi = x + DIGIT_X[0] * w - x0, x + DIGIT_X[1] * w - x0
    def digit_inside(b):
        return _has_digit(strip[b[1]:b[1] + b[3], b[0]:b[0] + b[2]])
    boxes = [b for b in boxes if digit_inside(b)]
    own = [b for b in boxes if lo <= b[0] + b[2] / 2.0 <= hi]
    if not own:
        return []
    ox, oy, ow, oh, _ = min(own, key=lambda b: b[1])
    cx0 = ox + ow / 2.0
    out = []
    for bx, by, bw, bh, _ in boxes:
        cx = bx + bw / 2.0
        if abs(cx - cx0) < w * 0.5:
            continue
        # aynı hizada ve aynı boyda olmalı
        if abs(by - oy) <= 0.12 * s and abs(bw - ow) <= 0.3 * ow and abs(bh - oh) <= 0.3 * oh:
            out.append(int(round(cx - cx0)))
    return out


def _has_digit(box):
    """Kutunun içinde parlak rakam pikseli var mı (slotların koyu içi elensin)."""
    if box is None or box.size == 0:
        return False
    v = cv2.cvtColor(box, cv2.COLOR_BGR2HSV)[:, :, 2]
    return int((v > 110).sum()) >= 3


def _find_digit_box(strip, w, s):
    """Şeritte siyah zeminli sayı kutusunu bulur → (kesit, merkez x) ya da None.

    Aday: sayı kutusu boyutunda koyu bileşen. İçinde parlak rakam olan EN ÜSTTEKİ
    seçilir; şerit slotların biraz içine taştığı için slotların koyu içleri de
    aday olabilir, onlar daha aşağıda kalır.
    """
    for bx, by, bw, bh, _ in sorted(_dark_boxes(strip, w, s), key=lambda b: b[1]):
        box = strip[by:by + bh, bx:bx + bw]
        if _has_digit(box):
            return box, bx + bw / 2.0
    return None


def digit_box_x(frame, rect, dx=0):
    """Sayı kutusunun yatay merkezi (sütun hizasını düzeltmek için) ya da None."""
    x, y, w, h = rect
    s = h / 10.0
    x0 = x + dx + DIGIT_X[0] * w
    strip = _crop(frame, x0, y + GRIP_Y[1] * s, x + dx + DIGIT_X[1] * w, y + DIGIT_BOTTOM * s)
    if strip is None:
        return None
    found = _find_digit_box(strip, w, s)
    return None if found is None else int(round(x0)) + found[1]


def page_number(frame, rect, dx=0):
    """Sütunun sayfa numarası (1-8) ya da None.

    Kalibre edilen alanın üst kenarı birkaç piksel kayabildiği için rakam sabit
    bir yerde aranmaz: tutamağın altından slotların başına kadarki şeritte siyah
    zeminli kutu bulunur, rakam onun içinden okunur. Bulunamazsa eski sabit
    konum denenir.
    """
    x, y, w, h = rect
    s = h / 10.0
    strip = _crop(frame, x + dx + DIGIT_X[0] * w, y + GRIP_Y[1] * s,
                  x + dx + DIGIT_X[1] * w, y + DIGIT_BOTTOM * s)
    if strip is not None:
        found = _find_digit_box(strip, w, s)
        if found is not None:
            box = found[0]
            bh, bw = box.shape[:2]
            iy, ix = int(round(bh * DIGIT_INSET)), int(round(bw * DIGIT_INSET))
            d = read_digit(box[iy:bh - iy, ix:bw - ix])
            if d is not None:
                return d
    box = _crop(frame, x + dx + DIGIT_X[0] * w, y + DIGIT_Y[0] * s,
                x + dx + DIGIT_X[1] * w, y + DIGIT_Y[1] * s)
    return read_digit(box)


def read_box_digit(box):
    """Siyah sayı kutusundaki rakam: açık renkli kenar kesilip okunur."""
    bh, bw = box.shape[:2]
    iy, ix = int(round(bh * DIGIT_INSET)), int(round(bw * DIGIT_INSET))
    return read_digit(box[iy:bh - iy, ix:bw - ix])


def _box_scores(box):
    bh, bw = box.shape[:2]
    iy, ix = int(round(bh * DIGIT_INSET)), int(round(bw * DIGIT_INSET))
    return digit_scores(box[iy:bh - iy, ix:bw - ix])


def assign_page_numbers(boxes):
    """Sayfa kutularının numaraları, BİRLİKTE karar verilerek → [1-8 | None].

    İki sayfa aynı numarayı taşıyamaz. En emin olunan kutudan başlanır (ilk
    ve ikinci aday arasındaki fark en büyük olan); her kutuya henüz
    kullanılmamış en benzer rakam verilir. Böylece tek başına kararsız kalan
    bir kutu ("3 mü 2 mi?"), diğerleri kesinleşince doğru rakamı alır.
    Benzerlik ASSIGN_MIN_CORR'un altındaysa kutu okunamadı sayılır.
    """
    scores = [{d: c for d, c in _box_scores(b).items() if 1 <= d <= 8} for b in boxes]

    def margin(sc):
        vals = sorted(sc.values(), reverse=True)
        return (vals[0] - vals[1]) if len(vals) > 1 else (vals[0] if vals else -1.0)

    order = sorted(range(len(boxes)), key=lambda i: margin(scores[i]), reverse=True)
    used, out = set(), [None] * len(boxes)
    for i in order:
        free = [(c, d) for d, c in scores[i].items() if d not in used]
        if not free:
            continue
        c, d = max(free)
        if c >= ASSIGN_MIN_CORR:
            out[i] = d
            used.add(d)
    return out


def anchored_boxes(frame, rect):
    """Çapayı birkaç yatay konumda dener (kalibrasyon sola/sağa kaymış olabilir).

    Döner: ([(dx, kutu)], kutu_merkez_x, kutu_alt_y) ya da ([], None, None).
    Rakamı okunabilen ilk çapa tercih edilir.
    """
    x, y, w, h = rect
    first = None
    for off in (0.0, -0.15, 0.15, -0.30, 0.30):
        res = _anchor_at(frame, (x + off * w, y, w, h))
        if not res[0]:
            continue
        if read_box_digit(res[0][0][1]) is not None:
            return res
        if first is None:
            first = res
    return first or ([], None, None)


def _anchor_at(frame, rect):
    """Sayı kutularına bağlı sayfa bulma → [(dx, kutu_kesiti)], ilk eleman 1. sayfa.

    1. 1. sayfanın kutusu, beklenen yerin çevresinde GENİŞ bir alanda aranır
       (kalibrasyon kayması), beklenen noktaya en yakın rakamlı kutu çapa olur.
    2. Çapayla aynı hizada ve aynı boydaki rakamlı kutular yan sayfalardır
       (en fazla MAX_PAGES, çapaya yakın olanlar önce). Sayfa sütunları arası
       boşluk oyunda hep aynıdır; dx = kutu merkezi farkı.
    Çapa bulunamazsa boş liste (çağıran tutamak yöntemine düşer).
    """
    x, y, w, h = rect
    s = h / 10.0
    # 1) Çapa: dikeyde geniş, yatayda DAR şerit (ok düğmeleri ve slotların sol
    #    köşesindeki etiketler pencereye girmesin). Beklenen yüksekliğe en
    #    yakın rakamlı kutu seçilir.
    ax0 = int(round(x + DIGIT_X[0] * w))
    ay0 = max(0, int(round(y - 1.0 * s)))
    strip = _crop(frame, ax0, ay0, x + DIGIT_X[1] * w, y + ANCHOR_DOWN * s)
    if strip is None:
        return [], None, None
    cands = [b for b in _dark_boxes(strip, w, s)
             if _has_digit(strip[b[1]:b[1] + b[3], b[0]:b[0] + b[2]])]
    if not cands:
        return [], None, None
    # Sayı kutusu her zaman slotların üstündedir: rakamlı EN ÜSTTEKİ koyu kutu
    # (aşağıdakiler slotların içi ve köşedeki tuş etiketleri olabilir).
    bx, by, bw, bh, _ = min(cands, key=lambda b: b[1])
    top = ay0 + by
    # Yatay merkez: YALNIZ bulunan koyu kutunun içindeki rakam piksellerinin
    # ortası (kutu kenarı dar pencereyle kesilmiş olabilir; yandaki ok
    # düğmeleri de parlak olduğu için kutunun dışına bakılmaz).
    inner = strip[by:by + bh, bx:bx + bw]
    hsv = cv2.cvtColor(inner, cv2.COLOR_BGR2HSV)
    xs = np.nonzero(((hsv[:, :, 2] > 110) & (hsv[:, :, 1] < 90)).any(axis=0))[0]
    if len(xs) == 0:
        return [], None, None
    cx0 = ax0 + bx + (xs.min() + xs.max() + 1) / 2.0
    half = bh / 2.0

    def box_at(cx):
        return _crop(frame, cx - half, top, cx + half, top + bh)

    anchor = box_at(cx0)
    if anchor is None:
        return [], None, None
    found = [(0, anchor)]
    bottom = top + bh

    # 2) Yan sayfalar: çapa kutusu şablon yapılıp aynı satırda aranır.
    span = w * 1.6 * (MAX_PAGES - 1)
    sx0 = max(0, int(round(cx0 - span - w)))
    band = _crop(frame, sx0, top - 2, cx0 + span + w, top + bh + 2)
    if band is None or band.shape[1] <= anchor.shape[1]:
        return found, cx0, bottom
    res = cv2.matchTemplate(band, anchor, cv2.TM_CCOEFF_NORMED).max(axis=0).copy()
    tw = anchor.shape[1]
    peaks = []
    while True:
        i = int(res.argmax())
        if res[i] < BOX_MIN:
            break
        dx = int(round(sx0 + i + tw / 2.0 - cx0))
        res[max(0, i - int(0.7 * w)):i + int(0.7 * w)] = -1
        if abs(dx) >= 0.5 * w:
            peaks.append(dx)
    peaks.sort(key=abs)
    for dx in peaks:
        if len(found) >= MAX_PAGES:
            break
        if min(abs(dx - f[0]) for f in found) <= w * 1.6:   # sütunlar bitişik dizilir
            box = box_at(cx0 + dx)
            if box is not None and _has_digit(box):
                found.append((dx, box))
    return found, cx0, bottom


def read_skillbar(frame, rect, job="", all_pages=True):
    """Ana giriş. frame: BGR görüntü, rect: (x, y, w, h) bu görüntüde 1. sayfa slotları.

    Döner: {"ok": bool, "pages": [{"fpage": "F3"|None, "number": 3|None,
             "primary": bool, "dx": int, "skills": [...]}], "job": job, "error": str}
    ok = 1. sayfada en az bir skill tanındı.
    """
    out = {"ok": False, "pages": [], "job": job or "", "error": ""}
    try:
        x, y, w, h = (int(v) for v in rect)
        if frame is None or w < 8 or h < 40:
            out["error"] = "Görüntü ya da bölge geçersiz."
            return out
        # Çapa: 1. sayfanın siyah sayı kutusu ekranda aranır. Bulunursa slot
        # sütununun gerçek yeri ondan hesaplanır (kutu sütunun ortasında, slotlar
        # kutunun hemen altından başlar); kaydedilen alanın kayması önemsizleşir.
        boxes, cx0, bottom = anchored_boxes(frame, (x, y, w, h))
        x, y, h, guess = _best_layout(frame, (x, y, w, h), boxes, cx0, bottom)
        # Job, 1. sayfadaki ikonlardan bulunur (seçili job yanlış olabilir);
        # berabere kalırsa seçili job tercih edilir.
        job = _pick_job(guess, job) or job
        out["job"] = job
        # İkon boyutu 1. sayfada bulundu: sonraki taramalar yalnız onu ve
        # komşu boyutları dener (5 boyut yerine 3, büyük hız kazancı).
        sizes = None
        if guess:
            sz = max(set(f["size"] for f in guess), key=[f["size"] for f in guess].count)
            sizes = [sz - 2, sz, sz + 2]
        first = read_column(frame, x, y, w, h, job, sizes)
        numbers = assign_page_numbers([b for _, b in boxes]) if boxes else []
        if boxes:
            num = numbers[0]
        else:
            num = page_number(frame, (x, y, w, h), 0)
        out["pages"].append({"fpage": _fpage(num), "number": num, "primary": True,
                             "dx": 0, "skills": first})
        out["ok"] = bool(first)
        if not out["ok"]:
            out["error"] = "1. sayfada tanınan skill yok."
            return out
        if all_pages and boxes:
            for (dx, box), n in zip(boxes[1:], numbers[1:]):
                skills = read_column(frame, x + dx, y, w, h, job, sizes)
                out["pages"].append({"fpage": _fpage(n), "number": n, "primary": False,
                                     "dx": dx, "skills": skills})
        elif all_pages:   # yedek yol: 9 noktalı tutamak
            base = digit_box_x(frame, (x, y, w, h), 0)
            for dx in find_columns(frame, (x, y, w, h)):
                if dx == 0:
                    continue
                # Tutamak eşleşmesi birkaç piksel kayabilir: sayı kutusunu
                # 1. sayfadakiyle hizalayarak düzelt.
                if base is not None:
                    bx = digit_box_x(frame, (x, y, w, h), dx)
                    if bx is not None and abs(bx - base - dx) <= 0.2 * w:
                        dx = int(round(bx - base))
                n = page_number(frame, (x, y, w, h), dx)
                skills = read_column(frame, x + dx, y, w, h, job, sizes)
                out["pages"].append({"fpage": _fpage(n), "number": n, "primary": False,
                                     "dx": dx, "skills": skills})
    except Exception as exc:   # okuma asla programı durdurmasın
        out["error"] = "Okuma hatası: {}".format(exc)
    return out


def _best_layout(frame, rect, boxes, cx0, bottom):
    """1. sayfa slotlarının (x, y, h) yerleşimini seçer → (x, y, h, tanınanlar).

    y her zaman sayı kutusunun hemen altına hizalanır. Slot aralığı ekrandan
    ÖLÇÜLÜR (slot çerçevelerinin yatay kenarları düzenli tekrar eder); böylece
    çerçeve tutamağı / sayı kutusunu da kapsayacak kadar uzun ya da kısa
    çizilse bile 10'a bölme doğru çıkar. Kaydedilen alanın kendi boyu (h/10)
    ölçülenle hiç skill tanınmazsa denenir.
    Sayı kutusu bulunamazsa alan olduğu gibi 10'a bölünür.
    """
    x, y, w, h = rect
    tried = []

    def attempt(lx, ly, lh):
        g = read_column(frame, lx, ly, w, lh, None)
        tried.append(((len(g), sum(f["score"] for f in g)), lx, ly, lh, g))
        return g

    if boxes:
        ax = int(round(cx0 - w / 2.0))
        ay = int(round(bottom + SLOT_FROM_BOX))
        guess = boxes[0][1].shape[0] * SLOT_PER_BOX
        pitch = measure_slot_pitch(frame, cx0, ay, guess)
        lh = int(round(10 * pitch)) if pitch else h
        if not attempt(ax, ay, lh) and abs(lh - h) > 0.03 * h:
            attempt(ax, ay, h)
    if not any(t[0][0] for t in tried):
        attempt(x, y, h)
    _, bx, by, bh, g = max(tried, key=lambda t: t[0])
    return bx, by, bh, g


def measure_slot_pitch(frame, cx, top, guess):
    """Slot aralığını (px, kesirli) ölçer; ölçülemezse None.

    Sütunun ortasındaki şeritte satır satır yatay kenar gücü çıkarılır, sonra
    guess'in ±%25'i içindeki her aralık için 10 dişli bir "tarak" (her fazda)
    gezdirilir; kenarlarla en iyi çakışan aralık slot aralığıdır.
    """
    try:
        half = guess * 0.45
        col = _crop(frame, cx - half, top, cx + half, top + 10.5 * guess)
        if col is None or col.shape[0] < 8 * guess:
            return None
        g = cv2.cvtColor(col, cv2.COLOR_BGR2GRAY).astype(np.float32)
        prof = np.abs(np.diff(g, axis=0)).mean(axis=1)
        prof -= prof.mean()
        idx = np.arange(len(prof), dtype=np.float32)
        best_s, best_l = None, None
        for step in np.arange(guess * 0.75, guess * 1.3, 0.25):
            phases = np.arange(0.0, step, 0.5)[:, None]
            pos = phases + np.arange(10)[None, :] * step
            score = np.interp(pos, idx, prof).sum(axis=1).max()
            if best_s is None or score > best_s:
                best_s, best_l = score, float(step)
        return best_l
    except Exception:
        return None


def _fpage(num):
    return "F{}".format(num) if num and 1 <= num <= 8 else None


def _pick_job(found, preferred=""):
    """Tüm job ikonlarıyla yapılan taramada en çok skill tanınan job."""
    counts = {}
    for f in found:
        if f["job"] != "ortak":
            counts[f["job"]] = counts.get(f["job"], 0) + 1
    if not counts:
        return ""
    return max(counts, key=lambda j: (counts[j], j == preferred))


def read_from_scanner(scanner, rect, job="", all_pages=True):
    """Canlı ekrandan okur. rect: kalibrasyondaki fiziksel ekran koordinatı."""
    try:
        frame, _, origin = scanner.frame()
    except Exception:
        frame, origin = None, (0, 0)
    if frame is None:
        return {"ok": False, "pages": [], "job": job or "", "error": "Ekran görüntüsü yok."}
    x, y, w, h = (int(v) for v in rect)
    return read_skillbar(frame, (x - origin[0], y - origin[1], w, h), job, all_pages)
