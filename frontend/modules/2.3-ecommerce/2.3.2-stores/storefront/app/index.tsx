import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { Image, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { AppLoading } from '@/components/AppLoading';
import { ProductCard } from '@/components/ProductCard';
import { ShoppingAssistant } from '@/components/ShoppingAssistant';
import { SmartSearch } from '@/components/SmartSearch';
import { StoreWordmark } from '@/components/StoreWordmark';
import { useBrand } from '@/brand';
import { populatedRootCategories, productsInCategory } from '@/catalog-groups';
import { catalogPresentations } from '@/standalone-presentations';
import { useStore } from '@/store/StoreProvider';
import { spacing } from '@/theme';
import { Screen } from '@/components/Screen';

const primaryCategories = [
  { label: 'Frescos', terms: ['fresco', 'fruta', 'verdura', 'vegetal'], icon: 'leaf-outline' },
  { label: 'Despensa', terms: ['despensa', 'mercado', 'abarrote'], icon: 'basket-outline' },
  { label: 'Bebidas', terms: ['bebida', 'licor'], icon: 'water-outline' },
  { label: 'Hogar', terms: ['hogar', 'limpieza'], icon: 'home-outline' },
  { label: 'Cuidado personal', terms: ['cuidado', 'belleza', 'personal'], icon: 'flower-outline' },
] as const;

const nightCategories = [
  { label: 'Antojos', query: 'antojos', icon: 'fast-food-outline' },
  { label: 'Bebidas frías', query: 'bebidas frías', icon: 'cafe-outline' },
  { label: 'Listo para comer', query: 'comida preparada', icon: 'restaurant-outline' },
] as const;

const normalize = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es');

export default function HomePage() {
  const router = useRouter();
  const brand = useBrand();
  const { width } = useWindowDimensions();
  const { catalog, loading, error, refreshCatalog, selectedNode } = useStore();
  const [query, setQuery] = useState('');
  const categories = useMemo(() => populatedRootCategories(catalog), [catalog]);
  const homeCategories = useMemo(() => primaryCategories.flatMap(item => {
    const category = categories.find(candidate => item.terms.some(term => normalize(`${candidate.name} ${candidate.slug}`).includes(term)));
    return category ? [{ ...item, category }] : [];
  }), [categories]);
  const discovery = catalog?.store.configuration?.discovery;
  const groceryHome = discovery?.profile === 'GROCERY' && discovery.homeTemplate === 'GROCERY_QUICK_SHOPPING';
  const nodeName = catalog?.store.nodes.find(node => node.id === selectedNode)?.name || catalog?.store.name || '';
  const availablePresentations = useMemo(() => catalogPresentations(catalog?.products ?? []).filter(({ details }) => details.available > 0), [catalog?.products]);
  const offers = availablePresentations.filter(({ details }) => details.offer_price != null && details.offer_price < details.price);
  const products = (offers.length ? offers : availablePresentations).slice(0, 8);
  const availableProducts = useMemo(() => [...new Map(availablePresentations.map(({ product }) => [product.id, product])).values()], [availablePresentations]);
  const freshCategory = homeCategories.find(item => item.label === 'Frescos')?.category;
  const heroImage = (freshCategory ? productsInCategory(catalog, freshCategory.slug) : availableProducts)
    .find(product => product.available > 0 && product.image_url)?.image_url
    || availableProducts.find(product => product.image_url)?.image_url;
  const productWidth = width < 600 ? 158 : Math.min(238, Math.max(190, (Math.min(width, 1040) - 72) / 4));
  const search = (value = query) => {
    const normalized = value.trim();
    router.push({ pathname: '/catalog', params: normalized ? { q: normalized } : undefined });
  };
  const categorySearch = (slug: string) => router.push({ pathname: '/catalog', params: { category: slug } });

  if (loading && !catalog) return <Screen><AppLoading title="Cargando productos…" detail="Consultando precios y disponibilidad." /></Screen>;
  if (!catalog) return <Screen><View style={styles.loadError}><Ionicons name="cloud-offline-outline" size={34} color="#b42318" /><Text style={styles.error}>{error || 'No se pudo abrir la tienda.'}</Text><Pressable style={styles.retry} onPress={() => void refreshCatalog()}><Text style={styles.retryText}>Reintentar</Text></Pressable></View></Screen>;

  return <Screen>
    <View style={[styles.hero, { backgroundColor: brand.primarySoft }]}>
      <View style={styles.heroCopy}>
        <View style={styles.eyebrow}><View style={[styles.dot, { backgroundColor: brand.primary }]} /><Text style={[styles.eyebrowText, { color: brand.primaryDark }]}>{groceryHome ? 'Compra en tu nodo' : `Disponible en ${nodeName}`}</Text></View>
        <Text style={[styles.heroTitle, { color: brand.primaryInk }]} numberOfLines={2}>{catalog.store.configuration?.headline || (groceryHome ? 'Compra lo que hace falta.' : `Compra en ${catalog.store.name}.`)}</Text>
        <Text style={[styles.heroDescription, { color: brand.primaryDark }]} numberOfLines={2}>{groceryHome ? 'Frescos y esenciales disponibles para ti.' : 'Consulta los productos disponibles de esta tienda.'}</Text>
        <Pressable style={[styles.heroButton, { backgroundColor: brand.primary }]} onPress={() => freshCategory ? categorySearch(freshCategory.slug) : router.push('/catalog')}><Text style={[styles.heroButtonText, { color: brand.primaryDark }]}>{freshCategory ? 'Ver frescos' : 'Ver productos'}</Text></Pressable>
      </View>
      {heroImage ? <Image source={{ uri: heroImage }} style={styles.heroImage} /> : null}
    </View>

    <View style={styles.searchBox}><SmartSearch value={query} onChangeText={setQuery} onSearch={() => search()} presentation="home" placeholder={groceryHome ? 'Arroz, leche o pasta para 4' : 'Busca productos, marcas o categorías'} /></View>
    <ShoppingAssistant />

    <SectionHeading title="Compra por categoría" action="Ver catálogo" onAction={() => router.push('/catalog')} />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.categoryRow}>
      {homeCategories.map(item => <Pressable key={item.category.slug} style={styles.category} onPress={() => categorySearch(item.category.slug)} accessibilityRole="button">
        <View style={[styles.categoryIcon, { backgroundColor: brand.primarySoft }]}><Ionicons name={item.icon} size={25} color={brand.primaryDark} /></View>
        <Text style={[styles.categoryLabel, { color: brand.primaryInk }]} numberOfLines={1}>{item.label}</Text>
      </Pressable>)}
      {!homeCategories.length ? <Text style={styles.emptyCategories}>No hay categorías disponibles.</Text> : null}
    </ScrollView>

    <SectionHeading title={offers.length ? 'Ofertas disponibles' : 'Productos disponibles'} subtitle={`Precios y disponibilidad de ${catalog.store.name}.`} action="Ver todo" onAction={() => router.push(offers.length ? '/offers' : '/catalog')} />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.productRow}>
      {products.map(({ product, variant }) => <ProductCard key={`${product.id}:${variant?.key ?? ''}`} product={product} standaloneVariant={variant} width={productWidth} featured />)}
      {!products.length ? <Text style={styles.emptyProducts}>No hay productos disponibles por ahora.</Text> : null}
    </ScrollView>

    <View style={[styles.night, { backgroundColor: brand.primarySoft }]}>
      <View style={styles.nightHeading}><View style={styles.nightIcon}><Ionicons name="moon-outline" size={18} color={brand.primaryDark} /></View><View style={styles.nightHeadingCopy}><Text style={[styles.nightTitle, { color: brand.primaryInk }]}>De noche</Text><Text style={styles.nightSubtitle}>Antojos, bebidas y comida preparada.</Text></View></View>
      <View style={styles.nightLinks}>{nightCategories.map(item => <Pressable key={item.label} style={styles.nightLink} onPress={() => search(item.query)}>
        <Ionicons name={item.icon} size={21} color={brand.primaryDark} /><Text style={[styles.nightLinkText, { color: brand.primaryInk }]} numberOfLines={1}>{item.label}</Text><Ionicons name="arrow-forward" size={16} color={brand.primaryDark} />
      </Pressable>)}</View>
    </View>

    <View style={styles.footer}><View><StoreWordmark name={catalog.store.name} logoUrl={catalog.store.branding?.logoUrl} footer /><Text style={styles.footerText}>{groceryHome ? 'Tu mercado de última milla' : 'Compra en línea'}</Text></View><Text style={styles.footerNode}>{nodeName}</Text></View>
  </Screen>;
}

function SectionHeading({ title, subtitle, action, onAction }: { title: string; subtitle?: string; action?: string; onAction?: () => void }) {
  const brand = useBrand();
  return <View style={styles.sectionHeading}><View style={styles.headingCopy}><Text style={[styles.sectionTitle, { color: brand.primaryInk }]}>{title}</Text>{subtitle ? <Text style={styles.sectionSubtitle}>{subtitle}</Text> : null}</View>{action && onAction ? <Pressable onPress={onAction} hitSlop={8}><Text style={[styles.sectionAction, { color: brand.primaryDark }]}>{action}</Text></Pressable> : null}</View>;
}

const styles = StyleSheet.create({
  hero: { minHeight: 205, marginTop: 14, overflow: 'hidden', borderRadius: 20, flexDirection: 'row', alignItems: 'stretch' },
  heroCopy: { flex: 1.1, zIndex: 1, paddingLeft: 20, paddingVertical: 19, justifyContent: 'center' },
  eyebrow: { alignSelf: 'flex-start', paddingHorizontal: 9, paddingVertical: 6, borderRadius: 999, backgroundColor: '#ffffffdc', flexDirection: 'row', alignItems: 'center', gap: 6 },
  dot: { width: 7, height: 7, borderRadius: 4 }, eyebrowText: { fontSize: 10, fontWeight: '800' },
  heroTitle: { maxWidth: 260, marginTop: 9, fontFamily: 'Bebas Neue', fontSize: 32, lineHeight: 34, fontWeight: '400', letterSpacing: .1 },
  heroDescription: { maxWidth: 230, marginTop: 6, fontSize: 12, lineHeight: 17 },
  heroButton: { minHeight: 40, alignSelf: 'flex-start', marginTop: 12, paddingHorizontal: 16, borderRadius: 12, alignItems: 'center', justifyContent: 'center' },
  heroButtonText: { fontSize: 12, fontWeight: '900' },
  heroImage: { flex: .9, width: '45%', height: 'auto', resizeMode: 'cover' },
  searchBox: { marginTop: 14 },
  sectionHeading: { marginTop: 24, marginBottom: 11, flexDirection: 'row', alignItems: 'center', gap: 10 },
  headingCopy: { flex: 1 }, sectionTitle: { fontSize: 18, fontWeight: '900', letterSpacing: -.35 },
  sectionSubtitle: { marginTop: 4, color: '#65736a', fontSize: 11, lineHeight: 15 },
  sectionAction: { fontSize: 11, fontWeight: '800' },
  categoryRow: { gap: 10, paddingRight: 6 }, category: { width: 112, minHeight: 92, alignItems: 'center', justifyContent: 'center', gap: 7, padding: 9, borderWidth: 1, borderColor: '#e7ece7', borderRadius: 16, backgroundColor: '#fff' },
  categoryIcon: { width: 42, height: 42, alignItems: 'center', justifyContent: 'center', borderRadius: 14 }, categoryLabel: { maxWidth: '100%', fontSize: 10, fontWeight: '800', textAlign: 'center' }, emptyCategories: { padding: 12, color: '#65736a', fontSize: 12 },
  productRow: { gap: 12, paddingRight: 6, paddingBottom: 5 }, emptyProducts: { padding: 14, color: '#65736a', fontSize: 12 },
  night: { marginTop: 26, padding: 16, borderRadius: 20, borderWidth: 1, borderColor: '#e5eccd' },
  nightHeading: { flexDirection: 'row', alignItems: 'center', gap: 10 }, nightIcon: { width: 38, height: 38, alignItems: 'center', justifyContent: 'center', borderRadius: 13, backgroundColor: '#fff' }, nightHeadingCopy: { flex: 1 },
  nightTitle: { fontFamily: 'Bebas Neue', fontSize: 24, fontWeight: '400', letterSpacing: .2 }, nightSubtitle: { marginTop: 3, color: '#65736a', fontSize: 11 },
  nightLinks: { marginTop: 14, gap: 8 }, nightLink: { minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 12, borderRadius: 13, backgroundColor: '#fff' },
  nightLinkText: { flex: 1, fontSize: 12, fontWeight: '800' },
  footer: { minHeight: 74, marginTop: 26, marginBottom: -76, paddingVertical: 14, borderTopWidth: 1, borderTopColor: '#e7ece7', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  footerText: { marginTop: 3, color: '#65736a', fontSize: 10 }, footerNode: { maxWidth: 170, color: '#65736a', fontSize: 10, textAlign: 'right' },
  loadError: { minHeight: 320, alignItems: 'center', justifyContent: 'center', padding: spacing.xl }, error: { maxWidth: 300, marginTop: spacing.sm, color: '#b42318', textAlign: 'center' }, retry: { marginTop: spacing.md, paddingHorizontal: spacing.lg, paddingVertical: 12, borderRadius: 12, backgroundColor: '#acc70d' }, retryText: { color: '#1c7032', fontWeight: '800' },
});
