// Colours of the ROIs and the value maps (pure functions: tested with node --test).

// "#rrggbb" -> [r, g, b]
export function hexToRgb(hex) {
  const v = parseInt(hex.replace("#", ""), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}

// [r, g, b, a] -> one little-endian RGBA word (the layout of an ImageData Uint32 view).
export function pack(r, g, b, a = 255) {
  return ((a << 24) | (b << 16) | (g << 8) | r) >>> 0;
}

export function unpack(word) {
  return [word & 255, (word >>> 8) & 255, (word >>> 16) & 255, word >>> 24];
}

// The stored byte of a value sprite -> t (NaN for 0, "no data"); see analysis/volume.py.
export function codeToT(code, clip) {
  return code === 0 ? NaN : ((code - 128) / 127) * clip;
}

function lerp(a, b, f) {
  return Math.round(a + (b - a) * f);
}

// Positive t: dark red -> red -> yellow; negative: dark blue -> blue -> cyan.
const HOT = [[150, 20, 10], [235, 60, 20], [255, 225, 60]];
const COLD = [[20, 40, 150], [40, 110, 235], [90, 235, 255]];

function ramp(stops, f) {
  const x = Math.min(Math.max(f, 0), 1) * (stops.length - 1);
  const i = Math.min(Math.floor(x), stops.length - 2);
  const g = x - i;
  return stops[i].map((c, k) => lerp(c, stops[i + 1][k], g));
}

// Colour of t for a threshold and colour limit: null below threshold (or negative t when
// `negative` is false).
export function tColor(t, { threshold, clip, negative }) {
  if (!Number.isFinite(t) || Math.abs(t) < threshold || (t < 0 && !negative)) return null;
  const f = clip > threshold ? (Math.abs(t) - threshold) / (clip - threshold) : 1;
  return ramp(t > 0 ? HOT : COLD, f);
}

// 256-entry lookup table: stored byte -> packed colour (0 = transparent).
export function tLut(opts) {
  const lut = new Uint32Array(256);
  for (let code = 1; code < 256; code++) {
    const c = tColor(codeToT(code, opts.clip), opts);
    lut[code] = c ? pack(c[0], c[1], c[2]) : 0;
  }
  return lut;
}

// CSS gradient of the colour bar from threshold to clip.
export function rampCss(negative) {
  const css = (s) => s.map((c) => `rgb(${c.join(",")})`).join(", ");
  return negative
    ? `linear-gradient(90deg, ${css([...COLD].reverse())}, #333 50%, ${css(HOT)})`
    : `linear-gradient(90deg, ${css(HOT)})`;
}

// Label lookup table: label (1..n) -> packed ROI colour; 0 and hidden ROIs transparent.
export function roiLut(rois, visible = () => true) {
  const lut = new Uint32Array(rois.length + 1);
  rois.forEach((roi, i) => {
    if (!visible(roi, i)) return;
    const [r, g, b] = hexToRgb(roi.color);
    lut[i + 1] = pack(r, g, b);
  });
  return lut;
}
