import { productPresentation } from './presentation-groups';
import { cartLinePrice, saleAvailability, type Product, type ProductVariant } from './types';

export function activePresentations(product: Product) {
  return (product.attributes?._catalog?.variants ?? []).filter(variant => variant.active !== false);
}

export function hasBasePresentation(product: Product) {
  const catalog = product.attributes?._catalog;
  return Boolean(!catalog?.variants?.length || catalog.original_presentation);
}

export function presentationLabel(product: Product, variant?: ProductVariant) {
  const unit = variant ?? product.attributes?._catalog?.original_presentation;
  if (unit?.sale_unit === 'UNIT' && unit.net_content?.trim()) return unit.net_content.trim();
  const label = variant?.label || (variant && Object.values(variant.values || {}).join(' / '))
    || productPresentation(product)?.label;
  return unit?.sale_unit === 'UNIT' ? label?.replace(/\s+[x×]\s*\d+\s*$/i, '') : label;
}

export function presentationName(product: Product, variant?: ProductVariant) {
  return presentationLabel(product, variant) || product.name;
}

export function catalogPresentations(products: Product[]) {
  return products.flatMap(product => {
    const variants = activePresentations(product);
    const entries = variants.map(variant => ({
      product, variant,
      details: {
        ...product,
        name: presentationName(product, variant),
        price: cartLinePrice({product, variant}),
        offer_price: undefined,
        available: saleAvailability(product, variant),
      },
    }));
    return hasBasePresentation(product)
      ? [{product, variant: undefined, details: {...product, name: presentationName(product)}}, ...entries]
      : entries;
  });
}
