import { useEffect } from 'react';
import { Platform } from 'react-native';
import { useStore } from '../store/StoreProvider';

/** Store branding owns its browser icon; logo and fiscal identity remain separate. */
export function StorefrontFavicon() {
  const { catalog } = useStore();
  const href = catalog?.store.branding?.faviconUrl;
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined' || !href) return;
    let parsed: URL;
    try { parsed = new URL(href); } catch { return; }
    if (parsed.protocol !== 'https:') return;
    const existing = document.querySelector<HTMLLinkElement>('link[rel="icon"]');
    const icon = existing || document.createElement('link');
    const oldHref = icon.getAttribute('href');
    const oldType = icon.getAttribute('type');
    icon.rel = 'icon';
    icon.removeAttribute('type');
    icon.href = parsed.href;
    if (!existing) document.head.appendChild(icon);
    return () => {
      if (!existing) icon.remove();
      else {
        if (oldHref === null) icon.removeAttribute('href'); else icon.setAttribute('href', oldHref);
        if (oldType === null) icon.removeAttribute('type'); else icon.setAttribute('type', oldType);
      }
    };
  }, [href]);
  return null;
}
