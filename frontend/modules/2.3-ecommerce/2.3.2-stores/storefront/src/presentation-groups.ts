import type { Product, ProductVariant } from './types';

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

export type GroupCombination = {
  id: string;
  product: Product;
  variant?: ProductVariant;
  value: string;
  secondaryValue?: string;
};

export function groupCombinations(products: Product[]): GroupCombination[] {
  return products.flatMap(product => {
    const configuration = productPresentation(product)?.combination;
    if (!configuration) return [];
    const catalog = product.attributes?._catalog;
    const variants = catalog?.variants ?? [];
    return configuration.options.flatMap(option => {
      const variant = option.variant_key
        ? variants.find(item => item.key === option.variant_key && item.active !== false)
        : undefined;
      if (option.variant_key ? !variant?.image_url : (variants.length > 0 && !catalog?.original_presentation)) return [];
      if (!option.variant_key && !product.image_url) return [];
      return [{
        id: product.id + ':' + (variant?.key ?? ''),
        product, variant,
        value: option.value,
        secondaryValue: option.secondary_value,
      }];
    });
  });
}

export function selectGroupValue(options: GroupCombination[], value: string, secondary?: string) {
  const matching = options.filter(option => option.value === value);
  return matching.find(option => option.secondaryValue === secondary) ?? matching[0];
}
