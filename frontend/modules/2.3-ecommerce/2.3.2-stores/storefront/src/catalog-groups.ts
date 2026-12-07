import type { Category, Product, StorefrontCatalog } from './types';

export function categorySlugs(categories: Category[], rootSlug: string): Set<string> {
  const slugs = new Set([rootSlug]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const category of categories) {
      if (category.parent_slug && slugs.has(category.parent_slug) && !slugs.has(category.slug)) {
        slugs.add(category.slug);
        changed = true;
      }
    }
  }
  return slugs;
}

export function productsInCategory(catalog: StorefrontCatalog | null | undefined, rootSlug: string): Product[] {
  if (!catalog) return [];
  const slugs = categorySlugs(catalog.categories, rootSlug);
  return catalog.products.filter(product => product.category_ref && slugs.has(product.category_ref));
}

export function populatedRootCategories(catalog: StorefrontCatalog | null | undefined): Category[] {
  if (!catalog) return [];
  return catalog.categories.filter(category =>
    !category.parent_slug && productsInCategory(catalog, category.slug).length > 0,
  );
}
