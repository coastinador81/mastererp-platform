// Organización editorial del Storefront. No modifica categorías ni productos del catálogo.
import { productsInCategory } from './catalog-groups.ts';
import { uniqueProductPresentations } from './presentation-groups.ts';

/** @type {Array<{id:string, name:string, sections:Array<[string, string, RegExp]>}>} */
const definitions = [
  { id: 'despensa', name: 'Víveres y Despensa', sections: [
    ['arroz', 'Arroz', /arroz/], ['harinas', 'Harinas', /harin|mezcla|pasta(?! dental)/],
    ['aceites', 'Aceites', /aceite|oleina/], ['enlatados', 'Enlatados', /enlatad|conserva|atun|sardina|pepitona/],
  ] },
  { id: 'desayuno', name: 'Desayunos y Panadería', sections: [
    ['panes', 'Panes', /panader|panes|\bpan\b/], ['cafe', 'Café', /cafe/],
    ['leche', 'Leche', /leche/], ['galletas', 'Galletas', /galleta/],
  ] },
  { id: 'carnes', name: 'Carnes, Aves y Congelados', sections: [
    ['pollo', 'Pollo', /pollo|aves/], ['res', 'Res', /\bres\b|carne vacuna|carne de res/],
    ['cerdo', 'Cerdo', /cerdo|porcin/], ['congelados', 'Congelados', /congelad/],
  ] },
  { id: 'lacteos', name: 'Charcutería y Lácteos', sections: [
    ['quesos', 'Quesos', /queso/], ['embutidos', 'Embutidos', /embutid|charcuter|jamon|salchicha|mortadela/],
    ['mantequilla', 'Mantequilla', /mantequilla|margarin/], ['huevos', 'Huevos', /huevo/],
  ] },
  { id: 'frutas-verduras', name: 'Frutas y Verduras', sections: [
    ['verduras', 'Verduras', /verdura/], ['tuberculos', 'Tubérculos', /tubercul|papa|yuca|ocumo|name/],
    ['frutas', 'Frutas', /fruta/], ['hortalizas', 'Hortalizas', /hortaliza|tomate|cebolla|lechuga|pimenton/],
  ] },
  { id: 'bebidas', name: 'Bebidas y Licores', sections: [
    ['agua', 'Agua', /\bagua\b/], ['refrescos', 'Refrescos', /refresco|gaseosa/],
    ['jugos', 'Jugos', /jugo|zumo/], ['cervezas', 'Cervezas', /cerveza/],
  ] },
  { id: 'snacks', name: 'Chucherías y Snacks', sections: [
    ['salados', 'Salados', /salados|snack|chucheria|pasapalo/], ['chocolates', 'Chocolates', /chocolate/],
    ['frutos-secos', 'Frutos secos', /frutos secos|mani|almendra|nueces/], ['caramelos', 'Caramelos', /caramelo|golosina/],
  ] },
  { id: 'limpieza', name: 'Limpieza y Mascotas', sections: [
    ['detergentes', 'Detergentes', /detergente|suavizante|cuidado de la ropa/],
    ['limpieza', 'Limpieza', /^(?!.*(?:corporal|personal|tocador)).*(?:limpieza|limpiador|multiuso|lavaplatos|\bjabon(?:es)?\b)/],
    ['papel', 'Papel', /papel|servilleta/], ['mascotas', 'Mascotas', /mascota|perros?|gatos?/],
  ] },
  { id: 'cuidado-personal', name: 'Cuidado Personal y Bebé', sections: [
    ['aseo', 'Aseo', /aseo|cuidado personal|champu|shampoo|desodorante|jabon corporal/],
    ['cuidado-bucal', 'Cuidado bucal', /bucal|dental|dentifrico|cepillo de dientes/],
    ['cremas', 'Cremas', /crema corporal|crema facial|cremas|locion/], ['panales', 'Pañales', /panal/],
  ] },
  { id: 'combos', name: 'Combos y Ofertas', sections: [
    ['combos-familiares', 'Combos familiares', /combo.*familiar/], ['emprendedores', 'Emprendedores', /emprendedor/],
    ['ofertas', 'Ofertas', /oferta|promocion/], ['bultos', 'Bultos', /bulto|mayorista/],
  ] },
];
const normalize = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

/** @param {import('./types').StorefrontCatalog} catalog */
export function shoppingAisles(catalog) {
  const assignedCategories = new Set();
  const assignedProducts = new Set();
  return definitions.map(definition => {
    const sections = definition.sections.map(([id, name, match]) => {
      const categories = catalog.categories.filter(category => {
        if (assignedCategories.has(category.slug) || !match.test(normalize(category.name))) return false;
        assignedCategories.add(category.slug);
        return true;
      });
      const products = uniqueProductPresentations(categories.flatMap(category => productsInCategory(catalog, category.slug)))
        .filter(product => {
          if (assignedProducts.has(product.id)) return false;
          assignedProducts.add(product.id);
          return true;
        });
      return { slug: `${definition.id}-${id}`, name, image_url: categories.find(category => category.image_url)?.image_url,
        products, sourceCategorySlugs: categories.map(category => category.slug) };
    });
    return { id: definition.id, name: definition.name, sections,
      products: uniqueProductPresentations(sections.flatMap(section => section.products)) };
  });
}
