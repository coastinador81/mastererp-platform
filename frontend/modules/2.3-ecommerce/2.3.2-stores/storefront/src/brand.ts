import { useStore } from './store/StoreProvider';
import { colors } from './theme';
import { resolveBrandColors } from './brand-colors.mjs';

export function useBrand() {
  const { catalog } = useStore();
  return resolveBrandColors(catalog?.store.branding, colors, catalog?.store.name);
}
