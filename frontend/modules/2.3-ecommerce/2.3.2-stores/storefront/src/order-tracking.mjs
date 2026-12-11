/** Presentation only: never writes or invents backend order transitions. */
export function orderTracking(status, pickup) {
  const normalized = status === 'PREPARED' ? 'READY' : status;
  const stages = ['PENDING', 'CONFIRMED', 'PREPARING', 'READY', ...(!pickup ? ['OUT_FOR_DELIVERY'] : []), 'DELIVERED'];
  const index = stages.indexOf(normalized);
  const semantic = normalized === 'CANCELLED' ? 'cancelled' : normalized === 'PREPARING' ? 'preparing'
    : ['READY', 'DELIVERED'].includes(normalized) ? 'positive' : index >= 0 ? 'normal' : 'unknown';
  return { status: normalized, stages, index, semantic, progress: index >= 0 ? (index + 1) / stages.length : null };
}
