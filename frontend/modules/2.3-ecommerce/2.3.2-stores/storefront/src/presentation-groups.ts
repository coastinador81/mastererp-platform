import type { Product } from './types';

export function productPresentation(product: Product) {
  return product.attributes?._catalog?.presentation_group;
}

export function uniqueProductPresentations(products: Product[]) {
  const seen = new Set<string>();
  return products.filter(product => {
    const group = productPresentation(product);
    if (!group) return true;
    if (seen.has(group.key)) return false;
    seen.add(group.key);
    return true;
  });
}

export function presentationOptions(products: Product[], product: Product) {
  const group = productPresentation(product);
  return group ? products.filter(item => productPresentation(item)?.key === group.key) : [];
}

export function checkoutPresentationVariant(product: Product) {
  const variants = product.attributes?._catalog?.variants ?? [];
  return variants.length === 1 && variants[0].active !== false ? variants[0] : undefined;
}
