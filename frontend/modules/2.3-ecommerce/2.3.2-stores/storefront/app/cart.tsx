import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { Screen } from '@/components/Screen';
import { useStore } from '@/store/StoreProvider';
import { colors, radii, spacing } from '@/theme';
import {cartLineKey,cartLinePrice,variantImageUrl,cartLineAvailability} from '@/types';
import { useBrand } from '@/brand';
import { formatStoreMoney, storeCurrency } from '@/money';
import { storeCopy as t } from '@/storefront-copy';
import { ProductImage } from '@/components/ProductImage';

export default function CartPage() {
  const router = useRouter();
  const brand = useBrand();
  const { cart, catalog, setQuantity } = useStore();
  const money = (value: number) => formatStoreMoney(value, storeCurrency(catalog));
  const priceOf = cartLinePrice;
  const subtotal = cart.reduce((total, line) => total + priceOf(line) * line.quantity, 0);
  const units = cart.reduce((sum, line) => sum + line.quantity, 0);
  const stockOf = (line: typeof cart[number]) => cartLineAvailability(catalog, line);
  const invalidStock = Boolean(catalog && cart.some(line => line.quantity > stockOf(line)));
  return (
    <Screen>
      <View style={[styles.heading, styles.compactHeading]}><Text style={[styles.eyebrow,{color:brand.primaryDark}]}>{t('A SUA SELEÇÃO', 'TU SELECCIÓN')}</Text><Text style={[styles.title, styles.compactTitle]}>{t('O seu carrinho', 'Mi carrito')}</Text><Text style={styles.subtitle}>{cart.length ? t('Reveja os produtos e as quantidades antes de continuar.', 'Revisa las cantidades antes de continuar.') : t('Ainda não adicionou produtos.', 'Aún no agregaste productos.')}</Text></View>
      {!cart.length ? <View style={styles.empty}><View style={[styles.emptyIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name="bag-handle-outline" size={42} color={brand.primary} /></View><Text style={styles.emptyTitle}>{t('O seu carrinho está vazio', 'Tu carrito está esperando')}</Text><Text style={styles.emptyText}>{t('Descubra os nossos produtos e escolha os seus favoritos.', 'Explora el catálogo y agrega todo lo que necesites.')}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => router.replace('/catalog')}><Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t('Explorar produtos', 'Ver productos')}</Text></Pressable></View> :
      <View style={[styles.layout, styles.compactLayout]}>
        <View style={styles.lines}>{cart.map(line => { const { product, quantity, variant } = line; const unitPrice = priceOf(line), lineKey=cartLineKey(line); const imageUrl = variantImageUrl(line); return <View key={lineKey} style={[styles.line, styles.compactLine]}>
          <View style={styles.lineTop}><View style={[styles.thumb,{backgroundColor:brand.primarySoft}]}><ProductImage uri={imageUrl} style={styles.image} iconSize={30} /></View>
          <View style={styles.lineCopy}><Text style={styles.lineName}>{product.name}</Text>{variant?<Text style={[styles.variant,{color:brand.primaryDark}]}>{variant.label || Object.values(variant.values||{}).join(' / ')}</Text>:null}{catalog && quantity > stockOf(line) && <Text accessibilityRole="alert" style={styles.stockWarning}>{stockOf(line) > 0 ? `${t('Disponível neste local', 'Disponible en este nodo')}: ${stockOf(line)}` : t('Indisponível neste local', 'No disponible en este nodo')}</Text>}<Text style={styles.unitPrice}>{money(unitPrice)} {t('/ un.', 'c/u')}</Text></View><Pressable style={styles.removeButton} onPress={() => setQuantity(lineKey, 0)} accessibilityRole="button" accessibilityLabel={`${t('Remover', 'Eliminar')} ${product.name}`}><Ionicons name="trash-outline" size={18} color={colors.muted} /></Pressable></View>
          <View style={styles.lineBottom}><View style={styles.quantity}><Pressable style={styles.quantityButton} accessibilityRole="button" accessibilityLabel={`${t('Diminuir quantidade de', 'Disminuir cantidad de')} ${product.name}`} onPress={() => setQuantity(lineKey, quantity - 1)}><Ionicons name="remove" size={17} color={brand.primaryDark} /></Pressable><Text accessibilityLiveRegion="polite" style={styles.quantityText}>{quantity}</Text><Pressable style={styles.quantityButton} disabled={Boolean(catalog && quantity >= stockOf(line))} accessibilityRole="button" accessibilityLabel={`${t('Aumentar quantidade de', 'Aumentar cantidad de')} ${product.name}`} onPress={() => setQuantity(lineKey, quantity + 1)}><Ionicons name="add" size={17} color={brand.primaryDark} /></Pressable></View><Text style={styles.lineTotal}>{money(unitPrice * quantity)}</Text></View>
        </View>;})}</View>
        <View style={[styles.summary, styles.compactSummary]}>{invalidStock && <Text accessibilityRole="alert" style={styles.stockWarning}>{t('A disponibilidade mudou. Ajuste as quantidades ou remova os produtos indisponíveis para continuar.', 'La disponibilidad cambió. Ajusta las cantidades o elimina los productos no disponibles para continuar.')}</Text>}<Text style={styles.summaryTitle}>{t('Resumo do pedido', 'Resumen')}</Text><View style={styles.row}><Text style={styles.label}>{t('Subtotal', 'Productos')} ({units})</Text><Text style={styles.value}>{money(subtotal)}</Text></View><View style={styles.row}><Text style={styles.label}>{t('Entrega', 'Entrega')}</Text><Text style={styles.value}>{t('Calculada no próximo passo', 'Se calcula al continuar')}</Text></View><View style={styles.divider} /><View style={styles.row}><Text style={styles.totalLabel}>{t('Subtotal', 'Subtotal')}</Text><Text style={styles.total}>{money(subtotal)}</Text></View><Pressable accessibilityRole="button" disabled={!catalog || invalidStock} style={[styles.primary,{backgroundColor:brand.primary,opacity:!catalog || invalidStock ? 0.5 : 1}]} onPress={() => router.push('/checkout')}><Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t('Finalizar compra', 'Continuar con la compra')}</Text><Ionicons name="arrow-forward" size={19} color={brand.onPrimary} /></Pressable><Text style={styles.secure}>{t('A entrega será apresentada antes de confirmar. Os preços e a disponibilidade são verificados na confirmação.', 'Verás la entrega antes de confirmar. Se validarán precios y disponibilidad al confirmar.')}</Text><Pressable style={styles.continueShopping} accessibilityRole="link" onPress={() => router.push('/catalog')}><Text style={{ color: brand.primaryDark }}>{t('Continuar a comprar', 'Seguir comprando')}</Text></Pressable></View>
      </View>}
    </Screen>
  );
}

const styles = StyleSheet.create({
  compactHeading: { paddingTop: 18, paddingBottom: 16 },
  compactTitle: { fontSize: 23, lineHeight: 29, letterSpacing: -.4 },
  compactLayout: { gap: 12, padding: 10, borderRadius: 20, backgroundColor: '#F5F6F8' },
  compactLine: { padding: 12, borderWidth: 0, borderRadius: 18 },
  compactSummary: { padding: 16, borderRadius: 18, backgroundColor: '#fff' },
  continueShopping: { minHeight: 44, alignItems: 'center', justifyContent: 'center', marginTop: 8 },
  stockWarning: { color: colors.danger, fontSize: 14, lineHeight: 21, marginBottom: 16 },
  heading: { paddingTop: 30, paddingBottom: 22 }, eyebrow: { color: colors.primaryDark, fontSize: 10, fontWeight: '800', letterSpacing: 1.2 }, title: { marginTop: 6, color: '#202124', fontSize: 31, lineHeight:34,fontWeight: '800',letterSpacing:-1 }, subtitle: { marginTop: 7, color: colors.muted,fontSize:12 },
  layout: { gap: 24, alignItems: 'stretch' }, lines: { gap: 10 }, line: { padding: 14, borderWidth:1,borderColor:'#E5E7EB',borderRadius:18,backgroundColor: colors.surface },lineTop:{flexDirection:'row',alignItems:'flex-start',gap:12}, thumb: { width: 76, height: 76, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 14, backgroundColor: colors.primarySoft }, image: { width: '100%', height: '100%', resizeMode: 'cover' }, lineCopy: { flex: 1, minWidth: 0 }, lineName: { color: colors.ink, fontSize: 14, lineHeight:18,fontWeight: '800' },variant:{marginTop:4,color:colors.primaryDark,fontSize:10,fontWeight:'800'}, unitPrice: { marginTop: 4, color: colors.muted, fontSize: 13 }, removeButton: { width:44,height:44,alignItems:'center',justifyContent:'center' },lineBottom:{marginTop:12,flexDirection:'row',alignItems:'center',justifyContent:'space-between'}, quantity: { height:44,flexDirection: 'row', alignItems: 'center', borderWidth:1,borderColor:'#E5E7EB',borderRadius: radii.pill }, quantityButton: { width: 44, height: 44, alignItems: 'center', justifyContent: 'center' }, quantityText: { minWidth: 28, color: colors.ink, textAlign: 'center', fontWeight: '900' }, lineTotal: { color: colors.ink, fontSize: 16, fontWeight: '900' },
  summary: { padding: 20, borderRadius: 20, backgroundColor: '#F7F8FA' }, summaryTitle: { marginBottom: 18, color: colors.ink, fontSize: 19, fontWeight: '800' }, row: { marginBottom: 13, flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md }, label: { color: colors.muted,fontSize:12 }, value: { color: colors.ink,fontSize:12,fontWeight: '800' }, pending: { color: colors.primary, fontSize: 12, fontWeight: '800' }, divider: { height: 1, marginBottom: spacing.md, backgroundColor: colors.line }, totalLabel: { color: colors.ink, fontSize: 15, fontWeight: '800' }, total: { color: colors.ink, fontSize: 20, fontWeight: '900' }, primary: { minHeight: 52, marginTop: spacing.md, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.sm, paddingHorizontal: spacing.lg, borderRadius: 15, backgroundColor: colors.primary }, primaryText: { color: colors.surface, fontWeight: '900' }, secure: { marginTop: spacing.md, color: colors.muted, lineHeight:19,fontSize: 12, textAlign: 'center' },
  empty: { alignItems: 'center', padding: 24, borderWidth: 1, borderColor: colors.line, borderRadius: radii.lg, backgroundColor: colors.surface }, emptyIcon: { width: 86, height: 86, alignItems: 'center', justifyContent: 'center', borderRadius: 26, backgroundColor: colors.primarySoft }, emptyTitle: { marginTop: spacing.lg, color: colors.ink, fontSize: 24, fontWeight: '900' }, emptyText: { marginTop: spacing.sm, color: colors.muted },
});
