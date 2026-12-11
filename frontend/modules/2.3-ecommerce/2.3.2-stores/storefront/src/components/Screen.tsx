import { createContext, type PropsWithChildren, useCallback, useContext, useRef, useState } from 'react';
import { usePathname } from "expo-router";
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { contentWidth, colors, spacing } from '../theme';
import { StoreHeader } from './StoreHeader';
import { BottomNav } from './BottomNav';
import { useStore } from '../store/StoreProvider';
import { ShoppingAssistant } from './ShoppingAssistant';
import { CartFeedbackProvider } from './CartFeedback';

type AssistantPromptRequest = { id: number; prompt: string };
type AssistantControls = { openAssistant: (prompt?: string) => void; assistantOpen: boolean; toggleAssistant: () => void };
const ScreenAssistantContext = createContext<AssistantControls>({ openAssistant: () => {}, assistantOpen: false, toggleAssistant: () => {} });

export function useScreenAssistant() {
  return useContext(ScreenAssistantContext).openAssistant;
}

export function useAssistantControls() {
  return useContext(ScreenAssistantContext);
}

export function StoreAssistantHost({ children }: PropsWithChildren) {
  const pathname = usePathname();
  const [assistantPath, setAssistantPath] = useState(pathname);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantPrompt, setAssistantPrompt] = useState<AssistantPromptRequest>();
  const promptRequestId = useRef(0);
  if (assistantPath !== pathname) {
    setAssistantPath(pathname);
    setAssistantOpen(false);
  }
  const openAssistant = useCallback((prompt?: string) => {
    if (prompt) {
      promptRequestId.current += 1;
      setAssistantPrompt({ id: promptRequestId.current, prompt });
    }
    setAssistantOpen(true);
  }, []);
  const toggleAssistant = useCallback(() => setAssistantOpen(open => !open), []);
  return <CartFeedbackProvider>
    <ScreenAssistantContext.Provider value={{ openAssistant, assistantOpen, toggleAssistant }}>
      {children}
      <View pointerEvents="box-none" style={styles.globalAssistantLayer}>
        {assistantOpen ? <Pressable style={styles.assistantBackdrop} onPress={() => setAssistantOpen(false)} accessibilityRole="button" accessibilityLabel="Cerrar asistente y ver la tienda" /> : null}
        <ShoppingAssistant expanded={assistantOpen} onExpandedChange={setAssistantOpen} promptRequest={assistantPrompt} />
      </View>
    </ScreenAssistantContext.Provider>
  </CartFeedbackProvider>;
}

export function Screen({ children, scroll = true }: PropsWithChildren<{ scroll?: boolean }>) {
  const { catalog, error, loading, refreshCatalog } = useStore();
  const { assistantOpen, toggleAssistant } = useAssistantControls();
  const content = <View style={styles.content}>{children}</View>;
  return (
    <SafeAreaView style={styles.safe}>
      <StoreHeader />
      {catalog && error ? <View style={styles.offline}><Text style={styles.offlineText}>{error}</Text><Pressable disabled={loading} onPress={() => void refreshCatalog()} accessibilityRole="button"><Text style={styles.retry}>{loading ? 'Actualizando…' : 'Reintentar'}</Text></Pressable></View> : null}
      {scroll ? <ScrollView contentContainerStyle={styles.scroll}>{content}</ScrollView> : content}
      <BottomNav assistantOpen={assistantOpen} onAssistantToggle={toggleAssistant} />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.surface },
  scroll: { flexGrow: 1, paddingBottom: 96 },
  content: { width: '100%', maxWidth: contentWidth, alignSelf: 'center', paddingHorizontal: spacing.md },
  globalAssistantLayer: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 72, zIndex: 100, elevation: 100, justifyContent: 'flex-end', alignItems: 'center', paddingHorizontal: 22 },
  assistantBackdrop: { ...StyleSheet.absoluteFillObject, backgroundColor: 'rgba(18, 28, 22, 0.38)' },
  offline: { width: '100%', maxWidth: contentWidth, minHeight: 48, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.md, paddingVertical: spacing.sm, backgroundColor: '#fff7ed', borderBottomWidth: 1, borderBottomColor: '#fed7aa' },
  offlineText: { flex: 1, color: '#D62828', fontSize: 11, lineHeight: 16 },
  retry: { color: '#D62828', fontSize: 11, fontWeight: '900' },
});
