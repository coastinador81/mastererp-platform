export function shouldRemoveCartLine(dx, dy, velocityX, width) {
  const horizontal = Math.abs(dx) > Math.abs(dy) * 1.4;
  return horizontal && (dx <= -Math.max(60, width * .25) || (dx < -32 && velocityX < -.65));
}
