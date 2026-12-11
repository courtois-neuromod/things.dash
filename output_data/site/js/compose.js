// Decode the pictures of a view and compose the overlay (pure functions: tested with node).

// RGBA bytes of a label sprite -> labels (R + 256 G + 65536 B; brainsprite's save_label_sprite).
export function decodeLabels(rgba) {
  const n = rgba.length / 4;
  const out = new Uint16Array(n);
  for (let p = 0; p < n; p++) out[p] = rgba[4 * p] | (rgba[4 * p + 1] << 8) | (rgba[4 * p + 2] << 16);
  return out;
}

// RGBA bytes of a greyscale value sprite -> the stored bytes.
export function decodeCodes(rgba) {
  const n = rgba.length / 4;
  const out = new Uint8Array(n);
  for (let p = 0; p < n; p++) out[p] = rgba[4 * p];
  return out;
}

// One overlay pixel per sprite pixel: the ROI colour where a (visible) ROI is, else the colour
// of the value map, else transparent. `labels` / `codes` may be null (no layer / no value map).
export function compose(out32, { labels = null, roiLut = null, codes = null, tLut = null }) {
  const n = out32.length;
  for (let p = 0; p < n; p++) {
    let c = 0;
    if (labels && roiLut) c = roiLut[labels[p]] || 0;
    if (c === 0 && codes && tLut) c = tLut[codes[p]];
    out32[p] = c;
  }
  return out32;
}

// RGBA bytes of a lookup picture -> voxel index + 1 per pixel (R + 256 G + 65536 B, 0 = none).
export function decodeIndex(rgba) {
  const n = rgba.length / 4;
  const out = new Uint32Array(n);
  for (let p = 0; p < n; p++) out[p] = rgba[4 * p] | (rgba[4 * p + 1] << 8) | (rgba[4 * p + 2] << 16);
  return out;
}

// The codes of one view: `vector` holds one code per brain-mask voxel, `lookup` the voxel
// index + 1 of each view pixel (0 = no voxel -> code 0, no data). See analysis/responses.py.
export function gather(vector, lookup, out = new Uint8Array(lookup.length)) {
  for (let p = 0; p < lookup.length; p++) {
    const i = lookup[p];
    out[p] = i ? vector[i - 1] : 0;
  }
  return out;
}
