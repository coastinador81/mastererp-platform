// Agrupación editorial provisional de la vista local; no modifica el catálogo.
import { productsInCategory } from './catalog-groups.ts';
import { uniqueProductPresentations } from './presentation-groups.ts';
const definitions = [
  { id: 'despensa', name: 'Despensa', match: /harin|mezcla|arroz|pasta|aceite|margarin|oleina|ketchup|mayonesa|vinagre|at[uú]n|sardina|pepitona/i },
  { id: 'desayuno', name: 'Desayuno', match: /az[uú]car|leche|caf[eé]|yogurt|avena|achocolat|crema de arroz/i },
  { id: 'limpieza', name: 'Limpieza', match: /jab[oó]n|detergente|suavizante|lavaplatos|limpiador|multiuso|cuidado de la ropa/i },
];
/** @param {import('./types').StorefrontCatalog} catalog */
export function shoppingAisles(catalog) {
  const assigned = new Set();
  return definitions.map(definition => {
    const categories = catalog.categories.filter(category => {
      if (assigned.has(category.slug) || !definition.match.test(category.name)) return false;
      assigned.add(category.slug);
      return true;
    });
    const sections = categories.map(category => ({...category,
      products: uniqueProductPresentations(productsInCategory(catalog, category.slug))})).filter(section => section.products.length);
    const seen = new Set();
    const products = sections.flatMap(section => section.products).filter(product => {
      if (seen.has(product.id)) return false;
      seen.add(product.id); return true;
    });
    return { id: definition.id, name: definition.name, sections, products };
  });
}
