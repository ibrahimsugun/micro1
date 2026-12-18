// Matches the C++ fromTga path: uncompressed true-colour BGR(A), alpha ignored.
// Normalize both TGA origin flags to top-left RGB before OCR preprocessing.
export function decodeTga(bytes, { width = 256, height = 64 } = {}) {
  const invalid = message => Object.assign(new Error(message), { status: 422 });
  if (!Buffer.isBuffer(bytes) || bytes.length < 18) throw invalid('TGA başlığı eksik (en az 18 bayt).');
  const idLength = bytes[0];
  const w = bytes.readUInt16LE(12), h = bytes.readUInt16LE(14);
  const bits = bytes[16], descriptor = bytes[17];
  if (bytes[1] !== 0 || bytes[2] !== 2 || ![24, 32].includes(bits) || (descriptor & 0xc0)) {
    throw invalid('Sıkıştırılmamış, paletsiz 24 veya 32 bit TGA (tip 2) gönderin.');
  }
  if (w !== width || h !== height) throw invalid(`TGA tam olarak ${width}×${height} piksel olmalı.`);
  const stride = bits / 8, offset = 18 + idLength;
  if (offset + w * h * stride > bytes.length) throw invalid('TGA piksel verisi eksik.');
  const rgb = Buffer.alloc(w * h * 3);
  for (let y = 0; y < h; y++) {
    const dy = descriptor & 0x20 ? y : h - 1 - y;
    for (let x = 0; x < w; x++) {
      const dx = descriptor & 0x10 ? w - 1 - x : x;
      const source = offset + (y * w + x) * stride;
      const target = (dy * w + dx) * 3;
      rgb[target] = bytes[source + 2];
      rgb[target + 1] = bytes[source + 1];
      rgb[target + 2] = bytes[source];
    }
  }
  return { rgb, width: w, height: h };
}
