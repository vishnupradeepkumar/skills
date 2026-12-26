#!/usr/bin/env node
/**
 * Zero-Dependency Deterministic Chrome CDP (WebGL/Canvas/SVG) -> FFmpeg Renderer.
 * Uses native Node 22+/26+ WebSocket + fetch + local HTTP server (no puppeteer needed).
 *
 * Usage:
 *   # Fast contact-sheet audit (~3s):
 *   node render_cdp.mjs --html ./scene.html --audit 1.5,8.0,16.0,25.0 --out ./build/audit.jpg
 *
 *   # High-contrast PNG thumbnail:
 *   node render_cdp.mjs --html ./scene.html --thumb 2.5 --out ./out/thumbnail.png
 *
 *   # Full 1080p 30fps H.264/AAC render:
 *   node render_cdp.mjs --html ./scene.html --audio ./build/audio/master_mix.wav \
 *     --duration 60 --fps 30 --width 1920 --height 1080 --out ./out/master_16x9.mp4
 *
 *   # Optional burned-in SRT subtitles:
 *   node render_cdp.mjs ... --burn-srt ./out/captions.srt
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { spawn } from "node:child_process";

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "application/javascript; charset=utf-8",
  ".mjs": "application/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".ttf": "font/ttf",
  ".srt": "text/plain; charset=utf-8",
};

function parseArgs(argv) {
  const out = {};
  for (let i = 2; i < argv.length; i++) {
    if (argv[i].startsWith("--")) {
      const k = argv[i].slice(2);
      out[k] = argv[i + 1] && !argv[i + 1].startsWith("--") ? argv[++i] : true;
    }
  }
  return out;
}

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean);
  for (const c of candidates) {
    if (fs.existsSync(c)) return c;
  }
  throw new Error("Chrome/Chromium executable not found. Set CHROME_PATH.");
}

function startStaticServer(rootDir) {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const clean = decodeURIComponent((req.url || "/").split("?")[0]).replace(/^\/+/, "");
      const fp = path.resolve(rootDir, clean);
      if (!fp.startsWith(path.resolve(rootDir))) {
        res.writeHead(403);
        res.end("Forbidden");
        return;
      }
      if (fs.existsSync(fp) && fs.statSync(fp).isFile()) {
        res.writeHead(200, {
          "Content-Type": MIME[path.extname(fp).toLowerCase()] || "application/octet-stream",
          "Access-Control-Allow-Origin": "*",
        });
        fs.createReadStream(fp).pipe(res);
      } else {
        res.writeHead(404);
        res.end("Not found");
      }
    });
    srv.listen(0, "127.0.0.1", () => resolve({ srv, port: srv.address().port }));
  });
}

function launchChrome(width, height) {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "explainer-chrome-"));
  const chromeArgs = [
    "--headless=new",
    "--remote-debugging-port=0",
    `--user-data-dir=${userDataDir}`,
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-extensions",
    "--hide-scrollbars",
    "--mute-audio",
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    ...(process.platform === "darwin" ? ["--use-gl=angle", "--use-angle=metal"] : []),
    `--window-size=${width},${height}`,
    "about:blank",
  ];
  const proc = spawn(findChrome(), chromeArgs, { stdio: ["ignore", "pipe", "pipe"] });
  return new Promise((resolve, reject) => {
    let buf = "";
    const timer = setTimeout(() => {
      proc.kill("SIGKILL");
      reject(new Error("Timed out waiting for Chrome DevTools endpoint.\n" + buf.slice(-1000)));
    }, 15000);

    proc.stderr.on("data", (chunk) => {
      buf += chunk.toString();
      const m = buf.match(/DevTools listening on (ws:\/\/127\.0\.0\.1:(\d+)\/devtools\/browser\/[^\s]+)/);
      if (m) {
        clearTimeout(timer);
        resolve({ proc, debugPort: Number(m[2]), userDataDir });
      }
    });
    proc.on("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`Chrome exited early (${code}):\n${buf.slice(-1000)}`));
    });
  });
}

class CDPClient {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
  }
  connect() {
    return new Promise((resolve, reject) => {
      this.ws = new WebSocket(this.wsUrl);
      this.ws.addEventListener("open", () => resolve());
      this.ws.addEventListener("error", (e) => reject(e));
      this.ws.addEventListener("message", (ev) => {
        const msg = JSON.parse(String(ev.data));
        if (msg.id && this.pending.has(msg.id)) {
          const { resolve: res, reject: rej } = this.pending.get(msg.id);
          this.pending.delete(msg.id);
          if (msg.error) rej(new Error(`CDP ${msg.error.code}: ${msg.error.message}`));
          else res(msg.result);
        } else if (msg.method && this.listeners.has(msg.method)) {
          for (const fn of this.listeners.get(msg.method)) fn(msg.params);
        }
      });
    });
  }
  on(method, fn) {
    if (!this.listeners.has(method)) this.listeners.set(method, []);
    this.listeners.get(method).push(fn);
  }
  send(method, params = {}) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() {
    if (this.ws && this.ws.readyState <= 1) this.ws.close();
  }
}

function parseSrtTime(ts) {
  const [hh, mm, rest] = ts.trim().split(":");
  const [ss, ms] = rest.replace(".", ",").split(",");
  return Number(hh) * 3600 + Number(mm) * 60 + Number(ss) + Number(ms) / 1000;
}

function parseSrtFile(srtPath) {
  const raw = fs.readFileSync(path.resolve(srtPath), "utf8").trim();
  if (!raw) return [];
  return raw
    .split(/\r?\n\r?\n+/)
    .map((block) => {
      const lines = block.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      if (lines.length < 3) return null;
      const m = lines[1].match(/(\d\d:\d\d:\d\d[,.]\d\d\d)\s*-->\s*(\d\d:\d\d:\d\d[,.]\d\d\d)/);
      if (!m) return null;
      return { start: parseSrtTime(m[1]), end: parseSrtTime(m[2]), text: lines.slice(2).join("\n") };
    })
    .filter(Boolean);
}

async function runFFmpeg(args) {
  return new Promise((resolve, reject) => {
    const p = spawn("ffmpeg", args, { stdio: ["ignore", "inherit", "pipe"] });
    let err = "";
    p.stderr.on("data", (d) => (err += d.toString()));
    p.on("close", (code) => (code === 0 ? resolve() : reject(new Error(err.slice(-1500) || `ffmpeg exit ${code}`))));
  });
}

async function main() {
  const args = parseArgs(process.argv);
  if (!args.html) {
    console.error("Usage: node render_cdp.mjs --html scene.html [--audit t1,t2 | --thumb t | --duration S --fps 30] --out path");
    process.exit(2);
  }
  const htmlPath = path.resolve(args.html);
  const rootDir = path.dirname(htmlPath);
  const htmlName = path.basename(htmlPath);
  const width = Number(args.width || 1920);
  const height = Number(args.height || 1080);

  const { srv, port } = await startStaticServer(rootDir);
  const { proc, debugPort, userDataDir } = await launchChrome(width, height);
  let cdp;

  try {
    const targetsRes = await fetch(`http://127.0.0.1:${debugPort}/json/list`);
    const targets = await targetsRes.json();
    const pageTarget = targets.find((t) => t.type === "page" && t.webSocketDebuggerUrl);
    if (!pageTarget) throw new Error("No page target available in Chrome CDP.");

    cdp = new CDPClient(pageTarget.webSocketDebuggerUrl);
    await cdp.connect();
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    cdp.on("Runtime.exceptionThrown", (p) => {
      console.error("PAGE EXCEPTION:", p.exceptionDetails?.exception?.description || p.exceptionDetails?.text);
    });

    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile: false,
    });

    const loaded = new Promise((res) => cdp.on("Page.loadEventFired", res));
    const url = `http://127.0.0.1:${port}/${htmlName}?w=${width}&h=${height}`;
    await cdp.send("Page.navigate", { url });
    await loaded;

    await cdp.send("Runtime.evaluate", {
      expression: "Promise.resolve(window.__ASSETS_READY || document.fonts?.ready || true).then(() => true)",
      awaitPromise: true,
    });

    const srtCues = args["burn-srt"] ? parseSrtFile(args["burn-srt"]) : null;
    if (srtCues && srtCues.length) {
      const safeBottomPct = height > width ? 20 : height === width ? 9 : 7;
      const fontSizePx = Math.max(26, Math.round(Math.min(width, height) * 0.038));
      const injectJs = `(() => {
        const cues = ${JSON.stringify(srtCues)};
        const el = document.createElement('div');
        el.id = '__explainer_caption_overlay';
        Object.assign(el.style, {
          position: 'fixed', left: '50%', bottom: '${safeBottomPct}%',
          transform: 'translateX(-50%) scale(0.96)', transformOrigin: 'center bottom',
          maxWidth: '82%', padding: '10px 22px', borderRadius: '14px',
          background: 'rgba(11, 15, 23, 0.80)', border: '1px solid rgba(255,255,255,0.10)',
          boxShadow: '0 12px 32px rgba(0,0,0,0.38)', backdropFilter: 'blur(10px)',
          color: '#F8FAFC', fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, sans-serif',
          fontSize: '${fontSizePx}px', fontWeight: '650', lineHeight: '1.28',
          letterSpacing: '-0.015em', fontVariantNumeric: 'tabular-nums',
          textAlign: 'center', whiteSpace: 'pre-line', pointerEvents: 'none',
          zIndex: '2147483647', opacity: '0', filter: 'blur(2px)'
        });
        document.body.appendChild(el);
        window.__renderCaptionOverlay = (t) => {
          const active = cues.find((c) => t >= c.start && t <= c.end);
          if (!active) { el.style.opacity = '0'; return; }
          el.textContent = active.text;
          const enter = Math.min(1, Math.max(0, (t - active.start) / 0.14));
          const ease = 1 - Math.pow(1 - enter, 3);
          el.style.opacity = String(ease);
          el.style.transform = 'translateX(-50%) scale(' + (0.96 + 0.04 * ease).toFixed(4) + ')';
          el.style.filter = 'blur(' + ((1 - ease) * 2).toFixed(2) + 'px)';
        };
      })()`;
      await cdp.send("Runtime.evaluate", { expression: injectJs });
    }

    const evalRender = async (t) => {
      const r = await cdp.send("Runtime.evaluate", {
        expression: `Promise.resolve(typeof window.renderAtTime === 'function' ? window.renderAtTime(${t}, ${width}, ${height}) : true).then(() => { if (window.__renderCaptionOverlay) window.__renderCaptionOverlay(${t}); return true; })`,
        awaitPromise: true,
      });
      if (r.exceptionDetails) {
        throw new Error(`renderAtTime(${t}) failed: ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}`);
      }
    };

    if (args.thumb !== undefined) {
      const t = Number(args.thumb === true ? 0 : args.thumb);
      const outPng = path.resolve(args.out || "./out/thumbnail.png");
      fs.mkdirSync(path.dirname(outPng), { recursive: true });
      await evalRender(t);
      const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(outPng, Buffer.from(data, "base64"));
      console.log(`THUMBNAIL -> ${outPng} (t=${t}s, ${width}x${height})`);
    } else if (args.audit) {
      const times = String(args.audit).split(",").map((s) => Number(s.trim())).filter((n) => !Number.isNaN(n));
      const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "explainer-audit-"));
      try {
        for (let i = 0; i < times.length; i++) {
          await evalRender(times[i]);
          const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 90 });
          fs.writeFileSync(path.join(tmpDir, `f${String(i).padStart(3, "0")}.jpg`), Buffer.from(data, "base64"));
        }
        const cols = Math.min(4, Math.max(1, times.length));
        const rows = Math.ceil(times.length / cols);
        const tileW = Math.round(1440 / cols);
        const tileH = Math.round((tileW * height) / width);
        const outJpg = path.resolve(args.out || "./build/audit_sheet.jpg");
        fs.mkdirSync(path.dirname(outJpg), { recursive: true });
        await runFFmpeg([
          "-y", "-v", "error", "-framerate", "1",
          "-i", path.join(tmpDir, "f%03d.jpg"),
          "-vf", `scale=${tileW}:${tileH},tile=${cols}x${rows}`,
          "-frames:v", "1", "-q:v", "2", outJpg,
        ]);
        console.log(`AUDIT SHEET -> ${outJpg} (${times.length} frames, ${cols}x${rows})`);
      } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
      }
    } else {
      const fps = Number(args.fps || 30);
      const duration = Number(args.duration || 10);
      const total = Math.round(fps * duration);
      const outMp4 = path.resolve(args.out || "./out/master_16x9.mp4");
      fs.mkdirSync(path.dirname(outMp4), { recursive: true });

      const ffArgs = [
        "-y", "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", String(fps), "-i", "pipe:0",
        ...(args.audio ? ["-i", path.resolve(args.audio)] : []),
        "-vf", "scale=in_range=full:out_range=limited,format=yuv420p",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        "-color_range", "tv",
        ...(args.audio ? ["-c:a", "aac", "-b:a", "192k", "-t", String(duration)] : ["-t", String(duration)]),
        "-movflags", "+faststart", outMp4,
      ];

      const ff = spawn("ffmpeg", ffArgs, { stdio: ["pipe", "inherit", "pipe"] });
      let ffErr = "";
      let ffClosed = false;
      let ffCode = null;
      ff.stderr.on("data", (d) => (ffErr += d.toString()));
      const ffExit = new Promise((r) => ff.on("close", (c) => { ffClosed = true; ffCode = c; r(c); }));
      ff.stdin.on("error", () => {});
      const t0 = Date.now();

      for (let i = 0; i < total; i++) {
        if (ffClosed) throw new Error(`ffmpeg exited early (${ffCode}):\n${ffErr.slice(-1500)}`);
        await evalRender(i / fps);
        const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 94 });
        const buf = Buffer.from(data, "base64");
        if (!ff.stdin.write(buf)) {
          await Promise.race([new Promise((r) => ff.stdin.once("drain", r)), ffExit]);
        }
        if (i % 180 === 0 || i === total - 1) {
          console.error(`Rendered ${i + 1}/${total} frames (${((Date.now() - t0) / 1000).toFixed(1)}s)`);
        }
      }
      ff.stdin.end();
      const code = await ffExit;
      if (code !== 0) throw new Error(`ffmpeg failed (${code}):\n${ffErr.slice(-1500)}`);
      console.log(`RENDERED -> ${outMp4} (${width}x${height} @ ${fps}fps, ${total} frames in ${((Date.now() - t0) / 1000).toFixed(1)}s)`);
    }
  } finally {
    if (cdp) cdp.close();
    const exited = new Promise((r) => {
      if (proc.exitCode !== null || proc.killed) return r();
      const t = setTimeout(() => { try { proc.kill("SIGKILL"); } catch {} r(); }, 2000);
      proc.once("exit", () => { clearTimeout(t); r(); });
      try { proc.kill("SIGTERM"); } catch {}
    });
    await exited;
    srv.close();
    try { fs.rmSync(userDataDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 50 }); } catch {}
  }
}

main().catch((err) => {
  console.error(err.stack || err.message || err);
  process.exit(1);
});
