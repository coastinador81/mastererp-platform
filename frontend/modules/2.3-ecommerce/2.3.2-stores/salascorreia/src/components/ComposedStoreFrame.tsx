import { type PropsWithChildren } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSalasDesktop } from '../useSalasDesktop';
import { useBrand } from '../brand';
import { contentWidth } from '../theme';
import { useStore } from '../store/StoreProvider';
import type { StorefrontLayout } from '../storefront-layout';

export function ComposedStoreFrame({ children, background }: PropsWithChildren<{ layout: StorefrontLayout; background?: string }>) {
  const { error, loading, refreshCatalog } = useStore();
  const desktop = useSalasDesktop();
  const { primary } = useBrand();
  const ink = background ?? primary;
  return <View style={[styles.shell, { backgroundColor: ink }]}>
    <ScrollView nativeID="storefront-main-scroll" directionalLockEnabled style={styles.scrollViewport} contentContainerStyle={styles.scroll}>
    <View nativeID="storefront-page" style={[styles.page, desktop && { maxWidth: 1200, paddingHorizontal: 28 }]}>
      {error && <Pressable style={styles.menu} disabled={loading} onPress={() => void refreshCatalog()}><Text>{error} · Tentar novamente</Text></Pressable>}
      {children}
    </View>
    </ScrollView>
  </View>;
}

const styles = StyleSheet.create({
  shell: { flex: 1, minHeight: 0 },
  scrollViewport: { flex: 1, minHeight: 0 },
  scroll: { flexGrow: 1 },
  page: { width: '100%', maxWidth: contentWidth, alignSelf: 'center', paddingBottom: 28 },
  menu: { backgroundColor: '#fff', padding: 18, gap: 18 },
});
