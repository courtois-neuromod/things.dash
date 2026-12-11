// The brain viewer of one page: one brainsprite per (entry, view), made on first use. Every view
// of an entry shares one background picture; each layer set is a lossless label sprite. A value
// map (noise ceiling, response to one image) is one vector of codes over the brain-mask voxels,
// gathered into each view through that view's lookup picture (analysis/responses.py). Both are
// decoded once and composed into the overlay canvas on every change.
// The flat map also has a zoomed view (its own brainsprite): every picture cropped to the window
// of entry.views.flat.zoom, with a thumbnail of the whole map that marks the window. On the flat
// map the regions are the hand-drawn ones (entry.views.flat.hand), whatever the layer set.
/* global brainsprite, brainspriteParcels */
import { roiLut, tLut, codeToT } from "./colormap.js";
import { compose, decodeLabels, decodeCodes, decodeIndex, gather } from "./compose.js";
import { panelSize } from "./outline.js";
import { fromWindow, fullWindow, intoWindow, pixelToSlice, sliceToPixel } from "./zoom.js";

const THUMB_WIDTH = 180; // CSS pixels

function loadImage(url) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`could not load ${url}`));
    img.src = url;
  });
}

function rgbaOf(img) {
  const c = document.createElement("canvas");
  c.width = img.naturalWidth || img.width;
  c.height = img.naturalHeight || img.height;
  const ctx = c.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(img, 0, 0);
  return ctx.getImageData(0, 0, c.width, c.height).data;
}

// The part `win` of a picture, as a canvas (the picture itself when there is no window).
function crop(img, win) {
  if (!win) return img;
  const c = document.createElement("canvas");
  c.width = win.w;
  c.height = win.h;
  c.getContext("2d").drawImage(img, win.x, win.y, win.w, win.h, 0, 0, win.w, win.h);
  return c;
}

// A one-pixel colormap: brainspriteParcels wants one, but the overlay is painted here.
function dummyColormap() {
  const c = document.createElement("canvas");
  c.width = 2;
  c.height = 1;
  return c;
}

export class Viewer {
  constructor(box, { onPick, onUnzoom } = {}) {
    this.box = box;
    this.onPick = onPick || (() => {});
    this.onUnzoom = onUnzoom || (() => {});
    this.handles = new Map(); // "<entry>|<view>[|zoom]" -> Promise<handle>
    this.state = null;
    this.current = null; // handle on screen
    this.vectors = new Map(); // url -> Promise<Uint8Array> (codes per brain-mask voxel)
  }

  // The overlay sprite size of a view (pixels).
  static spriteSize(entry, view) {
    const s = entry.views[view].sprite;
    return { w: s.n_cols * s.nb_slice.Y, h: s.n_rows * s.nb_slice.Z, nb: s.nb_slice };
  }

  // The zoom window of a view, or null (only the flat map has one).
  static zoomOf(entry, view, zoom) {
    return zoom && view === "flat" ? entry.views.flat.zoom || null : null;
  }

  handle(entry, base, view, zoom) {
    const win = Viewer.zoomOf(entry, view, zoom);
    const key = `${entry.id}|${view}${win ? "|zoom" : ""}`;
    if (!this.handles.has(key)) {
      const p = (async () => {
        const v = entry.views[view];
        const full = await loadImage(base + v.bg_file);
        const whole = Viewer.spriteSize(entry, view);
        const size = win ? { w: win.w, h: win.h, nb: { X: 1, Y: win.w, Z: win.h } } : whole;
        const blank = document.createElement("canvas");
        blank.width = size.w;
        blank.height = size.h;
        return { key, entry, base, view, win, whole, full, bg: crop(full, win), size, blank,
          brain: null, wrap: null, thumb: null, layers: new Map(), values: new Map(), lookup: null };
      })();
      p.catch(() => this.handles.delete(key));
      this.handles.set(key, p);
    }
    return this.handles.get(key);
  }

  // The region layer drawn in a view: the hand-drawn regions on the flat map when the entry has
  // them, else layer set `key`.
  static regionLayer(entry, view, key) {
    const hand = view === "flat" && entry.views.flat.hand;
    if (hand) return { key: "hand", about: hand.about, rois: hand.rois, file: hand.file };
    const layer = entry.layers.find((l) => l.key === key);
    return layer ? { ...layer, file: layer.files[view] } : null;
  }

  async layerData(h, key) {
    const layer = key ? Viewer.regionLayer(h.entry, h.view, key) : null;
    if (!layer) return null;
    key = layer.key;
    if (!h.layers.has(key)) {
      const p = loadImage(h.base + layer.file).then((whole) => {
        const img = crop(whole, h.win);
        const parcels = brainspriteParcels({ labels: img, colorMap: dummyColormap(), min: 0, max: 1 });
        return { layer, parcels, labels: decodeLabels(rgbaOf(img)), image: null };
      });
      p.catch(() => h.layers.delete(key));
      h.layers.set(key, p);
    }
    return h.layers.get(key);
  }

  vector(url) {
    if (!this.vectors.has(url)) {
      const p = loadImage(url).then((img) => decodeCodes(rgbaOf(img)));
      p.catch(() => this.vectors.delete(url));
      this.vectors.set(url, p);
    }
    return this.vectors.get(url);
  }

  lookupOf(h) {
    if (!h.lookup) {
      h.lookup = loadImage(h.base + h.entry.views[h.view].lookup_file).then((img) => decodeIndex(rgbaOf(crop(img, h.win))));
      h.lookup.catch(() => (h.lookup = null));
    }
    return h.lookup;
  }

  // The codes of value map `map` ({file, clip, ...}) on the pixels of this view.
  async valueData(h, map) {
    if (!map) return null;
    if (!h.values.has(map.file)) {
      const p = Promise.all([this.vector(h.base + map.file), this.lookupOf(h)])
        .then(([vec, lookup]) => ({ map, codes: gather(vec, lookup) }));
      p.catch(() => h.values.delete(map.file));
      h.values.set(map.file, p);
    }
    return h.values.get(map.file);
  }

  makeBrain(h) {
    const canvas = document.createElement("canvas");
    canvas.className = "brain-canvas";
    h.wrap = document.createElement("div");
    h.wrap.className = `brain-view brain-view-${h.view}`;
    if (h.view !== "volume") {
      // a picture: keep it within ~82% of the viewport height
      h.wrap.style.maxWidth = `min(100%, ${Math.round((82 * h.size.w) / h.size.h)}vh)`;
    }
    h.wrap.append(canvas);
    if (h.win) h.wrap.append(this.makeThumb(h));
    this.box.append(h.wrap);
    const v = h.entry.views[h.view];
    const volume = h.view === "volume";
    h.brain = brainsprite({
      canvas,
      sprite: h.bg,
      nbSlice: volume ? v.bg_sprite.nb_slice : h.size.nb,
      affine: volume ? v.bg_sprite.affine : v.sprite.affine,
      overlays: [{
        sprite: h.blank, nbSlice: h.size.nb, opacity: 0.85, smooth: false,
        draw: (brain, type, rect) => this.drawHook(h, brain, type, rect),
      }],
      flagCoordinates: volume,
      crosshair: true,
      colorCrosshair: "#38bdf8",
      overlayKeys: {},
      onclick: () => this.picked(h),
      ...(volume ? {} : { view: "sagittal", showLR: false }),
    });
  }

  // The thumbnail of the zoomed flat map: the whole map, the window and the crosshair. A click
  // on it shows the whole map.
  makeThumb(h) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "brain-thumb";
    b.title = "Show the whole flat map";
    b.setAttribute("aria-label", "Show the whole flat map");
    const c = document.createElement("canvas");
    const ratio = window.devicePixelRatio || 1;
    c.width = Math.round(THUMB_WIDTH * ratio);
    c.height = Math.round((THUMB_WIDTH * ratio * h.whole.h) / h.whole.w);
    c.style.width = `${THUMB_WIDTH}px`;
    b.append(c);
    b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this.onUnzoom();
    });
    h.thumb = c;
    return b;
  }

  drawThumb(h) {
    const c = h.thumb;
    const ctx = c.getContext("2d");
    const s = c.width / h.whole.w;
    ctx.imageSmoothingEnabled = true;
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.globalAlpha = 0.8;
    ctx.drawImage(h.full, 0, 0, c.width, c.height);
    ctx.globalAlpha = 1;
    const w = h.win;
    const lw = Math.max(1.5, 1.5 * (window.devicePixelRatio || 1));
    ctx.lineWidth = lw;
    ctx.strokeStyle = "#ffaa44";
    ctx.strokeRect(w.x * s + lw / 2, w.y * s + lw / 2, w.w * s - lw, w.h * s - lw);
    if (h.brain) {
      const [col, row] = this.flatPoint(h);
      ctx.fillStyle = "#38bdf8";
      ctx.beginPath();
      ctx.arc(col * s, row * s, 2.5 * (window.devicePixelRatio || 1), 0, 2 * Math.PI);
      ctx.fill();
    }
  }

  // Crosshair of a flat-map handle, in pixels of the whole picture ([column, row]), and back.
  flatPoint(h) {
    const b = h.brain;
    const p = sliceToPixel([b.numSlice.Y, b.numSlice.Z], h.size.h);
    return fromWindow(p, h.win || fullWindow(h.size.w, h.size.h));
  }

  setFlatPoint(h, point) {
    const p = intoWindow(point, h.win || fullWindow(h.size.w, h.size.h));
    if (!p) return false;
    const b = h.brain;
    b.numSlice.X = 0;
    [b.numSlice.Y, b.numSlice.Z] = pixelToSlice(p, h.size.h);
    [b.coordinatesSlice.Y, b.coordinatesSlice.Z] = [b.numSlice.Y, b.numSlice.Z];
    return true;
  }

  // Lines drawn over each panel: coloured ROI outlines (regions "outline"), the selected ROI's outline.
  drawHook(h, brain, type, rect) {
    if (h.thumb) this.drawThumb(h);
    const st = this.state;
    const ld = h.active;
    if (!st || !ld) return;
    const ctx = brain.context;
    if (ld.data && st.regions !== "none") {
      if (st.regions === "outline") {
        const n = panelSize(type, brain.overlays[0].nbSlice);
        const sx = rect.width / n.w;
        const sy = rect.height / n.h;
        ld.data.layer.rois.forEach((roi, i) => {
          const seg = ld.data.parcels.outlineSegments(brain, type, i + 1);
          if (!seg.length) return;
          ctx.save();
          ctx.beginPath();
          for (let k = 0; k < seg.length; k += 4) {
            ctx.moveTo(rect.x + seg[k] * sx, rect.y + seg[k + 1] * sy);
            ctx.lineTo(rect.x + seg[k + 2] * sx, rect.y + seg[k + 3] * sy);
          }
          ctx.strokeStyle = roi.color;
          ctx.lineWidth = 1.5;
          ctx.stroke();
          ctx.restore();
        });
      }
      ld.data.parcels.drawOutline(brain, type, rect);
    }
  }

  // Show `state` ({entry, base, view, layer, value: {file, clip} or null, threshold, negative,
  // regions: "outline" | "none" | "fill", selected}); the latest call wins.
  async show(state) {
    this.state = state;
    const token = (this.token = {});
    const h = await this.handle(state.entry, state.base, state.view, state.zoom);
    const [data, tm] = await Promise.all([this.layerData(h, state.layer), this.valueData(h, state.value)]);
    if (token !== this.token) return;
    for (const other of this.box.querySelectorAll(".brain-view")) other.hidden = true;
    if (!h.brain) this.makeBrain(h);
    h.wrap.hidden = false;
    h.active = { data, tm };
    const sprite = data ? data.parcels.canvas : h.blank;
    h.brain.overlays[0].sprite = sprite;
    const ctx = sprite.getContext("2d");
    const image = ctx.createImageData(h.size.w, h.size.h);
    const lut = data ? roiLut(data.layer.rois, () => state.regions === "fill") : null;
    const tl = tm ? tLut({ clip: tm.map.clip, threshold: state.threshold, negative: state.negative }) : null;
    compose(new Uint32Array(image.data.buffer), { labels: data && data.labels, roiLut: lut, codes: tm && tm.codes, tLut: tl });
    ctx.putImageData(image, 0, 0);
    if (data) {
      const sel = state.selected;
      const i = sel ? data.layer.rois.findIndex((r) => r.key === sel) : -1;
      data.parcels.setOutline({ outlineHighlight: i >= 0 ? { label: i + 1, color: "#ffffff", width: 2.5 } : false });
    }
    const prev = this.current;
    const moved = prev !== h || state.moveTo;
    this.current = h;
    h.brain.resize();
    // zoomed <-> whole flat map: the crosshair stays where it was, when the new view shows it
    const kept = !state.moveTo && prev && prev !== h && prev.brain && prev.entry === h.entry
      && prev.view === "flat" && h.view === "flat" && this.setFlatPoint(h, this.flatPoint(prev));
    if (moved && !kept && state.selected && data) this.moveTo(h, data, state.selected);
    h.brain.refresh();
    this.report(h);
  }

  // Crosshair to an ROI: its volume point, or its pixel on the surface / flat picture.
  moveTo(h, data, key) {
    const roi = data.layer.rois.find((r) => r.key === key);
    if (!roi) return;
    const brain = h.brain;
    if (h.view === "volume") {
      const c = roi.centroid_mm;
      const a = brain.affine;
      if (!c) return;
      ["X", "Y", "Z"].forEach((axis, i) => {
        const v = Math.round((c[i] - a[i][3]) / a[i][i]);
        brain.numSlice[axis] = Math.min(Math.max(v, 0), brain.nbSlice[axis] - 1);
        brain.coordinatesSlice[axis] = a[i][i] * brain.numSlice[axis] + a[i][3];
      });
    } else {
      const c = h.view === "surface" ? roi.surface_center : roi.flat_center;
      if (!c) return;
      if (h.view === "flat") {
        this.setFlatPoint(h, sliceToPixel(c, h.whole.h));
        return;
      }
      brain.numSlice.X = 0;
      [brain.numSlice.Y, brain.numSlice.Z] = c;
      [brain.coordinatesSlice.Y, brain.coordinatesSlice.Z] = c;
    }
  }

  // What is under the crosshair: {roi, t}.
  probe(h) {
    const pos = h.brain.overlayPosition(0);
    const p = pos.y * h.size.w + pos.x;
    const { data, tm } = h.active || {};
    let roi = null;
    if (data) {
      const label = data.labels[p];
      roi = label >= 1 ? data.layer.rois[label - 1] : null;
    }
    const t = tm ? codeToT(tm.codes[p], tm.map.clip) : NaN;
    return { roi, t, mm: h.view === "volume" ? { ...h.brain.coordinatesSlice } : null };
  }

  report(h) {
    if (this.onReport) this.onReport(this.probe(h));
  }

  picked(h) {
    const probe = this.probe(h);
    this.onPick(probe);
  }
}
