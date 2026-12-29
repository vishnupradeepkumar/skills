#!/usr/bin/env node
/**
 * Zero-Dependency Deterministic Chrome CDP (WebGL/Canvas/SVG) -> FFmpeg Renderer.
 * Uses native Node 22+/26+ WebSocket + fetch + local HTTP server (no puppeteer needed).
 *
 * Usage:
 *   # Fast contact-sheet audit (~3s) with optional caption-safe band gate:
 *   node render_cdp.mjs --html ./scene.html --audit 1.5,8.0,16.0,25.0 [--check-safe-y 854] --out ./build/audit.jpg
 *
 *   # High-contrast PNG thumbnail (automatically appends ?thumb=1):
 *   node render_cdp.mjs --html ./scene.html --thumb 2.5 [--check-safe-y 854] --out ./out/thumbnail.png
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

function printHelp() {
  console.log(`Usage: node render_cdp.mjs --html <scene.html> [options]

Modes (pick one):
  --audit <t1,t2,...>     Render multi-beat contact sheet JPG (~3s)
  --thumb <t_sec>         Render clean PNG thumbnail (appends ?thumb=1)
  --duration <sec>        Render full MP4 video (default 10s)

Options:
  --out <path>            Output file path (.jpg / .png / .mp4)
  --width <px>            Viewport width (default 1920)
  --height <px>           Viewport height (default 1080)
  --fps <n>               Frame rate for MP4 render (default 30)
  --audio <path>          Audio track to mux into MP4
  --burn-srt <path>       Burn styled SRT captions onto frames
  --check-safe-y <px>     Fail fast if non-backdrop pixels appear in y >= <px> (on --audit / --thumb)
  --help, -h              Show this help message`);
}

function parseArgs(argv) {
  const out = {};
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === "-h" || argv[i] === "--help") {
      out.help = true;
    } else if (argv[i].startsWith("--")) {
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

async function checkSafeBand(cdp, frameB64, mimeType, t, safeY, width, height) {
  const hasBackdropFn = await cdp.send("Runtime.evaluate", {
    expression: "typeof window.renderBackdropAtTime === 'function'",
    returnByValue: true,
  });
  let backdropB64 = null;
  if (hasBackdropFn.result?.value === true) {
    const br = await cdp.send("Runtime.evaluate", {
      expression: `Promise.resolve(window.renderBackdropAtTime(${t}, ${width}, ${height})).then(() => true)`,
      awaitPromise: true,
    });
    if (!br.exceptionDetails) {
      const shot = await cdp.send("Page.captureScreenshot", {
        format: mimeType === "image/png" ? "png" : "jpeg",
        ...(mimeType === "image/png" ? {} : { quality: 92 }),
      });
      backdropB64 = shot.data;
    }
  }

  const expr = `(async () => {
    const loadImg = (b64) => new Promise((res, rej) => {
      const img = new Image();
      img.onload = () => res(img);
      img.onerror = rej;
      img.src = "data:${mimeType};base64," + b64;
    });
    const safeY = Math.max(0, Math.min(${height - 1}, ${Math.round(safeY)}));
    const bandH = ${height} - safeY;
    if (bandH <= 0) return { ratio: 0, pct: 0, colliding: 0, total: 0, failed: false, skippedWipe: false };

    const c1 = document.createElement("canvas");
    c1.width = ${width}; c1.height = ${height};
    const g1 = c1.getContext("2d", { willReadFrequently: true });
    g1.drawImage(await loadImg(${JSON.stringify(frameB64)}), 0, 0, ${width}, ${height});
    const d1 = g1.getImageData(0, safeY, ${width}, bandH).data;

    const total = ${width} * bandH;
    let colliding = 0;
    let sumR = 0, sumG = 0, sumB = 0, sumSqR = 0, sumSqG = 0, sumSqB = 0;

    if (${JSON.stringify(Boolean(backdropB64))}) {
      const c2 = document.createElement("canvas");
      c2.width = ${width}; c2.height = ${height};
      const g2 = c2.getContext("2d", { willReadFrequently: true });
      g2.drawImage(await loadImg(${JSON.stringify(backdropB64 || "")}), 0, 0, ${width}, ${height});
      const d2 = g2.getImageData(0, safeY, ${width}, bandH).data;
      for (let i = 0; i < d1.length; i += 4) {
        const dr = Math.abs(d1[i] - d2[i]);
        const dg = Math.abs(d1[i + 1] - d2[i + 1]);
        const db = Math.abs(d1[i + 2] - d2[i + 2]);
        if (Math.max(dr, dg, db) > 18) {
          colliding++;
          sumR += d1[i]; sumG += d1[i + 1]; sumB += d1[i + 2];
          sumSqR += d1[i] * d1[i]; sumSqG += d1[i + 1] * d1[i + 1]; sumSqB += d1[i + 2] * d1[i + 2];
        }
      }
    } else {
      const median = (arr) => { arr.sort((a, b) => a - b); return arr[arr.length >> 1]; };
      // Corner fallback median (bottom-left and bottom-right corners)
      const cR = [], cG = [], cB = [];
      for (const y of [bandH - 4, bandH - 8, bandH - 12]) {
        if (y < 0) continue;
        for (const x of [4, 8, 12, ${width} - 13, ${width} - 9, ${width} - 5]) {
          const idx = (y * ${width} + x) * 4;
          cR.push(d1[idx]); cG.push(d1[idx + 1]); cB.push(d1[idx + 2]);
        }
      }
      const fbR = median(cR), fbG = median(cG), fbB = median(cB);
      const edgeXs = [2, 6, 10, ${width} - 11, ${width} - 7, ${width} - 3];

      for (let y = 0; y < bandH; y++) {
        const rowOff = y * ${width} * 4;
        const eR = [], eG = [], eB = [];
        for (const ex of edgeXs) {
          const idx = rowOff + ex * 4;
          eR.push(d1[idx]); eG.push(d1[idx + 1]); eB.push(d1[idx + 2]);
        }
        const leftDiff = Math.max(Math.abs(eR[0] - eR[5]), Math.abs(eG[0] - eG[5]), Math.abs(eB[0] - eB[5]));
        const bgR = leftDiff <= 25 ? median(eR) : fbR;
        const bgG = leftDiff <= 25 ? median(eG) : fbG;
        const bgB = leftDiff <= 25 ? median(eB) : fbB;

        for (let x = 12; x < ${width} - 12; x++) {
          const idx = rowOff + x * 4;
          const r = d1[idx], g = d1[idx + 1], b = d1[idx + 2];
          if (Math.max(Math.abs(r - bgR), Math.abs(g - bgG), Math.abs(b - bgB)) > 18) {
            colliding++;
            sumR += r; sumG += g; sumB += b;
            sumSqR += r * r; sumSqG += g * g; sumSqB += b * b;
          }
        }
      }
    }

    const ratio = colliding / Math.max(1, total);
    let skippedWipe = false;
    if (ratio > 0.90 && colliding > 0) {
      const varR = sumSqR / colliding - Math.pow(sumR / colliding, 2);
      const varG = sumSqG / colliding - Math.pow(sumG / colliding, 2);
      const varB = sumSqB / colliding - Math.pow(sumB / colliding, 2);
      if (Math.max(varR, varG, varB) < 64) skippedWipe = true;
    }
    return {
      ratio,
      pct: Number((ratio * 100).toFixed(2)),
      colliding,
      total,
      skippedWipe,
      failed: !skippedWipe && ratio > 0.005,
    };
  })()`;

  const res = await cdp.send("Runtime.evaluate", {
    expression: expr,
    awaitPromise: true,
    returnByValue: true,
  });
  if (res.exceptionDetails) {
    throw new Error(`checkSafeBand(t=${t}) failed: ${res.exceptionDetails.exception?.description || res.exceptionDetails.text}`);
  }
  return res.result?.value;
}

async function main() {
  const args = parseArgs(process.argv);
  if (args.help) {
    printHelp();
    process.exit(0);
  }
  if (!args.html) {
    printHelp();
    process.exit(2);
  }
  const htmlPath = path.resolve(args.html);
  const rootDir = path.dirname(htmlPath);
  const htmlName = path.basename(htmlPath);
  const width = Number(args.width || 1920);
  const height = Number(args.height || 1080);
  const safeY = args["check-safe-y"] !== undefined ? Number(args["check-safe-y"]) : null;
  if (safeY !== null && (Number.isNaN(safeY) || safeY < 0 || safeY >= height)) {
    throw new Error(`Invalid --check-safe-y value: ${args["check-safe-y"]} (expected 0 <= px < ${height})`);
  }

  const { srv, port } = await startStaticServer(rootDir);
  const { proc, debugPort, userDataDir } = await launchChrome(width, height);
  let cdp;
  const pageErrors = [];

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
      const msg = p.exceptionDetails?.exception?.description || p.exceptionDetails?.text || "Unknown page exception";
      console.error("PAGE EXCEPTION:", msg);
      pageErrors.push(`pageerror: ${msg}`);
    });
    cdp.on("Runtime.consoleAPICalled", (p) => {
      if (p.type === "error") {
        const text = (p.args || [])
          .map((a) => a.value ?? a.description ?? a.unserializableValue ?? a.type)
          .join(" ");
        console.error("CONSOLE ERROR:", text);
        pageErrors.push(`console.error: ${text}`);
      }
    });

    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: 1,
      mobile: false,
    });

    const loaded = new Promise((res) => cdp.on("Page.loadEventFired", res));
    const pageUrl = new URL(`http://127.0.0.1:${port}/${encodeURIComponent(htmlName)}`);
    pageUrl.searchParams.set("w", String(width));
    pageUrl.searchParams.set("h", String(height));
    if (args.thumb !== undefined) {
      pageUrl.searchParams.set("thumb", "1");
    }
    await cdp.send("Page.navigate", { url: pageUrl.toString() });
    await loaded;

    const readyRes = await cdp.send("Runtime.evaluate", {
      expression: "Promise.resolve(window.__ASSETS_READY || document.fonts?.ready || true).then(() => true)",
      awaitPromise: true,
    });
    if (readyRes.exceptionDetails) {
      const msg = readyRes.exceptionDetails.exception?.description || readyRes.exceptionDetails.text;
      throw new Error(`__ASSETS_READY rejected: ${msg}`);
    }
    if (pageErrors.length) {
      throw new Error(`Aborted due to ${pageErrors.length} page/console error(s) during load:\n  - ${pageErrors.join("\n  - ")}`);
    }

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
      const prevErrCount = pageErrors.length;
      const r = await cdp.send("Runtime.evaluate", {
        expression: `Promise.resolve(typeof window.renderAtTime === 'function' ? window.renderAtTime(${t}, ${width}, ${height}) : true).then(() => { if (window.__renderCaptionOverlay) window.__renderCaptionOverlay(${t}); return true; })`,
        awaitPromise: true,
      });
      if (r.exceptionDetails) {
        throw new Error(`renderAtTime(${t}) failed: ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}`);
      }
      if (pageErrors.length > prevErrCount) {
        throw new Error(`renderAtTime(${t}) emitted page/console error(s):\n  - ${pageErrors.slice(prevErrCount).join("\n  - ")}`);
      }
    };

    if (args.thumb !== undefined) {
      const t = Number(args.thumb === true ? 0 : args.thumb);
      const outPng = path.resolve(args.out || "./out/thumbnail.png");
      fs.mkdirSync(path.dirname(outPng), { recursive: true });
      await evalRender(t);
      const { data } = await cdp.send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(outPng, Buffer.from(data, "base64"));
      console.log(`THUMBNAIL -> ${outPng} (t=${t}s, ${width}x${height}, thumb=1)`);
      if (safeY !== null) {
        const chk = await checkSafeBand(cdp, data, "image/png", t, safeY, width, height);
        if (chk.failed) {
          throw new Error(`SAFE-Y GATE FAILED at t=${t}s: ${chk.pct}% (${chk.colliding}/${chk.total}) non-backdrop pixels in y >= ${safeY}`);
        }
        console.log(`SAFE-Y CHECK PASS (t=${t}s, y>=${safeY}: ${chk.pct}% non-backdrop)`);
      }
    } else if (args.audit) {
      const times = String(args.audit).split(",").map((s) => Number(s.trim())).filter((n) => !Number.isNaN(n));
      const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "explainer-audit-"));
      const safeFailures = [];
      try {
        for (let i = 0; i < times.length; i++) {
          await evalRender(times[i]);
          const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 90 });
          fs.writeFileSync(path.join(tmpDir, `f${String(i).padStart(3, "0")}.jpg`), Buffer.from(data, "base64"));
          if (safeY !== null) {
            const chk = await checkSafeBand(cdp, data, "image/jpeg", times[i], safeY, width, height);
            if (chk.failed) {
              safeFailures.push(`t=${times[i]}s (${chk.pct}% non-backdrop in y >= ${safeY})`);
            }
          }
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
        if (safeY !== null) {
          if (safeFailures.length) {
            throw new Error(`SAFE-Y GATE FAILED (y >= ${safeY}):\n  - ${safeFailures.join("\n  - ")}`);
          }
          console.log(`SAFE-Y CHECK PASS (${times.length} frames clean in y >= ${safeY})`);
        }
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
    if (cdp) {
      try { cdp.close(); } catch {}
    }
    try { srv.closeAllConnections?.(); } catch {}
    try { srv.close(); } catch {}
    const exited = new Promise((r) => {
      if (proc.exitCode !== null || proc.killed) return r();
      const t = setTimeout(() => { try { proc.kill("SIGKILL"); } catch {} r(); }, 1000);
      proc.once("exit", () => { clearTimeout(t); r(); });
      try { proc.kill("SIGTERM"); } catch {}
    });
    await exited;
    try { fs.rmSync(userDataDir, { recursive: true, force: true, maxRetries: 5, retryDelay: 50 }); } catch {}
  }
}

main()
  .then(() => process.exit(0))
  .catch((err) => {
    console.error(err.stack || err.message || err);
    process.exit(1);
  });
