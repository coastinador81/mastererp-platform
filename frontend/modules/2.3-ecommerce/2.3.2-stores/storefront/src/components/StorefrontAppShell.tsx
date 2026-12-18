import { StorefrontFavicon } from './StorefrontFavicon';
import { usePathname } from 'expo-router';
import { ScrollArrows } from './ScrollArrows';
import { storefrontConfig } from '../config';
import { useEffect, useRef, type ComponentRef, type PropsWithChildren } from 'react';
import { Platform, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors } from '../theme';
import { BottomNav } from './BottomNav';
import { StoreHeader } from './StoreHeader';
import { useAssistantControls } from './Screen';

/** Shared by every store. Routes own content and scroll; chrome stays mounted. */
export function StorefrontAppShell({ children }: PropsWithChildren) {
  const { assistantOpen, toggleAssistant, checkoutBusy } = useAssistantControls();
  const pathname = usePathname();
  const productOpen = /^\/product\//.test(pathname);
  const contentRef = useRef<ComponentRef<typeof View>>(null);
  const headerRef = useRef<ComponentRef<typeof View>>(null);
  const navRef = useRef<ComponentRef<typeof View>>(null);
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    for (const ref of [headerRef, navRef]) {
      const node = ref.current as unknown as HTMLElement | null;
      if (node) node.inert = checkoutBusy;
    }
  }, [checkoutBusy]);
  return <SafeAreaView edges={['top', 'left', 'right']} style={styles.shell}>
    <StorefrontFavicon />
    <View ref={headerRef} pointerEvents={checkoutBusy ? 'none' : 'auto'} style={styles.header}><StoreHeader /></View>
    <View ref={contentRef} style={styles.content}>{children}
      {Platform.OS === 'web' && storefrontConfig.domain === 'tienda-dev.uonify.com' && !assistantOpen && !checkoutBusy && !productOpen && <ScrollArrows root={contentRef} />}
    </View>
    <View ref={navRef} pointerEvents={checkoutBusy ? 'none' : 'auto'} style={styles.navigation}><BottomNav assistantOpen={assistantOpen} onAssistantToggle={toggleAssistant} /></View>
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  shell: { flex: 1, minHeight: 0, backgroundColor: colors.surface },
  header: { flexShrink: 0, position: 'relative', zIndex: 40, elevation: 20 },
  navigation: { flexShrink: 0 },
  content: { flex: 1, minHeight: 0, minWidth: 0, position: 'relative', overflow: 'hidden' },
});
