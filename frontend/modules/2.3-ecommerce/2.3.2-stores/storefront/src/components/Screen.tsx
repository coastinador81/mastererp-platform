import { type PropsWithChildren } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { contentWidth, colors, spacing } from '../theme';
import { StoreHeader } from './StoreHeader';
import { BottomNav } from './BottomNav';
import { useStore } from '../store/StoreProvider';

export function Screen({ children, scroll = true }: PropsWithChildren<{ scroll?: boolean }>) {
  const { catalog, error, loading, refreshCatalog } = useStore();
  const content = <View style={styles.content}>{children}</View>;
  return (
    <SafeAreaView style={styles.safe}>
      <StoreHeader />
      {catalog && error ? <View style={styles.offline}><Text style={styles.offlineText}>Mostramos la última información disponible. No pudimos actualizar precios y existencias.</Text><Pressable disabled={loading} onPress={() => void refreshCatalog()} accessibilityRole="button"><Text style={styles.retry}>{loading ? 'Actualizando…' : 'Reintentar'}</Text></Pressable></View> : null}
      {scroll ? <ScrollView contentContainerStyle={styles.scroll}>{content}</ScrollView> : content}
      <BottomNav />
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.surface },
  scroll: { flexGrow: 1, paddingBottom: 96 },
  content: { width: '100%', maxWidth: contentWidth, alignSelf: 'center', paddingHorizontal: spacing.md },
  offline: { width: '100%', maxWidth: contentWidth, minHeight: 48, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.md, paddingVertical: spacing.sm, backgroundColor: '#fff7ed', borderBottomWidth: 1, borderBottomColor: '#fed7aa' },
  offlineText: { flex: 1, color: '#9a3412', fontSize: 11, lineHeight: 16 },
  retry: { color: '#9a3412', fontSize: 11, fontWeight: '900' },
});
