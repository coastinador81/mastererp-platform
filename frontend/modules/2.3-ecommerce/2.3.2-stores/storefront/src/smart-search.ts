import type { Category, DiscoveryConfiguration, DiscoveryProfile, Product } from './types';

const normalize = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es').trim();

const groceryIntents: Record<string, string[]> = {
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

const profileIntents: Record<DiscoveryProfile, Record<string, string[]>> = {
  GENERAL: {},
  GROCERY: groceryIntents,
  AUTOMOTIVE: {
    aceite: ['aceite', 'lubricante', 'motor', 'filtro'],
    frenos: ['freno', 'pastilla', 'disco', 'liga'],
    bateria: ['bateria', 'acumulador', 'arranque'],
    cauchos: ['caucho', 'neumatico', 'rin'],
    mantenimiento: ['aceite', 'lubricante', 'filtro', 'refrigerante', 'bujia', 'limpiador'],
  },
  PHARMACY: {
    cuidado: ['higiene', 'cuidado', 'piel', 'cabello', 'protector'],
    primerosauxilios: ['curita', 'venda', 'gasa', 'alcohol', 'antiseptico'],
    bebe: ['pañal', 'toalla', 'bebe', 'formula'],
  },
  HARDWARE: {
    herramientas: ['herramienta', 'martillo', 'destornillador', 'llave', 'taladro'],
    pintura: ['pintura', 'brocha', 'rodillo', 'esmalte'],
    plomeria: ['tubo', 'conexion', 'grifo', 'llave', 'sellador'],
    electricidad: ['cable', 'bombillo', 'interruptor', 'toma', 'extension'],
  },
  FASHION: {
    ropa: ['camisa', 'pantalon', 'vestido', 'falda', 'chaqueta'],
    calzado: ['zapato', 'zapatilla', 'sandalia', 'bota'],
    accesorios: ['cartera', 'cinturon', 'gorra', 'lentes', 'joya'],
  },
  CUSTOM: {},
};

const queryTerms = (query: string, discovery?: DiscoveryConfiguration) => {
  const normalized = normalize(query);
  const words = normalized.split(/\s+/).filter(word => word.length > 1);
  const configured = Object.fromEntries(Object.entries(discovery?.searchAliases || {}).map(([intent, terms]) => [normalize(intent), terms.map(normalize)]));
  const intents = { ...profileIntents[discovery?.profile || 'GENERAL'], ...configured };
  const related = Object.entries(intents).flatMap(([intent, terms]) =>
    normalized.includes(intent) || words.includes(intent) ? terms : [],
  );
  return [...new Set([...words, ...related])];
};

export function matchesSmartSearch(product: Product, query: string, categories: Category[] = [], discovery?: DiscoveryConfiguration) {
  const terms = queryTerms(query, discovery);
  if (!terms.length) return true;
  const category = categories.find(item => item.slug === product.category_ref);
  const haystack = normalize([product.name, product.description, product.brand_ref, category?.name, category?.slug].filter(Boolean).join(' '));
  return terms.some(term => haystack.includes(term));
}
