import Ionicons from '@expo/vector-icons/Ionicons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';
import { Screen } from '@/components/Screen';
import { useStore } from '@/store/StoreProvider';
import { productPresentation } from '@/presentation-groups';
import { isStandalonePresentation } from '@/standalone-presentations';
import { cartLinePrice, saleAvailability, saleUnitLabel, variantImageUrl, type Product, type ProductVariant } from '@/types';
import { colors, radii, spacing } from '@/theme';
import { useBrand } from '@/brand';
import { formatStoreMoney, storeCurrency } from '@/money';

function variantOptions(products: Product[]) {
  const choices = products.flatMap(product => {
    const attributes = product.attributes?._catalog;
    const groupLabel = productPresentation(product)?.label;
    const variants = attributes?.variants ?? [];
    const option = (variant?: ProductVariant) => {
      const label = (variant?.label || groupLabel || variant?.sku || product.name).trim();
      const unit = variant || attributes?.original_presentation;
      return {id: product.id + ':' + (variant?.key || ''), product, variant, unit, label};
    };
    const active = variants.filter(variant => variant.active !== false).map(option);
    return !variants.length || attributes?.original_presentation ? [option(), ...active] : active;
  });
  const counts = new Map<string, number>();
  for (const choice of choices) counts.set(choice.label, (counts.get(choice.label) || 0) + 1);
  return choices.map(choice => ({
    ...choice,
    label: counts.get(choice.label) === 1 ? choice.label : choice.label + ' · ' + (choice.unit?.sku || choice.product.name),
  }));
}

export default function ProductPage() {
  const { id, presentation } = useLocalSearchParams<{ id: string; presentation?: string }>();
  const router = useRouter();
  const brand = useBrand();
  const { catalog, add } = useStore();
  const money = (value: number) => formatStoreMoney(value, storeCurrency(catalog));
  const [quantity, setQuantity] = useState(1);
  const [selection, setSelection] = useState({entryId: '', optionId: ''});
  const entry = catalog?.products.find(item => item.id === id);
  const group = entry && productPresentation(entry);
  const ownOptions = variantOptions(entry ? [entry] : []);
  const standalone = presentation ? ownOptions.find(option => option.variant && option.variant.key === presentation && isStandalonePresentation(option.variant)) : undefined;
  const options = ownOptions.filter(option => !option.variant || !isStandalonePresentation(option.variant));
  const current = standalone ?? (selection.entryId === id ? options.find(option => option.id === selection.optionId) : undefined)
    ?? options.find(option => option.product.id === entry?.id) ?? options[0];
  const product = current?.product || entry;
  if (!product) return <Screen><View style={styles.empty}><Text style={styles.title}>Producto no disponible</Text><Pressable onPress={() => router.replace('/catalog')}><Text style={styles.backLink}>Volver al catálogo</Text></Pressable></View></Screen>;
  const selectedVariant = current?.variant;
  const maxQuantity = saleAvailability(product, selectedVariant);
  const available = Boolean(current && maxQuantity > 0);
  const orderQuantity = Math.min(quantity, Math.max(1, maxQuantity));
  const finalPrice = cartLinePrice({product, variant: selectedVariant});
  const onOffer = !selectedVariant && finalPrice < product.price;
  const imageUrl = !standalone && (selection.entryId !== id || !selection.optionId) && ownOptions.length > options.length && product.image_url
    ? product.image_url : variantImageUrl({product, variant: selectedVariant});
  return (
    <Screen>
      <Pressable style={styles.back} onPress={() => router.back()}><Ionicons name="arrow-back" size={19} color={brand.primaryDark} /><Text style={styles.backText}>Volver</Text></Pressable>
      <View style={styles.layout}>
        <View style={[styles.imageWrap,{backgroundColor:brand.primarySoft}]}>{imageUrl ? <Image source={{ uri: imageUrl }} style={styles.image} /> : <Ionicons name="basket-outline" size={82} color={brand.primary} />}</View>
        <View style={styles.copy}>
          <View style={styles.availability}><View style={[styles.dot,!available&&styles.dotUnavailable]}/><Text style={[styles.availabilityText, !available && styles.unavailable]}>{available ? 'Disponible' : 'No disponible por ahora'}</Text></View>
          {product.brand_ref ? <Text style={[styles.eyebrow,{color:brand.primaryDark}]}>{product.brand_ref}</Text> : null}
          <Text style={styles.title}>{standalone?.label || group?.label || product.name}</Text>
          {product.description ? <Text style={styles.description}>{product.description}</Text> : null}
          <View style={styles.priceRow}><Text style={[styles.price,onOffer&&{color:brand.primaryDark}]}>{money(finalPrice)}{saleUnitLabel(current?.unit)}</Text>{onOffer ? <Text style={styles.originalPrice}>{money(product.price)}</Text> : null}</View>
          {!standalone && options.some(option => option.variant) && <View style={styles.variants}>
            <Text style={styles.variantTitle}>Elige una variante</Text>
            <View style={styles.variantOptions}>{options.map(option => {
              const selected = current?.id === option.id;
              return <Pressable key={option.id} style={[styles.variantOption, selected && {borderColor: brand.primary, backgroundColor: brand.primarySoft}]}
                accessibilityRole="radio" accessibilityState={{selected}}
                onPress={() => {setSelection({entryId: id, optionId: option.id}); setQuantity(1);}}>
                <Text style={[styles.variantText, selected && {color: brand.primaryDark}]}>{option.label}</Text>
                {option.variant?.price_delta ? <Text style={styles.variantDelta}>{option.variant.price_delta > 0 ? '+' : ''}{money(option.variant.price_delta)}</Text> : null}
              </Pressable>;
            })}</View>
          </View>}
          <View style={styles.quantityRow}><Text style={styles.quantityLabel}>Cantidad</Text><View style={styles.stepper}><Pressable style={styles.stepButton} disabled={orderQuantity <= 1} onPress={() => setQuantity(value => Math.max(1, value - 1))} accessibilityLabel="Disminuir cantidad"><Ionicons name="remove" size={18} color={quantity <= 1 ? colors.line : colors.ink} /></Pressable><Text style={styles.quantity}>{orderQuantity}</Text><Pressable style={styles.stepButton} disabled={!available || orderQuantity >= maxQuantity} onPress={() => setQuantity(value => Math.min(maxQuantity, value + 1))} accessibilityLabel="Aumentar cantidad"><Ionicons name="add" size={18} color={!available || orderQuantity >= maxQuantity ? colors.line : colors.ink} /></Pressable></View></View>
          <Pressable style={[styles.add,{backgroundColor:brand.primary},!available && styles.disabled]} disabled={!available} onPress={() => { add(product, orderQuantity, selectedVariant); router.push('/cart'); }}><Ionicons name="bag-add-outline" size={22} color={colors.surface} /><Text style={styles.addText}>{!available ? 'Producto agotado' : `Agregar ${orderQuantity} al carrito`}</Text></Pressable>
          <View style={styles.trust}><Ionicons name="shield-checkmark-outline" size={22} color={brand.primary} /><View style={styles.trustCopy}><Text style={styles.trustTitle}>Compra protegida por MasterERP</Text><Text style={styles.trustText}>El precio y el inventario se validan nuevamente al crear tu pedido.</Text></View></View>
        </View>
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  back: { alignSelf: 'flex-start', marginTop: 14, minHeight: 42, flexDirection: 'row', alignItems: 'center', gap: spacing.xs }, backText: { color: colors.ink, fontSize: 11, fontWeight: '800' }, backLink: { marginTop: spacing.md, color: colors.primary, fontWeight: '800' },
  layout: { flexDirection: 'column', gap: 0 }, imageWrap: { width: '100%', height: 325, alignItems: 'center', justifyContent: 'center', overflow: 'hidden', borderRadius: 24, backgroundColor: colors.primarySoft }, image: { width: '100%', height: '100%', resizeMode: 'cover' }, copy: { width: '100%', paddingHorizontal: 7, paddingTop: 22, paddingBottom: 28 }, eyebrow: { marginTop: 10, color: colors.primaryDark, fontSize: 9, fontWeight: '900', letterSpacing: 1, textTransform:'uppercase' }, title: { marginTop: 7, color: '#17201b', fontSize: 28, lineHeight: 32, fontWeight: '800', letterSpacing: -1 }, description: { marginTop: 7, color: '#707b74', fontSize: 12, lineHeight: 19 }, availability: { flexDirection: 'row', alignItems: 'center', gap: 6 }, dot:{width:7,height:7,borderRadius:4,backgroundColor:colors.success},dotUnavailable:{backgroundColor:colors.danger},availabilityText: { color: colors.success, fontSize:10,fontWeight: '800' }, unavailable: { color: colors.danger },
  priceRow: { marginTop: 18, flexDirection: 'row', alignItems: 'baseline', gap: spacing.sm }, price: { color: colors.ink, fontSize: 25, fontWeight: '900' }, offerPrice: { color: colors.primaryDark }, originalPrice: { color: colors.muted, fontSize: 11, textDecorationLine: 'line-through' },
  variants:{marginTop:20,gap:spacing.sm},variantTitle:{color:colors.ink,fontSize:12,fontWeight:'800'},variantOptions:{flexDirection:'row',flexWrap:'wrap',gap:spacing.sm},variantOption:{minHeight:44,justifyContent:'center',paddingHorizontal:spacing.md,paddingVertical:spacing.sm,borderWidth:1,borderColor:'#e1e6e2',borderRadius:14,backgroundColor:colors.surface},variantSelected:{borderColor:colors.primary,backgroundColor:colors.primarySoft},variantText:{color:colors.ink,fontSize:12,fontWeight:'800'},variantTextSelected:{color:colors.primaryDark},variantDelta:{marginTop:2,color:colors.muted,fontSize:10},
  quantityRow: { minHeight: 56, marginTop: spacing.md, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' }, quantityLabel: { color: colors.ink, fontWeight: '800' }, stepper: { height: 40, flexDirection: 'row', alignItems: 'center', overflow: 'hidden', borderWidth: 1, borderColor: colors.line, borderRadius: radii.pill }, stepButton: { width: 42, height: 40, alignItems: 'center', justifyContent: 'center' }, quantity: { width: 34, color: colors.ink, textAlign: 'center', fontWeight: '900' },
  add: { marginTop: spacing.sm, minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.sm, borderRadius: 15, backgroundColor: colors.primary }, addText: { color: colors.surface, fontSize: 14, fontWeight: '900' }, disabled: { opacity: 0.45 }, trust: { marginTop: spacing.lg, flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: 14, borderRadius: 16, backgroundColor: '#f4f6f4' }, trustCopy: { flex: 1, minWidth: 0 }, trustTitle: { color: colors.ink, fontSize: 11, fontWeight: '800' }, trustText: { maxWidth: 380, marginTop: 3, color: colors.muted, fontSize: 10,lineHeight:15 }, empty: { marginTop: 80, alignItems: 'center' },
});
