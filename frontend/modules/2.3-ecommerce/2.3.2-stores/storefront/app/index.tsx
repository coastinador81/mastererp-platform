import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { Image, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Screen } from '@/components/Screen';
import { ProductCard } from '@/components/ProductCard';
import { ProductImage } from '@/components/ProductImage';
import { SmartSearch } from '@/components/SmartSearch';
import { AppLoading } from '@/components/AppLoading';
import { StoreWordmark } from '@/components/StoreWordmark';
import { useStore } from '@/store/StoreProvider';
import { spacing } from '@/theme';
import { uniqueProductPresentations } from '@/presentation-groups';
import { useBrand } from '@/brand';
import { populatedRootCategories, productsInCategory } from '@/catalog-groups';

const green = '#1c7021';
const lime = '#acc70d';
const marketFallback = require('../public/storefront/hero-market.jpg');
const localCategoryImages = {
  fresh: require('../public/storefront/cat-frutas.jpg'),
  pantry: require('../public/storefront/cat-despensa.jpg'),
  home: require('../public/storefront/cat-hogar.jpg'),
};
const categoryVisuals = [
  { terms: ['fresco', 'fruta', 'verdura', 'vegetal'], icon: 'leaf-outline', color: '#e7f5e9' },
  { terms: ['despensa', 'mercado', 'abarrote'], icon: 'basket-outline', color: '#f0f5df' },
  { terms: ['bebida', 'licor'], icon: 'water-outline', color: '#e5f3f8' },
  { terms: ['hogar', 'limpieza'], icon: 'home-outline', color: '#f0ebfb' },
  { terms: ['cuidado', 'belleza', 'personal'], icon: 'flower-outline', color: '#fdeaf0' },
  { terms: ['mascota', 'perro', 'gato'], icon: 'paw-outline', color: '#fff3cd' },
  { terms: ['pan', 'panaderia'], icon: 'restaurant-outline', color: '#fff0dc' },
  { terms: ['carne', 'pollo', 'pescado'], icon: 'nutrition-outline', color: '#fde9e5' },
] as const;

function categoryVisual(name: string, slug: string) {
  const value = `${name} ${slug}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es');
  return categoryVisuals.find(item => item.terms.some(term => value.includes(term))) || { icon: 'grid-outline' as const, color: '#e7f5e9' };
}

function categoryFallback(name: string, slug: string) {
  const value = `${name} ${slug}`.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es');
  if (/(fresco|fruta|verdura|vegetal)/.test(value)) return localCategoryImages.fresh;
  if (/(despensa|mercado|abarrote)/.test(value)) return localCategoryImages.pantry;
  if (/(hogar|limpieza)/.test(value)) return localCategoryImages.home;
  return undefined;
}

export default function HomePage() {
  const router = useRouter();
  const brand = useBrand();
  const { width } = useWindowDimensions();
  const { catalog, loading, error, refreshCatalog } = useStore();
  const [query, setQuery] = useState('');
  const [activeBanner, setActiveBanner] = useState(0);
  const categories = useMemo(() => populatedRootCategories(catalog).slice(0, 5), [catalog]);
  const available = useMemo(() => uniqueProductPresentations((catalog?.products ?? []).filter(product => product.available > 0)), [catalog?.products]);
  const offers = useMemo(() => uniqueProductPresentations((catalog?.products ?? []).filter(product => product.available > 0 && product.offer_price != null && product.offer_price < product.price)), [catalog?.products]);
  const highlighted = (offers.length ? offers : available).slice(0, 6);
  const highlightedIds = new Set(highlighted.map(product => product.id));
  const moreProducts = available.filter(product => !highlightedIds.has(product.id)).slice(0, 8);
  const selectedNode = catalog?.store.nodes.find(node => node.id === catalog.store.node_id)?.name || catalog?.store.name || '';
  const storeName = catalog?.store.name || 'Tu Mandaito';
  const primaryCategory = categories.find(category => /frut|verdur|vegetal|fresc/i.test(`${category.slug} ${category.name}`)) || categories[0];
  const categoryImage = (slug: string) => productsInCategory(catalog, slug).find(product => product.available > 0 && product.image_url)?.image_url;
  const bannerWidth = Math.max(264, Math.min(520, (Math.min(width, 440) - 32) * 0.84));
  const banners = [
    {
      key: 'store', title: catalog?.store.configuration?.headline || 'Compra lo que necesitas',
      detail: `Productos y precios disponibles en ${selectedNode}.`, image: available.find(product => product.image_url)?.image_url,
      action: 'Ver productos', onPress: () => router.push('/catalog'),
    },
    ...(primaryCategory ? [{
      key: `category-${primaryCategory.slug}`, title: `Explora ${primaryCategory.name}`,
      detail: `Consulta los productos disponibles en ${selectedNode}.`, image: categoryImage(primaryCategory.slug),
      action: 'Ver categoría', onPress: () => router.push({ pathname: '/catalog', params: { category: primaryCategory.slug } }),
    }] : []),
    ...(offers.length ? [{
      key: 'offers', title: 'Ofertas disponibles', detail: `Precios publicados por ${storeName}.`,
      image: offers.find(product => product.image_url)?.image_url, action: 'Ver ofertas', onPress: () => router.push('/offers'),
    }] : []),
  ];

  const search = () => {
    const term = query.trim();
    router.push(term ? { pathname: '/catalog', params: { q: term } } : '/catalog');
  };
  const categorySearch = (slug: string) => router.push({ pathname: '/catalog', params: { category: slug } });
  if (loading && !catalog) return <Screen><AppLoading title="Cargando productos…" detail="Consultando precios y disponibilidad." /></Screen>;
  if (!catalog) return <Screen><View style={styles.loadError}><Ionicons name="cloud-offline-outline" size={34} color="#b42318" /><Text style={styles.error}>{error || 'No se pudo abrir la tienda.'}</Text><Pressable style={styles.retry} onPress={() => void refreshCatalog()}><Text style={styles.retryText}>Reintentar</Text></Pressable></View></Screen>;

  return <Screen>
    <ScrollView horizontal snapToInterval={bannerWidth + 12} decelerationRate="fast" showsHorizontalScrollIndicator={false} contentContainerStyle={styles.bannerRow} onMomentumScrollEnd={event => setActiveBanner(Math.round(event.nativeEvent.contentOffset.x / (bannerWidth + 12)))}>
      {banners.map((banner, index) => <Pressable key={banner.key} style={[styles.banner, { width: bannerWidth }]} onPress={banner.onPress} accessibilityRole="button" accessibilityLabel={`${banner.action}: ${banner.title}`}>
        {banner.image ? <ProductImage uri={banner.image} style={styles.bannerImage} resizeMode="cover" iconSize={40} /> : <Image source={marketFallback} style={styles.bannerImage} resizeMode="cover" />}
        <View style={styles.bannerShade} />
        <View style={styles.bannerCopy}>
          <Text style={styles.bannerTitle} numberOfLines={2}>{banner.title}</Text>
          <Text style={styles.bannerDetail} numberOfLines={2}>{banner.detail}</Text>
          <View style={styles.bannerAction}><Text style={styles.bannerActionText}>{banner.action}</Text><Ionicons name="arrow-forward" size={15} color={green} /></View>
        </View>
        <Text style={styles.bannerIndex}>{index + 1}/{banners.length}</Text>
      </Pressable>)}
    </ScrollView>
    {banners.length > 1 ? <View style={styles.bannerDots} accessibilityLabel={`Banner ${activeBanner + 1} de ${banners.length}`}>
      {banners.map((banner, index) => <View key={banner.key} style={[styles.bannerDot, index === activeBanner && { backgroundColor: brand.primary }]} />)}
    </View> : null}

    <View style={styles.searchBox}><SmartSearch value={query} onChangeText={setQuery} onSearch={search} placeholder={`Buscar en ${storeName}…`} /></View>

    <SectionHeading title="Categorías" action="Ver todas" onAction={() => router.push('/catalog')} />
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.categoryRow}>
      {categories.map(category => {
        const visual = categoryVisual(category.name, category.slug);
        const image = category.image_url || categoryImage(category.slug);
        const localImage = !image ? categoryFallback(category.name, category.slug) : undefined;
        return <Pressable key={category.slug} style={styles.category} onPress={() => categorySearch(category.slug)} accessibilityRole="button" accessibilityLabel={`Ver categoría ${category.name}`}>
          <View style={[styles.categoryIcon, { backgroundColor: visual.color }]}>{image ? <ProductImage uri={image} style={styles.categoryImage} resizeMode="cover" iconSize={27} /> : localImage ? <Image source={localImage} style={styles.categoryImage} resizeMode="cover" /> : <Ionicons name={visual.icon} size={27} color={green} />}</View>
          <Text style={styles.categoryLabel} numberOfLines={2}>{category.name}</Text>
        </Pressable>;
      })}
    </ScrollView>

    <SectionHeading title="Destacados" subtitle={offers.length ? 'Ofertas publicadas por la tienda.' : 'Productos disponibles en tu nodo.'} action={offers.length ? 'Ver ofertas' : 'Ver todos'} onAction={() => router.push(offers.length ? '/offers' : '/catalog')} />
    <View style={styles.featuredPanel}>
      <View style={[styles.featuredHero, { backgroundColor: brand.primarySoft }]}>
        <View style={styles.featuredCopy}>
          <Text style={[styles.featuredEyebrow, { color: green }]}>{offers.length ? 'OFERTAS DISPONIBLES' : 'DE TU TIENDA'}</Text>
          <Text style={[styles.featuredTitle, { color: green }]}>{offers.length ? 'Encuentra tus favoritos' : 'Productos para tu día'}</Text>
          <Text style={styles.featuredDetail} numberOfLines={2}>{offers.length ? 'Consulta precios y disponibilidad actuales.' : `Catálogo disponible en ${selectedNode}.`}</Text>
          <Pressable style={[styles.featuredAction, { backgroundColor: brand.primary }]} onPress={() => router.push(offers.length ? '/offers' : '/catalog')} accessibilityRole="button"><Text style={styles.featuredActionText}>{offers.length ? 'Ver ofertas' : 'Ver catálogo'}</Text><Ionicons name="arrow-forward" size={15} color={green} /></Pressable>
        </View>
        {highlighted.find(product => product.image_url)?.image_url ? <ProductImage uri={highlighted.find(product => product.image_url)?.image_url} style={styles.featuredImage} resizeMode="cover" iconSize={40} /> : <Image source={marketFallback} style={styles.featuredImage} resizeMode="cover" />}
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.productRow}>
        {highlighted.map(product => <ProductCard key={product.id} product={product} width={140} compact />)}
        {!highlighted.length ? <Text style={styles.emptyProducts}>No hay productos disponibles por ahora.</Text> : null}
      </ScrollView>
    </View>

    {moreProducts.length ? <>
      <SectionHeading title="Más productos disponibles" action="Ver catálogo" onAction={() => router.push('/catalog')} />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.productRow}>
        {moreProducts.map(product => <ProductCard key={product.id} product={product} width={140} compact />)}
      </ScrollView>
    </> : null}

    <View style={styles.footer}><View><StoreWordmark name={storeName} footer /><Text style={styles.footerText}>Compra en línea</Text></View><Text style={styles.footerNode}>{selectedNode}</Text></View>
  </Screen>;
}

function SectionHeading({ title, subtitle, action, onAction }: { title: string; subtitle?: string; action?: string; onAction?: () => void }) {
  return <View style={styles.sectionHeading}><View style={{ flex: 1 }}><Text style={styles.sectionTitle}>{title}</Text>{subtitle ? <Text style={styles.sectionSubtitle}>{subtitle}</Text> : null}</View>{action && onAction ? <Pressable onPress={onAction} hitSlop={8} accessibilityRole="link"><Text style={styles.sectionAction}>{action} →</Text></Pressable> : null}</View>;
}

const styles = StyleSheet.create({
  bannerRow: { gap: 12, paddingTop: 10, paddingRight: 4 },
  banner: { height: 174, overflow: 'hidden', justifyContent: 'center', borderRadius: 22, backgroundColor: green },
  bannerImage: { position: 'absolute', right: 0, top: 0, width: '68%', height: '100%' },
  bannerShade: { ...StyleSheet.absoluteFill, backgroundColor: '#1c7021a6' },
  bannerCopy: { width: '73%', zIndex: 1, paddingLeft: 18, paddingVertical: 14 },
  bannerTitle: { color: '#fff', fontSize: 22, lineHeight: 25, fontWeight: '900', letterSpacing: -.5 },
  bannerDetail: { marginTop: 5, color: '#f4f8ec', fontSize: 11, lineHeight: 15 },
  bannerAction: { minHeight: 34, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 7, marginTop: 10, paddingHorizontal: 12, borderRadius: 999, backgroundColor: lime },
  bannerActionText: { color: green, fontSize: 11, fontWeight: '900' },
  bannerIndex: { position: 'absolute', right: 12, bottom: 10, zIndex: 2, color: '#fff', fontSize: 10, fontWeight: '800' },
  bannerDots: { minHeight: 16, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5 },
  bannerDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: '#cbd5c4' },
  searchBox: { marginTop: 8 },
  sectionHeading: { marginTop: 19, marginBottom: 10, flexDirection: 'row', alignItems: 'center', gap: 8 },
  sectionTitle: { color: green, fontSize: 18, fontWeight: '900', letterSpacing: -.4 },
  sectionSubtitle: { marginTop: 3, color: '#67766c', fontSize: 10 },
  sectionAction: { color: green, fontSize: 11, fontWeight: '800' },
  categoryRow: { gap: 11, paddingRight: 8 },
  category: { width: 72, alignItems: 'center', gap: 6 },
  categoryIcon: { width: 62, height: 62, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 18, backgroundColor: '#eff6de' },
  categoryImage: { width: '100%', height: '100%' },
  categoryLabel: { minHeight: 28, color: '#17261b', fontSize: 10, lineHeight: 13, fontWeight: '700', textAlign: 'center' },
  featuredPanel: { overflow: 'hidden', borderRadius: 22, backgroundColor: '#f4f8e7' },
  featuredHero: { height: 166, overflow: 'hidden', flexDirection: 'row', alignItems: 'center' },
  featuredCopy: { width: '62%', zIndex: 1, paddingHorizontal: 16, paddingVertical: 14 },
  featuredEyebrow: { fontSize: 9, fontWeight: '900', letterSpacing: .6 },
  featuredTitle: { marginTop: 5, fontSize: 21, lineHeight: 22, fontWeight: '900' },
  featuredDetail: { marginTop: 5, color: '#344b39', fontSize: 10, lineHeight: 14 },
  featuredAction: { minHeight: 33, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 6, marginTop: 9, paddingHorizontal: 10, borderRadius: 999 },
  featuredActionText: { color: green, fontSize: 10, fontWeight: '900' },
  featuredImage: { position: 'absolute', right: 0, top: 0, width: '48%', height: '100%', opacity: .92 },
  productRow: { gap: 9, paddingHorizontal: 10, paddingTop: 10, paddingBottom: 12 },
  emptyProducts: { padding: 14, color: '#68766d', fontSize: 11 },
  footer: { minHeight: 70, marginTop: 24, marginBottom: -76, paddingVertical: 14, borderTopWidth: 1, borderTopColor: '#e7ece7', flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  footerText: { marginTop: 2, color: '#758078', fontSize: 10 },
  footerNode: { maxWidth: 150, color: '#758078', fontSize: 10, textAlign: 'right' },
  loadError: { minHeight: 320, alignItems: 'center', justifyContent: 'center', padding: spacing.xl },
  error: { maxWidth: 300, marginTop: spacing.sm, color: '#b42318', textAlign: 'center' },
  retry: { marginTop: spacing.md, paddingHorizontal: spacing.lg, paddingVertical: 12, borderRadius: 12, backgroundColor: lime },
  retryText: { color: green, fontWeight: '800' },
});
