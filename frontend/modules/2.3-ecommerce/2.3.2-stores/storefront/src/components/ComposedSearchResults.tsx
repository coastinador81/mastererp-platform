import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { Keyboard, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { storefrontScope } from '../config';
import { catalogPresentations } from '../standalone-presentations';
import { cartLineKey, type StorefrontCatalog } from '../types';
import { ProductCard } from './ProductCard';

type Entry = ReturnType<typeof catalogPresentations>[number];

export function ComposedSearchResults({ query, ink, products, categories, alphabetical, changeQuery, toggleOrder, showAll }: {
  query: string;
  ink: string;
  products: Entry[];
  categories: StorefrontCatalog['categories'];
  alphabetical: boolean;
  changeQuery: (query: string) => void;
  toggleOrder: () => void;
  showAll: () => void;
}) {
  const storageKey = `mastererp.storefront.favorites:${storefrontScope()}`;
  const [favorites, setFavorites] = useState<string[]>(() => {
    try {
      const stored: unknown = JSON.parse(globalThis.localStorage.getItem(storageKey) ?? '[]');
      return Array.isArray(stored) ? stored.filter((id): id is string => typeof id === 'string') : [];
    } catch { return []; }
  });
  function toggleFavorite(id: string) {
    const next = favorites.includes(id) ? favorites.filter(item => item !== id) : [...favorites, id];
    setFavorites(next);
    try { globalThis.localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* Sin almacenamiento web. */ }
  }

  const groups = new Map<string, Entry[]>();
  const names = new Map(categories.map(category => [category.slug, category.name]));
  for (const entry of products) {
    const key = entry.product.category_ref || '';
    const group = groups.get(key) ?? [];
    group.push(entry);
    groups.set(key, group);
  }

  return <View style={styles.page}>
    <View style={styles.field}>
      <TextInput style={styles.input} value={query} onChangeText={changeQuery} onSubmitEditing={Keyboard.dismiss}
        accessibilityLabel="Pesquisar produtos" placeholder="Pesquisar produtos" returnKeyType="search" />
      <Pressable accessibilityRole="button" accessibilityLabel="Pesquisar" hitSlop={8} onPress={Keyboard.dismiss}>
        <Ionicons name="search-outline" size={23} color={ink} />
      </Pressable>
    </View>
    {query.trim() && <Text style={styles.query}>Resultados para “{query.trim()}”</Text>}
    <View style={styles.heading}>
      <Text accessibilityRole="header" style={[styles.category, { color: ink }]}>Resultados</Text>
      <Pressable accessibilityRole="button" accessibilityState={{ selected: alphabetical }} onPress={toggleOrder}
        style={[styles.sort, { borderColor: ink }]}>
        <Text style={{ color: ink, fontWeight: '700' }}>{alphabetical ? 'Mais relevantes' : 'Ordenar de A–Z'}</Text>
      </Pressable>
    </View>
    {[...groups].map(([category, entries]) => <View key={category} style={styles.group}>
      {names.has(category) && <Text accessibilityRole="header" style={[styles.category, { color: ink }]}>{names.get(category)}</Text>}
      {entries.map(entry => {
        const key = cartLineKey(entry);
        return <ProductCard key={key} product={entry.product} standaloneVariant={entry.variant} width="100%"
          searchResult={{ ink, favorite: favorites.includes(key), toggleFavorite: () => toggleFavorite(key) }} />;
      })}
    </View>)}
    {!products.length && <Text accessibilityRole="text">Nenhum produto encontrado.</Text>}
    <Pressable accessibilityRole="button" style={[styles.all, { backgroundColor: ink }]} onPress={showAll}>
      <Text style={styles.allLabel}>Ver todos</Text>
    </Pressable>
  </View>;
}

const styles = StyleSheet.create({
  page: { paddingHorizontal: '8%', paddingTop: 26, paddingBottom: 20, gap: 18 },
  field: { flexDirection: 'row', alignItems: 'center', gap: 10, backgroundColor: '#fff', borderRadius: 10, paddingHorizontal: 14, minHeight: 44 },
  input: { flex: 1, minWidth: 0, minHeight: 44, color: '#16161a', fontSize: 15 },
  query: { fontSize: 14, color: '#16161a' },
  heading: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginTop: 12 },
  category: { fontSize: 19, fontWeight: '800' },
  sort: { borderWidth: 1.5, borderRadius: 22, paddingHorizontal: 11, paddingVertical: 6 },
  group: { gap: 5 },
  all: { borderRadius: 10, minHeight: 48, justifyContent: 'center', alignItems: 'center' },
  allLabel: { color: '#fff', fontSize: 16, fontWeight: '800' },
});
