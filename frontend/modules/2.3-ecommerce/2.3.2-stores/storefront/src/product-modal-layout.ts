import { bottomNavHeight, storefrontNavHeight, storefrontPanelWidth } from './theme';

/** Shared assistant/product panel width and approved vertical placement. */
export function productAssistantLayout(width: number, height: number, domain: string, topInset = 0, bottomInset = 0) {
  const bottom = storefrontNavHeight(domain) + bottomInset + 8;
  const top = topInset + 8;
  const available = Math.max(0, height - top - bottom);
  return {
    width: storefrontPanelWidth(width, domain),
    height: Math.max(0, Math.min(780, height - bottomNavHeight - 16, available * .98)),
    top, bottom,
  };
}
