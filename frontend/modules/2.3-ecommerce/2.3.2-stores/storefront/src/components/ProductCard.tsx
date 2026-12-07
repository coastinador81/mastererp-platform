import Ionicons from '@expo/vector-icons/Ionicons';
import { activePresentations, hasBasePresentation, presentationName } from '../standalone-presentations';
import { useRouter } from 'expo-router';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, radii } from '../theme';
import { cartLinePrice, saleAvailability, variantImageUrl, type Product, type ProductVariant } from '../types';
import { useStore } from '../store/StoreProvider';
import { useBrand } from '../brand';
import { formatStoreMoney, storeCurrency } from '../money';

export function ProductCard({ product, standaloneVariant, width, featured = false, compact = false }: { product: Product; standaloneVariant?: ProductVariant; width: number | string; featured?: boolean; compact?: boolean }) {
  const router = useRouter();
  const { catalog } = useStore();
  const money = (value: number) => formatStoreMoney(value, storeCurrency(catalog));
  const brand = useBrand();
  const variant = standaloneVariant ?? (hasBasePresentation(product) ? undefined : activePresentations(product)[0]);
  const name = presentationName(product, variant);
  const image = variantImageUrl({product, variant});
  const openProduct = () => router.push({pathname: '/product/[id]', params: {id: product.id, ...(variant ? {presentation: variant.key} : {})}});
  const available = Boolean((variant || hasBasePresentation(product)) && saleAvailability(product, variant) > 0);
  const price = cartLinePrice({product, variant});
  const onOffer = !variant && price < product.price;
  const discount = onOffer ? Math.round((1 - price / product.price) * 100) : 0;
  return (
    <Pressable style={[styles.card, featured && styles.featuredCard, { width }]} onPress={openProduct}>
      <View style={[styles.imageWrap, featured && styles.featuredImage, compact && styles.compactImage]}>
        {image ? <Image source={{ uri: image }} style={styles.image} /> : <Ionicons name="basket-outline" size={48} color={brand.primary} />}
        {onOffer ? <View style={styles.offer}><Text style={[styles.offerText,{color:brand.primaryDark}]}>{discount > 0 ? `-${discount}%` : 'Oferta'}</Text></View> : null}
      </View>
      <View style={[styles.copy, featured && styles.featuredCopy, compact && styles.compactCopy]}>
        <View style={styles.meta}><View style={styles.availability}><View style={[styles.dot, { backgroundColor: available ? brand.primaryDark : colors.muted }]} /><Text style={[styles.availabilityText, { color: available ? brand.primaryDark : colors.muted }]}>{available ? 'Disponible' : 'Agotado'}</Text></View>{product.brand_ref ? <Text style={[styles.brand,{color:brand.primaryDark}]} numberOfLines={1}>{product.brand_ref}</Text> : null}</View>
        <Text style={[styles.name, featured && styles.featuredName, compact && styles.compactName]} numberOfLines={2}>{name}</Text>
        <View style={styles.bottom}>
          <Text style={[styles.price, compact && styles.compactPrice]}>{money(price)}</Text>
          {onOffer ? <Text style={styles.oldPrice}>{money(product.price)}</Text> : null}
        </View>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: colors.surface, borderRadius: 18 }, featuredCard: { borderWidth: 1, borderColor: '#e9edea', shadowColor: '#132a1c', shadowOpacity: .06, shadowRadius: 16, shadowOffset: { width: 0, height: 8 } },
  imageWrap: { height: 158, overflow: 'hidden', alignItems: 'center', justifyContent: 'center', borderRadius: 18, backgroundColor: '#f4f6f4' }, featuredImage: { height: 176, borderBottomLeftRadius: 0, borderBottomRightRadius: 0 }, compactImage: { height: 104, borderBottomLeftRadius: 0, borderBottomRightRadius: 0 },
  image: { width: '100%', height: '100%', resizeMode: 'cover' },
  offer: { position: 'absolute', left: 10, top: 10, paddingHorizontal: 9, paddingVertical: 5, borderRadius: radii.pill, backgroundColor: colors.surface }, offerText: { color: colors.primaryDark, fontSize: 10, fontWeight: '900' },
  copy: { paddingTop: 8, paddingHorizontal: 3, paddingBottom: 10 }, featuredCopy: { paddingHorizontal: 14, paddingBottom: 14 }, compactCopy: { paddingHorizontal: 9, paddingTop: 7, paddingBottom: 9 },
  meta: { minHeight: 14, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 5 },
  availability: { flexDirection: 'row', alignItems: 'center', gap: 5 }, dot: { width: 6, height: 6, borderRadius: 3, backgroundColor: colors.success }, dotUnavailable: { backgroundColor: colors.muted }, availabilityText: { color: colors.success, fontSize: 9, fontWeight: '800' }, unavailableText: { color: colors.muted },
  brand: { flexShrink: 1, color: colors.primaryDark, fontSize: 8, fontWeight: '800', textTransform: 'uppercase', letterSpacing: 0.6, textAlign: 'right' },
  name: { marginTop: 4, color: '#17201b', fontSize: 13, lineHeight: 18, fontWeight: '800' }, featuredName: { fontSize: 16, lineHeight: 21 }, compactName: { fontSize: 12, lineHeight: 15 },
  bottom: { marginTop: 6, flexDirection: 'row', alignItems: 'baseline', gap: 8 }, price: { color: '#17201b', fontSize: 16, fontWeight: '900' }, compactPrice: { fontSize: 14 }, oldPrice: { color: colors.muted, fontSize: 10, textDecorationLine: 'line-through' },
});
