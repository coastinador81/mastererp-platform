import { createContext, type PropsWithChildren, useCallback, useContext, useRef, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { contentWidth, colors, spacing } from '../theme';
import { StoreHeader } from './StoreHeader';
import { BottomNav } from './BottomNav';
import { useStore } from '../store/StoreProvider';
import { ShoppingAssistant } from './ShoppingAssistant';
import { CartFeedbackProvider } from './CartFeedback';

type AssistantPromptRequest = { id: number; prompt: string };
const ScreenAssistantContext = createContext<(prompt: string) => void>(() => {});

export function useScreenAssistant() {
  return useContext(ScreenAssistantContext);
}

export function Screen({ children, scroll = true }: PropsWithChildren<{ scroll?: boolean }>) {
  const { catalog, error, loading, refreshCatalog } = useStore();
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantPrompt, setAssistantPrompt] = useState<AssistantPromptRequest>();
  const promptRequestId = useRef(0);
  const openAssistant = useCallback((prompt: string) => {
    promptRequestId.current += 1;
    setAssistantPrompt({ id: promptRequestId.current, prompt });
    setAssistantOpen(true);
  }, []);
  const content = <ScreenAssistantContext.Provider value={openAssistant}><View style={styles.content}>{children}</View></ScreenAssistantContext.Provider>;
  return (
    <SafeAreaView style={styles.safe}>
      <CartFeedbackProvider>
        <StoreHeader />
        {catalog && error ? <View style={styles.offline}><Text style={styles.offlineText}>{error}</Text><Pressable disabled={loading} onPress={() => void refreshCatalog()} accessibilityRole="button"><Text style={styles.retry}>{loading ? 'Actualizando…' : 'Reintentar'}</Text></Pressable></View> : null}
        {scroll ? <ScrollView contentContainerStyle={styles.scroll}>{content}</ScrollView> : content}
        <View pointerEvents="box-none" style={styles.floatingLayer}><ShoppingAssistant expanded={assistantOpen} onExpandedChange={setAssistantOpen} promptRequest={assistantPrompt} /></View>
        <BottomNav assistantOpen={assistantOpen} onAssistantToggle={() => setAssistantOpen(open => !open)} />
      </CartFeedbackProvider>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.surface },
  scroll: { flexGrow: 1, paddingBottom: 96 },
  content: { width: '100%', maxWidth: contentWidth, alignSelf: 'center', paddingHorizontal: spacing.md },
  floatingLayer: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 76, zIndex: 20, elevation: 20, justifyContent: 'flex-end', alignItems: 'center', paddingHorizontal: 0 },
  offline: { width: '100%', maxWidth: contentWidth, minHeight: 48, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.md, paddingVertical: spacing.sm, backgroundColor: '#fff7ed', borderBottomWidth: 1, borderBottomColor: '#fed7aa' },
  offlineText: { flex: 1, color: '#9a3412', fontSize: 11, lineHeight: 16 },
  retry: { color: '#9a3412', fontSize: 11, fontWeight: '900' },
});
