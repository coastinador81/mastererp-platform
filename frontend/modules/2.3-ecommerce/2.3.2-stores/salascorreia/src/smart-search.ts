import type { Category, DiscoveryConfiguration, DiscoveryProfile, Product } from './types';

const normalize = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es').trim();

export const SEARCH_STOP_WORDS = new Set([
  'busca', 'buscar', 'encuentra', 'muestra', 'dame', 'ver', 'listar', 'mostrar',
  'producto', 'productos', 'categoria', 'categorias', 'catalogo', 'tienda', 'item', 'items',
  'de', 'del', 'la', 'el', 'los', 'las', 'en', 'un', 'una', 'unos', 'unas', 'al', 'lo',
  'quiero', 'necesito', 'hay', 'tienes', 'tienen', 'para', 'con', 'por', 'me', 'te', 'y', 'o',
]);

/** Quita órdenes del chat (“busca productos de…”) y deja el término útil del catálogo. */
export function prepareAssistantCatalogQuery(query: string) {
  const normalized = normalize(query);
  const stripped = normalized
    .replace(/^(busca(r)?|encuentra|muestra|dame|ver|listar)\s+(productos?\s+)?(de(l| la| los| las)?\s+)*/u, '')
    .trim();
  return stripped || normalized;
}

/** Solo bloquea catálogo cuando el usuario pide receta/plato de forma explícita. */
const EXPLICIT_RECIPE_INTENT = /receta|dame una receta|ideas? de receta|quiero (una )?receta|cocinar|cocina\b|ingredientes para|mercado para|pasos para|como preparar|como hacer|armame (un )?(plato|mercado|receta)|arma(me)? (el )?mercado|menu del dia|menu de hoy/i;

export function isRecipeIntent(query: string) {
  return isExplicitRecipeIntent(query);
}

export function isExplicitRecipeIntent(query: string) {
  return EXPLICIT_RECIPE_INTENT.test(normalize(query));
}

/** Preguntas sobre ofertas / promos de la tienda, no búsqueda de producto por nombre. */
export function isPromotionsIntent(query: string) {
  const q = normalize(query);
  return /promocion|promociones|oferta|ofertas|descuento|descuentos|rebaja|rebajas|en oferta|precios? rebajados?|tienen? promo|tienes promo|hay promo|alguna promo/.test(q);
}

/** Saludos, pagos, entrega u otras dudas de la app — no tratarlas como texto de catálogo. */
export function isGeneralStoreHelpIntent(query: string) {
  if (isPromotionsIntent(query)) return true;
  const q = normalize(query);
  if (/^(hola|buenas|buenos dias|buenas tardes|hey|gracias|que puedes|en que me ayudas|que haces|ayuda)\b/.test(q)) return true;
  if (/como (compro|funciona|pago|pagar)|metodos? de pago|formas? de pago|aceptan |delivery|entrega|envio|horario|donde compr/.test(q)) return true;
  return false;
}

export function catalogOfferProducts(products: Product[]) {
  return products.filter(product =>
    product.offer_price != null && Number(product.offer_price) < Number(product.price));
}

const CONVERSATIONAL_TOKENS = new Set([
  'puedes', 'podrias', 'pueden', 'hazlo', 'hacerlo', 'seria', 'serian', 'gustaria', 'personas', 'persona',
  'porciones', 'porcion', 'invitados', 'comensales', 'somos', 'seremos', 'ajusta', 'ajustalo', 'duplica', 'mitad',
  'gracias', 'hola', 'buenas', 'perfecto', 'listo', 'vale', 'claro', 'bueno',
]);

/** Ajustes de receta/compra en conversación (“para 8 personas”), no búsqueda en catálogo. */
export function isConversationalFollowUpIntent(query: string) {
  const q = normalize(query);
  if (/\b\d+\s*personas?\b/.test(q)) return true;
  if (/\bporciones?\b/.test(q)) return true;
  if (/\bsomos\s+\d+\b/.test(q)) return true;
  if (/\bpara\s+\d+\b/.test(q) && /\b(personas|gente|comensales|invitados|porciones)\b/.test(q)) return true;
  if (/\bpuedes\s+(hacerlo|hacer|prepararlo|ajustarlo|armarlo)\b/.test(q)) return true;
  if (/^(si|sí|ok|dale|perfecto|listo|claro|bueno|esa|ese|eso|lo mismo)\b/.test(q)) return true;
  return false;
}

/** Solo consultas claras de producto/precio; el resto va al asistente conversacional. */
export function isExplicitProductSearchIntent(query: string) {
  if (isExplicitRecipeIntent(query) || isGeneralStoreHelpIntent(query) || isConversationalFollowUpIntent(query)) {
    return false;
  }
  const q = normalize(query);
  if (/busca|buscar|producto|catalogo|precio|cuanto cuesta|cuesta la|cuesta el|stock|marca |venden|necesito|comprar|muestrame|mostrar/.test(q)) return true;
  if (/^(hay|tienen|tienes)\s+\w/.test(q) && !isPromotionsIntent(query)) return true;
  const prepared = prepareAssistantCatalogQuery(query);
  const tokens = prepared.split(/\s+/).filter(word => word.length > 1 && !SEARCH_STOP_WORDS.has(word));
  const productTokens = tokens.filter(token => !CONVERSATIONAL_TOKENS.has(token));
  return productTokens.length > 0 && productTokens.length <= 6;
}

export function isProductCatalogIntent(query: string) {
  return isExplicitProductSearchIntent(query);
}

function significantTokens(query: string) {
  const prepared = prepareAssistantCatalogQuery(query);
  return (prepared.match(/[a-z]+\d*/g) ?? []).filter(token => !SEARCH_STOP_WORDS.has(token) && token.length > 2);
}

function passesProductAnchors(product: Product, categories: Category[], query: string) {
  const tokens = significantTokens(query);
  if (!tokens.length) return true;
  const name = normalize(product.name);
  const category = normalize(categories.find(item => item.slug === product.category_ref)?.name || '');
  const slug = normalize(product.category_ref?.replace(/-/g, ' ') || '');
  const haystack = `${name} ${category} ${slug}`;

  const asksHarina = tokens.some(token => token.startsWith('harin'));
  if (asksHarina) {
    if (/aceite|mazeite|grasas?\b/.test(name) && !/harina/.test(name)) return false;
    if (!/harina|mezcla.*maiz|maiz.*mezcla/.test(haystack)) return false;
  }

  const asksAceite = tokens.includes('aceite') && !asksHarina;
  if (asksAceite) {
    if (!/aceite|mazeite|oliva|girasol|canola|gras/.test(haystack)) return false;
    if (/salsa/.test(name) && !/aceite/.test(name)) return false;
  }

  if (tokens.includes('maiz') && asksHarina) {
    if (/aceite|mazeite/.test(name) && !/harina|mezcla/.test(name)) return false;
  }

  const asksTrigo = tokens.includes('trigo');
  if (asksTrigo) {
    if (!/trigo|wheat/.test(haystack)) return false;
    if (/maiz/.test(haystack) && !/trigo/.test(haystack)) return false;
  }
  if (asksHarina && asksTrigo) {
    if (!/harina/.test(name) || !/trigo|wheat|integral/.test(haystack)) return false;
  }

  return true;
}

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
  const normalized = normalize(prepareAssistantCatalogQuery(query));
  const words = (normalized.match(/\d+(?:[.,]\d+)?\s*(?:kg|ml|g|l)\b|\d+(?:[.,]\d+)?|[a-z]+\d*/g) ?? [])
    .filter(word => !SEARCH_STOP_WORDS.has(word));
  const configured = Object.fromEntries(Object.entries(discovery?.searchAliases || {}).map(([intent, terms]) => [normalize(intent), terms.map(normalize)]));
  const intents = { ...profileIntents[discovery?.profile || 'GENERAL'], ...configured };
  const related = Object.entries(intents).flatMap(([intent, terms]) =>
    normalized.includes(intent) ? terms : [],
  );
  return { words, related };
};

export function matchesSmartSearch(product: Product, query: string, categories: Category[] = [], discovery?: DiscoveryConfiguration, presentation?: { key: string; sku?: string; values?: Record<string, string> }, parentName?: string) {
  if (!passesProductAnchors(product, categories, query)) return false;
  const { words, related } = queryTerms(query, discovery);
  if (!words.length) return true;
  const category = categories.find(item => item.slug === product.category_ref);
  const brand = product.brand_ref;
  const fields = normalize([product.name, parentName, brand, brand?.replace(/[.\s-]+/g, ''), category?.name, category?.slug, presentation?.key, presentation?.sku, ...Object.values(presentation?.values ?? {}), presentation ? undefined : product.description].filter(Boolean).join(' '));
  const tokens = fields.match(/\d+(?:[.,]\d+)?\s*(?:kg|ml|g|l)\b|\d+(?:[.,]\d+)?|[a-z]+\d*/g) ?? [];
  const direct = words.every(word => {
    if (/\d/.test(word)) return tokens.some(token => token.replace(',', '.').replace(/\s+/g, '') === word.replace(',', '.').replace(/\s+/g, ''));
    const color = (value: string) => value.replace(/^(blanc|amarill|roj|negr)[oa]s?$/, '$1');
    return tokens.some(token => token.startsWith(word) || color(token) === color(word) || (word.endsWith('s') && token === word.slice(0, -1)));
  });
  const asksAceite = words.includes('aceite');
  if (asksAceite && words.length <= 2) {
    return fields.includes('aceite') || fields.includes('mazeite') || fields.includes('oliva');
  }
  return direct || (words.length === 1 && related.some(term => fields.includes(term)));
}

export function searchCatalogProducts(
  products: Product[],
  categories: Category[] = [],
  rawQuery: string,
  discovery?: DiscoveryConfiguration,
  limit = 8,
) {
  const prepared = prepareAssistantCatalogQuery(rawQuery);
  const normPrepared = normalize(prepared);
  if (!normPrepared) return [];

  const categoryMatches = categories.filter(category => {
    const name = normalize(category.name);
    const slugText = normalize(category.slug.replace(/-/g, ' '));
    if (normPrepared === name || normPrepared === slugText) return true;
    if (name.includes(normPrepared) || normPrepared.includes(name)) return true;
    const tokens = normPrepared.split(/\s+/).filter(token => token.length > 2 && !SEARCH_STOP_WORDS.has(token));
    return tokens.length > 0 && tokens.every(token => name.includes(token) || slugText.includes(token));
  });
  const categorySlugs = new Set(categoryMatches.map(category => category.slug));

  const scored = products.map(product => {
    if (!passesProductAnchors(product, categories, rawQuery)) return { product, score: 0 };
    let score = 0;
    if (product.category_ref && categorySlugs.has(product.category_ref)) score += 25;
    if (matchesSmartSearch(product, prepared, categories, discovery)) score += 12;
    const tokens = normPrepared.match(/[a-z]+\d*/g) ?? [];
    const haystack = normalize([
      product.name,
      product.brand_ref,
      product.description,
      categories.find(item => item.slug === product.category_ref)?.name,
    ].filter(Boolean).join(' '));
    score += tokens.filter(token => !SEARCH_STOP_WORDS.has(token) && haystack.includes(token)).length * 4;
    return { product, score };
  }).filter(entry => entry.score > 0);

  scored.sort((left, right) => right.score - left.score);
  const ranked = scored.map(entry => entry.product);
  if (categorySlugs.size && ranked.length < limit) {
    const seen = new Set(ranked.map(product => product.id));
    for (const product of products) {
      if (!product.category_ref || !categorySlugs.has(product.category_ref) || seen.has(product.id)) continue;
      if (!passesProductAnchors(product, categories, rawQuery)) continue;
      ranked.push(product);
      seen.add(product.id);
      if (ranked.length >= limit) break;
    }
  }
  return ranked.slice(0, limit);
}