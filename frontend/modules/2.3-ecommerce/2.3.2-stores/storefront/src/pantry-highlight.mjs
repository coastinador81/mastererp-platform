import { resolveCartVariant, saleAvailability, cartLinePrice } from './types.ts';

/** Public configuration proposal. Never stores price, stock, or product snapshots. */
export function resolvePantryHighlight(catalog, products, now = Date.now()) {
  const config = catalog.store.configuration?.aisleHighlights?.despensa;
  const validDate = value => value === undefined || Number.isFinite(Date.parse(value));
  if (config && (config.active !== true || !validDate(config.startsAt) || !validDate(config.endsAt) ||
    (config.startsAt && Date.parse(config.startsAt) > now) || (config.endsAt && Date.parse(config.endsAt) < now))) return null;
  const eligible = product => {
    const variant = resolveCartVariant(product);
    const variants=product.attributes?._catalog?.variants;
    if(variants?.length && !product.attributes?._catalog?.original_presentation && !variant)return false;
    const price = cartLinePrice({product, variant});
    return saleAvailability(product, variant) > 0 && Number.isFinite(price) && price >= 0;
  };
  // Until an Admin selection is published, use the first sellable product in this aisle.
  const product = config?.productId ? products.find(item => item.id === config.productId) : products.find(eligible);
  return product && eligible(product) ? product : null;
}
