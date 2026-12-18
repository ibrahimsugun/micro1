import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';

export const defaultAcceptedDirectory = fileURLToPath(new URL('../Accepted/', import.meta.url));

export async function saveAcceptedImage(buffer, label, directory = defaultAcceptedDirectory, count = 4) {
  if (!Number.isInteger(count) || count < 1 || count > 8) throw new Error('Invalid character count');
  const code = typeof label === 'string' ? label.trim() : '';
  if (!new RegExp(`^[A-Za-z0-9]{${count}}$`).test(code)) {
    throw Object.assign(new Error(`PIN tam olarak ${count} harf/rakam içermeli. Büyük/küçük harf ayrımı korunur.`), { status: 422 });
  }
  let png;
  let image;
  try {
    image = sharp(buffer, { limitInputPixels: 256 * 64, animated: false, failOn: 'warning' });
    const info = await image.metadata();
    if (info.width !== 256 || info.height !== 64 || (info.pages ?? 1) !== 1 || !['png', 'jpeg', 'webp'].includes(info.format)) {
      throw new Error('invalid image');
    }
    // Store the full original image, never the model's cropped/normalized input.
    png = await image.png().toBuffer();
  } catch {
    throw Object.assign(new Error('Kaydedilecek görsel 256×64 boyutunda PNG, JPEG veya WebP olmalı.'), { status: 422 });
  } finally { image?.destroy(); }
  try {
    await fs.mkdir(directory, { recursive: true });
    const pattern = new RegExp(`^${code}_(\\d{3,})\\.png$`, 'i');
    const existing = await fs.readdir(directory);
    let index = 0;
    for (const name of existing) {
      const match = pattern.exec(name);
      if (match) index = Math.max(index, Number(match[1]) + 1);
    }
    for (;;) {
      const filename = `${code}_${String(index).padStart(3, '0')}.png`;
      const target = path.join(directory, filename);
      let handle;
      try {
        // Exclusive create also protects against simultaneous saves and Windows case collisions.
        handle = await fs.open(target, 'wx');
      } catch (error) {
        if (error.code === 'EEXIST') { index++; continue; }
        throw error;
      }
      try {
        await handle.writeFile(png);
      } catch (error) {
        await handle.close();
        await fs.unlink(target).catch(() => {});
        throw error;
      }
      await handle.close();
      return { code, index, filename, relativePath: `Accepted/${filename}` };
    }
  } catch (error) {
    throw Object.assign(new Error('Görsel Accepted klasörüne kaydedilemedi. Klasör yazma iznini ve boş disk alanını kontrol edin.', { cause: error }), { status: 500 });
  }
}
