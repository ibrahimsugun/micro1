# Paketleme ve Koruma — Birleşik KO

Bu doküman, programı **tek dosya, yan bağımlılık gerektirmeyen, kaynağı
görülemeyen** bir exe'ye dönüştürmeyi ve **offline deneme lisansını** açıklar.

## 1. Neden Nuitka (PyInstaller değil)

| | PyInstaller (eski `BirlesikKO.spec`) | **Nuitka (yeni)** |
|---|---|---|
| Çalışma şekli | Python bytecode'unu bundle'lar | Python'u **C'ye → native makine koduna** derler |
| Kaynak çıkarılır mı | **Evet** — `pyinstxtractor` + `decompyle3` ile ~5 dk | **Hayır** — çıkarılacak `.pyc` yok |
| Ghidra ile | Python kaynağı geri gelir | Yalnız C-seviyesi assembly; kaynak geri gelmez |

Eski `.spec` dosyasını **kullanmayın**; kaynağı tamamen ifşa eder.

## 2. Build

```bat
build_nuitka.bat
```

Çıktı: `dist\BirlesikKO.exe` — tek dosya, Python kurulu olmayan makinede çalışır,
`program.ico` gömülü, konsol penceresi yok.

### Gereksinimler
- Nuitka ilk derlemede bir C derleyicisi (MinGW64) indirir — `--assume-yes-for-downloads`
  bunu otomatik onaylar. İnternet gerekir (yalnız build anında).

### ⚠️ Python sürümü uyarısı
Bu makinede **Python 3.14** kurulu. PyQt5 5.15.11 + Python 3.14 + Nuitka üçlüsü
yeni olduğundan wheel/uyumluluk sorunu çıkabilir. Sorun yaşarsanız en stabil yol:
**Python 3.12** ile ayrı bir sanal ortam kurup orada derlemek:

```bat
py -3.12 -m venv .venv-build
.venv-build\Scripts\activate
pip install -r requirements.txt nuitka
build_nuitka.bat
```

### Sorun giderme
- `cv2` (opencv) bulunamazsa komuta ekleyin: `--include-package=cv2`
- `win32*` (pywin32) hatası: `--include-package=win32api --include-package=win32crypt`
- Eski Nuitka'da `--windows-console-mode=disable` yoksa `--windows-disable-console` kullanın.
- İkon hatası `ValueError: read length must be non-negative`: `program.ico` gerçek
  ICO değil (ör. adı değiştirilmiş PNG) demektir. Geçerli ICO üretin:
  `python -c "from PIL import Image; Image.open('program.png').convert('RGBA').save('program.ico', sizes=[(16,16),(32,32),(48,48),(256,256)])"`
  (Kaynak PNG küçükse ikon da küçük kalır — net ikon için 256×256 kaynak verin.)

## 3. Anti-reverse-engineering — ne yaptık, ne yapmadık

**Dürüst gerçek:** Hiçbir offline koruma kırılmaz değildir. Amaç, kırmayı
*ekonomik olmaktan çıkarmak*. Katmanlar:

1. **Native derleme (Nuitka)** — asıl kazanç. Python kaynağı geri gelmez.
2. **Sembol/docstring/assert strip** — `--python-flag=no_asserts,no_docstrings`.
3. **Gömülü sır düz metinde yok** — lisans HMAC anahtarı bayt listesinden türetilir.
4. **Sabit hesap/şifre yok** — kullanıcı bilgileri DPAPI ile, makineye bağlı şifreli
   (`credential_store.py`). Binary'de görülecek hazır hesap **yoktur**.

5. **String şifreleme** — lisans/registry/diyalog metinleri XOR+base64 kodlu
   gömülür, çalışma anında çözülür. `list_strings` ile "deneme/lisans" aranamaz.
6. **Sembol kamuflajı** — modül `sysprofile`, giriş `ensure()`; nötr adlar.
7. **Anti-debug** — Ghidra/x64dbg dinamik debugger tespiti (`IsDebuggerPresent`,
   `CheckRemoteDebuggerPresent`); altında çalışıyorsa program açılmaz.
8. **Tek-patch direnci** — başlangıç kontrolüne ek olarak çalışma anında (8 sn ve
   120 sn sonra) ikinci denetim; başlangıcı NOP'layan tek patch yetmez.

**Yapmadıklarımız (isteğe bağlı, daha ileri):**
- Ticari packer (Themida / VMProtect): sanallaştırma + güçlü anti-debug. Ücretli,
  lisansı sizde olmalı. Nuitka çıktısının üstüne uygulanır.
- Kod imzalama sertifikası: SmartScreen uyarısını azaltır (koruma değil, güven).

## 4. Offline deneme lisansı (`app/services/sysprofile.py`)

- **HWID:** `MachineGuid` (registry) + C: birim seri no → SHA-256. Kolay okunur,
  yeniden başlatmada değişmez, başka makineye kopyalanınca tutmaz.
- **Süre:** 7 gün (`TRIAL_DAYS`). İlk açılışta "1 haftalık test süreciniz
  başlamıştır" bildirimi + makine kimliği gösterilir.
- **Durum 3 yere yazılır:** registry (HKCU) + `%ProgramData%` + `%LOCALAPPDATA%`.
  Her kayıt HMAC imzalı ve HWID'ye bağlı. Birini silmek sıfırlamaz — kalanlardan
  **en erken başlangıç** esas alınır.
- **Saat geri-alma tespiti:** görülen en büyük zamandan >24 saat geriye gidiş
  kurcalama sayılır, program açılmaz.
- **main.py entegrasyonu:** sadece 1 import + 1 `ensure(app)` çağrısı. Mevcut
  mantık değişmedi, yalnız başa kapı kilidi eklendi.
- **Kamuflaj haritası (bakım):** `ensure()`=eski enforce, `_state()`=durum,
  `_fp()`=HWID. Kodlu string'ler `scratchpad/gen_strings.py` ile üretilir.

### Offline şemanın bilinen sınırı (bilerek)
Kararlı bir tersine mühendis **tüm** durum kopyalarını bulup silerse deneme
sıfırlanır; ya da native koddan HMAC sırrını çıkarırsa kayıt üretebilir. Bunu
tamamen engellemek **ancak sunucu taraflı doğrulama** ile mümkündür (deneme
başlangıcını sunucu tutar). İleride istenirse `license_guard` bu modele kolayca
taşınabilir — imzayı sunucudaki özel anahtar üretir, exe sadece public anahtarla
doğrular; o zaman binary tamamen çözülse bile lisans üretilemez.

## 5. Ayarlar
- Deneme süresi: `app/services/sysprofile.py` → `TRIAL_DAYS`
- Saklama alt adı: `_B["REG_APPSUB"]` / `_B["DIR_TAG"]` (kodlu, göze batmayan GUID)
