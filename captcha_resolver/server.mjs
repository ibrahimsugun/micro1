import express from 'express';
import multer from 'multer';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createOCR } from './lib/ocr.mjs';
import sharp from 'sharp';
import { performance } from 'node:perf_hooks';
import { decodeTga } from './lib/tga.mjs';
import { createImageWorker } from './lib/image-worker.mjs';

export async function createApp({ modelDirectory } = {}) {
  const ocr = await createOCR({ directory: modelDirectory });
  const app = express();
  app.disable('x-powered-by');
  const upload = multer({ storage: multer.memoryStorage(), limits: { fileSize: 2 * 1024 * 1024, files: 1, fields: 0 } });
  const imageWorker = createImageWorker();
  // test.html dosyadan (file://) acildiginda da API'ye erisebilsin diye CORS acik.
  // Private-Network basligi, Chrome'un yerel aga yapilan istegi engellememesi icindir.
  app.use((req, res, next) => {
    res.set('Access-Control-Allow-Origin', '*');
    if (req.method !== 'OPTIONS') return next();
    res.set({
      'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type',
      'Access-Control-Allow-Private-Network': 'true',
      'Access-Control-Max-Age': '600',
    });
    res.sendStatus(204);
  });
  app.get('/api/health', (_req, res) => res.json({ ready: true, device: 'cpu' }));
  // Test sayfasi sunucudan da acilabilir: http://127.0.0.1:3000/test
  app.get('/test', (_req, res) => res.sendFile(fileURLToPath(new URL('./test.html', import.meta.url))));
  app.post('/api/recognize', imageWorker(upload.single('image'), async (req, res) => {
    if (!req.file) return res.status(400).json({ error: 'Bir görsel seçin (image alanı).' });
    // originalname is deliberately never passed to OCR. Only uploaded bytes are used.
    res.json(await ocr.recognize(req.file.buffer));
  }));
  app.post('/api/recognize/tga', imageWorker(express.raw({ type: ['application/octet-stream', 'image/x-tga', 'image/tga'], limit: '2mb' }), async (req, res) => {
    if (!req.is(['application/octet-stream', 'image/x-tga', 'image/tga'])) {
      return res.status(415).json({ error: 'Content-Type: application/octet-stream kullanın; gövdede ham TGA baytlarını gönderin.' });
    }
    if (!Buffer.isBuffer(req.body) || !req.body.length) return res.status(400).json({ error: 'İstek gövdesinde TGA verisi bulunamadı.' });
    const start = performance.now();
    const { rgb, width, height } = decodeTga(req.body, { width: ocr.metadata.input_width, height: ocr.metadata.input_height });
    // Keep the existing PNG preprocessing path identical to browser inference.
    // The conversion happens entirely in RAM; no file or training label is created.
    const image = sharp(rgb, { raw: { width, height, channels: 3 } });
    let png;
    try { png = await image.png().toBuffer(); }
    finally { image.destroy(); }
    const result = await ocr.recognize(png);
    result.processingMs = Math.round((performance.now() - start) * 10) / 10;
    res.json(result);
  }));
  app.use((_req, res) => res.status(404).json({ error: 'Endpoint bulunamadı.' }));
  app.use((error, _req, res, _next) => {
    if (error.type === 'entity.too.large') return res.status(413).json({ error: 'TGA verisi en fazla 2 MB olabilir.' });
    const status = error instanceof multer.MulterError ? 400 : error.status || 422;
    const message = error.code === 'LIMIT_FILE_SIZE' ? 'Görsel en fazla 2 MB olabilir.' : error instanceof multer.MulterError ? 'Tek bir görsel yükleyin.' : error.status ? error.message : 'Görsel okunamadı. Geçerli bir 256×64 PNG, JPEG veya WebP dosyası seçin.';
    res.status(status).json({ error: message });
  });
  return { app, ocr };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { app } = await createApp();
  const host = process.env.HOST || '0.0.0.0';
  const port = Number(process.env.PORT || 3000);
  const server = app.listen(port, host, () => console.log(`PIN OCR hazır · CPU\nhttp://${host}:${port}`));
  server.on('error', error => { console.error(error.message); process.exitCode = 1; });
}
