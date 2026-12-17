// Organización editorial frontend; conserva las categorías y los productos del catálogo.
import { uniqueProductPresentations } from './presentation-groups.ts';

/** @type {Array<{id:string, name:string, sections:Array<[string, string, RegExp]>}>} */
const definitions = [
  {id:'despensa', name:'Víveres y Despensa', sections:[
    ['arroz','Arroz y Pastas',/arroz|pasta(?:s)?\b(?!\s+(?:dental|dentales|de dientes))/],
    ['harinas','Harinas y Granos',/harin|granos|caraota|lenteja|garbanzo|frijol|mezcla.*(?:maiz|arepa|cachapa)/],
    ['aceites','Aceites y Salsas',/aceite|oleina|salsa|mayonesa|ketchup/],
    ['enlatados','Enlatados y Condimentos',/enlatad|conserva|atun|sardina|pepitona|condiment|cubito|\bsal\b/],
  ]},
  {id:'desayuno', name:'Desayunos y Panadería', sections:[
    ['panes','Panadería Artesanal',/panader|panes|\bpan\b/], ['cafe','Café y Azúcar',/cafe|azucar|papelon/],
    ['leche','Leche y Cereales',/leche|cereal|avena|toddy|achocolat/], ['galletas','Galletas y Untables',/galleta|mermelada|untable/],
  ]},
  {id:'carnes', name:'Carnes, Aves y Congelados', sections:[
    ['pollo','Pollo y Aves',/pollo|aves/], ['res','Carne de Res',/\bres\b|carne vacuna/],
    ['cerdo','Cerdo y Pescados',/cerdo|porcin|pescado/], ['congelados','Congelados Listos',/congelad|nugget|tequeno|papas para freir/],
  ]},
  {id:'lacteos', name:'Charcutería y Lácteos', sections:[
    ['quesos','Quesos',/queso/], ['embutidos','Jamón y Embutidos',/embutid|charcuter|jamon|salchicha|mortadela/],
    ['mantequilla','Mantequilla y Margarina',/mantequilla|margarin/], ['huevos','Huevos y Yogurt',/huevo|yogur/],
  ]},
  {id:'frutas-verduras', name:'Frutas y Verduras', sections:[
    ['verduras','Verduras y Aliños',/verdura|alino|aji|ajo|cilantro/], ['tuberculos','Plátanos y Tubérculos',/platano|tubercul|papa|yuca|ocumo|\bname\b/],
    ['frutas','Frutas Frescas',/fruta|cambur|lechosa|patilla/], ['hortalizas','Hortalizas',/hortaliza|tomate|cebolla|lechuga|pimenton/],
  ]},
  {id:'bebidas', name:'Bebidas y Licores', sections:[
    ['agua','Agua y Hielo',/\bagua\b|hielo/], ['refrescos','Refrescos y Maltas',/refresco|gaseosa|malta/],
    ['jugos','Jugos y Energéticas',/jugo|zumo|energetic|te frio|hidratante/], ['cervezas','Cervezas y Licores',/cerveza|licor|licores/],
  ]},
  {id:'snacks', name:'Chucherías y Snacks', sections:[
    ['salados','Papitas y Salados',/papita|salados|snack|chucheria|pasapalo|platanito|dorito/],
    ['chocolates','Chocolates y Dulces',/chocolate|bombon|dulces/], ['frutos-secos','Frutos Secos',/frutos secos|mani|almendra|nueces|semillas/],
    ['caramelos','Caramelos y Chicles',/caramelo|golosina|gomita|chicle/],
  ]},
  {id:'limpieza', name:'Limpieza y Mascotas', sections:[
    ['detergentes','Detergentes y Suavizantes',/detergente|suavizante|cuidado de la ropa|jabon en polvo|jabon liquido|jabon en panela/],
    ['limpieza','Lavaplatos y Cloro',/^(?!.*(?:corporal|personal|tocador|bano)).*(?:limpieza|limpiador|multiuso|lavaplatos|cloro|desinfectante|\bjabon(?:es)?\b)/],
    ['papel','Papel y Bolsas',/papel|servilleta|bolsa|escoba/], ['mascotas','Mascotas',/mascota|perros?|gatos?/],
  ]},
  {id:'cuidado-personal', name:'Cuidado Personal y Bebé', sections:[
    ['aseo','Jabones y Champú',/aseo|cuidado personal|champu|shampoo|acondicionador|jabon corporal|jabon de bano|jabon de tocador/],
    ['cuidado-bucal','Cuidado Bucal',/bucal|dental|dentifrico|cepillo de dientes/],
    ['cremas','Desodorantes y Cremas',/desodorante|crema corporal|crema facial|cremas|locion|afeitadora/],
    ['panales','Pañales y Bebé',/panal|toallita|bebe/],
  ]},
  {id:'combos', name:'Combos y Ofertas', sections:[
    ['combos-familiares','Combos Familiares',/combo.*familiar/], ['emprendedores','Combos Emprendedor',/emprendedor/],
    ['ofertas','Ofertas del Día',/oferta|promocion/], ['bultos','Bultos al Mayor',/bulto|mayorista|fardo|al mayor/],
  ]},
];
const normalize = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** @param {import('./types').StorefrontCatalog} catalog */
export function shoppingAisles(catalog) {
  const entries = definitions.flatMap(aisle => aisle.sections.map(([id, name, match]) => ({slug:`${aisle.id}-${id}`, name, match})));
  const bySlug = new Map(catalog.categories.map(category => [category.slug, category]));
  const resolve = category => {
    const visited = new Set();
    while (category && !visited.has(category.slug)) {
      visited.add(category.slug);
      const text = normalize(category.name);
      const entry = entries.find(item => normalize(item.name) === text) ?? entries.find(item => item.match.test(text));
      if (entry) return entry.slug;
      category = bySlug.get(category.parent_slug);
    }
    return undefined;
  };
  const assignments = new Map(catalog.categories.map(category => [category.slug, resolve(category)]));
  const seen = new Set();
  const products = catalog.products.filter(product => {
    if (seen.has(product.id)) return false;
    seen.add(product.id); return true;
  });
  return definitions.map(aisle => {
    const sections = aisle.sections.map(([id, name]) => {
      const slug = `${aisle.id}-${id}`;
      const categories = catalog.categories.filter(category => assignments.get(category.slug) === slug);
      return {slug, name, image_url:categories.find(category => category.image_url)?.image_url,
        sourceCategorySlugs:categories.map(category => category.slug),
        products:uniqueProductPresentations(products.filter(product => assignments.get(product.category_ref) === slug))};
    });
    return {id:aisle.id, name:aisle.name, sections, products:uniqueProductPresentations(sections.flatMap(section => section.products))};
  });
}
