import type { Category, Product } from './types';

const normalize = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es').trim();

const intents: Record<string, string[]> = {
  antojos: ['snack', 'snacks', 'galleta', 'galletas', 'chocolate', 'chocolates', 'dulce', 'dulces', 'caramelo', 'golosina', 'pasapalo', 'cotufa', 'palomita', 'papa', 'papas', 'papita', 'chips', 'helado', 'postre'],
  desayuno: ['cafe', 'leche', 'cereal', 'avena', 'pan', 'huevo', 'huevos', 'mantequilla', 'mermelada', 'queso', 'yogur', 'yogurt'],
  bebidas: ['bebida', 'bebidas', 'refresco', 'jugo', 'agua', 'soda', 'cerveza', 'vino', 'te', 'cafe'],
  frescos: ['fruta', 'frutas', 'verdura', 'verduras', 'hortaliza', 'vegetal', 'carne', 'pollo', 'pescado', 'huevo', 'huevos'],
  hogar: ['limpieza', 'detergente', 'jabon', 'desinfectante', 'papel', 'bolsa', 'esponja'],
  mascotas: ['mascota', 'mascotas', 'perro', 'gato', 'alimento', 'arena'],
  pasta: ['pasta', 'espagueti', 'salsa', 'tomate', 'queso', 'crema'],
  almuerzo: ['arroz', 'pasta', 'carne', 'pollo', 'pescado', 'ensalada', 'salsa'],
  cena: ['pasta', 'pan', 'queso', 'jamon', 'carne', 'pollo', 'ensalada'],
  pelicula: ['snack', 'galleta', 'chocolate', 'cotufa', 'palomita', 'refresco', 'bebida', 'papita', 'chips'],
};

const queryTerms = (query: string) => {
  const normalized = normalize(query);
  const words = normalized.split(/\s+/).filter(word => word.length > 1);
  const related = Object.entries(intents).flatMap(([intent, terms]) =>
    normalized.includes(intent) || words.includes(intent) ? terms : [],
  );
  return [...new Set([...words, ...related])];
};

export function matchesSmartSearch(product: Product, query: string, categories: Category[] = []) {
  const terms = queryTerms(query);
  if (!terms.length) return true;
  const category = categories.find(item => item.slug === product.category_ref);
  const haystack = normalize([product.name, product.description, product.brand_ref, category?.name, category?.slug].filter(Boolean).join(' '));
  return terms.some(term => haystack.includes(term));
}
