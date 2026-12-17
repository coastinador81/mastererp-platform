import { storeCopy as t } from '@/storefront-copy';
import { ShoppingAisles } from '@/components/ShoppingAisles';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { Platform, Image, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import { Screen, useScreenAssistant } from '@/components/Screen';
import { SalasDesktopHome } from '@/components/SalasDesktopHome';
import { useSalasDesktop } from '@/useSalasDesktop';
import { ComposedHome } from '@/components/ComposedHome';
import { ComposedStoreFrame } from '@/components/ComposedStoreFrame';
import { resolveStorefrontLayout } from '@/storefront-layout';
import { ProductCard } from '@/components/ProductCard';
import { ProductImage } from '@/components/ProductImage';
import { SmartSearch } from '@/components/SmartSearch';
import { AppLoading } from '@/components/AppLoading';
import { useStore } from '@/store/StoreProvider';
import { spacing } from '@/theme';
import { uniqueProductPresentations } from '@/presentation-groups';
import { storefrontConfig } from '@/config';
import { storefrontFeatures } from '@/storefront-features.mjs';
import { useBrand } from '@/brand';
import { populatedRootCategories, productsInCategory } from '@/catalog-groups';

const marketFallback = require('../public/storefront/hero-market.jpg');
const localCategoryImages = {
  fresh: require('../public/storefront/cat-frutas.jpg'),
};

type StoryItem = {
  key: string;
  label: string;
  icon: React.ComponentProps<typeof Ionicons>['name'];
  image?: string;
  fallback?: number;
  prompt?: string;
  onPress?: () => void;
};

export default function HomePage() {
  const principal = <PrincipalHomePage />;
  return Platform.OS === 'web' && process.env.EXPO_PUBLIC_STOREFRONT_AISLES_PREVIEW === 'true' && storefrontConfig.domain === 'tienda-dev.uonify.com'
    ? <ShoppingAisles>{principal}</ShoppingAisles> : principal;
}

function PrincipalHomePage() {
  const router = useRouter();
  const brand = useBrand();
  const { width } = useWindowDimensions();
  const { catalog, loading, error, refreshCatalog } = useStore();
  const desktop = useSalasDesktop();
  const previewLayout = resolveStorefrontLayout(catalog?.store.configuration?.storefrontLayout);
  const [query, setQuery] = useState('');
  const [activeBanner, setActiveBanner] = useState(0);
  const categories = useMemo(() => populatedRootCategories(catalog).slice(0, 5), [catalog]);
  const available = useMemo(() => uniqueProductPresentations((catalog?.products ?? []).filter(product => product.available > 0)), [catalog?.products]);
  const offers = useMemo(() => uniqueProductPresentations((catalog?.products ?? []).filter(product => product.available > 0 && product.offer_price != null && product.offer_price < product.price)), [catalog?.products]);
  const highlighted = (offers.length ? offers : available).slice(0, 6);
  const highlightedIds = new Set(highlighted.map(product => product.id));
  const secondaryProducts = [...highlighted.slice(1), ...available.filter(product => !highlightedIds.has(product.id))].slice(0, 3);
  const selectedNode = catalog?.store.nodes.find(node => node.id === catalog.store.node_id)?.name || catalog?.store.name || '';
  const storeName = catalog?.store.name || 'Tu Mandaito';
  const freshCategory = categories.find(category => /frut|verdur|vegetal|fresc/i.test(`${category.slug} ${category.name}`));
  const primaryCategory = freshCategory || categories[0];
  const categoryImage = (slug: string) => productsInCategory(catalog, slug).find(product => product.available > 0 && product.image_url)?.image_url;
  const recipePhoto = available.find(product => product.image_url && /frut|verd|veget|fresc|carne|pollo|huevo|l[aá]ct|queso|leche|arroz|pasta/i.test(product.name))?.image_url || available.find(product => product.image_url)?.image_url;
  const categoryPhoto = primaryCategory?.image_url || (primaryCategory ? categoryImage(primaryCategory.slug) : undefined) || available.find(product => product.image_url)?.image_url;
  const storyItems: StoryItem[] = [
    { key: 'offers', label: t("storefront.4ae10325092c546f378a"), icon: 'pricetag-outline' as const, image: offers.find(product => product.available > 0 && product.image_url)?.image_url, fallback: marketFallback, onPress: () => router.push('/offers') },
    { key: 'fresh', label: t("storefront.e990783f6b5e837a7153"), icon: 'leaf-outline' as const, image: freshCategory ? freshCategory.image_url || categoryImage(freshCategory.slug) : undefined, fallback: localCategoryImages.fresh, onPress: () => freshCategory ? categorySearch(freshCategory.slug) : router.push({ pathname: '/catalog', params: { q: 'frescos' } }) },
    { key: 'recipes', label: t("storefront.8478ef35e19c4451a083"), icon: 'restaurant-outline', image: recipePhoto, prompt: 'Quiero ideas para una receta con productos de la tienda' },
    { key: 'categories', label: t("storefront.0841fe22fcc903713956"), icon: 'grid-outline' as const, image: categoryPhoto, onPress: () => router.push('/catalog') },
  ];
  const aislePreview = Platform.OS === 'web' && process.env.EXPO_PUBLIC_STOREFRONT_AISLES_PREVIEW === 'true' && storefrontConfig.domain === 'tienda-dev.uonify.com';
  const bannerWidth = aislePreview ? Math.min(width, 440) - 32 : Math.max(264, Math.min(520, (Math.min(width, 440) - 32) * 0.84));
  const banners = [
    {
      key: 'store', title: catalog?.store.configuration?.headline || t("storefront.9738098039feac93e26a"),
      detail: t("storefront.49a45460613fb0072505", {node:selectedNode}), image: available.find(product => product.image_url)?.image_url,
      action: t("storefront.ae56c11430acd87d9095"), onPress: () => router.push('/catalog'),
    },
    ...(primaryCategory ? [{
      key: `category-${primaryCategory.slug}`, title: t("storefront.6fbdade380cc4ed5bb43", {category:primaryCategory.name}),
      detail: t("storefront.37d8d3702cb311002b52", {category:primaryCategory.name,node:selectedNode}), image: primaryCategory.image_url || categoryImage(primaryCategory.slug),
      action: t("storefront.33115685ccc883a19c71"), onPress: () => categorySearch(primaryCategory.slug),
    }] : [{
      key: 'catalog', title: t("storefront.8f0f5a740dec1baff08b"),
      detail: t("storefront.8b69259387bc20b7be98", {node:selectedNode}), image: available.find(product => product.image_url)?.image_url,
      action: t("storefront.78f5c17c312b6f43adbb"), onPress: () => router.push('/catalog'),
    }]),
    ...(offers.length ? [{
      key: 'offers', title: t("storefront.f4f80c86800aa0c501b8"), detail: t("storefront.5985ae9c329bd15e2334", {store:storeName}),
      image: offers.find(product => product.image_url)?.image_url, action: t("storefront.a127a24b3cf1c3647c9d"), onPress: () => router.push('/offers'),
    }] : []),
  ];

  const bannerCards = (aislePreview ? banners.slice(0, 1) : banners).map((banner, index) => <Pressable key={banner.key} style={[styles.banner, { width: bannerWidth, backgroundColor: brand.primary }]} onPress={banner.onPress} accessibilityRole="button" accessibilityLabel={`${banner.action}: ${banner.title}`}>
        {banner.image ? <ProductImage uri={banner.image} style={styles.bannerImage} resizeMode="cover" iconSize={40} /> : <Image source={marketFallback} style={styles.bannerImage} resizeMode="cover" />}
        <View style={[styles.bannerCopy, { backgroundColor: brand.primary }]}>
          <Text style={[styles.bannerTitle, { color: brand.onPrimary }]} numberOfLines={2}>{banner.title}</Text>
          <Text style={[styles.bannerDetail, { color: brand.onPrimary }]} numberOfLines={2}>{banner.detail}</Text>
          <View style={[styles.bannerAction, { backgroundColor: brand.secondary }]}><Text style={[styles.bannerActionText, { color: brand.onSecondary }]}>{banner.action}</Text><Ionicons name="arrow-forward" size={15} color={brand.onSecondary} /></View>
        </View>
        {!aislePreview && <Text style={styles.bannerIndex}>{index + 1}/{banners.length}</Text>}
      </Pressable>);

  const search = () => {
    const term = query.trim();
    router.push(term ? { pathname: '/catalog', params: { q: term } } : '/catalog');
  };
  const categorySearch = (slug: string) => router.push({ pathname: '/catalog', params: { category: slug } });
  if (loading && !catalog) return <Screen><AppLoading title="Cargando productos…" detail="Consultando precios y disponibilidad." /></Screen>;
  if (!catalog) return <Screen><View style={styles.loadError}><Ionicons name="cloud-offline-outline" size={34} color="#D62828" /><Text style={styles.error}>{error || t("storefront.88034f4ccad2e1c8cce4")}</Text><Pressable style={[styles.retry, { backgroundColor: brand.primary }]} onPress={() => void refreshCatalog()}><Text style={[styles.retryText, { color: brand.primaryInk }]}>{t("storefront.a2e27e984550dc0a059d")}</Text></Pressable></View></Screen>;

  if (desktop && previewLayout) return <SalasDesktopHome catalog={catalog} layout={previewLayout} />;
  if (previewLayout) return <ComposedStoreFrame layout={previewLayout}><ComposedHome catalog={catalog} layout={previewLayout}/></ComposedStoreFrame>;
  return <Screen>
    {aislePreview ? <View style={[styles.bannerRow, styles.aisleBannerRow]}>{bannerCards}</View> : (
    <ScrollView horizontal snapToInterval={bannerWidth + 12} decelerationRate="fast" showsHorizontalScrollIndicator={false} contentContainerStyle={styles.bannerRow} onMomentumScrollEnd={event => setActiveBanner(Math.round(event.nativeEvent.contentOffset.x / (bannerWidth + 12)))}>
      {bannerCards}
    </ScrollView>
    )}
    {!aislePreview && banners.length > 1 ? <View style={styles.bannerDots} accessibilityLabel={`Banner ${activeBanner + 1} de ${banners.length}`}>
      {banners.map((banner, index) => <View key={banner.key} style={[styles.bannerDot, index === activeBanner && { backgroundColor: brand.primary }]} />)}
    </View> : null}

    <View style={styles.searchBox}><SmartSearch value={query} onChangeText={setQuery} onSearch={search} placeholder={t("storefront.065cb16c8f7d7e1bd8a4", {store:storeName})} /></View>

    <View style={styles.storyRow} accessibilityLabel={t("storefront.f2c2b6cbbc549c661de2")}>
      {storyItems.filter(item => !item.prompt || storefrontFeatures(storefrontConfig.domain).assistantEnabled).map(item => <StoryShortcut key={item.key} item={item} />)}
    </View>

    {secondaryProducts.length ? <>
      <SectionHeading title={t("storefront.8247664894a6350df186")} action="Ver catálogo" onAction={() => router.push('/catalog')} />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.productRow}>
        {secondaryProducts.map(product => <ProductCard key={product.id} product={product} width={140} compact />)}
      </ScrollView>
    </> : null}

    <SectionHeading title={t("storefront.6952be40b9e5fc88e80a")} action={offers.length ? t("storefront.a127a24b3cf1c3647c9d") : t("storefront.eb6e7102416344ad9353")} onAction={() => router.push(offers.length ? '/offers' : '/catalog')} />
    {highlighted[0] ? <ProductCard product={highlighted[0]} width="100%" featured /> : <Text style={styles.emptyProducts}>{t("storefront.32788fe592b0a6ddf9b3")}</Text>}
  </Screen>;
}

function SectionHeading({ title, subtitle, action, onAction }: { title: string; subtitle?: string; action?: string; onAction?: () => void }) {
  const brand = useBrand();
  return <View style={styles.sectionHeading}><View style={{ flex: 1 }}><Text style={[styles.sectionTitle, { color: brand.primaryInk }]}>{title}</Text>{subtitle ? <Text style={styles.sectionSubtitle}>{subtitle}</Text> : null}</View>{action && onAction ? <Pressable onPress={onAction} hitSlop={8} accessibilityRole="link"><Text style={[styles.sectionAction, { color: brand.primaryInk }]}>{action} →</Text></Pressable> : null}</View>;
}

function StoryShortcut({ item }: { item: StoryItem }) {
  const brand = useBrand();
  const openAssistant = useScreenAssistant();
  const onPress = () => item.prompt ? openAssistant(item.prompt) : item.onPress?.();
  return <Pressable style={styles.story} onPress={onPress} accessibilityRole="button" accessibilityLabel={item.label}>
    <View style={[styles.storyRing, { borderColor: brand.primary }]}><View style={[styles.storyCircle, { backgroundColor: brand.primarySoft }]}>
      {item.image ? <ProductImage uri={item.image} style={styles.storyImage} resizeMode="cover" iconSize={24} /> : item.fallback ? <Image source={item.fallback} style={styles.storyImage} resizeMode="cover" /> : <Ionicons name={item.icon} size={24} color={brand.primaryInk} />}
    </View></View>
    <Text style={[styles.storyLabel, { color: brand.primaryInk }]} numberOfLines={1}>{item.label}</Text>
  </Pressable>;
}

const styles = StyleSheet.create({
  bannerRow: { gap: 12, paddingTop: 10, paddingRight: 4 },
  aisleBannerRow: { paddingTop: 2 },
  banner: { height: 174, overflow: 'hidden', justifyContent: 'center', borderRadius: 22 },
  bannerImage: { position: 'absolute', right: 0, top: 0, width: '40%', height: '100%' },
  bannerCopy: { width: '60%', zIndex: 1, paddingLeft: 18, paddingRight: 8, paddingVertical: 14 },
  bannerTitle: { fontSize: 22, lineHeight: 25, fontWeight: '900', letterSpacing: -.5 },
  bannerDetail: { marginTop: 5, fontSize: 11, lineHeight: 15 },
  bannerAction: { minHeight: 34, alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: 7, marginTop: 10, paddingHorizontal: 12, borderRadius: 999 },
  bannerActionText: { fontSize: 11, fontWeight: '900' },
  bannerIndex: { position: 'absolute', right: 12, bottom: 10, zIndex: 2, color: '#fff', backgroundColor: '#000b', borderRadius: 8, paddingHorizontal: 5, paddingVertical: 2, fontSize: 10, fontWeight: '800' },
  bannerDots: { minHeight: 16, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5 },
  bannerDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: '#cbd5c4' },
  searchBox: { marginTop: 8 },
  sectionHeading: { marginTop: 19, marginBottom: 10, flexDirection: 'row', alignItems: 'center', gap: 8 },
  sectionTitle: { fontSize: 18, fontWeight: '900', letterSpacing: -.4 },
  sectionSubtitle: { marginTop: 3, color: '#6B7280', fontSize: 10 },
  sectionAction: { fontSize: 11, fontWeight: '800' },
  storyRow: { marginTop: 14, flexDirection: 'row', justifyContent: 'space-between' },
  story: { flex: 1, alignItems: 'center', gap: 5, paddingVertical: 3 },
  storyRing: { width: 68, height: 68, alignItems: 'center', justifyContent: 'center', borderWidth: 2, borderRadius: 34 },
  storyCircle: { width: 60, height: 60, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 30 },
  storyImage: { width: '100%', height: '100%' },
  storyLabel: { fontSize: 10, lineHeight: 14, fontWeight: '800', textAlign: 'center' },
  productRow: { gap: 9, paddingHorizontal: 10, paddingTop: 10, paddingBottom: 12 },
  emptyProducts: { padding: 14, color: '#6B7280', fontSize: 11 },
  loadError: { minHeight: 320, alignItems: 'center', justifyContent: 'center', padding: spacing.xl },
  error: { maxWidth: 300, marginTop: spacing.sm, color: '#D62828', textAlign: 'center' },
  retry: { marginTop: spacing.md, paddingHorizontal: spacing.lg, paddingVertical: 12, borderRadius: 12 },
  retryText: { fontWeight: '800' },
});
