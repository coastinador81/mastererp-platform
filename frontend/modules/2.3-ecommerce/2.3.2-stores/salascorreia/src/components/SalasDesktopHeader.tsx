import { Link, useRouter } from 'expo-router';
import { useCallback, useRef, useState, type ComponentRef } from 'react';
import { Image, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { storeCopy as t } from '../storefront-copy';
import { startLogin, startRegistration } from '../auth';
import { StoreLanguageSelector } from './StoreLanguageSelector';
import { useCartFeedback } from './CartFeedback';

export function SalasDesktopHeader() {
  const { catalog, cart, authenticated } = useStore();
  const brand = useBrand();
  const router = useRouter();
  const [query, setQuery] = useState('');
  const cartRef = useRef<ComponentRef<typeof View>>(null);
  const feedback = useCartFeedback();
  const measure = useCallback(() => cartRef.current?.measureInWindow((x, y, width, height) => feedback.registerCartTarget({ x, y, width, height }, undefined,
    callback => cartRef.current?.measureInWindow((nextX, nextY, nextWidth, nextHeight) => callback({ x: nextX, y: nextY, width: nextWidth, height: nextHeight })))), [feedback]);
  const search = () => router.push({ pathname: '/catalog', params: { q: query.trim() } });
  const searchIcon = `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="${brand.onPrimary}" stroke-width="2" stroke-linecap="round"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg>`)}`;
  const cartIcon = `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="${brand.primary}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 3h3l2.5 12h12L22 6H6"/><circle cx="9" cy="21" r="1"/><circle cx="19" cy="21" r="1"/></svg>`)}`;
  const storeName = catalog?.store.name?.trim() || 'Salas Correia';
  const configuredLogo = catalog?.store.branding?.logoUrl;
  const logoUrl = configuredLogo?.startsWith('https://') ? configuredLogo : null;
  const [failedLogo, setFailedLogo] = useState<string | null>(null);
  const count = cart.reduce((total, line) => total + line.quantity, 0);
  return <View nativeID="salas-desktop-header" style={styles.header}>
    <View style={styles.bar}>
      <Link href="/" asChild><Pressable accessibilityRole="link" accessibilityLabel={storeName} style={styles.identity}>
        {logoUrl && failedLogo !== logoUrl ? <Image source={{ uri: logoUrl }} style={styles.logo} resizeMode="contain" accessibilityLabel={storeName} onError={() => setFailedLogo(logoUrl)} /> : <Text style={[styles.name, { color: brand.primary }]}>{storeName}</Text>}
      </Pressable></Link>
      <View style={styles.links}>
        <Link href="/?section=about" style={styles.link}>{t('storefront.desktop.about')}</Link>
        <Link href="/catalog" style={styles.link}>{t('storefront.desktop.catalog')}</Link>
        <Link href="/help" style={styles.link}>{t('storefront.desktop.contact')}</Link>
      </View>
      <View style={[styles.search, { borderColor: brand.primary, backgroundColor: brand.primary }]}>
        <View style={styles.searchWhiteField}><TextInput nativeID="salas-header-search-input" value={query} onChangeText={setQuery} onSubmitEditing={search} returnKeyType="search" accessibilityLabel={t('storefront.desktop.search')} placeholder="" placeholderTextColor={brand.primary} style={[styles.input, { color: brand.primary }]} /></View>
        <Pressable onPress={search} accessibilityRole="button" accessibilityLabel={t('storefront.desktop.search')} nativeID="salas-header-search-submit" style={[styles.searchAction, { backgroundColor: brand.primary }]}><Image source={{ uri: searchIcon }} style={{ width: 19, height: 19 }} accessibilityIgnoresInvertColors /></Pressable>
      </View>
      <View ref={cartRef} onLayout={measure} style={styles.cartSlot}><Link href="/cart" asChild><Pressable accessibilityRole="link" accessibilityLabel={t('storefront.6ba7511797b93bc89b16', { count })} style={styles.cart}><Image source={{ uri: cartIcon }} style={{ width: 24, height: 24 }} accessibilityIgnoresInvertColors />{count > 0 && <Text style={styles.badge}>{count}</Text>}</Pressable></Link></View>
      <StoreLanguageSelector />
      <Text accessibilityLabel="Portugal" style={{ fontSize: 21 }}>🇵🇹</Text>
      <View style={styles.authSlot}>{authenticated ? <Link href="/account" style={[styles.account, { color: brand.primary, borderColor: brand.primary }]}>{t('storefront.desktop.account')}</Link> : <View style={styles.auth}>
        <Pressable onPress={() => startLogin(undefined, '/account')} accessibilityRole="button" style={styles.authAction}><Text style={[styles.authText, { color: brand.primary }]}>{t('storefront.desktop.login')}</Text></Pressable>
        <Pressable onPress={() => startRegistration()} accessibilityRole="button" style={[styles.register, { backgroundColor: brand.primary }]}><Text style={[styles.authText, { color: brand.onPrimary }]}>{t('storefront.desktop.register')}</Text></Pressable>
      </View>}</View>
    </View>
  </View>;
}
const styles = StyleSheet.create({
  header: { backgroundColor: '#eaecec', paddingHorizontal: 0, minHeight: 120, justifyContent: 'center', paddingVertical: 22, borderBottomWidth: 1, borderBottomColor: '#e4e6e8' },
  bar: { width: '100%', maxWidth: 1120, alignSelf: 'center', flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 18 },
  identity: { width: 150, minHeight: 44, flexShrink: 0, justifyContent: 'center' }, logo: { width: 140, height: 44 }, name: { fontWeight: '800', fontSize: 20, lineHeight: 26 },
  links: { flexDirection: 'row', alignItems: 'center', gap: 22, flex: 1, minWidth: 260 }, link: { color: '#303238', fontSize: 16, lineHeight: 22, paddingVertical: 11 },
  search: { flexDirection: 'row', alignItems: 'center', width: 210, flexShrink: 0, height: 40, borderWidth: 2, borderRadius: 24, overflow: 'hidden', backgroundColor: '#0d174c' },
  searchWhiteField: { flex: 1, minWidth: 0, height: 36, backgroundColor: '#fff', borderTopLeftRadius: 20, borderBottomLeftRadius: 20, borderTopRightRadius: 18, borderBottomRightRadius: 18, overflow: 'hidden' },
  input: { flex: 1, minWidth: 0, width: '100%', paddingHorizontal: 12, height: 36, fontSize: 14, lineHeight: 20, backgroundColor: 'transparent', borderWidth: 0 }, searchAction: { width: 38, height: 36, flexShrink: 0, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  cartSlot: { width: 44, height: 44, flexShrink: 0 },
  cart: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center', position: 'relative' }, badge: { position: 'absolute', right: 0, top: 0, color: '#fff', backgroundColor: '#c92d32', borderRadius: 12, minWidth: 18, textAlign: 'center', fontSize: 11 },
  authSlot: { width: 262, flexShrink: 0, minHeight: 44, justifyContent: 'center' },
  authText: { fontSize: 16, lineHeight: 22, fontWeight: '500' },
  auth: { flexDirection: 'row', alignItems: 'center', gap: 12, justifyContent: 'space-between' }, authAction: { minHeight: 42, justifyContent: 'center' }, register: { paddingHorizontal: 22, minHeight: 44, borderRadius: 24, justifyContent: 'center' }, account: { paddingVertical: 10, paddingHorizontal: 20, fontSize: 16, lineHeight: 22, fontWeight: '500', minHeight: 44, textAlign: 'center', borderRadius: 24, borderWidth: 1 },
});
