import { cartLinePrice, saleAvailability, type Product, type ProductVariant } from './types';

export function isStandalonePresentation(variant: ProductVariant) {
  return variant.active !== false && /\bPET\s*[·-]?\s*(?:1(?:[.,]5)?|2)\s*L\s*[×X]\s*6(?:\s+UN)?$/i.test(variant.label?.trim() ?? '');
}

export function catalogPresentations(products: Product[]) {
  return products.flatMap(product => {
    const variants = (product.attributes?._catalog?.variants ?? []).filter(isStandalonePresentation);
    const entries = variants.map(variant => ({
      product, variant,
      details: {
        ...product,
        name: variant.label || product.name,
        price: cartLinePrice({product, variant}),
        offer_price: undefined,
        available: saleAvailability(product, variant),
      },
    }));
    return [{product, variant: undefined, details: product}, ...entries];
  });
}
