import Ionicons from '@expo/vector-icons/Ionicons';
import { useEffect, useMemo, useState } from 'react';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';
import { loadOrder, loadOrders } from '../api';
import { startLogin } from '../auth';
import { OrdersSkeleton } from '../components/StorefrontSkeleton';
import { OrderSupportButton } from '../components/OrderSupportButton';
import { OrderTracking } from '../components/OrderTracking';
import { AppLoading } from '../components/AppLoading';
import { Screen } from '../components/Screen';
import { useStore } from '../store/StoreProvider';
import { colors, radii, spacing } from '../theme';
import type { CustomerOrder } from '../types';
import { storeCopy as t, isPortugueseStore } from '../storefront-copy';
import { formatStoreMoney } from '../money';
import { useBrand } from '../brand';

const ORDER_TABS = ['all', 'active', 'delivered', 'cancelled'] as const;

const STATUS: Record<string, { label: string; step: number; icon: keyof typeof Ionicons.glyphMap; color: string; soft: string }> = {
  PENDING: { label: t('Recebido', 'Nuevo'), step: 0, icon: 'receipt-outline', color: '#003B71', soft: '#F7F8FA' },
  CONFIRMED: { label: 'Confirmado', step: 1, icon: 'checkmark-circle-outline', color: '#003B71', soft: '#F7F8FA' },
  PREPARING: { label: t('Em preparação', 'Preparando'), step: 2, icon: 'time-outline', color: '#003B71', soft: '#F7F8FA' },
  PREPARED: { label: t('Pronto', 'Listo'), step: 3, icon: 'checkmark-done-outline', color: colors.success, soft: colors.primarySoft },
  READY: { label: t('Pronto', 'Listo'), step: 3, icon: 'checkmark-done-outline', color: colors.success, soft: colors.primarySoft },
  OUT_FOR_DELIVERY: { label: t('Em distribuição', 'En ruta'), step: 4, icon: 'bicycle-outline', color: '#003B71', soft: '#F7F8FA' },
  DELIVERED: { label: t('Entregue', 'Entregado'), step: 5, icon: 'checkmark-circle-outline', color: colors.primary, soft: colors.primarySoft },
  CANCELLED: { label: t('Cancelado', 'Cancelado'), step: -1, icon: 'close-circle-outline', color: colors.danger, soft: '#fef2f2' },
};
const locale = isPortugueseStore ? 'pt-PT' : 'es-VE';
const money = (value: number, currency = 'USD') => formatStoreMoney(value, currency, locale);
const statusOf = (value: string) => STATUS[value] || { label: value, step: -1, icon: 'ellipse-outline' as const, color: colors.muted, soft: colors.canvas };

export function OrdersExperience() {
  const router = useRouter(), { authenticated, sessionLoading, catalog } = useStore();
  const brand=useBrand();
  const [orders, setOrders] = useState<CustomerOrder[] | null>(null), [error, setError] = useState('');
  const params = useLocalSearchParams<{ filter?: string }>();
  const tab = ORDER_TABS.find(value => value === params.filter) || 'all';
  const setTab = (value: typeof tab) => router.setParams({ filter: value });
  const productImages = useMemo(() => Object.fromEntries((catalog?.products || []).map(product => [product.id, product.image_url])), [catalog?.products]);
  const reload = () => { setError(''); loadOrders().then(setOrders).catch(() => setError('No pudimos cargar tus pedidos.')); };
  useEffect(() => { if (authenticated && !sessionLoading) loadOrders().then(setOrders).catch(() => setError('No pudimos cargar tus pedidos.')); }, [authenticated, sessionLoading]);
  const filtered = useMemo(() => tab === 'all' ? orders || [] : (orders || []).filter(order => tab === 'delivered'
    ? order.status === 'DELIVERED'
    : tab === 'cancelled' ? order.status === 'CANCELLED' : !['DELIVERED', 'CANCELLED'].includes(order.status)), [orders, tab]);
  const groups = useMemo(() => {
    const result: { key: string; label: string; items: CustomerOrder[] }[] = [];
    filtered.forEach(order => {
      const date = new Date(order.created_at);
      const key = `${date.getFullYear()}-${date.getMonth()}`;
      let group = result.find(item => item.key === key);
      if (!group) {
        group = { key, label: date.toLocaleDateString(locale, { month: 'long', year: date.getFullYear() === new Date().getFullYear() ? undefined : 'numeric' }), items: [] };
        result.push(group);
      }
      group.items.push(order);
    });
    return result;
  }, [filtered]);
  const counts = useMemo(() => ({ all: (orders || []).length, active: (orders || []).filter(order => !['DELIVERED', 'CANCELLED'].includes(order.status)).length, delivered: (orders || []).filter(order => order.status === 'DELIVERED').length, cancelled: (orders || []).filter(order => order.status === 'CANCELLED').length }), [orders]);
  if (sessionLoading) return <Screen><AppLoading title="Recuperando tu sesión…" detail="Estamos preparando tus compras." /></Screen>;
  return <Screen background={colors.canvas}><View style={styles.page}><Text style={[styles.eyebrow,{color:brand.primary}]}>{t('AS SUAS ENCOMENDAS', 'TUS PEDIDOS')}</Text><Text style={styles.title}>{t('As minhas compras', 'Mis compras')}</Text><Text style={styles.intro}>{t('Consulta o estado das tuas compras e encomendas anteriores.', 'Consulta el estado de tus compras y revisa pedidos anteriores.')}</Text>
    {!authenticated ? <LoginCard onLogin={() => void startLogin()} /> : <><View style={styles.tabs}>{ORDER_TABS.map(value => <Pressable key={value} accessibilityRole="button" accessibilityState={{ selected: tab === value }} style={[styles.tab, tab === value && { backgroundColor: brand.primary }]} onPress={() => setTab(value)}><Text style={[styles.tabText, tab === value && { color: brand.onPrimary, fontWeight: '800' }]}>{value === 'all' ? 'Todos' : value === 'active' ? t('Em curso', 'En curso') : value === 'delivered' ? t('Entregues', 'Entregados') : t('Cancelados', 'Cancelados')}</Text>{<View style={[styles.tabCount, tab === value && styles.tabCountActive]}><Text style={[styles.tabCountText, tab === value && { color: brand.onPrimary }]}>{counts[value]}</Text></View>}</Pressable>)}</View>
      {orders === null && !error ? <OrdersSkeleton /> : null}
      {error ? <View style={styles.errorCard}><Text style={styles.error}>{error}</Text><Pressable onPress={reload}><Text style={styles.retry}>{t('Tentar novamente', 'Intentar de nuevo')}</Text></Pressable></View> : null}
      <View key={tab} nativeID="storefront-orders-results" style={styles.resultGroups}>{groups.map(group => <View key={group.key} style={styles.monthGroup}><Text style={styles.month}>{group.label}</Text>{group.items.map(order => <OrderHistoryCard key={order.id} order={order} productImages={productImages} onPress={() => router.push(`/order/${order.id}`)} />)}</View>)}
      {orders && filtered.length === 0 ? <View style={styles.empty}><View style={[styles.emptyIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name={tab === 'active' ? 'bag-check-outline' : 'receipt-outline'} size={32} color={brand.primary} /></View><Text style={styles.emptyTitle}>{tab === 'all' ? t('Ainda não tens encomendas', 'Aún no tienes pedidos') : tab === 'active' ? t('Não tens encomendas em curso', 'No tienes pedidos en curso') : tab === 'delivered' ? t('Ainda não tens encomendas entregues', 'Aún no tienes pedidos entregados') : t('Não tens encomendas canceladas', 'No tienes pedidos cancelados')}</Text><Text style={styles.emptyText}>{tab === 'all' || tab === 'active' ? t('Quando fizeres uma compra, poderás acompanhar o pedido aqui.', 'Cuando hagas una compra, podrás seguir cada paso desde aquí.') : t('As encomendas aparecerão aqui quando tiverem este estado.', 'Tus pedidos aparecerán aquí cuando cambien a este estado.')}</Text>{tab !== 'all' ? <Pressable accessibilityRole="button" style={styles.emptyAll} onPress={() => setTab('all')}><Text style={{ color: brand.primary }}>{t('Ver todas', 'Ver todos')}</Text></Pressable> : <Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => router.push('/catalog')}><Text style={styles.primaryText}>{t('Explorar produtos', 'Explorar productos')}</Text></Pressable>}</View> : null}</View></>}
  </View></Screen>;
}

function OrderHistoryCard({ order, productImages, onPress }: { order: CustomerOrder; productImages: Record<string, string | undefined>; onPress: () => void }) {
  const brand = useBrand();
  const meta = { ...statusOf(order.status), ...(order.status !== 'CANCELLED' ? { color: brand.primary, soft: brand.primarySoft } : {}) };
  const paymentState = String(order.payment?.status || '');
  const amountLabel = ['PAID', 'SUCCEEDED', 'VALIDATED', 'APPROVED'].includes(paymentState)
    ? t('Total pago', 'Total pagado') : order.status !== 'CANCELLED' && ['PENDING_PAYMENT', 'PENDING_COLLECTION', 'PENDING_VERIFICATION'].includes(paymentState)
      ? t('Total pendente', 'Total pendiente') : 'Total';
  return <Pressable style={styles.historyCard} onPress={onPress} accessibilityRole="link" accessibilityLabel={`${meta.label}, ${order.number}, ${money(Number(order.total), order.currency)}`}>
    <View style={styles.historyTop}>
      <View style={[styles.orderIcon, { backgroundColor: meta.soft }]}><Ionicons name={meta.icon} size={23} color={meta.color} /></View>
      <View style={styles.orderCopy}><Text style={[styles.historyStatus, { color: meta.color }]}>{meta.label}</Text>
        <Text style={styles.date}>{new Date(order.created_at).toLocaleDateString(locale, { day: '2-digit', month: 'short', year: 'numeric' })}</Text></View>
    </View>
    <View style={styles.thumbnails}>{order.items.slice(0, 3).map(item => <View key={item.id} style={styles.productPreview}>
      {productImages[item.product_id || ''] ? <Image source={{ uri: productImages[item.product_id || ''] }} style={styles.thumbnail} resizeMode="cover" /> : <View style={styles.thumbnailFallback}><Ionicons name="basket-outline" size={20} color={brand.primary} /></View>}
      <View style={styles.productPreviewCopy}><Text style={styles.productPreviewName} numberOfLines={2}>{item.name}</Text>
        <Text style={styles.productPreviewQuantity}>{item.quantity} {t('un.', 'un.')}</Text></View>
    </View>)}{order.items.length > 3 ? <Text style={[styles.moreItemsText,{color:brand.primary}]}>+{order.items.length - 3} {t('produtos', 'productos')}</Text> : null}</View>
    <View style={styles.historyFooter}><Text style={styles.number}>{order.number}</Text><View style={styles.historyAmount}>
      <Text style={styles.amountLabel}>{amountLabel}</Text><Text style={[styles.amount, { color: brand.primary }]}>{money(Number(order.total), order.currency)}</Text></View></View>
    <View style={styles.viewOrder}><Text style={[styles.viewOrderText, { color: brand.primary }]}>{t('Ver encomenda', 'Ver pedido')}</Text><Ionicons name="arrow-forward" size={17} color={brand.primary} /></View>
  </Pressable>;
}

export function OrderDetailExperience({ id }: { id?: string }) {
  const router = useRouter(), { authenticated, sessionLoading, catalog } = useStore();
  const brand=useBrand();
  const [order, setOrder] = useState<CustomerOrder | null>(null), [error, setError] = useState('');
  useEffect(() => { if (authenticated && !sessionLoading && id) loadOrder(id).then(setOrder).catch(() => setError('No pudimos abrir este pedido.')); }, [authenticated, id, sessionLoading]);
  const retry = () => {
    if (!id) return;
    setOrder(null); setError('');
    loadOrder(id).then(setOrder).catch(() => setError('No pudimos abrir este pedido.'));
  };
  if (sessionLoading) return <Screen><AppLoading title="Recuperando tu sesión…" detail="Estamos protegiendo los datos de tu pedido." /></Screen>;
  if (!authenticated) return <Screen><View style={styles.page}><Pressable style={styles.back} onPress={() => router.back()}><Ionicons name="arrow-back" size={20} color={colors.ink} /><Text style={styles.backText}>Volver</Text></Pressable><LoginCard onLogin={() => void startLogin()} /></View></Screen>;
  if (!order && !error) return <Screen><AppLoading title="Cargando el pedido…" detail="Consultando estado, entrega y pago." /></Screen>;
  if (!order) return <Screen><View style={styles.center}><Text style={styles.error}>{error}</Text><View style={styles.errorActions}><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={retry}><Text style={styles.primaryText}>Reintentar</Text></Pressable><Pressable style={styles.secondaryButton} onPress={() => router.back()}><Text style={styles.secondaryText}>Volver a mis compras</Text></Pressable></View></View></Screen>;
  const delivery = order.delivery || {}, payment = order.payment || {};
  const pickup = delivery.kind === 'PICKUP';
  const pickupLocation = delivery.pickupLocation && typeof delivery.pickupLocation === 'object' ? delivery.pickupLocation as Record<string, unknown> : {};
  const deliveryName = pickup ? String(delivery.nodeName || delivery.methodName || t('Levantamento em loja', 'Retiro en tienda')) : String(delivery.label || delivery.zone || t('Entrega ao domicílio', 'Entrega a domicilio'));
  const deliveryAddress = pickup ? pickupLocation.address : delivery.address;

  const subtotal = order.items.reduce((total, item) => total + Number(item.subtotal), 0);
  const deliveryFee = order.delivery_fee == null ? Math.max(0, Number(order.total) - subtotal) : Number(order.delivery_fee);
  return <Screen background={colors.canvas}><View style={styles.page}><Pressable accessibilityRole="link" style={styles.back} onPress={() => router.back()}><Ionicons name="arrow-back" size={20} color={brand.primary} /><Text style={styles.backText}>{t('Detalhes da encomenda', 'Detalle del pedido')}</Text></Pressable>
    <OrderTracking key={order.id} order={order} pickup={pickup} />
    <View style={[styles.deliveryCard,{backgroundColor:brand.primarySoft}]}><Ionicons name={pickup ? 'storefront-outline' : 'bicycle-outline'} size={28} color={brand.primary} /><View style={styles.flex}><Text style={styles.cardLabel}>{pickup ? t('Levantamento em loja', 'Retiro en tienda') : t('Entrega', 'Entrega')}</Text><Text style={[styles.cardValue, { color: brand.primary }]}>{deliveryName}</Text><Text style={styles.cardHelp}>{typeof deliveryAddress === 'string' && deliveryAddress.trim() ? deliveryAddress : t('Morada não disponível neste pedido.', 'Dirección no disponible en este pedido.')}</Text></View></View>
    <View style={styles.infoCard}><Ionicons name="card-outline" size={23} color={brand.primaryDark} /><View style={styles.flex}><Text style={styles.cardLabel}>{t('Pagamento', 'Pago')}</Text><Text style={styles.infoValue}>{paymentLabel(payment.method, payment.name, pickup)}</Text><Text style={styles.cardHelp}>{paymentStatus(payment.status)}{payment.reference ? ` · Ref. ${payment.reference}` : ''}</Text></View></View>
    <Text style={styles.sectionTitle}>{t('Resumo da compra', 'Resumen de tu compra')}</Text><View style={styles.summary}>{order.items.map(item => <View key={item.id} style={styles.summaryRow}><Text style={styles.itemName}>{item.name} ×{item.quantity}</Text><Text style={styles.itemPrice}>{money(Number(item.subtotal), order.currency)}</Text></View>)}<View style={styles.divider} /><View style={styles.summaryRow}><Text style={styles.itemName}>Subtotal</Text><Text style={styles.itemPrice}>{money(subtotal, order.currency)}</Text></View><View style={styles.summaryRow}><Text style={styles.itemName}>Entrega</Text><Text style={styles.itemPrice}>{money(deliveryFee, order.currency)}</Text></View><View style={styles.totalRow}><Text style={styles.totalLabel}>Total</Text><Text style={[styles.total,{color:brand.primaryDark}]}>{money(Number(order.total), order.currency)}</Text></View></View>
    <OrderSupportButton phone={catalog?.store.configuration?.customerSupport?.whatsapp} number={order.number} />
  </View></Screen>;
}

function LoginCard({ onLogin }: { onLogin: () => void }) {
  const brand = useBrand();
  const router = useRouter();
  return <View style={styles.signedOutCard}>
    <View style={[styles.signedOutIcon, { backgroundColor: brand.primarySoft }]}><Ionicons name="cube-outline" size={30} color={brand.primary} /></View>
    <Text style={[styles.signedOutTitle, { color: brand.primary }]}>{t('As suas compras, sempre consigo.', 'Tus compras, siempre contigo.')}</Text>
    <Text style={styles.signedOutText}>{t('Inicie sessão para consultar o histórico e acompanhar as suas encomendas.', 'Inicia sesión para consultar el historial y seguir tus pedidos.')}</Text>
    <Pressable accessibilityRole="button" style={[styles.signedOutPrimary, { backgroundColor: brand.primary }]} onPress={onLogin}>
      <Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t('Iniciar sessão', 'Iniciar sesión')}</Text><Ionicons name="arrow-forward" size={18} color={brand.onPrimary} />
    </Pressable>
    <Pressable accessibilityRole="link" style={styles.signedOutExplore} onPress={() => router.push('/catalog')}><Text style={{ color: brand.primary, fontWeight: '700' }}>{t('Continuar a explorar', 'Seguir explorando')}</Text></Pressable>
  </View>;
}
function paymentLabel(value: unknown, name?: unknown, pickup = false) { return value === 'stripe' ? t('Pagamento com Stripe', 'Pago con Stripe') : value === 'paypal' ? 'PayPal' : value === 'custom' && typeof name === 'string' && name ? name : value === 'mobile' ? 'Pago móvil' : value === 'transfer' ? 'Transferencia bancaria' : value === 'cash' ? (pickup ? t('Pagamento na recolha', 'Pago al recoger') : t('Pagamento na entrega', 'Pago al recibir')) : value === 'pos' ? 'Punto de venta' : 'Por confirmar'; }
function paymentStatus(value: unknown) { if (value === 'PAID' || value === 'SUCCEEDED') return t('Pagamento confirmado', 'Pago confirmado'); if (value === 'PENDING_PAYMENT') return t('Pagamento pendente', 'Pago pendiente'); return value === 'PENDING_VERIFICATION' ? 'En espera de validación de Finanzas' : value === 'PENDING_COLLECTION' ? 'Pendiente de cobro' : value === 'VALIDATED' || value === 'APPROVED' ? 'Pago validado por Finanzas' : value === 'REJECTED' ? 'Pago rechazado por Finanzas' : String(value || 'Estado por confirmar'); }


const styles = StyleSheet.create({
  resultGroups: { gap: 16 },
  emptyAll: { minHeight: 44, justifyContent: 'center', paddingHorizontal: 16, borderWidth: 1, borderColor: colors.line, borderRadius: 22, marginTop: 12 },
  historyFooter: { paddingHorizontal: 16, paddingBottom: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  historyAmount: { alignItems: 'flex-end', gap: 3 },
  amountLabel: { fontSize: 11, color: colors.muted },
  signedOutCard: { padding: 18, borderRadius: 20, backgroundColor: colors.surface, alignItems: 'center', gap: 12 },
  signedOutIcon: { width: 64, height: 64, borderRadius: 20, alignItems: 'center', justifyContent: 'center' },
  signedOutTitle: { maxWidth: 280, fontSize: 20, lineHeight: 27, fontWeight: '800', textAlign: 'center' },
  signedOutText: { fontSize: 13, lineHeight: 20, textAlign: 'center', color: colors.muted },
  signedOutPrimary: { width: '100%', minHeight: 46, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 12 },
  signedOutExplore: { minHeight: 44, justifyContent: 'center', alignItems: 'center' },
  page:{width:'100%',maxWidth:760,alignSelf:'center',paddingTop:24,paddingBottom:40,gap:spacing.md},eyebrow:{color:colors.primary,fontSize:11,fontWeight:'900',letterSpacing:1.2},title:{color:colors.ink,fontSize:25,fontWeight:'900'},intro:{marginTop:-8,color:colors.muted,fontSize:13,lineHeight:19},tabs:{flexDirection:'row',flexWrap:'wrap',gap:6},tab:{minHeight:44,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:6,paddingHorizontal:10,borderRadius:999,borderWidth:1,borderColor:colors.line,backgroundColor:colors.surface},tabActive:{backgroundColor:colors.ink},tabText:{color:colors.ink,fontSize:11,fontWeight:'800'},tabTextActive:{color:colors.surface},tabCount:{minWidth:20,height:20,alignItems:'center',justifyContent:'center',paddingHorizontal:5,borderRadius:10,backgroundColor:colors.line},tabCountActive:{backgroundColor:'#ffffff24'},tabCountText:{color:colors.muted,fontSize:9,fontWeight:'900'},tabCountTextActive:{color:colors.surface},monthGroup:{gap:12},month:{marginTop:5,color:colors.ink,fontSize:20,fontWeight:'900',textTransform:'capitalize'},historyCard:{overflow:'hidden',borderWidth:1,borderColor:colors.line,borderRadius:22,backgroundColor:colors.surface},historyTop:{flexDirection:'row',alignItems:'center',gap:12,padding:16},orderIcon:{width:48,height:48,alignItems:'center',justifyContent:'center',borderRadius:15},orderCopy:{flex:1,gap:5},orderTop:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:8},storeName:{flex:1,color:colors.ink,fontSize:16,fontWeight:'900'},number:{color:colors.muted,fontSize:10,fontWeight:'700'},amount:{color:colors.ink,fontSize:19,fontWeight:'900'},orderMeta:{flexDirection:'row',flexWrap:'wrap',alignItems:'center',gap:8},historyStatus:{fontSize:15,fontWeight:'900'},date:{color:colors.muted,fontSize:12},thumbnails:{gap:8,paddingHorizontal:16,paddingBottom:14},productPreview:{minHeight:58,flexDirection:'row',alignItems:'center',gap:10},productPreviewCopy:{flex:1},productPreviewName:{color:colors.ink,fontSize:14,fontWeight:'800',lineHeight:17},productPreviewQuantity:{marginTop:2,color:colors.muted,fontSize:10},thumbnail:{width:48,height:48,borderRadius:14,backgroundColor:colors.canvas},thumbnailFallback:{width:48,height:48,alignItems:'center',justifyContent:'center',borderRadius:14,backgroundColor:colors.canvas},moreItemsText:{color:colors.primaryDark,fontSize:11,fontWeight:'900'},viewOrder:{minHeight:50,flexDirection:'row',alignItems:'center',justifyContent:'center',gap:6,backgroundColor:colors.canvas},viewOrderText:{color:colors.ink,fontSize:13,fontWeight:'900'},errorCard:{padding:spacing.md,borderRadius:radii.md,backgroundColor:'#fef2f2'},error:{color:colors.danger,textAlign:'center'},retry:{marginTop:6,color:colors.primaryDark,fontWeight:'900',textAlign:'center'},empty:{alignItems:'center',padding:32,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},emptyIcon:{width:64,height:64,alignItems:'center',justifyContent:'center',borderRadius:20,backgroundColor:colors.primarySoft},emptyTitle:{marginTop:spacing.lg,color:colors.ink,fontSize:21,fontWeight:'900',textAlign:'center'},emptyText:{marginTop:spacing.sm,color:colors.muted,lineHeight:21,textAlign:'center'},primary:{minHeight:50,marginTop:spacing.md,alignItems:'center',justifyContent:'center',paddingHorizontal:spacing.lg,borderRadius:radii.md,backgroundColor:colors.primary},primaryText:{color:colors.surface,fontWeight:'900'},secondaryButton:{minHeight:50,alignItems:'center',justifyContent:'center',paddingHorizontal:spacing.lg,borderWidth:1,borderColor:colors.line,borderRadius:radii.md,backgroundColor:colors.surface},secondaryText:{color:colors.ink,fontWeight:'800'},errorActions:{width:'100%',maxWidth:320,gap:spacing.sm},loginGroup:{gap:8},login:{padding:18,borderRadius:radii.lg,backgroundColor:colors.navy},loginIcon:{width:56,height:56,alignItems:'center',justifyContent:'center',borderRadius:16,backgroundColor:'#FFC92833'},loginTitle:{marginTop:12,color:colors.surface,fontSize:23,fontWeight:'900'},loginText:{marginTop:spacing.sm,color:'#c0cfdb',lineHeight:21},loginButton:{alignSelf:'flex-start',minHeight:48,marginTop:spacing.lg,flexDirection:'row',alignItems:'center',gap:8,paddingHorizontal:18,borderRadius:radii.md,backgroundColor:colors.primary},center:{minHeight:360,alignItems:'center',justifyContent:'center',gap:spacing.md},back:{alignSelf:'flex-start',minHeight:40,flexDirection:'row',alignItems:'center',gap:7},backText:{color:colors.ink,fontWeight:'800'},detailHero:{flexDirection:'row',alignItems:'center',gap:13,padding:spacing.md,borderRadius:radii.lg,backgroundColor:colors.surface},detailIcon:{width:50,height:50,alignItems:'center',justifyContent:'center',borderRadius:16},detailDate:{marginTop:8,color:colors.muted,fontSize:12,lineHeight:18},orderNumberTop:{color:colors.muted,fontSize:12,fontWeight:'800'},detailStatus:{marginTop:2,fontSize:23,fontWeight:'900'},detailHelp:{marginTop:3,color:colors.muted,fontSize:12,lineHeight:18},progress:{gap:8,position:'relative',paddingVertical:8,paddingHorizontal:12},progressLine:{position:'absolute',top:25,bottom:25,left:25,width:2,backgroundColor:colors.line},progressStep:{minHeight:36,flexDirection:'row',alignItems:'center',gap:12},dot:{width:28,height:28,alignItems:'center',justifyContent:'center',borderRadius:14,backgroundColor:'#d1d5db'},dotActive:{backgroundColor:colors.primary},stepLabel:{color:colors.muted,fontSize:13,lineHeight:19},stepLabelActive:{color:colors.ink,fontWeight:'800'},deliveryCard:{minHeight:88,flexDirection:'row',alignItems:'center',gap:spacing.md,padding:spacing.md,borderRadius:radii.lg,backgroundColor:colors.primarySoft},infoCard:{flexDirection:'row',alignItems:'center',gap:12,padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface},flex:{flex:1},cardLabel:{color:colors.ink,fontSize:12,fontWeight:'800'},cardValue:{marginTop:2,color:colors.ink,fontSize:15,fontWeight:'900'},infoValue:{marginTop:2,color:colors.ink,fontSize:15,fontWeight:'900'},cardHelp:{marginTop:4,color:colors.muted,fontSize:11,lineHeight:16},sectionTitle:{marginTop:spacing.sm,color:colors.ink,fontSize:17,fontWeight:'900'},summary:{padding:spacing.md,borderWidth:1,borderColor:colors.line,borderRadius:radii.lg,backgroundColor:colors.surface,gap:10},summaryRow:{flexDirection:'row',justifyContent:'space-between',gap:12},itemName:{flex:1,color:colors.text,fontSize:12},itemPrice:{color:colors.ink,fontSize:12,fontWeight:'800'},divider:{height:1,backgroundColor:colors.line},totalRow:{flexDirection:'row',justifyContent:'space-between',paddingTop:4},totalLabel:{color:colors.ink,fontSize:15,fontWeight:'900'},total:{color:colors.primaryDark,fontSize:17,fontWeight:'900'},orderNumber:{color:colors.muted,fontSize:10,textAlign:'center'},
});
