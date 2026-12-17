import { SalasCategoryArrow } from './SalasCategoryArrow';
import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { useRef, useState, type ComponentRef } from 'react';
import { Animated, Image, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { ProductCard } from './ProductCard';
import { SmartSearch } from './SmartSearch';
import { useBrand } from '../brand';
import { populatedRootCategories } from '../catalog-groups';
import { catalogPresentations } from '../standalone-presentations';
import type { StorefrontCatalog } from '../types';
import { useReducedMotion } from './useReducedMotion';
import type { StorefrontLayout } from '../storefront-layout';

const ROW_GAP = 12;
const VISIBLE_ROWS = 4;
const INITIAL_PRODUCT_VIEWPORT = VISIBLE_ROWS * 96 + (VISIBLE_ROWS - 1) * ROW_GAP;

export function ComposedHome({ catalog, layout }: { catalog: StorefrontCatalog; layout: StorefrontLayout }) {
  const router = useRouter();
  const { primary, onPrimary, secondary: accent, onSecondary } = useBrand();
  const [query, setQuery] = useState('');
  const [bannerIndex, setBannerIndex] = useState(0);
  const reducedMotion = useReducedMotion();
  const bannerRail = useRef<ComponentRef<typeof ScrollView>>(null);
  const [bannerWidth, setBannerWidth] = useState(0);
  const [bannerOffset] = useState(() => new Animated.Value(0));
  const selectBanner = (index: number) => {
    setBannerIndex(index);
    bannerRail.current?.scrollTo({ x: index * bannerWidth, animated: !reducedMotion });
  };
  const [categoryPosition, setCategoryPosition] = useState(0);
  const [categoryWidth, setCategoryWidth] = useState(0);
  const [categoryContentWidth, setCategoryContentWidth] = useState(0);
  const categoryEnd = Math.max(0, categoryContentWidth - categoryWidth);
  const categoryRail = useRef<ComponentRef<typeof ScrollView>>(null);
  const categoryOffset = useRef(0);
  const moveCategories = (direction: number) => categoryRail.current?.scrollTo({
    x: Math.max(0, Math.min(categoryEnd, categoryOffset.current + direction * 135)), animated: !reducedMotion,
  });
  const openCatalog = (params: { category?: string; q?: string } = {}) =>
    router.push({ pathname: '/catalog', params });
  const categories = populatedRootCategories(catalog);
  const products = catalogPresentations(catalog.products);
  const productList = useRef<ComponentRef<typeof ScrollView>>(null);
  const [productViewport, setProductViewport] = useState(INITIAL_PRODUCT_VIEWPORT);
  const [productContent, setProductContent] = useState(0);
  const [productOffset, setProductOffset] = useState(0);
  const [trackHeight, setTrackHeight] = useState(0);
  const maxProductOffset = Math.max(0, productContent - productViewport);
  const thumbHeight = productContent ? Math.min(trackHeight, Math.max(16, trackHeight * productViewport / productContent)) : 0;
  const thumbTop = maxProductOffset ? (trackHeight - thumbHeight) * Math.min(1, productOffset / maxProductOffset) : 0;
  const moveProducts = (direction: number) => productList.current?.scrollTo({
    y: Math.max(0, Math.min(maxProductOffset, productOffset + direction * productViewport)), animated: !reducedMotion,
  });
  const blocks = {
    hero: <View style={styles.hero}>
      <Text accessibilityRole="header" style={[styles.title, { color: primary }]}>{layout.headline}</Text>
      {layout.banners.length > 0 && <>
        <View style={styles.banner} onLayout={event => {
          const nextWidth = event.nativeEvent.layout.width;
          setBannerWidth(nextWidth);
          bannerOffset.setValue(bannerIndex * nextWidth);
          bannerRail.current?.scrollTo({ x: bannerIndex * nextWidth, animated: false });
        }}>
          <ScrollView ref={bannerRail} nativeID="storefront-banner-slider" horizontal pagingEnabled directionalLockEnabled showsHorizontalScrollIndicator={false}
            contentContainerStyle={{ height: '100%' }} style={StyleSheet.absoluteFill} scrollEventThrottle={16}
            onScroll={event => {
              bannerOffset.setValue(event.nativeEvent.contentOffset.x);
              if (bannerWidth > 0) setBannerIndex(Math.max(0, Math.min(layout.banners.length - 1, Math.round(event.nativeEvent.contentOffset.x / bannerWidth))));
            }}>
            {layout.banners.map((source, index) => <View key={index} style={{ width: bannerWidth, height: Math.min(220, bannerWidth / 2.15), flexShrink: 0 }}>
              <Animated.Image pointerEvents="none" source={source} resizeMode="cover"
                accessibilityLabel={`Banner ${index + 1} de ${layout.banners.length}`}
                style={[styles.bannerImage, !reducedMotion && bannerWidth > 0 && layout.banners.length > 1 ? {
                  opacity: bannerOffset.interpolate({inputRange:[(index-1)*bannerWidth,index*bannerWidth,(index+1)*bannerWidth],outputRange:[.6,1,.6],extrapolate:'clamp'}),
                  transform:[{scale:bannerOffset.interpolate({inputRange:[(index-1)*bannerWidth,index*bannerWidth,(index+1)*bannerWidth],outputRange:[1.045,1,1.045],extrapolate:'clamp'})}],
                } : undefined]} />
            </View>)}
          </ScrollView>
          <Pressable accessibilityRole="button" style={[styles.button, { backgroundColor: primary }]} onPress={() => openCatalog()}>
            <Text style={[styles.light,{color:onPrimary}]}>VER PRODUTO</Text>
          </Pressable>
        </View>
        {layout.banners.length > 1 && <View style={styles.dots}>
          {layout.banners.map((_, index) => <Pressable key={index} accessibilityRole="button"
            accessibilityLabel={`Banner ${index + 1}`} accessibilityState={{ selected: index === bannerIndex }}
            style={styles.dotButton} onPress={() => selectBanner(index)}>
            <View style={[styles.dot, index === bannerIndex && { backgroundColor: accent, width: 18 }]} />
          </Pressable>)}
        </View>}
      </>}
    </View>,
    categories: categories.length ? <View style={styles.rail}>
      <Pressable accessibilityRole="button" disabled={categoryPosition <= 1} accessibilityState={{ disabled: categoryPosition <= 1 }} style={categoryPosition <= 1 && styles.disabledArrow} accessibilityLabel="Categorias anteriores" onPress={() => moveCategories(-1)} hitSlop={4}><SalasCategoryArrow direction="left" size={24} color={onPrimary} /></Pressable>
      <ScrollView ref={categoryRail} onLayout={event => setCategoryWidth(event.nativeEvent.layout.width)} onContentSizeChange={width => setCategoryContentWidth(width)} onScroll={event => { categoryOffset.current = event.nativeEvent.contentOffset.x; setCategoryPosition(event.nativeEvent.contentOffset.x); }} scrollEventThrottle={32} horizontal contentContainerStyle={styles.categories} showsHorizontalScrollIndicator={false}>
      {categories.map(category => <Pressable key={category.slug} accessibilityRole="button" style={styles.category} onPress={() => openCatalog({ category: category.slug })}>
        <View style={[styles.icon, { backgroundColor: accent }]}>
          {layout.categoryArtwork?.[category.slug] ? <Image accessibilityIgnoresInvertColors source={layout.categoryArtwork[category.slug]} style={styles.categoryArtwork} /> : <Ionicons name="grid-outline" size={23} color={onSecondary} />}
        </View>
        <Text numberOfLines={2} style={[styles.categoryLabel,{color:onPrimary}]}>{category.name}</Text>
      </Pressable>)}
      </ScrollView>
      <Pressable accessibilityRole="button" disabled={categoryPosition >= categoryEnd - 1} accessibilityState={{ disabled: categoryPosition >= categoryEnd - 1 }} style={categoryPosition >= categoryEnd - 1 && styles.disabledArrow} accessibilityLabel="Mais categorias" onPress={() => moveCategories(1)} hitSlop={4}><SalasCategoryArrow direction="right" size={24} color={onPrimary} /></Pressable>
    </View> : null,
    products: <View style={styles.products}>
      <Text accessibilityRole="header" style={[styles.heading, styles.light,{color:onPrimary}]}>Todo o cardápio</Text>
      <View style={styles.search}>
        <Pressable style={[styles.pill, { backgroundColor: accent }]} onPress={() => router.push('/cart')}><Text style={[styles.light, styles.pillText,{color:onSecondary}]}>Carrinho</Text></Pressable>
        <Pressable style={[styles.pill, { backgroundColor: accent }]} onPress={() => openCatalog()}><Text style={[styles.light, styles.pillText,{color:onSecondary}]}>Ver tudo</Text></Pressable>
        <View style={styles.searchField}><SmartSearch presentation="compact-outline" value={query} onChangeText={setQuery} onSearch={() => openCatalog({ q: query.trim() })} placeholder="Procure algo no cardápio" /></View>
        <Pressable accessibilityRole="button" accessibilityLabel="Métodos de pagamento" onPress={() => router.push('/payment-methods')}><Ionicons name="wallet-outline" size={23} color={onPrimary} /></Pressable>
      </View>
      {products.length ? <View style={styles.productRail}>
        <ScrollView
          nativeID="storefront-home-products"
          ref={productList}
          style={[styles.productViewport, products.length > VISIBLE_ROWS && { height: productViewport }]}
          contentContainerStyle={styles.productRows}
          nestedScrollEnabled
          directionalLockEnabled
          showsVerticalScrollIndicator={false}
          onContentSizeChange={(_, height) => setProductContent(height)}
          onScroll={event => setProductOffset(Math.max(0, event.nativeEvent.contentOffset.y))}
          scrollEventThrottle={32}
        >
          {products.map(({ product, variant }, index) => (
            <View key={product.id + ':' + (variant?.key || '')}
              onLayout={index === VISIBLE_ROWS - 1 ? ({ nativeEvent: { layout: row } }) => setProductViewport(row.y + row.height) : undefined}>
              <ProductCard product={product} standaloneVariant={variant} width="100%" row rowAccent={accent} />
            </View>
          ))}
        </ScrollView>
        {products.length > VISIBLE_ROWS && <View style={styles.productScrollControls}>
          <Pressable accessibilityRole="button" accessibilityLabel="Produtos anteriores"
            disabled={productOffset <= 1} onPress={() => moveProducts(-1)} hitSlop={4}>
            <Ionicons name="caret-up" size={14} color={onPrimary} />
          </Pressable>
          <View style={styles.productScrollTrack} onLayout={event => setTrackHeight(event.nativeEvent.layout.height)}>
            <View style={[styles.productScrollThumb, { backgroundColor: accent, height: thumbHeight, top: thumbTop }]} />
          </View>
          <Pressable accessibilityRole="button" accessibilityLabel="Mais produtos"
            disabled={productOffset >= maxProductOffset - 1} onPress={() => moveProducts(1)} hitSlop={4}>
            <Ionicons name="caret-down" size={14} color={onPrimary} />
          </Pressable>
        </View>}
      </View> : <Text style={styles.light}>Ainda não há produtos no catálogo.</Text>}

    </View>,
  };
  return <View style={[styles.page, { backgroundColor: primary }]}>
    {layout.home.map((block, index) => <View key={block + ':' + index}>{blocks[block]}</View>)}
  </View>;
}

const styles = StyleSheet.create({
  page: { gap: 25, paddingBottom: 24 },
  hero: { backgroundColor: '#fff', borderBottomLeftRadius: 26, borderBottomRightRadius: 26, paddingHorizontal: 18, paddingTop: 12, paddingBottom: 8, gap: 8, alignItems: 'center' },
  title: { fontFamily: 'Georgia', fontSize: 26, fontWeight: '800', textAlign: 'center' },
  banner: { alignSelf: 'stretch', aspectRatio: 2.15, maxHeight: 220, borderRadius: 18, overflow: 'hidden', position: 'relative' },
  bannerImage: { position: 'absolute', width: '100%', height: '100%' },
  button: { position: 'absolute', left: 12, bottom: 12, borderRadius: 24, borderWidth: 2, borderColor: '#fff', paddingHorizontal: 14, paddingVertical: 5 },
  disabledArrow: { opacity: .35 },
  dots: { flexDirection: 'row', gap: 4 },
  dotButton: { minWidth: 32, minHeight: 32, alignItems: 'center', justifyContent: 'center' },
  dot: { width: 12, height: 6, borderRadius: 3, backgroundColor: '#dce0e5' },
  light: { color: '#fff', fontWeight: '700' },
  rail: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingTop: 8, gap: 8 },
  categories: { gap: 10 },
  category: { alignItems: 'center', gap: 6, width: 59 },
  categoryLabel: { color: '#fff', fontSize: 11, lineHeight: 15, textAlign: 'center' },
  icon: { height: 56, width: 56, borderRadius: 28, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' },
  categoryArtwork: { height: 125, width: 125 },
  products: { paddingHorizontal: 16, gap: 16 },
  productRail: { flexDirection: 'row', gap: 6, alignItems: 'stretch' },
  productViewport: { flex: 1, minWidth: 0 },
  productRows: { gap: ROW_GAP },
  productScrollControls: { width: 16, alignItems: 'center', gap: 2 },
  productScrollTrack: { flex: 1, width: 4, borderRadius: 2, backgroundColor: '#ffffffb3', overflow: 'hidden' },
  productScrollThumb: { position: 'absolute', width: '100%', borderRadius: 2 },
  heading: { fontSize: 17 },
  search: { flexDirection: 'row', alignItems: 'center', flexWrap: 'nowrap', gap: 5 },
  searchField: { flex: 1, minWidth: 0, marginLeft: 4, marginRight: 2 },
  pill: { minHeight: 24, justifyContent: 'center', paddingHorizontal: 11, borderRadius: 16 },
  pillText: { fontSize: 10 },
});
