import { Platform, useWindowDimensions } from 'react-native';
import { useSalasDesktop } from './useSalasDesktop';
import { contentWidth } from './theme';

/** Ancho efectivo de la UI: en web se limita al shell móvil centrado. */
export function useLayoutWidth() {
  const { width } = useWindowDimensions();
  const desktop = useSalasDesktop();
  if (desktop) return Math.min(width, 1200);
  return Platform.OS === 'web' ? Math.min(width, contentWidth) : width;
}
