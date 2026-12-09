import { type PropsWithChildren } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useStore } from '../store/StoreProvider';
import type { StorefrontLayout } from '../storefront-layout';
import { StoreHeader } from './StoreHeader';
import { BottomNav } from './BottomNav';
import { useAssistantControls } from './Screen';

export function ComposedStoreFrame({ layout, children, background }: PropsWithChildren<{ layout: StorefrontLayout; background?: string }>) {
  const { assistantOpen, toggleAssistant } = useAssistantControls();
  const { error, loading, refreshCatalog } = useStore();
  const ink = background ?? layout.colors.background;
  return <View style={styles.shell}>
    <ScrollView style={{ backgroundColor: ink }} contentContainerStyle={styles.scroll}>
    <View style={styles.page}>
      <StoreHeader />
      {error && <Pressable style={styles.menu} disabled={loading} onPress={() => void refreshCatalog()}><Text>{error} · Tentar novamente</Text></Pressable>}
      {children}
    </View>
    </ScrollView>
    <BottomNav assistantOpen={assistantOpen} onAssistantToggle={toggleAssistant} />
  </View>;
}

const styles = StyleSheet.create({
  shell: { flex: 1 },
  scroll: { flexGrow: 1 },
  page: { width: '100%', maxWidth: 620, alignSelf: 'center', paddingBottom: 28 },
  menu: { backgroundColor: '#fff', padding: 18, gap: 18 },
});
