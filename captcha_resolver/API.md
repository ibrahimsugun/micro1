# PIN OCR API

256×64 piksellik, 4 karakterli PIN görsellerini yerel CPU üzerinde okuyan HTTP servisi.
Model `model/pin-ocr.onnx` dosyasından yüklenir; internet bağlantısı gerekmez.

## Kurulum ve çalıştırma

```bat
install.bat   :: node_modules kurulur (Node.js 20+ gerekir)
start.bat     :: sunucu başlar
```

Varsayılan adres `http://0.0.0.0:3000`. Ortam değişkenleriyle değiştirilebilir:

| Değişken | Varsayılan | Açıklama |
|----------|-----------|----------|
| `PORT`   | `3000`    | Dinlenen port |
| `HOST`   | `0.0.0.0` | Dinlenen arayüz (yalnızca yerel erişim için `127.0.0.1`) |

## Test sayfası

Sunucu çalışırken `test.html` dosyasını çift tıklayarak açın (ya da `http://127.0.0.1:3000/test`).
Görseli seçin veya sürükleyip bırakın; PNG/JPEG/WebP `/api/recognize`'a, `.tga` `/api/recognize/tga`'ya
gönderilir ve yanıt JSON olarak gösterilir. Sayfa API'ye sabit olarak **`http://127.0.0.1:3000`**
adresinden bağlanır (`test.html` içindeki `API` sabiti). Sunucu CORS'a açıktır
(`Access-Control-Allow-Origin: *`), bu yüzden başka bir sayfa ya da dosyadan da çağrılabilir.

## Uç noktalar

| Yöntem | Yol | Gövde | Amaç |
|--------|-----|-------|------|
| `GET`  | `/api/health` | – | Servis hazır mı |
| `POST` | `/api/recognize` | `multipart/form-data`, alan adı `image` | PNG / JPEG / WebP okuma |
| `POST` | `/api/recognize/tga` | Ham TGA baytları | TGA okuma (dosyasız, doğrudan bellekten) |

### `GET /api/health`

```json
{ "ready": true, "device": "cpu" }
```

### `POST /api/recognize`

- Tek dosya, alan adı **`image`**, en fazla **2 MB**.
- Biçim: PNG, JPEG veya WebP; tam olarak **256×64** ve tek kare.
- Dosya adı okumaya hiçbir şekilde katılmaz; yalnızca baytlar kullanılır.

```bash
curl -F "image=@pin.png" http://127.0.0.1:3000/api/recognize
```

### `POST /api/recognize/tga`

- `Content-Type`: `application/octet-stream`, `image/x-tga` veya `image/tga`.
- Gövde: sıkıştırılmamış, paletsiz, 24 ya da 32 bit TGA (tip 2), tam olarak **256×64**, en fazla **2 MB**.
- Alfa kanalı yok sayılır; alttan ya da üstten başlayan satır sırası otomatik düzeltilir.

```bash
curl -H "Content-Type: application/octet-stream" --data-binary "@pin.tga" http://127.0.0.1:3000/api/recognize/tga
```

## Başarılı yanıt (her iki okuma uç noktası)

```json
{
  "code": "A7kZ",
  "confidence": 0.82,
  "characters": [
    { "position": 1, "character": "A", "confidence": 0.97,
      "alternatives": [ { "character": "4", "confidence": 0.01 }, { "character": "a", "confidence": 0.005 } ] }
  ],
  "processingMs": 17.4,
  "device": "cpu",
  "confidenceExplanation": "..."
}
```

| Alan | Anlamı |
|------|--------|
| `code` | Okunan PIN (4 karakter, büyük/küçük harf duyarlı, `0-9A-Za-z`) |
| `confidence` | Karakter olasılıklarının çarpımı (0–1). **Doğruluk garantisi değildir.** |
| `characters[]` | Her konum için en olası karakter ve sonraki 2 aday |
| `processingMs` | Sunucu tarafı işlem süresi (ms) |

Model test kümesinde kodun tamamını yaklaşık **%85**, tek karakteri yaklaşık **%96** oranında doğru okur
(`model/metrics.json`). En sık karışıklıklar aynı harfin büyük/küçük biçimleri arasındadır (`p/P`, `u/U`, `o/O`).
Düşük `confidence` değerinde yeniden deneme yapmak önerilir.

## Hatalar

Tüm hatalar `{ "error": "<Türkçe açıklama>" }` biçimindedir.

| Kod | Durum |
|-----|-------|
| `400` | Görsel yok, birden fazla dosya ya da boş TGA gövdesi |
| `404` | Bilinmeyen uç nokta |
| `408` | Yükleme 30 saniyede tamamlanmadı |
| `413` | Gövde 2 MB'tan büyük |
| `415` | Desteklenmeyen biçim veya yanlış `Content-Type` |
| `422` | Boyut 256×64 değil, bozuk görsel ya da geçersiz TGA başlığı |
| `429` | Model meşgul; istek kuyruğa **alınmaz**, istemci kısa süre sonra yeniden denemeli |

## Eşzamanlılık

Servis aynı anda **tek** istek işler. İkinci istek bekletilmez, hemen `429` döner.
Birden çok istemci varsa istemci tarafında kısa bir bekleme ile yeniden deneme yapılmalıdır.
Bağlantı koparsa başlamış işlem bitene kadar yer tutulur.

## Örnek istemci (Node.js 20+)

```js
import fs from 'node:fs';

const body = fs.readFileSync('pin.tga');
for (let attempt = 0; attempt < 5; attempt++) {
  const res = await fetch('http://127.0.0.1:3000/api/recognize/tga', {
    method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body,
  });
  if (res.status === 429) { await new Promise(r => setTimeout(r, 50)); continue; }
  const json = await res.json();
  if (!res.ok) throw new Error(json.error);
  console.log(json.code, json.confidence);
  break;
}
```
