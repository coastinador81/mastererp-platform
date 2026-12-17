import { webImageUri } from './web-image-uri.mjs';

// Editorial artwork only; never product images or proof of stock.
export const aisleBanners: Record<string, string> = {
  'despensa': webImageUri(require('../assets/aisles/despensa-v1.jpg')),
  'desayuno': webImageUri(require('../assets/aisles/desayuno-v1.jpg')),
  'carnes': webImageUri(require('../assets/aisles/carnes-v1.jpg')),
  'lacteos': webImageUri(require('../assets/aisles/lacteos-v1.jpg')),
  'frutas-verduras': webImageUri(require('../assets/aisles/frutas-verduras-v1.jpg')),
  'bebidas': webImageUri(require('../assets/aisles/bebidas-v1.jpg')),
  'snacks': webImageUri(require('../assets/aisles/snacks-v1.jpg')),
  'limpieza': webImageUri(require('../assets/aisles/limpieza-v1.jpg')),
  'cuidado-personal': webImageUri(require('../assets/aisles/cuidado-personal-v1.jpg')),
  'combos': webImageUri(require('../assets/aisles/combos-v1.jpg')),
};
