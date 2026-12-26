# Primitive: `screen-record`

Capture **continuous `60fps` live motion** (smooth scrolling, real-time agent streaming, drag-and-drop, canvas interactions) when step-captured PNGs aren't enough, then composite deterministically inside `scene.html`.

## Capture Methods (macOS)

### 1. Single-Window Recording (`screencapture` — Preferred, Zero Desktop Clutter)
Record one exact window cleanly (find `<windowID>` via `orca computer list-windows` or Quartz window list):
```bash
# Timed 8-second silent recording of one window:
screencapture -x -V 8 -l <windowID> assets/screen-record/raw_clip.mov
```

### 2. Full-Display / Region `60fps` Recording (`ffmpeg` AVFoundation)
Discover screen index first (`ffmpeg -f avfoundation -list_devices true -i ""`), then capture cropped cleanly:
```bash
ffmpeg -y -f avfoundation -framerate 60 -capture_cursor 0 -i "1:none" \
  -t 8 -vf "crop=1920:1080:0:0,format=yuv420p" \
  -c:v libx264 -preset veryfast -crf 15 assets/screen-record/raw_clip.mp4
```
> **Pro Tip (`-capture_cursor 0`):** Hide the jittery OS cursor during recording when you plan to overlay an Emil-Kowalski-eased synthetic cursor + click ripple in `scene.html`.

## Trim & Normalize Before Compositing
Trim dead lead-in/lead-out and re-encode with frequent keyframes (`-g 1` intra-only mezzanine for instant frame-exact `<video>` seeking in Chrome!):
```bash
ffmpeg -y -ss 1.2 -to 5.8 -i assets/screen-record/raw_clip.mov \
  -vf "fps=60,scale=1920:-2,format=yuv420p" \
  -c:v libx264 -g 1 -crf 14 -an assets/screen-record/demo_trim.mp4
```

## Deterministic `<video>` Compositing Inside `scene.html`
Never let `<video>` play on wall-clock time during `render_cdp.mjs` capture! Seek deterministically inside `window.renderAtTime(t)` and return the seek promise:
```js
function seekVideo(videoEl, targetSec) {
  const clamped = Math.max(0, Math.min(videoEl.duration - 0.001, targetSec));
  if (Math.abs(videoEl.currentTime - clamped) < 0.002) return Promise.resolve();
  return new Promise((resolve) => {
    videoEl.addEventListener("seeked", () => resolve(), { once: true });
    videoEl.currentTime = clamped;
  });
}
// Inside window.renderAtTime(t):
// return seekVideo(demoVideo, (t - beatT0) * playbackRate).then(() => drawStage(t));
```
Frame the `<video>` inside a rounded window bezel with soft layered shadow, zoomed pan/scale curve, and subtle shallow-DOF backdrop so live recordings match the rest of the video's art direction seamlessly.
