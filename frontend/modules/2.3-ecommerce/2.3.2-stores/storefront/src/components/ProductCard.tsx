import Ionicons from '@expo/vector-icons/Ionicons';
import { productPresentation } from '../presentation-groups';
import { isStandalonePresentation } from '../standalone-presentations';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, radii } from '../theme';
import { cartLinePrice, saleAvailability, saleUnitLabel, variantImageUrl, type Product, type ProductVariant } from '../types';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { formatStoreMoney, storeCurrency } from '../money';

const variantLabel = (variant: ProductVariant) => variant.label || Object.values(variant.values || {}).join(' / ') || variant.sku || 'Variante';

export function ProductCard({ product, standaloneVariant, width, featured = false }: { product: Product; standaloneVariant?: ProductVariant; width: number | string; featured?: boolean }) {
  const router = useRouter();
  const { add, catalog } = useStore();
  const money = (value: number) => formatStoreMoney(value, storeCurrency(catalog));
  const brand = useBrand();
  const [variantsOpen, setVariantsOpen] = useState(false);
  const [selectedKey, setSelectedKey] = useState('');
  const catalogVariants = product.attributes?._catalog?.variants || [];
  const variants = standaloneVariant ? [] : catalogVariants.filter(variant => variant.active !== false && !isStandalonePresentation(variant));
  const name = standaloneVariant ? variantLabel(standaloneVariant) : productPresentation(product)?.label || product.name;
  const image = variantImageUrl({product, variant: standaloneVariant});
  const openProduct = () => router.push({pathname: '/product/[id]', params: {id: product.id, ...(standaloneVariant ? {presentation: standaloneVariant.key} : {})}});
  const available = standaloneVariant ? saleAvailability(product, standaloneVariant) > 0 : product.available > 0 && (!catalogVariants.length || variants.length > 0 || Boolean(product.attributes?._catalog?.original_presentation));
  const price = cartLinePrice({product, variant: standaloneVariant});
  const onOffer = !standaloneVariant && price < product.price;
  const discount = onOffer ? Math.round((1 - price / product.price) * 100) : 0;
  const selectedVariant = variants.find(variant => variant.key === selectedKey);
  const selectedAvailable = Boolean(selectedVariant && saleAvailability(product, selectedVariant) > 0);
  const selectedImage = variantImageUrl({product, variant: selectedVariant});
  const presentation = productPresentation(product);
  const quickAdd = () => {
    if (standaloneVariant) add(product, 1, standaloneVariant);
    else if (presentation || product.attributes?._catalog?.original_presentation) openProduct();
    else if (variants.length) setVariantsOpen(true);
    else add(product);
  };
  const addVariant = () => {
    if (!selectedAvailable || !selectedVariant) return;
    add(product, 1, selectedVariant);
    setVariantsOpen(false);
    setSelectedKey('');
  };
  return <>
    <Pressable style={[styles.card, featured && styles.featuredCard, { width }]} onPress={openProduct}>
      <View style={[styles.imageWrap, featured && styles.featuredImage]}>
        {image ? <Image source={{ uri: image }} style={styles.image} /> : <Ionicons name="basket-outline" size={48} color={brand.primary} />}
        {onOffer ? <View style={styles.offer}><Text style={[styles.offerText,{color:brand.primaryDark}]}>{discount > 0 ? `-${discount}%` : 'Oferta'}</Text></View> : null}
        {!featured ? <Pressable
          style={[styles.add,{backgroundColor:brand.primary},!available && styles.disabled]}
          disabled={!available && (Boolean(standaloneVariant) || (!presentation && !variants.length))}
          onPress={event => { event.stopPropagation(); quickAdd(); }}
          accessibilityLabel={variants.length ? `Elegir variante de ${product.name}` : `Agregar ${product.name}`}
        ><Ionicons name={variants.length ? 'options-outline' : 'add'} size={21} color={colors.surface} /></Pressable> : null}
      </View>
      <View style={[styles.copy, featured && styles.featuredCopy]}>
        <View style={styles.meta}><View style={styles.availability}><View style={[styles.dot, !available && styles.dotUnavailable]} /><Text style={[styles.availabilityText, !available && styles.unavailableText]}>{available ? 'Disponible' : 'Agotado'}</Text></View>{product.brand_ref ? <Text style={[styles.brand,{color:brand.primaryDark}]} numberOfLines={1}>{product.brand_ref}</Text> : null}</View>
        <Text style={[styles.name, featured && styles.featuredName]} numberOfLines={2}>{name}</Text>
        <View style={styles.bottom}>
          <Text style={styles.price}>{money(price)}</Text>
          {onOffer ? <Text style={styles.oldPrice}>{money(product.price)}</Text> : null}
        </View>
        {featured ? <Pressable style={[styles.featuredAdd, { backgroundColor: brand.primary }, !available && styles.disabled]} disabled={!available && (Boolean(standaloneVariant) || (!presentation && !variants.length))} onPress={event => { event.stopPropagation(); quickAdd(); }} accessibilityLabel={variants.length ? `Elegir variante de ${product.name}` : `Agregar ${product.name}`}><Ionicons name={variants.length ? 'options-outline' : 'add'} size={23} color="#1c7032" /></Pressable> : null}
      </View>
    </Pressable>
    <Modal visible={variantsOpen} transparent animationType="fade" onRequestClose={() => setVariantsOpen(false)}>
      <Pressable style={styles.backdrop} onPress={() => setVariantsOpen(false)}>
        <Pressable style={styles.sheet} onPress={event => event.stopPropagation()}>
          <View style={styles.handle} />
          <View style={styles.sheetHeading}><View style={styles.sheetHeadingCopy}><Text style={[styles.sheetEyebrow,{color:brand.primaryDark}]}>ELIGE UNA VARIANTE</Text><Text style={styles.sheetTitle}>{product.name}</Text></View><Pressable style={styles.close} onPress={() => setVariantsOpen(false)} accessibilityLabel="Cerrar selector"><Ionicons name="close" size={20} color={colors.ink} /></Pressable></View>
          {selectedVariant && <View style={styles.variantPreview}>
            {selectedImage ? <Image source={{uri: selectedImage}} style={styles.image} /> : <Ionicons name="basket-outline" size={36} color={brand.primary} />}
          </View>}
          <View style={styles.variantList}>{variants.map(variant => {
            const selected = variant.key === selectedKey;
            const variantPrice = cartLinePrice({product, variant});
            return <Pressable key={variant.key} style={[styles.variant,selected&&{borderColor:brand.primary,backgroundColor:brand.primarySoft}]} onPress={() => setSelectedKey(variant.key)} accessibilityRole="radio" accessibilityState={{ selected }}><View style={[styles.radio,selected&&{borderColor:brand.primary}]}>{selected ? <View style={[styles.radioDot,{backgroundColor:brand.primary}]} /> : null}</View><View style={styles.variantCopy}><Text style={[styles.variantName,selected&&{color:brand.primaryDark}]}>{variantLabel(variant)}</Text>{variant.sku ? <Text style={styles.variantSku}>SKU {variant.sku}</Text> : null}</View><Text style={styles.variantPrice}>{money(variantPrice)}{saleUnitLabel(variant)}</Text></Pressable>;
          })}</View>
          <Pressable style={[styles.confirm,{backgroundColor:brand.primary},!selectedAvailable && styles.confirmDisabled]} disabled={!selectedAvailable} onPress={addVariant}><Text style={styles.confirmText}>{selectedVariant && !selectedAvailable ? 'Variante agotada' : selectedVariant ? `Agregar · ${money(cartLinePrice({product, variant: selectedVariant}))}` : 'Selecciona una variante'}</Text></Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  </>;
}

const styles = StyleSheet.create({
  variantPreview: {width: 100, height: 100, alignSelf: 'center', alignItems: 'center', justifyContent: 'center'},
  card: { backgroundColor: colors.surface, borderRadius: 18 }, featuredCard: { borderWidth: 1, borderColor: '#e9edea', shadowColor: '#132a1c', shadowOpacity: .06, shadowRadius: 16, shadowOffset: { width: 0, height: 8 } },
  imageWrap: { height: 158, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 18, backgroundColor: '#f4f6f4' }, featuredImage: { height: 176, borderBottomLeftRadius: 0, borderBottomRightRadius: 0 },
  image: { width: '100%', height: '100%', resizeMode: 'cover' },
  offer: { position: 'absolute', left: 10, top: 10, paddingHorizontal: 9, paddingVertical: 5, borderRadius: radii.pill, backgroundColor: colors.surface }, offerText: { color: colors.primaryDark, fontSize: 10, fontWeight: '900' },
  add: { position: 'absolute', right: 10, bottom: 10, width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderWidth: 3, borderColor: colors.surface, borderRadius: 20, backgroundColor: colors.primary }, featuredAdd: { minHeight: 34, marginTop: 8, alignItems: 'center', justifyContent: 'center', borderRadius: 9 }, disabled: { opacity: 0.45 },
  copy: { paddingTop: 8, paddingHorizontal: 3, paddingBottom: 10 }, featuredCopy: { paddingHorizontal: 14, paddingBottom: 14 },
  meta: { minHeight: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 5 },
  availability: { flexDirection: 'row', alignItems: 'center', gap: 5 }, dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: colors.success }, dotUnavailable: { backgroundColor: colors.muted }, availabilityText: { color: colors.success, fontSize: 9, fontWeight: '800' }, unavailableText: { color: colors.muted },
  brand: { flexShrink: 1, color: colors.primaryDark, fontSize: 8, fontWeight: '800', textTransform: 'uppercase', letterSpacing: 0.6, textAlign: 'right' },
  name: { marginTop: 4, color: '#17201b', fontSize: 13, lineHeight: 18, fontWeight: '800' }, featuredName: { fontSize: 16, lineHeight: 21 },
  bottom: { marginTop: 6, flexDirection: 'row', alignItems: 'baseline', gap: 8 }, price: { color: '#17201b', fontSize: 16, fontWeight: '900' }, oldPrice: { color: colors.muted, fontSize: 10, textDecorationLine: 'line-through' },
  backdrop: { flex: 1, justifyContent: 'flex-end', backgroundColor: '#ffffffaa' }, sheet: { width: '100%', paddingHorizontal: 18, paddingTop: 8, paddingBottom: 28, borderTopLeftRadius: 26, borderTopRightRadius: 26, backgroundColor: colors.surface }, handle: { width: 38, height: 4, alignSelf: 'center', marginTop: 2, marginBottom: 14, borderRadius: 2, backgroundColor: '#dce2de' },
  sheetHeading: { flexDirection: 'row', alignItems: 'flex-start', gap: 12, marginBottom: 18 }, sheetHeadingCopy: { flex: 1 }, sheetEyebrow: { color: colors.primaryDark, fontSize: 9, fontWeight: '900', letterSpacing: 1.1 }, sheetTitle: { marginTop: 4, color: colors.ink, fontSize: 21, lineHeight: 26, fontWeight: '800' }, close: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', borderRadius: 13, backgroundColor: '#f2f5f3' },
  variantList: { gap: 9 }, variant: { minHeight: 64, flexDirection: 'row', alignItems: 'center', gap: 11, paddingHorizontal: 13, paddingVertical: 10, borderWidth: 1, borderColor: '#e4e9e5', borderRadius: 16 }, variantSelected: { borderColor: colors.primary, backgroundColor: colors.primarySoft }, radio: { width: 19, height: 19, alignItems: 'center', justifyContent: 'center', borderWidth: 1.5, borderColor: colors.line, borderRadius: 10 }, radioSelected: { borderColor: colors.primary }, radioDot: { width: 9, height: 9, borderRadius: 5, backgroundColor: colors.primary }, variantCopy: { flex: 1 }, variantName: { color: colors.ink, fontSize: 13, fontWeight: '800' }, variantNameSelected: { color: colors.primaryDark }, variantSku: { marginTop: 3, color: colors.muted, fontSize: 9 }, variantPrice: { color: colors.ink, fontSize: 13, fontWeight: '900' },
  confirm: { minHeight: 50, marginTop: 18, alignItems: 'center', justifyContent: 'center', borderRadius: 15, backgroundColor: colors.primary }, confirmDisabled: { opacity: .45 }, confirmText: { color: colors.surface, fontSize: 13, fontWeight: '900' },
});
