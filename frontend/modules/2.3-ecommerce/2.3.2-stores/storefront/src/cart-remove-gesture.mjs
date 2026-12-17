export function shouldRemoveCartLine(dx, dy, velocityX, width) {
  const horizontal = Math.abs(dx) > Math.abs(dy) * 1.4;
  return horizontal && (dx <= -Math.max(60, width * .25) || (dx < -32 && velocityX < -.65));
}


/** One unit per deliberate vertical swipe; diagonals and small moves do nothing. */
export function cartQuantitySwipe(dx, dy) {
  if (Math.abs(dy) < 40 || Math.abs(dy) <= Math.abs(dx) * 1.4) return 0;
  return dy < 0 ? 1 : -1;
}
