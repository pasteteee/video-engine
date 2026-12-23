#!/usr/bin/env node
// Headless renderer: node render.mjs scenes/<name>.js [--w 1920 --h 1080 --fps 30]
//   [--from 0 --to <sec>]   time range (default: whole meta.duration)
//   [--stills 1,4.5,9]      save JPEG stills instead of video
//   [--jobs 2]              split the range across N browsers (parts are concatenated)
//   [--out out/name]        output stem
// Writes <out>.silent.mp4 and <out>.cues.json (sound cues + meta) for audio.py.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn, execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');

const ROOT = path.dirname(new URL(import.meta.url).pathname);
const argv = process.argv.slice(2);
const scene = argv[0];
const opt = (k, d) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d; };
const W = +opt('w', 1920), H = +opt('h', 1080), FPS = +opt('fps', 30);
const name = path.basename(scene, '.js');
const OUT = opt('out', path.join(ROOT, 'out', name + (opt('suffix', ''))));
const jobs = +opt('jobs', 1);
fs.mkdirSync(path.dirname(OUT), { recursive: true });

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.ttf': 'font/ttf', '.png': 'image/png', '.jpg': 'image/jpeg', '.wav': 'audio/wav' };
const server = http.createServer((req, res) => {
  const p = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]));
  if (!p.startsWith(ROOT) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': MIME[path.extname(p)] || 'application/octet-stream' });
  fs.createReadStream(p).pipe(res);
});
await new Promise(r => server.listen(0, r));
const PORT = server.address().port;

async function openPage() {
  const browser = await chromium.launch({
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--disable-gpu-watchdog', '--no-sandbox'],
  });
  const page = await browser.newPage({ viewport: { width: W, height: H } });
  page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') console.log('[page]', m.text().slice(0, 300)); });
  page.on('pageerror', e => console.log('[pageerror]', e.message));
  await page.goto(`http://localhost:${PORT}/index.html`);
  await page.waitForFunction(() => window.__booted, null, { timeout: 60000 });
  const info = await page.evaluate(([s, w, h, f]) => window.__boot(s, w, h, f).then(r => r), [`/${scene}`, W, H, FPS]);
  return { browser, page, info };
}
const grab = async (page, t) => {
  const url = await page.evaluate(t => window.frame(t), t);
  return Buffer.from(url.split(',')[1], 'base64');
};

const first = await openPage();
const { meta, cues } = first.info;
fs.writeFileSync(OUT + '.cues.json', JSON.stringify({ meta, cues }, null, 1));
const stills = opt('stills');
if (stills) {
  for (const s of stills.split(',').map(Number)) {
    const t0 = Date.now();
    fs.writeFileSync(`${OUT}_${s.toFixed(2)}.jpg`, await grab(first.page, s));
    console.log('still', s, (Date.now() - t0) + 'ms');
  }
  await first.browser.close(); server.close(); process.exit(0);
}

const tFrom = +opt('from', 0), tTo = +opt('to', meta.duration);
const f0 = Math.round(tFrom * FPS), f1 = Math.round(tTo * FPS);
const per = Math.ceil((f1 - f0) / jobs);
const parts = [];
async function runPart(j, pg) {
  const a = f0 + j * per, b = Math.min(f1, a + per);
  const file = jobs > 1 ? `${OUT}.part${j}.mp4` : `${OUT}.silent.mp4`;
  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-r', String(FPS), file], { stdio: ['pipe', 'inherit', 'inherit'] });
  const tStart = Date.now();
  for (let f = a; f < b; f++) {
    const buf = await grab(pg.page, f / FPS);
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
    if ((f - a) % 30 === 0) {
      const el = (Date.now() - tStart) / 1000, done = f - a + 1;
      console.log(`[job ${j}] frame ${f}/${b} ${(el / done).toFixed(2)} s/frame, eta ${((b - f) * el / done / 60).toFixed(1)} min`);
    }
  }
  ff.stdin.end(); await new Promise(r => ff.on('close', r));
  await pg.browser.close();
  parts[j] = file;
}
const pages = [first];
for (let j = 1; j < jobs; j++) pages.push(await openPage());
await Promise.all(pages.map((pg, j) => runPart(j, pg)));
if (jobs > 1) {
  const list = OUT + '.parts.txt';
  fs.writeFileSync(list, parts.map(p => `file '${path.resolve(p)}'`).join('\n'));
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', list, '-c', 'copy', OUT + '.silent.mp4']);
  parts.forEach(p => fs.unlinkSync(p)); fs.unlinkSync(list);
}
console.log('done', OUT + '.silent.mp4');
server.close();
