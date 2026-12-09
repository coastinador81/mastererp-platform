import { storefrontConfig } from "./config";

type HomeBlock = 'hero' | 'categories' | 'products';
type Display = 'list' | 'grid';
type StorefrontLayout = {
  schemaVersion: 'storefront-layout-v1';
  colors: { background: string };
  headline: string;
  header?: 'compact';
  countryMark?: string;
  categoryArtwork?: Readonly<Record<string, number>>;
  categoryDescriptions?: Readonly<Record<string, string>>;
  banners: readonly number[];
  home: readonly HomeBlock[];
  category: Display;
  search: Display | 'results';
};

const bebidasArtwork = require("../public/storefront/salas-categories/bebidas.png");
const bebidasDescription = "Refresque o seu dia com a nossa seleção completa de bebidas! Encontre águas, sucos, refrigerantes, chás e muito mais das melhores marcas para acompanhar suas refeições e momentos especiais. Compre online com entrega rápida.";

const previews: Readonly<Record<string, StorefrontLayout>> = {
  'salas-correia': {
    schemaVersion: 'storefront-layout-v1',
    colors: { background: '#0d174c' },
    headline: 'Sua adega de confiança',
    header: 'compact',
    countryMark: '🇵🇹',
    categoryArtwork: {
      bebidas: bebidasArtwork,
      bebidas001: bebidasArtwork,
      snacks: require('../public/storefront/salas-categories/snacks.png'),
      'sim-gluten': require('../public/storefront/salas-categories/sim-gluten.png'),
      'sem-gluten': require('../public/storefront/salas-categories/sim-gluten.png'),
      chocolate: require('../public/storefront/salas-categories/chocolate.png'),
      bolacha: require('../public/storefront/salas-categories/bolacha.png'),
      'frutos-secos': require('../public/storefront/salas-categories/frutos-secos.png'),
      'gomas-e-rebucados': require('../public/storefront/salas-categories/gomas.png'),
      'produtos-de-coco': require('../public/storefront/salas-categories/coco.png'),
    },
    categoryDescriptions: {
      bebidas: bebidasDescription,
      bebidas001: bebidasDescription,
    },
    banners: [
      require('../public/storefront/salas-preview-wildz.jpg'),
      require('../public/storefront/salas-preview-banner.webp'),
      require('../public/storefront/salas-preview-krambals.webp'),
    ],
    home: ['hero', 'categories', 'products'],
    category: 'grid',
    search: 'results',
  },
};

const key = process.env.EXPO_PUBLIC_STOREFRONT_PREVIEW_LAYOUT;
export function resolveStorefrontLayout(preset: unknown): StorefrontLayout | undefined {
  const selected = key || preset;
  if (selected === "salas-correia" && storefrontConfig.domain !== "salascorreia.pt") return undefined;
  return typeof selected === 'string' && Object.prototype.hasOwnProperty.call(previews, selected)
    ? previews[selected]
    : undefined;
}
export type { StorefrontLayout };
