const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
export function scrollThumbGeometry(scrollTop, scrollHeight, viewportHeight, contentTop, scopeTop, scopeHeight, thumbHeight = 24) {
  const maximum = Math.max(0, scrollHeight - viewportHeight);
  const start = Math.max(0, contentTop - scopeTop) + 4;
  const visibleHeight = Math.max(0, Math.min(viewportHeight, scopeHeight - (start - 4)));
  const travel = Math.max(0, visibleHeight - thumbHeight - 8);
  const ratio = maximum ? clamp(scrollTop / maximum, 0, 1) : 0;
  return {maximum, start, travel, ratio, top: start + travel * ratio};
}
export function draggedScrollTop(startScroll, distance, maximum, travel) {
  return travel > 0 ? clamp(startScroll + distance / travel * maximum, 0, maximum) : startScroll;
}
