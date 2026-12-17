import { Image } from 'react-native';

// Editorial artwork only; never product images or proof of stock.
export const aisleBanners: Record<string, string> = {
  'despensa': Image.resolveAssetSource(require('../assets/aisles/despensa-v1.jpg'))?.uri ?? '',
  'desayuno': Image.resolveAssetSource(require('../assets/aisles/desayuno-v1.jpg'))?.uri ?? '',
  'carnes': Image.resolveAssetSource(require('../assets/aisles/carnes-v1.jpg'))?.uri ?? '',
  'lacteos': Image.resolveAssetSource(require('../assets/aisles/lacteos-v1.jpg'))?.uri ?? '',
  'frutas-verduras': Image.resolveAssetSource(require('../assets/aisles/frutas-verduras-v1.jpg'))?.uri ?? '',
  'bebidas': Image.resolveAssetSource(require('../assets/aisles/bebidas-v1.jpg'))?.uri ?? '',
  'snacks': Image.resolveAssetSource(require('../assets/aisles/snacks-v1.jpg'))?.uri ?? '',
  'limpieza': Image.resolveAssetSource(require('../assets/aisles/limpieza-v1.jpg'))?.uri ?? '',
  'cuidado-personal': Image.resolveAssetSource(require('../assets/aisles/cuidado-personal-v1.jpg'))?.uri ?? '',
  'combos': Image.resolveAssetSource(require('../assets/aisles/combos-v1.jpg'))?.uri ?? '',
};
