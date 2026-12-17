import Ionicons from '@expo/vector-icons/Ionicons';
import { Link, usePathname, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { Animated, Platform, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { bottomNavHeight, storefrontNavHeight, colors, contentWidth, motion, spacing } from '../theme';
import { useBrand } from '../brand';
import { useReducedMotion } from './useReducedMotion';
import { storefrontConfig } from '../config';
import { storefrontFeatures } from '../storefront-features.mjs';
import { useStore } from '../store/StoreProvider';
import { storeCopy as t } from '../storefront-copy';

type BottomNavProps = { assistantOpen: boolean; onAssistantToggle: () => void };

export function BottomNav({ assistantOpen, onAssistantToggle }: BottomNavProps) {
  const pathname = usePathname();
  const compact = storefrontNavHeight(storefrontConfig.domain) < bottomNavHeight;
  const router = useRouter();
  const { cart } = useStore();
  const cartAction = storefrontFeatures(storefrontConfig.domain).centralAction === 'cart';
  const count = cart.reduce((total,line)=>total+line.quantity,0);
  const previousCount = useRef(count);
  const centralActive = cartAction ? pathname.startsWith('/cart') : assistantOpen;
  const insets = useSafeAreaInsets();
  const brand = useBrand();
  const reducedMotion = useReducedMotion();
  const [aiPressed, setAiPressed] = useState(false);
  const [aiScale] = useState(() => new Animated.Value(1));
  useEffect(() => {
    const animation = Animated.timing(aiScale, { toValue: reducedMotion ? 1 : aiPressed ? .94 : centralActive ? 1.04 : 1, duration: reducedMotion ? 0 : aiPressed ? motion.press : motion.selection, useNativeDriver: Platform.OS !== 'web' });
    animation.start();
    return () => animation.stop();
  }, [aiPressed, aiScale, centralActive, reducedMotion]);
  useEffect(()=>{
    const increased=count>previousCount.current;
    previousCount.current=count;
    if(!cartAction || !increased || reducedMotion)return;
    const pulse=Animated.sequence([
      Animated.timing(aiScale,{toValue:1.1,duration:130,useNativeDriver:Platform.OS!=='web'}),
      Animated.timing(aiScale,{toValue:1,duration:180,useNativeDriver:Platform.OS!=='web'}),
    ]);
    pulse.start();
    return ()=>pulse.stop();
  },[count,cartAction,reducedMotion,aiScale]);
  return <View style={[styles.shell, { paddingBottom: insets.bottom }]}><View style={[styles.nav, compact && styles.compactNav]}>
    <NavItem label={t("storefront.3c977403a48fb079dfaa")} path="/" icon="home-outline" activeIcon="home" active={pathname === '/'} />
    <NavItem label="Comprar" path="/catalog" icon="search-outline" activeIcon="search" active={pathname.startsWith('/catalog')} />
    <Pressable nativeID={cartAction ? "storefront-central-cart" : "storefront-ai-toggle"} style={[styles.aiItem, compact && styles.compactAiItem]} onPressIn={() => setAiPressed(true)} onPressOut={() => setAiPressed(false)} onPress={cartAction ? ()=>router.push('/cart') : onAssistantToggle} accessibilityRole={cartAction ? "link" : "button"} accessibilityLabel={cartAction ? `${t("storefront.540fd2e5fed2cd74e174")}, ${count}` : assistantOpen ? t("storefront.b7836e836fc67ee724c5") : t("storefront.c4057f4c9aabd5fb61c0")} accessibilityState={{ selected: centralActive, expanded: cartAction ? undefined : assistantOpen }}>
      <Animated.View style={[styles.aiButton, compact && styles.compactAiButton, { transform: [{ scale: aiScale }] }, { backgroundColor: '#FFC928', shadowColor: brand.primaryDark }, !cartAction && assistantOpen && styles.aiButtonOpen]}><Ionicons name={cartAction ? "cart-outline" : assistantOpen ? "chevron-down" : "sparkles"} size={compact ? 18 : 23} color={cartAction ? brand.primary : "#003B71"} />{cartAction && count>0 && <View style={[styles.cartBadge,{backgroundColor:brand.primary}]}><Text style={[styles.cartCount,{color:brand.onPrimary}]}>{count>99 ? '99+' : count}</Text></View>}</Animated.View>
      <Text style={[styles.aiLabel, { color: brand.primaryDark }]}>{cartAction ? t("storefront.540fd2e5fed2cd74e174") : 'IA'}</Text>
      <View style={[styles.indicator, { backgroundColor: brand.primaryDark, opacity: centralActive ? 1 : 0 }]} />
    </Pressable>
    <NavItem label={t("storefront.815b34a1d9e8e3556227")} path="/points" icon="star-outline" activeIcon="star" active={pathname.startsWith('/points')} />
    <NavItem label={t("storefront.7df8f8996888d9a967a7")} path="/account" icon="person-outline" activeIcon="person" active={['/account', '/profile', '/orders', '/addresses', '/payment-methods', '/notifications', '/security', '/privacy', '/help'].includes(pathname) || pathname.startsWith('/order/')} />
  </View></View>;
}

function NavItem({ label, path, icon, activeIcon, active }: { label: string; path: '/' | '/catalog' | '/points' | '/account'; icon: React.ComponentProps<typeof Ionicons>['name']; activeIcon: React.ComponentProps<typeof Ionicons>['name']; active: boolean }) {
  const brand = useBrand();
  const compact = storefrontNavHeight(storefrontConfig.domain) < bottomNavHeight;
  const control = <Pressable style={styles.item} accessibilityLabel={label} accessibilityRole="link" accessibilityState={{ selected: active }}>
    <View><Ionicons name={active ? activeIcon : icon} size={compact ? 18 : 22} color={active ? brand.primaryDark : colors.muted} /></View><Text style={[styles.label, active && styles.active, active && { color: brand.primaryDark }]}>{label}</Text>
    <View style={[styles.indicator, { backgroundColor: brand.primaryDark, opacity: active ? 1 : 0 }]} />
  </Pressable>;
  return <Link href={path} prefetch asChild>{control}</Link>;
}

const styles = StyleSheet.create({
  shell: { flexShrink: 0, position: 'relative', zIndex: 30, elevation: 30, borderTopWidth: 1, borderTopColor: colors.line, backgroundColor: colors.surface, overflow: 'visible' },
  nav: { width: '100%', maxWidth: contentWidth, minHeight: bottomNavHeight, alignSelf: 'center', flexDirection: 'row', paddingHorizontal: spacing.sm, overflow: 'visible' },
  item: { position: 'relative', flex: 1, minWidth: 0, alignItems: 'center', justifyContent: 'center', gap: 4 },
  aiItem: { position: 'relative', flex: 1, minWidth: 0, alignItems: 'center', justifyContent: "flex-end", paddingBottom: 19 },
  aiButton: { position: 'absolute', top: -27, width: 58, height: 58, alignItems: 'center', justifyContent: 'center', borderWidth: 4, borderColor: colors.surface, borderRadius: 29, shadowOpacity: .18, shadowRadius: 10, shadowOffset: { width: 0, height: 3 }, elevation: 8 },
  compactNav: { minHeight: 56 },
  compactAiItem: { paddingBottom: 10 },
  compactAiButton: { top: -12, width: 42, height: 42, borderWidth: 3, borderRadius: 21, shadowOpacity: .1, shadowRadius: 5 },
  cartBadge:{position:'absolute',top:-2,right:-4,minWidth:19,height:19,borderRadius:10,alignItems:'center',justifyContent:'center',paddingHorizontal:3},
  cartCount:{fontSize:10,fontWeight:'800'},
  aiButtonOpen: { borderColor: '#FFC928' },
  aiLabel: { fontSize: 11, fontWeight: '800' },
  indicator: { position: 'absolute', bottom: 7, width: 14, height: 3, borderRadius: 2 },
  label: { color: colors.muted, fontSize: 11, fontWeight: '500' }, active: { color: colors.primaryDark, fontWeight: '800' },
});
