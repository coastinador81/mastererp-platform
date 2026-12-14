/** A completed quote is usable only for the exact selection that produced it. */
export function isDeliveryQuoteCurrent(status, quotedFor, currentSelection, fee) {
  return status === 'ready' && Boolean(quotedFor) && quotedFor === currentSelection
    && typeof fee === 'number' && Number.isFinite(fee) && fee >= 0;
}
