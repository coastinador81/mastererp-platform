import { useState } from 'react';
import { View } from 'react-native';
import { useBrand } from '../brand';
import { storefrontScope } from '../config';
import { cartLineKey } from '../types';
import { catalogPresentations } from '../standalone-presentations';
import { ProductCard } from './ProductCard';

type Entry = ReturnType<typeof catalogPresentations>[number];
/** Salas-only desktop product composition used by home and catalogue. */
export function SalasDesktopProducts({ entries }: { entries: Entry[] }) {
  const brand = useBrand();
  const storageKey = `mastererp.storefront.favorites:${storefrontScope()}`;
  const [favorites, setFavorites] = useState<string[]>(() => {
    try {
      const saved: unknown = JSON.parse(globalThis.localStorage?.getItem(storageKey) || '[]');
      return Array.isArray(saved) ? saved.filter((id): id is string => typeof id === 'string') : [];
    } catch { return []; }
  });
  const toggleFavorite = (id: string) => {
    const next = favorites.includes(id) ? favorites.filter(value => value !== id) : [...favorites, id];
    setFavorites(next);
    try { globalThis.localStorage?.setItem(storageKey, JSON.stringify(next)); } catch { /* Available without storage. */ }
  };
  return <View nativeID="salas-desktop-products">{entries.map(entry => {
    const key = cartLineKey(entry);
    return <ProductCard key={key} product={entry.product} standaloneVariant={entry.variant} width="100%"
      searchResult={{ ink: brand.primary, favorite: favorites.includes(key), toggleFavorite: () => toggleFavorite(key) }} />;
  })}</View>;
}
