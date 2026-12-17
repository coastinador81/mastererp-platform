import { SalasCategoryArrow } from './SalasCategoryArrow';
import Feather from '@expo/vector-icons/Feather';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useRef, useState, type ComponentRef } from 'react';
import { Image, Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { populatedRootCategories } from '../catalog-groups';
import { catalogPresentations } from '../standalone-presentations';
import { type StorefrontCatalog } from '../types';
import type { StorefrontLayout } from '../storefront-layout';
import { storeCopy as t } from '../storefront-copy';
import { useReducedMotion } from './useReducedMotion';
import { SalasDesktopProducts } from './SalasDesktopProducts';

export function SalasDesktopHome({ catalog, layout }: { catalog: StorefrontCatalog; layout: StorefrontLayout }) {
  const brand = useBrand();
  const reducedMotion = useReducedMotion();
  const router = useRouter();
  const { section } = useLocalSearchParams<{ section?: string }>();
  const { error, loading, refreshCatalog } = useStore();
  const [banner, setBanner] = useState(0);
  const categories = populatedRootCategories(catalog);
  const rail = useRef<ComponentRef<typeof ScrollView>>(null);
  const [offset, setOffset] = useState(0);
  const [railWidth, setRailWidth] = useState(0);
  const [railContent, setRailContent] = useState(0);
  const entries = catalogPresentations(catalog.products);
  const phone = catalog.store.configuration?.customerSupport?.whatsapp;
  const whatsapp = typeof phone === 'string' && /^\+[1-9][0-9]{6,14}$/.test(phone) ? `https://wa.me/${phone.slice(1)}` : null;
  const categoryStep = (direction: number) => rail.current?.scrollTo({ x: Math.max(0, Math.min(railContent - railWidth, offset + direction * railWidth * .7)), animated: !reducedMotion });
  const cycleBanner = (direction: number) => setBanner(value => (value + direction + layout.banners.length) % layout.banners.length);
  return <View style={styles.shell}>
    <ScrollView nativeID="salas-desktop-scroll" contentContainerStyle={styles.scroll}>
      <View nativeID="salas-desktop-home-content" style={styles.content}>
        {error && <Pressable disabled={loading} onPress={() => void refreshCatalog()}><Text>{error} · {t('storefront.desktop.retry')}</Text></Pressable>}
        {section === 'about' ? <View style={styles.about}>
          <Text accessibilityRole="header" style={[styles.title, { color: brand.primary }]}>{t('storefront.desktop.about')}</Text>
          <View style={styles.aboutContent}>
            <View style={styles.aboutCopy}><Text style={styles.aboutText}>{t('storefront.desktop.aboutDescription')}</Text></View>
            <View nativeID="salas-about-photo-frame" style={styles.aboutPhotoFrame}><Image source={require('../../public/storefront/salas-about.png')} accessibilityLabel={t('storefront.desktop.aboutPhoto')} resizeMode="contain" style={styles.aboutPhoto} /></View>
          </View>
        </View> : <>
          {section !== 'products' && layout.banners.length > 0 && <>
            <View style={styles.hero}>
              <Image nativeID="salas-desktop-banner-image" key={banner} source={layout.banners[banner]} resizeMode="cover" style={[StyleSheet.absoluteFill, { width: '100%', height: '100%' }]} />
              <Pressable onPress={() => router.push('/catalog')} style={[styles.heroAction, { backgroundColor: brand.primary }]}><Text style={[styles.heroActionText, { color: brand.onPrimary }]}>{t('storefront.desktop.viewProducts')}</Text></Pressable>
              {layout.banners.length > 1 && <View style={styles.bannerArrows}>{[-1, 1].map(direction => <Pressable key={direction} onPress={() => cycleBanner(direction)} accessibilityRole="button" accessibilityLabel={t(direction < 0 ? 'storefront.desktop.previousBanner' : 'storefront.desktop.nextBanner')} style={styles.arrow}><Feather name={direction < 0 ? 'chevron-left' : 'chevron-right'} size={24} color={brand.primary} /></Pressable>)}</View>}
            </View>
            <View style={styles.indicators}>{layout.banners.map((_, index) => <Pressable key={index} accessibilityRole="button" accessibilityLabel={t('storefront.desktop.banner', { number: index + 1 })} accessibilityState={{ selected: banner === index }} onPress={() => setBanner(index)} style={styles.dotTarget}><View style={[styles.dot, { backgroundColor: banner === index ? brand.secondary : '#dfe2e5', width: banner === index ? 26 : 18 }]} /></Pressable>)}</View>
          </>}
          <View style={styles.categories}>
            <Pressable onPress={() => categoryStep(-1)} disabled={offset <= 0} accessibilityRole="button" accessibilityLabel={t('storefront.desktop.previousCategories')} style={styles.categoryArrow}><SalasCategoryArrow direction="left" size={28} color={brand.primary} /></Pressable>
            <ScrollView ref={rail} horizontal showsHorizontalScrollIndicator={false} onLayout={event => setRailWidth(event.nativeEvent.layout.width)} onContentSizeChange={width => setRailContent(width)} onScroll={event => setOffset(event.nativeEvent.contentOffset.x)} scrollEventThrottle={32} contentContainerStyle={styles.categoryItems}>
              {categories.map(category => <Pressable key={category.slug} onPress={() => router.push({ pathname: '/catalog', params: { category: category.slug } })} accessibilityRole="link" style={styles.category}>
                <View style={[styles.categoryCircle, { backgroundColor: brand.secondary }]}>{layout.categoryArtwork?.[category.slug] ? <Image source={layout.categoryArtwork[category.slug]} resizeMode="contain" style={styles.categoryImage} /> : category.image_url ? <Image source={{ uri: category.image_url }} resizeMode="contain" style={styles.categoryImage} /> : <Feather name="grid" size={30} color={brand.onSecondary} />}</View>
                <Text style={[styles.categoryLabel, { color: brand.primary }]}>{category.name}</Text>
              </Pressable>)}
            </ScrollView>
            <Pressable onPress={() => categoryStep(1)} disabled={offset >= railContent - railWidth - 1} accessibilityRole="button" accessibilityLabel={t('storefront.desktop.nextCategories')} style={styles.categoryArrow}><SalasCategoryArrow direction="right" size={28} color={brand.primary} /></Pressable>
          </View>
          <View style={styles.productsHeader}><Text accessibilityRole="header" style={[styles.title, { color: brand.primary }]}>{t('storefront.desktop.allProducts')}</Text><View style={styles.actions}>{[['/cart', 'storefront.desktop.cart'], ['/catalog', 'storefront.desktop.viewAll']].map(([path, key]) => <Pressable key={path} onPress={() => router.push(path as '/cart' | '/catalog')} style={[styles.pill, { backgroundColor: brand.secondary }]}><Text style={{ color: '#fff', fontWeight: '600' }}>{t(key)}</Text></Pressable>)}</View></View>
          <SalasDesktopProducts entries={entries.slice(0, 12)} />
          {entries.length > 12 && <Pressable onPress={() => router.push('/catalog')} style={[styles.pill, styles.more, { backgroundColor: brand.primary }]}><Text style={{ color: brand.onPrimary }}>{t('storefront.desktop.viewAll')}</Text></Pressable>}
          {!entries.length && <Text>{t('storefront.desktop.empty')}</Text>}
        </>}
      </View>
    </ScrollView>
    {whatsapp && <Pressable onPress={() => void Linking.openURL(whatsapp)} accessibilityRole="link" accessibilityLabel={t('storefront.desktop.whatsapp')} style={styles.whatsapp}><Text style={styles.whatsappText}>WhatsApp</Text><Feather name="message-circle" size={24} color="#fff" /></Pressable>}
  </View>;
}
const styles = StyleSheet.create({
  shell: { flex: 1, minHeight: 0, backgroundColor: '#f2f3f3' }, scroll: { flexGrow: 1, paddingBottom: 90 }, content: { width: '100%', maxWidth: 1120, alignSelf: 'center', paddingHorizontal: 0, paddingTop: 4 },
  hero: { height: 474, borderRadius: 24, overflow: 'hidden', position: 'relative' }, heroAction: { position: 'absolute', left: 60, bottom: 88, borderRadius: 22, paddingVertical: 12, paddingHorizontal: 30, borderWidth: 2, borderColor: '#fff' }, heroActionText: { fontSize: 24, fontWeight: '800' }, bannerArrows: { position: 'absolute', top: '46%', left: 14, right: 14, flexDirection: 'row', justifyContent: 'space-between' }, arrow: { backgroundColor: '#ffffffdd', width: 36, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  indicators: { flexDirection: 'row', justifyContent: 'flex-end', gap: 8, paddingTop: 15, paddingRight: 52 }, dotTarget: { width: 32, height: 32, alignItems: 'center', justifyContent: 'center' }, dot: { height: 10, borderRadius: 8 }, categories: { flexDirection: 'row', alignItems: 'center', maxWidth: 620, alignSelf: 'center', width: '100%', marginTop: -68, marginBottom: 64 }, categoryItems: { flexGrow: 1, justifyContent: 'center', gap: 16, paddingVertical: 14 }, category: { width: 90, alignItems: 'center', gap: 8 }, categoryCircle: { width: 88, height: 88, borderRadius: 44, alignItems: 'center', justifyContent: 'center', overflow: 'hidden' }, categoryImage: { width: 190, height: 190, flexShrink: 0 }, categoryLabel: { textAlign: 'center', fontSize: 12 }, categoryArrow: { padding: 10 },
  productsHeader: { gap: 24, marginBottom: 48, marginTop: 14 }, title: { fontSize: 30, fontWeight: '800' }, actions: { flexDirection: 'row', gap: 10 }, pill: { paddingVertical: 11, paddingHorizontal: 24, borderRadius: 24, alignSelf: 'flex-start' }, more: { marginTop: 30, alignSelf: 'center' }, about: { minHeight: 630, gap: 0, paddingTop: 66, paddingBottom: 40 }, aboutContent: { flexDirection: 'row', alignItems: 'center', gap: 110, minHeight: 525 }, aboutCopy: { width: '45%', gap: 24 }, aboutName: { fontSize: 28, fontWeight: '700' }, aboutText: { fontSize: 19, lineHeight: 25, textAlign: 'center', color: '#303238' }, aboutPhotoFrame: { flex: 1, minWidth: 0, aspectRatio: 1, maxWidth: 525, borderRadius: 18, overflow: 'hidden', alignSelf: 'center' }, aboutPhoto: { ...StyleSheet.absoluteFill, width: '100%', height: '100%' },
  whatsapp: { position: 'absolute', right: 30, bottom: 25, flexDirection: 'row', gap: 10, alignItems: 'center', backgroundColor: '#128c4a', borderRadius: 30, paddingVertical: 13, paddingHorizontal: 20, borderWidth: 3, borderColor: '#fff' }, whatsappText: { color: '#fff', fontWeight: '700' },
});
