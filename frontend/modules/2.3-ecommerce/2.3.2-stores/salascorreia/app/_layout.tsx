import { useEffect, type PropsWithChildren } from 'react';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { Platform, StyleSheet, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { StoreProvider, useStore } from '@/store/StoreProvider';
import { StorefrontSkeleton } from '@/components/StorefrontSkeleton';
import { StorefrontAppShell } from '@/components/StorefrontAppShell';
import { StoreAssistantHost } from '@/components/Screen';
import { colors, contentWidth, motion } from '@/theme';
import { useBrand } from '@/brand';
import { useReducedMotion } from '@/components/useReducedMotion';
import { useDesktopTypography } from '@/components/useDesktopTypography';
import { useSalasDesktop } from '@/useSalasDesktop';
import { storefrontConfig } from '@/config';
import '../src/storefront-theme.css';

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <StoreProvider>
        <StatusBar style="dark" />
        <StorefrontViewport><StorefrontContent /></StorefrontViewport>
      </StoreProvider>
    </SafeAreaProvider>
  );
}

function StorefrontViewport({ children }: PropsWithChildren) {
  const desktop = useSalasDesktop();
  useDesktopTypography(desktop);
  return <View style={styles.viewport}><View nativeID={desktop ? 'salas-desktop-root' : 'storefront-mobile-root'} style={[styles.appShell, desktop && { maxWidth: '100%', shadowOpacity: 0 }]}>{children}</View></View>;
}

function StorefrontContent() {
  const { secondary } = useBrand();
  const reducedMotion = useReducedMotion();
  const { catalog, loading, locale } = useStore();
  const storeName = catalog?.store.name?.trim();
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const previous = document.documentElement.lang;
    document.documentElement.lang = locale;
    return () => { document.documentElement.lang = previous; };
  }, [locale]);
  useEffect(() => {
    if (Platform.OS !== 'web' || typeof document === 'undefined') return;
    const root = document.documentElement;
    const previous = root.style.getPropertyValue('--storefront-scroll-thumb');
    root.style.setProperty('--storefront-scroll-thumb', secondary);
    return () => {
      if (previous) root.style.setProperty('--storefront-scroll-thumb', previous);
      else root.style.removeProperty('--storefront-scroll-thumb');
    };
  }, [secondary]);
  useEffect(() => {
    if (Platform.OS === 'web' && typeof document !== 'undefined' && storeName) {
      document.title = storeName;
    }
  }, [storeName]);
  if (!catalog && loading) return <StorefrontSkeleton />;
  return <StoreAssistantHost>
    <StorefrontAppShell>
    <Stack screenOptions={{ headerShown: false, animation: reducedMotion ? 'none' : 'fade', animationDuration: motion.route, contentStyle: { backgroundColor: colors.surface } }}>
      {['profile', 'addresses', 'payment-methods', 'notifications', 'security', 'privacy', 'help'].map(name => <Stack.Screen key={name} name={name} options={{ animation: reducedMotion ? 'none' : 'slide_from_right', animationDuration: motion.account }} />)}
      <Stack.Screen name="order/[id]" options={{ animation: reducedMotion ? 'none' : 'slide_from_right', animationDuration: motion.orderDetail }} />
      <Stack.Screen name="product/[id]" options={{ presentation: 'transparentModal', animation: reducedMotion || storefrontConfig.domain === 'salascorreia.pt' ? 'none' : 'slide_from_bottom', animationDuration: motion.product, contentStyle: { backgroundColor: 'transparent' } }} />
    </Stack>
    </StorefrontAppShell>
  </StoreAssistantHost>;
}

const styles = StyleSheet.create({
  viewport: {
    flex: 1,
    minHeight: 0,
    alignItems: 'center',
    backgroundColor: Platform.OS === 'web' ? colors.canvas : colors.surface,
  },
  appShell: {
    flex: 1,
    minHeight: 0,
    width: '100%',
    maxWidth: contentWidth,
    position: 'relative',
    backgroundColor: colors.surface,
    ...Platform.select({
      web: {
        maxWidth: contentWidth,
        shadowColor: '#202124',
        shadowOpacity: 0.12,
        shadowRadius: 18,
        shadowOffset: { width: 0, height: 0 },
      },
      default: {},
    }),
  },
});
