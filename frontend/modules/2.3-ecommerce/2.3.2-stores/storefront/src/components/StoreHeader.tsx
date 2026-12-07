import Ionicons from '@expo/vector-icons/Ionicons';
import { Link, usePathname, useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import {useState} from 'react';
import { colors, contentWidth, radii, spacing } from '../theme';
import { useStore } from '../store/StoreProvider';
import { HeaderMenu } from './HeaderMenu';
import { StoreWordmarkBlock } from './StoreWordmark';
import { useBrand } from '../brand';
import { startLogin } from '../auth';

export function StoreHeader() {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const compact = width < 700;
  const pathname = usePathname();
  const { catalog, cart, selectedNode, selectNode, loading, authenticated } = useStore();
  const brand = useBrand();
  const [nodesOpen,setNodesOpen]=useState(false);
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
  return (
    <View style={styles.shell}>
      <View style={styles.header}>
        {compact ? <HeaderMenu /> : <View style={styles.desktopLinks}>
          <Link href="/" asChild><Pressable><Text style={[styles.link, pathname === '/' && styles.active, pathname === '/' && { color: brand.primaryDark }]}>Inicio</Text></Pressable></Link>
          <Link href="/catalog" asChild><Pressable><Text style={[styles.link, pathname === '/catalog' && styles.active, pathname === '/catalog' && { color: brand.primaryDark }]}>Catálogo</Text></Pressable></Link>
        </View>}
        <Pressable style={[styles.brand, !compact && styles.brandWide]} onPress={() => router.push('/')} accessibilityLabel="Ir al inicio">
          <View style={styles.brandCopy}>{storeName ? <StoreWordmarkBlock name={storeName} logoUrl={logoUrl} /> : <View style={styles.nameLoading} />}</View>
        </Pressable>
        <View style={[styles.actions, compact && styles.actionsCompact]}>
          <Pressable style={[styles.cart, { backgroundColor: brand.primary }]} onPress={() => router.push('/cart')} accessibilityLabel={`Carrito con ${count} productos`}>
            <Ionicons name="bag-handle-outline" size={21} color={brand.primaryDark} />
            {count > 0 ? <View style={styles.badge}><Text style={styles.badgeText}>{count}</Text></View> : null}
          </Pressable>
          <Pressable style={styles.account} onPress={() => authenticated ? router.push('/account') : void startLogin()} accessibilityLabel={authenticated ? 'Abrir mi cuenta' : 'Iniciar sesión'}>
            <Ionicons name="person-outline" size={21} color={brand.primaryDark} />
          </Pressable>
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
          <Text style={styles.deliveryLabel}>{grocery ? 'Entregar en:' : 'Comprar en:'}</Text>
          <Text style={[styles.deliveryNode, { color: brand.primaryDark }]} numberOfLines={1}>{selectedNodeName}</Text>
          <Ionicons name="chevron-down" size={15} color={brand.primaryDark} />
        </Pressable>
        {nodesOpen ? <View style={styles.nodeMenu}><View style={styles.nodeMenuHeading}><Text style={styles.nodeMenuLabel}>Selecciona dónde comprar</Text><Text style={styles.nodeMenuCurrent}>{selectedNodeName}</Text></View>{catalog?.store.nodes.map(item => <Pressable key={item.id} style={[styles.nodeOption,item.id===selectedNode&&{backgroundColor:brand.primarySoft}]} onPress={() => switchNode(item.id)}><Text style={[styles.nodeOptionText,item.id===selectedNode&&{color:brand.primaryDark}]}>{item.name}</Text>{item.id === selectedNode ? <Ionicons name="checkmark" size={16} color={brand.primaryDark} /> : null}</Pressable>)}</View> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  shell: { position: 'relative', zIndex: 1000, elevation: 20, overflow: 'visible', backgroundColor: '#fff', borderBottomWidth: 1, borderBottomColor: '#edf0ed' },
  header: { position: 'relative', zIndex: 1001, width: '100%', maxWidth: contentWidth, minHeight: 78, alignSelf: 'center', overflow: 'visible', paddingHorizontal: spacing.md, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  brand: { position: 'absolute', left: 60, right: 94, top: 11, minHeight: 55, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7, minWidth: 0 },
  brandWide: { left: '35%', right: '35%' },
  brandCopy: { minWidth: 0, alignItems: 'center' },
  nameLoading: { width: 145, height: 16, borderRadius: 8, backgroundColor: colors.line },
  desktopLinks: { flexDirection: 'row', gap: spacing.lg },
  link: { color: colors.muted, fontSize: 14, fontWeight: '700', paddingVertical: 10 },
  active: { color: colors.primary },
  actions: { flex: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: spacing.sm },
  actionsCompact: { flexGrow: 0, flexShrink: 0, flexBasis: 'auto' },
  nodeWrap: { position: 'relative', zIndex: 1002, elevation: 21, width: '100%', maxWidth: contentWidth, alignSelf: 'center', overflow: 'visible' },
  deliveryStrip: { minHeight: 42, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingHorizontal: 12, backgroundColor: '#f4f8ea' },
  deliveryLabel: { color: '#526557', fontSize: 11, fontWeight: '700' },
  deliveryNode: { maxWidth: 220, fontSize: 11, fontWeight: '900' },
  nodeMenu:{position:'absolute',zIndex:1003,elevation:22,top:32,right:spacing.md,left:spacing.md,padding:6,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.surface,boxShadow:'0 10px 25px rgba(16,24,40,.14)'},nodeMenuHeading:{paddingHorizontal:11,paddingTop:8,paddingBottom:7,borderBottomWidth:1,borderBottomColor:colors.line},nodeMenuLabel:{color:colors.muted,fontSize:10,fontWeight:'700',textTransform:'uppercase'},nodeMenuCurrent:{marginTop:3,color:colors.ink,fontSize:12,fontWeight:'900'},nodeOption:{paddingHorizontal:11,paddingVertical:10,borderRadius:8,flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:8},nodeSelected:{backgroundColor:colors.primarySoft},nodeOptionText:{color:colors.ink,fontSize:12,fontWeight:'700'},nodeSelectedText:{color:colors.primaryDark},
  account: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 13, backgroundColor: '#f4f8ea' },
  cart: { width: 42, height: 42, alignItems: 'center', justifyContent: 'center', borderRadius: 14, backgroundColor: colors.primary },
  badge: { position: 'absolute', top: -5, right: -5, minWidth: 20, height: 20, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', borderRadius: 10, backgroundColor: colors.surface, borderWidth: 1, borderColor: '#e7ece7' },
  badgeText: { color: '#1c7032', fontSize: 10, fontWeight: '900' },
});
