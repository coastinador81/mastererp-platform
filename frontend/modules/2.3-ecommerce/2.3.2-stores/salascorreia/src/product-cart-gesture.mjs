/** A short deliberate upward flick after the existing long press. */
export function isUpwardCartGesture(start, end) {
  const dx = end.x - start.x;
  const up = start.y - end.y;
  return Number.isFinite(dx) && Number.isFinite(up) && up >= 28 && up >= Math.abs(dx) * .8;
}
