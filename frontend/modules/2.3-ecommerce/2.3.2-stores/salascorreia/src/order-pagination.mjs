export const ORDERS_PAGE_SIZE = 5;
/** Filter first, clamp stale URL pages, then group only the visible orders. */
export function orderPage(items, requested) {
  const totalPages = Math.max(1, Math.ceil(items.length / ORDERS_PAGE_SIZE));
  const parsed = Number(requested);
  const page = Math.max(1, Math.min(totalPages, Number.isSafeInteger(parsed) ? parsed : 1));
  return { page, items: items.slice((page - 1) * ORDERS_PAGE_SIZE, page * ORDERS_PAGE_SIZE) };
}
