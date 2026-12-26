# Primitive: `media-and-3d`

Composable procedural visual stages and external media ingestion for conceptual, architectural, and editorial beats.

## 1. Isometric 2.5D/3D Stage (`isometric`)
- **Stack:** Orthographic `Three.js` (`OrthographicCamera` at `45°` azimuth, `35.264°` elevation) or pure `30°` vector Canvas/SVG.
- **Core components:** Stacked/exploded plates, flowing glowing data packets along grid splines, spotlight lift (`+18px` along $Y$ with dimmed siblings at `35%` opacity), and `Vector3.project(camera)` upright callout badges (`0.0px` drift).
- **Palette & shading:** Read strictly from `contracts/design_tokens.json` (`top_shade: 1.0`, `left_shade: 0.90`, `right_shade: 0.78`).

## 2. Node/Arc & Orbital Diagram (`node_arc`)
- Uniform rounded icon tiles (`4–6` max) with animated glowing Bezier connector arcs or concentric hub-and-spoke rings pulsing on exact spoken nouns from `vo_timeline.json`.

## 3. Custom Illustrations & Archival Imagery (`image`)
- **AI illustrations / hero visuals:** Invoke `image-generator` (Nano Banana) with the locked `design_tokens.json` palette & minimal uncluttered composition; save under `assets/media/` and register in `assets/manifest.json`.
- **Product SVGs / brand logos / archival photos:** Download or copy locally into `assets/media/` (never hotlink remote URLs inside `scene.html`, which risks CORS taint or flaky capture frames).
- **Preload gate:** Every `<img>` and WebGL texture must resolve before `window.__ASSETS_READY` resolves; use power-of-two textures (`512`/`1024`/`2048`) or disable mipmaps (`LinearFilter`, `ClampToEdgeWrapping`) in WebGL.
