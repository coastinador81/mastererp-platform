import Ionicons from '@expo/vector-icons/Ionicons';
import Feather from '@expo/vector-icons/Feather';
import { Link, usePathname, useRouter } from 'expo-router';
import { Image, Platform, Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import {useCallback, useRef, useState, type ComponentRef} from 'react';
import { colors, contentWidth, radii, spacing } from '../theme';
import { useStore } from '../store/StoreProvider';
import { HeaderMenu } from './HeaderMenu';
import { isTumandaitoStore, StoreWordmarkBlock } from './StoreWordmark';
import { useBrand } from '../brand';
import { useCartFeedback } from './CartFeedback';
import { resolveStorefrontLayout } from '../storefront-layout';

export function StoreHeader() {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const compact = Platform.OS === 'web' || width < 700;
  const pathname = usePathname();
  const { catalog, cart, selectedNode, selectNode, loading } = useStore();
  const previewLayout = resolveStorefrontLayout(catalog?.store.configuration?.storefrontLayout);
  const brand = useBrand();
  const { registerCartTarget } = useCartFeedback();
  const [menu, setMenu] = useState(false);
  const [nodesOpen,setNodesOpen]=useState(false);
  const [cartArrived,setCartArrived]=useState(false);
  const cartTargetRef = useRef<ComponentRef<typeof View>>(null);
  const cartArrivalTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const count = cart.reduce((total, line) => total + line.quantity, 0);
  const storeName = catalog?.store.name || '';
  const selectedNodeName = catalog?.store.nodes.find(item=>item.id===selectedNode)?.name||'Seleccionar nodo';
  const configuredLogoUrl = catalog?.store.branding?.logoUrl;
  const grocery = catalog?.store.configuration?.discovery?.profile === 'GROCERY';
  const switchNode = (id: string) => {
    const apply = () => { setNodesOpen(false); void selectNode(id); };
    // Cambiar de nodo conserva el carrito. Checkout valida disponibilidad y
    // avisa si alguna línea no existe o no tiene stock en el nodo nuevo.
    void apply();
  };
  const logoUrl = configuredLogoUrl?.startsWith('https://') ? configuredLogoUrl : '';
  const showConfiguredLogo = logoUrl && !isTumandaitoStore(storeName);
  const pulseCart = useCallback(() => {
    setCartArrived(true);
    if (cartArrivalTimer.current) clearTimeout(cartArrivalTimer.current);
    cartArrivalTimer.current = setTimeout(() => setCartArrived(false), 460);
  }, []);
  const measureCartTarget = useCallback(() => cartTargetRef.current?.measureInWindow((x, y, width, height) => registerCartTarget(
    { x, y, width, height },
    pulseCart,
    callback => cartTargetRef.current?.measureInWindow((targetX, targetY, targetWidth, targetHeight) => callback({ x: targetX, y: targetY, width: targetWidth, height: targetHeight })),
  )), [pulseCart, registerCartTarget]);
  if (previewLayout?.header === 'compact') {
    const ink = previewLayout.colors.background;
    return <View style={styles.composedShell}>
      <View style={styles.composedHeader}>
        <Pressable style={styles.composedIdentity} accessibilityRole="link" onPress={() => router.push('/')}>
          {showConfiguredLogo && <Image source={{ uri: logoUrl }} style={styles.composedLogo} resizeMode="contain" />}
          <Text numberOfLines={1} style={[styles.composedName, { color: ink }]}>{storeName}</Text>
        </Pressable>
        <Pressable style={styles.composedAction} accessibilityRole="link" accessibilityLabel="Pesquisar" hitSlop={6} onPress={() => router.push({ pathname: '/catalog', params: { search: '1' } })}><Feather name="search" size={16} color={ink} /></Pressable>
        <Pressable style={styles.composedAction} accessibilityRole="button" accessibilityLabel="Menu" accessibilityState={{ expanded: menu }} hitSlop={7} onPress={() => setMenu(value => !value)}><Feather name="menu" size={16} color={ink} /></Pressable>
        <View ref={cartTargetRef} onLayout={measureCartTarget}><Pressable accessibilityRole="link" style={[styles.composedAction, cartArrived && styles.composedCartArrived]} accessibilityLabel={`Carrinho, ${count} produtos`} hitSlop={7} onPress={() => router.push('/cart')}>
          <Feather name="shopping-cart" size={17} color={ink} />
          {count > 0 && <Text style={styles.composedCount}>{count}</Text>}
        </Pressable>
        </View>
        {previewLayout.countryMark && <Text style={[styles.composedCountry, { borderColor: ink }]}>{previewLayout.countryMark}</Text>}
      </View>
      {menu && <View style={styles.composedMenu}>
        <Pressable onPress={() => { setMenu(false); router.push('/'); }}><Text style={{ color: ink }}>Início</Text></Pressable>
        <Pressable onPress={() => { setMenu(false); router.push('/catalog'); }}><Text style={{ color: ink }}>Catálogo</Text></Pressable>
        <Pressable onPress={() => { setMenu(false); router.push('/account'); }}><Text style={{ color: ink }}>A minha conta</Text></Pressable>
        {(catalog?.store.nodes?.length ?? 0) > 1 && catalog?.store.nodes.map(node => <Pressable key={node.id} accessibilityRole="button" accessibilityState={{ selected: node.id === selectedNode }} onPress={() => { setMenu(false); switchNode(node.id); }}><Text style={{ color: ink }}>{node.name}</Text></Pressable>)}
      </View>}
    </View>;
  }
  return (
    <View style={styles.shell}>
      <View style={styles.header}>
        {compact ? <HeaderMenu /> : null}
        <Pressable style={styles.brand} onPress={() => router.push('/')} accessibilityLabel="Ir al inicio">
          {showConfiguredLogo ? <View style={styles.logoMark}><Image source={{uri:logoUrl}} style={styles.logo} resizeMode="contain" /></View> : null}
          <View style={styles.brandCopy}>{storeName ? <StoreWordmarkBlock name={storeName} /> : <View style={styles.nameLoading} />}</View>
        </Pressable>
        {compact ? null : <View style={styles.nav}>
          <Link href="/" asChild><Pressable><Text style={[styles.link, pathname === '/' && styles.active, pathname === '/' && { color: brand.primary }]}>Inicio</Text></Pressable></Link>
          <Link href="/catalog" asChild><Pressable><Text style={[styles.link, pathname === '/catalog' && styles.active, pathname === '/catalog' && { color: brand.primary }]}>Catálogo</Text></Pressable></Link>
        </View>}
        <View style={[styles.actions, compact && styles.actionsCompact]}>
          <Pressable style={[styles.actionButton, { backgroundColor: brand.primarySoft }]} onPress={() => router.push('/notifications')} accessibilityRole="link" accessibilityLabel="Notificaciones">
            <Ionicons name="notifications-outline" size={21} color={brand.primaryDark} />
          </Pressable>
          <View ref={cartTargetRef} onLayout={measureCartTarget}>
            <Pressable style={[styles.actionButton, { backgroundColor: brand.primary }, cartArrived && styles.cartArrived]} onPress={() => router.push('/cart')} accessibilityRole="link" accessibilityLabel={`Carrito con ${count} productos`}>
              <Ionicons name="cart-outline" size={21} color={brand.onPrimary} />
              {count > 0 ? <View style={[styles.badge, { backgroundColor: brand.secondary }]}><Text style={styles.badgeText}>{count}</Text></View> : null}
            </Pressable>
          </View>
        </View>
      </View>
      <View style={styles.nodeWrap}>
        <Pressable
          style={[styles.deliveryStrip, { backgroundColor: brand.primarySoft }]}
          disabled={loading || (catalog?.store.nodes?.length || 0) < 2}
          onPress={() => setNodesOpen(value => !value)}
          accessibilityLabel={`Comprar en ${selectedNodeName}`}
          accessibilityRole="button"
          accessibilityState={{ expanded: nodesOpen, disabled: loading || (catalog?.store.nodes?.length || 0) < 2 }}
        >
          <Ionicons name="location-outline" size={16} color={brand.primaryDark} />
          <Text style={styles.deliveryLabel}>{grocery ? 'Entrega en:' : 'Comprar en:'}</Text>
          <Text style={[styles.deliveryNode, { color: brand.primaryDark }]} numberOfLines={1}>{selectedNodeName}</Text>
          <Ionicons name="chevron-down" size={15} color={brand.primaryDark} />
        </Pressable>
        {nodesOpen ? <View style={styles.nodeMenu}><View style={styles.nodeMenuHeading}><Text style={styles.nodeMenuLabel}>Selecciona dónde comprar</Text><Text style={styles.nodeMenuCurrent}>{selectedNodeName}</Text></View>{catalog?.store.nodes.map(item => <Pressable key={item.id} style={[styles.nodeOption,item.id===selectedNode&&{backgroundColor:brand.primarySoft}]} onPress={() => switchNode(item.id)}><Text style={[styles.nodeOptionText,item.id===selectedNode&&{color:brand.primaryDark}]}>{item.name}</Text>{item.id === selectedNode ? <Ionicons name="checkmark" size={16} color={brand.primaryDark} /> : null}</Pressable>)}</View> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  composedShell: { width: '100%', maxWidth: contentWidth, alignSelf: 'center', backgroundColor: '#fff' },
  composedHeader: { flexDirection: 'row', alignItems: 'center', gap: 0, backgroundColor: '#fff', paddingHorizontal: 16, paddingVertical: 4, minHeight: 56 },
  composedIdentity: { flex: 1, minWidth: 0, flexDirection: 'row', alignItems: 'center', gap: 10 },
  composedLogo: { width: 40, height: 40 },
  composedName: { flexShrink: 1, fontSize: 17, fontWeight: '800' },
  composedAction: { width: 32, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  composedCartArrived: { transform: [{ scale: 1.12 }] },
  composedCount: { position: 'absolute', right: 0, top: 2, backgroundColor: '#D62828', color: '#fff', borderRadius: 7, minWidth: 12, textAlign: 'center', fontSize: 9 },
  composedCountry: { paddingLeft: 5, fontSize: 14 },
  composedMenu: { backgroundColor: '#fff', padding: 18, gap: 18 },

  shell: { position: 'relative', zIndex: 1000, elevation: 20, overflow: 'visible', backgroundColor: '#fffffff7', borderBottomWidth: 1, borderBottomColor: '#E5E7EB' },
  header: { position: 'relative', zIndex: 1001, width: '100%', maxWidth: contentWidth, minHeight: 82, alignSelf: 'center', overflow: 'visible', paddingHorizontal: spacing.md, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  brand: { position: 'absolute', left: 72, right: 72, top: 13, minHeight: 55, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7, minWidth: 0 },
  brandCopy: { minWidth: 0, alignItems: 'center' },
  mark: { width: 35, height: 35, flexShrink: 0, borderRadius: 12, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.primary },
  markLoading: { backgroundColor: colors.line },
  logoMark: { backgroundColor: colors.surface },
  logo: { width: 29, height: 29, borderRadius: 9 },
  markText: { color: colors.surface, fontSize: 17, fontWeight: '900' },
  name: { color: colors.primaryDark, fontSize: 28, lineHeight: 30, fontWeight: '900', letterSpacing: -1.5, textAlign: 'center' },
  nameLoading: { width: 145, height: 16, borderRadius: 8, backgroundColor: colors.line },
  tag: { marginTop: 1, color: '#6B7280', fontSize: 8, fontWeight: '900', letterSpacing: .7, textTransform: 'uppercase' },
  nav: { flexDirection: 'row', gap: spacing.lg },
  link: { color: colors.muted, fontSize: 14, fontWeight: '700', paddingVertical: 10 },
  active: { color: colors.primary },
  actions: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: spacing.sm },
  actionsCompact: { flexGrow: 0, flexShrink: 0, flexBasis: 'auto' },
  nodeWrap: { position: 'relative', zIndex: 1002, elevation: 21, width: '100%', maxWidth: contentWidth, alignSelf: 'center', overflow: 'visible' },
  deliveryStrip: { minHeight: 38, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 5, marginHorizontal: spacing.md, marginBottom: 8, paddingHorizontal: 10, borderRadius: 12, backgroundColor: '#EAF1F7' },
  deliveryLabel: { color: '#6B7280', fontSize: 10, fontWeight: '700' },
  deliveryNode: { maxWidth: 110, color: '#003B71', fontSize: 10, fontWeight: '900' }, deliveryTail: { color: '#6B7280', fontSize: 9, fontWeight: '600' },
  nodeMenu:{position:'absolute',zIndex:1003,elevation:22,top:32,right:spacing.md,left:spacing.md,padding:6,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.surface,boxShadow:'0 10px 25px rgba(16,24,40,.14)'},nodeMenuHeading:{paddingHorizontal:11,paddingTop:8,paddingBottom:7,borderBottomWidth:1,borderBottomColor:colors.line},nodeMenuLabel:{color:colors.muted,fontSize:10,fontWeight:'700',textTransform:'uppercase'},nodeMenuCurrent:{marginTop:3,color:colors.ink,fontSize:12,fontWeight:'900'},nodeOption:{paddingHorizontal:11,paddingVertical:10,borderRadius:8,flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:8},nodeSelected:{backgroundColor:colors.primarySoft},nodeOptionText:{color:colors.ink,fontSize:12,fontWeight:'700'},nodeSelectedText:{color:colors.primaryDark},
  actionButton: { position: 'relative', width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 20, backgroundColor: colors.primary },
  cartArrived: { transform: [{ scale: 1.28 }], borderWidth: 3, borderColor: '#FFC928', backgroundColor: '#003B71' },
  badge: { position: 'absolute', top: -5, right: -5, minWidth: 20, height: 20, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', borderRadius: 10, backgroundColor: colors.accent, borderWidth: 2, borderColor: colors.surface },
  badgeText: { color: '#003B71', fontSize: 10, fontWeight: '900' },
});
