import { createContext, type PropsWithChildren, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { SalasDesktopAccountNav } from './SalasDesktopAccountNav';
import { usePathname } from "expo-router";
import { Keyboard, Platform, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { storefrontNavHeight, contentWidth, colors, spacing } from '../theme';
import { useStore } from '../store/StoreProvider';
import { useSalasDesktop } from '../useSalasDesktop';
import { storefrontConfig } from '../config';
import { storefrontFeatures } from '../storefront-features.mjs';
import { ShoppingAssistant } from './ShoppingAssistant';
import { CartFeedbackProvider } from './CartFeedback';

type AssistantPromptRequest = { id: number; prompt: string };
type AssistantControls = { checkoutBusy: boolean; setCheckoutBusy: (busy: boolean) => void; openAssistant: (prompt?: string) => void; assistantOpen: boolean; toggleAssistant: () => void };
const ScreenAssistantContext = createContext<AssistantControls>({ checkoutBusy: false, setCheckoutBusy: () => {}, openAssistant: () => {}, assistantOpen: false, toggleAssistant: () => {} });

export function useScreenAssistant() {
  return useContext(ScreenAssistantContext).openAssistant;
}

export function useAssistantControls() {
  return useContext(ScreenAssistantContext);
}

export function StoreAssistantHost({ children }: PropsWithChildren) {
  const pathname = usePathname();
  const assistantEnabled = storefrontFeatures(storefrontConfig.domain).assistantEnabled;
  const insets = useSafeAreaInsets();
  const [keyboardInset, setKeyboardInset] = useState(0);
  useEffect(() => {
    if (Platform.OS === 'web') {
      const viewport = window.visualViewport;
      if (!viewport) return;
      const update = () => setKeyboardInset(Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop));
      const frame = requestAnimationFrame(update);
      viewport.addEventListener('resize', update);
      viewport.addEventListener('scroll', update);
      return () => {
        cancelAnimationFrame(frame);
        viewport.removeEventListener('resize', update);
        viewport.removeEventListener('scroll', update);
      };
    }
    const show = Keyboard.addListener('keyboardDidShow', event => setKeyboardInset(event.endCoordinates.height));
    const hide = Keyboard.addListener('keyboardDidHide', () => setKeyboardInset(0));
    return () => { show.remove(); hide.remove(); };
  }, []);
  const [assistantPath, setAssistantPath] = useState(pathname);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantPrompt, setAssistantPrompt] = useState<AssistantPromptRequest>();
  const [checkoutBusy, updateCheckoutBusy] = useState(false);
  const checkoutBusyRef = useRef(false);
  const setCheckoutBusy = useCallback((busy: boolean) => {
    checkoutBusyRef.current = busy;
    updateCheckoutBusy(busy);
    if (busy) setAssistantOpen(false);
  }, []);
  const promptRequestId = useRef(0);
  const productDetailOpen = /^\/product\//.test(pathname);
  if (assistantPath !== pathname) {
    const wasProductRoute = /^\/product\//.test(assistantPath);
    setAssistantPath(pathname);
    if (!productDetailOpen && !wasProductRoute) setAssistantOpen(false);
  }
  const openAssistant = useCallback((prompt?: string) => {
    if (!assistantEnabled || checkoutBusyRef.current) return;
    if (prompt) {
      promptRequestId.current += 1;
      setAssistantPrompt({ id: promptRequestId.current, prompt });
    }
    setAssistantOpen(true);
  }, [assistantEnabled]);
  const toggleAssistant = useCallback(() => { if (assistantEnabled && !checkoutBusyRef.current) setAssistantOpen(open => !open); }, [assistantEnabled]);
  return <CartFeedbackProvider>
    <ScreenAssistantContext.Provider value={{ openAssistant, assistantOpen, toggleAssistant, checkoutBusy, setCheckoutBusy }}>
      {children}
      {assistantEnabled && <View pointerEvents="box-none" style={[styles.globalAssistantLayer, storefrontConfig.domain === "tienda-dev.uonify.com" && { paddingHorizontal: 4 }, productDetailOpen && styles.globalAssistantBehindProduct, { top: insets.top + 8, bottom: Math.max(storefrontNavHeight(storefrontConfig.domain) + insets.bottom, keyboardInset + 8) }]}>
        {assistantOpen && !productDetailOpen ? <Pressable style={styles.assistantBackdrop} onPress={() => setAssistantOpen(false)} accessibilityRole="button" accessibilityLabel="Cerrar asistente y ver la tienda" /> : null}
        <ShoppingAssistant expanded={assistantOpen} dockWithProduct={productDetailOpen && assistantOpen} onExpandedChange={setAssistantOpen} promptRequest={assistantPrompt} />
      </View>}
    </ScreenAssistantContext.Provider>
  </CartFeedbackProvider>;
}

export function Screen({ children, scroll = true, background }: PropsWithChildren<{ scroll?: boolean; background?: string }>) {
  const { catalog, error, loading, refreshCatalog } = useStore();
  const desktop = useSalasDesktop();
  const pathname = usePathname();
  const accountArea = /^\/(account|profile|orders|order|addresses|payment-methods|notifications|security|privacy|help|points)(\/|$)/.test(pathname);
  const content = <View nativeID="storefront-page" style={[styles.content, desktop && { maxWidth: 1200, paddingHorizontal: 28 }, desktop && accountArea && { flexDirection: 'row', alignItems: 'flex-start', gap: 30 }]}>{desktop && accountArea ? <><SalasDesktopAccountNav /><View nativeID="salas-desktop-account-content" style={{ flex: 1, minWidth: 0, paddingBottom: 40 }}>{children}</View></> : children}</View>;
  return (
    <View style={[styles.safe, background ? { backgroundColor: background } : undefined]}>
      {catalog && error ? <View style={styles.offline}><Text style={styles.offlineText}>{error}</Text><Pressable disabled={loading} onPress={() => void refreshCatalog()} accessibilityRole="button"><Text style={styles.retry}>{loading ? 'Actualizando…' : 'Reintentar'}</Text></Pressable></View> : null}
      {scroll ? <ScrollView style={styles.scrollViewport} contentContainerStyle={styles.scroll}>{content}</ScrollView> : content}
    </View>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, minHeight: 0, backgroundColor: colors.surface },
  scrollViewport: { flex: 1, minHeight: 0 },
  scroll: { flexGrow: 1, paddingBottom: spacing.xl },
  content: { width: '100%', maxWidth: contentWidth, alignSelf: 'center', paddingHorizontal: spacing.md },
  globalAssistantLayer: { position: 'absolute', top: 0, left: 0, right: 0, zIndex: 100, elevation: 100, justifyContent: 'flex-end', alignItems: 'center', paddingHorizontal: 10 },
  globalAssistantBehindProduct: { zIndex: 45, elevation: 45 },
  assistantBackdrop: { ...StyleSheet.absoluteFill, backgroundColor: 'rgba(18, 28, 22, 0.38)' },
  offline: { width: '100%', maxWidth: contentWidth, minHeight: 48, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.md, paddingVertical: spacing.sm, backgroundColor: '#fff7ed', borderBottomWidth: 1, borderBottomColor: '#fed7aa' },
  offlineText: { flex: 1, color: '#D62828', fontSize: 11, lineHeight: 16 },
  retry: { color: '#D62828', fontSize: 11, fontWeight: '900' },
});
