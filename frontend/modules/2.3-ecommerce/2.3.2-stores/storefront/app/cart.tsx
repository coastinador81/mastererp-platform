import Ionicons from '@expo/vector-icons/Ionicons';
import { useRouter } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SwipeToRemoveCartLine } from '@/components/SwipeToRemoveCartLine';
import { Screen } from '@/components/Screen';
import { useStore } from '@/store/StoreProvider';
import { colors, radii, spacing } from '@/theme';
import {cartLineKey,cartLinePrice,variantImageUrl,cartLineAvailability} from '@/types';
import { useBrand } from '@/brand';
import { formatStoreMoney, storeCurrency } from '@/money';
import { storeCopy as t } from '@/storefront-copy';
import { ProductImage } from '@/components/ProductImage';
import { isTumandaitoStore } from '@/components/StoreWordmark';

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
      <View style={[styles.heading, styles.compactHeading]}><Text style={[styles.eyebrow,{color:brand.primaryDark}]}>{t("storefront.a7eb9d6946f8a6c2c92c")}</Text><Text style={[styles.title, styles.compactTitle]}>{t("storefront.22ba0b4b23c3591ed069")}</Text><Text style={styles.subtitle}>{cart.length ? t("storefront.186a0e35c08a19e7ca42") : t("storefront.353aa9a5821654d1ece9")}</Text></View>
      {!cart.length ? <View style={styles.empty}><View style={[styles.emptyIcon,{backgroundColor:brand.primarySoft}]}><Ionicons name="bag-handle-outline" size={42} color={brand.primary} /></View><Text style={styles.emptyTitle}>{t("storefront.6c2c574a8fce97b0a120")}</Text><Text style={styles.emptyText}>{t("storefront.d89c254b3435c9bd7088")}</Text><Pressable style={[styles.primary,{backgroundColor:brand.primary}]} onPress={() => router.replace('/catalog')}><Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t("storefront.7bc0e2f03c3fd208cf62")}</Text></Pressable></View> :
      <View style={[styles.layout, styles.compactLayout]}>
        <View style={styles.lines}>{cart.map(line => {
          const {product, quantity, variant} = line;
          const unitPrice = priceOf(line), lineKey = cartLineKey(line), imageUrl = variantImageUrl(line);
          return <SwipeToRemoveCartLine key={lineKey} onRemove={()=>setQuantity(lineKey,0)} onQuantitySwipe={delta=>{
            if(delta>0 && catalog && quantity>=stockOf(line))return false;
            if(delta<0 && quantity<=1)return false;
            setQuantity(lineKey,Math.max(1,quantity+delta));
            return true;
          }}><View style={[styles.line, styles.compactLine]}>
            <View style={styles.lineTop}>
              <View style={[styles.thumb,{backgroundColor:brand.primarySoft}]}><ProductImage uri={imageUrl} style={styles.image} iconSize={30} /></View>
              <View style={styles.lineCopy}>
                <Text style={styles.lineName}>{product.name}</Text>
                {variant ? <Text style={[styles.variant,{color:brand.primaryDark}]}>{variant.label || Object.values(variant.values||{}).join(' / ')}</Text> : null}
                {catalog && quantity > stockOf(line) && <Text accessibilityRole="alert" style={styles.stockWarning}>{stockOf(line)>0 ? `${t("storefront.3249d769afa98e70c768")}: ${stockOf(line)}` : t("storefront.eb3fa03f1de04833e921")}</Text>}
            <View style={styles.priceQuantityRow}>
              <Text style={[styles.unitPrice,{color:isTumandaitoStore(catalog?.store.name || '') ? '#0057C2' : brand.primary}]}>{money(unitPrice)} {t("storefront.b998213fe752f017c906")}</Text>
              <View style={styles.quantity}>
                <Pressable style={styles.quantityButton} accessibilityRole="button" accessibilityLabel={`${t("storefront.6afe48e231b98b9b8f81")} ${product.name}`} onPress={()=>setQuantity(lineKey,quantity-1)}><Ionicons name="remove" size={14} color={brand.primaryDark} /></Pressable>
                <Text accessibilityLiveRegion="polite" style={styles.quantityText}>{quantity}</Text>
                <Pressable style={styles.quantityButton} disabled={Boolean(catalog && quantity>=stockOf(line))} accessibilityRole="button" accessibilityLabel={`${t("storefront.88d1a376810400fd8f0a")} ${product.name}`} onPress={()=>setQuantity(lineKey,quantity+1)}><Ionicons name="add" size={14} color={brand.primaryDark} /></Pressable>
              </View>
            </View>
              </View>
              <Pressable style={styles.removeButton} hitSlop={8} onPress={()=>setQuantity(lineKey,0)} accessibilityRole="button" accessibilityLabel={`${t("storefront.c0fd6113ada59a8cdff3")} ${product.name}`}><Ionicons name="trash-outline" size={13} color="#FFFFFF" /></Pressable>
            </View>
          </View></SwipeToRemoveCartLine>;
        })}</View>
        <View style={[styles.summary, styles.compactSummary]}>{invalidStock && <Text accessibilityRole="alert" style={styles.stockWarning}>{t("storefront.039f3b1c47a15ae6befd")}</Text>}<Text style={styles.summaryTitle}>{t("storefront.50ab16fbbd1956ddeca4")}</Text><View style={styles.row}><Text style={styles.label}>{t("storefront.e69ffe20675eaa035353")} ({units})</Text><Text style={styles.value}>{money(subtotal)}</Text></View><View style={styles.row}><Text style={styles.label}>{t("storefront.67bd4ed510b2c95a6bda")}</Text><Text style={styles.value}>{t("storefront.7b423dbd1fe82a28d3a2")}</Text></View><View style={styles.divider} /><View style={styles.row}><Text style={styles.totalLabel}>{t("storefront.818db53ee9a0663322ed")}</Text><Text style={styles.total}>{money(subtotal)}</Text></View><Pressable accessibilityRole="button" disabled={!catalog || invalidStock} style={[styles.primary,{backgroundColor:brand.primary,opacity:!catalog || invalidStock ? 0.5 : 1}]} onPress={() => router.push('/checkout')}><Text style={[styles.primaryText, { color: brand.onPrimary }]}>{t("storefront.f8ba800599c829da0ba3")}</Text><Ionicons name="arrow-forward" size={19} color={brand.onPrimary} /></Pressable><Text style={styles.secure}>{t("storefront.2055dce50720ce35f555")}</Text><Pressable style={styles.continueShopping} accessibilityRole="link" onPress={() => router.push('/catalog')}><Text style={{ color: brand.primaryDark }}>{t("storefront.d74a39f2ef8deaf28b6c")}</Text></Pressable></View>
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
  layout: { gap: 24, alignItems: 'stretch' }, lines: { gap: 10 }, line: { padding: 14, borderWidth:1,borderColor:'#E5E7EB',borderRadius:18,backgroundColor: colors.surface },lineTop:{flexDirection:'row',alignItems:'flex-start',gap:12}, thumb: { width: 76, height: 76, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 14, backgroundColor: colors.primarySoft }, image: { width: '100%', height: '100%', resizeMode: 'cover' }, lineCopy: { flex:1,minWidth:0 }, lineName: { color: colors.ink, fontSize: 14, lineHeight:18,fontWeight: '800' },variant:{marginTop:4,color:colors.primaryDark,fontSize:10,fontWeight:'800'}, unitPrice: { fontSize:13,fontWeight:'700' }, removeButton: { width:28,height:28,alignItems:'center',justifyContent:'center',borderWidth:1,borderColor:'#C90000',borderRadius:7,backgroundColor:'#E00000' },priceQuantityRow:{marginTop:4,minHeight:28,flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:8,marginRight:-40}, quantity: { height:26,flexDirection:'row',alignItems:'center',borderWidth:1,borderColor:'#E5E7EB',borderRadius:radii.pill,backgroundColor:'#FAFBFC' }, quantityButton: { width: 26, height: 26, alignItems: 'center', justifyContent: 'center' }, quantityText: { minWidth:22,color:colors.ink,textAlign:'center',fontSize:12,fontWeight:'500' },
  summary: { padding: 20, borderRadius: 20, backgroundColor: '#F7F8FA' }, summaryTitle: { marginBottom: 18, color: colors.ink, fontSize: 19, fontWeight: '800' }, row: { marginBottom: 13, flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md }, label: { color: colors.muted,fontSize:12 }, value: { color: colors.ink,fontSize:12,fontWeight: '800' }, pending: { color: colors.primary, fontSize: 12, fontWeight: '800' }, divider: { height: 1, marginBottom: spacing.md, backgroundColor: colors.line }, totalLabel: { color: colors.ink, fontSize: 15, fontWeight: '800' }, total: { color: colors.ink, fontSize: 20, fontWeight: '900' }, primary: { minHeight: 52, marginTop: spacing.md, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.sm, paddingHorizontal: spacing.lg, borderRadius: 15, backgroundColor: colors.primary }, primaryText: { color: colors.surface, fontWeight: '900' }, secure: { marginTop: spacing.md, color: colors.muted, lineHeight:19,fontSize: 12, textAlign: 'center' },
  empty: { alignItems: 'center', padding: 24, borderWidth: 1, borderColor: colors.line, borderRadius: radii.lg, backgroundColor: colors.surface }, emptyIcon: { width: 86, height: 86, alignItems: 'center', justifyContent: 'center', borderRadius: 26, backgroundColor: colors.primarySoft }, emptyTitle: { marginTop: spacing.lg, color: colors.ink, fontSize: 24, fontWeight: '900' }, emptyText: { marginTop: spacing.sm, color: colors.muted },
});
