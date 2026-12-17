import { CustomerPaymentReport } from '../components/CustomerPaymentReport';
import { Pagination } from '../components/Pagination';
import { orderPage, ORDERS_PAGE_SIZE } from '../order-pagination.mjs';
import Ionicons from '@expo/vector-icons/Ionicons';
import {BankTransferInstructions} from '../components/BankTransferInstructions';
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
import { storeCopy as t, storeLocale } from '../storefront-copy';
import { formatStoreMoney } from '../money';
import { orderPresentation } from '../order-presentation';
import { useBrand } from '../brand';

const ORDER_TABS = ['all', 'active', 'delivered', 'cancelled'] as const;

const money = (value: number, currency = 'USD') => formatStoreMoney(value, currency, storeLocale());


export function OrdersExperience() {
  const router = useRouter(), { authenticated, sessionLoading, catalog, locale } = useStore();
  const brand=useBrand();
  const [sessionExpired, setSessionExpired] = useState(false);
  const [orders, setOrders] = useState<CustomerOrder[] | null>(null), [error, setError] = useState('');
  const params = useLocalSearchParams<{ filter?: string; page?: string }>();
  const tab = ORDER_TABS.find(value => value === params.filter) || 'all';
  const setTab = (value: typeof tab) => router.setParams({ filter: value, page: '1' });
  const productImages = useMemo(() => Object.fromEntries((catalog?.products || []).map(product => [product.id, product.image_url])), [catalog?.products]);
  const reload = () => { setError(''); loadOrders().then(setOrders).catch(reason => { if (reason?.status === 401 || reason?.code === 'session_expired') { setSessionExpired(true); setOrders(null); } else setError(t("storefront.9716271d50003d27e082")); }); };
  useEffect(() => { if (authenticated && !sessionLoading) loadOrders().then(setOrders).catch(reason => { if (reason?.status === 401 || reason?.code === 'session_expired') { setSessionExpired(true); setOrders(null); } else setError(t("storefront.9716271d50003d27e082")); }); }, [authenticated, sessionLoading]);
  const filtered = useMemo(() => tab === 'all' ? orders || [] : (orders || []).filter(order => tab === 'delivered'
    ? order.status === 'DELIVERED'
    : tab === 'cancelled' ? order.status === 'CANCELLED' : !['DELIVERED', 'CANCELLED'].includes(order.status)), [orders, tab]);
  const paginated = useMemo(() => orderPage(filtered, params.page), [filtered, params.page]);
  const groups = useMemo(() => {
    const result: { key: string; label: string; items: CustomerOrder[] }[] = [];
    paginated.items.forEach((order: CustomerOrder) => {
      const date = new Date(order.created_at);
      const key = `${date.getFullYear()}-${date.getMonth()}`;
      let group = result.find(item => item.key === key);
      if (!group) {
        group = { key, label: date.toLocaleDateString(locale, { month: 'long', year: 'numeric' }), items: [] };
        result.push(group);
      }
      group.items.push(order);
    });
    return result;
  }, [paginated, locale]);
  const counts = useMemo(() => ({ all: (orders || []).length, active: (orders || []).filter(order => !['DELIVERED', 'CANCELLED'].includes(order.status)).length, delivered: (orders || []).filter(order => order.status === 'DELIVERED').length, cancelled: (orders || []).filter(order => order.status === 'CANCELLED').length }), [orders]);
  if (sessionLoading) return <Screen><AppLoading title={t("storefront.f8f891204d926801a8a7")} detail={t("storefront.6d82fbf420ee4d3cacce")} /></Screen>;
  return <Screen background={colors.canvas}><View style={styles.page}><Text style={[styles.eyebrow,{color:brand.primary}]}>{t("storefront.cb80ed52c4f1c50dd82a")}</Text><Text style={styles.title}>{t("storefront.3a768c80a2e1237d967c")}</Text><Text style={styles.intro}>{t("storefront.766381f71338f981b4ab")}</Text>
    {!authenticated || sessionExpired ? <LoginCard onLogin={() => void startLogin()} /> : <><View style={styles.tabs}>{ORDER_TABS.map(value => <Pressable key={value} accessibilityRole="button" accessibilityState={{ selected: tab === value }} style={[styles.tab, tab === value && { backgroundColor: brand.primary }]} onPress={() => setTab(value)}><Text style={[styles.tabText, tab === value && { color: brand.onPrimary, fontWeight: '800' }]}>{value === 'all' ? 'Todos' : value === 'active' ? t("storefront.968b9f17b1926f16afe4") : value === 'delivered' ? t("storefront.b78cdb1e6d6662d5a050") : t("storefront.d0bf45983f64f2ef7feb")}</Text>{<View style={[styles.tabCount, tab === value && styles.tabCountActive]}><Text style={[styles.tabCountText, tab === value && { color: brand.onPrimary }]}>{counts[value]}</Text></View>}</Pressable>)}</View>
      {orders === null && !error ? <OrdersSkeleton /> : null}
      {error ? <View style={styles.errorCard}><Text style={styles.error}>{error}</Text><Pressable onPress={reload}><Text style={styles.retry}>{t("storefront.b5b37d07d3d0ac49d8c1")}</Text></Pressable></View> : null}
      <View key={tab} nativeID="storefront-orders-results" style={styles.resultGroups}>{groups.map(group => <View key={group.key} style={styles.monthGroup}><Text style={styles.month}>{group.label}</Text>{group.items.map(order => <OrderHistoryCard key={order.id} order={order} productImages={productImages} onPress={() => router.push(`/order/${order.id}`)} />)}</View>)}
      {orders && filtered.length === 0 ? <View style={styles.empty}><View style={[styles.emptyIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name={tab === 'active' ? 'bag-check-outline' : 'receipt-outline'} size={32} color={brand.primary} /></View><Text style={styles.emptyTitle}>{tab === 'all' ? t("storefront.106a4c800e529cbbb30a") : tab === 'active' ? t("storefront.edc40078f3665fa428ed") : tab === 'delivered' ? t("storefront.a82241a80c00a30fb2b2") : t("storefront.5541b96b1765594f9e2e")}</Text><Text style={styles.emptyText}>{tab === 'all' || tab === 'active' ? t("storefront.f965dbfe8753fe2d5c13") : t("storefront.ba215828b83783210281")}</Text>{tab !== 'all' ? <Pressable accessibilityRole="button" style={styles.emptyAll} onPress={() => setTab('all')}><Text style={{ color: brand.primary }}>{t("storefront.8bc2b8f63fd74c89a79d")}</Text></Pressable> : <Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => router.push('/catalog')}><Text style={styles.primaryText}>{t("storefront.b80d26f7779bd6e16dba")}</Text></Pressable>}</View> : null}</View>{orders && !error && filtered.length > ORDERS_PAGE_SIZE && <Pagination page={paginated.page} pageSize={ORDERS_PAGE_SIZE} totalItems={filtered.length} onPageChange={page => router.setParams({ page: String(page) })} />}</>}
  </View></Screen>;
}

function OrderHistoryCard({ order, productImages, onPress }: { order: CustomerOrder; productImages: Record<string, string | undefined>; onPress: () => void }) {
  const brand = useBrand();
  const meta = { ...orderPresentation(order.status, order.delivery?.kind === 'PICKUP', brand.primary), soft: colors.canvas };
  const paymentState = String(order.payment?.status || '');
  const amountLabel = ['PAID', 'SUCCEEDED', 'VALIDATED', 'APPROVED'].includes(paymentState)
    ? t("storefront.13f0a8d0661509a2f484") : order.status !== 'CANCELLED' && ['PENDING_PAYMENT', 'PENDING_COLLECTION', 'PENDING_VERIFICATION'].includes(paymentState)
      ? t("storefront.ed13a69c017baa76b43e") : 'Total';
  return <Pressable style={styles.historyCard} onPress={onPress} accessibilityRole="link" accessibilityLabel={`${meta.label}, ${order.number}, ${money(Number(order.total), order.currency)}`}>
    <View style={styles.historyTop}>
      <View style={[styles.orderIcon, { backgroundColor: meta.soft }]}><Ionicons name={meta.icon} size={23} color={meta.color} /></View>
      <View style={styles.orderCopy}><Text style={[styles.historyStatus, { color: meta.color }]}>{meta.label}</Text>
        <Text style={styles.date}>{new Date(order.created_at).toLocaleDateString(storeLocale(), { day: '2-digit', month: 'short', year: 'numeric' })}</Text></View>
    </View>
    <View style={styles.thumbnails}>{order.items.slice(0, 3).map(item => <View key={item.id} style={styles.productPreview}>
      {productImages[item.product_id || ''] ? <Image source={{ uri: productImages[item.product_id || ''] }} style={styles.thumbnail} resizeMode="cover" /> : <View style={styles.thumbnailFallback}><Ionicons name="basket-outline" size={20} color={brand.primary} /></View>}
      <View style={styles.productPreviewCopy}><Text style={styles.productPreviewName} numberOfLines={2}>{item.name}</Text>
        <Text style={styles.productPreviewQuantity}>{item.quantity} {t("storefront.c6972f2e9ed2112cded4")}</Text></View>
    </View>)}{order.items.length > 3 ? <Text style={[styles.moreItemsText,{color:brand.primary}]}>+{order.items.length - 3} {t("storefront.d830c680f8ab23698ee5")}</Text> : null}</View>
    <View style={styles.historyFooter}><Text style={styles.number}>{order.number}</Text><View style={styles.historyAmount}>
      <Text style={styles.amountLabel}>{amountLabel}</Text><Text style={[styles.amount, { color: brand.primary }]}>{money(Number(order.total), order.currency)}</Text></View></View>
    <View style={styles.viewOrder}><Text style={[styles.viewOrderText, { color: brand.primary }]}>{t("storefront.c8b8c1eb0532bb4042e0")}</Text><Ionicons name="arrow-forward" size={17} color={brand.primary} /></View>
  </Pressable>;
}

export function OrderDetailExperience({ id }: { id?: string }) {
  const router = useRouter(), { authenticated, sessionLoading, catalog } = useStore();
  const brand=useBrand();
  const [sessionExpired, setSessionExpired] = useState(false);
  const [order, setOrder] = useState<CustomerOrder | null>(null), [error, setError] = useState('');
  useEffect(() => { if (authenticated && !sessionLoading && id) loadOrder(id).then(setOrder).catch(reason => { if (reason?.status === 401 || reason?.code === 'session_expired') { setSessionExpired(true); setOrder(null); } else setError(t("storefront.63c3f26c0191a33a48c0")); }); }, [authenticated, id, sessionLoading]);
  const retry = () => {
    if (!id) return;
    setOrder(null); setError('');
    loadOrder(id).then(setOrder).catch(reason => { if (reason?.status === 401 || reason?.code === 'session_expired') { setSessionExpired(true); setOrder(null); } else setError(t("storefront.63c3f26c0191a33a48c0")); });
  };
  if (sessionLoading) return <Screen><AppLoading title={t("storefront.f8f891204d926801a8a7")} detail={t("storefront.681018f8012e41bfea48")} /></Screen>;
  if (!authenticated || sessionExpired) return <Screen><View style={styles.page}><Pressable style={styles.back} onPress={() => router.back()}><Ionicons name="arrow-back" size={20} color={colors.ink} /><Text style={styles.backText}>Volver</Text></Pressable><LoginCard onLogin={() => void startLogin()} /></View></Screen>;
  if (!order && !error) return <Screen><AppLoading title="Cargando el pedido…" detail="Consultando estado, entrega y pago." /></Screen>;
  if (!order) return <Screen><View style={styles.center}><Text style={styles.error}>{error}</Text><View style={styles.errorActions}><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={retry}><Text style={styles.primaryText}>Reintentar</Text></Pressable><Pressable style={styles.secondaryButton} onPress={() => router.back()}><Text style={styles.secondaryText}>Volver a mis compras</Text></Pressable></View></View></Screen>;
  const delivery = order.delivery || {}, payment = order.payment || {};
  const pickup = delivery.kind === 'PICKUP';
  const pickupLocation = delivery.pickupLocation && typeof delivery.pickupLocation === 'object' ? delivery.pickupLocation as Record<string, unknown> : {};
  const deliveryName = pickup ? String(delivery.nodeName || delivery.methodName || t("storefront.14a6e1760ab78f650e11")) : String(delivery.label || delivery.zone || t("storefront.869bd970c6a987d00889"));
  const deliveryAddress = pickup ? pickupLocation.address : delivery.address;

  const subtotal = order.items.reduce((total, item) => total + Number(item.subtotal), 0);
  const deliveryFee = order.delivery_fee == null ? Math.max(0, Number(order.total) - subtotal) : Number(order.delivery_fee);
  return <Screen background={colors.canvas}><View style={styles.page}><Pressable accessibilityRole="link" style={styles.back} onPress={() => router.back()}><Ionicons name="arrow-back" size={20} color={brand.primary} /><Text style={styles.backText}>{t("storefront.141596156c5d8302e2d1")}</Text></Pressable>
    <CustomerPaymentReport order={order} onSaved={setOrder} />
    <OrderTracking key={order.id} order={order} pickup={pickup} />
    <View style={[styles.deliveryCard,{backgroundColor:brand.primarySoft}]}><Ionicons name={pickup ? 'storefront-outline' : 'bicycle-outline'} size={28} color={brand.primary} /><View style={styles.flex}><Text style={styles.cardLabel}>{pickup ? t("storefront.14a6e1760ab78f650e11") : t("storefront.079de13c3420a99f996d")}</Text><Text style={[styles.cardValue, { color: brand.primary }]}>{deliveryName}</Text><Text style={styles.cardHelp}>{typeof deliveryAddress === 'string' && deliveryAddress.trim() ? deliveryAddress : t("storefront.9ac7be1c5978cdcf68f2")}</Text></View></View>
    <View style={styles.infoCard}><Ionicons name="card-outline" size={23} color={brand.primaryDark} /><View style={styles.flex}><Text style={styles.cardLabel}>{t("storefront.ab82f0014ee49bcdcd02")}</Text><Text style={styles.infoValue}>{paymentLabel(payment.method, payment.name, pickup)}</Text><Text style={styles.cardHelp}>{paymentStatus(payment.status)}{payment.reference ? ` · Ref. ${payment.reference}` : ''}</Text></View></View>
    {payment.format==='bank-transfer-v2'?<BankTransferInstructions recipient={payment.recipient} orderNumber={order.number}/>:null}
    <Text style={styles.sectionTitle}>{t("storefront.0ae318f9c9a50cf8eade")}</Text><View style={styles.summary}>{order.items.map(item => <View key={item.id} style={styles.summaryRow}><Text style={styles.itemName}>{item.name} ×{item.quantity}</Text><Text style={styles.itemPrice}>{money(Number(item.subtotal), order.currency)}</Text></View>)}<View style={styles.divider} /><View style={styles.summaryRow}><Text style={styles.itemName}>Subtotal</Text><Text style={styles.itemPrice}>{money(subtotal, order.currency)}</Text></View><View style={styles.summaryRow}><Text style={styles.itemName}>Entrega</Text><Text style={styles.itemPrice}>{money(deliveryFee, order.currency)}</Text></View><View style={styles.totalRow}><Text style={styles.totalLabel}>Total</Text><Text style={[styles.total,{color:brand.primaryDark}]}>{money(Number(order.total), order.currency)}</Text></View></View>
    <OrderSupportButton phone={catalog?.store.configuration?.customerSupport?.whatsapp} number={order.number} />
  </View></Screen>;
}

function LoginCard({ onLogin }: { onLogin: () => void }) {
  const brand = useBrand();
  const router = useRouter();
  return <View style={styles.signedOutCard}>
    <View style={[styles.signedOutIcon, { backgroundColor: brand.primarySoft }]}><Ionicons name="cube-outline" size={30} color={brand.primary} /></View>
    <Text style={[styles.signedOutTitle, { color: brand.primary }]}>{t("storefront.458cebd24c2e1d851464")}</Text>
    <Text style={styles.signedOutText}>{t("storefront.41544ea2276d724e3cdf")}</Text>
    <Pressable accessibilityRole="button" style={[styles.signedOutPrimary, { backgroundColor: brand.primary }]} onPress={onLogin}>
      <Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t("storefront.9a77e736f78cb5cd76e6")}</Text><Ionicons name="arrow-forward" size={18} color={brand.onPrimary} />
    </Pressable>
    <Pressable accessibilityRole="link" style={styles.signedOutExplore} onPress={() => router.push('/catalog')}><Text style={{ color: brand.primary, fontWeight: '700' }}>{t("storefront.84b97a90a535ace7ac53")}</Text></Pressable>
  </View>;
}
function paymentLabel(value: unknown, name?: unknown, pickup = false) { return value === 'stripe' ? t("storefront.f69ba161f14a4d8b9cb2") : value === 'paypal' ? 'PayPal' : value === 'custom' && typeof name === 'string' && name ? name : value === 'mobile' ? 'Pago móvil' : value === 'transfer' ? 'Transferencia bancaria' : value === 'cash' ? (pickup ? t("storefront.d527f1ef11f5ccae65fa") : t("storefront.71bf396972928a564f43")) : value === 'pos' ? 'Punto de venta' : 'Por confirmar'; }
function paymentStatus(value: unknown) { if (value === 'PAID' || value === 'SUCCEEDED') return t("storefront.1836dc39c633171185c6"); if (value === 'PENDING_PAYMENT') return t("storefront.4986775f1db9084eea1c"); return value === 'PENDING_VERIFICATION' ? t('storefront.2a6b13512b7778678afa') : value === 'PENDING_COLLECTION' ? 'Pendiente de cobro' : value === 'VALIDATED' || value === 'APPROVED' ? t('storefront.2a666f43e325325a5cd8') : value === 'REJECTED' ? t('storefront.9e6c6b11182eb5449b2f') : String(value || 'Estado por confirmar'); }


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
