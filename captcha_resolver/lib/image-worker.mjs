// Reserve the worker BEFORE a body parser allocates an image buffer. There is
// no pending-image queue, and a disconnected inference keeps its slot until done.
export function createImageWorker() {
  let busy = false;
  return (parse, handle) => (req, res, next) => {
    if (busy) {
      req.resume(); // Drain without retaining or decoding rejected image bytes.
      return res.status(429).json({ error: 'Model meşgul. Biraz sonra yeniden deneyin.' });
    }
    busy = true;
    let released = false, processing = false;
    const release = () => {
      if (released) return;
      released = true;
      busy = false;
      clearTimeout(uploadTimeout);
      if (req.file) delete req.file.buffer;
      delete req.file;
      delete req.body;
      req.off('aborted', disconnected);
      res.off('close', disconnected);
      res.off('finish', disconnected);
    };
    const disconnected = () => { if (!processing) release(); };
    const uploadTimeout = setTimeout(() => {
      // Stop an unfinished upload; do not accumulate slow pending image bodies.
      res.set('Connection', 'close').status(408).json({ error: 'Görsel yükleme süresi aşıldı.' });
      req.destroy();
      release();
    }, 30_000);
    uploadTimeout.unref();
    req.once('aborted', disconnected);
    res.once('close', disconnected);
    res.once('finish', disconnected);
    try {
      parse(req, res, error => {
        clearTimeout(uploadTimeout);
        if (released) return;
        if (error) { release(); return next(error); }
        if (req.aborted || res.destroyed) { release(); return; }
        processing = true;
        Promise.resolve().then(() => handle(req, res)).catch(error => {
          if (!res.destroyed) next(error);
        }).finally(release);
      });
    } catch (error) { release(); next(error); }
  };
}
