// The flat map's zoom window (pure: tested with node). A window is {x, y, w, h} in pixels of the
// whole flat picture (x, y: top-left). Points are [column, row] of a picture, row down;
// brainsprite slices of a one-slice picture are [y, z] = [column, height - 1 - row].

export function fullWindow(width, height) {
  return { x: 0, y: 0, w: width, h: height };
}

export function sliceToPixel([y, z], height) {
  return [y, height - 1 - z];
}

export function pixelToSlice([col, row], height) {
  return [col, height - 1 - row];
}

// A point of the whole picture -> the same point in the window, or null outside it.
export function intoWindow([col, row], win) {
  const c = col - win.x;
  const r = row - win.y;
  return c >= 0 && r >= 0 && c < win.w && r < win.h ? [c, r] : null;
}

export function fromWindow([col, row], win) {
  return [col + win.x, row + win.y];
}
