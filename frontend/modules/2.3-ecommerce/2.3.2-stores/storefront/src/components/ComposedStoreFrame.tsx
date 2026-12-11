import { type PropsWithChildren } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { contentWidth } from '../theme';
import { useStore } from '../store/StoreProvider';
import type { StorefrontLayout } from '../storefront-layout';

export function ComposedStoreFrame({ layout, children, background }: PropsWithChildren<{ layout: StorefrontLayout; background?: string }>) {
  const { error, loading, refreshCatalog } = useStore();
  const ink = background ?? layout.colors.background;
  return <View style={[styles.shell, { backgroundColor: ink }]}>
    <ScrollView nativeID="storefront-main-scroll" directionalLockEnabled style={styles.scrollViewport} contentContainerStyle={styles.scroll}>
    <View nativeID="storefront-page" style={styles.page}>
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
