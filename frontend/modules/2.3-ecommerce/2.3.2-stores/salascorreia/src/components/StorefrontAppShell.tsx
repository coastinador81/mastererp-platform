import { StorefrontFavicon } from './StorefrontFavicon';
import { usePathname, useGlobalSearchParams } from 'expo-router';
import { useFloorEdgeSwipe } from './useFloorEdgeSwipe';
import { shoppingFloors } from './ShoppingFloors';
import { DemoCommerceHeader, demoCommerces } from './DemoCommerce';
import { ScrollArrows } from './ScrollArrows';
import { storefrontConfig } from '../config';
import { useEffect, useRef, type ComponentRef, type PropsWithChildren } from 'react';
import { Platform, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors } from '../theme';
import { BottomNav } from './BottomNav';
import { SalasDesktopHeader } from './SalasDesktopHeader';
import { useSalasDesktop } from '../useSalasDesktop';
import { StoreHeader } from './StoreHeader';
import { useAssistantControls } from './Screen';

/** Shared by every store. Routes own content and scroll; chrome stays mounted. */
export function StorefrontAppShell({ children }: PropsWithChildren) {
  const { assistantOpen, toggleAssistant, checkoutBusy } = useAssistantControls();
  const pathname = usePathname();
  const desktop = useSalasDesktop();
  const { pasillo, nivel } = useGlobalSearchParams<{pasillo?: string;nivel?: string}>();
  const demoCommerce = Platform.OS === 'web' && pathname === '/' && storefrontConfig.domain === 'tienda-dev.uonify.com' && process.env.EXPO_PUBLIC_STOREFRONT_AISLES_PREVIEW === 'true' ? demoCommerces.find(item => item.id === pasillo) : undefined;
  const foodFloor = !demoCommerce && pathname === '/' && (!pasillo || pasillo === 'principal') && storefrontConfig.domain === 'tienda-dev.uonify.com' && process.env.EXPO_PUBLIC_STOREFRONT_AISLES_PREVIEW === 'true' ? shoppingFloors.find(floor => floor.id === nivel && floor.id.startsWith('sotano')) : undefined;
  const productOpen = /^\/product\//.test(pathname);
  const contentRef = useRef<ComponentRef<typeof View>>(null);
  const headerRef = useRef<ComponentRef<typeof View>>(null);
  const navRef = useRef<ComponentRef<typeof View>>(null);
  useFloorEdgeSwipe(Platform.OS === 'web' && pathname === '/' && (!pasillo || pasillo === 'principal') && !assistantOpen && !checkoutBusy && storefrontConfig.domain === 'tienda-dev.uonify.com' && process.env.EXPO_PUBLIC_STOREFRONT_AISLES_PREVIEW === 'true', nivel, headerRef, contentRef, navRef);
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    for (const ref of [headerRef, navRef]) {
      const node = ref.current as unknown as HTMLElement | null;
      if (node) node.inert = checkoutBusy;
    }
  }, [checkoutBusy]);
  return <SafeAreaView edges={['top', 'left', 'right']} style={styles.shell}>
    <StorefrontFavicon />
    <View ref={headerRef} pointerEvents={checkoutBusy ? 'none' : 'auto'} style={styles.header}>{demoCommerce ? <DemoCommerceHeader id={demoCommerce.id} /> : foodFloor ? <View style={{padding:20,backgroundColor:"#fff8ee"}}><Text style={{fontSize:22,color:"#794729"}}>{foodFloor.shop}</Text><Text style={{fontSize:11,color:"#794729"}}>{foodFloor.name} · Comercio de muestra</Text></View> : desktop ? <SalasDesktopHeader /> : <StoreHeader />}</View>
    <View ref={contentRef} style={styles.content}>{children}
      {Platform.OS === 'web' && storefrontConfig.domain === 'tienda-dev.uonify.com' && !assistantOpen && !checkoutBusy && !productOpen && <ScrollArrows root={contentRef} />}
    </View>
    {!desktop && !demoCommerce && !foodFloor && <View ref={navRef} pointerEvents={checkoutBusy ? 'none' : 'auto'} style={styles.navigation}><BottomNav assistantOpen={assistantOpen} onAssistantToggle={toggleAssistant} /></View>}
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  shell: { flex: 1, minHeight: 0, backgroundColor: colors.surface },
  header: { flexShrink: 0, position: 'relative', zIndex: 40, elevation: 20 },
  navigation: { flexShrink: 0 },
  content: { flex: 1, minHeight: 0, minWidth: 0, position: 'relative', overflow: 'hidden' },
});
