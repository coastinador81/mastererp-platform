import { productPresentation } from './presentation-groups';
import { cartLinePrice, saleAvailability, type Product, type ProductVariant } from './types';

export function activePresentations(product: Product) {
  return (product.attributes?._catalog?.variants ?? []).filter(variant => variant.active !== false);
}

export function hasBasePresentation(product: Product) {
  const catalog = product.attributes?._catalog;
  return Boolean(!catalog?.variants?.length || catalog.original_presentation);
}

export function presentationName(product: Product, variant?: ProductVariant) {
  return variant?.label || (variant && Object.values(variant.values || {}).join(' / '))
    || productPresentation(product)?.label || product.name;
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
