import { bottomNavHeight, storefrontNavHeight } from './theme';

/** Match ShoppingAssistant's standalone 400px / 780px panel and bottom margin.
 * Keep the approved assistant itself unchanged. All values are viewport pixels. */
export function productAssistantLayout(width: number, height: number, domain: string, topInset = 0, bottomInset = 0) {
  const bottom = storefrontNavHeight(domain) + bottomInset + 8;
  const top = topInset + 8;
  const available = Math.max(0, height - top - bottom);
  return {
    width: Math.max(0, Math.min(400, width - 20)),
    height: Math.max(0, Math.min(780, height - bottomNavHeight - 16, available * .98)),
    top, bottom,
  };
}
