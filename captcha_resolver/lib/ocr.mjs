import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
import sharp from 'sharp';
import * as ort from 'onnxruntime-node';

// This service processes tiny one-shot images; retaining libvips operations,
// image buffers or open-file cache entries has no benefit here.
sharp.cache(false);

export const modelDirectory = fileURLToPath(new URL('../model/', import.meta.url));

export async function createOCR({ directory = modelDirectory } = {}) {
  const metadata = JSON.parse(await fs.readFile(path.join(directory, 'metadata.json'), 'utf8'));
  const count = metadata.character_count ?? metadata.crops?.length ?? 4;
  if (!Number.isInteger(count) || count < 1 || count > 8) throw new Error('Model karakter sayisi 1-8 arasinda olmali.');
  metadata.character_count = count;
  const metrics = JSON.parse(await fs.readFile(path.join(directory, 'metrics.json'), 'utf8'));
  const session = await ort.InferenceSession.create(path.join(directory, 'pin-ocr.onnx'), {
    executionProviders: ['cpu'], intraOpNumThreads: 4, interOpNumThreads: 1,
    graphOptimizationLevel: 'all',
  });

  async function preprocess(buffer) {
    const image = sharp(buffer, { limitInputPixels: 256 * 64, animated: false, failOn: 'warning' });
    try {
      const info = await image.metadata();
      if (info.width !== metadata.input_width || info.height !== metadata.input_height || (info.pages ?? 1) !== 1) {
        throw Object.assign(new Error('Görsel tam olarak 256×64 piksel ve tek kare olmalı.'), { status: 422 });
      }
      if (!['png', 'jpeg', 'webp'].includes(info.format)) {
        throw Object.assign(new Error('PNG, JPEG veya WebP görsel yükleyin.'), { status: 415 });
      }
      // PIL convert(L) uses these luma coefficients. Mirror training byte rounding explicitly.
      const rgb = await image.flatten({ background: '#ffffff' }).toColourspace('srgb').removeAlpha().raw().toBuffer();
      const gray = new Uint8Array(256 * 64);
      for (let p = 0; p < gray.length; p++) {
        gray[p] = (19595 * rgb[p * 3] + 38470 * rgb[p * 3 + 1] + 7471 * rgb[p * 3 + 2] + 32768) >> 16;
      }
      const values = new Float32Array(count * metadata.crop_height * metadata.crop_width);
      let index = 0;
      const alignment = metadata.alignment;
      let crops = metadata.crops;
      if (alignment) {
        const energy = new Float64Array(256);
        for (let x = 0; x < 256; x++) {
          let density = 0;
          for (let y = 0; y < 64; y++) density += 1 - gray[y * 256 + x] / 255;
          energy[x] = Math.max(0, density - alignment.background_density) ** 2;
        }
        let bestScore = -1, firstCenter = 52;
        for (let center = alignment.first_center_min; center <= alignment.first_center_max; center++) {
          let score = 0;
          for (let i = 0; i < count; i++) {
            let value = 0;
            for (let x = 0; x < 256; x++) value += energy[x] * Math.exp(-.5 * ((x - center - alignment.spacing * i) / alignment.sigma) ** 2);
            score += Math.log1p(value);
          }
          if (score > bestScore) { bestScore = score; firstCenter = center; }
        }
        const half = metadata.crop_width / 2;
        crops = Array.from({ length: count }, (_, i) => [firstCenter - half + alignment.spacing * i, 0, firstCenter + half + alignment.spacing * i, metadata.crop_height]);
      }
      for (const [left, top, right, bottom] of crops) {
        for (let y = top; y < bottom; y++) {
          for (let x = left; x < right; x++) values[index++] = 1 - gray[y * 256 + x] / 255;
        }
      }
      return values;
    } finally { image.destroy(); }
  }

  async function recognize(buffer) {
    const start = performance.now();
    const input = await preprocess(buffer);
    const tensor = new ort.Tensor('float32', input, [count, 1, metadata.crop_height, metadata.crop_width]);
    let output;
    try {
      output = await session.run({ images: tensor });
      const logits = output.logits.data;
      const characters = [];
      for (let position = 0; position < count; position++) {
        const row = Array.from(logits.slice(position * metadata.alphabet.length, (position + 1) * metadata.alphabet.length), n => n / metadata.temperature);
        const max = Math.max(...row);
        const exps = row.map(n => Math.exp(n - max));
        const sum = exps.reduce((a, b) => a + b, 0);
        const ranked = exps.map((p, i) => ({ character: metadata.alphabet[i], confidence: p / sum })).sort((a, b) => b.confidence - a.confidence);
        characters.push({ position: position + 1, ...ranked[0], alternatives: ranked.slice(1, 3) });
      }
      return {
        code: characters.map(c => c.character).join(''),
        confidence: characters.reduce((score, c) => score * c.confidence, 1),
        characters, processingMs: Math.round((performance.now() - start) * 10) / 10,
        device: 'cpu',
        confidenceExplanation: 'Güven skoru karakter olasılıklarının çarpımıdır; bu görselin doğru okunduğunun garantisi değildir.',
      };
    } finally {
      tensor.dispose();
      for (const value of Object.values(output ?? {})) value.dispose();
    }
  }
  return { recognize, preprocess, metrics, metadata, session };
}
