// Panel geometry of brainsprite (pure: tested with node).

// Panel size, in overlay pixels, of a brainsprite panel type for an overlay of nb_slice `n`.
export function panelSize(type, n) {
  if (type === "X") return { w: n.Y, h: n.Z };
  if (type === "Y") return { w: n.X, h: n.Z };
  return { w: n.X, h: n.Y };
}
